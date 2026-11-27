"""Generation queue: one worker thread runs scripts/generate.py for one job at a time.

Safety:
  * exactly one inference at a time (single worker + a process-wide lock + a check for an sd-cli.exe that was
    started outside the Studio, e.g. from the command line);
  * subprocess with an argument list, shell=False; the prompt goes through a UTF-8 file, never the command line;
  * cancel kills the whole process tree (generate.py -> sd-cli.exe) and waits until sd-cli.exe is gone, then
    records the GPU memory reading so the UI can show that the memory was released.
"""
from __future__ import annotations

import json
import logging
import os
import re
import secrets
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

import psutil

from . import cpuvae, db, estimator, gallery, metrics, persistent, winperf
from .config import GENERATE_SCRIPT, JOB_DIR, PROJECT_ROOT, settings
from .logparse import ProgressTracker, friendly_error

log = logging.getLogger("zstudio.engine")

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
NEW_GROUP = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
VAE_MODES = ("legacy", "auto", "tiled")
MAX_SEED = 2 ** 31 - 1
MAX_BATCH = 64
QUALITY_GPU_MAX_PIXELS = 768 * 1344             # largest size measured to decode in one piece on the GPU (sm120, 8 GB)
ENGINE_EXE = "sd-cli.exe"
_RE_OUT = re.compile(r"^\d+x\d+ seed=-?\d+ steps=\d+ -> (.+?)\s*$")
TERMINAL = ("done", "failed", "cancelled")

_inference_lock = threading.Lock()


def _safe_name(p) -> str:
    try:
        return p.name()
    except psutil.Error:
        return "?"


def python_exe() -> str:
    exe = Path(sys.executable)
    if exe.name.lower() == "pythonw.exe":
        alt = exe.with_name("python.exe")
        if alt.is_file():
            return str(alt)
    return str(exe)


_TR = str.maketrans("çğıöşüÇĞİÖŞÜâîûÂÎÛ", "cgiosuCGIOSUaiuAIU")


def slug(text: str, n: int = 28) -> str:
    text = (text or "").translate(_TR)
    s = re.sub(r"[^A-Za-z0-9]+", "_", text or "").strip("_").lower()
    return s[:n].strip("_") or "image"


def list_engines() -> list[dict]:
    """The configured engine (bin_dir) plus experimental builds in <project>/engines/<name>/bin."""
    cur = Path(settings.get("bin_dir")).resolve()
    out = [{"id": "default", "name": "%s (varsayılan)" % (cur.parent.name if cur.name == "bin" else cur.name),
            **engine_info()}]
    orig = PROJECT_ROOT / "bin"
    if (orig / ENGINE_EXE).is_file() and orig.resolve() != cur:
        out.append({"id": "bin", "name": "bin (orijinal)", **engine_info(orig)})
    root = PROJECT_ROOT / "engines"
    if root.is_dir():
        for d in sorted(root.iterdir()):
            b = d / "bin"
            if (b / ENGINE_EXE).is_file() and b.resolve() != Path(settings.get("bin_dir")).resolve():
                out.append({"id": "engines/" + d.name, "name": d.name, **engine_info(b)})
    return out


def resolve_engine(engine_id: str | None) -> str | None:
    """Bin folder for an engine id from list_engines(); None means the configured default."""
    if not engine_id or engine_id == "default":
        return None
    for e in list_engines():
        if e["id"] == engine_id:
            return e["bin_dir"]
    raise ValueError("unknown_engine")


def engine_info(bin_dir: str | Path | None = None) -> dict:
    bin_dir = Path(bin_dir or settings.get("bin_dir"))
    try:
        zips = json.loads((bin_dir / ".engine_installed.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        zips = None
    name = None
    if zips:
        name = next((k for k in zips if "engine" in k), next(iter(zips), None))
    return {"bin_dir": str(bin_dir), "engine_package": name, "packages": zips,
            "sd_cli": (bin_dir / ENGINE_EXE).is_file(), "sd_server": (bin_dir / "sd-server.exe").is_file()}


def validate_params(p: dict) -> tuple[dict, list[str]]:
    errs = []
    prompt = (p.get("prompt") or "").strip()
    if not prompt:
        errs.append("prompt_empty")
    if len(prompt) > 8000:
        errs.append("prompt_too_long")
    try:
        w, h = int(p.get("width")), int(p.get("height"))
    except (TypeError, ValueError):
        w = h = 0
    for v in (w, h):
        if v < 256 or v > 2048 or v % 16:
            errs.append("bad_size")
            break
    vae = p.get("vae_mode") or "legacy"
    if vae not in VAE_MODES:
        errs.append("bad_vae")
    if vae != "legacy" and settings.get("profile") != "experimental":
        errs.append("vae_requires_experimental")
    seed = p.get("seed")
    if seed is not None:
        try:
            seed = int(seed)
            if not 0 <= seed <= MAX_SEED:
                errs.append("bad_seed")
        except (TypeError, ValueError):
            errs.append("bad_seed")
    clean = {"prompt": prompt, "width": w, "height": h, "vae_mode": vae, "seed": seed,
             "overlap": bool(p.get("overlap", True)), "name": slug(p.get("name") or prompt)}
    return clean, errs


class JobRunner:
    def __init__(self):
        self.version = 0
        self.cond = threading.Condition()
        self.current: dict | None = None          # live state of the running job
        self._cancel = threading.Event()
        self._proc: subprocess.Popen | None = None
        self._stop = threading.Event()
        self.paused = False
        self._last_job_end = 0.0
        self.thread = threading.Thread(target=self._loop, daemon=True, name="job-worker")

    # ---------- public API ----------
    def start(self):
        # jobs left 'running' by a crash or a hard stop are not resumable
        for j in db.rows("SELECT id FROM jobs WHERE status='running'"):
            db.execute("UPDATE jobs SET status='failed', error=?, finished_at=? WHERE id=?",
                       (json.dumps({"code": "INTERRUPTED", "detail": "Studio was closed during the run"}), db.now(), j["id"]))
        self.thread.start()

    def bump(self):
        with self.cond:
            self.version += 1
            self.cond.notify_all()

    def enqueue(self, params: dict, count: int = 1, seed_mode: str = "random", kind: str = "generate",
                extra: dict | None = None) -> list[int]:
        count = max(1, min(int(count), MAX_BATCH))
        base_seed = params.get("seed")
        batch = uuid.uuid4().hex[:10]
        top = db.one("SELECT MAX(position) AS m FROM jobs")["m"] or 0
        ids = []
        for i in range(count):
            p = dict(params)
            if seed_mode == "random" or base_seed is None:
                p["seed"] = secrets.randbelow(MAX_SEED)          # chosen here, recorded in run.json by generate.py
            else:
                p["seed"] = (int(base_seed) + i) % (MAX_SEED + 1)
            p["seed_mode"] = seed_mode
            if extra:
                p.update(extra)
            if kind == "generate" and "mode" not in p and settings.get("profile") == "performance":
                p["mode"] = "server"                  # Performance profile: persistent sd-server (benchmarked)
            if kind == "generate" and "mode" not in p and settings.get("profile") == "quality":
                # Quality profile: up to QUALITY_GPU_MAX_PIXELS the GPU VAE decodes in one piece (measured 70 dB
                # against the CPU float32 reference); above it the GPU has to tile, so decode on the CPU instead.
                if int(p["width"]) * int(p["height"]) > QUALITY_GPU_MAX_PIXELS:
                    p["mode"] = "cpuvae"
            ids.append(db.execute(
                "INSERT INTO jobs(batch_id,kind,status,position,params,created_at) VALUES(?,?,?,?,?,?)",
                (batch, kind, "pending", top + 1 + i, json.dumps(p), db.now())))
        self.bump()
        return ids

    def cancel(self, job_id: int) -> bool:
        j = db.one("SELECT status FROM jobs WHERE id=?", (job_id,))
        if not j:
            return False
        if j["status"] == "pending":
            db.execute("UPDATE jobs SET status='cancelled', finished_at=? WHERE id=?", (db.now(), job_id))
            self.bump()
            return True
        if j["status"] == "running" and self.current and self.current["job_id"] == job_id:
            self._cancel.set()
            return True
        return False

    def cancel_all(self) -> int:
        n = 0
        for j in db.rows("SELECT id FROM jobs WHERE status='pending'"):
            n += bool(self.cancel(j["id"]))
        if self.current:
            self._cancel.set()
            n += 1
        self.bump()
        return n

    def retry(self, job_id: int) -> int | None:
        j = db.one("SELECT * FROM jobs WHERE id=?", (job_id,))
        if not j or j["status"] not in ("failed", "cancelled", "done"):
            return None
        p = json.loads(j["params"])
        err = json.loads(j["error"]) if j.get("error") else {}
        if err.get("code") == "VAE_CUDNN":          # the cuDNN VAE path failed: retry on the safe legacy path
            p["vae_mode"] = "legacy"
        ids = self.enqueue(p, 1, seed_mode="fixed", kind=j["kind"])
        return ids[0]

    def remove(self, job_id: int) -> bool:
        j = db.one("SELECT status FROM jobs WHERE id=?", (job_id,))
        if not j or j["status"] == "running":
            return False
        db.execute("DELETE FROM jobs WHERE id=?", (job_id,))
        self.bump()
        return True

    def clear_finished(self) -> int:
        n = len(db.rows("SELECT id FROM jobs WHERE status IN ('done','failed','cancelled')"))
        db.execute("DELETE FROM jobs WHERE status IN ('done','failed','cancelled')")
        self.bump()
        return n

    def move(self, job_id: int, direction: str) -> bool:
        pend = db.rows("SELECT id, position FROM jobs WHERE status='pending' ORDER BY position")
        idx = next((i for i, r in enumerate(pend) if r["id"] == job_id), None)
        if idx is None:
            return False
        tgt = {"up": idx - 1, "down": idx + 1, "top": 0, "bottom": len(pend) - 1}.get(direction)
        if tgt is None or tgt < 0 or tgt >= len(pend) or tgt == idx:
            return False
        item = pend.pop(idx)
        pend.insert(tgt, item)
        with db.tx() as c:
            for i, r in enumerate(pend):
                c.execute("UPDATE jobs SET position=? WHERE id=?", (i + 1, r["id"]))
        self.bump()
        return True

    def set_paused(self, paused: bool):
        self.paused = bool(paused)
        self.bump()

    def shutdown(self):
        self._stop.set()
        try:
            persistent.server.stop()
        except Exception:
            pass
        if self.current:
            self._cancel.set()
        with self.cond:
            self.cond.notify_all()

    # ---------- state ----------
    def job_api(self, r: dict) -> dict:
        d = {k: r[k] for k in ("id", "batch_id", "kind", "status", "position", "created_at", "started_at",
                               "finished_at", "seconds", "output_folder", "image_id")}
        d["params"] = json.loads(r["params"])
        d["error"] = json.loads(r["error"]) if r.get("error") else None
        if self.current and self.current["job_id"] == r["id"]:
            d["live"] = self.live()
        return d

    def live(self) -> dict | None:
        c = self.current
        if not c:
            return None
        tr: ProgressTracker = c["tracker"]
        st = tr.state()
        elapsed = time.time() - c["started"]
        remaining = None
        if st["stage"] == "sampling" and st["step_rate_s"] and st["step"] >= 1:
            remaining = (st["steps"] - st["step"]) * st["step_rate_s"] + (c.get("vae_est") or 0)
        return {**st, "elapsed_s": round(elapsed, 1),
                "remaining_s": round(remaining, 1) if remaining is not None else None,
                "remaining_basis": "engine_step_rate" if remaining is not None else None,
                "estimate": c.get("estimate"), "waiting_external": c.get("waiting_external", False),
                "cancelling": self._cancel.is_set(), "output_folder": c.get("out")}

    def log_tail(self, n: int = 200) -> list[str]:
        c = self.current
        if not c:
            return []
        lines = list(c["tracker"].lines[-n:])
        return list(c["stdout"][-20:]) + lines if len(lines) < 5 else lines

    # ---------- worker ----------
    def _next(self):
        if self.paused:
            return None
        return db.one("SELECT * FROM jobs WHERE status='pending' ORDER BY position, id LIMIT 1")

    def _loop(self):
        while not self._stop.is_set():
            job = self._next()
            if not job:
                srv = persistent.server
                if srv.running() and time.time() - (self._last_job_end or 0) > 600:
                    srv.stop()                    # free the ~10 GB the idle persistent server holds
                with self.cond:
                    self.cond.wait(timeout=1.0)
                continue
            try:
                with _inference_lock:
                    self._run(job)
            except Exception as e:                       # never let the worker die
                log.exception("job %s crashed", job["id"])
                db.execute("UPDATE jobs SET status='failed', error=?, finished_at=? WHERE id=?",
                           (json.dumps({"code": "STUDIO_ERROR", "detail": str(e)[:300]}), db.now(), job["id"]))
            finally:
                self._last_job_end = time.time()
                self.current = None
                self._proc = None
                self._cancel.clear()
                self.bump()

    def _external_engine_running(self) -> bool:
        for p in psutil.process_iter(["name", "pid"]):
            try:
                if (p.info["name"] or "").lower() == ENGINE_EXE:
                    return True
            except (psutil.Error, KeyError):
                continue
        return False

    def _run(self, job: dict):
        jid = job["id"]
        p = json.loads(job["params"])
        w, h = int(p["width"]), int(p["height"])
        est = estimator.estimate(w, h, p.get("vae_mode", "legacy"))
        vae_hist = [json.loads(r["run_json"]).get("stages", {}).get("vae_decode_s")
                    for r in db.rows("SELECT run_json FROM images WHERE width=? AND height=? AND vae_mode=?",
                                     (w, h, p.get("vae_mode", "legacy")))]
        vae_hist = [v for v in vae_hist if v]
        self.current = {"job_id": jid, "tracker": ProgressTracker(8), "started": time.time(), "out": None,
                        "stdout": [], "estimate": est, "vae_est": sorted(vae_hist)[len(vae_hist) // 2] if vae_hist else None}
        db.execute("UPDATE jobs SET status='running', started_at=? WHERE id=?", (db.now(), jid))
        self.bump()

        # wait for a command-line run of the engine to finish: never two inferences on 8 GB
        while self._external_engine_running():
            self.current["waiting_external"] = True
            self.bump()
            if self._cancel.wait(2.0):
                db.execute("UPDATE jobs SET status='cancelled', finished_at=? WHERE id=?", (db.now(), jid))
                return
        self.current["waiting_external"] = False
        self.current["started"] = time.time()
        if p.get("mode") in ("server", "cpuvae"):
            if p.get("mode") == "cpuvae" and persistent.server.running():
                persistent.server.stop()
            return self._run_server(job, p)
        if persistent.server.running():
            persistent.server.stop()              # never two engines in memory on 8 GB

        prompt_file = JOB_DIR / ("job_%d.txt" % jid)
        prompt_file.write_text(p["prompt"], encoding="utf-8")
        out_root = Path(settings.get("output_dir"))
        out_root.mkdir(parents=True, exist_ok=True)
        cmd = [python_exe(), "-u", str(GENERATE_SCRIPT), "--prompt-file", str(prompt_file),
               "--width", str(w), "--height", str(h), "--seed", str(int(p["seed"])),
               "--vae", p.get("vae_mode", "legacy"), "--name", p.get("name") or "studio",
               "--out", str(out_root), "--models-dir", str(settings.get("models_dir")),
               "--bin-dir", str(p.get("bin_dir") or settings.get("bin_dir"))]
        if not p.get("overlap", True):
            cmd.append("--no-overlap")
        env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
        log.info("job %s: %s", jid, subprocess.list2cmdline(cmd))
        t0 = time.time()
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                cwd=str(PROJECT_ROOT), env=env, shell=False,
                                creationflags=NO_WINDOW | NEW_GROUP)
        self._proc = proc
        stdout_lines: list[str] = self.current["stdout"]
        no_throttle = bool(settings.get("engine_no_throttle"))
        throttled_done: set[int] = set()
        self.current["no_throttle"] = no_throttle

        def unthrottle():
            """Opt generate.py and sd-cli.exe out of Windows power throttling as soon as they exist."""
            if not no_throttle:
                self.current["engine_unthrottled"] = True     # nothing to do; stop looking
                return
            try:
                procs = [psutil.Process(proc.pid)]
                procs += procs[0].children(recursive=True)
            except psutil.Error:
                return
            for pp in procs:
                if pp.pid not in throttled_done:
                    throttled_done.add(pp.pid)
                    ok = winperf.disable_throttling(pp.pid)
                    if _safe_name(pp).lower() == ENGINE_EXE:
                        self.current["engine_unthrottled"] = True
                    log.info("job %s: power throttling off for pid %s (%s): %s", jid, pp.pid,
                             _safe_name(pp), ok)

        def reader():
            for raw in iter(proc.stdout.readline, b""):
                s = raw.decode("utf-8", errors="replace").rstrip()
                stdout_lines.append(s)
                m = _RE_OUT.match(s)
                if m and not self.current.get("out"):
                    self.current["out"] = m.group(1)
                    db.execute("UPDATE jobs SET output_folder=? WHERE id=?", (m.group(1), jid))
            proc.stdout.close()

        rt = threading.Thread(target=reader, daemon=True)
        rt.start()
        tracker: ProgressTracker = self.current["tracker"]
        pos = 0
        last_state = None
        cancelled = False
        while True:
            rc = proc.poll()
            if rc is None and not self.current.get("engine_unthrottled"):
                unthrottle()
            out = self.current.get("out")
            if out:
                lp = Path(out) / "log.txt"
                try:
                    with open(lp, "rb") as f:
                        f.seek(pos)
                        chunk = f.read()
                        pos += len(chunk)
                    if chunk:
                        tracker.feed(chunk.decode("utf-8", errors="replace"))
                except OSError:
                    pass
            stt = tracker.state()
            key = (stt["stage"], stt["step"], stt["vae_tile"] and tuple(stt["vae_tile"]))
            if key != last_state:
                last_state = key
                self.bump()
            if rc is not None:
                break
            if self._cancel.is_set():
                cancelled = True
                self.bump()
                self._kill_tree(proc)
                break
            time.sleep(0.3)
        rt.join(timeout=5)
        rc = proc.poll()
        secs = round(time.time() - t0, 1)
        out = self.current.get("out")

        if cancelled:
            released = self._wait_engine_gone(timeout=20)
            time.sleep(1.5)
            g = metrics.query_gpu() or {}
            info = {"code": "CANCELLED", "engine_exited": released, "vram_used_after_mib": g.get("vram_used_mib")}
            db.execute("UPDATE jobs SET status='cancelled', finished_at=?, seconds=?, error=? WHERE id=?",
                       (db.now(), secs, json.dumps(info), jid))
            log.info("job %s cancelled; engine exited=%s vram=%s", jid, released, g.get("vram_used_mib"))
            return

        image_id = None
        if rc == 0 and out:
            image_id = gallery.import_folder(Path(out), source="studio", job_id=jid)
        if image_id is not None:
            self.current["tracker"].stage = "done"
            db.execute("UPDATE jobs SET status='done', finished_at=?, seconds=?, image_id=? WHERE id=?",
                       (db.now(), secs, image_id, jid))
            if job["kind"] == "benchmark":
                self._record_benchmark(jid, p, image_id)
        else:
            log_text = ""
            if out:
                try:
                    log_text = (Path(out) / "log.txt").read_text(encoding="utf-8", errors="replace")
                except OSError:
                    pass
            err = friendly_error(rc, log_text[-20000:], "\n".join(stdout_lines[-50:]))
            err["exit_code"] = rc
            err["stdout_tail"] = stdout_lines[-12:]
            err["log_tail"] = tracker.errors[-6:]
            db.execute("UPDATE jobs SET status='failed', finished_at=?, seconds=?, error=? WHERE id=?",
                       (db.now(), secs, json.dumps(err), jid))
            if job["kind"] == "benchmark":
                self._record_benchmark(jid, p, None, failed=err)
        try:
            prompt_file.unlink()
        except OSError:
            pass

    def _run_server(self, job: dict, p: dict):
        jid = job["id"]
        out_root = Path(settings.get("output_dir"))
        try:
            runner_mod = cpuvae if p.get("mode") == "cpuvae" else persistent
            res = runner_mod.run_job(jid, p, out_root, self._cancel, self.current["tracker"])
        except InterruptedError:
            res = {"ok": False, "cancelled": True, "seconds": None}
        except Exception as e:                            # noqa: BLE001
            res = {"ok": False, "error": repr(e)[:300], "seconds": None}
        if res.get("out"):
            self.current["out"] = res["out"]
            db.execute("UPDATE jobs SET output_folder=? WHERE id=?", (res["out"], jid))
        if res.get("cancelled"):
            db.execute("UPDATE jobs SET status='cancelled', finished_at=?, seconds=?, error=? WHERE id=?",
                       (db.now(), res.get("seconds"), json.dumps({"code": "CANCELLED"}), jid))
            return
        image_id = gallery.import_folder(Path(res["out"]), source="studio", job_id=jid) if res.get("ok") else None
        if image_id is not None:
            self.current["tracker"].stage = "done"
            db.execute("UPDATE jobs SET status='done', finished_at=?, seconds=?, image_id=? WHERE id=?",
                       (db.now(), res["seconds"], image_id, jid))
            if job["kind"] == "benchmark":
                self._record_benchmark(jid, p, image_id)
        else:
            err = {"code": "ENGINE_FAILED", "detail": res.get("error") or "sd-server", "exit_code": None}
            db.execute("UPDATE jobs SET status='failed', finished_at=?, seconds=?, error=? WHERE id=?",
                       (db.now(), res.get("seconds"), json.dumps(err), jid))
            if job["kind"] == "benchmark":
                self._record_benchmark(jid, p, None, failed=err)

    def _record_benchmark(self, jid, p, image_id, failed=None):
        row = gallery.image_row(image_id) if image_id else None
        run = json.loads(row["run_json"]) if row else {}
        eng = engine_info(p.get("bin_dir"))
        cfg = {"engine_id": p.get("engine_id", "default"), "mode": p.get("mode", "cli"),
               "server_request_index": run.get("server_request_index"), "server_startup_s": run.get("server_startup_s"), "vae_mode": p.get("vae_mode"), "overlap": p.get("overlap", True), "profile": settings.get("profile"),
               "no_throttle": bool(settings.get("engine_no_throttle")),
               "engine_env": run.get("engine_env"), "steps": 8, "cfg": 1.0, "sampler": "euler", "scheduler": "simple"}
        db.execute("INSERT INTO benchmarks(job_id,created_at,width,height,seed,prompt,config,engine,status,seconds,stages,image_id)"
                   " VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                   (jid, db.now(), p["width"], p["height"], p["seed"], p["prompt"], json.dumps(cfg),
                    json.dumps({"package": eng["engine_package"], "packages": eng["packages"], "bin_dir": eng["bin_dir"]}),
                    "failed" if failed else "ok", run.get("seconds"),
                    json.dumps({**(run.get("stages") or {}), "vram_peak_mib": run.get("gpu_memory_used_peak_mib"),
                                "ram_free_min_mib": run.get("ram_free_min_mib")} if run else (failed or {})),
                    image_id))

    def _kill_tree(self, proc: subprocess.Popen):
        try:
            parent = psutil.Process(proc.pid)
            kids = parent.children(recursive=True)
        except psutil.Error:
            kids = []
        for k in kids:
            try:
                k.kill()
            except psutil.Error:
                pass
        try:
            proc.kill()
        except OSError:
            pass
        if os.name == "nt":                               # belt and braces for anything spawned late
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True,
                           creationflags=NO_WINDOW, timeout=15)
        psutil.wait_procs(kids, timeout=15)
        try:
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            pass

    def _wait_engine_gone(self, timeout=20) -> bool:
        end = time.time() + timeout
        while time.time() < end:
            if not self._external_engine_running():
                return True
            time.sleep(0.5)
        return False


runner = JobRunner()

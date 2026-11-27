"""Experimental: keep the model loaded in sd-server.exe and generate through its HTTP API (benchmark only).

The normal path (scripts/generate.py -> sd-cli.exe) is unchanged; this mode exists only to measure what a
persistent server saves. It uses the same fixed recipe (8 steps, cfg 1.0, euler, simple, offload/mmap/eager-load,
flash attention on, legacy VAE, copy overlap on) and writes the same files (image.png, prompt.txt, run.json, log.txt)
so the gallery, the analytics and the pixel comparison work the same way.
"""
from __future__ import annotations

import base64
import importlib.util
import json
import logging
import os
import subprocess
import threading
import time
import urllib.request
from pathlib import Path

import psutil

from .config import LOG_DIR, PROJECT_ROOT, settings
from . import winperf

log = logging.getLogger("zstudio.persistent")
PORT = 7871
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_LOCAL = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _gen_module():
    """scripts/generate.py as a module (stdlib only; main() is not run): reuse its log parser and monitor."""
    spec = importlib.util.spec_from_file_location("zimage_generate", PROJECT_ROOT / "scripts" / "generate.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Server:
    def __init__(self):
        self.proc: subprocess.Popen | None = None
        self.bin_dir: str | None = None
        self.log_path = LOG_DIR / "sd-server.log"
        self.lock = threading.Lock()
        self.started_at = None
        self.requests = 0

    def running(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def stop(self):
        if self.proc is None:
            return
        try:
            for c in psutil.Process(self.proc.pid).children(recursive=True):
                c.kill()
        except psutil.Error:
            pass
        try:
            self.proc.kill()
            self.proc.wait(timeout=15)
        except (OSError, subprocess.TimeoutExpired):
            pass
        log.info("sd-server stopped after %d request(s)", self.requests)
        self.proc = None
        self.requests = 0

    def _alive(self) -> bool:
        try:
            _LOCAL.open("http://127.0.0.1:%d/sdapi/v1/sd-models" % PORT, timeout=2).read()
            return True
        except Exception:
            return False

    def ensure(self, bin_dir: str, cancel: threading.Event) -> None:
        if self.running() and self.bin_dir == bin_dir:
            return
        self.stop()
        gen = _gen_module()
        b = Path(bin_dir)
        exe = b / "sd-server.exe"
        if not exe.is_file():
            raise FileNotFoundError("sd-server.exe not found in %s" % b)
        m = Path(settings.get("models_dir"))
        cmd = [str(exe),
               "--diffusion-model", gen.fwd(m / gen.MODEL_FILES["diffusion"]),
               "--vae", gen.fwd(m / gen.MODEL_FILES["vae"]),
               "--llm", gen.fwd(m / gen.MODEL_FILES["llm"]),
               "--cfg-scale", gen.CFG, "--steps", str(gen.STEPS),
               "--sampling-method", "euler", "--scheduler", "simple",
               "--offload-to-cpu", "--mmap", "--eager-load", "--flash-attn", "on", "-v",
               "--listen-ip", "127.0.0.1", "--listen-port", str(PORT)]
        env = gen.engine_env("legacy", overlap=True)
        env["PATH"] = os.pathsep.join([str(b), env.get("PATH", "")])
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        logf = open(self.log_path, "w", encoding="utf-8", errors="replace")
        log.info("starting sd-server: %s", subprocess.list2cmdline(cmd))
        self.proc = subprocess.Popen(cmd, stdout=logf, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                     cwd=str(b), env=env, shell=False, creationflags=NO_WINDOW)
        if settings.get("engine_no_throttle"):
            winperf.disable_throttling(self.proc.pid)
        self.bin_dir = bin_dir
        self.started_at = time.time()
        end = time.time() + 300
        while time.time() < end:
            if self.proc.poll() is not None:
                raise RuntimeError("sd-server exited with code %s (see studio/logs/sd-server.log)" % self.proc.returncode)
            if cancel.is_set():
                self.stop()
                raise InterruptedError()
            if self._alive():
                log.info("sd-server ready after %.1f s", time.time() - self.started_at)
                return
            time.sleep(0.5)
        self.stop()
        raise TimeoutError("sd-server did not answer within 300 s")

    def log_size(self) -> int:
        try:
            return self.log_path.stat().st_size
        except OSError:
            return 0

    def log_text_from(self, pos: int) -> str:
        try:
            with open(self.log_path, "rb") as f:
                f.seek(pos)
                return f.read().decode("utf-8", errors="replace")
        except OSError:
            return ""

    def txt2img(self, prompt: str, width: int, height: int, seed: int, timeout: float = 900) -> bytes:
        body = {"prompt": prompt, "negative_prompt": "", "width": width, "height": height, "steps": 8,
                "cfg_scale": 1.0, "sampler_name": "euler", "scheduler": "simple", "seed": seed, "batch_size": 1}
        req = urllib.request.Request("http://127.0.0.1:%d/sdapi/v1/txt2img" % PORT, data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
        with _LOCAL.open(req, timeout=timeout) as r:
            data = json.loads(r.read().decode("utf-8"))
        self.requests += 1
        imgs = data.get("images") or []
        if not imgs:
            raise RuntimeError("sd-server returned no image: %s" % str(data)[:300])
        b64 = imgs[0].split(",", 1)[-1]
        return base64.b64decode(b64)


server = Server()


def run_job(jid: int, p: dict, out_root: Path, cancel: threading.Event, tracker) -> dict:
    """One generation through the persistent server. Returns {'ok', 'out', 'seconds', 'error'}."""
    gen = _gen_module()
    bin_dir = p.get("bin_dir") or settings.get("bin_dir")
    t_all = time.time()
    tracker.stage = "loading"
    server.ensure(bin_dir, cancel)
    load_s = round(time.time() - t_all, 1)
    out = out_root / ("%s_server_%s" % (time.strftime("%Y%m%d_%H%M%S"), p.get("name") or "image"))
    out.mkdir(parents=True, exist_ok=True)
    (out / "prompt.txt").write_text(p["prompt"], encoding="utf-8")
    pos = server.log_size()
    mon = gen.Monitor()
    mon.start()
    t0 = time.time()
    result: dict = {}

    def call():
        try:
            result["png"] = server.txt2img(p["prompt"], int(p["width"]), int(p["height"]), int(p["seed"]))
        except Exception as e:  # noqa: BLE001
            result["error"] = repr(e)

    th = threading.Thread(target=call, daemon=True)
    th.start()
    fed = pos
    while th.is_alive():
        chunk = server.log_text_from(fed)
        if chunk:
            fed += len(chunk.encode("utf-8", errors="replace"))
            tracker.feed(chunk)
        if cancel.is_set():
            server.stop()                       # the only way to abort a request
            th.join(timeout=10)
            mon.finish()
            return {"ok": False, "cancelled": True, "out": str(out), "seconds": round(time.time() - t0, 1)}
        th.join(timeout=0.3)
    mon.finish()
    secs = round(time.time() - t0, 1)
    text = server.log_text_from(pos)
    (out / "log.txt").write_text(text, encoding="utf-8")
    if "png" not in result:
        run = {"result": "FAILED", "exit_code": None, "seconds": secs, "error": result.get("error")}
        (out / "run.json").write_text(json.dumps(run, indent=1), encoding="utf-8")
        return {"ok": False, "out": str(out), "seconds": secs, "error": result.get("error")}
    (out / "image.png").write_bytes(result["png"])
    pixel_sha = None
    try:
        import sys
        sys.path.insert(0, str(PROJECT_ROOT / "scripts"))
        import compare as _cmp  # scripts/compare.py
        pixel_sha = _cmp.pixel_sha256(out / "image.png")[0]
    except Exception:
        pass
    stages = gen.parse_log(text)
    run = {"result": "OK", "exit_code": 0, "seconds": secs, "width": int(p["width"]), "height": int(p["height"]),
           "seed": int(p["seed"]), "steps": gen.STEPS, "cfg": float(gen.CFG), "vae_mode": "legacy",
           "vae_mode_requested": "legacy", "engine_mode": "sd-server (persistent, experimental)",
           "server_request_index": server.requests, "server_startup_s": load_s if load_s > 1 else 0.0,
           "engine_env": {k: v for k, v in gen.OVERLAP_ENV.items()}, "image_pixel_sha256": pixel_sha,
           "stages": stages, "gpu_memory_used_peak_mib": mon.vram_peak, "gpu_memory_used_before_mib": mon.baseline,
           "ram_free_min_mib": mon.ram_free_min,
           "command": ["sd-server.exe", "POST /sdapi/v1/txt2img"]}
    (out / "run.json").write_text(json.dumps(run, indent=1), encoding="utf-8")
    return {"ok": True, "out": str(out), "seconds": secs}

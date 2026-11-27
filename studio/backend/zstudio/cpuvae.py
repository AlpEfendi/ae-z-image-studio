"""Reference / maximum-quality decode: the same recipe as generate.py, with the VAE run on the CPU in float32,
in one piece (no tiles, no GPU memory limit). Slow, but it is the reference that docs/MEASUREMENTS.md measures
the GPU VAE paths against. The diffusion part is unchanged (GPU), so for one engine, prompt and seed the latent is
the same and only the VAE decode differs.
"""
from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import psutil

from .config import PROJECT_ROOT, settings
from . import winperf
from .persistent import _gen_module

log = logging.getLogger("zstudio.cpuvae")
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def run_job(jid: int, p: dict, out_root: Path, cancel: threading.Event, tracker) -> dict:
    gen = _gen_module()
    bin_dir = Path(p.get("bin_dir") or settings.get("bin_dir"))
    sd_cli = gen.find_sd_cli(bin_dir)
    if sd_cli is None:
        raise FileNotFoundError("sd-cli.exe not found in %s" % bin_dir)
    out = out_root / ("%s_cpuvae_%s" % (time.strftime("%Y%m%d_%H%M%S"), p.get("name") or "image"))
    out.mkdir(parents=True, exist_ok=True)
    prompt_path = out / "prompt.txt"
    prompt_path.write_text(p["prompt"], encoding="utf-8")
    image = out / "image.png"
    w, h, seed = int(p["width"]), int(p["height"]), int(p["seed"])
    cmd = gen.build_command(sd_cli, settings.get("models_dir"), prompt_path, image, w, h, seed, "legacy")
    cmd.append("--vae-on-cpu")
    (out / "command.txt").write_text(subprocess.list2cmdline(cmd) + "\n", encoding="utf-8")
    env = gen.engine_env("legacy", overlap=True)
    env["PATH"] = os.pathsep.join([str(sd_cli.parent), env.get("PATH", "")])
    mon = gen.Monitor()
    mon.start()
    t0 = time.time()
    tracker.stage = "loading"
    with open(out / "log.txt", "w", encoding="utf-8", errors="replace") as logf:
        proc = subprocess.Popen(cmd, stdout=logf, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                env=env, shell=False, creationflags=NO_WINDOW)
        if settings.get("engine_no_throttle"):
            winperf.disable_throttling(proc.pid)
        pos = 0
        while proc.poll() is None:
            try:
                with open(out / "log.txt", "rb") as f:
                    f.seek(pos)
                    chunk = f.read()
                    pos += len(chunk)
                if chunk:
                    tracker.feed(chunk.decode("utf-8", errors="replace"))
            except OSError:
                pass
            if cancel.is_set():
                try:
                    for c in psutil.Process(proc.pid).children(recursive=True):
                        c.kill()
                except psutil.Error:
                    pass
                proc.kill()
                proc.wait(timeout=15)
                mon.finish()
                return {"ok": False, "cancelled": True, "out": str(out), "seconds": round(time.time() - t0, 1)}
            time.sleep(0.4)
    mon.finish()
    secs = round(time.time() - t0, 1)
    rc = proc.returncode
    text = (out / "log.txt").read_text(encoding="utf-8", errors="replace")
    stages = gen.parse_log(text)
    ok = rc == 0 and image.is_file() and image.stat().st_size > 0
    pixel_sha = None
    if ok:
        try:
            sys.path.insert(0, str(PROJECT_ROOT / "scripts"))
            import compare as _cmp
            pixel_sha = _cmp.pixel_sha256(image)[0]
        except Exception:
            pass
    run = {"result": "OK" if ok else "FAILED", "exit_code": rc, "seconds": secs, "width": w, "height": h, "seed": seed,
           "steps": gen.STEPS, "cfg": float(gen.CFG), "vae_mode": "cpu-f32", "vae_mode_requested": "cpu-f32",
           "engine_mode": "sd-cli, VAE on CPU float32 (reference)",
           "engine_env": {k: env[k] for k in gen.OVERLAP_ENV if k in env}, "image_pixel_sha256": pixel_sha,
           "stages": stages, "gpu_memory_used_peak_mib": mon.vram_peak, "gpu_memory_used_before_mib": mon.baseline,
           "ram_free_min_mib": mon.ram_free_min, "command": cmd}
    (out / "run.json").write_text(json.dumps(run, indent=1), encoding="utf-8")
    log.info("job %s cpu-vae: rc=%s %.1f s", jid, rc, secs)
    return {"ok": ok, "out": str(out), "seconds": secs, "error": None if ok else "exit code %s" % rc}

"""System metrics: nvidia-smi for the GPU, psutil for CPU / RAM / disk. Values that cannot be read are None (N/A)."""
from __future__ import annotations

import collections
import shutil
import subprocess
import threading
import time
from pathlib import Path

import psutil

from .config import settings

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_FIELDS = ["name", "driver_version", "utilization.gpu", "memory.total", "memory.used", "memory.free",
           "temperature.gpu", "power.draw", "power.limit", "clocks.sm"]


def _num(v: str):
    v = v.strip()
    if not v or "N/A" in v or "Not Supported" in v or v.startswith("["):
        return None
    try:
        return float(v)
    except ValueError:
        return v


def query_gpu() -> dict | None:
    exe = shutil.which("nvidia-smi")
    if not exe:
        return None
    try:
        r = subprocess.run([exe, "--query-gpu=" + ",".join(_FIELDS), "--format=csv,noheader,nounits"],
                           capture_output=True, text=True, timeout=8, creationflags=NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode != 0 or not r.stdout.strip():
        return None
    vals = [x.strip() for x in r.stdout.strip().splitlines()[0].split(",")]
    if len(vals) < len(_FIELDS):
        return None
    d = dict(zip(_FIELDS, vals))
    return {
        "name": d["name"], "driver": d["driver_version"],
        "util_pct": _num(d["utilization.gpu"]),
        "vram_total_mib": _num(d["memory.total"]), "vram_used_mib": _num(d["memory.used"]),
        "vram_free_mib": _num(d["memory.free"]),
        "temp_c": _num(d["temperature.gpu"]), "power_w": _num(d["power.draw"]),
        "power_limit_w": _num(d["power.limit"]), "clock_sm_mhz": _num(d["clocks.sm"]),
    }


def query_system() -> dict:
    vm = psutil.virtual_memory()
    out_dir = Path(settings.get("output_dir"))
    try:
        anchor = out_dir if out_dir.exists() else Path(out_dir.anchor or ".")
        du = psutil.disk_usage(str(anchor))
        disk = {"disk_total_gb": round(du.total / 1e9, 1), "disk_free_gb": round(du.free / 1e9, 1)}
    except OSError:
        disk = {"disk_total_gb": None, "disk_free_gb": None}
    return {
        "cpu_pct": psutil.cpu_percent(interval=None),
        "cpu_count": psutil.cpu_count(),
        "ram_total_mib": round(vm.total / 1048576), "ram_used_mib": round((vm.total - vm.available) / 1048576),
        "ram_free_mib": round(vm.available / 1048576), "ram_pct": vm.percent,
        **disk,
    }


class Sampler(threading.Thread):
    """Background sampler; keeps the last 300 samples for the charts."""

    def __init__(self):
        super().__init__(daemon=True, name="metrics")
        self.history: collections.deque = collections.deque(maxlen=300)
        self.latest: dict = {}
        self._stop = threading.Event()
        psutil.cpu_percent(interval=None)

    def run(self):
        while not self._stop.is_set():
            try:
                s = {"t": time.time(), "gpu": query_gpu(), "sys": query_system()}
                self.latest = s
                self.history.append(s)
            except Exception:
                pass
            self._stop.wait(max(1, int(settings.get("monitor_interval_s") or 2)))

    def stop(self):
        self._stop.set()


sampler = Sampler()

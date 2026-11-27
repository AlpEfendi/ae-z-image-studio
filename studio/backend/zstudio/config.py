"""Paths and persistent settings for Z-Image Studio.

All Studio data lives under <project>/studio/. The original project folders (bin/, models/, scripts/, outputs/)
are only read, never modified, except that new generations are written to the output folder by generate.py itself.
"""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path

APP_NAME = "Z-Image Studio"
APP_VERSION = "1.0.0"

STUDIO_DIR = Path(__file__).resolve().parents[2]          # <project>/studio
PROJECT_ROOT = Path(os.environ.get("ZSTUDIO_PROJECT_ROOT", STUDIO_DIR.parent)).resolve()

HOME = Path(os.environ.get("ZSTUDIO_HOME", STUDIO_DIR)).resolve()   # tests point this at a temp folder
DATA_DIR = HOME / "data"
CONFIG_DIR = HOME / "config"
LOG_DIR = HOME / "logs"
THUMB_DIR = HOME / "thumbnails"
FRONTEND_DIST = STUDIO_DIR / "frontend" / "dist"
JOB_DIR = DATA_DIR / "jobs"                                # prompt files handed to generate.py
TRASH_DIR = DATA_DIR / "trash"                             # fallback when the recycle bin is unavailable
EXPORT_DIR = DATA_DIR / "exports"
DB_PATH = DATA_DIR / "studio.db"
SETTINGS_PATH = CONFIG_DIR / "settings.json"
SERVER_STATE = DATA_DIR / "server.json"

GENERATE_SCRIPT = Path(os.environ.get("ZSTUDIO_GENERATE_SCRIPT", PROJECT_ROOT / "scripts" / "generate.py"))

for _d in (DATA_DIR, CONFIG_DIR, LOG_DIR, THUMB_DIR, JOB_DIR, TRASH_DIR, EXPORT_DIR):
    _d.mkdir(parents=True, exist_ok=True)

DEFAULTS: dict = {
    "language": "tr",
    "theme": "dark",
    "default_aspect": "9:16",
    "default_width": 720,
    "default_height": 1280,
    "default_seed_mode": "random",          # random | fixed
    "default_vae_mode": "legacy",
    "profile": "stable",
    "engine_no_throttle": True,             # opt the engine out of Windows 11 power throttling (EcoQoS)
    "output_dir": str(PROJECT_ROOT / "outputs"),
    "models_dir": str(PROJECT_ROOT / "models"),
    "bin_dir": str(PROJECT_ROOT / "bin"),
    "thumbnail_size": 512,
    "jpeg_quality": 92,
    "webp_quality": 90,
    "monitor_interval_s": 2,
    "port": 7860,
    "open_browser": True,
    "app_window": True,
    "export_dir": str(EXPORT_DIR),
}

_LIMITS = {
    "thumbnail_size": (128, 1024),
    "jpeg_quality": (10, 100),
    "webp_quality": (10, 100),
    "monitor_interval_s": (1, 30),
    "port": (1024, 65535),
    "default_width": (256, 2048),
    "default_height": (256, 2048),
}
_CHOICES = {
    "language": ("tr", "en"),
    "theme": ("dark", "light"),
    "default_seed_mode": ("random", "fixed"),
    "default_vae_mode": ("legacy", "auto", "tiled"),
    "profile": ("stable", "performance", "quality", "experimental"),
}


class Settings:
    def __init__(self, path: Path = SETTINGS_PATH):
        self.path = path
        self._lock = threading.Lock()
        self._data = dict(DEFAULTS)
        if path.is_file():
            try:
                stored = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(stored, dict):
                    for k, v in stored.items():
                        if k in DEFAULTS:
                            self._data[k] = v
            except (OSError, ValueError):
                pass

    def all(self) -> dict:
        with self._lock:
            return dict(self._data)

    def get(self, key: str):
        with self._lock:
            return self._data.get(key, DEFAULTS.get(key))

    def validate(self, changes: dict) -> tuple[dict, list[str]]:
        clean, errors = {}, []
        for k, v in changes.items():
            if k not in DEFAULTS:
                errors.append("unknown setting: %s" % k)
                continue
            d = DEFAULTS[k]
            if isinstance(d, bool):
                if not isinstance(v, bool):
                    errors.append("%s must be true/false" % k)
                    continue
            elif isinstance(d, int):
                try:
                    v = int(v)
                except (TypeError, ValueError):
                    errors.append("%s must be a number" % k)
                    continue
                lo, hi = _LIMITS.get(k, (None, None))
                if lo is not None and not lo <= v <= hi:
                    errors.append("%s must be between %d and %d" % (k, lo, hi))
                    continue
                if k in ("default_width", "default_height") and v % 16:
                    errors.append("%s must be a multiple of 16" % k)
                    continue
            elif isinstance(d, str):
                if not isinstance(v, str):
                    errors.append("%s must be text" % k)
                    continue
                v = v.strip()
                if k in _CHOICES and v not in _CHOICES[k]:
                    errors.append("%s must be one of %s" % (k, ", ".join(_CHOICES[k])))
                    continue
                if k.endswith("_dir"):
                    p = Path(v)
                    if not p.is_absolute():
                        errors.append("%s must be an absolute folder path" % k)
                        continue
                    if k in ("models_dir", "bin_dir") and not p.is_dir():
                        errors.append("%s: folder does not exist" % k)
                        continue
            clean[k] = v
        return clean, errors

    def update(self, changes: dict) -> tuple[dict, list[str]]:
        clean, errors = self.validate(changes)
        if errors:
            return self.all(), errors
        with self._lock:
            self._data.update(clean)
            for k in ("output_dir", "export_dir"):
                if k in clean:
                    Path(self._data[k]).mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._data, indent=2, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, self.path)
        return self.all(), []


settings = Settings()

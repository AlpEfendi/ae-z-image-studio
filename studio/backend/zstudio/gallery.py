"""Gallery: import finished runs from the output folder, thumbnails, safe file access.

Original files (image.png, run.json, log.txt, prompt.txt) are never modified. Titles and favourites live in the
Studio database only.
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import threading
import time
from datetime import datetime
from math import gcd
from pathlib import Path

from PIL import Image

from . import db
from .config import THUMB_DIR, TRASH_DIR, settings

log = logging.getLogger("zstudio.gallery")
_thumb_lock = threading.Lock()

KNOWN_RATIOS = ["1:1", "9:16", "16:9", "4:5", "5:4", "2:3", "3:2", "3:4", "4:3"]


def ratio_label(w: int, h: int) -> str:
    if not w or not h:
        return "?"
    best, err = None, 1e9
    for r in KNOWN_RATIOS:
        a, b = (int(x) for x in r.split(":"))
        e = abs(w / h - a / b)
        if e < err:
            best, err = r, e
    if err < 0.02:
        return best
    g = gcd(w, h)
    return "%d:%d" % (w // g, h // g)


def model_name(run: dict) -> str:
    cmd = run.get("command") or []
    for i, a in enumerate(cmd):
        if a == "--diffusion-model" and i + 1 < len(cmd):
            f = Path(str(cmd[i + 1])).name.lower()
            if "z_image_turbo" in f:
                q = f.rsplit("-", 1)[-1].replace(".gguf", "").upper()
                return "Z-Image-Turbo %s" % q
            return Path(cmd[i + 1]).name
    return "Z-Image-Turbo Q8_0"


def folder_time(folder: Path) -> float:
    stamp = "_".join(folder.name.split("_")[:2])
    try:
        return datetime.strptime(stamp, "%Y%m%d_%H%M%S").timestamp()
    except ValueError:
        try:
            return folder.stat().st_mtime
        except OSError:
            return time.time()


def read_run(folder: Path) -> dict | None:
    try:
        return json.loads((folder / "run.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def import_folder(folder: Path, source: str = "import", job_id: int | None = None) -> int | None:
    """Add one finished run to the gallery. Returns the image id, or None when it is not a successful run."""
    folder = folder.resolve()
    img = folder / "image.png"
    run = read_run(folder)
    if not img.is_file() or run is None or run.get("result") != "OK":
        return None
    existing = db.one("SELECT id FROM images WHERE folder=?", (str(folder),))
    if existing:
        if job_id:
            db.execute("UPDATE images SET job_id=?, source=? WHERE id=?", (job_id, source, existing["id"]))
        return existing["id"]
    try:
        prompt = (folder / "prompt.txt").read_text(encoding="utf-8").strip()
    except OSError:
        prompt = ""
    w, h = run.get("width"), run.get("height")
    try:
        with Image.open(img) as im:
            w, h = im.size
    except Exception:
        pass
    return db.execute(
        "INSERT INTO images(folder,title,prompt,width,height,seed,vae_mode,seconds,created_at,file_size,model,run_json,source,job_id)"
        " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (str(folder), None, prompt, w, h, run.get("seed"), run.get("vae_mode"), run.get("seconds"),
         folder_time(folder), img.stat().st_size, model_name(run), json.dumps(run), source, job_id))


def scan(output_dir: str | None = None) -> dict:
    """Import every successful run under the output folder; drop rows whose folder disappeared."""
    root = Path(output_dir or settings.get("output_dir"))
    added = skipped = 0
    if root.is_dir():
        for d in sorted(p for p in root.iterdir() if p.is_dir()):
            if db.one("SELECT id FROM images WHERE folder=?", (str(d.resolve()),)):
                continue
            if import_folder(d) is not None:
                added += 1
            else:
                skipped += 1
    removed = 0
    for r in db.rows("SELECT id, folder FROM images"):
        if not (Path(r["folder"]) / "image.png").is_file():
            db.execute("DELETE FROM images WHERE id=?", (r["id"],))
            removed += 1
    return {"added": added, "skipped_not_ok": skipped, "removed_missing": removed}


def default_title(r: dict, folder: Path) -> str:
    if r.get("source") in ("studio",) and r.get("prompt"):
        words = r["prompt"].split()
        t = " ".join(words[:7])
        return t if len(t) <= 56 else t[:55].rstrip() + "…"
    return folder.name.split("_", 2)[-1].replace("_", " ")


def to_api(r: dict) -> dict:
    run = json.loads(r["run_json"]) if r.get("run_json") else {}
    st = run.get("stages") or {}
    folder = Path(r["folder"])
    return {
        "id": r["id"],
        "title": r["title"] or default_title(r, folder),
        "folder_name": folder.name,
        "prompt": r["prompt"],
        "width": r["width"], "height": r["height"],
        "ratio": ratio_label(r["width"], r["height"]),
        "seed": r["seed"],
        "vae_mode": r["vae_mode"],
        "seconds": r["seconds"],
        "created_at": r["created_at"],
        "file_size": r["file_size"],
        "favorite": bool(r["favorite"]),
        "model": r["model"],
        "source": r["source"],
        "steps": run.get("steps"), "cfg": run.get("cfg"),
        "sampler": "euler", "scheduler": "simple",
        "analytics": {
            "total_s": run.get("seconds"),
            "generate_total_s": st.get("generate_total_s"),
            "text_encode_s": st.get("text_encode_s"),
            "sampling_s": st.get("sampling_s"),
            "vae_decode_s": st.get("vae_decode_s"),
            "vram_peak_mib": run.get("gpu_memory_used_peak_mib"),
            "vram_before_mib": run.get("gpu_memory_used_before_mib"),
            "ram_free_min_mib": run.get("ram_free_min_mib"),
            "vae_tile": st.get("vae_tile"),
            "vae_tiling_fallback": st.get("vae_tiling_fallback"),
            "vae_quality_drop": st.get("vae_quality_drop"),
            "cuda": st.get("cuda"),
            "cudnn_used": st.get("cudnn_used"),
            "copy_overlap_used": st.get("copy_overlap_used"),
            "overlap_fallback_tensors": st.get("overlap_fallback_tensors"),
            "engine_env": run.get("engine_env"),
            "pixel_sha256": run.get("image_pixel_sha256"),
        },
    }


def image_row(image_id: int) -> dict | None:
    return db.one("SELECT * FROM images WHERE id=?", (image_id,))


def image_path(image_id: int) -> Path | None:
    """Path of the original PNG. Only paths recorded by the Studio are served (no user-supplied paths)."""
    r = image_row(image_id)
    if not r:
        return None
    p = Path(r["folder"]) / "image.png"
    return p if p.is_file() else None


def thumbnail(image_id: int) -> Path | None:
    src = image_path(image_id)
    if src is None:
        return None
    size = int(settings.get("thumbnail_size"))
    out = THUMB_DIR / ("%d_%d.webp" % (image_id, size))
    try:
        if out.is_file() and out.stat().st_mtime >= src.stat().st_mtime:
            return out
        with _thumb_lock:                     # the viewer and the filmstrip may ask for the same thumbnail at once
            if out.is_file() and out.stat().st_mtime >= src.stat().st_mtime:
                return out
            with Image.open(src) as im:
                im = im.convert("RGB")
                im.thumbnail((size, size), Image.LANCZOS)
                tmp = out.with_name("%s.%d.tmp" % (out.stem, threading.get_ident()))
                im.save(tmp, "WEBP", quality=82, method=4)
            for _ in range(5):
                try:
                    os.replace(tmp, out)
                    break
                except PermissionError:       # Windows: the old file is being served right now
                    time.sleep(0.2)
            else:
                tmp.unlink(missing_ok=True)
        return out if out.is_file() else None
    except Exception as e:
        log.warning("thumbnail failed for %s: %s", image_id, e)
        return None


def drop_thumbs(image_id: int) -> None:
    for t in THUMB_DIR.glob("%d_*.webp" % image_id):
        try:
            t.unlink()
        except OSError:
            pass


def delete_image(image_id: int) -> dict:
    """Move the run folder to the Windows recycle bin (or the Studio trash folder) and forget it."""
    r = image_row(image_id)
    if not r:
        return {"ok": False, "error": "not_found"}
    folder = Path(r["folder"])
    out_root = Path(settings.get("output_dir")).resolve()
    method = "missing"
    if folder.is_dir():
        # only folders inside the configured output root or recorded by the Studio may be moved
        try:
            folder.resolve().relative_to(out_root)
        except ValueError:
            if not db.one("SELECT id FROM images WHERE folder=?", (str(folder),)):
                return {"ok": False, "error": "outside_output_dir"}
        try:
            from send2trash import send2trash
            send2trash(str(folder))
            method = "recycle_bin"
        except Exception as e:
            log.info("recycle bin unavailable (%s); moving to studio trash", e)
            dest = TRASH_DIR / ("%s_%d" % (folder.name, int(time.time())))
            shutil.move(str(folder), str(dest))
            method = "studio_trash"
    db.execute("DELETE FROM images WHERE id=?", (image_id,))
    drop_thumbs(image_id)
    return {"ok": True, "method": method}

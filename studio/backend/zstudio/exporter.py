"""Export: PNG / JPEG / WebP, optional resize (plain Lanczos resampling, not AI upscaling), optional metadata.

The original image.png is opened read-only and never written.
"""
from __future__ import annotations

import io
import re
from pathlib import Path

from PIL import Image, PngImagePlugin

from . import gallery

FORMATS = {"png": ("PNG", ".png", "image/png"), "jpeg": ("JPEG", ".jpg", "image/jpeg"),
           "webp": ("WEBP", ".webp", "image/webp")}


def _meta_text(img: dict) -> str:
    return ("%s\nSteps: %s, CFG scale: %s, Sampler: euler, Scheduler: simple, Seed: %s, Size: %sx%s, Model: %s, VAE: %s"
            % (img["prompt"], img.get("steps") or 8, img.get("cfg") or 1.0, img["seed"], img["width"], img["height"],
               img["model"], img["vae_mode"]))


def render(image_id: int, fmt: str = "png", quality: int = 92, width: int | None = None, height: int | None = None,
           keep_aspect: bool = True, metadata: bool = True) -> tuple[bytes, str, str]:
    if fmt not in FORMATS:
        raise ValueError("bad_format")
    src = gallery.image_path(image_id)
    row = gallery.image_row(image_id)
    if src is None or row is None:
        raise FileNotFoundError("image")
    info = gallery.to_api(row)
    pil_fmt, ext, mime = FORMATS[fmt]
    quality = max(10, min(100, int(quality)))
    with Image.open(src) as im:
        im.load()
        ow, oh = im.size
        tw, th = width or None, height or None
        if tw or th:
            if keep_aspect:
                if tw and th:
                    s = min(tw / ow, th / oh)
                elif tw:
                    s = tw / ow
                else:
                    s = th / oh
                tw, th = max(1, round(ow * s)), max(1, round(oh * s))
            else:
                tw, th = tw or ow, th or oh
            if not (16 <= tw <= 8192 and 16 <= th <= 8192):
                raise ValueError("bad_size")
            if (tw, th) != (ow, oh):
                im = im.resize((tw, th), Image.LANCZOS)
        if pil_fmt == "JPEG" and im.mode != "RGB":
            im = im.convert("RGB")
        buf = io.BytesIO()
        kw = {}
        text = _meta_text(info)
        if pil_fmt == "PNG":
            if metadata:
                pi = PngImagePlugin.PngInfo()
                pi.add_text("parameters", text)
                pi.add_text("Software", "Z-Image Studio")
                kw["pnginfo"] = pi
            kw["optimize"] = False
        else:
            kw["quality"] = quality
            if metadata:
                ex = Image.Exif()
                ex[0x010E] = text                 # ImageDescription
                ex[0x0131] = "Z-Image Studio"     # Software
                kw["exif"] = ex.tobytes()
            if pil_fmt == "WEBP":
                kw["method"] = 4
            else:
                kw["optimize"] = True
                kw["subsampling"] = 0 if quality >= 90 else 2
        im.save(buf, pil_fmt, **kw)
    base = re.sub(r"[^A-Za-z0-9_-]+", "_", info["title"]).strip("_")[:40] or "image"
    return buf.getvalue(), "%s_%d%s" % (base, image_id, ext), mime


def export_many(ids: list[int], folder: str, **opts) -> dict:
    dest = Path(folder)
    if not dest.is_absolute():
        raise ValueError("folder_not_absolute")
    dest.mkdir(parents=True, exist_ok=True)
    done, failed = [], []
    for i in ids:
        try:
            data, name, _ = render(int(i), **opts)
            target = dest / name
            n = 1
            while target.exists():
                target = dest / ("%s_%d%s" % (target.stem.rsplit("__", 1)[0], n, target.suffix))
                n += 1
            target.write_bytes(data)
            done.append(str(target))
        except Exception as e:
            failed.append({"id": i, "error": str(e)})
    return {"folder": str(dest), "written": done, "failed": failed}


def pick_folder() -> str | None:
    """Native Windows folder dialog (PowerShell, fixed script, no user input on the command line)."""
    import os
    import subprocess
    if os.name != "nt":
        return None
    script = ("Add-Type -AssemblyName System.Windows.Forms;"
              "$d = New-Object System.Windows.Forms.FolderBrowserDialog;"
              "$d.ShowNewFolderButton = $true;"
              "$f = New-Object System.Windows.Forms.Form; $f.TopMost = $true;"
              "if ($d.ShowDialog($f) -eq [System.Windows.Forms.DialogResult]::OK) { [Console]::OutputEncoding=[Text.Encoding]::UTF8; Write-Output $d.SelectedPath }")
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-STA", "-Command", script], capture_output=True,
                           timeout=600, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        out = r.stdout.decode("utf-8", errors="replace").strip()
        return out or None
    except (OSError, subprocess.SubprocessError):
        return None


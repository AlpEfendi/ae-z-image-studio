"""Picture comparison for engine tests: PSNR and absolute differences (Pillow only, no numpy)."""
from __future__ import annotations

import io
import math

from PIL import Image, ImageChops, ImageStat

from . import gallery


def _pair(a: int, b: int):
    pa, pb = gallery.image_path(a), gallery.image_path(b)
    if pa is None or pb is None:
        raise FileNotFoundError("image")
    ia, ib = Image.open(pa).convert("RGB"), Image.open(pb).convert("RGB")
    if ia.size != ib.size:
        raise ValueError("size_mismatch")
    return ia, ib


def metrics(a: int, b: int) -> dict:
    ia, ib = _pair(a, b)
    diff = ImageChops.difference(ia, ib)
    st = ImageStat.Stat(diff)
    mse = sum(st.sum2) / (3 * ia.size[0] * ia.size[1])
    mean_abs = sum(st.mean) / 3
    max_abs = max(hi for _, hi in st.extrema)
    identical = max_abs == 0
    psnr = None if identical else round(10 * math.log10(255 ** 2 / mse), 2)
    hist = diff.convert("L").histogram()
    total = ia.size[0] * ia.size[1]
    changed = total - hist[0]
    over8 = sum(hist[9:])
    return {"a": a, "b": b, "width": ia.size[0], "height": ia.size[1], "identical": identical,
            "psnr_db": psnr, "mean_abs": round(mean_abs, 3), "max_abs": max_abs,
            "pixels_changed_pct": round(100 * changed / total, 2), "pixels_over_8_pct": round(100 * over8 / total, 3)}


def diff_png(a: int, b: int, gain: int = 8) -> bytes:
    """Amplified absolute difference (gain x), on a black background: bright means different."""
    ia, ib = _pair(a, b)
    diff = ImageChops.difference(ia, ib).point(lambda v: min(255, v * gain))
    diff.thumbnail((1024, 1024))
    buf = io.BytesIO()
    diff.save(buf, "PNG")
    return buf.getvalue()

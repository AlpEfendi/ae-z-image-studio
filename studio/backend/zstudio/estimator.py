"""Generation time estimate from this device's own finished runs (run.json 'seconds').

Method: runs at the exact same size -> median. Otherwise a power-law fit t = a * megapixels^b over the per-size
medians (needs two or more distinct sizes). Only runs with the same VAE mode count. The answer says how many runs
it rests on and whether it interpolates or extrapolates; it is an estimate, never a promise.
"""
from __future__ import annotations

import json
import math
from statistics import median

from . import db


def _samples(vae_mode: str) -> dict[tuple[int, int], list[float]]:
    out: dict[tuple[int, int], list[float]] = {}
    for r in db.rows("SELECT width,height,seconds,vae_mode,run_json FROM images WHERE seconds IS NOT NULL"):
        if (r["vae_mode"] or "legacy") != vae_mode:
            continue
        try:
            run = json.loads(r["run_json"] or "{}")
        except ValueError:
            run = {}
        if run.get("result") != "OK":
            continue
        out.setdefault((r["width"], r["height"]), []).append(float(r["seconds"]))
    return out


def estimate(width: int, height: int, vae_mode: str = "legacy") -> dict:
    data = _samples(vae_mode)
    n_runs = sum(len(v) for v in data.values())
    key = (width, height)
    if key in data:
        v = data[key]
        return {"seconds": round(median(v), 1), "method": "same_size", "runs": len(v), "total_runs": n_runs,
                "confidence": "high" if len(v) >= 2 else "medium"}
    # same pixel count, rotated
    if (height, width) in data:
        v = data[(height, width)]
        return {"seconds": round(median(v), 1), "method": "rotated_size", "runs": len(v), "total_runs": n_runs,
                "confidence": "medium"}
    pts = [((w * h) / 1e6, median(v)) for (w, h), v in data.items() if v]
    if len(pts) < 2:
        return {"seconds": None, "method": "insufficient_data", "runs": n_runs, "total_runs": n_runs,
                "confidence": "none"}
    xs = [math.log(p) for p, _ in pts]
    ys = [math.log(t) for _, t in pts]
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    sxx = sum((x - mx) ** 2 for x in xs)
    if sxx == 0:
        return {"seconds": None, "method": "insufficient_data", "runs": n_runs, "total_runs": n_runs,
                "confidence": "none"}
    b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx
    a = my - b * mx
    mp = width * height / 1e6
    t = math.exp(a + b * math.log(mp))
    lo, hi = min(p for p, _ in pts), max(p for p, _ in pts)
    inside = lo <= mp <= hi
    return {"seconds": round(t, 1), "method": "interpolated" if inside else "extrapolated", "runs": n_runs,
            "total_runs": n_runs, "sizes": len(pts), "confidence": "medium" if inside else "low",
            "exponent": round(b, 2)}


def history() -> list[dict]:
    """Per-size medians for charts."""
    out = []
    for mode in ("legacy", "auto", "tiled"):
        for (w, h), v in sorted(_samples(mode).items(), key=lambda kv: kv[0][0] * kv[0][1]):
            out.append({"width": w, "height": h, "vae_mode": mode, "runs": len(v), "median_s": round(median(v), 1),
                        "min_s": round(min(v), 1), "max_s": round(max(v), 1)})
    return out

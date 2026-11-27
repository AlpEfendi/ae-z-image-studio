"""Live progress from the sd-cli verbose log (written by generate.py to <run>/log.txt).

Only facts the engine prints are reported: the stage, the sampling step (k/N from the engine's own progress bar),
the engine's own seconds-per-step, and the VAE tile counter. No invented percentages.

Stage order in the real log (stable-diffusion.cpp, verified against outputs/*/log.txt):
  loading diffusion model / llm / vae  ->  'loading tensors completed'
  'sampling using Euler method'  ->  text encoding  ->  'get_learned_condition completed'
  progress bar '| 1/8 - 9.90s/it'  ...  'sampling completed, taking 74.93s'
  'decoding 1 latents'  ->  (tile bar '| 3/9 -')  ->  'decode_first_stage completed'
  'save result image 0 to ... (success)'
"""
from __future__ import annotations

import re

STAGES = ("queued", "preparing", "loading", "text_encoding", "sampling", "vae_decoding", "saving", "done")

_RE_BAR = re.compile(r"\|\s*(\d+)/(\d+)\s*-\s*([0-9.]+)\s*(s/it|it/s)")
_RE_BAR_END = re.compile(r"\|\s*(\d+)/(\d+)\s*-")
_RE_TIME = re.compile(r"(get_learned_condition|sampling|decode_first_stage|generate_image) completed(?: in|, taking) ([0-9.]+)\s*(ms|s)\b")
_SPLIT = re.compile(r"\r\n|\r|\n|\x1b\[K")


class ProgressTracker:
    """Feed raw log text (any chunk size); read .state()."""

    def __init__(self, steps: int = 8):
        self.steps = steps
        self.stage = "preparing"
        self.step = 0
        self.step_rate = None          # seconds per sampling step, as printed by the engine
        self.vae_tile = None           # (done, total) when the VAE decodes in tiles
        self.times: dict[str, float] = {}
        self.errors: list[str] = []
        self.notes: list[str] = []
        self._buf = ""
        self.lines: list[str] = []     # last log lines for the live log panel

    def feed(self, chunk: str) -> None:
        if not chunk:
            return
        data = self._buf + chunk
        parts = _SPLIT.split(data)
        self._buf = parts.pop()        # incomplete tail
        for line in parts:
            self._line(line)
        # progress bars are not newline-terminated until the bar finishes; peek at the tail too
        if self._buf:
            self._bar(self._buf)

    def _line(self, line: str) -> None:
        s = line.strip()
        if not s:
            return
        self.lines.append(s[:400])
        if len(self.lines) > 400:
            del self.lines[:100]
        if "loading diffusion model" in s or "loading llm" in s or "loading vae" in s or "loading tensors" in s:
            if self.stage in ("preparing", "loading"):
                self.stage = "loading"
        if "loading tensors completed" in s or "sampling using" in s:
            if self.stage in ("preparing", "loading"):
                self.stage = "text_encoding"
        if "get_learned_condition completed" in s:
            self.stage = "sampling"
        if "decoding" in s and "latents" in s:
            self.stage = "vae_decoding"
        if "decode_first_stage completed" in s or "save result image" in s:
            self.stage = "saving"
        if "VAE decode ran out of memory" in s:
            self.notes.append("vae_tiling_fallback")
        m = _RE_TIME.search(s)
        if m:
            v = float(m.group(2)) / (1000.0 if m.group(3) == "ms" else 1.0)
            self.times[m.group(1)] = round(v, 2)
        if s.startswith("[E]") or "failed:" in s or "CUDNN_STATUS" in s or "out of memory" in s.lower():
            self.errors.append(s[:300])
            if len(self.errors) > 30:
                del self.errors[:10]
        self._bar(s)

    def _bar(self, s: str) -> None:
        bars = _RE_BAR.findall(s)
        if not bars:
            ends = _RE_BAR_END.findall(s)
            bars = [(a, b, None, None) for a, b in ends]
        if not bars:
            return
        k, n, rate, unit = bars[-1]
        k, n = int(k), int(n)
        if self.stage == "sampling" and n == self.steps:
            self.step = max(self.step, k)
            if rate:
                r = float(rate)
                self.step_rate = r if unit == "s/it" else (1.0 / r if r > 0 else None)
        elif self.stage == "vae_decoding":
            self.vae_tile = (k, n)

    def state(self) -> dict:
        return {
            "stage": self.stage,
            "step": self.step,
            "steps": self.steps,
            "step_rate_s": round(self.step_rate, 2) if self.step_rate else None,
            "vae_tile": list(self.vae_tile) if self.vae_tile else None,
            "times": dict(self.times),
        }


def friendly_error(exit_code, log_text: str, stdout_text: str = "") -> dict:
    """Map a failed run to a short, human explanation. Returns {code, title_key, detail}."""
    t = (log_text or "") + "\n" + (stdout_text or "")
    low = t.lower()
    if "cudnn conv2d f32 failed" in low or "cudnn_status_execution_failed" in low:
        return {"code": "VAE_CUDNN", "detail": "cuDNN conv2d F32 failed (CUDNN_STATUS_EXECUTION_FAILED)"}
    if "missing model file" in low:
        return {"code": "MODEL_MISSING", "detail": _first(t, "missing model file")}
    if "sd-cli.exe not found" in low:
        return {"code": "ENGINE_MISSING", "detail": _first(t, "sd-cli.exe not found")}
    if "must be a multiple of 16" in low:
        return {"code": "BAD_SIZE", "detail": _first(t, "must be a multiple of 16")}
    if "the prompt is empty" in low:
        return {"code": "EMPTY_PROMPT", "detail": ""}
    if "out of memory" in low or "cudaerrormemoryallocation" in low or "cannot make enough memory" in low:
        return {"code": "OOM", "detail": _first(t, "memory")}
    if exit_code in (3221226505, -1073740791):
        return {"code": "ENGINE_CRASH", "detail": "exit code %s (0xC0000409)" % exit_code}
    return {"code": "ENGINE_FAILED", "detail": "exit code %s" % exit_code}


def _first(text: str, needle: str) -> str:
    for line in text.splitlines():
        if needle.lower() in line.lower():
            return line.strip()[:300]
    return ""

"""Stand-in for scripts/generate.py in tests (no GPU). Same arguments, same stdout lines, same files,
log lines copied from a real sd-cli run. FAKE_MODE env: ok (default) | cudnn | slow."""
import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--prompt-file")
ap.add_argument("--width", type=int)
ap.add_argument("--height", type=int)
ap.add_argument("--seed", type=int)
ap.add_argument("--vae")
ap.add_argument("--name")
ap.add_argument("--out")
ap.add_argument("--models-dir")
ap.add_argument("--bin-dir")
ap.add_argument("--no-overlap", action="store_true")
a = ap.parse_args()
mode = os.environ.get("FAKE_MODE", "ok")
delay = float(os.environ.get("FAKE_DELAY", "0.05"))
out = Path(a.out) / ("%s_%s" % (time.strftime("%Y%m%d_%H%M%S"), a.name))
n = 1
while out.exists():
    out = Path(a.out) / ("%s_%s_%d" % (time.strftime("%Y%m%d_%H%M%S"), a.name, n))
    n += 1
out.mkdir(parents=True)
prompt = Path(a.prompt_file).read_text(encoding="utf-8")
(out / "prompt.txt").write_text(prompt, encoding="utf-8")
print("%dx%d seed=%d steps=8 -> %s" % (a.width, a.height, a.seed, out))
print("Started (VAE mode: %s). Log: %s" % (a.vae, out / "log.txt"))
child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)"]) if mode == "slow" else None
lines = [
    "[I] loading diffusion model from 'models/z_image_turbo-Q8_0.gguf' --- diffusion_engine.cpp:693",
    "[I] loading tensors completed, taking 0.63s --- model_loader.cpp:1453",
    "[I] sampling using Euler method --- request.cpp:478",
    "[I] get_learned_condition completed, taking 1.67s --- image.cpp:662",
]
with open(out / "log.txt", "w", encoding="utf-8") as log:
    for l in lines:
        log.write(l + "\n"); log.flush(); time.sleep(delay)
    for k in range(1, 9):
        log.write("  |=====>    | %d/8 -   2.10s/it\x1b[K" % k); log.flush()
        time.sleep(delay * (40 if mode == "slow" else 1))
    log.write("\n[I] sampling completed, taking 16.80s --- image.cpp:1037\n[I] decoding 1 latents --- image.cpp:687\n")
    log.flush(); time.sleep(delay)
    if mode == "cudnn":
        log.write("E:\\b\\ggml-cuda\\conv2d.cu:40: cuDNN conv2d F32 failed: CUDNN_STATUS_EXECUTION_FAILED\n")
        log.flush()
        (out / "run.json").write_text(json.dumps({"result": "FAILED", "exit_code": 3221226505}), encoding="utf-8")
        print("FAILED: sd-cli exit code 3221226505.")
        sys.exit(1)
    log.write("[I] decode_first_stage completed, taking 5.03s --- image.cpp:757\n"
              "[I] generate_image completed in 23.5s --- image.cpp:1227\n"
              "[I] save result image 0 to 'x' (success) --- main.cpp:508\n")
from PIL import Image
Image.new("RGB", (a.width, a.height), (40, 60, 90)).save(out / "image.png")
run = {"result": "OK", "exit_code": 0, "seconds": 24.0, "width": a.width, "height": a.height, "seed": a.seed,
       "steps": 8, "cfg": 1.0, "vae_mode": a.vae, "vae_mode_requested": a.vae,
       "engine_env": {"SD_PREFETCH_THREAD": "1"},
       "stages": {"text_encode_s": 1.67, "sampling_s": 16.8, "vae_decode_s": 5.03, "generate_total_s": 23.5,
                  "cuda": True, "vae_tiling_fallback": False, "vae_quality_drop": False, "copy_overlap_used": True},
       "gpu_memory_used_peak_mib": 5000, "ram_free_min_mib": 30000,
       "command": ["sd-cli.exe", "--diffusion-model", "models/z_image_turbo-Q8_0.gguf"]}
(out / "run.json").write_text(json.dumps(run), encoding="utf-8")
print("IMAGE_OK %s" % (out / "image.png"))

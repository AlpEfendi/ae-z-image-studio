"""Check the model and engine files for setup-studio.bat. Reads only; never downloads or changes anything.

Model files are checked by size against models.lock.json (fast). A full sha256 check is available in the original
project: python scripts/setup.py --dry-run
"""
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main():
    ok = True
    try:
        lock = json.loads((ROOT / "models.lock.json").read_text(encoding="utf-8"))
        expected = {m["name"]: m.get("bytes") for m in lock.get("models", [])}
    except (OSError, ValueError):
        expected = {"z_image_turbo-Q8_0.gguf": None, "Qwen3-4B-Instruct-2507-Q8_0.gguf": None, "ae.safetensors": None}
    for name, size in expected.items():
        p = ROOT / "models" / name
        if not p.is_file():
            print("  [EKSIK]  models/%s" % name)
            ok = False
        elif size and p.stat().st_size != size:
            print("  [UYARI]  models/%s boyutu beklenenden farkli (%d / %d bayt)" % (name, p.stat().st_size, size))
            ok = False
        else:
            print("  [TAMAM]  models/%s (%.2f GB)" % (name, p.stat().st_size / 1e9))
    for name in ("sd-cli.exe", "stable-diffusion.dll", "ggml-cuda.dll", "cudart64_12.dll"):
        p = ROOT / "bin" / name
        print("  [%s]  bin/%s" % ("TAMAM" if p.is_file() else "EKSIK", name))
        ok &= p.is_file()
    gen = ROOT / "scripts" / "generate.py"
    print("  [%s]  scripts/generate.py" % ("TAMAM" if gen.is_file() else "EKSIK"))
    ok &= gen.is_file()
    smi = shutil.which("nvidia-smi")
    print("  [%s]  nvidia-smi%s" % ("TAMAM" if smi else "UYARI", "" if smi else " bulunamadi (GPU metrikleri N/A gorunecek)"))
    if not ok:
        print("\nBazi dosyalar eksik veya farkli. Modelleri yeniden indirmek icin orijinal kurulumu kullanin:")
        print("  python scripts\\setup.py --dry-run")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

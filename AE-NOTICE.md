# AE Z-Image Studio — notice

AE Z-Image Studio (by Alp Efendi) is a desktop interface and setup program for the
**z-image-turbo-pascal-4gb** project by alexturkey: <https://github.com/alexturkey/z-image-turbo-pascal-4gb>.

- The original project (scripts, patches, engine build recipe, documentation) is licensed under the Apache License 2.0;
  see `LICENSE` and `NOTICE` in this folder. The setup program downloads it with `git clone` and does not change it.
- The AE files added next to it are `studio/`, `engines/`, `AE Z-Image Studio.exe`, `setup-studio.bat`,
  `start-studio.bat`, `stop-studio.bat`, `create-shortcut.bat`, `build-desktop-app.bat` and this file.
  Copyright 2026 Alp Efendi, licensed under the Apache License 2.0 (the same license text as `LICENSE`).
  Source: <https://github.com/AlpEfendi/ae-z-image-studio>.
- The AE engines (`engines/sm120`, `engines/turing-ada`) are built from stable-diffusion.cpp `32d516c` and ggml `d803c23`
  (MIT) with this project's `patches/`. They contain NVIDIA CUDA runtime and cuBLAS DLLs, redistributed under the
  NVIDIA CUDA Toolkit End User License Agreement (<https://docs.nvidia.com/cuda/eula/>).
- Model files are downloaded from Hugging Face by the original `scripts/setup.py`, under their own licenses
  (see `THIRD_PARTY.md`). NVIDIA cuDNN is downloaded from NVIDIA only on GTX 10 (Pascal) cards and only if you keep it ticked.

Measured results: GTX 1050 Ti 4 GB (original project) and RTX 5060 Laptop 8 GB (AE sm_120 engine).
Every other card is not tested.

---

AE Z-Image Studio (Alp Efendi), alexturkey'nin **z-image-turbo-pascal-4gb** projesi için bir masaüstü arayüzü ve kurulum programıdır.
Orijinal proje Apache 2.0 lisanslıdır (`LICENSE`, `NOTICE`); kurulum programı onu `git clone` ile indirir ve değiştirmez.
AE dosyaları da Apache 2.0 lisanslıdır, telif hakkı 2026 Alp Efendi; kaynak: <https://github.com/AlpEfendi/ae-z-image-studio>.
AE motorları NVIDIA CUDA çalışma zamanı ve cuBLAS DLL'lerini NVIDIA CUDA lisansı altında içerir. Modeller Hugging Face'ten
kendi lisanslarıyla indirilir. Ölçülen kartlar: GTX 1050 Ti 4 GB ve RTX 5060 Laptop 8 GB; diğer kartlar test edilmedi.

<p align="center"><img src="images/logo.png" width="96" alt="AE Z-Image Studio logo"></p>

<h1 align="center">AE Z-Image Studio</h1>
<p align="center"><b>by Alp Efendi</b> · Local, offline text-to-image for Windows and NVIDIA cards, built on Z-Image-Turbo</p>
<p align="center"><a href="#türkçe">Türkçe</a> · <a href="#english">English</a></p>

<p align="center"><img src="images/studio-generate-en.png" width="900" alt="AE Z-Image Studio main screen"></p>

---

## Türkçe

AE Z-Image Studio, [alexturkey/z-image-turbo-pascal-4gb](https://github.com/alexturkey/z-image-turbo-pascal-4gb) projesinin (Apache 2.0) üstüne kurulan, kendi penceresinde açılan bir masaüstü uygulamasıdır. Görseller tamamen senin bilgisayarında üretilir. İnternet yalnızca kurulumda gerekir, hesap ya da bulut kullanılmaz.

### Özellikler
- Kendi penceresinde açılan Windows uygulaması (Rust + Tauri, WebView2), tarayıcı gerekmez
- Türkçe ve İngilizce arayüz, koyu ve açık tema
- Üretim kuyruğu, galeri, favoriler ve prompt kütüphanesi
- Canlı ilerleme: model yükleme, metin kodlama, sampling (8 adımın her biri), VAE çözme
- Her görselin seed, süre, GPU bellek zirvesi ve aşama dağılımı
- Tek tıkla tam ekran görüntüleme; PNG, JPEG ve WebP dışa aktarma
- Sistem performansı ve benchmark sayfaları; bu cihazda test edilmiş boyutlar işaretlenir

### Ekranlar

<table>
<tr>
<td align="center" width="50%"><b>Görsel Üret</b><br><img src="images/studio-generate-tr.png" alt="Görsel Üret"></td>
<td align="center" width="50%"><b>Galeri</b><br><img src="images/studio-gallery.png" alt="Galeri"></td>
</tr>
<tr>
<td align="center" width="50%"><b>Üretim Kuyruğu</b><br><img src="images/studio-queue-tr.png" alt="Üretim Kuyruğu"></td>
<td align="center" width="50%"><b>Favoriler</b><br><img src="images/studio-favorites-tr.png" alt="Favoriler"></td>
</tr>
<tr>
<td align="center" width="50%"><b>Prompt Kütüphanesi</b><br><img src="images/studio-prompts-tr.png" alt="Prompt Kütüphanesi"></td>
<td align="center" width="50%"><b>Sistem Performansı</b><br><img src="images/studio-system-tr.png" alt="Sistem Performansı"></td>
</tr>
<tr>
<td align="center" width="50%"><b>Benchmark Merkezi</b><br><img src="images/studio-benchmark-tr.png" alt="Benchmark Merkezi"></td>
<td align="center" width="50%"><b>Ayarlar</b><br><img src="images/studio-settings-tr.png" alt="Ayarlar"></td>
</tr>
<tr>
<td align="center" width="50%"><b>Hakkında</b><br><img src="images/studio-about-tr.png" alt="Hakkında"></td>
</tr>
</table>

### Kurulum
1. [Releases](https://github.com/AlpEfendi/ae-z-image-studio/releases) sayfasından `AE.Z-Image.Studio.Setup.exe` dosyasını indir (yaklaşık 4 MB).
2. Çalıştır. Program kod imzalı olmadığı için Windows SmartScreen uyarı verebilir: "Ek bilgi" ve ardından "Yine de çalıştır". Dosyanın değişmediğini kontrol etmek için PowerShell'de `Get-FileHash ".\AE.Z-Image.Studio.Setup.exe"` çalıştır ve çıkan değeri sürüm sayfasındaki `SHA256SUMS.txt` ile karşılaştır.
3. Sihirbaz bilgisayarını tanır (GPU, VRAM, sürücü, CPU, RAM) ve kartına uygun motoru seçer.
4. Kurulum yerini seç. Proje bu klasörün içine `z-image-turbo-pascal-4gb` adıyla kurulur. Orijinal projeyi daha önce kurduysan o klasörü seç: eksikler tamamlanır, dosyaların korunur. Modelleri zaten indirdiysen klasörünü göster, yeniden indirilmez.
5. "Kur" butonuna bas. Kurulum şu adımları kendisi yapar:
   - Git, Python 3.10+ ve Visual C++ eksikse kurar.
   - Orijinal projeyi git ile kurar.
   - Modelleri orijinal `setup.py` ile indirir ve sha256 ile doğrular.
   - Motoru ve arayüzü bu reponun sürümünden indirir ve sha256 ile doğrular.
   - Ayarları kartına göre yapar.
   - İstersen bir test görseli üretir.
   - Masaüstü kısayolunu oluşturur ve uygulamayı açar.

<p align="center"><img src="images/setup-welcome.png" width="440" alt="Kurulum: karşılama"> <img src="images/setup-location.png" width="440" alt="Kurulum yeri"></p>

**Kurulum programının içinde model veya motor yoktur, hepsi internetten indirilir:**

| Ne | Boyut | Kaynak |
|---|---|---|
| Modeller (Z-Image-Turbo Q8_0, Qwen3-4B Q8_0, VAE) | ≈ 11,2 GB | Hugging Face, orijinal `models.lock.json` ile |
| Motor | 0,5–1,4 GB | bu reponun sürümü (RTX), orijinal proje (Pascal) |
| Arayüz | ≈ 3 MB | bu reponun sürümü |
| Python paketleri | — | PyPI, `studio\.venv` içine |

En az 14 GB boş alan gerekir. Modeller SSD'de olmalıdır.

### Hangi kart, hangi motor

| Kart | Motor | Durum |
|---|---|---|
| RTX 50 serisi (compute 12.x) | AE `sm120` (CUDA 13.5) | RTX 5060 Laptop 8 GB üzerinde ölçüldü |
| RTX 20 / 30 / 40, GTX 16 (compute 7.5–8.9) | AE `turing-ada` (CUDA 13.5) | **bu kartlarda test edilmedi** |
| Pascal 4 GB (GTX 1050 Ti vb., compute 6.1) | orijinal projenin motoru | orijinal projede GTX 1050 Ti 4 GB üzerinde ölçüldü |
| Daha eski kartlar, NVIDIA olmayan kartlar | — | desteklenmiyor |

Pascal kartlarda orijinal `setup.py` NVIDIA cuDNN'i de indirir (NVIDIA lisansıyla, yaklaşık 367 MiB). Sihirbaz bunu kurulumdan önce lisans adresiyle birlikte söyler ve kutuyu kaldırarak atlayabilirsin.
RTX motorları için CUDA 13 destekleyen bir NVIDIA sürücüsü (580 veya üstü) gerekir. Sihirbaz bunu kontrol eder.
RTX 20/30/40 kartında denediysen sonucu bir issue ile paylaşırsan tabloya eklerim.

### Ölçümler

| Sistem | 768×1344, 8 adım |
|---|---|
| RTX 5060 Laptop 8 GB, i7-13700HX, 64 GB RAM | 23,5 s |
| GTX 1050 Ti 4 GB laptop, 16 GB RAM (orijinal proje) | 188–193 s |

Ayarlar her kartta aynıdır: 8 adım, CFG 1.0, Euler, Simple, negatif prompt yok. Model 8 adımlık damıtılmış bir modeldir.

### Kaldırma
Kurulum klasörünü (`...\z-image-turbo-pascal-4gb`) ve "AE Z-Image Studio" kısayollarını (masaüstü ve Başlat menüsü) sil. Program kayıt defterine ya da sistem PATH'ine bir şey yazmaz. Sihirbaz eksik olan Git veya Python'u kurduysa onlar sistemde kalır.

### Kaynaktan derleme
Bu repo yalnızca AE dosyalarını içerir (`studio/`, `engines/`, kök dizindeki `.bat` dosyaları). Bunlar orijinal projenin klonunun üstünde, aynı klasör düzeniyle çalışır. Kurulum programı da tam olarak bunu yapar. Elle kurmak için önce `git clone https://github.com/alexturkey/z-image-turbo-pascal-4gb.git` ile orijinal projeyi indir, sonra bu reponun dosyalarını aynı klasörün içine kopyala.
Rust, Node.js ve CUDA 13.5 gerekir. Masaüstü uygulaması `build-desktop-app.bat` ile, motorlar `engines\build-sm120.bat` ve `engines\build-turing-ada.bat` ile derlenir. Kurulum programını ve sürüm dosyalarını `studio\installer\make-release.ps1` üretir; ayrıntılar `studio/installer/README.md` dosyasında.

### Lisans ve teşekkür
- AE Z-Image Studio: Apache 2.0, telif hakkı 2026 Alp Efendi (`LICENSE`, `NOTICE`)
- Orijinal proje: [alexturkey/z-image-turbo-pascal-4gb](https://github.com/alexturkey/z-image-turbo-pascal-4gb), Apache 2.0
- Motor: stable-diffusion.cpp ve ggml (MIT), orijinal projenin yamalarıyla
- Model: Z-Image-Turbo (Tongyi-MAI), ayrıca Qwen3-4B; lisansları ilgili model sayfalarında
- Motor zip'lerindeki NVIDIA CUDA DLL'leri NVIDIA CUDA Toolkit EULA kapsamında dağıtılır
- Ayrıntılar: `AE-NOTICE.md`

---

## English

AE Z-Image Studio is a desktop app with its own window, built on top of [alexturkey/z-image-turbo-pascal-4gb](https://github.com/alexturkey/z-image-turbo-pascal-4gb) (Apache 2.0). Pictures are made entirely on your own PC. You need the internet only for the install; there is no account and no cloud.

### Features
- A Windows app with its own window (Rust + Tauri, WebView2); no browser needed
- English and Turkish interface, dark and light theme
- Generation queue, gallery, favorites and a prompt library
- Live progress: model loading, text encoding, sampling (each of the 8 steps), VAE decoding
- Seed, time, GPU memory peak and a stage breakdown for every picture
- Click a picture to view it full screen; export to PNG, JPEG or WebP
- System performance and benchmark pages; sizes tested on this device are marked

### Screens

<table>
<tr>
<td align="center" width="50%"><b>Generate</b><br><img src="images/studio-generate-en.png" alt="Generate"></td>
<td align="center" width="50%"><b>Gallery</b><br><img src="images/studio-gallery-en.png" alt="Gallery"></td>
</tr>
<tr>
<td align="center" width="50%"><b>Queue</b><br><img src="images/studio-queue-en.png" alt="Queue"></td>
<td align="center" width="50%"><b>Favorites</b><br><img src="images/studio-favorites-en.png" alt="Favorites"></td>
</tr>
<tr>
<td align="center" width="50%"><b>Prompt Library</b><br><img src="images/studio-prompts-en.png" alt="Prompt Library"></td>
<td align="center" width="50%"><b>System Performance</b><br><img src="images/studio-system-en.png" alt="System Performance"></td>
</tr>
<tr>
<td align="center" width="50%"><b>Benchmark Center</b><br><img src="images/studio-benchmark-en.png" alt="Benchmark Center"></td>
<td align="center" width="50%"><b>Settings</b><br><img src="images/studio-settings-en.png" alt="Settings"></td>
</tr>
<tr>
<td align="center" width="50%"><b>About</b><br><img src="images/studio-about-en.png" alt="About"></td>
</tr>
</table>

### Install
1. Download `AE.Z-Image.Studio.Setup.exe` (about 4 MB) from [Releases](https://github.com/AlpEfendi/ae-z-image-studio/releases).
2. Run it. The program is not code-signed, so Windows SmartScreen may warn you: click "More info", then "Run anyway". To check that the file was not changed, run `Get-FileHash ".\AE.Z-Image.Studio.Setup.exe"` in PowerShell and compare the value with `SHA256SUMS.txt` on the release page.
3. The wizard checks your PC (GPU, VRAM, driver, CPU, RAM) and picks the engine for your card.
4. Choose a folder. The project is installed inside it as `z-image-turbo-pascal-4gb`. If you already installed the original project, choose that folder: missing parts are added and your files are kept. If you already have the models, point to their folder and they are not downloaded again.
5. Click "Install". The setup does these steps itself:
   - Installs Git, Python 3.10+ and Visual C++ if they are missing.
   - Gets the original project with git.
   - Downloads the models with the original `setup.py` and checks their sha256.
   - Downloads the engine and the interface from this repository's release and checks their sha256.
   - Sets the settings for your card.
   - Makes a test picture, if you want one.
   - Creates a desktop shortcut and opens the app.

<p align="center"><img src="images/setup-welcome.png" width="440" alt="Setup: welcome"> <img src="images/setup-location.png" width="440" alt="Setup: install location"></p>

**The setup program contains no models or engines; everything is downloaded:**

| What | Size | Source |
|---|---|---|
| Models (Z-Image-Turbo Q8_0, Qwen3-4B Q8_0, VAE) | ≈ 11.2 GB | Hugging Face, pinned by the original `models.lock.json` |
| Engine | 0.5–1.4 GB | this repository's release (RTX), the original project (Pascal) |
| Interface | ≈ 3 MB | this repository's release |
| Python packages | — | PyPI, into `studio\.venv` |

You need at least 14 GB of free space. Keep the models on an SSD.

### Which card gets which engine

| Card | Engine | Status |
|---|---|---|
| RTX 50 series (compute 12.x) | AE `sm120` (CUDA 13.5) | measured on RTX 5060 Laptop 8 GB |
| RTX 20 / 30 / 40, GTX 16 (compute 7.5–8.9) | AE `turing-ada` (CUDA 13.5) | **not tested on these cards** |
| Pascal 4 GB (GTX 1050 Ti etc., compute 6.1) | the original project's engine | measured by the original project on GTX 1050 Ti 4 GB |
| Older cards, non-NVIDIA cards | — | not supported |

On Pascal cards the original `setup.py` also downloads NVIDIA cuDNN (under NVIDIA's license, about 367 MiB). The wizard says so, with the license address, before the install, and you can skip it by unticking the box.
The RTX engines need an NVIDIA driver with CUDA 13 support (580 or newer). The wizard checks this.
If you try it on an RTX 20/30/40 card, please share the result in an issue and I will add it to the table.

### Measurements

| System | 768×1344, 8 steps |
|---|---|
| RTX 5060 Laptop 8 GB, i7-13700HX, 64 GB RAM | 23.5 s |
| GTX 1050 Ti 4 GB laptop, 16 GB RAM (original project) | 188–193 s |

The settings are the same on every card: 8 steps, CFG 1.0, Euler, Simple, no negative prompt. The model is a distilled 8-step model.

### Uninstall
Delete the install folder (`...\z-image-turbo-pascal-4gb`) and the "AE Z-Image Studio" shortcuts (desktop and Start menu). The program writes nothing to the registry or to the system PATH. If the wizard installed Git or Python because they were missing, they stay on the system.

### Build from source
This repository holds only the AE files (`studio/`, `engines/`, the `.bat` files in the root). They work on top of a clone of the original project, with the same folder layout, and that is exactly what the setup program does. To set it up by hand, get the original project with `git clone https://github.com/alexturkey/z-image-turbo-pascal-4gb.git`, then copy this repository's files into that folder.
You need Rust, Node.js and CUDA 13.5. Build the desktop app with `build-desktop-app.bat`, and the engines with `engines\build-sm120.bat` and `engines\build-turing-ada.bat`. `studio\installer\make-release.ps1` builds the setup program and the release files; see `studio/installer/README.md`.

### License and credits
- AE Z-Image Studio: Apache 2.0, Copyright 2026 Alp Efendi (`LICENSE`, `NOTICE`)
- Original project: [alexturkey/z-image-turbo-pascal-4gb](https://github.com/alexturkey/z-image-turbo-pascal-4gb), Apache 2.0
- Engine: stable-diffusion.cpp and ggml (MIT), with the original project's patches
- Models: Z-Image-Turbo (Tongyi-MAI) and Qwen3-4B; their licenses are on the model pages
- The NVIDIA CUDA DLLs in the engine zips are redistributed under the NVIDIA CUDA Toolkit EULA
- Details: `AE-NOTICE.md`

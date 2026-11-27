# AE Z-Image Studio (by Alp Efendi)

**Local AI Image Generation** — Z-Image-Turbo için tamamen yerel, çevrimdışı çalışan web arayüzü.
Mevcut çalışan motoru (`bin/sd-cli.exe`) ve `scripts/generate.py` betiğini kullanır; motor, DLL ve model dosyalarına dokunmaz.

## Kullanım (Windows)

| Dosya | Ne yapar |
|---|---|
| `setup-studio.bat` | Python'u kontrol eder, `studio\.venv` içinde izole ortam kurar (sistem Python'u değişmez), arayüzü derler (Node.js varsa; yoksa hazır derlenmiş `frontend\dist` kullanılır), model/motor dosyalarını **indirmeden** doğrular, isteğe bağlı masaüstü kısayolu oluşturur. |
| `start-studio.bat` | Studio'yu arka planda başlatır, sağlık kontrolü yapar, hazır olunca tarayıcıyı açar. Zaten çalışıyorsa ikinci örneği başlatmaz, sadece tarayıcıyı açar. |
| `build-desktop-app.bat` | Masaüstü uygulamasını derler (Rust + Tauri, `studio\desktop`). Depo klasörüne `AE Z-Image Studio.exe` koyar. Exe çift tıklanınca Studio kendi penceresinde (WebView2) açılır; konsol penceresi açılmaz. Sunucuyu uygulama başlattıysa pencere kapanınca durdurur, bu sırada çalışan üretim ve kuyruk da iptal edilir. `start-studio.bat` ile başlatılmış bir Studio açık kalır. Gerekenler: Rust (`winget install Rustlang.Rustup`) ve Node.js. |
| `studio\installer\make-release.ps1` | Başka bilgisayarlar için kurulum programını (`AE Z-Image Studio Setup.exe`, ~4 MB) ve GitHub sürümüne yüklenecek dosyaları (`ae-studio.zip`, `engine-sm120.zip`, `engine-turing-ada.zip`) `studio\installer\dist\` altında üretir. Ayrıntı: `studio/installer/README.md`. |
| `stop-studio.bat` | Studio'yu güvenli kapatır: çalışan üretimi iptal eder, `sd-cli.exe` bitene kadar bekler. Yalnızca `studio\data\server.json` içinde kayıtlı ve komut satırı bu Studio'nun `run_server.py` dosyası olan işlemi sonlandırır. |

Adres: `http://127.0.0.1:7860` (port doluysa 7861–7899 arasında boş bir port seçilir ve konsolda yazılır).
Sunucu yalnızca `127.0.0.1` adresine bağlanır; başka cihazlardan erişilemez.

## Mimari

```
studio/
├── backend/            FastAPI + uvicorn (Python, izole .venv)
│   ├── zstudio/
│   │   ├── app.py          HTTP API + SSE (/api/events) + arayüz dosyaları
│   │   ├── engine.py       sıralı kuyruk, generate.py çağrısı, iptal (süreç ağacı), tek-inference garantisi
│   │   ├── logparse.py     sd-cli log'undan gerçek aşama / adım takibi
│   │   ├── gallery.py      outputs/ içe aktarma, thumbnail, güvenli silme (Geri Dönüşüm Kutusu)
│   │   ├── exporter.py     PNG / JPEG / WebP, yeniden boyutlandırma, metadata
│   │   ├── estimator.py    bu cihazın run.json kayıtlarından süre tahmini
│   │   ├── metrics.py      nvidia-smi + psutil
│   │   ├── db.py           SQLite (studio/data/studio.db)
│   │   └── config.py       kalıcı ayarlar (studio/config/settings.json)
│   ├── run_server.py   launcher.py   verify.py   requirements.txt
├── frontend/           React + TypeScript + Vite + Tailwind + Lucide (dist/ hazır derlenmiş)
├── tests/              pytest (GPU gerektirmez; tests/fake_generate.py motorun yerine geçer)
├── data/  config/  logs/  thumbnails/   (çalışma anında oluşur, git'e girmez)
```

### Üretim akışı
1. `POST /api/generate` → iş(ler) SQLite kuyruğuna yazılır; rastgele seed **arka uçta** seçilir.
2. Tek işçi iş parçacığı işi alır, promptu UTF-8 dosyaya yazar ve
   `python -u scripts/generate.py --prompt-file … --width … --height … --seed … --vae legacy --out … --name …`
   komutunu `shell=False` argüman listesiyle çalıştırır.
3. `generate.py`'nin yazdığı `<run>/log.txt` canlı okunur: model yükleme → metin kodlama → sampling (`k/8`, motorun kendi sn/adım değeri) → VAE decoding (parça sayacı) → kaydetme. Sahte yüzde yoktur; kesin bilgi olmayan aşamalarda belirsiz ilerleme çubuğu gösterilir.
4. Bitince `run.json` okunur ve görsel galeriye eklenir. Hata olursa log'dan kullanıcı dostu bir açıklama üretilir (ör. cuDNN VAE hatası).
5. İptal: `generate.py` ve alt süreci `sd-cli.exe` birlikte sonlandırılır (`psutil` + `taskkill /T /F`), `sd-cli.exe` kapandığı doğrulanır ve iptal sonrası VRAM değeri kaydedilir.
6. Komut satırından başlatılmış bir `sd-cli.exe` çalışıyorsa Studio bekler; aynı anda iki inference çalışmaz.

## Testler

```bat
studio\.venv\Scripts\python -m pip install pytest httpx
studio\.venv\Scripts\python -m pytest studio\tests -q
```

## Bilinen sınırlamalar
- Steps (8), CFG (1.0), sampler (Euler), scheduler (Simple) `generate.py` içinde sabittir; arayüzde yalnızca bilgi olarak gösterilir.
- Negative prompt, img2img, LoRA, ControlNet, inpainting yok (bu model/motor yapılandırmasında doğrulanmadı).
- `auto` VAE modu bu cihazda `CUDNN_STATUS_EXECUTION_FAILED` ile başarısız oldu; varsayılan ve güvenli mod `legacy`. Diğer modlar yalnızca **Experimental** profilde açılır.
- Her üretim modeli yeniden yükler. `sd-server.exe` ile kalıcı sunucu ayrı bir araştırma/benchmark aşamasıdır.
- Yeniden boyutlandırma klasik Lanczos örneklemedir; AI upscale değildir.

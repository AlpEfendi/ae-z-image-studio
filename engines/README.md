# engines/ — deneysel motorlar

Bu klasör, çalışan motoru (`bin/`) **değiştirmeden** yeni motor derlemelerini denemek içindir.

| Dosya | Ne yapar |
|---|---|
| `build-sm120.bat` | stable-diffusion.cpp `32d516c` + ggml `d803c23` kaynaklarını indirir, depodaki `patches/` yamalarını uygular ve RTX 50 serisi (Blackwell, `sm_120`) için **cuDNN olmadan** derler. Sonuç: `engines\sm120\bin\` |

Gerekenler: Git, CMake, Ninja, Visual Studio Build Tools (C++ x64), CUDA Toolkit (12.8 veya üstü; bu bilgisayarda 13.2 kurulu). Eksik araç varsa betik kurulum komutlarını yazar ve durur; kendisi bir şey kurmaz.

Derleme bitince Studio → **Benchmark Merkezi** → *Motor* seçiminden `sm120` seçilip aynı prompt ve seed ile test edilir. Yeni motor ancak görsel kalitesi (piksel karşılaştırması) ve hızı ölçülüp geçerse **Ayarlar → Motor klasörü** ile kullanılmalıdır.

Not: `ggml/0002` ve `ggml/0003` yamaları Pascal için yazılmıştır; Blackwell'de seçilmeyebilir veya stok çekirdeklerden yavaş olabilir. Ölçülmeden hız iddiasında bulunulmaz.

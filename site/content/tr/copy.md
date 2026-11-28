# Kopyala

Bu, Lean topluluğuna öneri olarak sunulan deneysel bir proje: oyun, araçlar, haritalar, notlar ve bu site. Henüz hiçbir şey yayımlanmadı. Kod için Apache Lisansı 2.0, metin, resim ve haritalar için CC BY 4.0 düşünüyoruz; böylece herkes değiştirebilir, kendi dünyalarını tasarlayabilir ya da sistemin tamamını bizsiz çalıştırabilir. Ama koşulları önce toplulukla birlikte belirlemek istiyoruz. O zamana kadar okuyun, kendi bilgisayarınızda deneyin ve bir şeyi yeniden kullanmadan önce lütfen sorun.

Kaynak herkese açık bir depoda: {{site.repo_url}}

## Üç katman, bize ait sunucu yok

| Katman | Ne | Bizde ne tutuluyor |
|---|---|---|
| Bu site | durağan dosyalar: oyun, haritalar, notlar, manifesto | hiçbir şey (barındırıcı erişim kayıtları tutar; bkz. [Gizlilik](privacy.html)) |
| Yerel kit | kendi bilgisayarınızdaki depo: Lean, Mathlib, rank araçları, oyun ve onun denetim sunucusu | hiçbir şey |
| Bulut kiti | kendiniz kiraladığınız bir makinede çok büyük derlemeler için bir betik | hiçbir şey: hesap, anahtarlar ve fatura sizin |

## Kendi bilgisayarınızda

Ölçümlerin çoğu sıradan bir bilgisayara sığar (Mathlib'in derlenmiş dosyaları için birkaç GB disk).

1. **Depoyu alın:** yukarıdaki adresten `git clone` ile.
2. **Lean'i kurun:** Lean'in sürüm yöneticisi [elan](https://github.com/leanprover/elan) ile. Sisteminize uygun sürüm dosyasını elan'ın sürümler sayfasından indirin, SHA-256 değerini denetleyin ve `elan-init`'i çalıştırın. İnternetten gelen bir betiği doğrudan kabuğa aktarmanızı önermiyoruz. Deponun `lean-toolchain` dosyası Lean sürümünü belirtir, elan da onu indirir.
3. **Mathlib'i alın:** depoda `lake exe cache get` (Mathlib'in derlenmiş dosyaları önbellekten), ardından `lake build`.
4. **Yerelde oynayın:** `python3 tools/serve.py` (Windows'ta `py -3 tools/serve.py`) çalıştırıp yazdığı adresi açın. Yerel kopya kayıtlarınızı kendi tarayıcınızda tutar.
5. **Ölçün:** `MathRank.lean` ve kardeş dosyaları `#math_rank`, `#place_edges` ve `#place_modules` komutlarını içerir; her dosyanın başı nasıl çalıştırılacağını söyler. `world/` içindeki Python araçları bunların çıktısını dünyalara, haritalara ve baskın tahtalarına çevirir; her birinin testleri var (`python3 -m unittest`).
6. **Oyundan ispat denetleyin:** çalışma tezgâhının Check düğmesi küçük bir denetim sunucusuyla konuşur (`server/`, API `docs/specs/play-api-1.md` içinde). Lean işlerini ağı olmayan ayrı bir kullanıcı olarak, zaman ve bellek sınırlarıyla, Linux'ta ya da Windows'ta WSL içinde çalıştırır.
7. **Bu siteyi derleyin:** `python3 tools/demo_site.py build --out ../mathrpg-site`. Yeni bir sonuç, `site/notes/` altında yeni bir klasördür (`data.json` ve `note.md`); `python3 tools/notes.py check` onu denetler.

## Bulutta, kendi hesabınızla

Bazı formalleştirmeler normal bir bilgisayar için fazla büyük. Örneğin Riemann hipotezi formalleştirmesini yalnızca yüklemek yaklaşık 18 GB bellek istedi ([derleme notu](../notes/2026-11-25-rh-main-build/tr.html)). Böyle derlemeler için:

- **Kendi hesabınızı açın:** Linux makinelerini saatlik kiralayan bir bulut sağlayıcısında, örneğin RunPod ya da Scaleway'de, ve makineyi kendiniz başlatın. Hiçbir sağlayıcıyla bağımız yok, hizmetlerini yeniden satmıyoruz; hesabınızı, anahtarlarınızı ya da ödemelerinizi hiçbir zaman görmüyoruz.
- **Betiği çalıştırın:** depodaki betiği o makinede. Betik Lean'i elan'ın sürüm dosyasından kurar, projeyi sabitlenen commit'te kendi deposundan indirir (onun hiçbir dosyasını biz dağıtmıyoruz), derler ve aynı rank komutlarını çalıştırır. Derleme notu komutların tam listesini veriyor.
- **Önce tahmin edin, sayacı izleyin, iş bitince makineyi durdurun.** Sağlayıcınız sizi kendi fiyatlarıyla doğrudan faturalandırır. Verdiğimiz her tahmin yalnızca bir tahmindir.

İki kitin adım adım kılavuzları yazılıyor; deponun `docs/` klasöründe olacak.

## Değiştirin ve bize söyleyin

Bir ölçümde, metinde ya da haritada hata bulursanız ya da yeni bir rotayla bir rank rekorunu düşürürseniz lütfen depo üzerinden bize bildirin. Düzeltmeler memnuniyetle karşılanır.

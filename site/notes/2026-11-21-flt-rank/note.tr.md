# Rekor

Imperial College London'daki FLT projesi, Fermat'nın Son Teoremi'nin bir ispatını Lean'de formalleştiriyor. Projenin teorem ifadesi `PNat.pow_add_pow_ne_pow`. Sabitlenen commit'teki proje ortamında:

- `PNat.pow_add_pow_ne_pow` rank **{{results.rank}}** üzerinde duruyor; en uzun zinciri {{results.chain_length}} yerden oluşuyor.
- Ortamdaki en yüksek rank {{results.max_rank}}. Ortamda {{results.constants}} sabit var: {{results.places}} yer, {{results.members}} üye, {{results.plumbing}} tesisat ve {{results.ground}} zemin. Rank hesabı {{results.rank_pass_seconds}} saniye sürdü.
- Ölçek için aynı ortamda: ikinci dereceden karşılıklılık {{results.mathlib_landmarks.legendreSym.quadratic_reciprocity}}, ara değer teoremi {{results.mathlib_landmarks.intermediate_value_Icc}} (FLT kendi Mathlib sürümünü sabitliyor, bu yüzden bu değerler başka ortamlardakinden biraz farklı).

# Bitmemiş bir ispat

Proje bitmedi; rank bugün var olan üzerinden ölçülüyor. Teorem {{results.realm}} yerlik bir diyarın üzerinde duruyor. Bunların {{results.land}} tanesi üç standart aksiyoma kadar ispatlı. Teoremin kendisi dahil geri kalan {{results.assumed_places}} yer henüz değil: {{results.open_sorry_places}} tanesi doğrudan `sorry`'ye (henüz ispatlanmamış bir adım) ya da ek bir aksiyoma dayanıyor, kalanlar da bunların üzerinde duruyor. Projenin tamamında {{results.project_flagged}} yer doğrudan `sorry`'ye ya da projenin "1980'lerde bilinen" sonuçlar için koyduğu yer tutucu aksiyoma dayanıyor ve {{results.project_assumed}} yer böyle bir yere bağlı.

Oyunda bu açık yerler baskın tahtasıdır: herkesin Lean'de üstlenebileceği görevler.

**Rank kuralı.** Bu sayfadaki ranklar {{results.rank_rule}} ile ölçüldü; kurallar ve sürümleri depodaki `rank/RULES.md` dosyasında. 28 Kasım 2026'dan beri Mathlib'in `List`, `Option`, `Char` ve üç başka çekirdek baş altındaki kendi lemmaları yer sayılıyor (kural v2); MathRPG'nin Mathlib tablosunda ikinci dereceden karşılıklılık artık 154. rankta. FLT ortamı yeniden ölçülmedi: bu bilgisayarda aksiyom sütunuyla tam geçiş bir saatten uzun sürüyor.

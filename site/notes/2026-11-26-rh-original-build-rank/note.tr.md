# Ne ölçüldü

Depoda iki sürüm var: Lean topluluğunun temizlediği `main` ve gönderinin tam yayımlandığı hali olan `40e56bab` commit'i. `main`'in rankı önceki bir notta. Burada özgün sürüm var.

- Derleniyor: {{results.modules}} modül, {{results.jobs}} derleme işi, {{results.errors}} hata; 32 çekirdekli bir makinede {{results.build_wall}}.
- `#print axioms riemannHypothesis` yalnızca `propext`, `Classical.choice` ve `Quot.sound` gösteriyor: `sorry` yok, ek aksiyom yok.
- Teoremi bildiren modül {{results.modules}} modülün {{results.theorem_module_imports}} tanesini içe aktarıyor; yani daha kısa bir derleme yoktu, ağacın tamamı gerekiyor.

# Rank

- `riemannHypothesis` **{{results.rank}}**. rankta duruyor; temizlenmiş `main`'de {{results.rank_main_pin}}.
- Ortamda {{results.constants}} sabit ve {{results.places}} yer var.
- Temizlik modüllerin yaklaşık üçte ikisini kaldırdı (175.187'den yaklaşık 60.000'e), ama ispatın derinliğini yalnızca iki adım değiştirdi.
- Ölçek için: cebirin temel teoremi burada da `main`'deki gibi {{results.mathlib_landmarks.Complex.exists_root}}. Kuadratik karşılıklılık {{results.mathlib_landmarks.legendreSym.quadratic_reciprocity}}, `main`'de 84; çünkü iki sürüm farklı Mathlib commit'leri kullanıyor.

Bu ölçüm zincirini ayrıca yazmadı; main sürümünün zinciri 25 Kasım notuyla, haritası 27 Kasım notunda, ikisi de yazarının izniyle yayımlanıyor. Formalleştirmenin hâlâ serbest bir lisansı yok.

**Rank kuralı.** Bu sayfadaki ranklar {{results.rank_rule}} ile ölçüldü; kurallar ve sürümleri depodaki `rank/RULES.md` dosyasında. 28 Kasım 2026'dan beri Mathlib'in `List`, `Option`, `Char` ve üç başka çekirdek baş altındaki kendi lemmaları yer sayılıyor (kural v2). MathRPG'nin Mathlib tablosunda ikinci dereceden karşılıklılık artık 84 yerine 154. rankta. Bu ortam artık var olmayan bir makinede çalıştı, bu yüzden yeniden ölçülmedi.

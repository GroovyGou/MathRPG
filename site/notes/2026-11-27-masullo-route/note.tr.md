# İkinci bir rota

20 Kasım 2026'da Alessandro Maria Masullo, genelleştirilmiş Riemann hipotezini kendine ait bir yoldan, Connes tarzı bir iz formülüyle ispatladığını söyleyen 940 sayfalık bir taslak yayımladı. Yazarı taslağın bitmediğini söylüyor. Ryan McCorvie'nin yürüttüğü açık bir proje onu sayfa sayfa Lean'e çeviriyor. İspatlanamayan bir adım, ispatı olmayan adlandırılmış bir önerme (`sorry`) olarak bırakılıyor.

MathRPG böyle bir adıma **sis** diyor: önermesi haritada olan, altındaki yolu ise olmayan bir yer. Sisin içinden geçen bir rota yine de ölçülebilir. Rankı o zaman bir **alt sınırdır**, çünkü sisin altında kalan her şey yalnızca derinlik ekleyebilir.

# Ne ölçüldü

- Formalleştirme derleniyor: {{results.build_jobs}} iş, {{results.build_errors}} hata, tek bir bilgisayarda {{results.build_minutes_local}} dakika.
- `riemannHypothesis` üç standart aksiyomun yanında `sorryAx`'a da dayanıyor; proje de bunu söylüyor.
- Rotada tam bir sis yeri var: `traceFormula_exteriorZeros` (Teorem 12.5.1.1), {{results.fog_place_rank}}. rankta. Onu doğrudan kullanan tek yer taslağın ana iddiası, {{results.fog_place_user_rank}}. rankta. Proje bu adımın Lean'de ana iddiaya denk olduğunu gösterdi.
- `riemannHypothesis` **{{results.rank_lower_bound}}. rankta ya da daha yukarıda**.
- En uzun zincir sisin içinden geçmiyor. Hecke L-fonksiyonlarının devamı ve Dedekind zeta fonksiyonunun toplanabilirliği üzerinden Mathlib'in sayı cisimleri geometrisine iniyor. İz formülünün kendi derinliği sisin arkasında kalıyor.

# İlk rotanın yanında

| | Masullo rotası (sisli) | Alpöge, main sürümü |
|---|---|---|
| `riemannHypothesis` rankı | {{results.rank_lower_bound}} ya da daha fazla | {{results.alpoge_main_rank}} |
| üzerinde durduğu yer sayısı | {{results.closure_places}} | {{results.alpoge_main_closure_places}} |
| bunların formalleştirmeye ait olanları | {{results.closure_own_places}} | çoğu |

Bugün yazıldığı haliyle ikinci rota, neredeyse tamamı Mathlib'e ait, yaklaşık on altı kat daha az yerin üzerinde duruyor. Ama en zor adımı eksik. Rank ve büyüklük yazılanı ölçer, doğru olanı değil. Sis kalktığında bu not yeniden ölçülecek.

Bu proje MathRPG ile aynı Lean ve Mathlib sürümünü kullanıyor. Bu yüzden aynı kuralla (v1) ölçüldüğünde Mathlib yerleri o sırada MathRPG'nin kendi haritasındaki ranklarla birebir aynıydı: cebirin temel teoremi {{results.mathlib_landmarks.Complex.exists_root}}, kuadratik karşılıklılık {{results.mathlib_landmarks.legendreSym.quadratic_reciprocity}}.

**Rank kuralı.** Bu sayfadaki ranklar {{results.rank_rule}} ile ölçüldü; kurallar ve sürümleri depodaki `rank/RULES.md` dosyasında. 28 Kasım 2026'dan beri Mathlib'in `List`, `Option`, `Char` ve üç başka çekirdek baş altındaki kendi lemmaları yer sayılıyor (kural v2). MathRPG'nin Mathlib tablosunda ikinci dereceden karşılıklılık artık 84 yerine 154. rankta. Bu rota yeniden ölçülmedi: yeniden çalıştırma ve haritaları bir saatten uzun sürüyor.

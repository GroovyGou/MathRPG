# Rank ne demek

MathRPG'de bir Lean kütüphanesinin her bildirimi bir **yer**dir. Bazı bildirimler kendi başına yer değildir: mantık ve Lean'in kendi düzeneği *zemin*dir; bir yapının kurucusu ve izdüşümleri o yerin *üyeleri*dir; örnekler (instance) ve üretilmiş adlar *tesisat*tır ve büzülerek atılır. Bir yerin **rankı**, zemine kadar üzerinde durduğu en uzun yer zincirinin uzunluğudur: hiçbir şeye dayanmıyorsa 0, yoksa altındaki en yüksek ranktan bir fazlası. Rank soyut bir teoremin değil, bir kütüphanenin belirli bir sürümünün özelliğidir.

# Rekor

Riemann hipotezi formalleştirmesinin ortamında (`Main` modülü ve içe aktardığı her şey, Mathlib dahil):

- `riemannHypothesis` rank **{{results.rank}}** üzerinde duruyor; en uzun zinciri, ifadenin kendisi dahil {{results.chain_length}} yerden oluşuyor.
- Bu ortamdaki en yüksek rank {{results.max_rank}}.
- Ortamda {{results.constants}} sabit var: {{results.places}} yer, {{results.members}} üye, {{results.plumbing}} tesisat ve {{results.ground}} zemin. Rank hesabı {{results.rank_pass_seconds}} saniye sürdü.
- Ölçek için aynı ortamdaki üç Mathlib teoremi: cebirin temel teoremi (`Complex.exists_root`) {{results.mathlib_landmarks.Complex.exists_root}}, ikinci dereceden karşılıklılık {{results.mathlib_landmarks.legendreSym.quadratic_reciprocity}}, ara değer teoremi {{results.mathlib_landmarks.intermediate_value_Icc}}.

Bir rota, aynı ifadenin başka bir ispatıdır. `riemannHypothesis`'e daha düşük bir rankta ulaşan bir rota rekoru düşürür ve böyle bir iddiayı herkes aynı komutla denetleyebilir.

Zincirin kendisi, yazarının izniyle bu notla birlikte yayımlanıyor: `rh-main-chain.txt` yerlerini yukarıdan aşağı, her satırda bir yer ve rankıyla veriyor. Formalleştirmenin hâlâ serbest bir lisansı yok, bu yüzden dosyalarından hiçbiri burada yok. Haritası 27 Kasım notunda.

**Rank kuralı.** Bu sayfadaki ranklar {{results.rank_rule}} ile ölçüldü; kurallar ve sürümleri depodaki `rank/RULES.md` dosyasında. 28 Kasım 2026'dan beri Mathlib'in `List`, `Option`, `Char` ve üç başka çekirdek baş altındaki kendi lemmaları yer sayılıyor (kural v2). MathRPG'nin Mathlib tablosunda ikinci dereceden karşılıklılık artık 84 yerine 154. rankta. Bu ortam artık var olmayan bir makinede çalıştı, bu yüzden yeniden ölçülmedi.

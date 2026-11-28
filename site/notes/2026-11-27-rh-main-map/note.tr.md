# Haritanın tamamı

Main sürümündeki `riemannHypothesis` kendine ait bir dünyanın üzerinde duruyor: {{results.places}} yer ve {{results.edges}} "üzerinde durur" kenarı. Burada hepsi yerine konuldu. Yükseklik, MathRPG'nin her yerinde olduğu gibi, rank. Zeminde iki yer, üzerinde durdukları yer kümeleri çok örtüşüyorsa birbirine yakın düşüyor (Jaccard metriği).

# Nasıl yerleştirildi

- Her yerin kapanışı {{results.minhash_k}} sayılık bir MinHash imzasıyla özetleniyor ve imzalar rank katmanları boyunca yukarı taşınıyor. Bu, tek bir bilgisayarda yaklaşık {{results.signature_minutes}} dakika sürdü.
- Zemin, rastgele seçilmiş {{results.pivots}} pivotla pivot MDS'ten geliyor (tohum {{results.pivot_seed}}).
- Küçük dünyalarda kullandığımız yöntem, pivotları birbirinden olabildiğince uzak seçmek, burada çöküyor. Bütün bir kütüphanede çiftlerin {{results.share_pairs_at_d_1}} kadarı hiçbir yeri paylaşmıyor (uzaklık tam 1), ve en uzağı seçme kuralı hep böyle yerleri buluyor. Yerleşim o zaman çöküyor.
- Zeminin uzaklıkları ne kadar koruduğu, ortak bir şeyi olan örnek çiftlerde ölçüldü (Spearman): bütün yerlerde {{results.spearman_all_pairs_d_below_1}}, 50. ranktan yukarıda {{results.spearman_rank_50_up_d_below_1}}, 150. ranktan yukarıda {{results.spearman_rank_150_up_d_below_1}}. Haritanın yüksek, derin kısmı en sadık çiziliyor.

# Ne gösteriyor

Yukarıdan bakınca yerler bir halka oluşturuyor. {{results.chain_rank}}. ranktaki en uzun zincir, Mathlib yerlerinin durduğu mavi uçtan başlıyor ve tırmandıkça halkanın etrafında dolanıyor. Halka çoğunlukla bir daireye bükülmüş derinlik: 25 ranklık her bandın ortalama açısı rankla birlikte düzenli biçimde dönüyor (rank 0–24'te yaklaşık −142°, 150–174'te 7°, 325–349'da −80°; bu pindeki kütüphanenin 1.010.172 yerinin ağırlık merkezi etrafında dairesel ortalama), merkeze uzaklık ise hemen hemen aynı kalıyor. Yerler çoğunlukla benzer derinlikteki yerlerle temel paylaşıyor; iki boyutlu bir yerleşim de böyle tek yönlü bir değişimi bir eğriye büker. Bu, çok boyutlu ölçeklemenin bilinen bir etkisi (at nalı etkisi). Yani halkanın etrafında ilerlemek çoğunlukla derinleşmek demek; halkanın enine ise aynı derinlikte olup farklı şeylerin üzerinde duran yerler birbirinden ayrılıyor. İkinci rotanın, Masullo'nunkinin, haritasında {{results.masullo_map_places}} yer var (`riemannHypothesis` ve GRH önermesi birlikte); harita aynı günün notunda.

Resimler yazarının izniyle gösteriliyor; formalleştirmenin hâlâ serbest bir lisansı yok. Koordinat dosyası (15 MB) sitede yok; aşağıdaki komutlar onu yeniden üretir.

# Zirvede yürüyün

Haritanın tepesi oyunda bir dünya olarak da var: [zirveyi açın](../../game/web/world3d/index.html?scene=rh). İçinde `riemannHypothesis`'in üzerinde durduğu, {{results.summit_floor}}. rank ve üstündeki {{results.summit_places}} yer, ve aralarındaki yollar var; hepsi bu resimlerdeki Jaccard zemininde. En uzun zincir altın renkle bütün olarak çiziliyor: {{results.summit_chain_places}} yeri zirvenin altında da sürüp rank 0'a, Lean'in mantık ve üç aksiyomdan oluşan zeminine kadar iniyor. {{results.summit_floor}}. rankın altındaki geri kalan her şey, Mathlib de dahil, dışarıda bırakıldı; böylece dünya bir tarayıcıda açılacak kadar hafif kalıyor (toplam {{results.summit_roads}} yol).

> **En uzun zinciri takip etmek ispatı anlamak için yeterli olmayabilir.** Zincir ispatın ne kadar derine indiğini gösterir, fikirlerinin nerede olduğunu değil. Üstelik aynı uzunluktaki pek çok zincirden yalnızca biri olabilir: birkaç zincir eşit uzunluktaysa aracımız sıradaki adı alfabede önce gelenini seçiyor. Asıl fikir zincirin dışında, pek çok yerin üzerinde durduğu kısa bir adımda olabilir.

Zirvenin altında formalleştirme, Mathlib'in Reciprocity dünyasına {{results.gateways_reciprocity}} geçitle bağlanıyor. En yükseği {{results.top_gateway_rank}}. ranktaki `{{results.top_gateway}}`: Dedekind zeta fonksiyonunun kalıntısı; bu aynı zamanda Mathlib'in tamamındaki en yüksek yer. Formalleştirme oyunla aynı Mathlib sürümünü kullanmadığı için bu geçişler atlasta gösteriliyor ama yürünmüyor.

**Rank kuralı.** Bu sayfadaki ranklar {{results.rank_rule}} ile ölçüldü; kurallar ve sürümleri depodaki `rank/RULES.md` dosyasında. 28 Kasım 2026'dan beri Mathlib'in `List`, `Option`, `Char` ve üç başka çekirdek baş altındaki kendi lemmaları yer sayılıyor (kural v2). MathRPG'nin Mathlib tablosunda ikinci dereceden karşılıklılık artık 84 yerine 154. rankta. Bu ortam artık var olmayan bir makinede çalıştı, bu yüzden yeniden ölçülmedi.

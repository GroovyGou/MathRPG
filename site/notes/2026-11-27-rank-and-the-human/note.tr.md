# Görülebilen büyüklük

Artık hiçbir insanın satır satır okumadığı ispatlar geliyor. Bazıları çok büyük. Böyle bir ispatla uğraşmaya başlamadan önce, ne kadar büyük olduğunu ve ağırlığının nerede durduğunu bilmek gerekiyor. Rank buna kaba bir ilk cevap veriyor. Zorluğun ya da güzelliğin ölçüsü değil, ama bir konuda dürüst: bir kütüphanenin bir sürümünde, bir sonucun altında en az kaç adımın üst üste durduğu.

Kendi ölçümlerimiz ölçeklerin şimdiden ne kadar ayrıldığını gösteriyor:

| | rank | üzerinde durduğu yer |
|---|---|---|
| Cebirin temel teoremi, Mathlib'de | {{results.fta_rank}} | (Mathlib'in bir parçası) |
| Mathlib'in tamamındaki en yüksek yer ({{results.mathlib_places}} yer) | {{results.mathlib_max_rank}} | (Mathlib'in bir parçası) |
| Fermat'nın Son Teoremi, FLT projesi (bitmedi: {{results.flt_open_places}} açık yer) | {{results.flt_rank}} | {{results.flt_places}} |
| Riemann hipotezine Masullo rotası (bir adım hâlâ açık) | {{results.masullo_rank_lower_bound}} ya da daha fazla | {{results.masullo_places}}, {{results.masullo_own_places}} tanesi kendisinin |
| Riemann hipotezi formalleştirmesi, main sürümü | {{results.rh_rank}} | {{results.rh_closure_places}}, {{results.rh_own_places}} tanesi kendisinin |

Asıl mesele son satır. Pek çok insanın yıllar içinde yazdığı Mathlib'de {{results.mathlib_places}} yer var ve en yükseği {{results.mathlib_max_rank}}. rankta. Riemann hipotezi formalleştirmesi kendine ait {{results.rh_own_places}} yer getiriyor: Mathlib'in tamamının iki katından fazla. Kendi yerlerinin rank ortancası {{results.rh_own_median_rank}}, kullandığı Mathlib yerlerininki {{results.rh_mathlib_median_rank}}. Bunlardan {{results.rh_own_above_mathlib}} tanesi Mathlib'deki her şeyden yukarıda duruyor, teoremin kendisi de Mathlib'in zirvesinden {{results.rh_above_mathlib_top}} rank yukarıda. İnsanların birlikte yazıp cilaladığı bir sonuçla tek parça halinde gelen bir sonuç arasında bu kadar fark olabiliyor. İkinci türden daha çok sonuç alacak bir topluluğun, kaba da olsa böyle bir sayıya ihtiyacı var.

# Neden indirmek bile zor

Büyüklük haritadaki bir sayıdan ibaret değil. Bir ispatı kimin denetleyebileceğini de belirliyor.

- İlk yayımlandığı haliyle sürümde {{results.rh_original_modules}} modül var. Derlemesi, {{results.cloud_machine}} olan kiralık bir makinede {{results.rh_original_build}} sürdü ve en çok {{results.rh_original_build_peak_gb}} GB bellek kullandı. Bizim rank ölçümümüz {{results.rh_original_rank_peak_gb}} GB istedi.
- Temizlenmiş main sürümü aynı tür makinede {{results.rh_main_build}} içinde derleniyor. Derlenmiş dosyaları yaklaşık {{results.rh_main_olean_gb}} GB tutuyor; derlemenin kurulum dosyaları diskte {{results.rh_main_setup_disk_gb}} GB yer kapladı.
- Bitmiş ispatı yüklemek o makinede {{results.rh_main_import_cloud}}, 16 GB'lık bir bilgisayarda ise {{results.rh_main_import_16gb}} sürüyor; bilgisayar bu süreyi belleği diske taşıyarak geçiriyor.

Ancak büyük kiralık makinelerin açabildiği bir ispatı daha az insan denetleyebiliyor. Topluluğun temizlik çalışması ispatı "çok büyük hesaplama gücüne erişimi olmadan da" ulaşılabilir kılmayı amaçlıyor. Rank ve büyüklük bu yolun ne kadar uzun olduğunu gösteriyor.

# İnsanda kalanlar

Bir ispatı kabul eden çekirdek tek bir soruyu cevaplıyor: bu ispat, bu aksiyomlardan, bu önermeyi ispatlıyor mu? Birkaç soru bunun dışında kalıyor ve bunlar insanın soruları:

- **Doğru önerme mi?** `riemannHypothesis`, Mathlib'in `RiemannHypothesis` önermesini ispatlıyor; projenin kendi Comparator denetimi de önermenin yalnızca Mathlib'i içe aktaran bir dosyadakiyle aynı olduğunu doğruluyor. Mathlib'in tanımının, doğru zeta fonksiyonu ve doğru istisnalarla, bir matematikçinin kastettiği Riemann hipotezi olup olmadığını ise insanlar okuyup yargılıyor.
- **Tanımlar kastedilenler mi?** Bir önerme, kastedilen nesneyle yalnızca adı ortak olan başka bir nesne hakkında ispatlanmış olabilir.
- **Neye dayanıyor?** Aksiyomlar, `sorry` (MathRPG'nin sis dediği şey) ve bir tanımın içine gizlenmiş varsayımlar, ispatlanan şeyi değiştirir.
- **Anlaşılıyor mu?** Bir ispat doğru olup kimseye bir şey öğretmeyebilir. Onu insanların izleyebileceği matematiğe çevirmek, çekirdeğin yapmadığı bir iş.
- **En uzun zincir ispatın kendisi mi?** En uzun zinciri takip etmek bir ispatı anlamak için yeterli olmayabilir. Zincir ispatın ne kadar derine indiğini gösterir, fikirlerinin nerede olduğunu değil. Üstelik aynı uzunluktaki pek çok zincirden yalnızca biri olabilir: birkaç zincir eşit uzunluktaysa aracımız sıradaki adı alfabede önce gelenini seçiyor. Asıl fikir zincirin dışında, pek çok yerin üzerinde durduğu kısa bir adımda olabilir.

Rank yazılanı ölçer; neyin doğru ya da neyin önemli olduğunu değil. Hâlâ okumak zorunda olan insanlar için bir araç.

# Kendinizinkini ölçün

Bunların hepsi açık. Bu formalleştirmeleri kendiniz derleyebilir ya da kendi çalışmanızı ölçebilirsiniz: bir kütüphane, bir proje ya da makineyle ya da makinesiz kendi ürettiğiniz teoremler. Rank komutlarını çalıştırın; sonuçlarınızın ne kadar yükseğe çıktığına, temellerinin ne kadarının size ait olduğuna ve haritanın biçimine bakın. Yüksek rank bir başarı değil, bir bilgi.

**Bir derleme sizde hata verirse ya da sayılarınız bizimkinden farklı çıkarsa, lütfen çekinmeden bize yazın.** Ölçümler böyle iyileşiyor. Projenin deposunda bir issue açın (bağlantı Kopyala sayfasında): makinenizi, çalıştırdığınız komutları ve gördüğünüzü yazın. Hiçbir bildirim küçük değil.

**Rank kuralı.** Bu sayfadaki Mathlib sayıları MathRPG'nin Mathlib tablosundan geliyor ve {{results.rank_rule_mathlib}} ile ölçüldü: 28 Kasım 2026'dan beri Mathlib'in `List`, `Option`, `Char` ve üç başka çekirdek baş altındaki kendi lemmaları yer sayılıyor (depodaki `rank/RULES.md`). Riemann hipotezi formalleştirmesinin, FLT'nin ve Masullo rotasının sayıları {{results.rank_rule}} ile ölçüldü ve yeniden ölçülmedi.

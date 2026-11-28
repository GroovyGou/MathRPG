# Ne derlendi

20 Kasım 2026'da Riemann hipotezinin ve Dirichlet L-fonksiyonları için genelleştirilmiş Riemann hipotezinin bir ispatının Lean formalleştirmesi yayımlandı; Lean topluluğu onu `leanprover-community/riemann-hypothesis` adıyla yansılıyor. `main` dalını sabitlenen commit'te kendi makinelerimizde iki kez derledik ve son ifadenin hangi aksiyomları kullandığını Lean'e sorduk.

- **Derleme** {{results.jobs}} işle ve {{results.errors}} hatayla bitti: bir kez kiralık bir bulut makinesinde ({{results.cloud_machine}}), bir kez yerelde ({{results.local_machine}}).
- **Aksiyomlar:** `#print axioms riemannHypothesis` şunları listeliyor: {{results.axioms}}. Bunlar Lean matematiğinin üç standart aksiyomu. `sorryAx` yok, yani ispatsız bırakılmış adım yok.
- **Maliyet:** geliştirmenin tamamının derlenmiş dosyaları yaklaşık {{results.olean_size_gb}} GB tutuyor. Hepsini bulut makinesinde içe aktarmak {{results.cloud_import_main_wall}} sürdü (duvar saati) ve en çok {{results.cloud_import_main_max_rss_kbytes}} kbayt bellek kullandı, yaklaşık 17,1 GiB.

# Ne anlama geliyor, ne anlama gelmiyor

Lean çekirdeği, kütüphanenin aksiyomlarından `riemannHypothesis` adlı ifadeye kadar her adımı kabul etti. Bu güçlü bir denetim, ama yalnızca ifadenin *söylediğini* denetler. Lean'deki ifadenin matematikçilerin kastettiği Riemann hipotezi olup olmadığı, ifadeyi okuyan insanların sorusudur; biz ifadeyi incelemedik.

Formalleştirmeyi değil, ölçümümüzü yayımlıyoruz: lisansı yok, bu yüzden dosyaları yazarlarının koyduğu yerde kalıyor. Aşağıdaki bağlantılar oraya götürüyor.

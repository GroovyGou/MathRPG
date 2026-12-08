# Was gebaut wurde

Am 20. November 2026 wurde eine Lean-Formalisierung eines Beweises der Riemannschen Vermutung und der verallgemeinerten Riemannschen Vermutung für Dirichletsche L-Funktionen veröffentlicht; die Lean-Community spiegelt sie als `leanprover-community/riemann-hypothesis`. Wir haben ihren `main`-Branch beim festgelegten Commit zweimal auf unseren eigenen Maschinen gebaut und Lean gefragt, welche Axiome die abschließende Aussage verwendet.

- **Der Build** endete mit {{results.jobs}} Jobs und {{results.errors}} Fehlern, einmal auf einer gemieteten Cloud-Maschine ({{results.cloud_machine}}) und einmal lokal ({{results.local_machine}}).
- **Die Axiome:** `#print axioms riemannHypothesis` listet {{results.axioms}}. Das sind die drei Standardaxiome von Leans Mathematik. Es gibt kein `sorryAx`, also bleibt kein Schritt unbewiesen.
- **Die Kosten:** Die kompilierten Dateien der gesamten Entwicklung belegen etwa {{results.olean_size_gb}} GB. Alles davon auf der Cloud-Maschine zu importieren dauerte {{results.cloud_import_main_wall}} (Echtzeit) und brauchte höchstens {{results.cloud_import_main_max_rss_kbytes}} Kilobyte Speicher, etwa 17,1 GiB.

# Was es bedeutet und was nicht

Der Lean-Kernel hat jeden Schritt akzeptiert, von den Axiomen der Bibliothek bis zur Aussage namens `riemannHypothesis`. Das ist eine starke Prüfung, aber sie prüft nur, was die Aussage *sagt*. Ob die Lean-Aussage die Riemannsche Vermutung ist, wie Mathematiker sie meinen, ist eine Frage für die Menschen, die die Aussage lesen; wir haben sie nicht geprüft.

Wir veröffentlichen unsere Messung, nicht die Formalisierung: Sie hat keine Lizenz, also bleiben ihre Dateien dort, wo ihre Autoren sie abgelegt haben. Die Links unten führen dorthin.

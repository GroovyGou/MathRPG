# Größe, die man sehen kann

Uns erreichen jetzt Beweise, die kein Mensch Zeile für Zeile gelesen hat. Manche davon sind sehr groß. Bevor sich jemand auf einen solchen Beweis einlassen kann, muss er wissen, wie groß er ist und wo sein Gewicht liegt. Rang gibt eine grobe erste Antwort. Er ist kein Maß für Schwierigkeit oder Schönheit, aber in einer Sache ist er ehrlich: wie viele Schritte unter einem Ergebnis mindestens aufeinanderstehen, in einer Bibliothek in einer Version.

Unsere eigenen Messungen zeigen, wie weit die Größenordnungen schon auseinanderliegen:

| | Rang | Orte, auf denen es steht |
|---|---|---|
| Fundamentalsatz der Algebra, in Mathlib | {{results.fta_rank}} | (ein Teil von Mathlib) |
| Der höchste Ort in ganz Mathlib ({{results.mathlib_places}} Orte) | {{results.mathlib_max_rank}} | (ein Teil von Mathlib) |
| Fermats letzter Satz, FLT-Projekt (unvollendet: {{results.flt_open_places}} offene Orte) | {{results.flt_rank}} | {{results.flt_places}} |
| Masullo-Route zur Riemannschen Vermutung (ein Schritt noch offen) | {{results.masullo_rank_lower_bound}} oder höher | {{results.masullo_places}}, davon {{results.masullo_own_places}} eigene |
| Formalisierung der Riemannschen Vermutung, Main-Pin | {{results.rh_rank}} | {{results.rh_closure_places}}, davon {{results.rh_own_places}} eigene |

Auf die letzte Zeile kommt es an. Mathlib, von vielen Menschen über viele Jahre geschrieben, hat {{results.mathlib_places}} Orte, und sein höchster steht auf Rang {{results.mathlib_max_rank}}. Die Formalisierung der Riemannschen Vermutung bringt {{results.rh_own_places}} eigene Orte mit: mehr als doppelt so viele wie ganz Mathlib. Ihre eigenen Orte liegen bei einem Medianrang von {{results.rh_own_median_rank}}, die Mathlib-Orte, die sie verwendet, dagegen bei {{results.rh_mathlib_median_rank}}. {{results.rh_own_above_mathlib}} davon stehen höher als alles in Mathlib, und der Satz selbst liegt {{results.rh_above_mathlib_top}} Ränge über Mathlibs Spitze. Ein Ergebnis, das Menschen gemeinsam schreiben und polieren, und ein Ergebnis, das in einem Stück ankommt, können sich so stark unterscheiden. Eine Gemeinschaft, die mehr Ergebnisse der zweiten Art empfangen wird, braucht eine Zahl wie diese, auch eine grobe.

# Warum schon das Herunterladen schwer ist

Größe ist nicht nur eine Zahl auf einer Karte. Sie entscheidet, wer einen Beweis überhaupt prüfen kann.

- Die Veröffentlichung in ihrer ersten Fassung hat {{results.rh_original_modules}} Module. Der Build dauerte {{results.rh_original_build}} auf einer gemieteten Maschine mit {{results.cloud_machine}}, bei einer Spitze von {{results.rh_original_build_peak_gb}} GB. Unser Rangdurchlauf darüber brauchte {{results.rh_original_rank_peak_gb}} GB.
- Der bereinigte Main-Pin baut in {{results.rh_main_build}} auf derselben Art von Maschine. Seine kompilierten Dateien belegen etwa {{results.rh_main_olean_gb}} GB, und die Setup-Dateien des Builds belegten {{results.rh_main_setup_disk_gb}} GB auf der Festplatte.
- Den fertigen Beweis zu laden dauert {{results.rh_main_import_cloud}} auf dieser Maschine und {{results.rh_main_import_16gb}} auf einem Computer mit 16 GB, der die Zeit mit dem Auslagern von Speicher verbringt.

Ein Beweis, den nur große gemietete Maschinen öffnen können, wird von weniger Menschen geprüft. Die Bereinigung durch die Community soll ihn „auch ohne Zugang zu riesigen Rechenkapazitäten“ zugänglich machen. Rang und Größe zeigen, wie weit dieser Weg ist.

# Was bei den Menschen bleibt

Ein Kernel, der einen Beweis akzeptiert, beantwortet eine Frage: Beweist dieser Beweis diese Aussage, aus diesen Axiomen? Mehrere Fragen bleiben außerhalb davon, und es sind menschliche Fragen:

- **Ist es die richtige Aussage?** `riemannHypothesis` beweist Mathlibs `RiemannHypothesis`, und die projekteigene Comparator-Prüfung bestätigt, dass die Aussage mit der in einer Datei übereinstimmt, die nur Mathlib importiert. Ob Mathlibs Definition die Riemannsche Vermutung ist, die ein Mathematiker meint, mit der richtigen Zetafunktion und den richtigen Ausnahmen, lesen und beurteilen Menschen.
- **Sind die Definitionen die beabsichtigten?** Eine Aussage kann über ein Objekt bewiesen werden, das mit dem beabsichtigten nur den Namen teilt.
- **Worauf ruht es?** Axiome, `sorry` (was MathRPG Nebel nennt) und in einer Definition versteckte Hypothesen verändern alle, was bewiesen wurde.
- **Ist es verstanden?** Ein Beweis kann korrekt sein und trotzdem niemandem etwas beibringen. Ihn in Mathematik zu verwandeln, der Menschen folgen können, ist Arbeit, die der Kernel nicht leistet.
- **Ist die längste Kette der Beweis?** Der längsten Kette zu folgen, reicht vielleicht nicht, um einen Beweis zu verstehen. Die Kette zeigt, wie tief der Beweis reicht, nicht, wo seine Ideen liegen. Sie ist außerdem nur eine von möglicherweise vielen Ketten derselben Länge: Wo mehrere gleich lang sind, nimmt unser Werkzeug diejenige, deren nächster Name zuerst kommt. Die entscheidende Idee kann abseits der Kette sitzen, in einem kurzen Schritt, auf dem viele Orte stehen.

Rang misst, was geschrieben ist, nicht, was wahr ist oder was zählt. Er ist ein Werkzeug für die Menschen, die noch lesen müssen.

# Miss selbst

All das ist offen. Du kannst diese Entwicklungen selbst bauen oder deine eigenen messen: eine Bibliothek, ein Projekt oder Sätze, die du selbst erzeugt hast, mit einer Maschine oder ohne. Führe die Rangbefehle aus, sieh nach, wie hoch deine Ergebnisse stehen und wie viel ihres Fundaments dein eigenes ist, und schau dir die Form der Karte an. Ein hoher Rang ist kein Verdienst. Er ist Information.

**Wenn ein Build bei dir fehlschlägt oder deine Zahlen von unseren abweichen, sag es uns bitte.** So werden die Messungen besser. Eröffne ein Issue im Repository des Projekts (der Link steht auf der Seite „Kopieren“), mit deiner Maschine, den Befehlen, die du ausgeführt hast, und dem, was du gesehen hast. Kein Bericht ist zu klein.

**Rangregel.** Mathlibs eigene Zahlen auf dieser Seite stammen aus MathRPGs Mathlib-Tabelle, gemessen mit {{results.rank_rule_mathlib}}: Seit dem 28. November 2026 zählen Mathlibs eigene Lemmata unter `List`, `Option`, `Char` und drei weiteren Core-Köpfen als Orte (`rank/RULES.md` im Repository). Die Zahlen der Formalisierung der Riemannschen Vermutung, von FLT und von Masullos Route wurden mit {{results.rank_rule}} gemessen und nicht erneut.

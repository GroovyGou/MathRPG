# Was gemessen wurde

Das Repository enthält zwei Versionen: `main`, von der Lean-Community bereinigt, und Commit `40e56bab`, die Einreichung genau so, wie sie veröffentlicht wurde. Der Rang von `main` steht in einer früheren Notiz. Hier geht es um das Original.

- Es baut: {{results.modules}} Module, {{results.jobs}} Build-Jobs, {{results.errors}} Fehler, in {{results.build_wall}} auf einer Maschine mit 32 Kernen.
- `#print axioms riemannHypothesis` listet nur `propext`, `Classical.choice` und `Quot.sound`: kein `sorry`, kein zusätzliches Axiom.
- Das Modul, das den Satz formuliert, importiert {{results.theorem_module_imports}} der {{results.modules}} Module, einen kürzeren Build gab es also nicht: Der ganze Baum wird gebraucht.

# Der Rang

- `riemannHypothesis` steht auf Rang **{{results.rank}}**; auf dem bereinigten `main` steht er auf {{results.rank_main_pin}}.
- Die Umgebung hat {{results.constants}} Konstanten und {{results.places}} Orte.
- Die Bereinigung entfernte etwa zwei Drittel der Module (von 175.187 auf etwa 60.000), änderte die Tiefe des Beweises aber nur um zwei Stufen.
- Zum Vergleich: Der Fundamentalsatz der Algebra steht hier auf {{results.mathlib_landmarks.Complex.exists_root}}, wie auf `main`. Das quadratische Reziprozitätsgesetz steht auf {{results.mathlib_landmarks.legendreSym.quadratic_reciprocity}}, gegenüber 84 auf `main`, weil die beiden Versionen verschiedene Mathlib-Commits verwenden.

Dieser Durchlauf hat seine Kette nicht ausgeschrieben; die Kette des Main-Pins wird mit der Notiz vom 25. November veröffentlicht, und seine Karte steht in der Notiz vom 27. November, beide mit Erlaubnis des Autors. Die Formalisierung hat noch immer keine freie Lizenz.

**Rangregel.** Die Ränge auf dieser Seite wurden mit {{results.rank_rule}} gemessen; die Regeln und ihre Versionen stehen in `rank/RULES.md` im Repository. Seit dem 28. November 2026 zählen Mathlibs eigene Lemmata unter `List`, `Option`, `Char` und drei weiteren Core-Köpfen als Orte (Regel v2). In MathRPGs Mathlib-Tabelle steht das quadratische Reziprozitätsgesetz jetzt auf 154 statt auf 84. Diese Umgebung lief auf einer Maschine, die es nicht mehr gibt, daher wurde sie nicht erneut gemessen.

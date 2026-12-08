# Was Rang bedeutet

In MathRPG ist jede Deklaration einer Lean-Bibliothek ein **Ort**. Manche Deklarationen sind keine eigenen Orte: Logik und Leans eigene Maschinerie sind *Boden*; der Konstruktor und die Projektionen einer Struktur sind *Mitglieder* ihres Ortes; Instanzen und erzeugte Namen sind *Leitungen* und werden wegkontrahiert. Der **Rang** eines Ortes ist die Länge der längsten Kette von Orten, auf denen er steht, bis hinunter zum Boden: 0, wenn er auf nichts steht, sonst eins mehr als der höchste Rang unter ihm. Rang ist eine Eigenschaft einer Bibliothek in einer Version, nicht eines Satzes im Abstrakten.

# Der Rekord

In der Umgebung der Formalisierung der Riemannschen Vermutung (ihr Modul `Main` mit allem, was es importiert, Mathlib eingeschlossen):

- `riemannHypothesis` steht auf Rang **{{results.rank}}**; seine längste Kette hat {{results.chain_length}} Orte, die Aussage eingeschlossen.
- Der höchste Rang irgendwo in dieser Umgebung ist {{results.max_rank}}.
- Die Umgebung hat {{results.constants}} Konstanten: {{results.places}} Orte, {{results.members}} Mitglieder, {{results.plumbing}} Leitungen und {{results.ground}} Boden. Der Rangdurchlauf dauerte {{results.rank_pass_seconds}} Sekunden.
- Zum Vergleich drei Mathlib-Sätze in derselben Umgebung: der Fundamentalsatz der Algebra (`Complex.exists_root`) auf {{results.mathlib_landmarks.Complex.exists_root}}, das quadratische Reziprozitätsgesetz auf {{results.mathlib_landmarks.legendreSym.quadratic_reciprocity}}, der Zwischenwertsatz auf {{results.mathlib_landmarks.intermediate_value_Icc}}.

Eine Route ist ein anderer Beweis derselben Aussage. Eine Route, die `riemannHypothesis` auf einem niedrigeren Rang erreicht, senkt den Rekord, und jeder kann eine solche Behauptung mit demselben Befehl prüfen.

Die Kette selbst wird mit Erlaubnis des Autors mit dieser Notiz veröffentlicht: `rh-main-chain.txt` listet ihre Orte von oben, einen pro Zeile mit seinem Rang. Die Formalisierung hat noch immer keine freie Lizenz, daher wird keine ihrer Dateien wiedergegeben. Ihre Karte steht in der Notiz vom 27. November.

**Rangregel.** Die Ränge auf dieser Seite wurden mit {{results.rank_rule}} gemessen; die Regeln und ihre Versionen stehen in `rank/RULES.md` im Repository. Seit dem 28. November 2026 zählen Mathlibs eigene Lemmata unter `List`, `Option`, `Char` und drei weiteren Core-Köpfen als Orte (Regel v2). In MathRPGs Mathlib-Tabelle steht das quadratische Reziprozitätsgesetz jetzt auf 154 statt auf 84. Diese Umgebung lief auf einer Maschine, die es nicht mehr gibt, daher wurde sie nicht erneut gemessen.

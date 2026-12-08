# Der Rekord

Das FLT-Projekt am Imperial College London formalisiert einen Beweis von Fermats letztem Satz in Lean. Seine Formulierung des Satzes ist `PNat.pow_add_pow_ne_pow`. In der Umgebung des Projekts beim festgelegten Commit:

- `PNat.pow_add_pow_ne_pow` steht auf Rang **{{results.rank}}**; seine längste Kette hat {{results.chain_length}} Orte.
- Der höchste Rang in der Umgebung ist {{results.max_rank}}. Sie hat {{results.constants}} Konstanten: {{results.places}} Orte, {{results.members}} Mitglieder, {{results.plumbing}} Leitungen und {{results.ground}} Boden. Der Rangdurchlauf dauerte {{results.rank_pass_seconds}} Sekunden.
- Zum Vergleich: das quadratische Reziprozitätsgesetz auf {{results.mathlib_landmarks.legendreSym.quadratic_reciprocity}} und der Zwischenwertsatz auf {{results.mathlib_landmarks.intermediate_value_Icc}} in derselben Umgebung (FLT legt sein eigenes Mathlib fest, daher weichen diese Werte etwas von anderen Umgebungen ab).

# Ein unvollendeter Beweis

Das Projekt ist nicht fertig, und der Rang wird über das gemessen, was es heute gibt. Der Satz steht auf einem Reich von {{results.realm}} Orten. {{results.land}} davon sind bis hinunter zu den drei Standardaxiomen bewiesen. Die übrigen {{results.assumed_places}}, der Satz selbst eingeschlossen, sind es noch nicht: {{results.open_sorry_places}} ruhen direkt auf `sorry` (einem noch nicht bewiesenen Schritt) oder auf einem zusätzlichen Axiom, und die restlichen stehen auf diesen. Im ganzen Projekt ruhen {{results.project_flagged}} Orte direkt auf `sorry` oder auf dem Platzhalteraxiom des Projekts für Ergebnisse, die „in den 1980er-Jahren bekannt“ waren, und {{results.project_assumed}} Orte hängen von einem solchen Ort ab.

Im Spiel sind diese offenen Orte das Raid-Brett: Quests, die jeder in Lean angehen kann.

**Rangregel.** Die Ränge auf dieser Seite wurden mit {{results.rank_rule}} gemessen; die Regeln und ihre Versionen stehen in `rank/RULES.md` im Repository. Seit dem 28. November 2026 zählen Mathlibs eigene Lemmata unter `List`, `Option`, `Char` und drei weiteren Core-Köpfen als Orte (Regel v2); in MathRPGs Mathlib-Tabelle steht das quadratische Reziprozitätsgesetz jetzt auf 154. Die FLT-Umgebung wurde nicht erneut gemessen: Auf diesem PC dauert der vollständige Durchlauf mit seiner Axiomspalte mehr als eine Stunde.

# Eine zweite Route

Am 20. November 2026 stellte Alessandro Maria Masullo einen 940-seitigen Entwurf online, der die verallgemeinerte Riemannsche Vermutung auf einer eigenen Route beansprucht: über eine Spurformel im Stil von Connes. Sein Autor sagt, er sei unvollendet. Ein offenes Projekt unter der Leitung von Ryan McCorvie überträgt ihn Seite für Seite nach Lean. Wo sich ein Schritt nicht beweisen lässt, lässt das Projekt ihn als benannte Aussage ohne Beweis stehen (`sorry`).

MathRPG nennt einen solchen Schritt **Nebel**: einen Ort, dessen Aussage auf der Karte steht, der Weg darunter aber nicht. Eine Route durch Nebel lässt sich trotzdem messen. Ihr Rang ist dann eine **untere Schranke**, denn was auch immer unter dem Nebel liegt, kann nur Tiefe hinzufügen.

# Was gemessen wurde

- Die Formalisierung baut: {{results.build_jobs}} Jobs, {{results.build_errors}} Fehler, {{results.build_minutes_local}} Minuten auf einem PC.
- `riemannHypothesis` ruht neben den drei Standardaxiomen auf `sorryAx`, wie das Projekt selbst sagt.
- Auf der Route gibt es genau einen Nebelort: `traceFormula_exteriorZeros` (Satz 12.5.1.1), auf Rang {{results.fog_place_rank}}. Sein einziger direkter Nutzer ist die Hauptbehauptung des Entwurfs, auf Rang {{results.fog_place_user_rank}}. Das Projekt hat gezeigt, dass dieser Schritt in Lean zur Hauptbehauptung äquivalent ist.
- `riemannHypothesis` steht auf Rang **{{results.rank_lower_bound}} oder höher**.
- Die längste Kette führt nicht durch den Nebel. Sie verläuft über die Fortsetzung der Heckeschen L-Funktionen und die Summierbarkeit der Dedekindschen Zetafunktion in Mathlibs Geometrie der Zahlkörper. Die eigene Tiefe der Spurformel bleibt hinter dem Nebel.

# Neben der ersten Route

| | Masullo-Route (mit Nebel) | Alpöge, Main-Pin |
|---|---|---|
| Rang von `riemannHypothesis` | {{results.rank_lower_bound}} oder höher | {{results.alpoge_main_rank}} |
| Orte, auf denen er steht | {{results.closure_places}} | {{results.alpoge_main_closure_places}} |
| davon eigene Orte der Formalisierung | {{results.closure_own_places}} | die meisten |

In ihrer heutigen Form steht die zweite Route auf etwa sechzehnmal weniger Orten, fast alle davon aus Mathlib. Aber ihr schwerster Schritt fehlt. Rang und Größe messen, was geschrieben ist, nicht, was wahr ist. Wenn sich der Nebel lichtet, wird diese Notiz erneut gemessen.

Dieses Projekt verwendet dasselbe Lean und dasselbe Mathlib wie MathRPG. Mit derselben Regel (v1) gemessen, hatten seine Mathlib-Orte deshalb genau die Ränge von MathRPGs eigener Karte zu jener Zeit: der Fundamentalsatz der Algebra auf {{results.mathlib_landmarks.Complex.exists_root}}, das quadratische Reziprozitätsgesetz auf {{results.mathlib_landmarks.legendreSym.quadratic_reciprocity}}.

**Rangregel.** Die Ränge auf dieser Seite wurden mit {{results.rank_rule}} gemessen; die Regeln und ihre Versionen stehen in `rank/RULES.md` im Repository. Seit dem 28. November 2026 zählen Mathlibs eigene Lemmata unter `List`, `Option`, `Char` und drei weiteren Core-Köpfen als Orte (Regel v2). In MathRPGs Mathlib-Tabelle steht das quadratische Reziprozitätsgesetz jetzt auf 154 statt auf 84. Diese Route wurde nicht erneut gemessen: Der neue Durchlauf und seine Karten dauern mehr als eine Stunde.

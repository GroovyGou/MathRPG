# Die ganze Karte

`riemannHypothesis` im Main-Pin steht auf einer Welt für sich: {{results.places}} Orte und {{results.edges}} Kanten „steht auf“. Hier ist jeder einzelne davon platziert. Die Höhe ist der Rang, wie überall in MathRPG. Über die Grundfläche hinweg liegen zwei Orte nah beieinander, wenn sich die Mengen der Orte, auf denen sie stehen, stark überschneiden (die Jaccard-Metrik).

# Wie sie angeordnet wurde

- Die Hülle jedes Ortes wird durch eine MinHash-Signatur aus {{results.minhash_k}} Zahlen zusammengefasst, die Schicht für Schicht die Ränge hinaufgereicht wird. Das dauerte auf einem PC etwa {{results.signature_minutes}} Minuten.
- Die Grundfläche stammt aus Pivot-MDS mit {{results.pivots}} zufällig gewählten Pivots (Seed {{results.pivot_seed}}).
- Pivots, die möglichst weit auseinander gewählt werden – die Methode, die wir für kleine Welten verwenden –, versagen hier. In einer ganzen Bibliothek teilen {{results.share_pairs_at_d_1}} aller Paare überhaupt nichts (Abstand genau 1), und die Farthest-First-Regel wählt immer wieder solche Orte. Die Anordnung fällt dann in sich zusammen.
- Wie gut die Grundfläche Abstände erhält, gemessen an Stichprobenpaaren, die etwas teilen (Spearman): {{results.spearman_all_pairs_d_below_1}} über alle Orte, {{results.spearman_rank_50_up_d_below_1}} ab Rang 50, {{results.spearman_rank_150_up_d_below_1}} ab Rang 150. Der hohe, tiefe Teil der Karte ist am getreuesten gezeichnet.

# Was sie zeigt

Von oben gesehen bilden die Orte einen Ring. Die längste Kette, auf Rang {{results.chain_rank}}, beginnt an der blauen Spitze, wo Mathlibs Orte sitzen, und windet sich beim Aufstieg um den Ring. Der Ring ist größtenteils zu einem Kreis gebogene Tiefe: Der mittlere Winkel jedes Bandes von 25 Rängen dreht sich gleichmäßig mit dem Rang (etwa −142° bei Rang 0–24, 7° bei 150–174, −80° bei 325–349; zirkulärer Mittelwert um den Schwerpunkt aller 1.010.172 Orte der Bibliothek bei diesem Pin), während der Abstand vom Zentrum etwa gleich bleibt. Orte teilen ihre Grundlagen meist mit Orten ähnlicher Tiefe, und eine zweidimensionale Anordnung biegt einen solchen gerichteten Verlauf zu einer Kurve, ein bekannter Effekt der multidimensionalen Skalierung (der Hufeiseneffekt). Um den Ring herumzugehen heißt also meist, tiefer zu gehen; quer über den Ring liegen Orte gleicher Tiefe, die auf Verschiedenem stehen, auseinander. Die zweite Route, die von Masullo, hat eine Karte mit {{results.masullo_map_places}} Orten (ihre `riemannHypothesis` und ihre GRH-Aussage zusammen), in der Notiz vom selben Tag.

Die Bilder werden mit Erlaubnis des Autors gezeigt; die Formalisierung hat noch immer keine freie Lizenz. Die Koordinatendatei (15 MB) liegt nicht auf der Website; die Befehle unten bauen sie neu.

# Den Gipfel begehen

Die Spitze der Karte ist auch eine Welt im Spiel: [den Gipfel öffnen](../../game/web/world3d/index.html?scene=rh). Sie enthält die {{results.summit_places}} Orte ab Rang {{results.summit_floor}}, auf denen `riemannHypothesis` steht, mit den Wegen zwischen ihnen, platziert auf demselben Jaccard-Boden wie diese Bilder. Die längste Kette ist ganz gezeichnet, in Gold: Ihre {{results.summit_chain_places}} Orte setzen sich unterhalb des Gipfels bis hinunter zu Rang 0 fort, wo Leans Boden aus Logik und den drei Axiomen beginnt. Alles andere unter Rang {{results.summit_floor}}, Mathlib eingeschlossen, ist weggelassen, damit die Welt leicht genug für einen Browser bleibt ({{results.summit_roads}} Wege insgesamt).

> **Der längsten Kette zu folgen, reicht vielleicht nicht, um den Beweis zu verstehen.** Die Kette zeigt, wie tief der Beweis reicht, nicht, wo seine Ideen liegen. Sie ist außerdem eine von möglicherweise vielen Ketten derselben Länge: Wo mehrere gleich lang sind, nimmt unser Werkzeug diejenige, deren nächster Name zuerst kommt. Die entscheidende Idee kann abseits der Kette sitzen, in einem kurzen Schritt, auf dem viele Orte stehen.

Unter dem Gipfel trifft die Entwicklung über {{results.gateways_reciprocity}} Tore auf Mathlibs Welt Reciprocity. Das höchste davon ist `{{results.top_gateway}}`, auf Rang {{results.top_gateway_rank}}: das Residuum der Dedekindschen Zetafunktion, das auch der höchste Ort in ganz Mathlib ist. Die Formalisierung verwendet einen anderen Mathlib-Pin als das Spiel, daher werden diese Übergänge im Atlas gezeigt, aber nicht begangen.

**Rangregel.** Die Ränge auf dieser Seite wurden mit {{results.rank_rule}} gemessen; die Regeln und ihre Versionen stehen in `rank/RULES.md` im Repository. Seit dem 28. November 2026 zählen Mathlibs eigene Lemmata unter `List`, `Option`, `Char` und drei weiteren Core-Köpfen als Orte (Regel v2). In MathRPGs Mathlib-Tabelle steht das quadratische Reziprozitätsgesetz jetzt auf 154 statt auf 84. Diese Umgebung lief auf einer Maschine, die es nicht mehr gibt, daher wurde sie nicht erneut gemessen.

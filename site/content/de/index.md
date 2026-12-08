# MathRPG: Army of Truth – Platonist Playground

Ein Spiel über die Gestalt der formalen Mathematik. Jede Definition und jedes Theorem von [Mathlib](https://github.com/leanprover-community/mathlib4), der mathematischen Bibliothek des Beweisassistenten Lean, ist ein **Ort** auf einer Karte. Die Höhe eines Ortes ist sein **Rang**: die Länge der längsten Kette von Ergebnissen, auf der er steht, bis hinunter zu den Axiomen. Jedes Licht auf der Karte wurde von Leans Kernel geprüft, und alle können es erneut prüfen.

Dies ist eine Demo für Studierende und Forschende. Sie ist experimentell und noch nicht veröffentlicht (ihre Lizenzen sind Entwürfe), sie ist kostenlos, und sie sammelt nichts über dich.

## Spielen

**[Spiel öffnen](../game/web/play/index.html)** (es läuft in deinem Browser; eine große Karte kann einen Moment brauchen). Die Oberfläche des Spiels ist vorerst auf Englisch.

- **Der Atlas** enthält mehr als zweihundert Welten. Jede ist ein berühmtes Theorem aus der Liste *1000+ theorems*, das Mathlib formalisiert hat, mit allem, worauf es steht.
- **Geh durch eine Welt:** Zieh, um sie zu drehen, scroll, um zu zoomen, klick auf einen Ort, um seine Karte zu lesen (seine Aussage und Mathlibs eigene Dokumentation), und doppelklick, um ihn zu betreten. Die goldene Kette ist ein längster Pfad hinunter zu den Axiomen.
- **Lektionen** bringen dir die Steuerung am Zwischenwertsatz bei.
- **Das Raid-Brett** zeigt, was in der Formalisierung von Fermats letztem Satz noch offen ist.

Die Buttons **Check**, **Typeset** und **Make video** der Werkbank brauchen Lean auf einer Maschine. Diese Website hat keinen Server, deshalb melden sie, dass kein Prüfanbieter geantwortet hat. Um sie zu nutzen, führe das Spiel auf deinem eigenen Computer aus ([Kopieren](copy.html)).

Die Demo speichert nichts in deinem Browser: Dein Fortschritt bleibt nur erhalten, bis du den Tab schließt.

## Ergebnisse

Wir veröffentlichen Messungen als kurze Notizen, jede mit ihren Daten, ihrem Pin und den Befehlen, die sie reproduzieren. Alle findest du unter [Ergebnisse](notes.html), dazu die aktuellen [Rangrekorde](records.html).

{{latest}}

## Was das ist und was nicht

Andere haben die Abhängigkeitsgraphen formaler Bibliotheken vor uns untersucht, und es gibt bereits Karten großer Formalisierungen. Wir behaupten nicht, die Ersten zu sein. Dies ist ein kleines, offenes System, in dem jeder Teil sein eigenes Design hat: Rang über Orte auf Kernel-Ebene, Rangrekorde, die neue Beweise senken können, ein metrisches Layout der Karte und ein Spiel darauf. Wir bieten es dir an, damit du es ausprobierst, kopierst und korrigierst. Mehr unter [Über das Projekt](about.html) und im [Manifest](manifesto.html).

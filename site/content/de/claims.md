# Behauptungen

Jede öffentliche Behauptung des Projekts ist hier aufgeführt, sortiert nach ihrer Art:
- **In Lean geprüft:** Der Kernel hat sie akzeptiert.
- **Berechnet:** Unsere Werkzeuge haben sie aus Daten berechnet, die Lean in einer festgelegten Version erzeugt hat.
- **Übersetzung:** eine präzise Fassung einer informellen Behauptung.
- **Rahmen:** eine Entscheidung der Darstellung, deren Wirkung wir testen.
- **Bekannt:** aus der Literatur.
- **Lesart:** eine Interpretation.

Zu jeder Behauptung stehen ihr Status, die Datei und der Schlüssel, aus denen ihr Wert stammt, und der Befehl, der sie reproduziert. `tools/claims.py check` berechnet jeden Wert aus seinen Belegen neu, bevor die Website gebaut wird. Der Bildschirm Learn › Claims im Spiel zeigt dieselbe Liste. Eine Behauptung, die sich als falsch herausstellt, wird hier korrigiert, und die Korrektur bleibt erhalten.

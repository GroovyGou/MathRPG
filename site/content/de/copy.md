# Kopieren

Dies ist ein experimentelles Projekt, das der Lean-Community als Vorschlag angeboten wird: das Spiel, die Werkzeuge, die Karten, die Notizen und diese Website. Noch ist nichts veröffentlicht. Wir planen Code unter der Apache License 2.0 und Text, Bilder und Karten unter CC BY 4.0, damit alle es ändern, eigene Welten entwerfen oder das ganze System ohne uns betreiben können, aber wir wollen die Bedingungen zuerst mit der Community klären. Bis dahin lies es, probier es auf deinem eigenen Computer aus und frag bitte, bevor du etwas wiederverwendest.

Der Quellcode liegt in einem öffentlichen Repository: {{site.repo_url}}

## Drei Schichten, kein Server von uns

| Schicht | Was es ist | Was wir speichern |
|---|---|---|
| Diese Website | statische Dateien: das Spiel, die Karten, die Notizen, das Manifest | nichts (der Hoster führt Zugriffsprotokolle; siehe [Datenschutz](privacy.html)) |
| Lokales Kit | das Repository auf deinem eigenen Computer: Lean, Mathlib, die Rang-Werkzeuge, das Spiel und sein Prüfserver | nichts |
| Cloud-Kit | ein Skript für sehr große Builds auf einer Maschine, die du selbst mietest | nichts: dein Konto, deine Schlüssel, deine Rechnung |

## Auf deinem eigenen Computer

Die meisten Messungen passen auf einen gewöhnlichen Computer (ein paar GB Speicherplatz für Mathlibs kompilierte Dateien).

1. **Hol dir das Repository:** mit `git clone` von der Adresse oben.
2. **Installiere Lean** mit [elan](https://github.com/leanprover/elan), Leans Versionsverwaltung. Lade die Release-Datei für dein System von elans Release-Seite herunter, prüfe ihren SHA-256-Wert und führe `elan-init` aus. Wir raten davon ab, ein Skript aus dem Internet direkt in deine Shell zu leiten. Die Datei `lean-toolchain` im Repository nennt die Lean-Version, und elan holt sie.
3. **Hol dir Mathlib:** Führe im Repository `lake exe cache get` aus (Mathlibs kompilierte Dateien aus ihrem Cache), dann `lake build`.
4. **Spiel lokal:** Führe `python3 tools/serve.py` aus (unter Windows `py -3 tools/serve.py`) und öffne die Adresse, die es ausgibt. Eine lokale Kopie speichert deine Spielstände in deinem eigenen Browser.
5. **Miss:** `MathRank.lean` und die verwandten Dateien enthalten die Befehle `#math_rank`, `#place_edges` und `#place_modules`; der Kopf jeder Datei sagt, wie man sie ausführt. Die Python-Werkzeuge in `world/` machen aus ihrer Ausgabe Welten, Karten und Raid-Bretter; jedes hat Tests (`python3 -m unittest`).
6. **Prüfe Beweise aus dem Spiel:** Der Check-Button der Werkbank spricht mit einem kleinen Prüfserver (`server/`, API in `docs/specs/play-api-1.md`). Er führt Lean-Jobs als separater Benutzer ohne Netzwerk aus, mit Zeit- und Speichergrenzen, unter Linux oder in WSL unter Windows.
7. **Baue diese Website:** `python3 tools/demo_site.py build --out ../mathrpg-site`. Ein neues Ergebnis ist ein neuer Ordner unter `site/notes/` (mit seiner `data.json` und seiner `note.md`); `python3 tools/notes.py check` prüft ihn.

## In der Cloud, mit deinem eigenen Konto

Manche Formalisierungen sind zu groß für einen normalen Computer. Die Formalisierung der Riemannschen Vermutung zum Beispiel brauchte allein zum Laden etwa 18 GB Arbeitsspeicher ([Build-Notiz](../notes/2026-11-25-rh-main-build/de.html)). Für solche Builds:

- **Eröffne dein eigenes Konto** bei einem Cloud-Anbieter, der Linux-Maschinen stundenweise vermietet, zum Beispiel RunPod oder Scaleway, und starte die Maschine selbst. Wir sind mit keinem Anbieter verbunden, wir verkaufen ihre Dienste nicht weiter, und wir sehen nie dein Konto, deine Schlüssel oder deine Zahlungen.
- **Führe das Skript** aus dem Repository auf dieser Maschine aus. Es installiert Lean aus elans Release-Datei, holt das Projekt beim festgelegten Commit aus dessen eigenem Repository (wir verbreiten keine seiner Dateien weiter), baut es und führt dieselben Rang-Befehle aus. Die Build-Notiz listet die genauen Befehle auf.
- **Schätze zuerst, behalte den Zähler im Blick, stopp die Maschine, wenn du fertig bist.** Dein Anbieter rechnet direkt mit dir ab, zu seinen eigenen Preisen. Jede Schätzung von uns ist nur eine Schätzung.

Die vollständigen Schritt-für-Schritt-Anleitungen für beide Kits werden gerade geschrieben und kommen in den Ordner `docs/` des Repositorys.

## Ändere es und sag es uns

Wenn du einen Fehler in einer Messung, einem Text oder einer Karte findest oder mit einer neuen Route einen Rangrekord senkst, sag es uns bitte über das Repository. Korrekturen sind willkommen.

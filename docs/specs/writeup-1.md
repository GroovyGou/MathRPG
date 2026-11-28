# mathrpg-writeup/1: saving an accepted proof, and its write-up

Status: draft for review (MR-0057, 23.11.2026).
- Reference implementation: `server/save.py` (the check provider of `server/play.py` with saving added).
- Tests: `server/test_save.py`.
- Design: `design/game-shell.md` §3 step 5 and §5. Formats: `log-1.md` (§3a, the run category), `demo-1.md` (the
  `check` event), `play-api-1.md` (the provider).

## 1. Save: `POST /api/save`

Body: `{"quest": "<world>/<name>", "category": "human|ai-assisted|automated", "player"?, "notes"?, "model"?,
"version"?, "note"?}`
- `category` is required: the player declares it (log-1.md §3a). The game never infers it.
- `player` is a member id (log-1 §2); it defaults to `player`. A check is recorded in that player's session when the
  `POST /api/check` body carries the same `player`.
- `notes` is the author's notes pane, LaTeX, at most 200,000 bytes.
- `model`, `version`, `note` go into `how` (`ai-declared`) for `ai-assisted` and `automated`; they are ignored for
  `human`.

The server refuses:
- `409 not_accepted`: the player's last check of this quest, since the last save, was not accepted;
- `409 already_saved`: the player already saved this quest (the files are never overwritten);
- `409 log_invalid`: the player's log does not verify; it is left untouched;
- `400 bad_request`, `404 no_such_quest` as in play-api-1.

On success it closes the session's demo with `end`, has the provider witness it, and writes under
`play-data/<player>/` (the folder holds a `.gitignore` of `*`, so it is never committed):

| File | Content |
|---|---|
| `proofs/<world>/<name>.lean` | the file as last checked: the quest's source with the accepted proof in its proof span |
| `<world>/<name>.demo.json` | the session (`mathrpg-demo/1`): edits, checks, witnesses, `end` |
| `log.jsonl` | the player's `mathrpg-log/1`, one appended `route` entry |
| `<world>/<name>.tex` | the write-up (§2) |
| `<world>/<name>.pdf` | the write-up built by pdflatex (§3) |

The log entry: `what` = [hash of the `.lean` file's bytes, hash of the demo file's bytes]; `on` = [the quest's
statement hash]; `kind` `route`; `how` and `category` as declared; `at` the server's time.

Answer: `{"player", "quest", "category", "log_entry", "files": {"proof", "demo", "tex", "pdf", "log"}, "demo",
"writeup_tex", "writeup_pdf"}`, with each file's path relative to the player's folder and its hash. When the PDF
build fails, `writeup_pdf` is `null`, `files.pdf` is `null` and `writeup_error` holds the end of TeX's log; the
other files are saved.

## 2. The write-up `.tex`

The `.tex` is a pure function of a `mathrpg-writeup/1` record (`server/save.py` `render_writeup`): the same record
gives the same bytes. The record holds the quest, the player, the log entry's time and category, the statement and the
declaration as checked, the notes, the blueprint node if the card has one, and the verification fields below. It
holds no clock reading of its own.

Contents, in order:
1. **Title**: the quest's Lean name; **author**: the member id; **date**: the log entry's server time.
2. The sentence **"Only the Lean proof is machine-checked."**, followed by: the statement as typeset and the notes
   are text written by people, and nothing checks that they agree with the Lean proof.
3. **Statement**: the blueprint's LaTeX when the quest card has a blueprint node (MR-0054), then the Lean statement as
   a listing; otherwise the Lean statement as a listing only.
4. **Notes by the author**: the notes, as their LaTeX, unchanged; or "The author left no notes."
5. **The Lean proof**: the declaration as checked (statement and proof) as a listing.
6. **Appendix: Verification**: the quest, the Lean version (the provider's toolchain for the environment), the
   environment, the pin (the card's project commit, else the world's `pin` in `worlds.json`, else a sentence that the
   provider records none), the axioms of the verdict, the statement hash, the proof file and its hash, the demo and
   its hash, the log entry's hash, position and time, and the commands that repeat the checks.

**Listings** use pdflatex's standard fonts: each line is escaped with `world/latex.py`'s `escape` (Lean's Unicode
through its table, anything else shown as `[U+XXXX]`); hyphens are written `-{}` so that the typewriter font's `--`
ligatures cannot change code. The `.lean` file next to the write-up is the exact source.

The preamble is `world/paper_tex.py`'s (`mathrpg-paper/1`), with one listing environment added.

## 3. The PDF

`pdflatex -no-shell-escape -interaction=nonstopmode -halt-on-error` in a fresh temporary folder, with
`openin_any=p` and `openout_any=p` (TeX reads and writes no absolute path and nothing above the folder), a time limit
of 120 s, and `SOURCE_DATE_EPOCH` set to the log entry's time with `FORCE_SOURCE_DATE=1`, so the same `.tex` gives
the same PDF bytes on the same TeX Live.

On the local helper this runs as the server's own user. Notes are the player's own text on the player's machine; a
hosted provider must run TeX in the same isolation as Lean (play-api-1 §4) before it offers saving.

## 4. The journal: `GET /api/journal?player=<id>`

`{"player", "log": {"path", "entries", "ok", "problems"}, "proofs": [{"quest", "files": {"proof", "demo", "tex",
"pdf"}, "log_entry": {"seq", "hash", "at", "category", "retracted"} | null, "verified": {"log", "in_log", "demo"}}]}`
- one item per saved `.lean` file; each file as `{path, hash}` or `null` when missing;
- `log_entry`: the effective log entry whose `what` holds the proof file's current hash;
- `verified.log`: the log verifies; `verified.in_log`: such an entry exists (a changed `.lean` file has none);
  `verified.demo`: the demo verifies (demo-1 §5 steps 1–4) and its hash is in the same entry's `what`.

`GET /api/journal/file/<path>?player=<id>` returns one of the player's files (`.lean`, `.json`, `.jsonl`, `.tex`,
`.pdf`) by its path in the journal; nothing outside the player's folder.

## 5. What a saved proof does not prove

As log-1 §7 and demo-1 §6: the category and the notes are declarations; the verdict is "accepted by Lean on this
provider" (play-api-1 §4); a local helper's witnesses prove nothing to anyone else.

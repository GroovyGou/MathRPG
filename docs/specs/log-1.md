# mathrpg-log/1: the contribution log

Status: draft for review (MR-0036). Decisions P1 and P5 (23.11.2026). Reference implementation:
`world/contrib.py`; tests: `world/test_contrib.py`.

The log answers one question: **who contributed what, on top of what, and how**. It does not change play, and it is
separate from the map (atlas §5, "Credit follows F6 and stays separate from play").

## 1. File and encoding

- A log is a UTF-8 text file with one JSON object per line (JSON Lines). Lines are only ever appended.
- **Hashes** are written `sha256:` followed by 64 lowercase hex digits.
- **Canonical form** of an object: JSON with keys sorted, no insignificant whitespace (`","` and `":"` separators),
  non-ASCII characters written as themselves, encoded as UTF-8.
- The **hash of an entry** is the SHA-256 of the canonical form of the entry *without* its `hash` field.
- The **genesis** `prev` is `sha256:` followed by 64 zeros.

## 2. Entry

| Field | Type | Meaning |
|---|---|---|
| `v` | `"mathrpg-log/1"` | format |
| `seq` | integer | 0 for the first entry, then +1 per entry |
| `who` | string | member id (`[a-z0-9][a-z0-9._-]{0,63}`); never an e-mail address or a real name |
| `what` | list of hashes | content hashes this entry contributes (a declaration's L5 provenance hash, a file, a demo, a report) |
| `on` | list of hashes | parent hashes: the content this entry builds on |
| `how` | object | how the work was done, see §3 |
| `kind` | string | `route`, `fog`, `audit`, `replicate` (the F6 kinds), or `correction` (§5) |
| `at` | string | **server** time, UTC, `YYYY-MM-DDTHH:MM:SSZ`; set by the server on append, never by the client |
| `prev` | hash | hash of the previous entry (genesis for `seq` 0) |
| `category` | string | optional, not on corrections: the declared run category, §3a (added in MR-0057) |
| `corrects` | hash | only on `correction` entries: the entry being corrected |
| `fix` | object | only on `correction` entries, see §5 |
| `hash` | hash | hash of this entry (§1) |

No other fields are allowed. `category` is the only optional field. `what` and `on` hold distinct hashes; `what` is
non-empty except on corrections.

F6 kinds (design/atlas.md §5): `route` authoring a route (a proof), `fog` lifting fog (formalising a missing
statement), `audit` auditing, `replicate` replicating.

## 3. `how`

| `mode` | Other fields | Meaning |
|---|---|---|
| `human` | none | the member says they did it without AI tools |
| `ai-recorded` | `model`, `version` (required), `demo` (optional hash of a mathrpg-demo/1 file) | AI calls went through our tools and are on record; the demo, if given, holds every call by prompt and response hash |
| `ai-declared` | `model`, `version`, `note` (all optional) | the member declares AI help that our tools did not record |

`human` and `ai-declared` are **declarations**: the log records them and does not check them. Only `ai-recorded`
with a `demo` is backed by a record, and even then only for what passed through our tools (see demo-1.md §6).

## 3a. `category`: the run category (design note D3, MR-0057)

Version note: added on 23.11.2026 (MR-0057). The format stays `mathrpg-log/1`: entries written before the field
existed have no `category` and stay valid, with the same hashes.

| `category` | Meaning |
|---|---|
| `human` | the player declares the proof was found without AI tools |
| `ai-assisted` | the player declares AI help, recorded or not |
| `automated` | the player declares the proof was produced by a program, with no more than supervision by a person |

- **The player declares it on save.** The game never infers it, and nothing checks it: like `human` and `ai-declared`
  in §3, it is a declaration.
- **It must agree with `how`:** `category` is `human` exactly when `how.mode` is `human`. The server writes
  `how: {"mode": "human"}` for `human`, and `how: {"mode": "ai-declared", …}` for the other two, with the `model`,
  `version` and `note` the player gives.
- **Entries without the field** have the category mapped from `how`:

  | `how.mode` | category |
  |---|---|
  | `human` | `human` |
  | `ai-recorded`, `ai-declared` | `ai-assisted` |

  `automated` is never the result of the mapping; only a declaration (the field, or a correction that sets it) gives
  it.
- **Corrections** (§5) may set `category`, alone or with `how`. The corrected entry's `how` and `category` must still
  agree (§4 rule 6). A correction entry itself has no `category` field.

`world/contrib.py`: `category_of(entry)` gives the category of any entry; `contrib.py verify` reports how many counted
entries (after the authors' own corrections) fall in each category.

## 4. Validity of a log

A log is valid when, for every line in order:

1. it parses as a JSON object with exactly the fields of §2, all well formed;
2. `seq` is the line's index; `prev` equals the previous entry's `hash` (genesis for the first);
3. `hash` equals the recomputed hash;
4. `at` is not earlier than the previous entry's `at` (the server clock never goes back in the log);
5. a `correction` refers, through `corrects`, to an **earlier** entry that is not itself a correction;
6. a declared `category` agrees with `how` (§3a), on the entry and on the entry as a correction leaves it.

Any change to an earlier line, any reordering, insertion or deletion breaks rule 2 or 3 at that line or the next.

## 5. Corrections

Nothing is rewritten. A mistake is fixed by appending a `correction` entry (`what: []`, `on: []`) with:

- `corrects`: the hash of the entry it fixes;
- `fix`: either `{"retract": true}` (the entry no longer counts) or `{"set": {...}}` with any of:
  - `how` (a new `how` object),
  - `kind` (a new F6 kind),
  - `on` (a new parent list),
  - `category` (a new run category, §3a),
  - `what` (a new list that must be a **subset** of the original `what`: a correction can withdraw a claim, never add
    one, so it can never back-date a contribution).

`who` cannot be corrected. A wrong `who` is fixed by retracting the entry and appending a new one, which counts from
its own position.

**Who may correct.** Anyone may append a correction. It is **applied** only when its `who` is the corrected entry's
`who` or one of the log's editors (a list the server publishes beside the log). Other corrections stay in the log as
**disputes**: visible, not applied.

The **effective view** applies the applied corrections in log order. A retracted entry stays retracted; a later
`set` on it is ignored.

## 6. Priority

The **priority holder** of a hash `h` (normally a declaration's L5 provenance hash) is the first entry in log order,
in the effective view, that is not retracted and whose `what` contains `h`. Its position is its original position:
corrections never move an entry. If that entry is retracted or `h` is withdrawn from its `what`, priority passes to
the next such entry.

Priority says who first put a hash on record on this server, at the server's time. It says nothing about who first
had the idea elsewhere.

## 7. What the log does not prove

- `human` and `ai-declared` are declarations; outside help (a person, a book, an AI used outside our tools) is only
  ever a declaration.
- The `at` field is the server's word. Independent timestamping of chain heads (for example by a public timestamp
  service) is a later step and not part of this format.
- The log proves order and integrity of its own lines, not the truth of their content: a `route` entry's proof is
  checked by the checker, not by the log.

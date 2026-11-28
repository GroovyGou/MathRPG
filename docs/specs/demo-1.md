# mathrpg-demo/1: demo files

Status: draft for review (MR-0036). Decisions P1 and P5 (23.11.2026). Reference implementation:
`world/demo.py`; tests: `world/test_demo.py`; fixture: `world/fixtures/demo/`.

A demo is the engine's own record of one working session. The idea comes from speedrun demos (`.dem` files in
Half-Life), which a game can play back; the format here is our own. A demo can be **replayed** and **checked**, and
because the server timestamps its chain heads while the session runs, it cannot be back-dated.

## 1. What is recorded: semantic steps only

| Event `type` | Fields | Meaning |
|---|---|---|
| `read` | `path`, `content` | a file was read; only its content hash is stored |
| `edit` | `path`, `before`, `after`, `diff` | a file edit, as a diff (§3); `before` is the file hash before (`null` for a new file), `after` the hash after |
| `tactic` | `path`, `decl`, `tactic`, `ok`, `before`, `after`, `message` | a tactic attempt in `decl`; `before` and `after` are goal states `{"hash", "text"}` (`after` is `null` when the attempt failed); `message` is the checker's message or `null` |
| `encounter` | `encounter`, `move`, `state` | a move in an encounter, with the hash of the encounter state after the move |
| `ai` | `tool`, `model`, `version`, `prompt`, `response` | an AI call through our tools: the prompt and response by hash only, with model and version |
| `check` | `path`, `file`, `state`, `verdict`, `goal` | a check by the provider (play-api-1 §3) of `path` as it is now; `file` is its hash, `state` `done` or `failed`, `verdict` the play-api-1 verdict object (`null` when the job failed), `goal` the hash of the goal text at the cursor or `null` |
| `end` | `files` | closes the session: `{path: hash}` for every file in the session's state |

Every event also has `seq` (0, 1, 2 …), `prev` and `hash` (§2).

**Version note (MR-0057, 23.11.2026): the `check` event.** The workbench's sessions are recorded by the check provider
(`server/save.py`): for each check job that finishes, an `edit` of the quest's file when the checked file differs from
the last one (the diff of the proof span), then one `check` event, then a server witness of the new head. A cancelled
job checked nothing and is not recorded. The format name stays `mathrpg-demo/1`: demos without `check` events are
unchanged; a verifier from before MR-0057 rejects a demo that has them as an unknown event type. A `check` event
holds the goal by hash only; the verdict's fields are the provider's.

**Not recorded, by design:** keystrokes, typing rhythm or any other timing pattern, mouse movement, the screen,
audio, video, the clipboard, other programs, and the text of AI prompts and responses (hashes only). Events carry no
client time at all; the only times in a demo are the server's witness times (§4). A demo records *what* was done to
the mathematics, never *how a person behaved* while doing it.

## 2. File, hashes and the chain

A demo is one UTF-8 JSON file (`*.demo.json`):

```json
{"format": "mathrpg-demo/1",
 "header": {"session": "...", "who": "...", "start": {"Path.lean": {"hash": "sha256:...", "text": "..."}}},
 "events": [ ... ],
 "witnesses": [{"head": "sha256:...", "at": "2026-11-23T10:00:00Z"}]}
```

- Hashes, canonical form and member ids are as in log-1.md §1–2.
- `header.start` holds the text of every file the session edits, as it was at the start, with its hash. Files only
  read are not included; their `read` events hold their content hashes.
- The **header hash** is the hash of the canonical form of `header`.
- Each event's `hash` is the hash of its canonical form without `hash`. The first event's `prev` is the header hash;
  every later `prev` is the previous event's `hash`.
- The last event, and only the last, is `end`.

## 3. Diffs

A `diff` is a list of hunks `{"at": n, "del": [...], "add": [...]}` in increasing order of `at`, where `n` is a
0-based line index into the file **before** the edit, `del` the exact lines removed there and `add` the lines put in
their place. Lines keep their line endings, so the file is rebuilt byte for byte. A hunk whose `del` does not match
the file at `at` cannot be applied, and the demo is rejected. Hunks do not overlap.

## 4. Witnesses

While the session runs, the client sends the current chain head to the server from time to time; the server answers
with its own time, and both are recorded in `witnesses` as `{"head", "at"}`. The server keeps its own copy of the
witnesses, so a client cannot invent them. Rules:

- every `head` is the hash of an event in the chain;
- the heads appear in chain order (strictly increasing position), and the `at` times never go back;
- there is at least one witness, and the last one is the `end` event (the server witnesses the session's close).

A demo whose events were rewritten after a witness no longer contains the witnessed hash.

## 5. Verification

`python3 world/demo.py verify FILE [--lean]` checks, in order:

1. **Shape**: the format, header and every event have exactly the fields of §1–2, well formed.
2. **Chain**: `seq`, `prev` and `hash` of every event; exactly one `end`, last. A tampered, inserted, deleted or
   reordered event fails here.
3. **Witnesses**: §4.
4. **Replay**: starting from `header.start` (each text must match its hash), apply every `edit` in order; the file's
   hash must equal `before` before the edit and `after` after it. `read` events of a file in the state must match its
   current hash, and so must the `file` of a `check` event. Goal-state hashes must match their texts. At `end`, `files` must equal the replayed state exactly.
5. **Lean** (`--lean` only): each final `.lean` file is written to a temporary directory and checked with
   `timeout 10m lake env lean`, with `#print axioms` appended for each `theorem`/`lemma` it declares. The report
   records whether Lean accepted the file and the axioms of each declaration; a declaration that depends on
   `sorryAx` fails the check. One Lean process at a time.

The verifier prints a JSON report and exits 0 when every step passed, 1 otherwise.

## 6. What a demo cannot prove

- **Outside help is still a declaration.** A demo shows what went through our tools. Help from a person, a book, a
  web page, or an AI used outside our tools leaves no trace in it; a contributor states such help in the log's `how`
  (`ai-declared` or a note), and that statement is not checked.
- A demo does not show who sat at the keyboard: `who` is the account that ran the session.
- AI calls are recorded by hash; the demo proves that a call with that prompt and that response happened through our
  tool, not what the text said, unless someone holding the text shows it matches.
- Witness times bound *when* the chain heads existed, at the server's word; they do not time individual steps.
- A replay proves that the edits produce the final files; whether those files prove the statement is the checker's
  job (step 5, or the server's own checker).

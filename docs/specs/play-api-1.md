# play-api-1: the check provider's API

Status: draft (23.11.2026).
- Reference servers: `server/play.py` (checks only), `server/save.py` (adds saving, notes and videos), `server/upstream.py` (adds upstream patches).
- Tests: `server/test_server.py`.
- Design: `design/game-shell.md` §4 and §4a.

A **check provider** runs Lean, TeX and Manim jobs for the game. The game runs in the browser, and only these jobs leave it. The same API is served three ways:
- by a local helper on the player's machine;
- by a hosted service;
- by an institution.

A provider never stores anything but the jobs in its queue and the witnesses it gave.

All bodies are UTF-8 JSON. Every response carries `"api": "play-api-1"`. Errors are `{"error": "<code>", "detail": "<text>"}` with an HTTP status of 400, 404, 409, 413, 429 or 503.

## 1. Quests

`GET /api/quests` → `{"quests": [{"world", "name", "keyword", "file", "line_start", "line_end", "statement_lean", "statement_sha256", "proof_lean", "environment", "available"}]}`
- A quest record is the card (`mathrpg-quests/1`) plus two fields:
  - `environment`: the name of the Lean environment the quest is checked in;
  - `available`: whether this provider has that environment installed.
- A quest is addressed as `<world>/<name>`, for example `training/MathRPG.Training.add_comm` or `flt/FLT.Bosses.B4_proof`.

`GET /api/quest/<world>/<name>` → one record, with the file's whole text as `source`. The text is LF-normalised; it is the file the proof is put into.

## 2. Checks

`POST /api/check` with `{"quest": "<world>/<name>", "proof": "<text>", "cursor": {"line": n, "column": n}}` → `{"job": "<id>", "position": n}`.

**How the provider rebuilds the file.** It takes the quest's source and puts `proof` in place of the quest's proof span. Nothing else of the file can be sent.

**It refuses before queuing:**
- `400 statement_changed`: the bytes of the statement span no longer hash to `statement_sha256`. This happens when the provider's source differs from the card;
- `400 forbidden`: the proof contains a construct that can switch off checking or run code while Lean checks it: `set_option` with any `debug.` option, `skipKernelTC`, any `#` command (`#eval`, `#print`, …), the commands that run or define code or syntax (`run_cmd`, `run_tac`, `run_elab`, `run_meta`, `by_elab`, `elab`, `macro`, `syntax`, `notation` and the like, `initialize`), new declarations or scopes (`theorem`, `def`, `instance`, `namespace`, `section`, `end`, …), and `unsafe`, `implemented_by`, `extern` and `native_decide`. Comments and strings are not searched. The proof can only be a proof of the quest's statement;
- `413 too_large`: the proof is over 200,000 bytes;
- `503 environment_missing`: the quest's environment is not installed on this provider;
- `429 queue_full`: more than 20 jobs are waiting.

**Where the cursor is.** `cursor` is in the *rebuilt* file (1-based line, 0-based code-point column), where the goal is wanted. If it is omitted, the goal is not computed.

**How the job runs.** One job runs at a time, in the order received.

## 3. Jobs

`GET /api/job/<id>` → the job record:

```json
{"job": "…", "kind": "check", "state": "queued|running|done|failed|cancelled", "position": 0,
 "messages": [{"line": 1, "column": 0, "end_line": 1, "end_column": 5, "severity": "error|warning|information", "text": "…"}],
 "goal": "… or null",
 "verdict": {"compiles": true, "sorry": false, "axioms": ["propext"], "axioms_known": true,
             "standard_axioms": true, "statement_ok": true, "accepted": true},
 "seconds": 12.3, "limit": "time|memory|null"}
```

**Message lines** refer to the rebuilt file. The provider's own `#print axioms` line is removed from `messages`, and its result is reported in `verdict` instead.

**The verdict fields:**
- `compiles`: no message has severity `error`;
- `axioms`: the axioms the target depends on, from `#print axioms <target>`, which the provider appends at the end of the file;
- `axioms_known`: that line produced its answer. If not (for example after `#exit`), the verdict cannot be accepted;
- `sorry`: `sorryAx` is among the axioms;
- `standard_axioms`: the axioms are within `propext`, `Classical.choice` and `Quot.sound`;
- `statement_ok`: the statement bytes are the quest's;
- `accepted`: all of these hold, which means `compiles`, `axioms_known`, `standard_axioms`, `statement_ok`, and not `sorry`.

**`limit`** is `time` when the job was stopped at its time limit, and `memory` when Lean ran out of memory.

`DELETE /api/job/<id>` cancels a queued or running job.

**Retention.** Jobs are kept in memory for one hour after they finish, and are not written to disk.

## 3a. Aphorism proofs

`POST /api/aphorism-proof` with `{"spec": {…}, "environment": "mathlib"}` → `{"job": "<id>", "position": n}`. The spec is the one `world/aphorism_proof.py` reads (design: `design/aphorism-proofs.md`): `id`, `theorem`, `checkpoints` (statements with an optional `sentence` and `source`), `closers`, `budgets` and `orders`.

**It refuses before queuing:**
- `400 forbidden`: a statement contains a construct of §2 (comments and strings are masked first), or a comment, a string literal, `sorry`, `admit`, `set_option` or unbalanced brackets;
- `400 bad_request`: a closer that is not on the tool's list, more than 3 closers, more than 2 budgets, a budget over 400,000 heartbeats, or imports other than `Mathlib`;
- `413 too_large`: more than 12 checkpoints (the theorem included);
- `503 environment_missing` and `429 queue_full` as in §2.

**How the job runs.** The job runs the greedy merge in rounds. Each round is one Lean run in the sandbox: one file that imports Mathlib once, with one `set_option maxHeartbeats b in example … := by C` line per gap and an end marker. A gap closes when its line has no error and no `sorry` warning. A run without its end marker fails the job. The job stops after 20 minutes in total.

`GET /api/job/<id>` → `{"job", "kind": "aphorism-proof", "state", "position", "id", "runs", "result", "seconds", "limit"}`. When `state` is `done`, `result` is the record `world/aphorism_proof.py` writes (k per frame, the chains, necessity, the decided gaps), without the Lean sources. A failed job has `error: "incomplete"` and `limit` (`time` or `memory`), or the runner's error.

## 4. Isolation (what a provider must do)

A check runs **code from the proof**, because Lean runs `#eval`, `run_cmd` and macros while it checks. A provider must:
- run each check as an unprivileged account with **no network**, not even loopback;
- run it in a fresh, private temporary directory, deleted afterwards;
- make the Lean environment read-only;
- set a time limit, a memory limit and a process limit;
- give the check no way out of the sandbox: in WSL, no Windows drives (`[automount] enabled = false`) and no Windows programs (`[interop] enabled = false`, and the `WSLInterop` handler unregistered);
- end every process a check started when the check ends;
- refuse to run when its isolation is not in place (**fail closed**).

The provider and `tools/serve.py` answer only requests addressed to `127.0.0.1` or `localhost`, refuse requests from other sites (their `Origin` or `Sec-Fetch-Site`), and accept a body only as `application/json`. A web page the player visits cannot start a check or read a journal.

The verdict reads the axioms of the quest's own name only: the provider appends `#print axioms _root_.<name>` and ignores an answer about any other name.

The reference provider in the reference sandbox (a WSL distribution) does this with:
- the user `mathrpg-check`;
- the nft table `inet mathrpg_check`;
- the cgroup `/sys/fs/cgroup/mathrpg-check` (memory, processes), with one child cgroup per check, killed when it ends;
- a check of `/proc/mounts` and `binfmt_misc` before every check (no Windows drive, no interop);
- `timeout` and `prlimit`;
- `setpriv` with `no_new_privs` (`server/setup-check-sandbox.sh`).

**What this version does not check yet: the kernel.** A proof that changes the elaborator (for example with a custom `elab`) could in principle add a declaration the kernel never saw. the independent kernel re-check of the target is the planned remedy; until then, an accepted verdict means "accepted by Lean on this provider".

## 5. Notes and videos

The saving provider (`server/save.py`) serves both routes and uses the check queue from §3. The provider needs the repository's `video` renderer alongside its `server` and `world` modules.

- `POST /api/notes/render` with `{"tex": "…"}` accepts a LaTeX fragment of at most 200,000 UTF-8 bytes. It supports ordinary math and text commands and selected math and list environments. The provider supplies the document wrapper and runs pdfLaTeX with shell escape disabled and restricted file access. It returns a PDF and up to 20 SVG pages when a converter is available. TeX errors are reported in `messages` with source-relative, 1-based `line` numbers.
- `POST /api/video` accepts `{"spec": {…}}` for a timed scene or an [argument scene](scene-1.md), or `{"mode": "card|replay", "quest": "<world>/<name>"}` for a card or proof replay. A replay uses the most recent 20 events from the current demo, or the saved demo when there is no active session. It requires a check to have been recorded. A video job returns an MP4 and a manifest.
- Both endpoints accept an optional `player` (default `player`) and `quest`. They respond with HTTP 202 and `{"job", "position"}`. After completion, `GET /api/job/<id>` lists `files: [{"name", "hash", "type"}]`. `GET /api/media/<id>/<name>` (optionally `?player=<id>`) returns `{"name", "type", "base64"}` for that player's file. This JSON form also works through the game's JSON proxy. Output is limited to 24 MB per job and kept with the job for up to an hour, with a 96 MB provider-wide media cache.

Save attaches completed renders via `POST /api/save` with `media_jobs`, a list of up to 20 job ids for the same player and quest. The optional `check_job` field identifies the accepted check the player intends to save. The provider stores the attached files under the player's `attachments/<job>/` directory. The demo records each path and SHA-256 as a `read` event before the witnessed `end`. `GET /api/journal` exposes those path and hash pairs with a file verification flag, plus the last demo witness's time as `witness_at`. As with the existing proof files, the browser can fetch a saved attachment from `GET /api/journal/file/<path>?encoding=base64`.

## 6. Witnesses (demo-1 §4)

`POST /api/witness` `{"head": "sha256:…"}` → `{"head", "at"}`. `at` is the provider's UTC time, in seconds. The provider appends every witness to its own file.

A local helper's witness proves nothing to anyone else. Only a registry's witness counts for credit (`design/claiming.md`).

## 7. Health

`GET /api/health` → `{"api", "isolation": {"user": bool, "network_blocked": bool, "cgroup": bool}, "environments": {"name": {"toolchain", "available"}}, "queue": n}`.

The game shows it in the settings.

## 8. Sending a proof upstream

Reference: `server/upstream.py` (on top of `server/save.py`); tests: `server/test_upstream.py`. Design: `design/game-shell.md` §6.

Only worlds of an outside project (FLT) send upstream. Such a world has an `upstream` object in the provider's `worlds.json`:
- `mirror`: a **local** git folder with the project's history. A URL is refused: the provider never fetches;
- `ref`: the mirror's newest commit to compare with (default `HEAD`);
- `pin`, `repository`: default to the card's `project.commit` and `project.repository`;
- `contributing_url`: the project's contributing guide (default: the repository page).

`POST /api/upstream/patch` with `{"quest", "player"?, "author_name", "author_email", "writeup_url"?}` →
`{"quest", "player", "pin", "repository", "patch", "patch_file", "pr_title", "pr_text", "pr_file", "pr_record", "freshness", "contributing_url", "issues_url", "posted": false, "note"}`.
- It works on the player's **saved** proof (`POST /api/save`), and only when the saved file, its demo and the log verify and the demo's last check was accepted.
- **`patch`** is a `git format-patch` of one commit on the pin. It changes the quest's proof span and nothing else: the saved file must equal the source outside the proof (`409 not_the_proof_only`), and the pin's file must equal the provider's source (`409 source_not_at_pin`).
- **The author** is `author_name` and `author_email` as typed into this request. No git configuration is read (system and global config are off, `HOME` is a fresh temporary folder). The commit date is the log entry's time, so the same save gives the same patch.
- **`pr_text`** is Markdown made from `pr_record` (`mathrpg-upstream-pr/1`) alone. It covers: the statement; what it closes (the quest, its impact, the quests waiting on it, its critical-path position, and no guessed issue number); the run category; the check summary (Lean version, environment, pin, axioms, log entry and demo hashes); the write-up link if the player passed `writeup_url`; the freshness; and the contributing guide.
- The patch and the text are also written to `play-data/<player>/upstream/<world>/<name>.patch` and `.pr.md`.

`POST /api/upstream/freshness` with `{"quest", "player"?}` → `{"quest", "freshness"}`. With a player, it also tries that player's patch.

**Freshness.** `{"outcome", "label", "why", "detail", "pin", "newest", "ref", "behind", "pin_is_old", "file", "found_in"}`, checked at the newest commit of the mirror. The quest's declaration is looked for in its file, then in every `.lean` file naming it. The first rule that holds decides:

| `outcome` | `label` | When |
|---|---|---|
| `moved` | moved | `why: not_found`: no declaration of that name at the newest commit |
| `closed_upstream` | closed upstream | `why: proved`: the declaration has a proof without `sorry` |
| `moved` | moved | `why: file_moved`: it is in another file; `why: statement_changed`: its statement bytes differ |
| `patch_does_not_apply` | the patch does not apply | `git apply --check` of the patch fails at the newest commit |
| `still_open` | still open | otherwise |

`behind` counts the commits from the pin to the newest commit; the game says the pin is old when it is above 0.

**Never posts.** The provider does not push, fetch or open anything, and makes no network connection for this (git's transports other than `file` are switched off). The player opens the pull request themself, under their own account, after reading the project's contributing guide.

Errors: `400 bad_request` (author or link missing or malformed), `404 no_such_quest`, `404 no_upstream`, `409 not_saved`, `409 not_verified`, `409 retracted`, `409 not_accepted`, `409 not_the_proof_only`, `409 source_not_at_pin`, `409 git_failed`, `503 mirror_missing`, `503 no_pin`.

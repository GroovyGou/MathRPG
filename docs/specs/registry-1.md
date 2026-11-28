# mathrpg-registry/1: declarations, witnesses, results, parties and committee decisions

Status: draft for review (MR-0060). It follows the decision of 23.11.2026 in `design/claiming.md`.
- Reference implementation: `registry/core.py` (records and rules), `registry/registry.py` (server and command line) and `registry/ed25519.py` (signatures).
- Tests: `registry/test_registry.py`.
- Fixture: `registry/fixtures/registry-1/`, built by `registry/make_fixture.py`.

A registry keeps only what must be shared and must not be back-datable: who declared on which quest and when, the
registry's witness of chain heads, and the hashes of results. Proof files, demos, write-ups and videos stay with their
authors. A registry is one small program with one append-only file. A university, a class or another game can run its
own. A game names its registry by URL and public key (`design/claiming.md` §4).

Everything in §5 is a pure function of the file. Any client holding the file can repeat every check and every credit
offline, and must get the same answer as the registry.

## 1. Encoding

The same encoding as `log-1` §1:
- **Canonical form**: JSON with keys sorted, `","` and `":"` separators, non-ASCII characters written as themselves, encoded as UTF-8.
- **Hashes** are `sha256:` followed by 64 lowercase hex digits.
- **Genesis** `prev` is `sha256:` followed by 64 zeros.

New in registry-1:
- **No floating-point numbers** anywhere. Distances and thresholds are integers in parts per million (ppm, 0..1000000), so every client writes the same canonical bytes.
- **Keys.** A key is an Ed25519 public key (RFC 8032), written `ed25519:` followed by its 32 bytes as 64 lowercase hex digits. A player makes their key pair on their own machine. The key is the player's identity on every registry: there are no accounts and no passwords.
- **Signatures** are 64-byte Ed25519 signatures, written as 128 lowercase hex digits.
- **Times** are UTC, `YYYY-MM-DDTHH:MM:SSZ`, and are always the registry's.

## 2. Records

A record is a JSON object with:
- `type`;
- `by`, the key of its author;
- `sigs`, an object `{key: signature}`;
- the fields of its type, listed below.

No other fields are allowed.

**Record signature.** Each signature signs the bytes `"mathrpg-registry/1 record "` followed by the canonical form of
the record without `sigs`. `sigs` must hold exactly the required signers, and every signature must verify:

| type | Fields | Required signers | Meaning |
|---|---|---|---|
| `registry` | `name`, `lapse_days`, `route_threshold` (ppm), `max_record_bytes`, `committee` (list of keys), `quorum` | `by`, which is the registry key | the registry's header; the first entry, and only the first |
| `player` | `name` | `by` | a chosen display name: 1-40 characters, no `@`, no control characters, no leading or trailing spaces. The latest one counts |
| `declaration` | `quest`, optional `party` | `by` | "I started working on this quest" (§5.1) |
| `witness` | `head` | `by` | the registry witnesses a hash, normally a demo chain head (`demo-1` §4) |
| `attempt` | `quest`, `head`, optional `party` | `by` | a witness on a quest: a check of that quest, by the hash of the demo head only |
| `result` | `quest`, `kind`, `category`, optional `party`, and the fields of the kind | `by` | a contribution, by hash (below) |
| `party` | `name`, `members` (list of `{key, roles}`) | every member | a party; `by` is a member; `roles` are CRediT roles (below) |
| `decision` | `about`, `verdict`, `committee`, `evidence`, `note` | every committee member | a committee's decision about an entry (§5.5) |

**Field details**
- `quest` is a string of 1-200 characters without control characters: the quest's id in the world that names this registry (`quests-1`).
- `head`, `party`, `about` and `of` are hashes. `party` and `of` name the **entry hash** (§3) of an earlier record.
- **Result kinds**:
  - `proof`, with `proof` (the proof file's hash), `demo` (the demo file's hash), `head` (the demo's `end` event hash), `closure` (§5.4) and `distances` (§5.4);
  - `writeup` (MR-0057) and `video` (MR-0058), each with `of` (the entry hash of the proof result it explains) and `file` (the file's hash).
- `category` is the run category of design note D3: `human`, `ai-assisted` or `automated`.
- **CRediT roles**, in kebab case: `conceptualization`, `data-curation`, `formal-analysis`, `funding-acquisition`, `investigation`, `methodology`, `project-administration`, `resources`, `software`, `supervision`, `validation`, `visualization`, `writing-original-draft`, `writing-review-editing`.
- A decision's `verdict` is `reject` or `uphold`. `evidence` is a list of distinct hashes: the demo files, logs and witness chains the committee looked at. `note` is at most 280 characters.

**Size limit.** The canonical form of a record must not exceed the header's `max_record_bytes`. The header itself is limited to 4096 bytes. The reference registry uses 2048 bytes, and the fixture's largest record is about 1 KB.

**No personal data beyond a chosen name.**
- No field holds an e-mail address, a real name, an address or a password.
- The display name is the only free text about a person.
- A decision's `note` is about the mathematics, not about people.

## 3. The file: a chain of entries

A registry file is UTF-8 JSON Lines. Lines are only ever appended. Each line is an **entry**:

| Field | Meaning |
|---|---|
| `v` | `"mathrpg-registry/1"` |
| `seq` | 0 for the first entry, then +1 |
| `prev` | the previous entry's `hash` (genesis for `seq` 0) |
| `at` | the registry's time when it appended the entry |
| `rec` | the record (§2) |
| `hash` | SHA-256 of the canonical form of the entry without `hash` and `wsig` |
| `wsig` | the registry's signature of the bytes `"mathrpg-registry/1 entry "` followed by `hash` (as ASCII) |

The registry's public key is `rec.by` of entry 0. Entry 0 is a `registry` record signed by that key.

`wsig` is how the registry **signs witness times**. Because `hash` covers `at`, `seq`, `prev` and the record, one
signature binds the record to its time and to its place in the chain. A client that pinned the registry's key can show
any single entry to a third party as the registry's signed word that this record existed at that time.

## 4. Validity: what `verify` checks

A registry file is valid when every line, in order:

1. parses as an entry with exactly the fields of §3, and its record has exactly the fields of §2, all well formed and within the size limit;
2. has `seq` equal to its index and `prev` equal to the previous entry's `hash`;
3. has a `hash` equal to the recomputed hash and a `wsig` that verifies with the registry key;
4. has an `at` not earlier than the previous entry's `at`;
5. carries record signatures by exactly the required signers, all valid;
6. has references that resolve to **earlier** entries:
   - a `party` field names a party record that has `by` as a member;
   - a `proof` result's `head` has an earlier attempt with the same quest, actor (§5.1) and head;
   - a `proof` result's `distances` has exactly one key per earlier `proof` result on the same quest;
   - `of` names an earlier proof result on the same quest;
   - a decision's `about` names an earlier entry, its `committee` is a subset of the header's `committee` pool, and it has at least `quorum` members.

Any change to an earlier line, any reordering, insertion or deletion breaks rule 2 or 3 at that line or the next. Re-signing a changed line needs the registry's private key.

**With the closures** (`verify --closures DIR`), each proof result's closure file must hash to `closure`, and each distance is recomputed (§5.4).

The registry admits a record only if the file is still valid with it appended. A client never has to trust that it did.

## 5. The claiming rules (`design/claiming.md` §1), as repeatable checks

### 5.1 Declarations and lapse

**The actor** of a record is its `party` if it names one, otherwise its `by`. Declarations, attempts and proof credit
are tracked per (quest, actor).

**Liveness.**
- A (quest, actor) pair has a declaration period:
  - `since`, the time of the declaration that opened it;
  - `last`, the time of its last activity.
- A period is **lapsed** at time `t` when `t - last >= lapse_days × 86400` seconds. `lapse_days` is 60 on our registries. At exactly 60 days it is lapsed.
- A **declaration** at time `t`:
  - if there is no period, or the period is lapsed at `t`, it opens a new period (`since = last = t`). This is the renewal; the earlier declarations stay in the file;
  - otherwise it sets `last = t`.
- An **attempt** at time `t` is **live** when a period exists and is not lapsed at `t`. A live attempt sets `last = t`. An attempt never opens or renews a period: only a declaration does.

**Nobody occupies a quest.**
- Any number of actors may declare on the same quest.
- No record is ever refused because someone else declared.

### 5.2 No proof without a declaration

The **first witnessed check** of a proof result is the earliest attempt in the file with the result's quest, actor and `head`.

A proof result earns credit only if its first witnessed check was live. So:
- a check witnessed before the declaration, or while the declaration had lapsed, earns no credit;
- witnessing the same head again after declaring does not help, because the first check stays the first.

### 5.3 Credit

Results are taken in file order. For each one:

1. If the latest decision whose `about` is this result has verdict `reject`: credit `none`.
2. **`writeup` / `video`**: credit `writeup` / `video` when `of` has credit `first` or `route`, otherwise `none`.
3. **`proof`**:
   - its first witnessed check was not live: credit `none`;
   - otherwise, if no earlier proof on the quest has credit: credit `first`, which **closes the quest**;
   - otherwise, let `d` be the smallest of its `distances` to the earlier proofs that have credit:
     - if `d >= route_threshold`: credit `route`;
     - if not: credit `none` (the same route).

Credit is a view of the whole file. A later committee decision can change it, and the file shows when it did.

### 5.4 Route distance (MR-0005, MR-0038)

- A proof's **closure** is its dependency closure, published by its author as a JSON list of names. `closure` is `sha256` of the canonical form of the sorted, distinct list.
- The distance between two closures A and B is the Jaccard distance in ppm, rounded down: `(|A ∪ B| - |A ∩ B|) × 1000000 // |A ∪ B|`, and 0 when both are empty.
- Distance 0 is the same route.
- `route_threshold` is set in the registry header. The fixture uses 200000. The real threshold is set by a later task, with numbers (`design/claiming.md` §2).

The author computes `distances` from the published closures. The registry does not run Lean and does not hold closures.
Anyone holding the closures repeats the computation (`verify --closures`).

### 5.5 Committees

The machine supplies evidence, never a verdict (D5).
- A `decision` is signed by every member of its committee.
- The members must come from the header's `committee` pool, and there must be at least `quorum` of them.
- The latest decision about an entry counts. Earlier ones stay in the file.

Who sits in the pool is the registry operator's choice and is published in the header.

### 5.6 A quest's state

A client reads a quest's state from the file alone (`registry.py state FILE QUEST [--now T]`, or `GET /registry-1/quest?id=QUEST[&now=T]`). The state holds:
- **who declared**: each actor in first-declaration order, with its display name, `since`, `last_activity`, `last_attempt`, number of declarations, and `lapsed` at `now` (default: the time of the last entry);
- **results**: each with its kind, category, author, credit and reason;
- `closed` and `closed_by`: the result with credit `first`;
- **routes**: the results with credit `first` or `route`.

## 6. The protocol over HTTP

Under the base URL `/registry-1`:

| Request | Answer |
|---|---|
| `GET /info` | `{format, key, header, count, head}` |
| `GET /entries?from=N&limit=M` | the entries `N..N+M-1` as JSON Lines (`limit` at most 1000) |
| `GET /quest?id=Q[&now=T]` | the quest's state (§5.6) |
| `POST /records` with a signed record | `201` with the new entry; `400` with `problems` when it would make the file invalid; `413` when the body is too large; `429` when rate-limited |

A client mirrors the file with `/entries`, verifies it offline, and pins the key from `/info` against the key that its
world names.

## 7. The reference registry

`registry/registry.py` uses only Python's standard library:
- one process and one append-only file;
- no database: the file is the state, rebuilt in memory at start.

It runs behind:
- **Rate limits**, in-memory token buckets:
  - per client address: 120 requests, refilled at 2 per second;
  - per key: 20 records, refilled at 20 per hour.
- **The size limit** of §2. Bodies over twice `max_record_bytes` are refused before parsing.
- **No personal data.**
  - Client addresses are used only for the rate limit, in memory, and are never written.
  - There is no access log.
  - The file holds keys, hashes, display names and committee notes.

**The registry key**
- It lives in a key file (64 hex digits, mode 0600), never in the registry file.
- The operator keeps it like any server secret. Losing it means starting a new registry with a new key.
- Players' own keys never reach the registry, only their public keys.

**Commands**

```sh
python3 -B registry/registry.py keygen KEYFILE
python3 -B registry/registry.py init --log REG.jsonl --key KEYFILE --name NAME [--committee KEY ...] [--quorum N]
python3 -B registry/registry.py serve --log REG.jsonl --key KEYFILE [--host 127.0.0.1] [--port 8765]
python3 -B registry/registry.py verify REG.jsonl [--closures DIR]
python3 -B registry/registry.py state REG.jsonl QUEST [--now T]
python3 -B registry/registry.py sign KEYFILE RECORD.json
python3 -B registry/registry.py post URL RECORD.json
```

**Ed25519.** `registry/ed25519.py` is our own implementation of RFC 8032 §5.1, written from the RFC's mathematics in
the standard library, so no dependency is needed (gate 1 does not apply). It is tested against RFC 8032 §7.1's
test vectors. Python integers are not constant-time, so it is meant for the registry's witness signatures and for
players' keys on their own machines, not for signing where an attacker can time the signer.

## 8. What the registry does not prove

- **Times are the registry's word.** The registry signs them, and anyone can check the chain. Independent timestamping of chain heads is a later step, as in `log-1` §7.
- **A registry can refuse or delay a record.** It cannot forge, back-date or reorder records without breaking the chain or its own signatures, but it can censor. Clients that mirror the file see gaps in time, not missing records.
- **A key is not a person.** It shows that the same key signed, not who held it.
- **A result is a claim by hash.** Whether the proof checks is Lean's job, on anyone's machine (`design/claiming.md` §4). Disputes go to committees.
- **The first witnessed check is per head.** An author who changes the demo makes a new head. What the rule binds is the declaration's time against the registry's witnessed time of the work that is finally published. The demo's own witnesses (`demo-1` §4) show when its chain existed.
- **Several registries.** Each world names exactly one registry (`design/claiming.md` §5). Declarations on another registry do not count on this one.

## 9. Open points

- **Committees.** Who forms the pool, and what the quorum is (`design/claiming.md` §5). The fixture uses a pool of three and a quorum of two.
- **The route threshold.** It is set by a later task, with numbers.
- **Where our registry runs** (gate 3). Nothing in this spec depends on it: anything that can run one Python process with one writable file, or that implements §§1-6 in another language, can be a registry.

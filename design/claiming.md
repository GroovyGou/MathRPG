# Claiming: declarations, not locks (decision, MR-0051)

Decided on 23.11.2026.

## 1. The decision

**A claim is a declaration, not a lock.** Working areas are not closed to others: a claim only records that this person has started working here.

1. **Declare.** A player declares "I started working on this quest". The registry witnesses the declaration and gives it a time (§4).
2. **No proof without a declaration.** A proof earns credit only if its author declared on that quest before the proof's first witnessed check. Playing offline is always allowed, but credit needs the declaration first.
3. **Nobody occupies a quest.** Any number of players may declare on the same quest. A declaration blocks no one.
4. **Visible to everyone.** "Working on it" is public: who, since when, and the last witnessed attempt.
5. **Lapse after 60 days.** A declaration lapses when 60 days pass with no attempt. An attempt is a witnessed check of that quest, and only the hash of the demo head is sent. A lapsed declaration can be renewed by declaring again; its history stays.
6. **Credit for proofs and for routes.** The first accepted proof closes the quest. Every later accepted proof that is a different **route** (MR-0005) also earns credit.

   The project's main aim: complex proofs given by AI should become understandable, and alternative proofs should be found for them. So these count as contributions:
   - a route;
   - a human write-up of an accepted proof (MR-0057);
   - an argument video (MR-0058).

   Each keeps its declared run category (design note D3).
7. **Disputes go to committees.** A committee collects the demo files, the logs and the witness chains, and decides. The machine supplies evidence, never a verdict (D5). The committee's decision is itself a record in the registry, signed by the committee.
8. **Classes.** Assignments are not hidden. They are for the students' own practice.
9. **Outside projects.** For FLT and any other outside project, that project's own mechanism always comes first. The game shows a declaration on such a quest as "working on it here". It never claims on the project's behalf and never posts there (MR-0059).

## 2. How different two proofs are

A route needs a measure that the data gives. The proposal is the Jaccard distance between the dependency closures of the two proofs: the MR-0038 metric, now applied to proofs instead of places.
- Two proofs with distance 0 are the same route.
- The threshold for "different", and whether the shape of the proof term should count too, are set in a later task with numbers.

## 3. Single player first; multiplayer as parties

- **The game is a single-player game.** Everything runs on the player's own machine (§4).
- **Multiplayer means parties.** A party has members and roles. The roles are CRediT roles, as in MR-0037: for example formalisation, writing, visualisation, checking.
- **A party's proof** carries one demo per member and one shared log entry that names the roles.
- **A party works through any git host.** It needs ours only for declarations and witnesses.

## 4. As little network and server as possible

The aims: keep the work that needs a network or a server to a minimum; let others develop the game's logic in their own ways, as a project; and keep the system portable, so that it could run on a university's server, for example.

**On the player's machine** (no server):
- the game;
- Lean checks, TeX and Manim (the local game server of MR-0055 runs on the player's machine, not on ours);
- demos, logs, write-ups and videos.

**On a registry** (small, portable, replaceable). Only what must be shared and must not be back-datable goes here:

| Record | Size |
|---|---|
| declaration (player, quest, time) | under 1 KB |
| witness (a hash and the registry's time) | under 1 KB |
| result (quest, the proof file's hash, the demo hash, category, route distance) | about 1 KB |
| party (members, roles) | about 1 KB |
| committee decision | about 1 KB |

- **No source, no demo content and no personal data beyond a chosen name.** Proof files and demos are published by their authors wherever they like (a git host, a paper); the registry keeps only their hashes.
- **Verification is repeatable by anyone.** Any machine with Lean can re-check a published proof. A registry does not need to run Lean. It may offer that later as a service.
- **Portable.** A registry is one small program, in the standard library, that keeps an append-only file. A university, a class or another game's community can run its own. A game names the registry it uses by URL and public key.
- **Other games.** The specs make the idea reusable for other mathematics projects. Any game that speaks the specs is a client:
  - `log-1`;
  - `demo-1`;
  - `quests-1`;
  - `writeup-1`;
  - `registry-1` (new).

**Our domain and our server**
- the reference registry for our own worlds;
- the static atlas data and the game files, behind a CDN;
- the public pages of results.

The heavy work, Lean, TeX and Manim, never runs on our server.

## 5. Open questions (for MR-0060)

- **Identity.** Either a key pair per player, made on their machine, which signs their records (the most portable), or accounts on each registry.
  - Python's standard library has no Ed25519 signatures, so keys mean a new dependency: gate 1.
  - Accounts mean secrets on the server: gate 4.
- **Several registries.** Can a quest be declared on more than one registry? The proposal: each world names exactly one registry.
- **Committees.** Who forms them, and how many members?
- **Where our registry runs.** A Cloudflare Worker next to the site, or a small server, is decided with the hosting work. Nothing in the spec may depend on that choice.

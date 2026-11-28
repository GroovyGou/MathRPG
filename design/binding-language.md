# Binding language (version 1) and V8: audits

The authoritative spec of the binding language is `records/design/mathrpg/binding-language.md` in the records. That
file is not in this repository, so this copy is partial. §1 summarises the checks V1–V7 **as the code has them**
(`world/world.py` `check_binding`, `world/encounter.py` `check_bindings`); where this summary and the records
disagree, the records win. §2 adds **V8** (MR-0013, 22.11.2026). V1–V7 are unchanged; V8 only reads the two new
tables, so every binding without them is checked exactly as before.

## 1. V1–V7 (summary, from the code)

A binding is a TOML file next to an exported cone (`Export.lean`), pinned by a lock file (`world.py lock`).

| Check | What it refuses |
|---|---|
| V1 | an unknown language version (`binding` must be 1), or a key outside the closed vocabulary |
| V2 | a Lean name that is not a declaration of the cone; a missing lock; a declaration changed since it was locked |
| V3 | a road that is not a direct dependency of the root |
| V4 | scenery that names a declaration (scenery carries no anchor) |
| V5 | a binding root that is not the cone's root |
| V6 | a road named twice; the root as its own condition |
| V7 | (encounter bindings, `encounter.py`) a game claim that is not the claim Lean proved |

The vocabulary of V1 now also admits the two top-level tables of V8, `goal` and `audit`; V8 checks what is in them.

## 2. V8: the goal and its audits

The kernel shows that *a* statement is proved. Fidelity asks whether it is *the* statement (raid-and-entry.md §2.3).

**When Mathlib has a definition** (for example `RiemannHypothesis : Prop`), the check is mechanical:
`world/fidelity.py goal` accepts a claim only when its type is literally the goal constant, and the goal's entry in
the claim's export carries the same type and body hashes as the goal in the pinned Mathlib (`#unfold_statement` of
the goal there). A binding may relax this with `allow_unfolded = true`: then a claim whose type hash equals the goal's
body hash (the goal's definition written out) passes too. The default is strict.

**When there is no definition** (most Langlands statements), two independent persons read the statement, helped by
the `#unfold_statement` view down to Mathlib's definitions, and record audits.

### Syntax

```toml
[goal]
lean = "RiemannHypothesis"     # the statement the raid is about: a declaration of the export
allow_unfolded = false         # optional, default false

[[audit]]
auditor = "person:ada"         # a person's id; "person:" is required
date = 2026-11-22              # the day of the reading (TOML date, or "YYYY-MM-DD")
reading = "every zero of ζ other than the trivial ones -2, -4, … lies on the line re s = 1/2"
verdict = "faithful"           # faithful | not faithful | unclear
depth = 3                      # the unfold depth the auditor saw
type_hash = "1234567890"       # the goal's type hash in the export the auditor read (fidelity.py fills it in)
```

Record audits with `world/fidelity.py audit`; it fills in `type_hash` from the export, appends the table to the
binding file, and refuses (writing nothing) an audit that breaks V8.

### V8 refuses

- an `audit` without a `[goal]` table; an unknown key in `goal` or in an `audit`; `allow_unfolded` that is not a boolean;
- a goal that is not a declaration of the export;
- an audit with a missing field, an empty reading, a verdict outside the three, a depth that is not a whole number
  ≥ 0, or a date that is not `YYYY-MM-DD`;
- an auditor that is not `person:<id>`: **a machine never audits** (agents, scripts and checkers have no `person:` id);
- a second audit of the same goal by the same auditor: **one audit per person**;
- an audit whose `type_hash` is not the goal's current type hash: the statement changed since it was read (stale).

### Audited

A goal is **audited** when V8 holds and **two different persons** say `faithful`. One audit, any number of audits by
one person, or `unclear` / `not faithful` verdicts never make a goal audited. `fidelity.py status` prints the state
and lists the dissenting auditors; a dissent next to two `faithful` audits is shown but does not undo them (this
follows the definition above; see the MR-0013 handover, Follow-ups).

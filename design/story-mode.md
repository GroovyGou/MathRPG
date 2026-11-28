# Story mode: a player's claim, translated, checked and measured (design, 28.11.2026)

Status: design only, not built. It extends the aphorism lab (`world/aphorism_lab.py`, Learn › Stories and frames) from
claims we wrote to claims a player writes. The working space is the workbench.

## The loop

1. **The player writes a story** in the workbench: a short claim in their own words, e.g. "quadratic reciprocity
   rests on Gauss sums" or "these two ideas are really the same".
2. **An AI assistant proposes translations**: several candidates, not one. Each says which Lean declarations it
   means, which measurement it uses (closure membership, rank, Jaccard distance, a share with a threshold) and which
   frames apply.
3. **Lean checks every candidate before it counts** (the rule below): the named declarations exist at the pin, a
   candidate statement elaborates, and two statements said to be the same are compared for definitional equality
   (`world/proof_audit.py`).
4. **The lab measures** each valid translation on the pinned tables, across its frames (`world/aphorism_lab.py`).
5. **The player sees two disagreements side by side:**
   - between the translations: if they agree, the story has a clear counterpart; if not, it is vague, and the screen
     shows where (supervaluation: a verdict that holds in every admissible precisification is clear);
   - between the story and the data: frame invariance and universality, as on the Stories cards.
6. **The player chooses** the translation they meant. That choice is theirs: the root of trust for "is this the
   statement I meant?" stays with a person. The choice is also data about how faithful the AI's translations are.
7. **No counterpart is a result too.** If no valid translation exists at the pin, the story is fog: it can become a
   quest (state it in Lean, prove it, check it).

## The rule

**An AI suggestion never counts as a counterpart until Lean has passed it.** A proposed declaration must exist, a
proposed statement must elaborate, and "the same statement" must be definitional equality checked by Lean. Until then
it is shown as a suggestion, in its own style, never as a place, a road or a result. The kernel decides what is
proved; the lab measures stories; the player decides what they meant.

## Where it runs

- In the browser (or Python): measurements on the pinned tables (fast; the public demo site can do this part).
- On a check provider (Lean + Mathlib, the player's own copy): validating candidates, comparing statements, checking
  new statements and proofs, re-ranking after new declarations.

## What is needed

The AI translation step (several candidates, with their measurement and frames), a candidate validator on the
provider (exists / elaborates / defeq), the lab run per candidate, a screen in the workbench for the two
disagreements and the player's choice, and a record of choices (with the player's consent) to measure translation
faithfulness.

# Test 2: rule, fixed before the run

This file was written and committed before `world/dominators.py` was run on Mathlib or on the FLT pin. Section "Test 2" of `design/external-tests.md` holds the question; this file makes its terms exact.

## Arithmetic statements
A place is an arithmetic statement when all of these hold, read from `rank/mathlib-logic.tsv`:
- its kind is `Π` or `Σ`, so it is a statement, not a definition;
- `q_fun = 0` and `q_type = 0`;
- its module starts with `Mathlib.NumberTheory.`, `Mathlib.Data.Nat.`, `Mathlib.Data.Int.` or `Mathlib.Data.ZMod.`.

The tables do not record the types in a statement. So this rule also lets in statements that mention ℝ or ℂ values inside number theory, and the candidate list has to be read with that in mind.

## Analytic places
A place is analytic when its module starts with one of these:
- `Mathlib.Topology.`
- `Mathlib.Analysis.`
- `Mathlib.MeasureTheory.`
- `Mathlib.Probability.`
- `Mathlib.Data.Real.`
- `Mathlib.Data.Complex.`
- `Mathlib.NumberTheory.LSeries.`
- `Mathlib.NumberTheory.ModularForms.`
- `Mathlib.NumberTheory.ZetaValues`
- `Mathlib.NumberTheory.EulerProduct.`
- `Mathlib.NumberTheory.Harmonic.`

`Mathlib.Order.Filter.` is not on the list: filters are order theory, and they are used for every limit.

## Corridors
- Take the statement's proof closure as a directed acyclic graph. Each place points to the places it uses.
- Add one root above every foundation place, that is, every place in the closure that uses nothing.
- A place d dominates the statement when every route from the root to the statement passes through d.
- The statement's **corridors** are the analytic places among its dominators, the statement itself excluded.

## Prediction (registered)
- For each control whose closure contains analytic places, the number of corridors is between 1 and 5.
  - Section "Test 2" said "at most 5 corridors" and "a short list, not a spread-out dependence". Zero corridors on an analytic closure would be the spread-out case, so it counts as a miss. This reading is written down here, before the run.
- A control whose closure has no analytic place is reported as "no detour", which is consistent with its elementary proof.
- The controls are:
  - `Nat.exists_infinite_primes`;
  - `Nat.infinite_setOf_prime_and_eq_mod`;
  - `legendreSym.quadratic_reciprocity`.
- The test holds when every control with an analytic closure meets the prediction. It fails when any such control does not.

## Exploratory, not part of the test
- **Doors:** the analytic places that the statement reaches by a route whose earlier places are all non-analytic.
- **Analytic share:** the analytic part of the closure, as a share.
- **The candidate list:** arithmetic statements whose closure contains analytic places, sorted by corridors (fewest first), then by doors, then by share.
- **FLT:** the same measures on the FLT pin's tables (`rank/flt.tsv`, `rank/flt-edges.tsv`, `rank/flt-modules.tsv`).

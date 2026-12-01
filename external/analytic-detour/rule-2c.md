# Test 2c: rule, fixed before the run

Test 2b failed on one control, Pell's equation (`Pell.exists_of_not_isSquare`, claim C-0024). Its Mathlib proof reaches analysis through two doors, `Real.sqrt` and `Real.sq_sqrt`, with no common gate, although both are one idea, √d (`notes.md`). Test 2c asks whether gates appear when the doors are counted by concept instead of by place. This file was committed before the test-2c code was written or run.

## What was seen before this rule
- The whole of test 2b's result summary: its verdict, its Q1 and Q2 numbers, and the doors and corridors of its seven controls.
- The top five rows of test 2b's statement list (the quadratic-reciprocity family and `ZMod.exists_sq_eq_prime_iff_of_mod_four_eq_one`). No other row of test 2b was read.
- For the new controls below, only their names, kinds and modules were looked up, to check that they exist. None of their measures was read.

## Concept maps
- **Primary map (decides the verdict):** a door's concept is its **module**. `Real.sqrt` and `Real.sq_sqrt` both live in `Mathlib.Analysis.Real.Sqrt`, so they become one concept.
- **Secondary map (frame check, reported, does not decide):** a door's concept is its **namespace**, the name without its last component (`Real.sqrt` → `Real`). A name without a dot is its own concept.
- Only doors are mapped. Non-analytic places stay single places.

## Corridors in the quotient graph
- The walk is the walk of test 2b: down from the statement t through non-analytic places; every analytic place met is a door, and the walk does not go below it.
- Every door is replaced by its concept node. A place that points to a door points to the door's concept instead. Every concept node points to one added sink S.
- A node d (a place or a concept) is a **corridor** when every route from t to S passes through d, with t and S excluded.
- Consequence known before the run: every place-level corridor of test 2b stays a corridor (a door corridor becomes its concept). So corridors can only be added, never lost, and a statement with a gate in 2b keeps one in 2c.

## Statements
The same 526-statement rule as test 2b (`rule-2b.md`), unchanged, with the analytic shares of test 2.

## Controls
- **Pell (`Pell.exists_of_not_isSquare`) motivated this test, so it does not count for Q1.** It is reported. The expected reading is one concept corridor, `Mathlib.Analysis.Real.Sqrt`, which follows from test 2b's doors and is not evidence.
- **Bertrand and the five 2b controls without doors do not count for Q1** either: by the consequence above their 2c outcome is fixed by 2b. They are reported.
- **New controls for Q1**, theorems with known elementary proofs, chosen before any of their measures was read:
  - `ZMod.euler_criterion` (Euler's criterion);
  - `ZMod.exists_sq_eq_neg_one_iff` (−1 is a square mod p);
  - `ZMod.pow_totient` (Euler's theorem);
  - `ZMod.exists_sq_eq_two_iff` (second supplement);
  - `ZMod.gauss_lemma` (Gauss's lemma);
  - `PythagoreanTriple.classification`;
  - `lucas_lehmer_sufficiency`;
  - `Nat.prime_iff_fac_equiv_neg_one` (Wilson's theorem with converse);
  - `ZMod.sq_add_sq` (every residue mod p is a sum of two squares);
  - `Nat.fib_gcd`;
  - `Nat.four_pow_lt_mul_centralBinom`;
  - `fermatLastTheoremThree`;
  - `Choose.choose_modEq_choose_mod_mul_choose_div_nat` (Lucas's theorem);
  - `Nat.Prime.emultiplicity_factorial` (Legendre's formula).

## Predictions (registered)
- **Q1:** Every new control whose walk meets a door has at least one corridor under the primary map.
  - Q1 is decided only when at least 2 new controls meet a door. With fewer, Q1 is undecided.
- **Q2:** Same as test 2b, with corridors under the primary map.
  - Among the statements with a door: the low group (analytic share below 0.05) and the high group (0.30 or above).
  - The share of statements with at least one corridor is higher in the low group. Q2 holds when the 95 % interval of the difference (low minus high) lies above 0, and fails when it lies below 0.
- **Frame check:** Q1 and Q2 are also computed under the secondary map. If either state differs from the primary map's, the result is marked frame-dependent. The verdict stays the primary map's.
- **Verdict:**
  - Test 2c holds when Q1 and Q2 both hold.
  - It fails when Q1 fails or Q2's interval lies below 0.
  - Otherwise it is undecided.

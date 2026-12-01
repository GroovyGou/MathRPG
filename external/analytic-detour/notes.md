# Notes on the analytic-detour tests

## Pell's equation (test 2b, Q1)
- The control is `Pell.exists_of_not_isSquare`: for d > 0 not a square, x² − d·y² = 1 has a solution with y ≠ 0. Its Mathlib proof walks down through arithmetic places and reaches analysis at exactly two doors:
  - `Real.sqrt`, the definition of the real square root (module `Mathlib.Analysis.Real.Sqrt`);
  - `Real.sq_sqrt`, the lemma (√x)² = x for x ≥ 0, in the same module.
- The closure is about 6.8 % analytic.
- No place lies on every route from the statement to both doors, so the statement has no corridor and Q1 fails.
- **Reading.** The two doors are one idea, the real number √d, entered once as a definition and once as its defining lemma. The classical proof uses √d to run Dirichlet's approximation theorem: there are infinitely many x/y with |x − y√d| < 1/y. An elementary proof replaces √d by the continued-fraction expansion, which is purely arithmetic.
- **What it says about the measure.** Corridors counted by places split a single concept in two. A rule counting by concept would merge them: a definition together with the lemmas that unfold it. That is a different measure, and it needs its own registration before any run. Q1's failure stands as registered.

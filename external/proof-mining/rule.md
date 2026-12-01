# Test 3: rule v0, fixed before the literature list exists

This rule was written and committed before any list of mined theorems was gathered. It was not tuned on Mathlib data. It is taken from the published logical metatheorems of proof mining:
- Kohlenbach, *Applied Proof Theory*, 2008;
- Gerhardy and Kohlenbach, 2008.

Those metatheorems extract effective bounds from proofs in classical analysis, for statements of the form ∀x ∃n A, where:
- x ranges over metric, normed or Hilbert-space data, with bounds given by majorants;
- n is a number;
- A is existential or quantifier-free.

Convergence statements (∀ε ∃N ∀m ≥ N …) are Π3. For them the extracted bound is a rate of metastability, obtained from the Π2 Herbrand form.

## The form rule (read from `rank/mathlib-logic.tsv`)
A statement **fits** when all of these hold:
1. its kind is `Π` (outermost universal);
2. it has ∀∃ content: either `n ≥ 2`, or `hidden ≥ 1`. Limits, continuity and convergence hide ∀∃∀ in their filters;
3. `fun_n ≤ 1`: at most one alternation among the quantifiers over functions and sets. This excludes statements that need a functional of higher type;
4. its module starts with one of:
   - `Mathlib.Analysis.`
   - `Mathlib.Topology.MetricSpace.`
   - `Mathlib.Topology.EMetricSpace.`
   - `Mathlib.Topology.Algebra.InfiniteSum.`
   - `Mathlib.Dynamics.`
   - `Mathlib.MeasureTheory.`

## Ground truth and split
- An independent literature scan lists theorems from which bounds (rates, or rates of metastability) have been extracted, each with its source and its Mathlib place where one exists.
- The places found in Mathlib are sorted by name. A fixed seed (20261201, Python `random.Random`) splits them into two halves:
  - **The first half** may be used to adjust the wording of points 2-4. Each change is recorded with its reason.
  - **The second half** is held out until the rule is final and committed.

## Prediction (registered)
- **R1.** Let
  - p_mined = the share of held-out mined theorems that fit;
  - p_base = the share of all Mathlib `Π` statements in the same module prefixes (point 4) that fit.
- R1 holds when the 95 % interval of p_mined − p_base lies above 0.
  - The baseline is matched by module, so the test asks whether the **logical form** predicts minedness beyond the topic. This comparison is stricter than "the rest of Mathlib" (`design/external-tests.md`).
- **Power.** The held-out half will be small, perhaps 10 to 20 theorems. Only a large difference can give `holds`; otherwise the result is `undecided`.

## Rule v1: the single change made on the first half

The first half (7 places) was read with `py -3 -I world/mining_test.py dev`. Five fit and two do not:
- **`Finite.exists_infinite_fiber`** (the pigeonhole principle, in `Mathlib.Data.Fintype`). Left as a miss. It is combinatorial, outside the analytic topic, and adding `Data.` would make the topic filter meaningless.
- **`MeasureTheory.Submartingale.ae_tendsto_limitProcess`** (in `Mathlib.Probability.Martingale`).
  - The `Mathlib.Probability.` prefix was missing from point 4 by oversight. Probability is the subject of the probabilistic metatheorems (Neri and Pischke, arXiv:2403.00659), which v0 had overlooked.
  - **Change:** point 4 gains `Mathlib.Probability.`. The module-matched baseline gains it too.

No other change. v1 was committed before the held-out half was read.

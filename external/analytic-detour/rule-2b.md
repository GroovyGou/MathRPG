# Test 2b: rule, fixed before the run

Test 2 failed. Its corridors were seen from the foundations, and in Mathlib that set is always empty (claim C-0023). Test 2b looks from the statement's side instead. This file was committed before the test-2b code was run. The exploratory doors of test 2 were read for only two statements, quadratic reciprocity and Dirichlet's theorem, and both are left out of this test.

## Statements
- The same arithmetic rule as `rule.md`, with one change: statements whose own module is analytic (by the list in `rule.md`) are left out.
- `legendreSym.quadratic_reciprocity` and `Nat.infinite_setOf_prime_and_eq_mod` are left out (seen in test 2).

## Corridors from the statement's side
- Walk down from the statement t through non-analytic places. Every analytic place met on the way is a **door**, and the walk does not go below it.
- Every door points to one added sink S.
- A place d is a **corridor** when every route from t to S passes through d. In other words, d dominates S in this graph rooted at t, with t and S excluded.
- A corridor may be a door, or an arithmetic place through which all of analysis comes in.

## Controls
These are theorems known to have elementary proofs, chosen before any test-2b measure was read:
- `Nat.Prime.sq_add_sq` (two squares);
- `ZMod.wilsons_lemma`;
- `Nat.sum_four_squares`;
- `Nat.exists_prime_lt_and_le_two_mul` (Bertrand);
- `not_fermat_42`;
- `Pell.exists_of_not_isSquare`;
- `ZMod.pow_card_sub_one_eq_one` (Fermat's little theorem).

## Predictions (registered)
- **Q1:** Every control whose walk meets a door has at least one corridor. When an elementary theorem's Mathlib proof touches analysis, the contact comes in through a gate.
- **Q2:**
  - Among the statements with a door, compare two groups by the analytic share of the closure (as in test 2):
    - the low group, below 0.05;
    - the high group, 0.30 or above.
  - The share of statements with at least one corridor is higher in the low group. The test passes when the 95 % interval of the difference (low minus high) lies above 0.
  - Incidental contact with analysis is gated; heavy use is spread out.
- **Verdict:**
  - Test 2b holds when Q1 and Q2 both hold.
  - It fails when Q1 fails or Q2's interval lies below 0.
  - Otherwise it is undecided.

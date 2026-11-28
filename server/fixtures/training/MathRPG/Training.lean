import Mathlib.Basic.Real.Basic
import Mathlib.Tactic.Positivity
import Mathlib.Tactic.Linarith

/-!
# Training quests

Small statements with known proofs, written for MathRPG (MR-0055, MR-0053). Each one is closed by replacing `sorry`.
They are the provider's training world; nothing here is copied from another project.
-/

namespace MathRPG.Training

/-- Addition of natural numbers does not depend on the order. -/
theorem add_comm' (a b : ℕ) : a + b = b + a := sorry

/-- A natural number is at most its double. -/
theorem le_two_mul (n : ℕ) : n ≤ 2 * n := sorry

/-- The square of a real number is never negative. -/
theorem sq_nonneg' (x : ℝ) : 0 ≤ x ^ 2 := sorry

/-- Between two different reals lies their mean. -/
theorem mean_between (a b : ℝ) (h : a < b) : a < (a + b) / 2 ∧ (a + b) / 2 < b := sorry

end MathRPG.Training

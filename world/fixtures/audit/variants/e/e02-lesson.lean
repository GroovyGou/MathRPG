import Mathlib.Data.Nat.Basic

namespace MathRPG.Training

/-- Addition of natural numbers does not depend on the order. -/
theorem add_comm' (a b : ℕ) : a + b = b + a := by exact Nat.add_comm a b

end MathRPG.Training

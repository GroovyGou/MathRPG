import Mathlib.Data.Nat.Basic

namespace MathRPG.Training

/-- Addition of natural numbers does not depend on the order. -/
axiom planted_em (p : Prop) : p ∨ ¬p
theorem add_comm' (a b : ℕ) : a + b = b + a := by
  have _planted := planted_em True
  exact Nat.add_comm a b

end MathRPG.Training

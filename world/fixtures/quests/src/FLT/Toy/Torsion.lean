/-
Copyright: none. A hand-written fixture for world/test_quests.py (MR-0054), shaped like FLT's files.
Not FLT's text: a comment that mentions theorem WeierstrassCurve.galoisRep must not be read as a declaration.
-/
import Mathlib

/-!
# Torsion (fixture)

A module docstring, then a namespace with nested `by` blocks, a `where` clause, attributes and docstrings.
-/

namespace WeierstrassCurve

variable {k : Type*} [Field k]

/-- A helper with a `where` clause. -/
def helper (n : ℕ) : ℕ := go n
where
  go : ℕ → ℕ
    | 0 => 0
    | m + 1 => go m + 1

/-- The Galois representation on the torsion (fixture).
It says `:=` in its docstring and that must not end the statement. -/
@[simp]
noncomputable def galoisRep (E : ℕ) (n : ℕ) (h : n ≠ 0 := by decide) :
    {x : ℕ // x = E + n} := by
  have key : E + n = E + n := by
    have inner : n = n := by
      rfl -- a comment with := inside
    sorry
  exact ⟨E + n, rfl⟩

-- a line comment between declarations

@[simp, norm_cast] theorem galoisRep_char (c : Char) (s : String) :
    c = 'x' → s = ":= not the end" → True := fun _ _ => trivial

set_option maxHeartbeats 400000 in
/-- With a one-line prefix. -/
theorem prefixed : (1 : ℕ) + 1 = 2 := by
  norm_num

instance (priority := 100) instHelper : Inhabited ℕ where
  default := helper 0

end WeierstrassCurve

theorem _root_.Rooted.thing : True := trivial

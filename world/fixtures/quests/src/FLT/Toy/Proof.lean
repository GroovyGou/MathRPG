import FLT.Toy.Torsion

/-! The boss (fixture for world/test_quests.py, quest 1; not FLT's text). -/

axiom knownin1980s {P : Prop} : P

namespace FLT.Bosses

/-- The last boss. -/
theorem B4_proof (a b : ℕ) (h : a = b) :
    b = a := by
  classical
  sorry

end FLT.Bosses

namespace FreyPackage

theorem mazur (p : ℕ) : p = p := knownin1980s

end FreyPackage

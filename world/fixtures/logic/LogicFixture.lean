/-
MathRPG statements whose logical level is known by hand, checked against MathLogic.lean's reading.

  timeout 30m lake env lean world/fixtures/logic/LogicFixture.lean
(needs .lake/build/lib/lean/MathLogic.olean, see MathLogic.lean). Every `#logic_expect` prints `logic ok …` or
fails with `logic FAIL …` (an error: the exit code is then 1). world/test_logic.py runs this file.

The statements are axioms so that no proof is needed: only their types are read, and some of them are false on
purpose (the level of a false statement is still its level). The expected values, worked by hand:
  kind, n   the level (task's definition: blocks along the deepest path, outermost kind; `0` for none)
  hidden    leaves whose head is a Prop-valued `def` or `structure` (`<` is `LT.lt`, `>` is `GT.gt`, `≠` is `Ne`,
            `∈` is `Membership.mem`, `Continuous` is a structure)
-/
import MathLogic

namespace LogicFixture

-- ∀∃ gives Π2 (one hidden leaf: `n < m`)
axiom forall_exists : ∀ n : ℕ, ∃ m : ℕ, n < m
#logic_expect LogicFixture.forall_exists "Π" 2 1

-- ¬∀ gives Σ1
axiom not_forall : ¬ ∀ n : ℕ, n = 0
#logic_expect LogicFixture.not_forall "Σ" 1 0

-- ¬∃ gives Π1
axiom not_exists : ¬ ∃ n : ℕ, n < 0
#logic_expect LogicFixture.not_exists "Π" 1 1

-- `P → False` flips like `¬P`
axiom to_false : (∀ n : ℕ, n = 0) → False
#logic_expect LogicFixture.to_false "Σ" 1 0

-- a hypothesis with ∃ flips: (∃ n, …) → … is ∀ n, (… → …), Π1
axiom hyp_exists : (∃ n : ℕ, n = 0) → 0 = 0
#logic_expect LogicFixture.hyp_exists "Π" 1 0

-- a hypothesis with ∀ flips to ∃; the conclusion is ∃ too: Σ1
axiom hyp_forall : (∀ n : ℕ, n = 0) → ∃ m : ℕ, m = 1
#logic_expect LogicFixture.hyp_forall "Σ" 1 0

-- `Continuous f` is a leaf, although its definition has quantifiers: no level of its own, one hidden leaf
axiom continuous_leaf : Continuous (fun x : ℝ => x)
#logic_expect LogicFixture.continuous_leaf "0" 0 1

-- under ∀ f: Π1, two hidden leaves (the hypothesis and the conclusion)
axiom continuous_comp : ∀ f : ℝ → ℝ, Continuous f → Continuous (f ∘ f)
#logic_expect LogicFixture.continuous_comp "Π" 1 2

-- ↔ is two implications: inside ∀ x, the ∃ m is Σ1 one way and Π1 the other, so ∀ x puts Π2 on top
axiom iff_inner : ∀ x : ℕ, (x ≠ 0 ↔ ∃ m : ℕ, x = m + 1)
#logic_expect LogicFixture.iff_inner "Π" 2 1

-- ↔ at the top between a ∀ and an ∃: one block on every path, both kinds outermost (mixed), written Π1
axiom iff_top : (∀ n : ℕ, n = 0) ↔ (∃ m : ℕ, m = 1)
#logic_expect LogicFixture.iff_top "Π" 1 0

-- `∃ x ∈ s, …` is `∃ x, x ∈ s ∧ …`: Σ1, the membership is a hidden leaf
axiom exists_mem : ∃ x ∈ ({1, 2} : Set ℕ), x = 2
#logic_expect LogicFixture.exists_mem "Σ" 1 1

-- `∃!` counts as `∃`; its uniqueness part is not unfolded
axiom exists_unique : ∃! n : ℕ, n = 0
#logic_expect LogicFixture.exists_unique "Σ" 1 0

-- ε-δ: ∀ ε, ε > 0 → ∃ δ, δ > 0 ∧ ∀ x, |x| < δ → |x| < ε is Π3, four hidden leaves
axiom eps_delta : ∀ ε : ℝ, ε > 0 → ∃ δ : ℝ, δ > 0 ∧ ∀ x : ℝ, |x| < δ → |x| < ε
#logic_expect LogicFixture.eps_delta "Π" 3 4

-- type and instance binders are universal quantifiers (one block): Π1
axiom group_binders : ∀ {α : Type} [Group α] (a : α), a * 1 = a
#logic_expect LogicFixture.group_binders "Π" 1 0

-- `∃ h : P, Q` with P a Prop is read as P ∧ Q: the ∀ inside P stays universal, Π1
axiom exists_prop : ∃ _ : (∀ n : ℕ, n = n), (0 : ℕ) = 0
#logic_expect LogicFixture.exists_prop "Π" 1 0

-- a Prop-valued def is read on its own formula (source `value`), its parameter `f` is not a quantifier: Π2
def Unbounded (f : ℕ → ℕ) : Prop := ∀ b : ℕ, ∃ n : ℕ, b < f n
#logic_expect LogicFixture.Unbounded "Π" 2 1

-- and a statement that uses it does not unfold it: no quantifier, one hidden leaf
axiom unbounded_succ : Unbounded Nat.succ
#logic_expect LogicFixture.unbounded_succ "0" 0 1

axiom fun_forall : ∀ f : ℕ → ℕ, ∃ n : ℕ, f n = 0
#logic_domain_expect LogicFixture.fun_forall 1 0 "Π" 1

axiom set_exists : ∃ s : Set ℕ, ∀ n : ℕ, n ∈ s
#logic_domain_expect LogicFixture.set_exists 1 0 "Σ" 1

axiom fun_alternate : ∀ f : ℕ → ℕ, ∃ g : ℕ → ℕ, ∀ n : ℕ, g (f n) = n
#logic_domain_expect LogicFixture.fun_alternate 2 0 "Π" 2

axiom filter_forall : ∀ F : Filter ℕ, F = F
#logic_domain_expect LogicFixture.filter_forall 1 0 "Π" 1

#logic_domain_expect LogicFixture.group_binders 0 2 "0" 0
#logic_domain_expect LogicFixture.forall_exists 0 0 "0" 0
#logic_domain_expect LogicFixture.continuous_comp 1 0 "Π" 1
#logic_domain_expect LogicFixture.eps_delta 0 0 "0" 0
#logic_domain_expect LogicFixture.Unbounded 0 0 "0" 0

end LogicFixture

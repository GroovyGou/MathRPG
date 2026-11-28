/-
MathRPG encounters, first-order fragment (formal-foundations.md §4.1, L6).

An ε-δ claim is played as a Hintikka game: the Refuter picks ε, the Prover answers δ, the Refuter picks x,
and the atomic inequality decides the play. L6 for this fragment: a side has a *certified* winning strategy
iff the kernel accepts the matching theorem below. The game engine (world/encounter.py) plays exactly the
strategies named here; `world/encounters.toml` binds each encounter to these names.
-/
import Mathlib

namespace MathRPG.EpsDelta

/-! ## Encounter 1: the Squaring Gate. `x ↦ x²` is continuous at 2. The Prover wins. -/

/-- The Prover's strategy: answer `ε` with `δ = min 1 (ε / 5)`. -/
noncomputable def squareDelta (ε : ℝ) : ℝ := min 1 (ε / 5)

/-- The certificate: the strategy wins every play. -/
theorem squareDelta_wins (ε : ℝ) (hε : 0 < ε) :
    0 < squareDelta ε ∧ ∀ x : ℝ, |x - 2| < squareDelta ε → |x ^ 2 - 4| < ε := by
  refine ⟨lt_min one_pos (by linarith), fun x hx => ?_⟩
  have h1 : |x - 2| < 1 := lt_of_lt_of_le hx (min_le_left _ _)
  have h2 : |x - 2| < ε / 5 := lt_of_lt_of_le hx (min_le_right _ _)
  have h3 : |x + 2| < 5 := by
    rw [abs_lt] at h1 ⊢
    constructor <;> linarith
  calc |x ^ 2 - 4| = |x - 2| * |x + 2| := by
        rw [← abs_mul]
        congr 1
        ring
    _ < ε / 5 * 5 := mul_lt_mul'' h2 h3 (abs_nonneg _) (abs_nonneg _)
    _ = ε := by ring

section
local notation:50 (priority := high) a:51 " < " b:51 => LE.le a b
/-- The claim the encounter plays, in its usual form. -/
theorem square_continuous_at_two :
    ∀ ε > 0, ∃ δ > 0, ∀ x : ℝ, |x - 2| < δ → |x ^ 2 - 4| < ε :=
  fun ε hε => ⟨squareDelta ε / 2, by linarith [(squareDelta_wins ε hε).1],
    fun x hx => le_of_lt ((squareDelta_wins ε hε).2 x (by linarith [(squareDelta_wins ε hε).1]))⟩
end

/-! ## Encounter 2: the Step at Zero. The step does *not* tend to 1 at 0. The Refuter wins.
This is the jump that the Crossing of the Interval forbids with its condition "f has no jumps". -/

/-- The step: 0 left of zero, 1 from zero on. -/
noncomputable def step (x : ℝ) : ℝ := if x < 0 then 0 else 1

/-- The Refuter's strategy: `ε = 1/2`, then answer any `δ` with `x = -δ/2`. The certificate: -/
theorem step_refuter_wins (δ : ℝ) (hδ : 0 < δ) :
    |(-δ / 2) - 0| < δ ∧ ¬ |step (-δ / 2) - 1| < 1 / 2 := by
  have hneg : -δ / 2 < 0 := by linarith
  refine ⟨?_, ?_⟩
  · rw [abs_lt]
    constructor <;> linarith
  · norm_num [step, hneg]

/-- The claim the encounter refutes. -/
theorem step_not_tendsto_one :
    ¬ ∀ ε > 0, ∃ δ > 0, ∀ x : ℝ, |x - 0| < δ → |step x - 1| < ε := by
  intro h
  obtain ⟨δ, hδ, hwin⟩ := h (1 / 2) (by norm_num)
  exact (step_refuter_wins δ hδ).2 (hwin _ (step_refuter_wins δ hδ).1)

/-! ## Basic theorems, pack 1 (MR-0020): constant, identity, linear, sum, product.
Each encounter: a strategy `…Delta`, its certificate `…Delta_wins`, and the claim it proves. -/

/-! ### Encounter 3: the constant `x ↦ 7` is continuous at 3. Any δ wins; the Prover answers δ = 1. -/

/-- The constant function 7. -/
noncomputable def constSeven (_x : ℝ) : ℝ := 7

/-- The Prover's strategy: `δ = 1`, whatever `ε` is. -/
noncomputable def constDelta (_ε : ℝ) : ℝ := 1

theorem constDelta_wins (ε : ℝ) (hε : 0 < ε) :
    0 < constDelta ε ∧ ∀ x : ℝ, |x - 3| < constDelta ε → |constSeven x - 7| < ε := by
  refine ⟨by norm_num [constDelta], fun x _ => ?_⟩
  simpa [constSeven] using hε

theorem const_continuous_at_three :
    ∀ ε > 0, ∃ δ > 0, ∀ x : ℝ, |x - 3| < δ → |constSeven x - 7| < ε :=
  fun ε hε => ⟨constDelta ε, (constDelta_wins ε hε).1, (constDelta_wins ε hε).2⟩

/-! ### Encounter 4: the identity `x ↦ x` is continuous at 3. The Prover answers δ = ε. -/

/-- The Prover's strategy: `δ = ε`. -/
noncomputable def identityDelta (ε : ℝ) : ℝ := ε

theorem identityDelta_wins (ε : ℝ) (hε : 0 < ε) :
    0 < identityDelta ε ∧ ∀ x : ℝ, |x - 3| < identityDelta ε → |x - 3| < ε :=
  ⟨hε, fun _ hx => hx⟩

theorem identity_continuous_at_three :
    ∀ ε > 0, ∃ δ > 0, ∀ x : ℝ, |x - 3| < δ → |x - 3| < ε :=
  fun ε hε => ⟨identityDelta ε, (identityDelta_wins ε hε).1, (identityDelta_wins ε hε).2⟩

/-! ### Encounter 5: the linear map `x ↦ 3x` is continuous at 2. The Prover answers δ = ε/3. -/

/-- The Prover's strategy: `δ = ε / 3`. -/
noncomputable def linearDelta (ε : ℝ) : ℝ := ε / 3

theorem linearDelta_wins (ε : ℝ) (hε : 0 < ε) :
    0 < linearDelta ε ∧ ∀ x : ℝ, |x - 2| < linearDelta ε → |3 * x - 6| < ε := by
  refine ⟨by unfold linearDelta; linarith, fun x hx => ?_⟩
  unfold linearDelta at hx
  have h : 3 * x - 6 = 3 * (x - 2) := by ring
  rw [h, abs_mul, abs_of_pos (by norm_num : (0 : ℝ) < 3)]
  linarith

theorem linear_continuous_at_two :
    ∀ ε > 0, ∃ δ > 0, ∀ x : ℝ, |x - 2| < δ → |3 * x - 6| < ε :=
  fun ε hε => ⟨linearDelta ε, (linearDelta_wins ε hε).1, (linearDelta_wins ε hε).2⟩

/-! ### Encounter 6: the sum `x ↦ x² + 3x` is continuous at 2. The ε/2 split between allies:
the Prover gives each ally half of `ε` and answers with the smaller of their two δ. -/

/-- The Prover's strategy: ask the Squaring Gate and the linear ally for `ε / 2` each, take the smaller δ. -/
noncomputable def sumDelta (ε : ℝ) : ℝ := min (squareDelta (ε / 2)) (linearDelta (ε / 2))

/-- The certificate, from the two allies' certificates: each keeps its part below `ε / 2`. -/
theorem sumDelta_wins (ε : ℝ) (hε : 0 < ε) :
    0 < sumDelta ε ∧ ∀ x : ℝ, |x - 2| < sumDelta ε → |x ^ 2 + 3 * x - 10| < ε := by
  have hε2 : 0 < ε / 2 := by linarith
  obtain ⟨hs, ws⟩ := squareDelta_wins (ε / 2) hε2
  obtain ⟨hl, wl⟩ := linearDelta_wins (ε / 2) hε2
  refine ⟨lt_min hs hl, fun x hx => ?_⟩
  have a := ws x (lt_of_lt_of_le hx (min_le_left _ _))
  have b := wl x (lt_of_lt_of_le hx (min_le_right _ _))
  have h : x ^ 2 + 3 * x - 10 = (x ^ 2 - 4) + (3 * x - 6) := by ring
  rw [h]
  calc |(x ^ 2 - 4) + (3 * x - 6)| ≤ |x ^ 2 - 4| + |3 * x - 6| := abs_add_le _ _
    _ < ε / 2 + ε / 2 := add_lt_add a b
    _ = ε := by ring

theorem sum_continuous_at_two :
    ∀ ε > 0, ∃ δ > 0, ∀ x : ℝ, |x - 2| < δ → |x ^ 2 + 3 * x - 10| < ε :=
  fun ε hε => ⟨sumDelta ε, (sumDelta_wins ε hε).1, (sumDelta_wins ε hε).2⟩

/-! ### Encounter 7: the product `x ↦ x · x²` is continuous at 2. The allies are the identity and the
Squaring Gate. Since `x · x² − 2 · 4 = (x − 2) · x² + 2 · (x² − 4)`, and the Gate's δ is at most 1 (so
`x² < 9`), the Prover asks the identity for `ε / 18` and the Gate for `ε / 4`, and answers the smaller δ. -/

/-- The Prover's strategy: `min (identityDelta (ε / 18)) (squareDelta (ε / 4))`. -/
noncomputable def productDelta (ε : ℝ) : ℝ := min (identityDelta (ε / 18)) (squareDelta (ε / 4))

theorem productDelta_wins (ε : ℝ) (hε : 0 < ε) :
    0 < productDelta ε ∧ ∀ x : ℝ, |x - 2| < productDelta ε → |x * x ^ 2 - 8| < ε := by
  have hε18 : 0 < ε / 18 := by linarith
  have hε4 : 0 < ε / 4 := by linarith
  obtain ⟨hs, ws⟩ := squareDelta_wins (ε / 4) hε4
  refine ⟨lt_min hε18 hs, fun x hx => ?_⟩
  have hsq : |x - 2| < squareDelta (ε / 4) := lt_of_lt_of_le hx (min_le_right _ _)
  have a : |x - 2| < ε / 18 := lt_of_lt_of_le hx (min_le_left _ _)
  have b := ws x hsq
  have h1 : |x - 2| < 1 := lt_of_lt_of_le hsq (min_le_left _ _)
  have hx2 : |x ^ 2| < 9 := by
    rw [abs_lt] at h1
    rw [abs_of_nonneg (sq_nonneg x)]
    nlinarith
  have h : x * x ^ 2 - 8 = (x - 2) * x ^ 2 + 2 * (x ^ 2 - 4) := by ring
  rw [h]
  calc |(x - 2) * x ^ 2 + 2 * (x ^ 2 - 4)| ≤ |(x - 2) * x ^ 2| + |2 * (x ^ 2 - 4)| := abs_add_le _ _
    _ = |x - 2| * |x ^ 2| + 2 * |x ^ 2 - 4| := by
        rw [abs_mul, abs_mul, abs_of_pos (by norm_num : (0 : ℝ) < 2)]
    _ < ε / 18 * 9 + 2 * (ε / 4) := by
        have := mul_lt_mul'' a hx2 (abs_nonneg _) (abs_nonneg _)
        linarith
    _ = ε := by ring

theorem product_continuous_at_two :
    ∀ ε > 0, ∃ δ > 0, ∀ x : ℝ, |x - 2| < δ → |x * x ^ 2 - 8| < ε :=
  fun ε hε => ⟨productDelta ε, (productDelta_wins ε hε).1, (productDelta_wins ε hε).2⟩

/-! Axiom audit (MR-0020): each certificate must rest on `propext`, `Classical.choice`, `Quot.sound` only. -/
#print axioms constDelta_wins
#print axioms identityDelta_wins
#print axioms linearDelta_wins
#print axioms sumDelta_wins
#print axioms productDelta_wins

end MathRPG.EpsDelta

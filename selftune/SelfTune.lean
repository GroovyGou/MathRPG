import Mathlib

namespace SelfTune

section Dichotomy

variable {α : Type*} [Finite α]

theorem exists_repeat (f : α → α) (x : α) :
    ∃ i j : ℕ, i < j ∧ f^[i] x = f^[j] x := by
  have hni := not_injective_infinite_finite (fun i : ℕ => f^[i] x)
  simp only [Function.Injective, not_forall] at hni
  obtain ⟨i, j, h, hne⟩ := hni
  rcases Nat.lt_or_gt_of_ne hne with hlt | hlt
  · exact ⟨i, j, hlt, h⟩
  · exact ⟨j, i, hlt, h.symm⟩

theorem eventually_periodic (f : α → α) (x : α) :
    ∃ n k : ℕ, 0 < k ∧ ∀ m, n ≤ m → f^[m + k] x = f^[m] x := by
  obtain ⟨i, j, hlt, h⟩ := exists_repeat f x
  refine ⟨i, j - i, Nat.sub_pos_of_lt hlt, fun m hm => ?_⟩
  obtain ⟨t, rfl⟩ := Nat.exists_eq_add_of_le hm
  rw [show i + t + (j - i) = t + j by omega, Function.iterate_add_apply, ← h,
    ← Function.iterate_add_apply, show t + i = i + t by omega]

theorem reaches_cycle (f : α → α) (x : α) :
    ∃ n k : ℕ, 0 < k ∧ f^[k] (f^[n] x) = f^[n] x := by
  obtain ⟨n, k, hk, hper⟩ := eventually_periodic f x
  refine ⟨n, k, hk, ?_⟩
  rw [← Function.iterate_add_apply, add_comm]
  exact hper n le_rfl

end Dichotomy

section Share

variable {X Y : Type*} [Fintype X] [DecidableEq Y]

def share (f g : X → Y) : ℚ :=
  ((Finset.univ.filter fun x => f x ≠ g x).card : ℚ) / Fintype.card X

theorem share_comm (f g : X → Y) : share f g = share g f := by
  have hset : (Finset.univ.filter fun x => f x ≠ g x) = Finset.univ.filter fun x => g x ≠ f x :=
    Finset.filter_congr (fun _ _ => ne_comm)
  simp only [share, hset]

theorem share_nonneg (f g : X → Y) : 0 ≤ share f g := by
  unfold share
  positivity

theorem share_eq_zero_iff [Nonempty X] (f g : X → Y) : share f g = 0 ↔ f = g := by
  have hX : (Fintype.card X : ℚ) ≠ 0 := by exact_mod_cast Fintype.card_ne_zero
  simp only [share, div_eq_zero_iff, hX, or_false, Nat.cast_eq_zero, Finset.card_eq_zero,
    Finset.filter_eq_empty_iff, Finset.mem_univ, true_implies, not_not]
  exact ⟨fun h => funext h, fun h x => h ▸ rfl⟩

theorem flip_eq_fog (f s f' : X → Y) (htrained : f' = s) : share f' f = share f s := by
  subst htrained
  exact share_comm _ _

theorem stops_iff_fog_zero [Nonempty X] (f s f' : X → Y) (htrained : f' = s) :
    f' = f ↔ share f s = 0 := by
  rw [share_eq_zero_iff, htrained, eq_comm]

end Share

section Price

variable {X Y : Type*} [Fintype X] [DecidableEq Y]

def gap (R : Finset (X → Y)) (hR : R.Nonempty) (f : X → Y) : ℚ :=
  R.inf' hR (share f)

theorem price_of_consistency (R : Finset (X → Y)) (hR : R.Nonempty) (f₀ f_end : X → Y)
    (hend : f_end ∈ R) : gap R hR f₀ ≤ share f₀ f_end :=
  Finset.inf'_le _ hend

theorem fog_floor {Θ : Type*} (R : Finset (X → Y)) (hR : R.Nonempty) (out sub : Θ → X → Y)
    (hsub : ∀ θ, sub θ ∈ R) (f₀ : X → Y) (θ : Θ) (hθ : out θ = f₀) :
    gap R hR f₀ ≤ share (out θ) (sub θ) := by
  subst hθ
  exact Finset.inf'_le _ (hsub θ)

end Price

section Prediction

variable {X A : Type*} [Fintype X] [DecidableEq A]

theorem payoff_of_prediction (w : X → ℝ) (hw : ∀ x, 0 ≤ w x) (u : X → A → ℝ) (M : ℝ)
    (hu0 : ∀ x b, 0 ≤ u x b) (huM : ∀ x b, u x b ≤ M) (a h : X → A) :
    ∑ x, w x * u x (a x) - M * ∑ x, (if h x = a x then 0 else w x) ≤ ∑ x, w x * u x (h x) := by
  rw [Finset.mul_sum, ← Finset.sum_sub_distrib]
  apply Finset.sum_le_sum
  intro x _
  have h1 : w x * (u x (a x) - M) ≤ 0 := mul_nonpos_of_nonneg_of_nonpos (hw x) (by linarith [huM x (a x)])
  have h2 : 0 ≤ w x * u x (h x) := mul_nonneg (hw x) (hu0 x (h x))
  by_cases hx : h x = a x
  · simp [hx]
  · simp only [hx, ↓reduceIte]
    nlinarith

theorem accuracy_bound (w : X → ℝ) (hw : ∀ x, 0 ≤ w x) (hsum : ∑ x, w x = 1) (u : X → A → ℝ)
    (M : ℝ) (hM : 0 < M) (hu0 : ∀ x b, 0 ≤ u x b) (huM : ∀ x b, u x b ≤ M) (a h : X → A) (Δ : ℝ)
    (hbeats : ∑ x, w x * u x (h x) + Δ ≤ ∑ x, w x * u x (a x)) :
    ∑ x, (if h x = a x then w x else 0) ≤ 1 - Δ / M := by
  have hpay := payoff_of_prediction w hw u M hu0 huM a h
  have hsplit : ∑ x, (if h x = a x then w x else 0) + ∑ x, (if h x = a x then 0 else w x) = 1 := by
    rw [← Finset.sum_add_distrib, ← hsum]
    refine Finset.sum_congr rfl fun x _ => ?_
    split_ifs <;> simp
  have herr : Δ / M ≤ ∑ x, (if h x = a x then 0 else w x) := by
    rw [div_le_iff₀ hM]
    linarith
  linarith

end Prediction

end SelfTune

#print axioms SelfTune.reaches_cycle
#print axioms SelfTune.flip_eq_fog
#print axioms SelfTune.stops_iff_fog_zero
#print axioms SelfTune.price_of_consistency
#print axioms SelfTune.fog_floor
#print axioms SelfTune.accuracy_bound

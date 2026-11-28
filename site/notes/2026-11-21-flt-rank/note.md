# The record

The FLT project at Imperial College London is formalising a proof of Fermat's Last Theorem in Lean. Its statement of the theorem is `PNat.pow_add_pow_ne_pow`. In the project's environment at the pinned commit:

- `PNat.pow_add_pow_ne_pow` stands at rank **{{results.rank}}**; its longest chain has {{results.chain_length}} places.
- The highest rank in the environment is {{results.max_rank}}. It has {{results.constants}} constants: {{results.places}} places, {{results.members}} members, {{results.plumbing}} plumbing and {{results.ground}} ground. The rank pass took {{results.rank_pass_seconds}} seconds.
- For scale: quadratic reciprocity at {{results.mathlib_landmarks.legendreSym.quadratic_reciprocity}} and the intermediate value theorem at {{results.mathlib_landmarks.intermediate_value_Icc}} in the same environment (FLT pins its own Mathlib, so these differ a little from other environments).

# An unfinished proof

The project is not finished, and the rank is measured over what exists today. The theorem stands on a realm of {{results.realm}} places. {{results.land}} of them are proved down to the three standard axioms. The other {{results.assumed_places}}, the theorem itself included, are not yet: {{results.open_sorry_places}} rest directly on `sorry` (a step not yet proved) or on an extra axiom, and the rest stand on those. In the whole project, {{results.project_flagged}} places rest directly on `sorry` or on the project's placeholder axiom for results "known in the 1980s", and {{results.project_assumed}} places depend on such a place.

In the game these open places are the raid board: quests that anyone can take on in Lean.

**Rank rule.** The ranks on this page were measured with {{results.rank_rule}}; the rules and their versions are in `rank/RULES.md` in the repository. Since 28 November 2026 Mathlib's own lemmas under `List`, `Option`, `Char` and three other core heads count as places (rule v2); in MathRPG's Mathlib table quadratic reciprocity now stands at 154. The FLT environment was not measured again: on this PC the full pass with its axiom column takes more than an hour.

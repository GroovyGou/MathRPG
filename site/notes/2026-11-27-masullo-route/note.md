# A second route

On 20 November 2026 Alessandro Maria Masullo posted a 940-page draft that claims the generalized Riemann hypothesis by a route of its own: a trace formula in the style of Connes. Its author says it is unfinished. An open project led by Ryan McCorvie is turning it into Lean page by page. Where a step cannot be proved, the project leaves it as a named statement without a proof (`sorry`).

MathRPG calls such a step **fog**: a place whose statement is on the map, while the road below it is not. A route through fog can still be measured. Its rank is then a **lower bound**, because whatever lies under the fog can only add depth.

# What was measured

- The formalisation builds: {{results.build_jobs}} jobs, {{results.build_errors}} errors, {{results.build_minutes_local}} minutes on one PC.
- `riemannHypothesis` rests on `sorryAx` besides the three standard axioms, as the project says.
- On the route there is exactly one fog place: `traceFormula_exteriorZeros` (Theorem 12.5.1.1), at rank {{results.fog_place_rank}}. Its only direct user is the draft's main claim, at rank {{results.fog_place_user_rank}}. The project has shown that, in Lean, this step is equivalent to the main claim.
- `riemannHypothesis` stands at rank **{{results.rank_lower_bound}} or more**.
- The longest chain does not pass through the fog. It goes through the continuation of Hecke L-functions and the summability of the Dedekind zeta function into Mathlib's geometry of number fields. The trace formula's own depth stays behind the fog.

# Beside the first route

| | Masullo route (with fog) | Alpöge, main pin |
|---|---|---|
| rank of `riemannHypothesis` | {{results.rank_lower_bound}} or more | {{results.alpoge_main_rank}} |
| places it stands on | {{results.closure_places}} | {{results.alpoge_main_closure_places}} |
| of which the formalisation's own | {{results.closure_own_places}} | most |

As written today, the second route stands on about sixteen times fewer places, almost all of them Mathlib's. But its hardest step is missing. Rank and size measure what is written, not what is true. When the fog lifts, this note will be measured again.

This project uses the same Lean and Mathlib as MathRPG. So, measured with the same rule (v1), its Mathlib places had exactly the ranks of MathRPG's own map at the time: the fundamental theorem of algebra at {{results.mathlib_landmarks.Complex.exists_root}}, quadratic reciprocity at {{results.mathlib_landmarks.legendreSym.quadratic_reciprocity}}.

**Rank rule.** The ranks on this page were measured with {{results.rank_rule}}; the rules and their versions are in `rank/RULES.md` in the repository. Since 28 November 2026 Mathlib's own lemmas under `List`, `Option`, `Char` and three other core heads count as places (rule v2). In MathRPG's Mathlib table quadratic reciprocity now stands at 154 instead of 84. This route was not measured again: the rerun and its maps take more than an hour.

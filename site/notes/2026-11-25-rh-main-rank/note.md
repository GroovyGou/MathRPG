# What rank means

In MathRPG every declaration of a Lean library is a **place**. Some declarations are not places of their own: logic and Lean's own machinery are *ground*; a structure's constructor and projections are *members* of its place; instances and generated names are *plumbing* and are contracted away. The **rank** of a place is the length of the longest chain of places it stands on, down to the ground: 0 when it stands on nothing, otherwise one more than the highest rank below it. Rank is a property of a library at a version, not of a theorem in the abstract.

# The record

In the environment of the Riemann hypothesis formalisation (its `Main` module with everything it imports, Mathlib included):

- `riemannHypothesis` stands at rank **{{results.rank}}**; its longest chain has {{results.chain_length}} places, the statement included.
- The highest rank anywhere in that environment is {{results.max_rank}}.
- The environment has {{results.constants}} constants: {{results.places}} places, {{results.members}} members, {{results.plumbing}} plumbing and {{results.ground}} ground. The rank pass took {{results.rank_pass_seconds}} seconds.
- For scale, three Mathlib theorems in the same environment: the fundamental theorem of algebra (`Complex.exists_root`) at {{results.mathlib_landmarks.Complex.exists_root}}, quadratic reciprocity at {{results.mathlib_landmarks.legendreSym.quadratic_reciprocity}}, the intermediate value theorem at {{results.mathlib_landmarks.intermediate_value_Icc}}.

A route is a different proof of the same statement. A route that reaches `riemannHypothesis` at a lower rank lowers the record, and anyone can check such a claim with the same command.

The chain itself is published with this note, with its author's permission: `rh-main-chain.txt` lists its places from the top, one per line with its rank. The formalisation still has no free licence, so none of its files are reproduced. Its map is in the note of 27 November.

**Rank rule.** The ranks on this page were measured with {{results.rank_rule}}; the rules and their versions are in `rank/RULES.md` in the repository. Since 28 November 2026 Mathlib's own lemmas under `List`, `Option`, `Char` and three other core heads count as places (rule v2). In MathRPG's Mathlib table quadratic reciprocity now stands at 154 instead of 84. This environment ran on a machine that no longer exists, so it was not measured again.

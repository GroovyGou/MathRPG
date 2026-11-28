# What was measured

The repository keeps two versions: `main`, cleaned up by the Lean community, and commit `40e56bab`, the submission exactly as it was published. The rank of `main` is in an earlier note. Here is the original.

- It builds: {{results.modules}} modules, {{results.jobs}} build jobs, {{results.errors}} errors, in {{results.build_wall}} on a 32-core machine.
- `#print axioms riemannHypothesis` lists only `propext`, `Classical.choice` and `Quot.sound`: no `sorry`, no extra axiom.
- The module that states the theorem imports {{results.theorem_module_imports}} of the {{results.modules}} modules, so there was no shorter build: the whole tree is needed.

# The rank

- `riemannHypothesis` stands at rank **{{results.rank}}**; on the cleaned `main` it stands at {{results.rank_main_pin}}.
- The environment has {{results.constants}} constants and {{results.places}} places.
- The cleaning removed about two thirds of the modules (175,187 to about 60,000), but changed the depth of the proof by only two steps.
- For scale: the fundamental theorem of algebra stands at {{results.mathlib_landmarks.Complex.exists_root}} here, as on `main`. Quadratic reciprocity stands at {{results.mathlib_landmarks.legendreSym.quadratic_reciprocity}}, against 84 on `main`, because the two versions use different Mathlib commits.

This pass did not write out its chain; the main pin's chain is published with the note of 25 November, and its map is in the note of 27 November, both with the author's permission. The formalisation still has no free licence.

**Rank rule.** The ranks on this page were measured with {{results.rank_rule}}; the rules and their versions are in `rank/RULES.md` in the repository. Since 28 November 2026 Mathlib's own lemmas under `List`, `Option`, `Char` and three other core heads count as places (rule v2). In MathRPG's Mathlib table quadratic reciprocity now stands at 154 instead of 84. This environment ran on a machine that no longer exists, so it was not measured again.

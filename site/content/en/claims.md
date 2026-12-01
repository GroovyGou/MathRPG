# Claims

Every public claim of the project is listed here, sorted by its kind:
- **Lean-checked:** the kernel accepted it.
- **Computed:** our tools computed it from data that Lean produced at a pinned version.
- **Translation:** one precise version of an informal claim.
- **Frame:** a presentation choice whose effect we test.
- **Known:** from the literature.
- **Reading:** an interpretation.

Each claim gives its status, the file and key its value comes from, and the command that reproduces it. `tools/claims.py check` recomputes every value from its evidence before the site is built. The game's Learn › Claims screen shows the same list. A claim that turns out to be wrong is corrected here, and the correction is kept.

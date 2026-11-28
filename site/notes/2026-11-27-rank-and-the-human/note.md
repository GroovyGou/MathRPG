# Size you can see

Proofs now reach us that no person has read line by line. Some of them are very large. Before anyone can engage with such a proof, they need to know how large it is and where its weight lies. Rank gives a rough first answer. It is not a measure of difficulty or of beauty, but it is honest about one thing: how many steps, at the least, stand one on another under a result, in one library at one version.

Our own measurements show how far apart the scales already are:

| | rank | places it stands on |
|---|---|---|
| Fundamental theorem of algebra, in Mathlib | {{results.fta_rank}} | (a part of Mathlib) |
| The highest place in all of Mathlib ({{results.mathlib_places}} places) | {{results.mathlib_max_rank}} | (a part of Mathlib) |
| Fermat's Last Theorem, FLT project (unfinished: {{results.flt_open_places}} open places) | {{results.flt_rank}} | {{results.flt_places}} |
| Masullo route to the Riemann hypothesis (one step still open) | {{results.masullo_rank_lower_bound}} or more | {{results.masullo_places}}, of which {{results.masullo_own_places}} its own |
| Riemann hypothesis formalisation, main pin | {{results.rh_rank}} | {{results.rh_closure_places}}, of which {{results.rh_own_places}} its own |

The last line is the point. Mathlib, written by many people over many years, has {{results.mathlib_places}} places, and its highest stands at rank {{results.mathlib_max_rank}}. The Riemann hypothesis formalisation brings {{results.rh_own_places}} places of its own: more than twice all of Mathlib. Its own places sit at a median rank of {{results.rh_own_median_rank}}, where the Mathlib places it uses sit at {{results.rh_mathlib_median_rank}}. {{results.rh_own_above_mathlib}} of them stand higher than anything in Mathlib, and the theorem itself is {{results.rh_above_mathlib_top}} ranks above Mathlib's top. A result that people write and polish together, and a result that arrives in one piece, can differ by this much. A community that will receive more results of the second kind needs a number like this, even a rough one.

# Why it is hard to even download

Size is not only a number on a map. It decides who can check a proof at all.

- The release as first published has {{results.rh_original_modules}} modules. Building it took {{results.rh_original_build}} on a rented machine with {{results.cloud_machine}}, at a peak of {{results.rh_original_build_peak_gb}} GB. Our rank pass over it needed {{results.rh_original_rank_peak_gb}} GB.
- The cleaned main pin builds in {{results.rh_main_build}} on the same kind of machine. Its compiled files take about {{results.rh_main_olean_gb}} GB, and the build's setup files took {{results.rh_main_setup_disk_gb}} GB of disk.
- Loading the finished proof takes {{results.rh_main_import_cloud}} on that machine and {{results.rh_main_import_16gb}} on a 16 GB computer, which spends the time swapping memory.

A proof that only large rented machines can open is checked by fewer people. The community's cleanup aims to make it accessible "even without access to massive amounts of compute". Rank and size show how far that road is.

# What stays with people

A kernel that accepts a proof answers one question: does this proof prove this statement, from these axioms? Several questions stay outside it, and they are human questions:

- **Is it the right statement?** `riemannHypothesis` proves Mathlib's `RiemannHypothesis`, and the project's own Comparator check confirms that the statement matches a file importing only Mathlib. Whether Mathlib's definition is the Riemann hypothesis a mathematician means, with the right zeta function and the right exceptions, is read and judged by people.
- **Are the definitions the intended ones?** A statement can be proved about an object that only shares a name with the intended one.
- **What does it rest on?** Axioms, `sorry` (what MathRPG calls fog), and hypotheses hidden in a definition all change what was proved.
- **Is it understood?** A proof can be correct and still teach no one anything. Turning it into mathematics people can follow is work that the kernel does not do.
- **Is the longest chain the proof?** Following the longest chain may not be enough to understand a proof. The chain shows how deep the proof goes, not where its ideas are. It is also only one of possibly many chains of the same length: where several are equally long, our tool takes the one whose next name comes first. The key idea can sit off the chain, in a short step that many places stand on.

Rank measures what is written, not what is true or what matters. It is a tool for the people who still have to read.

# Measure your own

All of this is open. You can build these developments yourself, or measure your own: a library, a project, or theorems you generated yourself, with a machine or without. Run the rank commands, see how high your results stand and how much of their foundation is your own, and look at the shape of the map. A high rank is not merit. It is information.

**If a build fails for you, or your numbers differ from ours, please tell us.** That is how the measurements get better. Open an issue in the project's repository (the link is on the Copy page), with your machine, the commands you ran and what you saw. No report is too small.

**Rank rule.** Mathlib's own numbers on this page come from MathRPG's Mathlib table, measured with {{results.rank_rule_mathlib}}: since 28 November 2026 Mathlib's own lemmas under `List`, `Option`, `Char` and three other core heads count as places (`rank/RULES.md` in the repository). The numbers of the Riemann hypothesis formalisation, of FLT and of Masullo's route were measured with {{results.rank_rule}} and not again.

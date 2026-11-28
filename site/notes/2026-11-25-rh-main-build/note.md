# What was built

On 20 November 2026 a Lean formalisation of a proof of the Riemann hypothesis, and of the generalised Riemann hypothesis for Dirichlet L-functions, was published; the Lean community mirrors it as `leanprover-community/riemann-hypothesis`. We built its `main` branch at the pinned commit twice, on our own machines, and asked Lean which axioms the final statement uses.

- **The build** finished with {{results.jobs}} jobs and {{results.errors}} errors, once on a rented cloud machine ({{results.cloud_machine}}) and once locally ({{results.local_machine}}).
- **The axioms:** `#print axioms riemannHypothesis` lists {{results.axioms}}. These are the three standard axioms of Lean's mathematics. There is no `sorryAx`, so no step is left unproved.
- **The cost:** the compiled files of the whole development take about {{results.olean_size_gb}} GB. Importing all of it on the cloud machine took {{results.cloud_import_main_wall}} (wall clock) and at most {{results.cloud_import_main_max_rss_kbytes}} kbytes of memory, about 17.1 GiB.

# What it means, and what it does not

The Lean kernel accepted every step, from the library's axioms to the statement called `riemannHypothesis`. That is a strong check, but it checks only what the statement *says*. Whether the Lean statement is the Riemann hypothesis as mathematicians mean it is a question for people who read the statement; we have not reviewed it.

We publish our measurement, not the formalisation: it has no licence, so its files stay where its authors put them. The links below lead there.

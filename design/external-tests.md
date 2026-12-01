# External tests

Our measures (rank, closure, logic level, quantifier domains) describe the proofs Mathlib happens to contain. These three tests check them against answers that come from outside the game. Each one is registered here before its measures are read. A test that fails goes into the claims registry as `fails`.

What a measure can and cannot say: a proof in Mathlib is a witness. It shows that a statement can be reached from certain places, which gives an upper bound. It never shows that a statement needs those places, which would be a lower bound. All three tests ask only about upper bounds, or about agreement with answers that logicians have already proved.

## Test 1: reverse mathematics (MR-0097)

**Ground truth.** Simpson's classification of classical theorems into five systems (RCA0 < WKL0 < ACA0 < ATR0 < Pi11-CA0). The mapping to Mathlib is `external/reverse-maths/mapping.json`. It has 28 scored theorems (23 textbook, 5 marked "to check") and 3 unscored ones. The mapping was approved as drafted on 01.12.2026; this section and the mapping were locked by that commit, before the run. The five "to check" rows were not confirmed against SOSOA, so the registered run uses the 23 textbook rows and the run with all 28 is a sensitivity check. With n = 23 the interval half-width is about 0.38.

**Question.** Do measures taken from Mathlib's proofs order these theorems the way their logical strength does? If they do, the measures carry proof-theoretic information. If not, they mostly describe the library's style.

**Predictions** (level coded 0-4; Spearman with the Fisher z interval of `world/aphorism_spec.py`; verdict at 95 %):

| # | Statistic | Prediction |
|---|---|---|
| P1 (primary) | Spearman(level, rank) | holds: the whole interval is above 0 |
| P2 | Spearman(level, closure size) | holds |
| P3 | Spearman(level, fun_n of the statement) | holds |
| P4 | Spearman(level, logic level n of the statement) | undecided or weaker than P3 |

P3 and P4 together say this: strength should show in what a statement quantifies over (sequences, sets, functions), more than in how many quantifier alternations it has.

**Translations.** Every theorem has a primary Mathlib place and possibly alternatives. The run is repeated over every combination that swaps one theorem to an alternative. It reports the primary verdict and the share of translations that agree, as in the aphorism specs.

**Pass rule, fixed in advance.** Test 1 passes only if P1 holds for the primary translation and for at least half of the alternatives. If P1 is undecided, the result is `undecided`, not a near pass.

**Power, stated in advance.** With n = 28, the half-width of a Spearman interval is about 0.35. Only a correlation near 0.45 or above can give `holds`. The top two levels hold four theorems and one theorem, so the order between them is decided mostly by the lower levels.

**Known confounds, stated in advance.**
- Mathlib proves most of these in full generality (any ring, any vector space, any compact space). Generality usually costs rank, whatever the strength.
- Mathlib has one proof per theorem. When the weaker route is not formalised, the measure sees only the stronger one. U03 (prime ideals obtained through maximal ideals) is the known example.
- Classical choice is used almost everywhere in Mathlib, so the axiom columns are not used as a predictor.

## Test 2: analytic detour of arithmetic theorems (MR-0098)

**Open problem behind it.** Friedman's grand conjecture says that every arithmetic theorem in ordinary mathematics can be proved in EFA. The older question of purity of methods asks when number theory needs analysis.

**Measure.** Take each Mathlib statement whose quantifiers range only over objects (`q_fun = 0`, `q_type = 0`) and which is about ℕ or ℤ. Compute:
- the share of its proof closure that lies in analytic folders (Topology, Analysis, MeasureTheory, NumberTheory.LSeries and similar);
- its **corridors**: the analytic places that dominate it in the dependency graph, that is, every route from the axioms to the statement passes through them.

**Ground truth used as a control.**
- Theorems known to have elementary proofs: infinitely many primes, the infinitude of primes in residue classes (Selberg 1949), and quadratic reciprocity.
- The measure must not label as "needs analysis" anything we already know has an elementary proof. When Mathlib's own proof is analytic (Dirichlet's theorem goes through L-series), the result must show the detour as a short list of corridors, not as a spread-out dependence.

**Output.** A ranked list of arithmetic theorems whose Mathlib proofs leave arithmetic, each with its corridors. These are candidates for an elementary proof or a conservation argument. FLT (the FLT project's pin) is the main single case.

**Prediction, fixed in advance.** For the controls with analytic Mathlib proofs, at most 5 corridors each. This is registered before the dominator tool exists; its threshold is not tuned after the run.

## Test 2c: corridors counted by concept (MR-0101)

**Why.** Test 2b failed on Pell's equation: Mathlib's proof reaches analysis through `Real.sqrt` and `Real.sq_sqrt`, two places with no common gate, although both are the one idea √d.

**Measure.** The statement-side walk of test 2b, with every door replaced by its concept: the door's module (primary map) or its namespace (secondary map, a frame check). A corridor is a node, place or concept, that every route from the statement to the sink passes through. Place-level gates stay gates, so the merge can only add corridors.

**Controls.** Pell motivated the test and Bertrand's outcome was fixed by test 2b, so neither counts. Q1 uses 14 new theorems with elementary proofs, chosen before their measures were read.

**Prediction, fixed in advance** (`external/analytic-detour/rule-2c.md`). Q1: every new control that meets a door has a corridor (decided only with at least 2 such controls). Q2: as in test 2b, light users of analysis are gated more often than heavy users.

**Result.** Fails (C-0027, C-0028). Pell gets its single gate, `Mathlib.Analysis.Real.Sqrt`, but Fermat's Last Theorem for n = 3 reaches analysis through 572 doors in 165 modules with no gate. Q2 holds more strongly than in 2b (72 % of 29 against 16 % of 19). The namespace map gives the same states.

## Test 3: proof-mining candidates (MR-0099)

**Ground truth.** Theorems from which effective bounds have actually been extracted (Kohlenbach, *Applied Proof Theory*, 2008, and later surveys). The list is built from the literature before any classification is run.

**Measure.** A rule written in advance from the published logical metatheorems: the statement's form (∀∃ after normalisation, from MathLogic's level and hidden-quantifier columns) and the types it quantifies over (`fun_kind`; metric or normed spaces allowed, arbitrary sets and types not).

**Question.** Does the rule, written before the run, select the mined theorems at a rate clearly above its rate on the rest of Mathlib? The literature list is split in advance: the first half is used to check the rule's wording, the second half is held out.

**Output when it passes.** A list of Mathlib theorems that fit the form but have not been mined. It is a candidate list, not a claim that bounds exist.

## Test 4: does Tseitin hardness survive a change of encoding? (MR-0100, locked 01.12.2026 before the measured run)

**Question.** The same problem can be written in several ways:
- **Tseitin's parity constraints on a graph:** every vertex has a charge, and the edges at each vertex must sum to that charge mod 2. When the total charge is odd, the system has no solution.

Is "how hard it is to show there is no solution" a property of the problem? Or is it a property of the encoding and the proof system? The answer is partly known (see "Known ground truth"). The test measures how far the known answer reaches across our own frames and translations, and puts the result in the registry as a measurement, not as an algorithm.

**Translations (one problem, three forms).**
- **T1, CNF.** Each vertex's parity constraint becomes clauses. This form is solved by CaDiCaL and MiniSat, and checked through resolution proofs.
- **T2, linear equations over GF(2)** (the group form). This form is solved by Gaussian elimination, written in our own code.
- **T3, the graph itself:** size, a treewidth upper bound (min-degree elimination), and a lower estimate of edge expansion, all computed in our own code.

**Frames inside T1** (should not matter; the test checks that they don't):
- clause order (5 seeds);
- variable renaming (5 seeds);
- which vertex carries the odd charge;
- the direct encoding versus the split encoding (a vertex of degree d becomes a chain of degree-3 parities with new variables);
- the solver (CaDiCaL or MiniSat).

**Families.**
- grids and tori k × k;
- random 3-regular graphs (expanders with high probability; fixed seeds);
- K3,n and K_n;
- Petersen.

Sizes grow until a run reaches the time limit.

**Measures.**
- **T1:**
  - the solver's conflicts and time;
  - the size of the LRAT proof from CaDiCaL.
  - Every proof is checked twice: by CaDiCaL's own checker and by an LRAT checker we write independently. A proof that is not checked is not counted.
- **T2:** row operations of the elimination, and the certificate. The certificate is the set of equations whose sum is 0 = 1, and it is checked by adding them up.
- **T3:** the graph measures above.

**Known ground truth** (claim kind `known`, with sources):
- Urquhart (1987): Tseitin formulas on expanders need resolution proofs of exponential size.
- Ben-Sasson and Wigderson (2001): resolution width is bounded below by expansion, and size by width.
- Over GF(2), the same unsolvability has a certificate of polynomial size: one combination of the vertex equations. Gaussian elimination finds it.

**Predictions, to be registered before the first run:**
- **P1 (frames inside T1):** across instances, the Spearman correlation of log conflicts between any two frames has a 95 % interval whose lower bound is above 0.5. Hardness survives the frames.
- **P2 (graph ↔ CNF):** the treewidth bound and log conflicts correlate positively, and the expander family grows faster than the grid family. The growth slope of log conflicts against n is compared by its interval.
- **P3 (CNF ↔ GF(2), the predicted break):**
  - The elimination cost stays within a fixed polynomial bound (row operations ≤ m³ for m edges) on every instance.
  - Its correlation with log conflicts inside the expander family is undecided or below 0.3.
  - Hardness does not survive this translation. Recorded together with the known ground truth, this is the result the registry shows.
- **P4 (certificates):** every reported UNSAT result has a checked certificate: LRAT for T1, the equation sum for T2.

**Verdict rule.** Each of P1-P4 gets holds, fails or undecided, as in the aphorism specs. No overall "passes": the registry shows the four separately, because the interesting result is where hardness survives and where it breaks.

**Tools, all local:**
- CaDiCaL 1.7.3 and MiniSat in WSL Ubuntu-24.04. Both are already installed; nothing new is installed.
- Our own generator, LRAT checker, GF(2) elimination and graph measures, in Python with no packages.
- Runs go through `runlimit.py` with a time limit for each run.

### Test 4: locked details

These details were fixed after a smoke run on four small instances (Petersen, a 3-regular graph on 24 vertices, the 5 × 5 grid, K7). The smoke run checked that the pipeline works; its numbers are not part of the result.

- **Code:** `world/tseitin.py` and `world/lrat_check.py`, run in WSL Ubuntu-24.04 with CaDiCaL 1.7.3 and MiniSat.
- **Families and sizes:**
  - grid and torus, k = 3..40;
  - 3-regular random graphs with seeds 1, 2 and 3, n = 8..200 in steps of 4;
  - K3,n, n = 2..40;
  - K_n, n = 3..14;
  - Petersen.
  - Each family stops at the first size whose base run times out.
- **Frames (8 runs per instance):**
  - base;
  - shuffle1-4 (clause order, literal order and variable names, seeded);
  - charge_last;
  - split;
  - MiniSat on the base CNF.
  - On graphs of maximum degree 3, `split` is the same CNF as base. This raises the agreement of the pairs that involve `split`, and the report shows those pairs separately.
- **Limits:**
  - 60 s per run;
  - our own LRAT check for proofs up to 200 MB;
  - a larger proof is counted as checked by CaDiCaL only, and is reported.
- **Statistics:** Spearman with Fisher z intervals, as in `world/aphorism_spec.py`, on log conflicts. For each pair of frames, the instances are used where both runs finished. Timeouts are counted and reported, not imputed.

**The predictions, as locked.** P1, P2 and P4 are as above. P3 is restated here. Inside a family, both the elimination cost and the conflicts grow with size, so a plain correlation between them would be positive for a trivial reason. The comparison is therefore made on growth rates.

- **P1:** for every pair of frames, the lower bound of the 95 % interval for Spearman(log conflicts) is above 0.5.
- **P2:**
  - (a) Spearman(treewidth bound, log conflicts of base) over all instances has its interval above 0;
  - (b) the least-squares slope of log conflicts against the number of vertices is larger for the pooled 3-regular families than for the grid family. The 95 % interval of the difference lies above 0.
- **P3:**
  - (a) on every instance, the elimination's row operations are at most m³ (m = edges);
  - (b) in the pooled 3-regular families, the slope of log conflicts against the number of vertices exceeds the slope of log row operations. The 95 % interval of the difference lies above 0.
- **P4:**
  - every GF(2) certificate checks;
  - no CaDiCaL proof is refused by our checker or lacks the empty clause;
  - proofs above the size limit are listed.

Each of P1-P4 is reported as holds, fails or undecided. There is no overall verdict.

## Test 4b: the encoding effect (MR-0102, locked 01.12.2026 before the measured run)

Test 4b measures the effect of the split encoding, in which each vertex becomes a chain of 3-parities. The split formula is the Tseitin formula of a different graph, in which each high-degree vertex becomes a path. The test runs on fresh instances: d-regular graphs for d = 3 to 6 and complete bipartite graphs. Its predictions E1-E4 were committed before any measured run. The predictions and the results of tests 4 and 4b are published after review.

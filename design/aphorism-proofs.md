# Aphorism proofs: how few sentences does a proof need? (design, 28.11.2026)

Status: design only, not built. It is a new measure for the lab (`world/aphorism_lab.py`) and a new kind of quest for
story mode (`design/story-mode.md`).

## The question

In 1956 Gödel asked von Neumann how fast a machine can decide whether a formula has a proof of length at most n
(Hartmanis 1989; Sipser 1992). We ask the same question with a different length: **the number of human-sized
steps**.

An **aphorism proof** of a theorem T is a sequence of k sentences s1 … sk such that:

1. every sentence si has a **translation**, a Lean statement Pi that elaborates at the pinned Mathlib;
2. every step **closes**: Pi follows from P1 … P(i-1) and the library by one fixed **step closer** C (for example
   `simp`, `aesop`, `exact?` or a hammer) within a fixed budget b (heartbeats or seconds);
3. Pk is T: the same statement, by definitional equality (`world/proof_audit.py`).

The question is: **does T have an aphorism proof with at most n sentences, for closer C and budget b?**

- The k sentences are the certificate.
- Checking a certificate means running C at most k times within budget b, so the question has the form of NP.
- Because the budget makes every step decidable, the question is decidable. This differs from k-provability in a
  first-order calculus, which is undecidable for LK (Buss 1991).

Rank is the wrong measure here. Rank is the **longest** chain of places below a result. An aphorism proof asks for
the **fewest** checkpoints that one closer can bridge.

## What makes an aphorism proof match its proof

The kernel decides the first measure; we compute the other two.

- **Soundness:** Lean checks the whole chain. A chain that fails is not an aphorism proof. An AI suggestion never
  counts before this.
- **Necessity:** removing any sentence breaks the chain under (C, b). A sentence that can be dropped is decoration.
- **Faithfulness:** each sentence says what its Pi says. This is a translation, and the player chooses it, as in
  story mode. A back-translation agreement score can support the choice, but it is not a proof.

## Frames

The closer C and the budget b are frames: we chose them, and others could choose differently. A verdict such as "T
has a 5-sentence aphorism proof" is reported in the same way as the aphorism cards:

- **frame invariance:** does the verdict survive a change of closer and budget?
- **universality:** across a family of theorems, how often does it hold?

Short Lean source and short terms are other frames of "length". For 1+1=2 they give 4 source lines, 1,555 term
nodes and 17,587 distinct subterms (`world/data/proof-sizes.json`). Every report states which length it uses.

## What we can compute

- **Upper bounds, constructively.**
  1. Start from an existing Lean proof and list its intermediate statements: its `have` steps and the lemmas it
     uses from its cone.
  2. Merge neighbouring steps greedily while C still closes the merged gap within b.
  3. The remaining checkpoints are an aphorism proof. Their number k is an upper bound on the minimum.

  Different merge orders give different k. The order is a frame too, so we report the spread.
- **The minimum is hard.** Finding the smallest checkpoint set looks like the problems that are NP-hard to
  approximate for propositional proof length (Alekhnovich, Buss, Moran and Pitassi 2001). This is our inference; we
  found no paper that states it for this setting. We report upper bounds and spreads, never a claimed minimum.
- **Lower bounds** belong to proof complexity. We leave them open.

## Related work and what we borrow

- **Structured proofs with fixed justifications:**
  - Mizar's checker and "obvious inferences" (Davis 1981; Rudnicki 1987);
  - Isar (Wenzel 1999);
  - Naproche / ForTheL, where each step is discharged by an ATP;
  - Lamport's hierarchical proofs (2012).

  From these we take the idea that the closer fixes the step size.
- **Step closers measured:**
  - Sledgehammer: Judgement Day (Böhme and Nipkow 2010), and MizAR 40 (Kaliszyk and Urban 2015). From these we take
    the budget protocol.
  - ATP cross-verification of Mizar (Urban and Sutcliffe 2008): atomic steps are re-proved about 99.8% of the time,
    while whole proofs are hard. This is a first sense of the gap between one step and a whole proof.
  - Lean Copilot (Song, Yang and Anandkumar 2024): the average number of manual steps under a closer.
- **Compression:**
  - semi-intelligible Isar proofs (Blanchette et al. 2016): steps are merged while `metis` still closes them. This
    is the closest to our upper-bound procedure;
  - fixed-point compression into Mizar (Urban et al. 2012). It warns that over-compressed text stops being human,
    and that checking time can explode;
  - lemma mining (Kaliszyk and Urban 2013): how to choose good checkpoints.
- **Sketches:**
  - Draft, Sketch, and Prove (Jiang et al. 2023);
  - DeepSeek-Prover-V2 (2025);
  - LEGO-Prover (2024);
  - blueprints (leanblueprint).

  These turn sentences into subgoals and close them, but they optimise success, not the number of steps.
- **Faithfulness:** ProofFlow (2025); work showing that compiling is not faithful (2026); ProofNet# (2024).
- **Length of proofs:** Parikh (1973), Krajíček (1989), Buss (1991, 1994); Gödel's letter (Hartmanis 1989; Sipser
  1992; Urquhart 2010).

We do not claim to be first. In a first search we found no work that asks for the **minimum** number of steps under
a fixed closer, ties each step to a sentence, and tests the verdict **across closers**. That combination is what we
want to try. If it exists, we want to credit it.

## First experiments

1. **1+1=2 and the IVT world.** These are small: run the greedy upper bound under `simp`, `aesop` and `exact?`, at
   two budgets, and report k and its spread.
2. **One theorem across closers.** Is "k ≤ 5" invariant?
3. **Bregman–Minc** (fog at our pin; see the research handover). Write its aphorism proof first, then fill the
   steps. This is the story-mode loop on a real result.

## What is needed

- a step runner on the check provider (one Lean job per gap, with the budget enforced);
- the greedy merge as a tool (`world/aphorism_proof.py`), writing `lab/results/<id>.json`;
- a card in Stories and frames, showing:
  - k per closer;
  - the spread;
  - necessity;
  - the player's faithfulness choice.

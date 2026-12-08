# Aphorism specs: test a claim about mathematics without writing code

An **aphorism** is a short claim about mathematics, such as "deeper results stand on more" or "the longest chain is the spine of the proof". The aphorism lab (`world/aphorism_lab.py`) measures a few of them on Mathlib. An **aphorism spec** lets anyone add their own: a short TOML file and one command. You can test it on a small graph you drew yourself (a **toy model**) in a second, then on Mathlib.

```
py -3 -I world/aphorism_spec.py measures                 # the menu of measures and statistics
py -3 -I world/aphorism_spec.py check my-claim.toml      # check the file, measure nothing
py -3 -I world/aphorism_spec.py run my-claim.toml        # measure it (add --out result.json to keep the numbers)
```

On macOS and Linux use `python3 -I`. The tool needs Python 3.11 or newer and nothing else. The examples are in `aphorisms/examples/`.

## What happens to the words

**Nothing reads the words.** The `text` of a spec is a label. No program interprets it, and no AI runs while the tool measures.

**The person who writes the spec makes the translation.** They choose a measure for each word, and that choice is written in the file for everyone to see. "Deeper" can be the rank, the closure size or the rank inside the view a page shows. Each choice is one **translation** in the sense of `docs/how-the-game-works.md`. A claim is *clear* when its translations agree. `kind = "translations"` (below) counts where they do not.

**What is measured is structure only:**
- the places;
- which places each one uses;
- the axioms each one rests on;
- its folder (its module in Mathlib);
- its name.

The measures and statistics form a fixed menu, so a claim can be tested only if it can be put in those terms. "Analysis rests on more choice than algebra" can. "Beautiful proofs are short" cannot, because there is no measure of beauty.

Every number is **computed**. The same files give the same numbers. None of it is **Lean-checked**; Lean checked only the library the numbers come from.

## A spec, line by line

```toml
text = "Analysis rests on Classical.choice more than algebra does."
note = "Optional: anything you want to remember about this spec."
model = "mathlib"               # or the path of a toy model file, or an inline [model] table
contexts = "worlds"             # "worlds": one number per world; "whole": one number for the whole model
statistic = "share"             # spearman | share | mean
x = "choice"                    # the measure
among = "folder:Mathlib.Analysis"   # optional: only places where this 0/1 measure is 1
versus = "folder:Mathlib.Algebra"   # optional: subtract the same statistic over this group
threshold = 0.0                 # the verdict holds when the statistic is at least this number

[frames]
cut = ["all", 6, 3]             # the depths where a world is cut ("all" = everything it stands on)
tie = ["small", "large"]        # how the longest chain picks among equally long ways down
```

**Contexts.**
- With `contexts = "worlds"`, each world is one context. On Mathlib these are the 213 worlds of `topology/world-heights.json`; `worlds = [...]` picks some of them.
- A context's **view** is its top place and everything it stands on, cut at the frame's depth.
- With `contexts = "whole"`, the view is the whole model and the top is a place of the largest rank (the tie-break picks which one). There is no cut.

**Statistics**, over the places of a view (restricted by `among` when it is given):
- `spearman`: Spearman's rank correlation between `x` and `y`. Ties get average ranks.
- `share`: the share of places with `x` at least `at_least` (default 1). For a 0/1 measure this is the share of places where it holds.
- `mean`: the mean of `x`.
- With `versus`, the value is the statistic over `among` minus the same statistic over `versus`.

A place where a measure is undefined is left out, for example a Mathlib place with no axioms listed.

**Frames and the verdict.** A frame is a choice we made and could have made otherwise. The frames are every pair of a cut and a tie, plus the threshold moved by ±0.1. The first cut and the first tie form the **reference frame**. The report gives:
- **invariance:** the share of contexts whose verdict is the same in every frame;
- **universality:** the share of contexts where the verdict holds in the reference frame.

Both are given at the threshold and at ±0.1. These are the aphorism lab's numbers (`docs/how-the-game-works.md`, "Aphorisms and frames").

**Interval verdicts.** A verdict at a fixed threshold treats 0.51 and 0.49 as opposite answers. When the places of a view are few, or when the numbers come from a sample (trials of an experiment), that difference can be noise. With `verdict = "interval"` (and `confidence`, default 0.95), each value gets a confidence interval:
- **for `share`:** Wilson's interval;
- **for `mean`:** the normal interval of the mean;
- **for `spearman`:** a Fisher z interval with Bonett and Wright's variance;
- **with `versus`:** the normal interval of the difference.

The verdict then has three values:
- **holds:** the whole interval lies above the threshold;
- **fails:** the whole interval lies below it;
- **undecided:** otherwise.

The report adds a second summary:
- **invariance:** the share of contexts whose verdict is *decided and the same* in every frame;
- the shares of contexts that hold, fail or are undecided in the reference frame.

The point summary stays as it was. For a whole library the places are a population, not a sample, and the interval is a caution, not a test.

**Translations.** `kind = "translations"` with `measures = ["rank", "closure", "rank_in_view"]` compares several readings of one word:
- With worlds, each reading is taken at each world's top. With `contexts = "whole"`, it is taken at every place, up to 400 places.
- Only the first cut and the first tie are used.
- The report counts the pairs on which two readings give opposite orders, and the 3-cycles of their majority order. It also gives the Spearman correlation of each pair of readings.

## Measures

| Measure | What it is |
|---|---|
| `rank` | the place's rank in the whole model: the longest chain of places below it |
| `rank_in_view` | the longest chain below the place inside the view |
| `closure` | how many places of the view it stands on, directly or not (with cut "all": everything it stands on) |
| `uses` | how many places it uses directly |
| `used_by` | how many places of the view use it directly |
| `distance` | steps from the top down to it, inside the view |
| `on_chain` | 1 if it is on the longest chain from the top (chosen by the frame's tie-break) |
| `near_chain` | 1 if it is on that chain or one direct use away from it |
| `choice`, `propext`, `quot`, `other` | 1 if it rests on that axiom, directly or not (`other`: any other axiom, `sorryAx` included) |
| `folder:<prefix>` | 1 if its folder starts with `<prefix>` (on Mathlib, its module: `folder:Mathlib.Analysis`) |
| `name:<text>` | 1 if its name contains `<text>` (a plain substring, not a meaning) |
| `logic_n` | the level n of its statement as Lean writes it (Πn or Σn; 0 without a quantifier); none for data, types and structures |
| `sigma` | 1 if the statement's outermost quantifier block is existential (Σn), else 0 |
| `hidden` | how many leaves of the statement are defined predicates that could hide quantifiers if unfolded |
| `higher` | 1 if a quantifier of the statement ranges over functions or sets (`ℕ → ℝ`, `Set α`, `Filter α`), else 0 |

The four statement measures come from `MathLogic.lean` (design/logical-complexity.md). On Mathlib they read `rank/mathlib-logic.tsv` when it is present, else `rank/statement-forms.json`, which holds only the places on the maps; places without a level are left out of a statistic. `world/statement_audit.py` reads the same forms for one place or a new statement.

`py -3 -I world/aphorism_spec.py measures` prints the same list.

## Toy models

A toy model is a graph you draw by hand: places, the places each one uses, and optionally its axioms and folder. It is the quickest way to see what a measure does before you trust it on Mathlib, or to build the smallest example where a claim fails.

```toml
name = "toy groups"

[places]
Set = []                                            # a place that uses nothing
Group = { uses = ["Set"], folder = "Algebra" }
Subgroup = ["Group", "Set"]                         # a list is short for { uses = [...] }
card_coset = { uses = ["Subgroup"], axioms = ["Classical.choice"] }
lagrange = { uses = ["card_coset", "Subgroup"] }

[worlds]                                            # optional: world name = its top place
lagrange = "lagrange"
```

How the tool reads a toy model:
- **Ranks:** computed from the graph. A cycle is an error that names it.
- **Axioms:** go up the graph. A place rests on an axiom when it, or anything it stands on, lists it. The names `Classical.choice`, `propext` and `Quot.sound` are recognised; any other name counts as `other`.
- **Places named only in `uses`:** added as places with no uses of their own, and listed in a note. Read the note: a typo becomes such a place.
- **Worlds:** without `[worlds]`, every place that no other place uses is a world, named after itself.
- **Statement forms:** a place can take `logic = "Π2"` (a level: `0`, `Πn` or `Σn`), `hidden = 2` and `higher = true` for the four statement measures. A place without `logic` has no level. `aphorisms/examples/statement-forms-toy.toml` uses them.

A spec names its model as `model = "toy-groups.toml"`, a path relative to the spec. It can also hold the model in a `[model]` table. `aphorisms/examples/toy-groups.toml` is a complete toy model with three specs that use it.

## Mathlib data

`model = "mathlib"` needs a rank table and an edge table. It also reads:
- `topology/world-heights.json`;
- `rank/mathlib-axioms.tsv.gz` for the axiom measures;
- a module table for the folder measures.

The tool takes the first of these that is present:

1. **Full tables, made with Lean:** `rank/mathlib.tsv`, `rank/mathlib-edges.tsv` and `rank/mathlib-modules.tsv` (`lake env lean MathRank.lean`; see the README's optional section; it takes hours).
2. **Full tables, downloaded:** `mathlib.tsv.xz`, `mathlib-edges.tsv.xz` and `mathlib-modules.tsv.xz` from the repository's release named after the Mathlib commit, about 41 MB in all. Put them in `rank/` and check them against the release's `SHA256SUMS`. They cover all 295,010 places of the pinned Mathlib.
3. **Lite tables, in the repository:** `rank/mathlib-lite.tsv.xz`, `rank/mathlib-lite-edges.tsv.xz` and `rank/mathlib-lite-modules.tsv.xz`, described in `rank/mathlib-lite.json`. They hold only the places that the 213 worlds stand on. Every spec over worlds gives the same numbers with them as with the full tables, because a world's view never leaves its closure. A spec that needs places outside the worlds needs the full tables, and the report says when the lite tables were used.

Toy models need none of these. On our machine loading the full tables took about 10 seconds, and each Mathlib example over the 213 worlds about 10 more.

`py -3 -I world/aphorism_spec.py pack --lite rank --full <folder outside the repository>` writes the lite and the full compressed tables from the full ones, with SHA-256 sums. The data is derived from Mathlib and keeps Mathlib's licence (Apache 2.0, `NOTICE`).

## In the browser

The game's Aphorism lab (Learn › Aphorism lab) runs the same specs without Python: a form writes the TOML, a toy
model can be drawn by clicking, and "Export TOML" gives a file this tool reads. The browser engine
(`web/play/aphorism/engine.js`) is a port of this tool and gives the same numbers (`world/test_aphorism_web.py`
compares both on every example and on Mathlib worlds).

For Mathlib the browser reads a pack built from the lite tables: `py -3 -I world/aphorism_pack.py` writes
`rank/aphorism-web/` (about 7 MB of gzip files: names, ranks, edges, folders, axioms, logic levels). It is not
committed; without it the lab runs only on toy models and says how to build the pack.

**Looking for a model.** `web/play/aphorism/search.js` looks for a toy model with a given outcome: the claim fails in
some world, holds in every world and frame, depends on the frame, or (for translations) the translations disagree or
agree. "Smallest first" enumerates, for n = 2, 3, … places, every graph in which place i may use only places before
it (every finite dependency graph has such an order, so this covers every model with n places up to renaming), and
every value of the features the spec reads (axioms, folder and name prefixes, logic levels). When nothing is found up
to n, no model with at most n places has the outcome; this is a finite check, not a statement about larger models.
"Change the toy" applies random edits to a starting model and keeps the smallest hit; it proves nothing when it finds
nothing. Two findings so far: `spearman(closure, rank) >= 0.95` per world holds in every model with at most 6 places
(33,866 models), and `share(near_chain) >= 0.5` in every model with at most 5 places.

## Examples

| File | What it shows |
|---|---|
| `chain-spine-toy.toml` | the lab's "longest chain is the spine" on the toy, under cuts and tie-breaks |
| `height-rank-toy.toml` | "height on the map is the rank": the rank inside a cut view against the rank in the model |
| `deeper-translations-toy.toml` | three translations of "deeper" over every place of the toy |
| `choice-analysis-mathlib.toml` | "analysis rests on choice more than algebra", per world, on Mathlib |
| `deeper-translations-mathlib.toml` | three translations of "deeper" at the tops of Mathlib's worlds |

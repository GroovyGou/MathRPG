# mathrpg-paper/1

A paper spec is a deterministic JSON projection of a world package and an
ordered contribution-log slice. It carries the formal anchors, attribution,
draft state and inputs needed for the verification appendix.

## Inputs

The world package is a JSON object with these fields.

- `title` is the paper title. `paragraphs` is an ordered array of plain-text
  strings. The builder preserves each string exactly.
- `lean.declarations` is the selected view of the Lean export. Each declaration
  supplies `name`, `kind`, `statement`, `typeHash`, `depsInCone` and
  `axioms` in the repository's `Export.lean` format.
- `members` is an array of trusted membership records with unique `id`, display
  `name` and `type` (`human` or `ai`). Authorization and the classification
  of principals come from the input registry.
- Optional `places` maps declaration names to supplemental metadata. A place
  can provide `review`, a claimed `uses` array, `bib` keys and `arxiv` IDs.
- Optional `references.bib` and `references.arxiv` map keys and versioned IDs
  to offline records. A BibTeX record may also point to its cached arXiv
  record via `arxiv`. The fixture supplies both maps.
- `verification` contains `toolchain`, the pinned Mathlib revision in `mathlib`,
  `build_hash` and the `reproduce` command. These fields are supplied by the
  world package producer.

The contribution input is the full [mathrpg-log/1](log-1.md) JSON Lines
chain. The builder checks it with `contrib.verify`, applies authorized
corrections with `contrib.effective`, then selects the effective,
non-retracted entries whose original sequence numbers are in the requested
half-open interval. Omit the bounds to use the whole log. The caller supplies
authorized editor IDs from the log's published editor list. Corrections after
the interval can update entries inside it. The builder reads the F6 `kind` and
the nested `how.mode`, `how.model` and `how.version` from each effective entry.

## Output and validation

The output object has `schema: "mathrpg-paper/1"`, `title` and the following
sections.

- `authors` contains every human member with an effective entry in the slice,
  keyed by ID for deduplication and sorted by ID. Each entry carries the ID,
  display name and union of CRediT roles from the table below. AI principals
  have no byline or credit-table row. A human contributor's use of AI still
  belongs in the AI-use statement.
- `ai_use` contains one record per AI entry in slice order. It carries model,
  version, step (the F6 kind) and evidence (`recorded` or `declared`). Recorded rows must
  supply model and version. Undisclosed values in declared rows are JSON null.
- `theorems` contains every declaration with Lean kind `theorem`, sorted by
  exact Lean name. Each entry carries `lean` (for the TeX `\lean{}` anchor),
  `hash` (Lean's statement hash), `review` (default `unreviewed`), `statement`
  and `uses`. The builder computes `uses` as the sorted unique intersection of
  `depsInCone` with the declarations in view, including non-theorem places.
  A supplied claim must equal that set. Missing and additional claimed
  dependencies both cause rejection.
- `paragraphs` preserves input order and gives each entry `text`, `ai_drafted`
  and `human_approved`. The text hash is `sha256:` followed by the SHA-256 of the exact UTF-8 bytes.
  A matching `what` hash on an AI row marks the paragraph as AI-drafted.
  A later human auditing row approves the exact hash by naming it in `on`.
  An AI row recording a new draft of that hash clears any earlier approval.
  Provenance stays in the spec after approval. The renderer displays the
  pending-approval flag until a later human audit.
- `references` contains only the BibTeX and cached arXiv records referenced by
  the places in view, including arXiv IDs linked by those BibTeX records.
  Missing referenced records cause rejection.
- `verification` carries the supplied pins, build hash and reproduce command,
  plus the sorted union of axioms from the declarations in view.

The fixture uses the F6 labels from the repository's atlas design. This task
proposes the CRediT mapping and the paragraph-audit convention.

| F6 kind in the contribution log | CRediT roles |
| --- | --- |
| `route` (authoring a route) | Methodology, Software |
| `fog` (lifting fog) | Investigation, Software |
| `audit` (auditing) | Validation |
| `replicate` (replicating) | Validation |

The JSON CLI serializes UTF-8 with sorted object keys and a trailing newline.
`validate_spec(spec, world, log, start=..., stop=..., editors=...)` rebuilds
the document and checks it against the supplied spec. Verification of the
Lean export, build hash and log origins belongs to their producers.

## Rendering

```sh
python3 -B world/paper.py world/fixtures/paper/world.json world/fixtures/paper/log.jsonl world/fixtures/paper/expected.json
python3 -B world/paper_tex.py world/fixtures/paper/expected.json world/fixtures/paper/expected.tex
python3 -B -m unittest -v world.test_paper
```

Use `--start` and `--stop` to set slice bounds and repeat `--editor` for each
authorized log editor.

The renderer accepts a built paper spec and emits a standalone article,
including a CRediT footnote table, an AI-use section and a verification
appendix. TeX treats input fields as text, uses standard font and math
packages, and needs no external references file. The renderer reuses the
project's TeX escaping and its visible code-point fallback for unsupported
characters. When a TeX engine is available, the tests compile the fixture
in an isolated temporary directory with shell escape disabled.

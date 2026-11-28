"""Render a mathrpg-paper/1 spec as a standalone LaTeX article."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

if __package__:
    from .latex import escape, lean
    from .paper import SCHEMA
else:
    from latex import escape, lean
    from paper import SCHEMA

PREAMBLE = r"""\documentclass[a4paper]{article}
\usepackage[T1]{fontenc}
\usepackage{amsmath,amssymb}
\newcommand{\lean}[2][]{\texttt{\if\relax\detokenize{#1}\relax\detokenize{#2}\else#1\fi}}
"""


def lean_name(name):
    if re.fullmatch(r"[\w.']+", name):
        return lean(name)
    # An arbitrary quoted Lean identifier can contain TeX syntax.
    return r"\lean[" + "{" + escape(name) + r"}]{}"


def credit_table(authors):
    rows = [r"\begin{tabular}{@{}p{.28\linewidth}p{.64\linewidth}@{}}",
            r"\textbf{Author} & \textbf{CRediT roles} \\"]
    rows.extend(escape(author["name"]) + " & " + escape(", ".join(author["roles"])) + r" \\"
                for author in authors)
    rows.append(r"\end{tabular}")
    return "\n".join(rows)


def render_tex(spec):
    if spec["schema"] != SCHEMA:
        raise ValueError("unsupported paper spec")
    authors = spec["authors"]
    author_line = r" \and ".join(escape(author["name"]) for author in authors)
    if authors:
        author_line += r"\thanks{" + credit_table(authors) + "}"
    out = [PREAMBLE, r"\title{" + escape(spec["title"]) + "}",
           r"\author{" + author_line + "}", r"\date{}", r"\begin{document}", r"\maketitle"]
    for paragraph in spec["paragraphs"]:
        if paragraph["ai_drafted"] and not paragraph["human_approved"]:
            out.append(r"\noindent\textbf{AI-drafted, awaiting human approval.}\par")
        out.extend([escape(paragraph["text"]), ""])

    out.append(r"\section{Theorems}")
    for theorem in spec["theorems"]:
        out.extend([r"\noindent " + lean_name(theorem["lean"]) + r"\par",
                    escape(theorem["statement"]) + r"\par",
                    "Statement hash: " + escape(theorem["hash"]) + r"\par",
                    "Review: " + escape(theorem["review"]) + r"\par",
                    "Uses: " + (", ".join(map(lean_name, theorem["uses"])) or "None") + r"\par", ""])

    out.append(r"\section{AI-use statement}")
    if not spec["ai_use"]:
        out.append("No AI use appears in the selected contribution log.")
    for row in spec["ai_use"]:
        model = row["model"] or "model undisclosed"
        version = row["version"] or "version undisclosed"
        out.extend([escape(f'{row["step"]}: {model}, {version} ({row["evidence"]}).'), ""])

    references = spec["references"]
    if any(references.values()):
        out.append(r"\section{References}")
        for source in ("bib", "arxiv"):
            for key, record in sorted(references[source].items()):
                details = [f"{source} {key}"]
                for field in ("title", "authors", "doi", "arxiv"):
                    if field in record:
                        value = record[field]
                        details.append(", ".join(value) if isinstance(value, list) else value)
                out.extend([escape(". ".join(details)), ""])

    out.append(r"\section{Verification appendix}")
    verification = spec["verification"]
    for label, key in (("Toolchain", "toolchain"), ("Mathlib pin", "mathlib"),
                       ("Axioms in the Lean view", "axioms"), ("Build hash", "build_hash"),
                       ("Reproduce", "reproduce")):
        value = verification[key]
        if key == "axioms":
            value = ", ".join(value) or "None"
        out.extend([r"\noindent\textbf{" + label + ":} " + escape(value) + r"\par", ""])
    return "\n".join(out + [r"\end{document}", ""])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        output = render_tex(json.loads(args.spec.read_text(encoding="utf-8")))
        args.output.write_bytes(output.encode("utf-8"))
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(2, f"paper_tex: {error}\n")
    print(f"wrote {args.output}")


if __name__ == "__main__":
    main()

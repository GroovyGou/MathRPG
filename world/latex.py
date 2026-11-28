"""MathRPG prototype: the world as an A4 LaTeX article (formal-foundations.md §27, visual-grammar.md §2-§3).

One more presentation P of the same cone: statements come from Lean, the informal layer from the binding,
numbers from the true ranks (rank.item). Standard library only; the output needs amsmath, amssymb, amsthm.

    py -3 world/latex.py ivt-cone.json world/ivt.binding.toml rank/ivt-world.tsv out.tex [world/encounters.toml]
"""
from __future__ import annotations

import importlib.util
import json
import re
import sys
import tomllib
from pathlib import Path

_spec = importlib.util.spec_from_file_location("numbering", Path(__file__).with_name("numbering.py"))
numbering = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(numbering)

# Unicode in Lean statements -> math-mode LaTeX. Anything not listed falls back to a visible [U+XXXX].
MATH = {
    "∀": r"\forall", "∃": r"\exists", "¬": r"\neg", "∧": r"\wedge", "∨": r"\vee", "→": r"\to", "↔": r"\leftrightarrow",
    "←": r"\leftarrow", "≤": r"\le", "≥": r"\ge", "≠": r"\ne", "∈": r"\in", "∉": r"\notin", "⊆": r"\subseteq",
    "⊂": r"\subset", "∩": r"\cap", "∪": r"\cup", "⋂": r"\bigcap", "⋃": r"\bigcup", "⊓": r"\sqcap", "⊔": r"\sqcup",
    "∅": r"\emptyset", "⊤": r"\top", "⊥": r"\bot", "×": r"\times", "∘": r"\circ", "·": r"\cdot", "⋯": r"\cdots",
    "−": "-", "⟨": r"\langle", "⟩": r"\rangle", "⦃": r"\{\!|", "⦄": r"|\!\}", "↑": r"\uparrow", "⇑": r"\Uparrow",
    "ℝ": r"\mathbb{R}", "ℕ": r"\mathbb{N}", "ℤ": r"\mathbb{Z}", "ℚ": r"\mathbb{Q}", "ℂ": r"\mathbb{C}",
    "α": r"\alpha", "β": r"\beta", "γ": r"\gamma", "δ": r"\delta", "ε": r"\varepsilon", "η": r"\eta",
    "θ": r"\theta", "ι": r"\iota", "λ": r"\lambda", "μ": r"\mu", "π": r"\pi", "σ": r"\sigma", "τ": r"\tau",
    "φ": r"\varphi", "ψ": r"\psi", "ω": r"\omega", "Ω": r"\Omega", "∞": r"\infty", "ᶜ": r"^{c}", "⁻¹": r"^{-1}",
    "²": r"^{2}", "₀": "_0", "₁": "_1", "₂": "_2", "₃": "_3", "₄": "_4", "ℓ": r"\ell", "<": "<", ">": ">", "|": "|",
    "⊇": r"\supseteq", "⊃": r"\supset", "≃": r"\simeq", "≅": r"\cong", "⨅": r"\bigsqcap", "⨆": r"\bigsqcup", "￢": r"\neg",
    "⁅": "[", "⁆": "]", "∑": r"\sum", "∏": r"\prod", "∫": r"\int", "∂": r"\partial", "∆": r"\Delta", "≈": r"\approx",
}
TEXT = {"\\": r"\textbackslash{}", "{": r"\{", "}": r"\}", "#": r"\#", "$": r"\$", "%": r"\%", "&": r"\&",
        "_": r"\_", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}", "‘": "`", "’": "'", "“": "``", "”": "''"}


def escape(text: str) -> str:
    """Plain text (or a Lean statement) -> LaTeX text that pdflatex accepts in any font."""
    out, math, i = [], False, 0  # math: the last piece is a $...$ group; adjacent groups merge ("$$" is display)
    while i < len(text):
        key = text[i:i + 2] if text[i:i + 2] in MATH else text[i]
        i += len(key)
        if key in MATH:
            if math:
                glue = ""
                if MATH[key][:1] in "^_" and _ends_with_script(out[-1][:-1]):
                    glue = "{}"          # a^{c}{}^{c}: TeX forbids two scripts in a row
                out[-1] = out[-1][:-1] + glue + MATH[key] + "$"
            else:
                out.append(f"${MATH[key]}$")
            math = True
            continue
        if key in TEXT:
            out.append(TEXT[key])
        elif ord(key) > 127:
            out.append(r"\texttt{[U+%04X]}" % ord(key))
        else:
            out.append(key)
        math = False
    return "".join(out)


def _ends_with_script(math: str) -> bool:
    """Does this math text end with a superscript or subscript group (^{..}, _{..}, ^x, _x)?"""
    return re.search(r"[\^_](\{[^{}]*\}|[A-Za-z0-9])$", math) is not None


def label(name: str) -> str:
    """An ASCII, injective \\label key: characters other than [A-Za-z0-9.'_] become -hex-."""
    return "lean:" + re.sub(r"[^A-Za-z0-9.'_]", lambda m: f"-{ord(m.group()):x}-", name)


def lean(name: str) -> str:
    """\\lean{name} keeps the true Lean name; a non-ASCII name also gets an escaped display form for pdflatex."""
    return f"\\lean{{{name}}}" if name.isascii() else f"\\lean[{escape(name)}]{{{name}}}"


def read_ranks(text: str) -> dict[str, str]:
    """name -> "rank.item"; item = position by name among the TSV's places of that rank."""
    by_rank: dict[int, list[str]] = {}
    for line in text.splitlines():
        parts = line.split("\t")
        if len(parts) >= 2 and parts[1].strip().lstrip("-").isdigit():
            by_rank.setdefault(int(parts[1]), []).append(parts[0])
    return {name: f"{r}.{i}" for r, names in by_rank.items() for i, name in enumerate(sorted(names), 1)}


INTERNAL = re.compile(r"(^|\.)(_|match_|proof_|eq_\d|rec$|recOn$|casesOn$|brecOn$|below$|noConfusion)")


def infrastructure(name: str, kind: str) -> bool:
    last = name.rsplit(".", 1)[-1]
    return (kind not in ("theorem", "definition", "inductive") or last.startswith("inst")
            or ("." in name and re.match(r"to[A-Z]", last) is not None) or INTERNAL.search(name) is not None)


INST_BINDER = re.compile(r"\[(inst(?:_\d+)?) : ")


def display(statement: str) -> str:
    """Presentation only: drop auto-generated instance names ([inst_1 : T] -> [T]) where nothing else refers to them.
    The anchor (the exact statement) is untouched; this is what a reader sees."""
    text = " ".join(statement.split())
    for name in set(INST_BINDER.findall(text)):
        if len(re.findall(rf"\b{name}\b", text)) == 1:
            text = text.replace(f"[{name} : ", "[")
    return text


def renumber(env: dict, ranks: dict) -> dict:
    """Numbers come from world/numbering.py (the same in every view): items counted among the world's places."""
    as_int = {n: int(str(r).split(".")[0]) for n, r in ranks.items()}
    return numbering.world_numbers(env, as_int)


def entries(env: dict, binding: dict, ranks: dict) -> list[dict]:
    """What the paper shows, with kind, number and the author's title; ordered by rank, then item."""
    ranks = renumber(env, ranks)
    decls = {d["name"]: d for d in env["declarations"]}
    roads = {r["lean"]: r["role"] for r in binding.get("road", [])}
    conditions = {c["lean"]: c["says"] for c in binding.get("condition", [])}
    chosen = []
    for name, d in decls.items():
        bound = name == env["root"] or name in roads or name in conditions
        if not bound and (name not in ranks or infrastructure(name, d["kind"])):
            continue
        if name == env["root"]:
            kind, title = "theorem", binding["world"]["title"]
        elif name in roads:
            kind, title = "lemma", roads[name]
        elif d["kind"] == "theorem":
            kind, title = "proposition", conditions.get(name, "")
        else:
            kind, title = "definition", conditions.get(name, "")
        chosen.append({"decl": d, "kind": kind, "title": title, "number": ranks.get(name)})
    key = lambda e: tuple(int(x) for x in e["number"].split(".")) if e["number"] else (10**9, 0)
    return sorted(chosen, key=lambda e: (key(e), e["decl"]["name"]))


PREAMBLE = r"""\documentclass[a4paper]{article}
\usepackage{amsmath}
\usepackage{amssymb}
\usepackage{amsthm}
% Blueprint-style links to the formal side (our own macros, formal-foundations.md section 27).
% \lean{name} prints the name as written; \lean[display]{name} prints the escaped display (non-ASCII names).
\newcommand{\lean}[2][]{\par\noindent\textsf{Lean:} \texttt{\if\relax\detokenize{#1}\relax\detokenize{#2}\else#1\fi}}
\newcommand{\uses}[1]{\par\noindent\textsf{Uses:} #1}
% One counter for the label mechanism; the visible number is always set to rank.item by \num before an entry.
\newcounter{entry}
\newcommand{\num}[1]{\renewcommand{\theentry}{#1}}
\theoremstyle{plain}
\newtheorem{theorem}[entry]{Theorem}
\newtheorem{lemma}[entry]{Lemma}
\newtheorem{proposition}[entry]{Proposition}
\newtheorem{corollary}[entry]{Corollary}
\newtheorem{conjecture}[entry]{Conjecture}
\theoremstyle{definition}
\newtheorem{definition}[entry]{Definition}
\newtheorem{example}[entry]{Example}
\newtheorem{counterexample}[entry]{Counterexample}
\newenvironment{statement}{\par\smallskip\begin{flushleft}\ttfamily\small}{\end{flushleft}}
"""

NAMES = {"theorem": "Theorem", "lemma": "Lemma", "proposition": "Proposition", "definition": "Definition"}


def render_tex(env: dict, binding: dict, ranks: dict, encounters: dict | None = None) -> str:
    shown = entries(env, binding, ranks)
    kinds = {e["decl"]["name"]: e["kind"] for e in shown}
    ref = lambda name: f"{NAMES[kinds[name]]}~\\ref{{{label(name)}}}"
    out = [PREAMBLE, f"\\title{{{escape(binding['world']['title'])}}}",
           f"\\author{{the {escape(binding['world'].get('epithet', ''))}}}", r"\date{}", r"\begin{document}",
           r"\maketitle", r"\begin{abstract}", escape(binding["informal"]["claim"])]
    if binding["informal"].get("motivation"):
        out.append(r"\par\smallskip " + escape(binding["informal"]["motivation"]))
    out += [r"\end{abstract}", ""]
    section = None
    for e in shown:
        d = e["decl"]
        rank = e["number"].split(".")[0] if e["number"] else "unranked"
        if rank != section:
            section = rank
            out += [f"\\section*{{Rank {rank}}}" if rank != "unranked" else r"\section*{Unranked conditions}", ""]
        title = escape(e["title"]) if e["title"] else escape(d["name"])
        out += [f"\\num{{{e['number'] or '?'}}}", f"\\begin{{{e['kind']}}}[{{{title}}}]\\label{{{label(d['name'])}}}",
                r"\begin{statement}", escape(display(d["statement"])), r"\end{statement}"]
        if d.get("value"):          # a definition's body, as Lean prints it
            out += [r"\par\noindent\textsf{Body:}", r"\begin{statement}", escape(display(d["value"])), r"\end{statement}"]
        if d.get("fields"):         # a structure's fields
            out += [r"\par\noindent\textsf{Fields:}", r"\begin{statement}",
                    r" \\ ".join(escape(f["field"] + " : " + display(f["type"])) for f in d["fields"]), r"\end{statement}"]
        out.append(lean(d["name"]))
        uses = [ref(n) for n in sorted(set(d["depsInCone"])) if n in kinds and n != d["name"]]
        if uses:
            out.append(f"\\uses{{{', '.join(uses)}}}")
        out += [f"\\end{{{e['kind']}}}", ""]
        if d["name"] == env["root"]:
            steps = [f"{ref(r['lean'])} ({escape(r['role'])})" for r in binding.get("road", []) if r["lean"] in kinds]
            out += [r"\begin{proof}", "By " + ", then ".join(steps) + ".", r"\end{proof}", ""]
    if encounters:
        out += [r"\section*{Encounters}", ""]
        for i, enc in enumerate(encounters.get("encounter", []), 1):
            cert = enc["certified"]
            env_name = "example" if cert["side"] == "Prover" else "counterexample"
            out += [f"\\num{{E.{i}}}", f"\\begin{{{env_name}}}[{{{escape(enc['title'])}}}]\\label{{enc:{enc['id']}}}",
                    escape(enc["claim"]),
                    f"\\par\\noindent\\textsf{{Certified for the {escape(cert['side'])}:}} {escape(cert['says'])}",
                    lean(enc["lean_claim"]), lean(cert["lean_certificate"])]
            if enc.get("link"):
                out.append(r"\par " + escape(enc["link"]))
            out += [f"\\end{{{env_name}}}", ""]
    out.append(r"\end{document}")
    return "\n".join(out) + "\n"


def main(argv: list[str]) -> int:
    if len(argv) not in (4, 5):
        print(__doc__)
        return 2
    env = json.loads(Path(argv[0]).read_text(encoding="utf-8"))
    binding = tomllib.loads(Path(argv[1]).read_text(encoding="utf-8"))
    ranks = read_ranks(Path(argv[2]).read_text(encoding="utf-8"))
    encounters = tomllib.loads(Path(argv[4]).read_text(encoding="utf-8")) if len(argv) == 5 else None
    Path(argv[3]).write_text(render_tex(env, binding, ranks, encounters), encoding="utf-8")
    print(f"wrote {argv[3]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

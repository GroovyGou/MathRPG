"""Import the informal layer of an annotated LaTeX paper, without expanding TeX.

The output is a standalone TOML fragment. The export supplies evidence for
the explicit Lean links; paper text never supplies declaration contents.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import NamedTuple

KINDS = frozenset({"definition", "lemma", "proposition", "theorem", "corollary"})
LEAN_AXIOMS = frozenset({"propext", "Quot.sound", "Classical.choice"})
TOKEN = re.compile(r"\\(?:[a-zA-Z]+|[^\r\n])?|%[^\r\n]*(?:\r\n?|\n|$)|[{}\[\]]|[^\\%{}\[\]]+")
RENDERED_REF = re.compile(r"(?:Definition|Lemma|Proposition|Theorem|Corollary)~\\ref\{([^{}]+)\}")


class Entry:
    def __init__(self, kind: str, title: str):
        self.kind = kind
        self.title = title
        self.label = ""
        self.lean: list[str] = []
        self.uses: list[str] = []
        self.statement: list[str] = []
        self.proof: list[str] = []
        self.leanok = False


class Frame(NamedTuple):
    name: str
    entry: Entry | None
    body: list[str] | None


class Tokens:
    def __init__(self, text: str):
        self.parts = [token for token in TOKEN.findall(text) if not token.startswith("%")]
        self.index = 0
        self.braces = {}
        opened = []
        for i, token in enumerate(self.parts):
            if token == "{":
                opened.append(i)
            elif token == "}" and opened:
                self.braces[opened.pop()] = i

    def argument(self, opening: str = "{") -> str | None:
        """Read a group, leaving the cursor alone when the group is absent or incomplete."""
        parts = self.parts
        start = self.index
        while start < len(parts) and parts[start].isspace():
            start += 1
        if start == len(parts) or parts[start] != opening:
            return None
        if opening == "{":
            end = self.braces.get(start)
        else:
            end = start + 1
            while end < len(parts) and parts[end] != "]":
                end = self.braces.get(end, end) + 1
            if end == len(parts):
                end = None
        if end is None:
            return None
        self.index = end + 1
        return "".join(parts[start + 1:end])

    def optional(self, problems: list[str], after: str) -> str:
        start = self.index
        while start < len(self.parts) and self.parts[start].isspace():
            start += 1
        if start == len(self.parts) or self.parts[start] != "[":
            return ""
        value = self.argument("[")
        if value is None:
            problems.append(f"{after}: unclosed optional argument")
            return ""
        return value.strip()


def parse(text: str) -> tuple[list[Entry], list[str]]:
    """Collect statements, proof bodies, and diagnostics in source order."""
    tokens = Tokens(text)
    entries: list[Entry] = []
    problems: list[str] = []
    stack = [Frame("", None, None)]
    previous: Entry | None = None
    while tokens.index < len(tokens.parts):
        start = tokens.index
        token = tokens.parts[start]
        tokens.index += 1
        frame = stack[-1]

        if token in (r"\begin", r"\end"):
            name = tokens.argument()
            if name is None or not name.strip():
                problems.append(f"{token}: missing environment name")
                continue
            name = name.strip()
            if token == r"\end":
                if len(stack) == 1 or frame.name != name:
                    expected = f"; expected \\end{{{frame.name}}}" if frame.name else ""
                    problems.append(f"unexpected \\end{{{name}}}{expected}")
                    continue
                stack.pop()
                if name in KINDS or name == "proof":
                    previous = frame.entry
                    continue
                previous = None
            else:
                if name in KINDS:
                    entry = Entry(name, tokens.optional(problems, rf"\begin{{{name}}}"))
                    entries.append(entry)
                    stack.append(Frame(name, entry, entry.statement))
                    previous = None
                    continue
                if name == "proof":
                    tokens.optional(problems, r"\begin{proof}")
                    if previous is None:
                        problems.append("proof has no preceding statement in this environment")
                    elif previous.proof:
                        previous.proof.append("\n\n")
                    stack.append(Frame(name, previous, previous.proof if previous is not None else None))
                    previous = None
                    continue
                stack.append(Frame(name, frame.entry, frame.body))
                previous = None
        elif frame.entry is not None and token in (r"\label", r"\lean", r"\uses", r"\leanok"):
            entry = frame.entry
            if token == r"\leanok":
                entry.leanok = True
                continue
            if token == r"\lean":
                tokens.optional(problems, token)  # the renderer's escaped display name
            value = tokens.argument()
            if value is None or not value.strip():
                problems.append(f"{token}: expected a nonempty argument")
                continue
            if token == r"\label":
                if entry.label:
                    problems.append(f"{entry.label}: multiple labels for one statement")
                else:
                    entry.label = value.strip()
            else:
                values = [item.strip() for item in value.split(",")]
                if "" in values:
                    problems.append(f"{token}: empty item in argument")
                values = [item for item in values if item]
                if token == r"\lean":
                    entry.lean.extend(values)
                else:
                    for item in values:
                        ref = RENDERED_REF.fullmatch(item)
                        entry.uses.append(ref[1] if ref else item)
            continue
        elif token == "{" and start in tokens.braces:
            # Braced text includes macro definitions and arguments to unknown commands.
            tokens.index = tokens.braces[start] + 1

        if frame.body is not None:
            frame.body.extend(tokens.parts[start:tokens.index])

    problems.extend(f"unclosed \\begin{{{frame.name}}}" for frame in stack[:0:-1])
    return entries, problems


def import_paper(text: str, export: dict) -> tuple[list[Entry], list[str]]:
    entries, problems = parse(text)
    authored_labels = set()
    for entry in entries:
        if entry.label in authored_labels:
            problems.append(f"duplicate label {entry.label!r}")
        if entry.label:
            authored_labels.add(entry.label)
    labels = authored_labels.copy()
    decls = {decl["name"]: decl for decl in export["declarations"]}
    for index, entry in enumerate(entries, 1):
        if not entry.label:
            label = f"import:{index}"
            while label in labels:
                label += "-"
            entry.label = label
            labels.add(label)
        for label in entry.uses:
            if label not in authored_labels:
                problems.append(f"{entry.label}: \\uses refers to missing label {label!r}")
        mark_problems = []
        if entry.leanok and not entry.lean:
            mark_problems.append("no \\lean name")
        for name in entry.lean:
            if name not in decls:
                problems.append(f"{entry.label}: unknown Lean name {name!r}")
                if entry.leanok:
                    mark_problems.append(f"{name} is missing from the export")
            elif entry.leanok:
                axioms = decls[name].get("axioms")
                if not isinstance(axioms, list) or not all(isinstance(axiom, str) for axiom in axioms):
                    mark_problems.append(f"{name} has no valid axiom list in the export")
                elif extra := sorted(set(axioms) - LEAN_AXIOMS):
                    mark_problems.append(f"{name} depends on {', '.join(extra)}")
        if mark_problems:
            entry.leanok = False
            problems.extend(f"{entry.label}: \\leanok refused: {why}" for why in mark_problems)
    return entries, problems


def render_fragment(entries: list[Entry]) -> str:
    def literal(value: str | list[str]) -> str:
        return json.dumps(value, ensure_ascii=False).replace("\x7f", r"\u007f")

    tables = []
    for entry in entries:
        fields = {"label": entry.label, "kind": entry.kind, "title": entry.title,
                  "statement": "".join(entry.statement).strip(), "lean": entry.lean, "uses": entry.uses,
                  "proof": "".join(entry.proof).strip()}
        lines = ["[[paper]]", *(f"{key} = {literal(value)}" for key, value in fields.items()),
                 f"leanok = {str(entry.leanok).lower()}"]
        tables.append("\n".join(lines) + "\n")
    tables.extend(f"[[fog]]\nlabel = {literal(entry.label)}\n" for entry in entries if not entry.lean)
    return "\n".join(tables)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paper", type=Path)
    parser.add_argument("--export", required=True, type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    try:
        text = args.paper.read_text(encoding="utf-8")
        export = json.loads(args.export.read_text(encoding="utf-8"))
        entries, problems = import_paper(text, export)
        if problems:
            for problem in problems:
                print(problem, file=sys.stderr)
            return 1
        fragment = render_fragment(entries)
        if args.out:
            args.out.write_text(fragment, encoding="utf-8", newline="\n")  # the same bytes on every OS (no CRLF)
        else:
            sys.stdout.write(fragment)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"import failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    raise SystemExit(main())

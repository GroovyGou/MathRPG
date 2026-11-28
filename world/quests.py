"""Quest cards for a raid (MR-0054; design/game-shell.md §3, §6). Standard library only.

    python3 -I world/quests.py rank/raid-flt.json rank/flt.tsv rank/flt-edges.tsv rank/flt-modules.tsv \
        --dominion flt --src ~/dominions/flt/src [--texts DIR] [--blueprint DIR] --out topology/flt-quests.json

One record per quest of the raid board (MR-0011, `world/raid.py`), format `mathrpg-quests/1`:

* `name`, `module`, `file`, `line_start`/`line_end` of the declaration in the pinned checkout's source (MR-0009). The
  declaration starts at its docstring, attributes or a one-line `set_option … in` / `open … in` prefix, and ends at its
  last code character before the next command;
* `statement_lean`: the exact source text from the declaration keyword to `:=` (included), `statement_sha256` over its
  UTF-8 bytes. Sources are read with CRLF and lone CR turned into LF first, so the hash and every span are the same for
  a CRLF checkout. For an equation-compiled or `where` declaration the statement stops before the first `|` arm or the
  `where`; for an `axiom` it is the whole declaration and there is no proof;
* `proof_lean`: the exact text after `:=` (or from `where` / the first `|`), `proof_has_sorry`; both spans give 1-based
  lines, 0-based columns in code points (as Lean reports them) and UTF-8 byte offsets into the LF text;
* `readable`: the MR-0016 statement and its MR-0018 round-trip mark from a texts folder (`--texts`), or null;
* `blueprint`: the blueprint node whose `\\lean{}` names the declaration (read with MR-0007's `latex_import.parse`),
  or null. Never guessed: only an exact name in `\\lean{}` counts;
* `may_use`: the 20 nearest places of the quest's foundation that are ready (stand on no `sorry` and no extra axiom),
  nearest first, then by rank (highest first), then by name. For orientation only;
* `unlocks`: the impact, the quests that wait on this one, and the next quests above it on the critical path;
* `project`: repository, pinned commit, the file URL at the pin and the issues page, from the dominion's TOML only
  (no issue number is ever guessed). URLs are made for github.com repositories only, otherwise null;
* `upstream_note`.

Nothing is fetched or posted. The output has no time stamps and no local paths, so a rerun on the same inputs gives
the same bytes. The exit code is 1 when a quest's source or declaration could not be found (its record is still
written, with the reason in `problems`).
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import sys
from collections import deque
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FORMAT = "mathrpg-quests/1"
UPSTREAM_NOTE = "This is open work of the FLT project, which coordinates it itself."
MAY_USE = 20


def _module(name: str):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(f"{name}.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


raid = _module("raid")
dominion = _module("dominion")
latex_import = _module("latex_import")
place_texts = _module("place_texts")

# ------------------------------------------------------------------------------------------------- the Lean scanner

DECL_KEYWORDS = frozenset({"theorem", "lemma", "def", "abbrev", "instance", "axiom", "structure", "class",
                           "inductive", "opaque", "example", "irreducible_def", "alias"})
MODIFIERS = frozenset({"private", "protected", "noncomputable", "nonrec", "partial", "unsafe", "scoped", "local"})
# Words that start a command at column 0 (besides the declaration keywords and modifiers, `@[`, `/--`, `/-!`, `#…`).
COMMANDS = frozenset({"namespace", "section", "end", "open", "variable", "universe", "set_option", "import", "mutual",
                      "notation", "infix", "infixl", "infixr", "prefix", "postfix", "macro", "macro_rules", "syntax",
                      "elab", "elab_rules", "attribute", "export", "deriving", "initialize", "add_decl_doc",
                      "assert_not_exists", "suppress_compilation", "omit", "include", "unseal", "seal",
                      "compile_inductive", "register_option"})
PREFIX_COMMANDS = frozenset({"set_option", "open", "omit", "include", "variable"})   # `… in` before a declaration
OPEN_BR, CLOSE_BR = "([{⟨⦃", ")]}⟩⦄"
IDENT_CHAR = re.compile(r"[\w'!?.«»₀-₉ₐ-ₜ]")


def normalise(text: str) -> str:
    """CRLF and lone CR to LF: all spans and hashes are taken on this text."""
    return text.replace("\r\n", "\n").replace("\r", "\n")


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


CODE, COMMENT, LITERAL = 0, 1, 2


class Masked:
    """A Lean file's LF text with, per character, its kind (code, comment, string or char literal) and the bracket
    depth before it (code brackets only), and the offsets where block comments open."""

    def __init__(self, text: str):
        self.text = text
        n = len(text)
        kind = [CODE] * n
        depth = [0] * n
        blocks: set[int] = set()
        d = 0
        i = 0
        while i < n:
            c = text[i]
            j = None
            k_ = COMMENT
            if text.startswith("--", i):
                j = text.find("\n", i)
                j = n if j < 0 else j
            elif text.startswith("/-", i):
                blocks.add(i)
                j = _block_end(text, i)
            elif c == '"':
                j = i + 1
                while j < n and text[j] != '"':
                    j += 2 if text[j] == "\\" else 1
                j, k_ = min(j + 1, n), LITERAL
            elif c == "'" and (i == 0 or not IDENT_CHAR.match(text[i - 1])):
                # a character literal 'a' or '\n' (a prime after an identifier is part of the name)
                if i + 2 < n and text[i + 1] != "\\" and text[i + 2] == "'":
                    j, k_ = i + 3, LITERAL
                elif i + 1 < n and text[i + 1] == "\\":
                    close = text.find("'", i + 2)
                    if 0 < close - i <= 10:
                        j, k_ = close + 1, LITERAL
            if j is not None:
                for k in range(i, j):
                    kind[k] = k_
                    depth[k] = d
                i = j
                continue
            depth[i] = d
            if c in OPEN_BR:
                d += 1
            elif c in CLOSE_BR:
                d = max(d - 1, 0)
            i += 1
        self.kind, self.depth, self.blocks = kind, depth, blocks

    def code(self, i: int) -> bool:
        return self.kind[i] == CODE

    def skip(self, i: int) -> int:
        """The next character from i that is neither white space nor a comment."""
        t, n = self.text, len(self.text)
        while i < n and (t[i].isspace() or self.kind[i] == COMMENT):
            i += 1
        return i

    def back(self, i: int, floor: int) -> int:
        """Moving back from i: the end of the last character that is neither white space nor a comment."""
        t = self.text
        while i > floor and (t[i - 1].isspace() or self.kind[i - 1] == COMMENT):
            i -= 1
        return i

    def code_only(self, a: int, b: int) -> str:
        return "".join(c if self.kind[i] == CODE else " " for i, c in enumerate(self.text[a:b], a))


def _word(text: str, i: int) -> str:
    m = re.match(r"[A-Za-z_#][\w!?]*", text[i:i + 40])
    return m.group(0) if m else ""


def command_starts(m: Masked) -> list[int]:
    """Offsets of every command start at column 0: a docstring or module doc that opens there, or, in code at bracket
    depth 0, an attribute, a declaration keyword, a modifier, a command word or a `#command`."""
    text = m.text
    starts = []
    pos = 0
    for line in text.split("\n"):
        i = pos
        pos += len(line) + 1
        if not line:
            continue
        if line.startswith(("/--", "/-!")):
            if i in m.blocks:
                starts.append(i)
            continue
        if not m.code(i) or m.depth[i] != 0:
            continue
        w = _word(text, i)
        if line.startswith("@[") or w in DECL_KEYWORDS or w in MODIFIERS or w in COMMANDS or \
                (w.startswith("#") and len(w) > 1):
            starts.append(i)
    return starts


def _block_end(text: str, i: int) -> int:
    """End offset of the (nested) block comment starting at i."""
    level, j, n = 0, i, len(text)
    while j < n:
        if text.startswith("/-", j):
            level += 1
            j += 2
        elif text.startswith("-/", j):
            level -= 1
            j += 2
            if level == 0:
                return j
        else:
            j += 1
    return n


class Decl:
    __slots__ = ("name", "keyword", "start", "kw", "stmt_end", "proof_start", "end")

    def __init__(self, **kw):
        for k, v in kw.items():
            setattr(self, k, v)


NAME_RE = re.compile(r"(?:«[^»]*»|[^\s:({\[⦃⟨,|.«]+)(?:\.(?:«[^»]*»|[^\s:({\[⦃⟨,|.«]+))*")


def _close(m: Masked, i: int, closer: str) -> int:
    """The offset just after the bracket that closes the one at i."""
    t, n, d0 = m.text, len(m.text), m.depth[i]
    j = i + 1
    while j < n and not (t[j] == closer and m.code(j) and m.depth[j] == d0 + 1):
        j += 1
    return j + 1


def _parse_header(m: Masked, i: int) -> tuple[str, int, int, str] | None:
    """From a command start: (keyword, keyword offset, offset after the name, name) for a declaration."""
    text, n = m.text, len(m.text)
    while True:
        i = m.skip(i)
        if i >= n or text.startswith("/-!", i):           # a module doc is a command of its own
            return None
        if text.startswith("/--", i):
            i = _block_end(text, i)
            continue
        if text.startswith("@[", i):
            i = _close(m, i + 1, "]")
            continue
        w = _word(text, i)
        if w in MODIFIERS:
            i += len(w)
            continue
        if w not in DECL_KEYWORDS:
            return None
        kw = i
        i = m.skip(i + len(w))
        if w == "instance" and text.startswith("(", i):        # instance (priority := …) name
            i = m.skip(_close(m, i, ")"))
        found = NAME_RE.match(text, i) if w != "example" else None
        name = found.group(0) if found else ""
        return w, kw, i + len(name), name


def scan(text: str, m: Masked | None = None) -> list[Decl]:
    """Every named declaration of a Lean file (LF text), with its full name from `namespace` / `end`."""
    m = m or Masked(text)
    starts = command_starts(m)
    n = len(text)
    decls: list[Decl] = []
    scopes: list[tuple[str, str]] = []                 # ("namespace", "A.B") or ("section", name)
    pending_prefix: int | None = None
    k = 0
    while k < len(starts):
        s = starts[k]
        w = _word(text, s)
        line_end = text.find("\n", s)
        line_end = n if line_end < 0 else line_end
        line = text[s:line_end]
        if text.startswith("/-!", s):                     # a module doc: a command of its own
            pending_prefix = None
            k += 1
            continue
        if w == "namespace":
            scopes.append(("namespace", line.split()[1] if len(line.split()) > 1 else ""))
            pending_prefix = None
            k += 1
            continue
        if w == "section" or (w == "noncomputable" and re.match(r"noncomputable\s+section\b", line)):
            parts = line.split()
            scopes.append(("section", parts[-1] if parts[-1] != "section" else ""))
            pending_prefix = None
            k += 1
            continue
        if w == "end":
            if scopes:
                scopes.pop()
            pending_prefix = None
            k += 1
            continue
        if w in PREFIX_COMMANDS and re.search(r"\sin\s*$", m.code_only(s, line_end)):
            pending_prefix = s if pending_prefix is None else pending_prefix
            k += 1
            continue
        head = _parse_header(m, s)
        if head is None:
            pending_prefix = None
            k += 1
            continue
        keyword, kw, after_name, ident = head
        # absorb the command starts that lie inside the header (an attribute line before the keyword line, …)
        k += 1
        while k < len(starts) and starts[k] <= kw:
            k += 1
        end = m.back(starts[k] if k < len(starts) else n, kw)
        stmt_end, proof_start = _statement_end(m, after_name, end, keyword)
        start = pending_prefix if pending_prefix is not None else s
        pending_prefix = None
        if not ident:
            continue
        if ident.startswith("_root_."):
            full = ident[len("_root_."):]
        else:
            ns = [v for t, v in scopes if t == "namespace" and v]
            full = ".".join(ns + [ident])
        decls.append(Decl(name=full.replace("«", "").replace("»", ""), keyword=keyword, start=start, kw=kw,
                          stmt_end=stmt_end, proof_start=proof_start, end=end))
    return decls


def _statement_end(m: Masked, i: int, end: int, keyword: str) -> tuple[int, int | None]:
    """(end of the statement, start of the proof) for the declaration body between i and end: just after the first
    `:=` at bracket depth 0, or before a first `|` arm or a `where`; an axiom (or a body with none of them) is all
    statement."""
    text = m.text
    if keyword == "axiom":
        return end, None
    j = i
    line_start = False
    while j < end:
        c = text[j]
        if c == "\n":
            line_start = True
        elif m.code(j) and m.depth[j] == 0:
            if text.startswith(":=", j):
                p = j + 2
                while p < end and text[p].isspace():
                    p += 1
                return j + 2, (p if p < end else None)
            if line_start and c == "|":
                return m.back(j, i), j
            if c == "w" and text.startswith("where", j) and not IDENT_CHAR.match(text[j - 1]) and \
                    (j + 5 >= len(text) or not IDENT_CHAR.match(text[j + 5])):
                return m.back(j, i), j
        if not c.isspace() and m.kind[j] != COMMENT:
            line_start = False
        j += 1
    return end, None


def span(text: str, a: int, b: int) -> dict:
    """1-based lines, 0-based code-point columns, UTF-8 byte offsets; b is exclusive."""
    la = text.count("\n", 0, a) + 1
    lb = text.count("\n", 0, b) + 1
    ca = a - (text.rfind("\n", 0, a) + 1)
    cb = b - (text.rfind("\n", 0, b) + 1)
    return {"line_start": la, "col_start": ca, "line_end": lb, "col_end": cb,
            "byte_start": len(text[:a].encode("utf-8")), "byte_end": len(text[:b].encode("utf-8"))}


def find_declaration(text: str, name: str) -> dict | None:
    """The card's source fields for `name` in an LF-normalised Lean file, or None."""
    m = Masked(text)
    for d in scan(text, m):
        if d.name != name:
            continue
        stmt = text[d.kw:d.stmt_end]
        rec = {"keyword": d.keyword,
               "line_start": text.count("\n", 0, d.start) + 1,
               "line_end": text.count("\n", 0, d.end) + 1,
               "statement_lean": stmt, "statement_sha256": sha256(stmt), "statement_span": span(text, d.kw, d.stmt_end),
               "proof_lean": None, "proof_span": None, "proof_has_sorry": False}
        if d.proof_start is not None:
            proof = text[d.proof_start:d.end]
            rec.update(proof_lean=proof, proof_span=span(text, d.proof_start, d.end),
                       proof_has_sorry=re.search(r"(?<![\w'.])sorry(?![\w'])",
                                                 m.code_only(d.proof_start, d.end)) is not None)
        return rec
    return None


# ----------------------------------------------------------------------------------------------------- the sources

def checkout_head(src: Path) -> str | None:
    """The commit checked out in src, read from .git without running git; None when it cannot be read."""
    git = src / ".git"
    if not git.is_dir():
        return None
    try:
        head = (git / "HEAD").read_text(encoding="utf-8").strip()
    except OSError:
        return None
    if re.fullmatch(r"[0-9a-f]{40}", head):
        return head
    m = re.fullmatch(r"ref: (refs/[\w./-]+)", head)
    if not m or ".." in m.group(1):
        return None
    ref = git / m.group(1)
    if ref.is_file():
        sha = ref.read_text(encoding="utf-8").strip()
        return sha if re.fullmatch(r"[0-9a-f]{40}", sha) else None
    packed = git / "packed-refs"
    if packed.is_file():
        for line in packed.read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if len(parts) == 2 and parts[1] == m.group(1) and re.fullmatch(r"[0-9a-f]{40}", parts[0]):
                return parts[0]
    return None


def blueprint_index(folder: Path | None) -> dict[str, list[dict]]:
    """Lean name -> the blueprint nodes naming it in `\\lean{}`, in file order (files sorted by path)."""
    index: dict[str, list[dict]] = {}
    if folder is None or not folder.is_dir():
        return index
    for f in sorted(folder.rglob("*.tex"), key=lambda p: p.relative_to(folder).as_posix()):
        entries, _ = latex_import.parse(normalise(f.read_text(encoding="utf-8")))
        for e in entries:
            node = {"label": e.label or None, "kind": e.kind, "title": e.title or None,
                    "latex": "".join(e.statement).strip(), "proof_latex": "".join(e.proof).strip() or None,
                    "uses": list(e.uses), "leanok": e.leanok, "file": f.relative_to(folder).as_posix()}
            for name in e.lean:
                index.setdefault(name, []).append(node)
    return index


def blueprint_for(index: dict[str, list[dict]], name: str) -> dict | None:
    nodes = index.get(name)
    if not nodes:
        return None
    card = dict(nodes[0])
    card["also"] = [n["label"] for n in nodes[1:]]
    return card


def readable_for(texts: Path | None, name: str) -> dict | None:
    """MR-0016's statement and MR-0018's mark for `name`, shown by place_texts.CARD_RULE; None without data."""
    if texts is None:
        return None
    shard = texts / f"{place_texts.shard_of(name)}.json"
    if not shard.is_file():
        return None
    entry = json.loads(shard.read_text(encoding="utf-8")).get(name)
    if not entry or not entry.get("statement"):
        return None
    rt = entry.get("roundTrip")
    if not rt:
        return {"statement": entry["statement"], "round_trip": None, "label": "not checked", "shows": "statement"}
    rule_key = rt.get("outcome")
    if rule_key == "ok" and str(rt.get("check", "")).endswith("+analyze") and entry.get("statementAnalyzed"):
        rule_key = "ok_analyze"
    rule = place_texts.CARD_RULE.get(rule_key)
    if rule is None:
        return {"statement": entry["statement"], "round_trip": rt.get("outcome"), "label": "not checked",
                "shows": "statement"}
    shows = rule["show"]
    label = rule["label"]
    if not entry.get(shows):
        shows, label = "statement", label + "; " + place_texts.CARD_RULE["explicit_too_long"]["label"]
    return {"statement": entry[shows], "round_trip": rt.get("outcome"), "label": label, "shows": shows}


def project_links(dom: dict, file: str | None, lines: tuple[int, int] | None) -> dict:
    """Repository, pin, file URL at the pin and the issues page, from the dominion's TOML only."""
    repo = dom["repository"].rstrip("/")
    if repo.endswith(".git"):
        repo = repo[:-4]
    github = re.fullmatch(r"https://github\.com/[A-Za-z0-9._-]+/[A-Za-z0-9._-]+", repo) is not None
    file_url = None
    if github and file:
        file_url = f"{repo}/blob/{dom['commit']}/{file}" + (f"#L{lines[0]}-L{lines[1]}" if lines else "")
    return {"repository": repo, "commit": dom["commit"], "file_url": file_url,
            "issues_url": f"{repo}/issues" if github else None}


# ----------------------------------------------------------------------------------------------------- the graph

def ready_mask(down: list[list[int]], flags: list[str]) -> list[bool]:
    """Place i is ready when neither it nor anything below it is flagged."""
    up: list[list[int]] = [[] for _ in down]
    for p, qs in enumerate(down):
        for q in qs:
            up[q].append(p)
    tainted = [False] * len(down)
    queue = deque(i for i, f in enumerate(flags) if f)
    for i in queue:
        tainted[i] = True
    while queue:
        u = queue.popleft()
        for v in up[u]:
            if not tainted[v]:
                tainted[v] = True
                queue.append(v)
    return [not t for t in tainted]


NOT_USABLE = frozenset({"sorryAx"})


def may_use(q: int, names, down, ranks, modules, ready: list[bool], limit: int = MAY_USE) -> list[dict]:
    """The nearest ready places in q's foundation: by distance, then rank (highest first), then name."""
    dist = {q: 0}
    queue = deque([q])
    while queue:
        u = queue.popleft()
        for v in down[u]:
            if v not in dist:
                dist[v] = dist[u] + 1
                queue.append(v)
    # `sorryAx` is in the foundation only because the current proof is `sorry`; it is never something to use.
    cand = [v for v in dist if v != q and ready[v] and names[v] not in NOT_USABLE]
    cand.sort(key=lambda v: (dist[v], -ranks[v], names[v]))
    return [{"name": names[v], "module": modules[v], "rank": ranks[v], "distance": dist[v]} for v in cand[:limit]]


# ------------------------------------------------------------------------------------------------------- the cards

def module_file(module: str) -> str:
    return module.replace(".", "/") + ".lean"


def cards(board: dict, graph: tuple, dom: dict, src: Path, texts: Path | None = None,
          blueprint: Path | None = None) -> tuple[dict, list[str]]:
    """The `mathrpg-quests/1` document and the problems found."""
    names, down, ranks, modules, flags, index = graph
    ready = ready_mask(down, flags)
    bp = blueprint_index(blueprint if blueprint is not None else src / "blueprint" / "src")
    path = [c["name"] for c in board.get("critical_path", [])]
    problems: list[str] = []
    head = checkout_head(src)
    if head is not None and not head.startswith(dom["commit"]):
        raise ValueError(f"the checkout is at {head}, not at the pin {dom['commit']}")
    cache: dict[str, str | None] = {}
    out = []
    for row in board["quests"]:
        name = row["name"]
        rec: dict = {"name": name, "module": row.get("module") or None, "kind": row.get("kind", ""),
                     "rank": row.get("rank"), "ready": row.get("ready"), "needs": row.get("needs", [])}
        file = module_file(row["module"]) if row.get("module") else None
        src_fields = None
        if file is None:
            problems.append(f"{name}: no module in the raid data")
        else:
            if file not in cache:
                p = src / file
                cache[file] = normalise(p.read_text(encoding="utf-8")) if p.is_file() else None
            if cache[file] is None:
                problems.append(f"{name}: {file} is not in the checkout")
            else:
                src_fields = find_declaration(cache[file], name)
                if src_fields is None:
                    problems.append(f"{name}: no declaration of this name in {file}")
        rec["file"] = file
        rec["line_start"] = src_fields["line_start"] if src_fields else None
        rec["line_end"] = src_fields["line_end"] if src_fields else None
        rec["keyword"] = src_fields["keyword"] if src_fields else None
        for k in ("statement_lean", "statement_sha256", "statement_span", "proof_lean", "proof_span",
                  "proof_has_sorry"):
            rec[k] = src_fields[k] if src_fields else None
        rec["readable"] = readable_for(texts, name)
        rec["blueprint"] = blueprint_for(bp, name)
        i = index.get(name)
        rec["may_use"] = may_use(i, names, down, ranks, modules, ready) if i is not None else []
        if i is None:
            problems.append(f"{name}: not in the graph, may_use is empty")
        pos = path.index(name) if name in path else None
        rec["unlocks"] = {
            "impact": row.get("impact"),
            "waiting_quests": sorted(r["name"] for r in board["quests"] if name in r.get("needs", [])),
            "critical_path_position": pos,
            "next_on_critical_path": list(reversed(path[:pos])) if pos is not None else [],
        }
        lines = (rec["line_start"], rec["line_end"]) if src_fields else None
        rec["project"] = project_links(dom, file if src_fields or file else None, lines)
        rec["upstream_note"] = UPSTREAM_NOTE
        out.append(rec)
    doc = {"format": FORMAT, "world": dom["name"], "target": board.get("target"),
           "pin": {"repository": project_links(dom, None, None)["repository"], "commit": dom["commit"],
                   "toolchain": dom["toolchain"], "checkout_head": head, "pin_checked": head is not None},
           "upstream_note": UPSTREAM_NOTE, "may_use_limit": MAY_USE, "quests": out}
    return doc, problems


def dumps(doc: dict) -> str:
    return json.dumps(doc, indent=1, ensure_ascii=False) + "\n"


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("raid", type=Path, help="the raid board JSON (world/raid.py --json)")
    ap.add_argument("ranks", help="target.tsv: name, rank (#math_rank)")
    ap.add_argument("edges", help="edges.tsv (#place_edges)")
    ap.add_argument("modules", help="modules.tsv: name, module, flags (#place_modules)")
    ap.add_argument("--dominion", required=True, help="dominion name (dominions/<name>.toml)")
    ap.add_argument("--dominions", type=Path, default=dominion.DOMINIONS, help=argparse.SUPPRESS)
    ap.add_argument("--third-party", type=Path, default=dominion.THIRD_PARTY, help=argparse.SUPPRESS)
    ap.add_argument("--src", type=Path, required=True, help="the dominion's checkout at the pin")
    ap.add_argument("--texts", type=Path, help="MR-0016 shards with MR-0018 marks for the dominion (optional)")
    ap.add_argument("--blueprint", type=Path, help="blueprint .tex folder (default: <src>/blueprint/src)")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    dom = dominion.load(a.dominion, a.dominions, a.third_party)
    board = json.loads(a.raid.read_text(encoding="utf-8"))
    graph = raid.load(a.ranks, a.edges, a.modules)
    try:
        doc, problems = cards(board, graph, dom, a.src, a.texts, a.blueprint)
    except ValueError as e:
        print(e, file=sys.stderr)
        return 1
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(dumps(doc), encoding="utf-8", newline="\n")
    q = doc["quests"]
    print(f"{len(q)} quest cards for {doc['target']} at {dom['commit']}: "
          f"{sum(1 for r in q if r['statement_lean'])} with source, {sum(1 for r in q if r['blueprint'])} with "
          f"blueprint, {sum(1 for r in q if r['readable'])} with readable text; wrote {a.out}")
    for p in problems:
        print("problem:", p, file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

"""MathRPG MR-0034: Mathlib provenance, layer B ("what a source says, with the source"), offline.

For every place of MathRank.lean (the lines of rank/mathlib-ranges.tsv, written by MathRanges.lean) this records
what the Mathlib checkout in .lake/packages/mathlib says about it, and nothing else:

  file, lines    the source file and the declaration's start and end line (Lean's declaration ranges);
  written        the name as it is written after the declaration keyword on the range's name line (it must be a
                 dot-suffix of the place's full name; otherwise the place was generated, e.g. by `to_additive`,
                 and has no `introduced`);
  introduced     the first commit, oldest first, in which that written name is added as a declaration
                 (`theorem|lemma|def|… <written>`) in the history of the file, following renames, at the pinned
                 commit; with the commit's author and its `Co-authored-by` names exactly as written (names only,
                 never the e-mail addresses), and `port: true` when that commit is a Lean 3 port of the file: it adds
                 the file's "ported from Lean 3 source module" header, or its subject says it ports;
  header_authors the file's `Authors:` line(s) at the pinned commit, split at commas and " and ", as written;
  cites          the keys cited in the file's `## References` section(s), each with the DOI and arXiv id of its
                 docs/references.bib entry when present; a key with no entry is `missing: true`, never guessed.

Names are copied, never normalised or merged. Historical attribution ("who discovered it") is not part of this.

Method (measured, see the run's `meta`): one streaming pass over
  git log --reverse -p -U0 -M --format=… <rev> -- Mathlib/
Every file's lineage is followed through the renames git detects in each commit (the same detection `--follow` uses);
only added lines are read. One `git log --follow` per declaration would be 290,000 history walks.

  python3 -I world/provenance.py build [--ranges rank/mathlib-ranges.tsv] [--repo .lake/packages/mathlib]
                                       [--rev HEAD] [--out rank/provenance-mathlib.json]
  python3 -I world/provenance.py show [--out …] NAME…       (the assembled per-place records)

The output keeps shared data once: `commits` (by hash) and `files` (by path); `record(doc, name)` assembles one
place's full record.
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

KEYWORDS = ("theorem", "lemma", "def", "abbrev", "instance", "structure", "class", "inductive", "opaque", "axiom",
            "alias", "irreducible_def", "noncomputable def", "class inductive", "coinductive")
# keyword, then the name: everything up to a space or a binder/type opener
DECL = re.compile(r"(?:^|[\s)\]])(?:theorem|lemma|def|abbrev|instance|structure|class|inductive|opaque|axiom|alias|"
                  r"irreducible_def|coinductive)\s+(«[^»]*»|[^\s:({\[⦃,]+)")
PORT_HEADER = "ported from Lean 3 source module"
PORT_SUBJECT = re.compile(r"^\s*(?:feat|chore|port)[^:]*:\s*(?:mathlib3?\s*)?(?:port|mathport)\b", re.I)
COAUTHOR = re.compile(r"^\s*Co-authored-by:\s*(.*?)\s*(?:<[^>]*>)?\s*$", re.I | re.M)


def _ident_ok(written: str, full: str) -> bool:
    w = written[len("_root_."):] if written.startswith("_root_.") else written
    w = w.replace("«", "").replace("»", "")
    f = full.replace("«", "").replace("»", "")
    return f == w or f.endswith("." + w)


def written_name(line: str, full: str) -> str | None:
    """The name written after a declaration keyword on `line`, if it names `full`."""
    for m in DECL.finditer(line):
        if _ident_ok(m.group(1), full):
            return m.group(1)
    return None


# ---------------------------------------------------------------- headers, references, bib

def header_authors(text: str) -> tuple[str | None, list[str]]:
    """The `Authors:` text of the file's header comment (continuation lines joined) and its names, split as written."""
    end = text.find("-/")
    head = text[:end] if end >= 0 else text[:4000]
    m = re.search(r"^\s*Authors?\s*:\s*(.*)$", head, re.M)
    if not m:
        return None, []
    parts = [m.group(1).strip()]
    for line in head[m.end():].splitlines()[1:]:
        if not line.strip() or re.match(r"^\s*\w[\w ]*:", line):
            break
        parts.append(line.strip())
    raw = " ".join(p for p in parts if p)
    names = [n.strip() for n in re.split(r",|\s+and\s+", raw.rstrip(".")) if n.strip()]
    return raw, names


def reference_keys(text: str) -> list[str]:
    """Bib keys cited in the `## References` sections: `[text][key]` and a bare `[key]`, in order, without repeats."""
    keys: list[str] = []
    for m in re.finditer(r"^[ \t]*#+[ \t]*References?\b.*$", text, re.M | re.I):
        rest = text[m.end():]
        stop = re.search(r"^[ \t]*#|-/", rest, re.M)
        sec = rest[:stop.start()] if stop else rest
        for km in re.finditer(r"(\]?)\[([^\[\]\n]+)\](?!\()(?!\[)", sec):
            prev, k = km.group(1), km.group(2).strip()
            if not prev and (" " in k or "," in k):
                continue  # the text of a link, not a key
            if not re.fullmatch(r"[^\s,]+", k):
                continue
            if k not in keys:
                keys.append(k)
    return keys


def parse_bib(text: str) -> dict[str, dict[str, str]]:
    """Entries of a .bib file: key → {field (lower case): value as written, braces and quotes removed}."""
    out: dict[str, dict[str, str]] = {}
    i = 0
    while True:
        m = re.compile(r"@(\w+)\s*\{\s*([^,\s]+)\s*,").search(text, i)
        if not m:
            break
        depth, j = 1, m.end()
        while j < len(text) and depth:
            depth += {"{": 1, "}": -1}.get(text[j], 0)
            j += 1
        body = text[m.end():j - 1]
        fields: dict[str, str] = {}
        k = 0
        fm = re.compile(r"\s*,?\s*(\w[\w-]*)\s*=\s*")
        while True:
            f = fm.match(body, k)
            if not f:
                break
            k = f.end()
            if k < len(body) and body[k] == "{":
                d, s = 1, k + 1
                k += 1
                while k < len(body) and d:
                    d += {"{": 1, "}": -1}.get(body[k], 0)
                    k += 1
                val = body[s:k - 1]
            elif k < len(body) and body[k] == '"':
                e = body.find('"', k + 1)
                val, k = body[k + 1:e], e + 1
            else:
                e = re.compile(r"[,\n]").search(body, k)
                val, k = body[k:e.start() if e else len(body)].strip(), (e.start() if e else len(body))
            fields[f.group(1).lower()] = " ".join(val.split())
        out[m.group(2)] = fields
        i = j
    return out


ARXIV_URL = re.compile(r"arxiv\.org/(?:abs|pdf)/([A-Za-z.-]*/?\d{4}\.?\d{3,5}(?:v\d+)?)", re.I)
ARXIV_TXT = re.compile(r"arXiv\s*:\s*([A-Za-z.-]*/?\d{4}\.?\d{3,5}(?:v\d+)?)", re.I)
# arXiv's own DOI prefix, 10.48550/arXiv.<id>
ARXIV_DOI = re.compile(r"10\.48550/arXiv\.([A-Za-z.-]*/?\d{4}\.?\d{3,5}(?:v\d+)?)", re.I)


def cite(key: str, bib: dict[str, dict[str, str]]) -> dict:
    e = bib.get(key)
    if e is None:
        return {"key": key, "missing": True}
    rec: dict = {"key": key}
    if e.get("doi"):
        rec["doi"] = e["doi"]
    arx = None
    if e.get("eprint") and ("arxiv" in (e.get("archiveprefix", "") + e.get("eprinttype", "")).lower()
                            or re.fullmatch(r"\d{4}\.\d{4,5}(v\d+)?", e["eprint"])):
        arx = (e["eprint"], "eprint")
    else:
        for f in ("arxiv", "url", "note", "journal", "howpublished", "eprint", "number", "doi"):
            v = e.get(f, "")
            m = ARXIV_URL.search(v) or ARXIV_TXT.search(v) or ARXIV_DOI.search(v)
            if m:
                arx = (m.group(1), f)
                break
    if arx:
        rec["arxiv"], rec["arxiv_from"] = arx
    return rec


# ---------------------------------------------------------------- the git pass

def _git(repo: Path, *a: str) -> str:
    return subprocess.run(["git", "-c", "gc.auto=0", *a], cwd=repo, capture_output=True, text=True,
                          check=True).stdout


def git_pass(repo: Path, rev: str, wanted: set[str], pathspec: str = "Mathlib/", log=print):
    """One streaming pass, oldest commit first. Returns (commits, first, lineage_of_path, stats):
    commits: list of {hash, author, date, subject, coauthors, port_subject}
    first: {(lineage, written name): (commit index, port header added to that file in that commit)}
    lineage_of_path: the lineage of every path that exists at `rev`."""
    cmd = ["git", "-c", "gc.auto=0", "-c", "diff.renameLimit=0", "log", "--reverse", "-p", "-U0", "-M",
           "--no-color", "--no-ext-diff", "--format=%x01%H%x02%an%x02%aI%x02%s%x02%B%x03", rev, "--", pathspec]
    p = subprocess.Popen(cmd, cwd=repo, stdout=subprocess.PIPE)
    commits: list[dict] = []
    first: dict[tuple[int, str], tuple[int, bool]] = {}
    lineage: dict[str, int] = {}
    nlin = 0
    cur_lid: int | None = None
    cur_port_header = False
    pending: list[tuple[int, str]] = []  # (lineage, name) added in the current file diff
    meta_buf: list[str] | None = None
    src = ""  # path on the a/ side of the current diff
    t0 = time.time()
    nbytes = 0

    def flush_file():
        nonlocal pending
        for key in pending:
            if key not in first:
                first[key] = (len(commits) - 1, cur_port_header)
        pending = []

    for raw in p.stdout:
        nbytes += len(raw)
        line = raw.decode("utf-8", "replace")
        if meta_buf is not None:
            meta_buf.append(line)
            if "\x03" in line:
                h, an, ad, s, body = "".join(meta_buf).split("\x03")[0].split("\x02", 4)
                commits.append({"hash": h, "author": an, "date": ad, "subject": s,
                                "coauthors": [c for c in COAUTHOR.findall(body) if c],
                                "port_subject": bool(PORT_SUBJECT.search(s))})
                meta_buf = None
                if len(commits) % 2000 == 0:
                    log(f"  {len(commits)} commits, {nbytes / 1e6:.0f} MB, {time.time() - t0:.0f} s")
            continue
        if line.startswith("\x01"):
            flush_file()
            cur_lid = None
            meta_buf = [line[1:]]
            if "\x03" in line:
                h, an, ad, s, body = line[1:].split("\x03")[0].split("\x02", 4)
                commits.append({"hash": h, "author": an, "date": ad, "subject": s,
                                "coauthors": [c for c in COAUTHOR.findall(body) if c],
                                "port_subject": bool(PORT_SUBJECT.search(s))})
                meta_buf = None
            continue
        if line.startswith("diff --git "):
            flush_file()
            cur_lid, cur_port_header, src = None, False, ""
            m = re.match(r"diff --git a/(.*) b/(.*)$", line.rstrip("\n"))
            if m:
                src = m.group(1)
            continue
        if line.startswith("rename from "):
            src = line[len("rename from "):].rstrip("\n")
            continue
        if line.startswith("rename to "):
            dst = line[len("rename to "):].rstrip("\n")
            lid = lineage.pop(src, None)
            if lid is None:
                nlin += 1
                lid = nlin
            lineage[dst] = lid
            cur_lid = lid
            continue
        if line.startswith("deleted file mode"):
            lineage.pop(src, None)
            cur_lid = -1
            continue
        if line.startswith("+++ "):
            path = line[4:].rstrip("\n")
            if path == "/dev/null":
                cur_lid = -1
                continue
            path = path[2:] if path.startswith("b/") else path
            if path not in lineage:
                nlin += 1
                lineage[path] = nlin
            cur_lid = lineage[path]
            continue
        if line.startswith("+") and cur_lid is not None and cur_lid >= 0:
            text = line[1:]
            if PORT_HEADER in text:
                cur_port_header = True
            for m in DECL.finditer(text):
                w = m.group(1)
                if w in wanted:
                    key = (cur_lid, w)
                    if key not in first:
                        pending.append(key)
    flush_file()
    p.stdout.close()
    rc = p.wait()
    if rc != 0:
        raise RuntimeError(f"git log exited {rc}")
    stats = {"commits": len(commits), "bytes_read": nbytes, "seconds": round(time.time() - t0, 1),
             "lineages": nlin, "command": " ".join(cmd)}
    return commits, first, lineage, stats


# ---------------------------------------------------------------- build

def read_ranges(path: Path):
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line:
            continue
        name, module, s, e, sel = (line.split("\t") + ["", "", "", ""])[:5]
        yield name, module, (int(s) if s else None), (int(e) if e else None), (int(sel) if sel else None)


def build(ranges: Path, repo: Path, rev: str = "HEAD", pathspec: str = "Mathlib/", log=print) -> dict:
    pinned = _git(repo, "rev-parse", rev).strip()
    bib_path = repo / "docs" / "references.bib"
    bib = parse_bib(bib_path.read_text(encoding="utf-8")) if bib_path.exists() else {}
    files: dict[str, dict] = {}
    texts: dict[str, list[str] | None] = {}
    places: dict[str, dict] = {}
    wanted: set[str] = set()
    for name, module, s, e, sel in read_ranges(ranges):
        rec: dict = {"module": module or None}
        top = pathspec.rstrip("/")
        if not module or not module.startswith(top + "."):
            rec["file"] = None
            rec["introduced"] = None
            rec["reason"] = f"not in {top}"
            places[name] = rec
            continue
        f = module.replace(".", "/") + ".lean"
        rec["file"] = f
        rec["lines"] = [s, e] if s is not None else None
        if f not in texts:
            fp = repo / f
            t = fp.read_text(encoding="utf-8") if fp.exists() else None
            texts[f] = t.splitlines() if t is not None else None
            if t is not None:
                raw, names = header_authors(t)
                files[f] = {"header_authors": names, "header_authors_raw": raw,
                            "cites": [cite(k, bib) for k in reference_keys(t)]}
            else:
                files[f] = {"header_authors": [], "header_authors_raw": None, "cites": [], "missing_file": True}
        lines = texts[f]
        w = None
        if lines is not None and sel is not None and 0 < sel <= len(lines):
            w = written_name(lines[sel - 1], name)
        if w is None:
            rec["introduced"] = None
            rec["reason"] = "no range" if sel is None else "name not written at its declaration (generated)"
        else:
            rec["written"] = w
            wanted.add(w)
        places[name] = rec
    # the same written name for two places in one file: their first appearances cannot be told apart by name
    seen: dict[tuple[str, str], int] = {}
    for rec in places.values():
        if rec.get("written"):
            k = (rec["file"], rec["written"])
            seen[k] = seen.get(k, 0) + 1
    log(f"{len(places)} places, {len(files)} files, {len(wanted)} written names; git pass over {pathspec} at {pinned}")
    commits, first, lineage, stats = git_pass(repo, pinned, wanted, pathspec, log)
    used: dict[str, dict] = {}
    for name, rec in places.items():
        w = rec.get("written")
        if not w:
            continue
        if seen[(rec["file"], w)] > 1:
            rec["ambiguous"] = True
        lid = lineage.get(rec["file"])
        hit = first.get((lid, w)) if lid is not None else None
        if hit is None:
            rec["introduced"] = None
            rec["reason"] = "not found as a declaration in the file's history"
            continue
        ci, port_header = hit
        c = commits[ci]
        port = port_header or c["port_subject"]
        rec["introduced"] = {"commit": c["hash"], "port": port}
        if port:
            rec["introduced"]["port_signal"] = "header" if port_header else "subject"
        used[c["hash"]] = {k: c[k] for k in ("author", "date", "subject", "coauthors")}
    n_intro = sum(1 for r in places.values() if r.get("introduced"))
    n_port = sum(1 for r in places.values() if r.get("introduced") and r["introduced"]["port"])
    port_commits = {r["introduced"]["commit"] for r in places.values() if r.get("introduced") and r["introduced"]["port"]}
    in_ml = [r for r in places.values() if r.get("file")]
    counts = {
        "places": len(places),
        "in_mathlib": len(in_ml),
        "with_lines": sum(1 for r in in_ml if r.get("lines")),
        "with_introduced": n_intro,
        "introduced_port": n_port,
        "introduced_lean4": n_intro - n_port,
        "port_commits": len(port_commits),
        "ambiguous": sum(1 for r in places.values() if r.get("ambiguous")),
        "with_header_authors": sum(1 for r in in_ml if files[r["file"]]["header_authors"]),
        "with_citations": sum(1 for r in in_ml if files[r["file"]]["cites"]),
        "files": len(files),
        "files_with_citations": sum(1 for v in files.values() if v["cites"]),
        "cited_keys": len({c["key"] for v in files.values() for c in v["cites"]}),
        "missing_keys": sorted({c["key"] for v in files.values() for c in v["cites"] if c.get("missing")}),
        "reasons": {},
    }
    for r in places.values():
        if not r.get("introduced"):
            counts["reasons"][r.get("reason", "")] = counts["reasons"].get(r.get("reason", ""), 0) + 1
    return {"meta": {"repo_rev": pinned, "pathspec": pathspec, "method": "one streaming git log --reverse -p -U0 -M pass",
                     "git": stats, "counts": counts},
            "commits": dict(sorted(used.items())), "files": dict(sorted(files.items())),
            "places": dict(sorted(places.items()))}


def record(doc: dict, name: str) -> dict:
    """One place's full record: its own fields, its file's header authors and citations, its commit's data."""
    p = dict(doc["places"][name])
    p["name"] = name
    if p.get("file"):
        p.update({k: v for k, v in doc["files"][p["file"]].items()})
    if p.get("introduced"):
        p["introduced"] = {**p["introduced"], **doc["commits"][p["introduced"]["commit"]]}
    return p


def main(argv: list[str]) -> int:
    def opt(k, d):
        if k in argv:
            i = argv.index(k)
            v = argv[i + 1]
            del argv[i:i + 2]
            return v
        return d
    out = Path(opt("--out", str(ROOT / "rank" / "provenance-mathlib.json")))
    if argv and argv[0] == "show":
        doc = json.loads(out.read_text(encoding="utf-8"))
        for n in argv[1:]:
            print(json.dumps(record(doc, n), ensure_ascii=False, indent=1))
        return 0
    if not argv or argv[0] != "build":
        print(__doc__)
        return 2
    ranges = Path(opt("--ranges", str(ROOT / "rank" / "mathlib-ranges.tsv")))
    repo = Path(opt("--repo", str(ROOT / ".lake" / "packages" / "mathlib")))
    rev = opt("--rev", "HEAD")
    t0 = time.time()
    doc = build(ranges, repo, rev, log=lambda s: print(s, flush=True))
    doc["meta"]["seconds"] = round(time.time() - t0, 1)
    data = (json.dumps(doc, ensure_ascii=False, sort_keys=False, separators=(",", ":")) + "\n").encode("utf-8")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data)
    print(json.dumps(doc["meta"], ensure_ascii=False, indent=1))
    print(f"wrote {out} ({len(data)} bytes, sha256 {hashlib.sha256(data).hexdigest()})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

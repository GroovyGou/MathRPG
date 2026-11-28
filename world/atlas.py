"""The undergraduate atlas (21.11.2026): Mathlib's own topic list as a graph with real ranks. Standard library only.

    py -3 world/atlas.py            # reads the local Mathlib checkout, writes world/atlas.json and prints a summary

Sources, all inside the pinned Mathlib package (.lake/packages/mathlib):
  docs/undergrad.yaml   the undergraduate curriculum, topic → declaration (or a web link when Mathlib lacks it: fog)
  docs/100.yaml         Freek Wiedijk's 100 theorems, with their status in Lean
  Mathlib/**/*.lean     declarations (to find each topic's files) and imports (to find what stands on what)

A topic T stands on a topic U when a file holding one of T's declarations imports, directly or not, a file holding one
of U's. Topics that stand on each other form one place (a strongly connected component). Rank = the longest chain
of 'stands on' below a place; rank 0 stands on no other topic in the atlas.
Matching declarations to files is by name and namespace, found with a regular expression: good, not perfect.
"""
from __future__ import annotations

import json
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MATHLIB = ROOT / ".lake" / "packages" / "mathlib"

DECL = re.compile(r"^(?:@\[[^\]]*\]\s*)?(?:(?:private|protected|noncomputable|nonrec|partial|unsafe)\s+)*"
                  r"(?:theorem|lemma|def|abbrev|structure|class|inductive|instance|irreducible_def|opaque)\s+([^\s(:{\[]+)")
NAMESPACE = re.compile(r"^namespace\s+(\S+)")
END = re.compile(r"^end\s+(\S+)")
IMPORT = re.compile(r"^(?:public\s+)?import\s+(Mathlib\.\S+)")


def scan_mathlib():
    decl_file, short_files, imports = {}, defaultdict(set), {}
    for path in (MATHLIB / "Mathlib").rglob("*.lean"):
        module = ".".join(path.relative_to(MATHLIB).with_suffix("").parts)
        stack, deps = [], set()
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if m := IMPORT.match(line):
                deps.add(m.group(1))
            elif m := NAMESPACE.match(line):
                stack.append(m.group(1))
            elif (m := END.match(line)) and stack and stack[-1] == m.group(1):
                stack.pop()
            elif m := DECL.match(line):
                name = m.group(1).removeprefix("_root_.")
                full = ".".join(stack + [name]) if stack and not m.group(1).startswith("_root_.") else name
                decl_file.setdefault(full, module)
                short_files[full.rsplit(".", 1)[-1]].add(module)
        imports[module] = deps
    return decl_file, short_files, imports


def parse_undergrad(text: str):
    topics, area, sub = [], None, None
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        indent = len(line) - len(line.lstrip())
        key, _, value = line.strip().partition(":")
        value = value.strip().strip("'\"")
        if indent == 0:
            area = key.strip()
        elif indent == 2:
            sub = {"area": area, "topic": key.strip(), "entries": []}
            topics.append(sub)
        elif sub is not None:
            sub["entries"].append({"name": key.strip(), "ref": value})
    return topics


def parse_100(text: str):
    items, cur = [], None
    for line in text.splitlines():
        if re.match(r"^\d+:", line):
            cur = {"n": int(line.split(":")[0]), "title": "", "decls": [], "links": False}
            items.append(cur)
        elif cur is not None and (m := re.match(r"^\s+title\s*:\s*(.+)", line)):
            cur["title"] = m.group(1).strip()
        elif cur is not None and (m := re.match(r"^\s+decl\s*:\s*(\S+)", line)):
            cur["decls"].append(m.group(1))
        elif cur is not None and (m := re.match(r"^\s+-\s+(\S+)", line)):
            cur["decls"].append(m.group(1))
        elif cur is not None and re.match(r"^\s+links\s*:", line):
            cur["links"] = True
    for item in items:
        item["status"] = "mathlib" if item["decls"] else ("elsewhere" if item["links"] else "fog")
    return items


def closure(starts, imports):
    seen, todo = set(), list(starts)
    while todo:
        module = todo.pop()
        for dep in imports.get(module, ()):
            if dep not in seen:
                seen.add(dep)
                todo.append(dep)
    return seen


def sccs(nodes, edges):
    index, low, stack, on, out, counter = {}, {}, [], set(), [], [0]
    sys.setrecursionlimit(10000)

    def visit(v):
        index[v] = low[v] = counter[0]; counter[0] += 1
        stack.append(v); on.add(v)
        for w in edges[v]:
            if w not in index:
                visit(w); low[v] = min(low[v], low[w])
            elif w in on:
                low[v] = min(low[v], index[w])
        if low[v] == index[v]:
            comp = []
            while True:
                w = stack.pop(); on.discard(w); comp.append(w)
                if w == v:
                    break
            out.append(comp)
    for v in nodes:
        if v not in index:
            visit(v)
    return out


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    decl_file, short_files, imports = scan_mathlib()
    topics = parse_undergrad((MATHLIB / "docs" / "undergrad.yaml").read_text(encoding="utf-8"))
    hundred = parse_100((MATHLIB / "docs" / "100.yaml").read_text(encoding="utf-8"))
    for t in topics:
        t["files"] = set()
        for e in t["entries"]:
            ref = e["ref"]
            if ref.startswith("http") or ref in ("", "~"):
                e["status"] = "fog"
                continue
            module = decl_file.get(ref)
            if module is None and len(short_files.get(ref.rsplit(".", 1)[-1], ())) == 1:
                module = next(iter(short_files[ref.rsplit(".", 1)[-1]]))
            e["status"], e["module"] = ("mathlib", module) if module else ("unmatched", None)
            if module:
                t["files"].add(module)
    ids = [f"{t['area']} / {t['topic']}" for t in topics]
    below = {i: closure(t["files"], imports) | t["files"] for i, t in zip(ids, topics)}
    edges = {i: set() for i in ids}
    for i, t in zip(ids, topics):
        for j, u in zip(ids, topics):
            if i != j and u["files"] and u["files"] & below[i]:
                edges[i].add(j)
    comps = sccs(ids, edges)
    comp_of = {v: k for k, c in enumerate(comps) for v in c}
    cedges = defaultdict(set)
    for v in ids:
        for w in edges[v]:
            if comp_of[v] != comp_of[w]:
                cedges[comp_of[v]].add(comp_of[w])
    rank = {}

    def r(c):
        if c not in rank:
            rank[c] = 0 if not cedges[c] else 1 + max(r(d) for d in cedges[c])
        return rank[c]
    # Hasse edges: the transitive reduction of the condensed order
    reach = {}

    def reachable(c):
        if c not in reach:
            reach[c] = set(cedges[c]).union(*(reachable(d) for d in cedges[c])) if cedges[c] else set()
        return reach[c]
    hasse = {c: {d for d in cedges[c] if not any(d in reachable(e) for e in cedges[c] if e != d)} for c in range(len(comps))}
    # depth: the rank of each Mathlib file in the import DAG (Mathlib's imports have no cycles)
    depth = {}

    def d(module):
        if module not in depth:
            depth[module] = 0  # guard; the import graph is acyclic
            deps = [m for m in imports.get(module, ()) if m in imports]
            depth[module] = 1 + max((d(m) for m in deps), default=-1)
        return depth[module]
    for module in imports:
        d(module)

    def spread(modules):
        ranks = sorted(depth[m] for m in modules if m in depth)
        return {"min": ranks[0], "median": ranks[len(ranks) // 2], "max": ranks[-1]} if ranks else None
    for e in (e for t in topics for e in t["entries"]):
        if e.get("module"):
            e["depth"] = depth.get(e["module"])
    for h in hundred:
        mods = [decl_file.get(x) for x in h["decls"]]
        h["depth"] = max((depth[m] for m in mods if m in depth), default=None)
    out = []
    for i, t in zip(ids, topics):
        c = comp_of[i]
        counts = {s: sum(1 for e in t["entries"] if e["status"] == s) for s in ("mathlib", "fog", "unmatched")}
        out.append({"id": i, "area": t["area"], "topic": t["topic"], "rank": r(c), "place": c,
                    "same_place": sorted(v for v in comps[c] if v != i), "counts": counts,
                    "entries": t["entries"], "depth": spread(t["files"]), "stands_on": sorted(v for d in hasse[c] for v in comps[d])})
    areas = defaultdict(list)
    for o in out:
        areas[o["area"]].append(o)
    data = {"max_depth": max(depth.values()), "modules": len(depth), "source": "Mathlib docs/undergrad.yaml and docs/100.yaml, imports of Mathlib/**/*.lean",
            "topics": out, "hundred": hundred}
    (ROOT / "world" / "atlas.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    entries = [e for t in topics for e in t["entries"]]
    print(f"{len(topics)} topics in {len({t['area'] for t in topics})} areas; {len(entries)} entries: "
          f"{sum(e['status'] == 'mathlib' for e in entries)} in Mathlib, {sum(e['status'] == 'fog' for e in entries)} fog, "
          f"{sum(e['status'] == 'unmatched' for e in entries)} not matched to a file")
    print(f"places after merging topics that stand on each other: {len(comps)}; max rank {max(rank.values())}")
    print(f"Mathlib modules {len(depth)}, deepest import chain {max(depth.values())}")
    for area, ts in areas.items():
        spans = [o["depth"] for o in ts if o["depth"]]
        print(f"  {area:48} topics {len(ts):2}  depth {min(x['min'] for x in spans):3}..{max(x['max'] for x in spans):3}"
              f"  median of medians {sorted(x['median'] for x in spans)[len(spans)//2]:3}"
              f"  fog {sum(o['counts']['fog'] for o in ts):3}/{sum(len(o['entries']) for o in ts)}")
    print(f"100 theorems: " + ", ".join(f"{s} {sum(h['status'] == s for h in hundred)}" for s in ("mathlib", "elsewhere", "fog")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

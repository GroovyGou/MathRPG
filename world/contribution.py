from __future__ import annotations

import argparse
import importlib.util
import json
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FORMAT = "mathrpg-contribution/1"
WIDTH = 10
MOST = 20
SIDES = ("Mathlib", "Core", "own", "unknown")
DEFINITION_KINDS = frozenset({"def", "definition", "structure", "class", "inductive", "opaque", "abbrev", "instance"})
LEMMA_KINDS = frozenset({"theorem", "lemma"})
CLASSES = ("definition", "lemma", "axiom", "other", "unknown")
USER_BUCKETS = ((1, 1), (2, 9), (10, 99), (100, None))


def _module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


anatomy = _module(ROOT / "world/anatomy.py", "anatomy")
aspec = anatomy.aspec


def side_of(module: str | None, dependencies: frozenset[str] = frozenset()) -> str:
    if not module:
        return "unknown"
    top = module.split(".")[0]
    if top == "Mathlib":
        return "Mathlib"
    if top in anatomy.CORE_TOPS or top in dependencies:
        return "Core"
    return "own"


def kind_class(kind: str | None) -> str:
    if not kind:
        return "unknown"
    if kind in DEFINITION_KINDS:
        return "definition"
    if kind in LEMMA_KINDS:
        return "lemma"
    if kind == "axiom":
        return "axiom"
    return "other"


def read_kinds(path: Path, ids: dict[str, int], n: int) -> list[str | None]:
    out: list[str | None] = [None] * n
    with aspec._open_text(Path(path)) as fh:
        for line in fh:
            parts = line.rstrip("\n").split("\t")
            i = ids.get(parts[0])
            if i is not None and len(parts) > 1 and parts[1]:
                out[i] = parts[1]
    return out


def toy(data: dict, label: str | None = None):
    data = dict(data)
    kinds = data.pop("kinds", None) or {}
    if not isinstance(kinds, dict) or not all(isinstance(v, str) for v in kinds.values()):
        raise aspec.SpecError("toy model: [kinds] must map place names to kinds (def, theorem, structure, ...)")
    model = aspec.toy_model(data, label or data.get("name", "toy model"))
    unknown = sorted(set(kinds) - set(model.id))
    if unknown:
        raise aspec.SpecError(f"toy model: [kinds] names places that do not exist: {unknown}")
    out: list[str | None] = [None] * len(model.names)
    for name, kind in kinds.items():
        out[model.id[name]] = kind
    return model, (out if kinds else None)


def _users(model, nodes) -> Counter:
    count: Counter = Counter()
    for v in nodes:
        count.update(model.down(v))
    return count


def _buckets(values) -> list[list]:
    rows = []
    for lo, hi in USER_BUCKETS:
        c = sum(1 for v in values if v >= lo and (hi is None or v <= hi))
        rows.append([f"{lo}" if lo == hi else (f"{lo}+" if hi is None else f"{lo}-{hi}"), c])
    return rows


def _share(part: int, whole: int) -> float:
    return round(part / whole, 4) if whole else 0.0


def measure(model, tops: list[int], *, kinds: list[str | None] | None = None, chain: list[int] | None = None,
            width: int = WIDTH, most: int = MOST, show=None, folder=None,
            dependencies: frozenset[str] = frozenset()) -> dict:
    if width < 1:
        raise ValueError("band width must be at least 1")
    if not tops:
        raise ValueError("no top place to measure")
    n = len(model.names)
    names, rank = model.names, model.rank
    mods = model.folders
    show = show or (lambda name: True)
    folder = folder or (lambda m: anatomy.module_folder(m, "project"))
    cache: dict = {}
    side = []
    for i in range(n):
        m = mods[i] if mods is not None else None
        s = cache.get(m)
        if s is None:
            s = cache[m] = side_of(m, dependencies)
        side.append(s)
    inside = bytearray(n)
    for i in anatomy.closure(model, tops):
        inside[i] = 1
    closure_ids = [i for i in range(n) if inside[i]]
    users_in = _users(model, closure_ids)
    users_all = _users(model, range(n))
    kclass = [kind_class(kinds[i]) if kinds is not None else "unknown" for i in range(n)]

    sides = {s: {"places": 0, "in_closure": 0} for s in SIDES}
    for i in range(n):
        sides[side[i]]["places"] += 1
        if inside[i]:
            sides[side[i]]["in_closure"] += 1
    sides = {s: v for s, v in sides.items() if v["places"]}

    own = [i for i in range(n) if side[i] == "own"]
    working = [i for i in own if inside[i]]
    unused = [i for i in own if not inside[i]]
    reused = [i for i in closure_ids if side[i] in ("Mathlib", "Core")]
    roadless = sum(1 for i in unused if rank[i] > 0 and not len(model.down(i)))
    unused_tops = None if roadless else sum(1 for i in unused if users_all[i] == 0)

    def by_class(ids) -> dict:
        c = Counter(kclass[i] for i in ids)
        return {k: c[k] for k in CLASSES if c[k]}

    kinds_rows = None
    if kinds is not None:
        raw_w = Counter(kinds[i] or "unknown" for i in working)
        raw_u = Counter(kinds[i] or "unknown" for i in unused)
        kinds_rows = {
            "working": by_class(working), "unused": by_class(unused), "reused": by_class(reused),
            "own_kinds": [[k, raw_w[k], raw_u[k]] for k in sorted(set(raw_w) | set(raw_u),
                                                                  key=lambda k: (-(raw_w[k] + raw_u[k]), k))],
        }

    if chain is None:
        top = max(tops, key=lambda t: (rank[t], names[t]))
        chain = aspec.longest_chain(model, top, "small")
    on_chain = set(chain)
    chain_own = [i for i in chain if side[i] == "own"]
    most_used = sorted(working, key=lambda i: (-users_in[i], -rank[i], names[i]))[:most]
    bearing = set(chain_own) | set(most_used)

    bands: dict[int, dict] = {}

    def row(b: int) -> dict:
        if b not in bands:
            bands[b] = {"band": [b * width, b * width + width - 1], "places": 0, "own": 0, "own_definitions": 0,
                        "own_lemmas": 0, "unused": 0, "load_bearing": 0}
        return bands[b]

    for i in closure_ids:
        r = row(rank[i] // width)
        r["places"] += 1
        if side[i] == "own":
            r["own"] += 1
            if kclass[i] == "definition":
                r["own_definitions"] += 1
            elif kclass[i] == "lemma":
                r["own_lemmas"] += 1
            if i in bearing:
                r["load_bearing"] += 1
    for i in unused:
        row(rank[i] // width)["unused"] += 1
    band_rows = []
    for b in sorted(bands):
        r = bands[b]
        r["share_own"] = _share(r["own"], r["places"])
        band_rows.append(r)

    folders: dict[str, dict] = {}
    for i in own:
        f = folder(mods[i] if mods is not None else None)
        r = folders.setdefault(f, {"folder": f, "working": 0, "unused": 0, "definitions": 0, "lemmas": 0})
        r["working" if inside[i] else "unused"] += 1
        if kclass[i] == "definition":
            r["definitions"] += 1
        elif kclass[i] == "lemma":
            r["lemmas"] += 1
    folder_rows = sorted(folders.values(), key=lambda r: (-(r["working"] + r["unused"]), r["folder"]))

    hidden = 0
    most_rows = []
    for i in most_used:
        entry = {"rank": rank[i], "users": users_in[i], "kind": kinds[i] if kinds is not None else None,
                 "on_chain": i in on_chain}
        if show(names[i]):
            entry["name"] = names[i]
        else:
            hidden += 1
        most_rows.append(entry)

    total_closure = len(closure_ids)
    return {
        "format": FORMAT, "model": model.label, "tops": [names[t] for t in tops],
        "top_rank": max(rank[t] for t in tops), "width": width,
        "places": n, "closure": total_closure, "sides": sides,
        "own": {"places": len(own), "working": len(working), "unused": len(unused),
                "share_working": _share(len(working), len(own)),
                "share_of_closure": _share(len(working), total_closure),
                "unused_tops": unused_tops, "unused_without_roads": roadless},
        "kinds": kinds_rows,
        "users": {"working": _buckets([users_in[i] for i in working if i not in tops]),
                  "reused": _buckets([users_in[i] for i in reused if i not in tops])},
        "bands": band_rows,
        "folders": folder_rows,
        "chain": {"places": len(chain), "own": len(chain_own),
                  "own_places": [[rank[i], names[i], kinds[i] if kinds is not None else None, users_in[i]]
                                 for i in chain_own if show(names[i])]},
        "most_used": most_rows, "most_used_not_named": hidden,
        "load_bearing": {"places": len(bearing), "on_chain": len(chain_own), "most_used": len(most_used),
                         "both": len(set(chain_own) & set(most_used)), "kinds": by_class(bearing)},
    }


def named(result: dict) -> set[str]:
    out = set(result["tops"])
    out |= {row[1] for row in result["chain"]["own_places"]}
    out |= {row["name"] for row in result["most_used"] if "name" in row}
    return out


def _pct(part: int, whole: int) -> str:
    return f"{100 * part / whole:.1f} %" if whole else "-"


def report(result: dict, limit: int = 12) -> list[str]:
    own = result["own"]
    lines = [f"Contribution report of {', '.join(result['tops'][:3])} ({result['model']}): {result['places']:,} places, "
             f"closure {result['closure']:,}, top rank {result['top_rank']}"]
    for s, v in result["sides"].items():
        lines.append(f"  {s:8} {v['places']:>10,} places, {v['in_closure']:>10,} in the closure")
    tops_text = (f"{own['unused_tops']:,} of them used by nothing" if own["unused_tops"] is not None else
                 f"the roads table has no roads for {own['unused_without_roads']:,} of them, so their users are not known")
    lines.append(f"  own places: {own['places']:,}; working {own['working']:,} ({_pct(own['working'], own['places'])}), "
                 f"not used by the target {own['unused']:,} ({tops_text})")
    lines.append(f"  own share of the closure: {_pct(own['working'], result['closure'])}")
    k = result["kinds"]
    if k:
        for part in ("working", "unused", "reused"):
            lines.append(f"  {part:8} " + ", ".join(f"{c} {v:,}" for c, v in k[part].items()))
    lines.append("  band       places      own   share  definitions   lemmas   unused  load-bearing")
    for r in result["bands"]:
        lines.append(f"  {r['band'][0]:>3}-{r['band'][1]:<4} {r['places']:>8,} {r['own']:>8,} {100 * r['share_own']:6.1f}%"
                     f" {r['own_definitions']:>12,} {r['own_lemmas']:>8,} {r['unused']:>8,} {r['load_bearing']:>13,}")
    lines.append("  own folder                       working   unused")
    for r in result["folders"][:limit]:
        lines.append(f"  {r['folder'][:30]:30} {r['working']:>9,} {r['unused']:>8,}")
    lb = result["load_bearing"]
    lines.append(f"  load-bearing: {lb['places']:,} own places ({lb['on_chain']:,} on the longest chain of "
                 f"{result['chain']['places']}, {lb['most_used']} most used, {lb['both']} both)")
    for r in result["most_used"][:10]:
        lines.append(f"    {r['users']:>7,} user{' ' if r['users'] == 1 else 's'}  rank {r['rank']:>3}  {r.get('name', '(not named)')}")
    return lines


def _chain_ids(model, path: Path | None) -> list[int] | None:
    if path is None:
        return None
    names = anatomy.read_chain(path)
    missing = [x for x in names if x not in model.id]
    if missing:
        raise ValueError(f"{len(missing)} chain places are not in the tables (first: {missing[0]})")
    return [model.id[x] for x in names]


def build_table(args, log=print) -> dict:
    started = time.time()
    model = anatomy.TableModel(args.label, args.ranks, args.edges, args.modules)
    log(f"{args.label}: {len(model.names):,} places, {model.graph.edges:,} roads read in {time.time() - started:.0f} s")
    kinds = read_kinds(args.kinds, model.id, len(model.names)) if args.kinds else None
    ids, missing = anatomy._ids(model, args.top)
    if missing:
        raise ValueError(f"tops not in the tables: {missing}")
    chain = _chain_ids(model, args.chain)
    deps = frozenset(args.dependency or ())
    allowed = None
    show = None
    if args.name_only_chain:
        if chain is None:
            raise ValueError("--name-only-chain needs --chain")
        chain_names = {model.names[i] for i in chain}
        allowed = {model.folders[i].split(".")[0] for i in chain if model.folders[i]}
        allowed = {a for a in allowed if side_of(a, deps) == "own"}
        show = lambda name: name in chain_names
    folder = lambda m: anatomy.module_folder(m, args.project, allowed)
    result = measure(model, ids, kinds=kinds, chain=chain, width=args.width, most=args.most, show=show,
                     folder=folder, dependencies=deps)
    if args.name_only_chain:
        stray = sorted(named(result) - chain_names)
        if stray:
            raise ValueError(f"{len(stray)} names outside the chain would be written")
        result["names_rule"] = ("only places of the longest chain are named; the project's other places are counted, "
                                "not named; own folders are named only for module parts that hold a chain place "
                                f"({', '.join(sorted(allowed)) or 'none'}), the rest counted together")
    result["exact"] = bool(args.modules)
    result["seconds"] = round(time.time() - started)
    return result


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="Contribution report: Mathlib and Core vs a project's own places, own places "
                                             "the target uses (working) vs not, new definitions vs lemmas, per rank band, "
                                             "and the load-bearing new places (docs/contribution-report.md).")
    sub = ap.add_subparsers(dest="command", required=True)
    t = sub.add_parser("toy", help="a toy model (TOML with [places] and optional [kinds])")
    t.add_argument("model", type=Path)
    t.add_argument("tops", nargs="+")
    t.add_argument("--width", type=int, default=WIDTH)
    t.add_argument("--most", type=int, default=MOST)
    t.add_argument("--json", action="store_true")
    b = sub.add_parser("table", help="a project from its own tables (#math_rank, #place_edges, modules, kinds)")
    b.add_argument("--label", required=True)
    b.add_argument("--project", default="project", help="name used for the project's own folders")
    b.add_argument("--ranks", type=Path, required=True)
    b.add_argument("--edges", type=Path, required=True)
    b.add_argument("--modules", type=Path, required=True)
    b.add_argument("--kinds", type=Path)
    b.add_argument("--chain", type=Path, help="longest chain (rank, name per line); computed when absent")
    b.add_argument("--name-only-chain", action="store_true", help="name only places of --chain; count the rest")
    b.add_argument("--dependency", action="append", help="a module root to count with Core (repeatable)")
    b.add_argument("--top", action="append", required=True)
    b.add_argument("--width", type=int, default=WIDTH)
    b.add_argument("--most", type=int, default=MOST)
    b.add_argument("--out", type=Path)
    args = ap.parse_args(argv)
    try:
        if args.command == "toy":
            model, kinds = toy(aspec.load_spec(args.model), None)
            ids, missing = anatomy._ids(model, args.tops)
            if missing:
                raise aspec.SpecError(f"not places of the model: {missing}")
            result = measure(model, ids, kinds=kinds, width=args.width, most=args.most)
        else:
            result = build_table(args, log=lambda *a: print(*a, file=sys.stderr))
            if args.out:
                args.out.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    except (aspec.SpecError, ValueError, OSError) as e:
        print(f"contribution: {e}", file=sys.stderr)
        return 2
    if getattr(args, "json", False):
        print(json.dumps(result, ensure_ascii=False, indent=1))
    else:
        text = "\n".join(report(result)) + "\n"
        raw = getattr(sys.stdout, "buffer", None)
        if raw is None:
            sys.stdout.write(text)
        else:
            sys.stdout.flush()
            raw.write(text.encode("utf-8"))
            raw.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

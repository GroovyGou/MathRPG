from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FORMAT = "mathrpg-anatomy/1"
WORLDS_FORMAT = "mathrpg-anatomy-worlds/1"
WIDTH = 10
FRAMES = (5, 20)
ENTRY_NAMES = 3
MIN_SHARE = 0.01
MAX_PAIRS = 10
CORE = "Core"
UNKNOWN = "unknown"
CORE_TOPS = frozenset({"Init", "Lean", "Std", "Lake", "Batteries", "Aesop", "Qq", "ProofWidgets", "Plausible",
                       "ImportGraph", "LeanSearchClient", "Archive", "Counterexamples"})


def _module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


aspec = _module(ROOT / "world/aphorism_spec.py", "aphorism_spec")


class TableModel(aspec.Model):
    def __init__(self, label: str, ranks: Path, edges: Path, modules: Path | None = None):
        gw = _module(ROOT / "world/gateways.py", "gateways")
        self.graph = gw.Graph(ranks, edges)
        self.label = label
        self.names = self.graph.names
        self.id = self.graph.id
        self.rank = self.graph.rank
        self.worlds = {}
        self.axbits = None
        self.notes = []
        self.folders = read_modules(modules, self.id, len(self.names)) if modules else None

    def down(self, i: int):
        return self.graph.down(i)


def read_modules(path: Path, ids: dict[str, int], n: int) -> list[str | None]:
    out: list[str | None] = [None] * n
    with aspec._open_text(Path(path)) as fh:
        for line in fh:
            parts = line.rstrip("\n").split("\t")
            i = ids.get(parts[0])
            if i is not None and len(parts) > 1 and parts[1]:
                out[i] = parts[1]
    return out


def module_folder(module: str | None, project: str | None = None, allowed: set[str] | None = None) -> str:
    if not module:
        return UNKNOWN
    parts = module.split(".")
    if parts[0] == "Mathlib" or (project is not None and parts[0] == project):
        return ".".join(parts[:2])
    if parts[0] in CORE_TOPS or project is None:
        return CORE
    if allowed is None or parts[0] in allowed:
        return f"{project}: {parts[0]}"
    return f"{project}: other modules"


def closure(model, tops: list[int]) -> list[int]:
    seen = set(tops)
    todo = list(seen)
    while todo:
        v = todo.pop()
        for u in model.down(v):
            if u not in seen:
                seen.add(u)
                todo.append(u)
    return sorted(seen)


def _peaks(ids, rank, fol, width: int) -> dict[str, tuple[int, int]]:
    cells = Counter((fol[i], rank[i] // width) for i in ids)
    best: dict[str, tuple[int, int]] = {}
    for (f, b), c in cells.items():
        if f not in best or c > best[f][1] or (c == best[f][1] and b < best[f][0]):
            best[f] = (b, c)
    return {f: (b * width, b * width + width - 1) for f, (b, _) in best.items()}


def _reversed(base: dict, other: dict, folders: list[str]) -> list[list[str]]:
    out = []
    for a in folders:
        for b in folders:
            ca, cb = base[a][0] + base[a][1], base[b][0] + base[b][1]
            oa, ob = other[a][0] + other[a][1], other[b][0] + other[b][1]
            if ca < cb and oa > ob:
                out.append([a, b])
    return sorted(out)


def measure(model, tops: list[int], *, width: int = WIDTH, frames=FRAMES, folder=None, show=None,
            entry_names: int = ENTRY_NAMES, block_names: bool = True, min_share: float = MIN_SHARE) -> dict:
    if width < 1 or any(w < 1 for w in frames):
        raise ValueError("band widths must be at least 1")
    if not tops:
        raise ValueError("no top place to measure")
    names, rank = model.names, model.rank
    raw = model.folders
    folder = folder or (lambda f: f if f else UNKNOWN)
    show = show or (lambda name: True)
    ids = closure(model, tops)
    fol = {i: folder(raw[i] if raw is not None else None) for i in ids}
    band = {i: rank[i] // width for i in ids}
    cells = Counter((band[i], fol[i]) for i in ids)
    key = {i: (band[i], fol[i]) for i in ids}
    block_entries: dict[tuple[int, str], set[int]] = {}
    folder_entries: dict[str, set[int]] = {}
    for v in ids:
        kv = key[v]
        for u in model.down(v):
            ku = key[u]
            if ku != kv:
                block_entries.setdefault(ku, set()).add(v)
                if ku[1] != kv[1]:
                    folder_entries.setdefault(ku[1], set()).add(v)
    order_key = lambda i: (rank[i], names[i])

    def listed(entries: set[int]) -> tuple[list[str], int]:
        chosen, hidden = [], 0
        for i in sorted(entries, key=order_key):
            if not show(names[i]):
                hidden += 1
            elif len(chosen) < entry_names:
                chosen.append(names[i])
        return chosen, hidden

    total = len(ids)
    per_folder = Counter(fol[i] for i in ids)
    lowest: dict[str, int] = {}
    highest: dict[str, int] = {}
    for i in ids:
        f = fol[i]
        lowest[f] = min(lowest.get(f, rank[i]), rank[i])
        highest[f] = max(highest.get(f, rank[i]), rank[i])
    peaks = {w: _peaks(ids, rank, fol, w) for w in (width, *frames)}
    folders = []
    for f, c in sorted(per_folder.items(), key=lambda kv: (-kv[1], kv[0])):
        entries = folder_entries.get(f, set())
        names_shown, hidden = listed(entries)
        row = {"folder": f, "places": c, "lowest": lowest[f], "highest": highest[f],
               "peak": list(peaks[width][f]), "entries": len(entries), "entry_names": names_shown}
        if hidden:
            row["entries_not_named"] = hidden
        folders.append(row)
    blocks = []
    for (b, f), c in sorted(cells.items(), key=lambda kv: (kv[0][0], -kv[1], kv[0][1])):
        entries = block_entries.get((b, f), set())
        row = {"band": [b * width, b * width + width - 1], "folder": f, "places": c, "entries": len(entries)}
        if block_names:
            names_shown, hidden = listed(entries)
            row["entry_names"] = names_shown
            if hidden:
                row["entries_not_named"] = hidden
        blocks.append(row)
    major = [f for f, c in per_folder.items() if c / total >= min_share]
    major.sort(key=lambda f: (peaks[width][f][0], -per_folder[f], f))
    frame_rows = {}
    for w in frames:
        pairs = _reversed(peaks[width], peaks[w], major)
        frame_rows[str(w)] = {"reversed": len(pairs), "pairs": pairs[:MAX_PAIRS],
                              "order": [[f, *peaks[w][f]] for f in sorted(major, key=lambda f: (peaks[w][f][0], -per_folder[f], f))]}
    top_names = [names[t] for t in tops]
    return {
        "format": FORMAT, "model": model.label, "tops": top_names, "top_rank": max(rank[t] for t in tops),
        "places": total, "width": width, "bands": len({band[i] for i in ids}), "min_share": min_share,
        "order": [[f, *peaks[width][f]] for f in major],
        "frames": frame_rows, "survives": all(r["reversed"] == 0 for r in frame_rows.values()),
        "folders": folders, "blocks": blocks,
    }


def report(result: dict, limit: int = 12) -> list[str]:
    lines = [f"Proof anatomy of {', '.join(result['tops'][:3])}{' …' if len(result['tops']) > 3 else ''} "
             f"({result['model']}): {result['places']:,} places, top rank {result['top_rank']}, "
             f"bands of {result['width']} ranks"]
    for w, frame in result["frames"].items():
        state = "the folder order survives" if frame["reversed"] == 0 else f"{frame['reversed']} folder pairs swap"
        lines.append(f"  width {w}: {state}")
    lines.append("  folder                          places   share  ranks      peak band  entry points")
    for row in result["folders"][:limit]:
        first = ", ".join(row["entry_names"])
        lines.append(f"  {row['folder'][:30]:30} {row['places']:8,} {100 * row['places'] / result['places']:6.1f}%  "
                     f"{row['lowest']:>3}-{row['highest']:<4}  {row['peak'][0]:>3}-{row['peak'][1]:<4}  "
                     f"{row['entries']:,}{' (first: ' + first + ')' if first else ''}")
    if len(result["folders"]) > limit:
        lines.append(f"  … {len(result['folders']) - limit} more folders")
    return lines


def scene_tops(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".html":
        match = re.search(r"const S = (\{.*?\});\n", text, re.S)
        if not match:
            raise ValueError(f"{path}: no scene")
        scene = json.loads(match.group(1))
    else:
        scene = json.loads(text)
    tops = [n["name"] for n in scene["nodes"] if str(n.get("role", "")).startswith("top")]
    return tops or [scene["root"]]


def _ids(model, names: list[str]) -> tuple[list[int], list[str]]:
    found = [model.id[n] for n in names if n in model.id]
    return found, [n for n in names if n not in model.id]


def compact(result: dict) -> dict:
    keep = ("tops", "top_rank", "places", "width", "bands", "order", "survives", "folders", "blocks")
    out = {k: result[k] for k in keep}
    out["frames"] = {w: {"reversed": f["reversed"], "pairs": f["pairs"][:3]} for w, f in result["frames"].items()}
    out["blocks"] = [[row["band"][0], row["folder"], row["places"], row["entries"]] for row in result["blocks"]]
    return out


def build_worlds(log=print, flt: Path | None = None) -> dict:
    model = aspec.MathlibModel()
    worlds: dict[str, dict] = {}
    started = time.time()
    tops = {w: [t] for w, t in model.worlds.items()}
    tops["reciprocity"], missing = _ids(model, scene_tops(ROOT / "topology/reciprocity-world-3d.html"))
    if missing:
        log(f"reciprocity: {len(missing)} scene tops are not places of the tables")
    for w, ids in sorted(tops.items()):
        if not ids:
            log(f"{w}: no top place in these tables, skipped")
            continue
        worlds[w] = compact(measure(model, ids, folder=module_folder, block_names=False))
    log(f"{len(worlds)} Mathlib worlds in {time.time() - started:.0f} s ({'lite' if model.lite else 'full'} tables)")
    sources = {"mathlib": "lite tables (rank/mathlib-lite*.tsv.xz)" if model.lite else "full tables (rank/mathlib*.tsv)"}
    if flt is not None:
        fm = TableModel("flt", flt / "flt.tsv", flt / "flt-edges.tsv", flt / "flt-modules.tsv")
        ids, missing = _ids(fm, scene_tops(ROOT / "topology/flt-world-3d.json"))
        if missing:
            log(f"flt: {len(missing)} scene tops are not places of the FLT tables")
        worlds["flt"] = compact(measure(fm, ids, folder=lambda m: module_folder(m, "FLT"), block_names=False))
        sources["flt"] = "FLT tables (rank/flt.tsv, rank/flt-edges.tsv, rank/flt-modules.tsv; not shipped)"
    return {"format": WORLDS_FORMAT, "width": WIDTH, "frames": list(FRAMES), "min_share": MIN_SHARE,
            "folder": "the module's first two parts for Mathlib (Mathlib.Algebra), Core for Lean, Std, Batteries and "
                      "other dependencies, the first two parts for a project whose modules start with its name (FLT.AutomorphicForm)",
            "sources": sources, "worlds": worlds}


def read_chain(path: Path) -> list[str]:
    out = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0].isdigit():
            out.append(parts[1])
    return out


def build_table(label: str, ranks: Path, edges: Path, modules: Path, tops: list[str], chain: Path | None,
                project: str, log=print) -> dict:
    started = time.time()
    model = TableModel(label, ranks, edges, modules)
    log(f"{label}: {len(model.names):,} places, {model.graph.edges:,} roads read in {time.time() - started:.0f} s")
    ids, missing = _ids(model, tops)
    if missing:
        raise ValueError(f"tops not in the tables: {missing}")
    chain_names = set(read_chain(chain)) if chain else set()
    allowed = None
    if chain is not None:
        allowed = {model.folders[model.id[n]].split(".")[0] for n in chain_names
                   if n in model.id and model.folders[model.id[n]]}
        allowed = {a for a in allowed if a != "Mathlib" and a not in CORE_TOPS}
    folder = lambda m: module_folder(m, project, allowed)

    def show(name: str) -> bool:
        if chain is None or name in chain_names:
            return True
        f = folder(model.folders[model.id[name]])
        return f == CORE or f.startswith("Mathlib")

    result = measure(model, ids, folder=folder, show=show)
    unknown = sum(row["places"] for row in result["folders"] if row["folder"] == UNKNOWN)
    result["folder_rule"] = (f"Mathlib: the module's first two parts; Core: Lean, Std, Batteries and the other "
                             f"dependencies; {project}: the project's first module part, named only for the parts "
                             f"that hold a place of the longest chain ({', '.join(sorted(allowed)) if allowed else 'all'}), "
                             f"the rest counted together")
    result["names_rule"] = ("entry points are named only when they are places of the longest chain or of Mathlib and "
                            "its dependencies; the project's other places are counted, not named") if chain else None
    result["exact"] = True
    result["unknown_folder"] = unknown
    result["seconds"] = round(time.time() - started)
    return result


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="Proof anatomy: a closure by rank band and folder, with the entry points of "
                                             "each block (docs/how-the-game-works.md, 'Proof anatomy').")
    sub = ap.add_subparsers(dest="command", required=True)
    t = sub.add_parser("toy", help="measure a toy model (TOML, docs/aphorism-specs.md)")
    t.add_argument("model", type=Path)
    t.add_argument("tops", nargs="+")
    t.add_argument("--width", type=int, default=WIDTH)
    t.add_argument("--json", action="store_true")
    p = sub.add_parser("place", help="measure a place of Mathlib (lite or full tables)")
    p.add_argument("tops", nargs="+")
    p.add_argument("--width", type=int, default=WIDTH)
    p.add_argument("--json", action="store_true")
    w = sub.add_parser("worlds", help="every world of the atlas on Mathlib (and FLT with --flt)")
    w.add_argument("--out", type=Path, required=True)
    w.add_argument("--flt", type=Path, help="folder with flt.tsv, flt-edges.tsv and flt-modules.tsv")
    b = sub.add_parser("table", help="a large formalisation from its own tables (rank, edges, modules)")
    b.add_argument("--label", required=True)
    b.add_argument("--project", required=True, help="name used for the project's own folders")
    b.add_argument("--ranks", type=Path, required=True)
    b.add_argument("--edges", type=Path, required=True)
    b.add_argument("--modules", type=Path, required=True)
    b.add_argument("--chain", type=Path, help="longest chain (rank, name per line): names only these and Mathlib")
    b.add_argument("--top", action="append", required=True)
    b.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)
    try:
        if args.command == "toy":
            data = aspec.load_spec(args.model)
            model = aspec.toy_model(data, data.get("name", args.model.name))
            ids, missing = _ids(model, args.tops)
            if missing:
                raise aspec.SpecError(f"not places of the model: {missing}")
            result = measure(model, ids, width=args.width)
        elif args.command == "place":
            model = aspec.MathlibModel()
            ids, missing = _ids(model, args.tops)
            if missing:
                raise aspec.SpecError(f"not places of the tables: {missing}")
            result = measure(model, ids, width=args.width, folder=module_folder)
        elif args.command == "worlds":
            data = build_worlds(log=lambda *a: print(*a, file=sys.stderr), flt=args.flt)
            args.out.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
            print(f"wrote {args.out} ({len(data['worlds'])} worlds)")
            return 0
        else:
            result = build_table(args.label, args.ranks, args.edges, args.modules, args.top, args.chain, args.project,
                                 log=lambda *a: print(*a, file=sys.stderr))
            args.out.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            print("\n".join(report(result)))
            return 0
    except (aspec.SpecError, ValueError, OSError) as e:
        print(f"anatomy: {e}", file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=1) if args.json else "\n".join(report(result)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

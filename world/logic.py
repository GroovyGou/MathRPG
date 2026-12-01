"""MathRPG: the logical level (Σn / Πn, as Lean writes the statement) of every place, summarised (23.11.2026).

    timeout 30m lake env lean -o .lake/build/lib/lean/MathLogic.olean -i .lake/build/lib/lean/MathLogic.ilean MathLogic.lean
    python3 world/logic.py --tsv rank/mathlib-logic.tsv [--ranks rank/mathlib.tsv] [--scene] --out rank/mathlib-logic.json

The TSV comes from MathLogic.lean (`#place_logic`; columns name, kind, n, quantifiers, hidden, mixed, source,
module). This file writes:

  counts        places per level (`Π2`, `Σ1`, `0`, `-` for no level, `?` for an error), per source, mixed and hidden
  areas         the level distribution per Mathlib area (a module's first two components, else `Core`)
  rank          Spearman's rho of the level n against the rank, when --ranks is given (else `null`)
  examples      names per level (the shortest names, ties by name: easy to read, the same on every run)
  scenes        with --scene: the IVT and Reciprocity worlds' places, their levels, and the Spearman correlation of n
                with the metric layout's and the layouts' x and y, with rank and with closure size

The level is a syntactic measure (design/logical-complexity.md): it reads the statement as written, never unfolds a
definition, and is no claim about the statement's least possible level. Standard library only.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import sys
import time
from pathlib import Path

_here = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("composition", _here / "composition.py")
comp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(comp)
ml = comp.ml

FORMAT = "mathrpg-logic/1"
EXAMPLES = 8
ROOT = _here.parent
SCENES = {
    "ivt": "intermediate_value_Icc",
    "reciprocity": "The Reciprocity world in Mathlib",
}
LAYOUTS = ["metric", "layout-aligned", "layout-compass", "layout-polar", "layout-residual"]
DEFINITION = ("Read the statement with polarity (positive at the top). forall x : A with A not a Prop is a universal "
              "quantifier; with A a Prop it is an implication (A read with the polarity flipped). Exists and "
              "ExistsUnique are existential quantifiers; Not P and P -> False flip the polarity; And, Or pass "
              "through; Iff is two implications. Under negative polarity a universal counts as existential and the "
              "reverse. Everything else is a leaf; no definition is unfolded. Level: the largest number of "
              "alternating quantifier blocks along a path from the top to a leaf, with that path's outermost kind "
              "(Pi universal, Sigma existential, 0 none). Prop-valued defs are read on their own formula (source "
              "value); data, types and structures get no level.")


def level_label(kind: str, n: str) -> str:
    if kind in ("-", "?"):
        return kind
    return "0" if kind == "0" else f"{kind}{n}"


def label_order(label: str) -> tuple:
    """`0`, then Π1, Σ1, Π2, Σ2, …, then `-` and `?`."""
    if label == "0":
        return (0, 0, "")
    if label in ("-", "?"):
        return (2, 0, label)
    return (1, int(label[1:]), "0" if label[0] == "Π" else "1")


def read_tsv(path) -> list[dict]:
    rows = []
    with open(path, encoding="utf-8") as fh:
        header = fh.readline().rstrip("\n").split("\t")
        if header[:3] != ["name", "kind", "n"]:
            raise ValueError(f"{path}: not a #place_logic TSV (header {header})")
        for line in fh:
            parts = line.rstrip("\n").split("\t")
            r = dict(zip(header, parts + [""] * (len(header) - len(parts))))
            r["label"] = level_label(r["kind"], r["n"])
            r["level"] = int(r["n"]) if r["n"] else None
            if "fun_kind" in r:
                r["fun_label"] = level_label(r["fun_kind"], r["fun_n"]) if r["fun_kind"] else None
            rows.append(r)
    return rows


def read_ranks(path) -> dict[str, int]:
    """name -> rank, from #math_rank (name, rank, next)."""
    out = {}
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            parts = line.rstrip("\n").split("\t")
            if len(parts) >= 2 and parts[1].lstrip("-").isdigit():
                out[parts[0]] = int(parts[1])
    return out


def sorted_counts(counter: dict[str, int]) -> list[list]:
    return [[k, counter[k]] for k in sorted(counter, key=label_order)]


def summarise(rows: list[dict], ranks: dict[str, int] | None) -> dict:
    counts: dict[str, int] = {}
    sources: dict[str, int] = {}
    areas: dict[str, dict[str, int]] = {}
    examples: dict[str, list[str]] = {}
    mixed = hidden_any = 0
    levelled = [r for r in rows if r["level"] is not None]
    for r in rows:
        counts[r["label"]] = counts.get(r["label"], 0) + 1
        sources[r["source"]] = sources.get(r["source"], 0) + 1
        a = areas.setdefault(comp.area_of(r["module"]) if r["module"] else "Core", {})
        a[r["label"]] = a.get(r["label"], 0) + 1
        examples.setdefault(r["label"], []).append(r["name"])
    for r in levelled:
        mixed += r["mixed"] == "1"
        hidden_any += int(r["hidden"] or 0) > 0
    area_rows = []
    for a in sorted(areas):
        c = areas[a]
        lv = [(int(k[1:]) if k not in ("0",) else 0, v) for k, v in c.items() if k not in ("-", "?")]
        total = sum(v for _, v in lv)
        area_rows.append({
            "area": a, "places": sum(c.values()), "levelled": total,
            "mean_n": round(sum(n * v for n, v in lv) / total, 6) if total else None,
            "share_n_ge_2": round(sum(v for n, v in lv if n >= 2) / total, 6) if total else None,
            "share_sigma": round(sum(v for k, v in c.items() if k.startswith("Σ")) / total, 6) if total else None,
            "counts": sorted_counts(c),
        })
    rank = None
    if ranks is not None:
        pairs = [(r["level"], ranks[r["name"]]) for r in levelled if r["name"] in ranks]
        thm = [(r["level"], ranks[r["name"]]) for r in levelled if r["name"] in ranks and r["source"] == "type"]
        rank = {
            "places": len(pairs), "missing": len(levelled) - len(pairs),
            "spearman_n_vs_rank": round(ml.spearman([p[0] for p in pairs], [p[1] for p in pairs]), 6) if pairs else None,
            "spearman_n_vs_rank_statements_only": round(ml.spearman([p[0] for p in thm], [p[1] for p in thm]), 6)
            if thm else None,
        }
    n_values = [r["level"] for r in levelled]
    q_values = sorted(int(r["quantifiers"]) for r in levelled)
    domains = domain_summary(levelled) if levelled and "fun_label" in levelled[0] else None
    return {
        "places": len(rows),
        "levelled": len(levelled),
        "counts": sorted_counts(counts),
        "sources": [[k, sources[k]] for k in sorted(sources)],
        "mixed": mixed,
        "with_hidden": hidden_any,
        "mean_n": round(sum(n_values) / len(n_values), 6) if n_values else None,
        "quantifiers_median": q_values[len(q_values) // 2] if q_values else None,
        "spearman_n_vs_quantifiers": round(ml.spearman(n_values, [int(r["quantifiers"]) for r in levelled]), 6)
        if levelled else None,
        "areas": area_rows,
        "domains": domains,
        "rank": rank,
        "examples": {k: sorted(v, key=lambda s: (len(s), s))[:EXAMPLES]
                     for k, v in sorted(examples.items(), key=lambda kv: label_order(kv[0]))},
    }


def domain_summary(levelled: list[dict]) -> dict:
    fun_counts: dict[str, int] = {}
    by_area: dict[str, list[int]] = {}
    with_fun = with_type = 0
    for r in levelled:
        label = r["fun_label"] or "0"
        fun_counts[label] = fun_counts.get(label, 0) + 1
        f = int(r["q_fun"] or 0) > 0
        with_fun += f
        with_type += int(r["q_type"] or 0) > 0
        a = by_area.setdefault(comp.area_of(r["module"]) if r["module"] else "Core", [0, 0])
        a[0] += 1
        a[1] += f
    n = len(levelled)
    return {
        "levelled": n,
        "fun_counts": sorted_counts(fun_counts),
        "share_with_fun_or_set_quantifier": round(with_fun / n, 6),
        "share_with_type_or_instance_binder": round(with_type / n, 6),
        "areas": [{"area": a, "levelled": v[0], "share_with_fun_or_set_quantifier": round(v[1] / v[0], 6)}
                  for a, v in sorted(by_area.items())],
    }


def scene_report(by_name: dict[str, dict], topo: Path, log=print) -> dict:
    """The levels of a world's places and their correlation with its layouts (the shared-foundations metric and the layout methods)."""
    out = {}
    for key, world in SCENES.items():
        rec: dict = {"world": world}
        comp_path = topo / f"{key}-composition.json"
        lay_paths = {lay: topo / f"{key}-{lay}.json" for lay in LAYOUTS}
        missing = [p.name for p in [comp_path, *lay_paths.values()] if not p.exists()]
        if missing:
            rec["missing_inputs"] = missing
        names = None
        layouts = {}
        for lay, p in lay_paths.items():
            if p.exists():
                layouts[lay] = json.loads(p.read_text(encoding="utf-8"))["places"]
                names = set(layouts[lay]) if names is None else names & set(layouts[lay])
        if names is None:
            out[key] = rec
            continue
        places = sorted(n for n in names if n in by_name and by_name[n]["level"] is not None)
        rec["places"] = len(names)
        rec["levelled"] = len(places)
        rec["not_in_tsv"] = sorted(n for n in names if n not in by_name)[:20]
        counts: dict[str, int] = {}
        for n in names:
            lab = by_name[n]["label"] if n in by_name else "?"
            counts[lab] = counts.get(lab, 0) + 1
        rec["counts"] = sorted_counts(counts)
        lv = [by_name[n]["level"] for n in places]
        corr = {}
        for lay, pts in layouts.items():
            corr[lay] = {"x": round(ml.spearman(lv, [pts[n][0] for n in places]), 6),
                         "y": round(ml.spearman(lv, [pts[n][1] for n in places]), 6)}
        rec["spearman_n_vs_layout"] = corr
        if comp_path.exists():
            crec = {r["name"]: r for r in json.loads(comp_path.read_text(encoding="utf-8"))["places"]}
            both = [n for n in places if n in crec]
            rec["spearman_n_vs_rank"] = round(ml.spearman([by_name[n]["level"] for n in both],
                                                          [crec[n]["rank"] for n in both]), 6)
            rec["spearman_n_vs_closure_size"] = round(ml.spearman([by_name[n]["level"] for n in both],
                                                                  [crec[n]["size"] for n in both]), 6)
        rec["top"] = sorted(places, key=lambda n: (-by_name[n]["level"], n))[:EXAMPLES]
        rec["top_levels"] = [by_name[n]["label"] for n in rec["top"]]
        log(f"  {key}: {len(places)}/{len(names)} places levelled; {rec['counts']}")
        out[key] = rec
    return out


def lf_sha(path) -> str:
    return comp.lf_sha(path)


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--tsv", type=Path, required=True)
    ap.add_argument("--ranks", type=Path)
    ap.add_argument("--scene", action="store_true", help="add the IVT and Reciprocity scene report")
    ap.add_argument("--topology", type=Path, default=ROOT / "topology")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)
    t0 = time.time()
    rows = read_tsv(args.tsv)
    ranks = read_ranks(args.ranks) if args.ranks else None
    doc = {"format": FORMAT, "definition": DEFINITION, **summarise(rows, ranks)}
    doc["inputs"] = {"tsv": {"file": args.tsv.name, "sha256": lf_sha(args.tsv)}}
    if args.ranks:
        doc["inputs"]["ranks"] = {"file": args.ranks.name, "sha256": lf_sha(args.ranks)}
    if args.scene:
        by_name = {r["name"]: r for r in rows}
        doc["scenes"] = scene_report(by_name, args.topology)
    data = json.dumps(doc, ensure_ascii=False, sort_keys=True, indent=1) + "\n"
    args.out.write_text(data, encoding="utf-8", newline="\n")
    top = ", ".join(f"{k} {v}" for k, v in doc["counts"])
    print(f"{doc['places']} places, {doc['levelled']} with a level: {top}")
    if doc["rank"]:
        print(f"Spearman n vs rank: {doc['rank']['spearman_n_vs_rank']} over {doc['rank']['places']} places")
    print(f"wrote {args.out} ({len(data.encode())} bytes, sha256 {hashlib.sha256(data.encode()).hexdigest()}); "
          f"{time.time() - t0:.0f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

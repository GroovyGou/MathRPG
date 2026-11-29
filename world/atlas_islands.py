from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("metric_layout", HERE / "metric_layout.py")
ml = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ml)

FORMAT = "mathrpg-atlas-islands/1"
MIN_REGION = 4
OTHER = "Other"
DISC = 0.022
GAP = 0.03
GROUPINGS = {"compass": "Mathlib group of most places", "folder": "Folder of the statement"}


def label(area: str) -> str:
    if area in (OTHER, "Core"):
        return area
    name = area.split(".", 1)[1] if area.startswith("Mathlib.") else area
    words = re.sub(r"([a-z])([A-Z])", r"\1 \2", name).split(" ")
    return " ".join([words[0]] + [w.lower() for w in words[1:]])


def folder_of(module: str | None) -> str | None:
    if not module:
        return None
    parts = module.split(".")
    return ".".join(parts[:2]) if parts[0] == "Mathlib" and len(parts) > 2 else ("Core" if parts[0] in ("Init", "Std", "Lean") else parts[0])


def read_column(path: str, names: set[str], column: int) -> dict[str, str]:
    out = {}
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            name, _, rest = line.partition("\t")
            if name in names:
                out[name] = (name + "\t" + rest).rstrip("\n").split("\t")[column]
    return out


def distance_lookup(pairs: list[dict]) -> dict[tuple[str, str], float]:
    out = {}
    for pair in pairs:
        a, b = pair["worlds"]
        out[(a, b)] = out[(b, a)] = pair["jaccard_distance"]
    return out


def mds(ids: list[str], dist) -> dict[str, list[float]]:
    n = len(ids)
    if n == 1:
        return {ids[0]: [0.0, 0.0]}
    if n == 2:
        half = dist(ids[0], ids[1]) / 2
        return {ids[0]: [-half, 0.0], ids[1]: [half, 0.0]}
    d = [[0.0 if i == j else dist(ids[i], ids[j]) for j in range(n)] for i in range(n)]
    axes, _, _ = ml.classical_mds_iter(d, 2)
    axes = ml.canonical_signs(axes)
    return {ids[i]: [axes[0][i], axes[1][i]] for i in range(n)}


def island_radius(count: int) -> float:
    return DISC * (1.2 + 1.6 * math.sqrt(count))


def overlaps(names: list[str], centres: dict, radius: dict) -> float:
    worst = 0.0
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            apart = math.hypot(centres[a][0] - centres[b][0], centres[a][1] - centres[b][1])
            worst = max(worst, radius[a] + radius[b] + GAP - apart)
    return worst


def separate(names: list[str], centres: dict, radius: dict, rounds: int = 2000) -> dict:
    spread = max((math.hypot(*centres[g]) for g in names), default=0.0)
    total = sum(radius[g] for g in names)
    fit = total / spread if spread > 1e-12 else 0.0
    out = {g: [centres[g][0] * fit, centres[g][1] * fit] for g in names}
    for _ in range(rounds):
        moved = False
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                dx, dy = out[b][0] - out[a][0], out[b][1] - out[a][1]
                apart = math.hypot(dx, dy)
                need = radius[a] + radius[b] + GAP
                if apart >= need:
                    continue
                if apart < 1e-12:
                    angle = 2 * math.pi * (names.index(b) / len(names))
                    dx, dy, apart = math.cos(angle), math.sin(angle), 1.0
                    push = need
                else:
                    push = need - apart
                wa = radius[b] / (radius[a] + radius[b])
                ux, uy = dx / apart, dy / apart
                out[a][0] -= ux * push * wa
                out[a][1] -= uy * push * wa
                out[b][0] += ux * push * (1 - wa)
                out[b][1] += uy * push * (1 - wa)
                moved = True
        if not moved:
            break
        for g in names:
            out[g][0] *= 0.995
            out[g][1] *= 0.995
    for _ in range(rounds):
        if overlaps(names, out, radius) <= 1e-9:
            break
        for g in names:
            out[g][0] *= 1.01
            out[g][1] *= 1.01
    return out


def layout(groups: dict[str, list[str]], dist) -> tuple[dict[str, list[float]], list[dict]]:
    names = sorted(groups, key=lambda g: (-len(groups[g]), g))
    radius = {g: island_radius(len(groups[g])) for g in names}
    inner = {}
    for g in names:
        ids = sorted(groups[g])
        local = mds(ids, dist)
        reach = max((math.hypot(*p) for p in local.values()), default=0.0)
        fit = (radius[g] - DISC) / reach if reach > 1e-12 else 0.0
        inner[g] = {i: [p[0] * fit, p[1] * fit] for i, p in local.items()}

    def between(a, b):
        return sum(dist(x, y) for x in groups[a] for y in groups[b]) / (len(groups[a]) * len(groups[b]))

    centres = mds(names, between) if len(names) > 1 else {names[0]: [0.0, 0.0]}
    for k, g in enumerate(names):
        if all(math.hypot(centres[g][0] - centres[h][0], centres[g][1] - centres[h][1]) < 1e-9
               for h in names[:k]) and k:
            angle = 2 * math.pi * k / len(names)
            centres[g] = [centres[g][0] + 1e-6 * math.cos(angle), centres[g][1] + 1e-6 * math.sin(angle)]
    centres = separate(names, centres, radius)
    positions, regions = {}, []
    for g in names:
        cx, cy = centres[g]
        for i, (x, y) in inner[g].items():
            positions[i] = [round(cx + x, 6), round(cy + y, 6)]
        regions.append({"id": g, "label": label(g), "count": len(groups[g]),
                        "x": round(cx, 6), "y": round(cy, 6), "radius": round(radius[g], 6)})
    return positions, regions


def build(atlas: dict, catalogue: dict, modules: dict[str, str], ranks: dict[str, str]) -> dict:
    entries = {w["id"]: w for w in catalogue["worlds"]}
    ids = [r["id"] for r in atlas["regions"] if r.get("position")]
    compass = {r["id"]: (r.get("compass") or {}).get("group") or OTHER for r in atlas["regions"]}
    folder, statement_rank = {}, {}
    for i in ids:
        names = entries[i].get("declarations") or []
        found = [folder_of(modules.get(n)) for n in names]
        folder[i] = next((f for f in found if f), OTHER)
        known = [int(ranks[n]) for n in names if n in ranks]
        statement_rank[i] = max(known) if known else None
    sizes = {}
    for i in ids:
        sizes[folder[i]] = sizes.get(folder[i], 0) + 1
    region_folder = {i: folder[i] if sizes[folder[i]] >= MIN_REGION else OTHER for i in ids}
    lookup = distance_lookup(atlas["pairs"])
    dist = lambda a, b: lookup.get((a, b), 1.0)
    groupings = {}
    for key, member in (("compass", compass), ("folder", region_folder)):
        groups = {}
        for i in ids:
            groups.setdefault(member[i], []).append(i)
        positions, regions = layout(groups, dist)
        groupings[key] = {"label": GROUPINGS[key], "regions": regions,
                          "worlds": {i: {"region": member[i], "x": positions[i][0], "y": positions[i][1]} for i in ids}}
    return {"format": FORMAT,
            "method": "classical MDS of the Jaccard distance inside each island; islands by MDS of the mean "
                      "distance, spread until none overlap",
            "min_region": MIN_REGION, "groupings": groupings,
            "statement": {i: {"folder": folder[i], "rank": statement_rank[i]} for i in ids}}


def sha(path: str) -> str:
    return hashlib.sha256(Path(path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Islands, regions and statement ranks for the atlas.")
    ap.add_argument("--atlas", required=True)
    ap.add_argument("--catalogue", required=True)
    ap.add_argument("--modules", required=True)
    ap.add_argument("--ranks", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    atlas = json.loads(Path(args.atlas).read_text(encoding="utf-8"))
    catalogue = json.loads(Path(args.catalogue).read_text(encoding="utf-8"))
    names = {n for w in catalogue["worlds"] for n in w.get("declarations") or []}
    doc = build(atlas, catalogue, read_column(args.modules, names, 1), read_column(args.ranks, names, 1))
    doc["inputs"] = {"atlas_sha256_lf": sha(args.atlas), "catalogue_sha256_lf": sha(args.catalogue)}
    Path(args.out).write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    for key, grouping in doc["groupings"].items():
        sys.stdout.write(f"{key}: " + ", ".join(f"{r['label']} {r['count']}" for r in grouping["regions"]) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

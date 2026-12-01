from __future__ import annotations

import json
import math
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "world"))
import aphorism_spec as asp  # noqa: E402

DESCRIPTION = "Test 3 (MR-0099): does the proof-mining form rule select mined theorems beyond their topic?"
LITERATURE = ROOT / "external" / "proof-mining" / "literature.json"
LOGIC = ROOT / "rank" / "mathlib-logic.tsv"
OUT = ROOT / "rank" / "external-proof-mining.json"
SEED = 20261201
MODULES = ("Mathlib.Analysis.", "Mathlib.Topology.MetricSpace.", "Mathlib.Topology.EMetricSpace.",
           "Mathlib.Topology.Algebra.InfiniteSum.", "Mathlib.Dynamics.", "Mathlib.MeasureTheory.", "Mathlib.Probability.")


def places(lit: dict) -> list[dict]:
    excluded = set(lit["excluded_names"])
    used = set()
    out = []
    for item in lit["with_mathlib"]:
        name = next((n for n in item["mathlib"] if n not in excluded and n not in used), None)
        if name is None:
            continue
        used.add(name)
        out.append({"id": item["id"], "theorem": item["theorem"], "place": name})
    return out


def split(rows: list[dict], seed: int = SEED) -> tuple[list[dict], list[dict]]:
    rows = sorted(rows, key=lambda r: r["place"])
    random.Random(seed).shuffle(rows)
    k = math.ceil(len(rows) / 2)
    return rows[:k], rows[k:]


def num(s: str) -> int | None:
    return int(s) if s.lstrip("-").isdigit() else None


def fits(row: dict | None) -> bool:
    if row is None or row["kind"] != "Π" or not row["module"].startswith(MODULES):
        return False
    n, hidden, fun_n = num(row["n"]), num(row["hidden"]), num(row["fun_n"])
    if fun_n is None or fun_n > 1:
        return False
    return (n is not None and n >= 2) or (hidden is not None and hidden >= 1)


def read_logic(path: Path, keep=None):
    with open(path, encoding="utf-8") as fh:
        head = fh.readline().rstrip("\n").split("\t")
        c = {k: head.index(k) for k in ("name", "kind", "n", "hidden", "module", "fun_n")}
        for line in fh:
            p = line.rstrip("\n").split("\t")
            row = {k: (p[i] if i < len(p) else "") for k, i in c.items()}
            if keep is None or keep(row):
                yield row


def share(flags: list[bool]) -> tuple[float, float, int]:
    p = sum(flags) / len(flags)
    return (p, p * (1 - p), len(flags))


def main(argv: list[str]) -> int:
    lit = json.loads(LITERATURE.read_text(encoding="utf-8"))
    first, held = split(places(lit))
    names = {r["place"] for r in first + held}
    logic = {r["name"]: r for r in read_logic(LOGIC, lambda r: r["name"] in names)}
    if argv[:1] == ["dev"]:
        for r in first:
            row = logic.get(r["place"])
            print(r["id"], r["place"], "fits" if fits(row) else "no", None if row is None else
                  {k: row[k] for k in ("kind", "n", "hidden", "fun_n", "module")})
        print("held out:", len(held), "places (not shown)")
        return 0
    base = [fits(r) for r in read_logic(LOGIC, lambda r: r["kind"] == "Π" and r["module"].startswith(MODULES))]
    mined = [fits(logic.get(r["place"])) for r in held]
    pm, pb = share(mined), share(base)
    ci = asp.interval({"statistic": "share", "confidence": 0.95}, pm, pb)
    state = asp.interval_state(ci, 0.0)
    result = {"format": "mathrpg-external-result/1", "test": "proof-mining", "rule": "external/proof-mining/rule.md",
              "literature": "external/proof-mining/literature.json", "seed": SEED,
              "first_half": [{**r, "fits": fits(logic.get(r["place"]))} for r in first],
              "held_out": [{**r, "fits": f} for r, f in zip(held, mined)],
              "p_mined": pm[0], "n_mined": pm[2], "p_base": pb[0], "n_base": pb[2],
              "difference_ci": list(ci) if ci else None, "R1": state, "verdict": state}
    OUT.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print("R1", state, "p_mined", round(pm[0], 3), "of", pm[2], "p_base", round(pb[0], 3), "of", pb[2],
          "ci", None if ci is None else [round(x, 3) for x in ci])
    for r, f in zip(held, mined):
        print(" ", r["id"], r["place"], f)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

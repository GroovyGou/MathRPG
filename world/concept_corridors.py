from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "world"))
import dominators as dm

DESCRIPTION = "Test 2c (MR-0101): statement-side corridors with doors merged by concept, by external/analytic-detour/rule-2c.md."
OUT_2C = ROOT / "rank" / "external-analytic-detour-2c.json"
MOTIVATING = ("Pell.exists_of_not_isSquare",)
NEW_CONTROLS = ("ZMod.euler_criterion", "ZMod.exists_sq_eq_neg_one_iff", "ZMod.pow_totient", "ZMod.exists_sq_eq_two_iff",
                "ZMod.gauss_lemma", "PythagoreanTriple.classification", "lucas_lehmer_sufficiency",
                "Nat.prime_iff_fac_equiv_neg_one", "ZMod.sq_add_sq", "Nat.fib_gcd", "Nat.four_pow_lt_mul_centralBinom",
                "fermatLastTheoremThree", "Choose.choose_modEq_choose_mod_mul_choose_div_nat",
                "Nat.Prime.emultiplicity_factorial")
MIN_TESTED = 2
LOW, HIGH = 0.05, 0.30


def namespace(name: str) -> str:
    return name.rsplit(".", 1)[0] if "." in name else name


def concept_corridors(down, t: int, analytic, concept) -> dict:
    succ: dict = {}
    seen = {t}
    stack = [t]
    door_set = set()
    concepts = set()
    while stack:
        v = stack.pop()
        out = succ.setdefault(v, [])
        for u in set(down(v)):
            if u == v:
                continue
            if analytic(u):
                c = ("c", concept(u))
                out.append(c)
                if u not in door_set:
                    door_set.add(u)
                    if c not in concepts:
                        concepts.add(c)
                        succ[c] = [dm.SINK]
                continue
            out.append(u)
            if u not in seen:
                seen.add(u)
                stack.append(u)
    if not door_set:
        return {"doors": [], "concepts": [], "corridors": []}
    idom = dm.idoms(succ, t)
    chain = []
    v = idom[dm.SINK]
    while v != t:
        chain.append(v)
        v = idom[v]
    return {"doors": sorted(door_set), "concepts": sorted(c[1] for c in concepts), "corridors": chain[::-1]}


def label(names, v) -> str:
    return f"concept:{v[1]}" if isinstance(v, tuple) else names[v]


def q1_state(controls: dict) -> str:
    tested = [c for c in controls.values() if c and c["doors"]]
    if len(tested) < MIN_TESTED:
        return "undecided"
    return "holds" if all(c["corridors"] for c in tested) else "fails"


def q2(rows: list[dict], key: str):
    import aphorism_spec as asp
    low = [r for r in rows if r["analytic_share"] < LOW]
    high = [r for r in rows if r["analytic_share"] >= HIGH]

    def part(group):
        p = sum(1 for r in group if r[key]) / len(group)
        return (p, p * (1 - p), len(group))
    ci = asp.interval({"statistic": "share", "confidence": 0.95}, part(low), part(high)) if low and high else None
    return (asp.interval_state(ci, 0.0),
            {"with_corridor": part(low)[0], "n": len(low)} if low else None,
            {"with_corridor": part(high)[0], "n": len(high)} if high else None,
            None if ci is None else list(ci))


def verdict_of(a: str, b: str) -> str:
    if a == "holds" and b == "holds":
        return "holds"
    if a == "fails" or b == "fails":
        return "fails"
    return "undecided"


def main(argv: list[str]) -> int:
    import gateways as gw
    start = time.time()
    modules, arithmetic = dm.read_logic(ROOT / "rank" / "mathlib-logic.tsv")
    g = gw.Graph(ROOT / "rank" / "mathlib.tsv", ROOT / "rank" / "mathlib-edges.tsv")
    flags = bytearray(dm.is_analytic_module(modules.get(n)) for n in g.names)
    analytic = flags.__getitem__
    maps = {"module": lambda v: modules.get(g.names[v]) or g.names[v], "namespace": lambda v: namespace(g.names[v])}
    share = {c["name"]: c["analytic_share"] for c in json.loads(dm.OUT.read_text(encoding="utf-8"))["candidates"]}

    def measure(name):
        out = {}
        for m, f in maps.items():
            r = concept_corridors(g.down, g.id[name], analytic, f)
            out[m] = {"doors": [g.names[v] for v in r["doors"]], "concepts": r["concepts"],
                      "corridors": [label(g.names, v) for v in r["corridors"]]}
        return out

    new = {name: (measure(name) if name in g.id else None) for name in NEW_CONTROLS}
    reported = {name: measure(name) for name in MOTIVATING + tuple(n for n in dm.CONTROLS_2B if n not in MOTIVATING)}
    rows = []
    for name in arithmetic:
        if name in dm.SEEN_IN_TEST_2 or dm.is_analytic_module(modules.get(name)) or name not in g.id or name not in share:
            continue
        row = {"name": name, "module": modules[name], "analytic_share": share[name]}
        for m, f in maps.items():
            r = concept_corridors(g.down, g.id[name], analytic, f)
            row["doors"] = len(r["doors"])
            row[f"concepts_{m}"] = len(r["concepts"])
            row[f"corridors_{m}"] = [label(g.names, v) for v in r["corridors"]]
        rows.append(row)
    states = {}
    for m in maps:
        q1 = q1_state({k: (v[m] if v else None) for k, v in new.items()})
        st, lo, hi, ci = q2(rows, f"corridors_{m}")
        states[m] = {"Q1": q1, "Q1_tested": sorted(k for k, v in new.items() if v and v[m]["doors"]), "Q2": st,
                     "Q2_low": lo, "Q2_high": hi, "Q2_difference_ci": ci, "verdict": verdict_of(q1, st),
                     "with_corridor": sum(1 for r in rows if r[f"corridors_{m}"])}
    p, s = states["module"], states["namespace"]
    frame_dependent = p["Q1"] != s["Q1"] or p["Q2"] != s["Q2"]
    rows.sort(key=lambda r: (-len(r["corridors_module"]) if r["corridors_module"] else 0, r["doors"], r["name"]))
    result = {"format": "mathrpg-external-result/1", "test": "analytic-detour-2c", "rule": "external/analytic-detour/rule-2c.md",
              "primary_map": "module", "secondary_map": "namespace",
              "controls": {k: (v["module"] if v else None) for k, v in new.items()},
              "controls_secondary": {k: (v["namespace"] if v else None) for k, v in new.items()},
              "reported_not_scored": reported,
              "Q1": p["Q1"], "Q1_tested": p["Q1_tested"], "Q2": p["Q2"], "Q2_low": p["Q2_low"], "Q2_high": p["Q2_high"],
              "Q2_difference_ci": p["Q2_difference_ci"], "verdict": p["verdict"],
              "secondary": s, "frame_dependent": frame_dependent,
              "statements": len(rows), "with_corridor": p["with_corridor"], "rows": rows}
    OUT_2C.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    for m, st in states.items():
        print(m, "verdict", st["verdict"], "Q1", st["Q1"], len(st["Q1_tested"]), "tested; Q2", st["Q2"], st["Q2_low"],
              st["Q2_high"], st["Q2_difference_ci"], "with corridor", st["with_corridor"])
    print("frame_dependent", frame_dependent)
    for k, v in list(new.items()) + list(reported.items()):
        if v is None:
            print(k, "missing")
            continue
        print(k, "doors", len(v["module"]["doors"]), "concepts", v["module"]["concepts"][:4], "corridors",
              v["module"]["corridors"][:6], "| ns", v["namespace"]["corridors"][:4])
    print("statements", len(rows), round(time.time() - start), "s")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

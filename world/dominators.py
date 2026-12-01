from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "world"))

DESCRIPTION = "Test 2 (MR-0098): analytic corridors (dominators) of arithmetic statements, by external/analytic-detour/rule.md."
OUT = ROOT / "rank" / "external-analytic-detour.json"
ARITHMETIC = ("Mathlib.NumberTheory.", "Mathlib.Data.Nat.", "Mathlib.Data.Int.", "Mathlib.Data.ZMod.")
ANALYTIC = ("Mathlib.Topology.", "Mathlib.Analysis.", "Mathlib.MeasureTheory.", "Mathlib.Probability.",
            "Mathlib.Data.Real.", "Mathlib.Data.Complex.", "Mathlib.NumberTheory.LSeries.",
            "Mathlib.NumberTheory.ModularForms.", "Mathlib.NumberTheory.ZetaValues",
            "Mathlib.NumberTheory.EulerProduct.", "Mathlib.NumberTheory.Harmonic.")
CONTROLS = ("Nat.exists_infinite_primes", "Nat.infinite_setOf_prime_and_eq_mod", "legendreSym.quadratic_reciprocity")
FLT_TARGET = "PNat.pow_add_pow_ne_pow"
MAX_CORRIDORS = 5
CONTROLS_2B = ("Nat.Prime.sq_add_sq", "ZMod.wilsons_lemma", "Nat.sum_four_squares", "Nat.exists_prime_lt_and_le_two_mul",
               "not_fermat_42", "Pell.exists_of_not_isSquare", "ZMod.pow_card_sub_one_eq_one")
SEEN_IN_TEST_2 = ("legendreSym.quadratic_reciprocity", "Nat.infinite_setOf_prime_and_eq_mod")
OUT_2B = ROOT / "rank" / "external-analytic-detour-2b.json"
SINK = -2
ROOT_ID = -1


def is_analytic_module(module: str | None) -> bool:
    return bool(module) and module.startswith(ANALYTIC)


def topo_closure(down, t: int) -> list[int]:
    order = []
    state = {t: 0}
    stack = [(t, iter(down(t)))]
    while stack:
        v, it = stack[-1]
        advanced = False
        for u in it:
            if u not in state:
                state[u] = 0
                stack.append((u, iter(down(u))))
                advanced = True
                break
        if not advanced:
            stack.pop()
            state[v] = 1
            order.append(v)
    return order


def dominator_chain(down, t: int, order: list[int] | None = None) -> list[int]:
    nodes = topo_closure(down, t) if order is None else order
    inside = set(nodes)
    preds = {v: [u for u in set(down(v)) if u in inside and u != v] for v in nodes}
    succ: dict[int, list[int]] = {ROOT_ID: []}
    for v in nodes:
        succ.setdefault(v, [])
        if not preds[v]:
            succ[ROOT_ID].append(v)
            preds[v] = [ROOT_ID]
        else:
            for u in preds[v]:
                succ.setdefault(u, []).append(v)
    post: dict[int, int] = {}
    seen = {ROOT_ID}
    stack = [(ROOT_ID, iter(succ[ROOT_ID]))]
    while stack:
        v, it = stack[-1]
        for w in it:
            if w not in seen:
                seen.add(w)
                stack.append((w, iter(succ[w])))
                break
        else:
            stack.pop()
            post[v] = len(post)
    rpo = sorted((v for v in post if v != ROOT_ID), key=lambda v: -post[v])
    idom = {ROOT_ID: ROOT_ID}
    changed = True
    while changed:
        changed = False
        for v in rpo:
            done = [u for u in preds[v] if u in idom]
            d = done[0]
            for u in done[1:]:
                a, b = d, u
                while a != b:
                    while post[a] < post[b]:
                        a = idom[a]
                    while post[b] < post[a]:
                        b = idom[b]
                d = a
            if idom.get(v) != d:
                idom[v] = d
                changed = True
    chain = []
    v = idom[t]
    while v != ROOT_ID:
        chain.append(v)
        v = idom[v]
    return chain


def idoms(succ: dict, root: int) -> dict:
    preds: dict = {}
    for v, ws in succ.items():
        for w in ws:
            preds.setdefault(w, []).append(v)
    post: dict = {}
    seen = {root}
    stack = [(root, iter(succ.get(root, ())))]
    while stack:
        v, it = stack[-1]
        for w in it:
            if w not in seen:
                seen.add(w)
                stack.append((w, iter(succ.get(w, ()))))
                break
        else:
            stack.pop()
            post[v] = len(post)
    rpo = sorted((v for v in post if v != root), key=lambda v: -post[v])
    idom = {root: root}
    changed = True
    while changed:
        changed = False
        for v in rpo:
            done = [u for u in preds.get(v, ()) if u in idom]
            d = done[0]
            for u in done[1:]:
                a, b = d, u
                while a != b:
                    while post[a] < post[b]:
                        a = idom[a]
                    while post[b] < post[a]:
                        b = idom[b]
                d = a
            if idom.get(v) != d:
                idom[v] = d
                changed = True
    return idom


def statement_corridors(down, t: int, analytic) -> dict:
    succ: dict = {}
    seen = {t}
    stack = [t]
    door_set = set()
    while stack:
        v = stack.pop()
        out = succ.setdefault(v, [])
        for u in set(down(v)):
            if u == v:
                continue
            out.append(u)
            if u in seen:
                continue
            seen.add(u)
            if analytic(u):
                door_set.add(u)
                succ[u] = [SINK]
            else:
                stack.append(u)
    if not door_set:
        return {"doors": [], "corridors": []}
    idom = idoms(succ, t)
    chain = []
    v = idom[SINK]
    while v != t:
        chain.append(v)
        v = idom[v]
    return {"doors": sorted(door_set), "corridors": chain[::-1]}


def doors(down, t: int, analytic) -> set[int]:
    found = set()
    seen = {t}
    stack = [t]
    while stack:
        v = stack.pop()
        for u in down(v):
            if u in seen:
                continue
            seen.add(u)
            if analytic(u):
                found.add(u)
            else:
                stack.append(u)
    return found


def detour(down, t: int, analytic) -> dict:
    order = topo_closure(down, t)
    closure = [v for v in order if v != t]
    share = sum(1 for v in closure if analytic(v)) / len(closure) if closure else 0.0
    if not any(analytic(v) for v in closure):
        return {"closure": len(closure), "analytic_share": 0.0, "corridors": [], "doors": 0, "detour": False}
    chain = dominator_chain(down, t, order)
    return {"closure": len(closure), "analytic_share": share, "corridors": [v for v in chain if analytic(v)],
            "dominators": len(chain), "doors": len(doors(down, t, analytic)), "detour": True}


def control_verdict(results: dict[str, dict]) -> str:
    tested = [r for r in results.values() if r and r["detour"]]
    if any(not 1 <= len(r["corridors"]) <= MAX_CORRIDORS for r in tested):
        return "fails"
    return "holds"


def read_logic(path: Path):
    modules, arithmetic = {}, []
    with open(path, encoding="utf-8") as fh:
        head = fh.readline().rstrip("\n").split("\t")
        c = {k: head.index(k) for k in ("name", "kind", "module", "q_fun", "q_type")}
        for line in fh:
            p = line.rstrip("\n").split("\t")
            modules[p[c["name"]]] = p[c["module"]]
            if (p[c["kind"]] in ("Π", "Σ") and p[c["q_fun"]] == "0" and p[c["q_type"]] == "0"
                    and p[c["module"]].startswith(ARITHMETIC)):
                arithmetic.append(p[c["name"]])
    return modules, arithmetic


def read_modules(path: Path) -> dict[str, str]:
    out = {}
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            p = line.rstrip("\n").split("\t")
            if len(p) >= 2:
                out[p[0]] = p[1]
    return out


def named(names, r: dict) -> dict:
    return {**r, "corridors": [names[v] for v in r["corridors"]]}


def main_2b() -> int:
    import gateways as gw
    sys.path.insert(0, str(ROOT / "world"))
    import aphorism_spec as asp
    start = time.time()
    modules, arithmetic = read_logic(ROOT / "rank" / "mathlib-logic.tsv")
    g = gw.Graph(ROOT / "rank" / "mathlib.tsv", ROOT / "rank" / "mathlib-edges.tsv")
    flags = bytearray(is_analytic_module(modules.get(n)) for n in g.names)
    analytic = flags.__getitem__
    share = {c["name"]: c["analytic_share"] for c in json.loads(OUT.read_text(encoding="utf-8"))["candidates"]}
    controls = {}
    for name in CONTROLS_2B:
        r = statement_corridors(g.down, g.id[name], analytic)
        d = detour(g.down, g.id[name], analytic) if r["doors"] else None
        controls[name] = {"doors": [g.names[v] for v in r["doors"]], "corridors": [g.names[v] for v in r["corridors"]],
                          "analytic_share": None if d is None else d["analytic_share"]}
    rows = []
    for name in arithmetic:
        if name in SEEN_IN_TEST_2 or is_analytic_module(modules.get(name)) or name not in g.id or name not in share:
            continue
        r = statement_corridors(g.down, g.id[name], analytic)
        rows.append({"name": name, "module": modules[name], "analytic_share": share[name], "doors": len(r["doors"]),
                     "corridors": [g.names[v] for v in r["corridors"]]})
    tested = [c for c in controls.values() if c["doors"]]
    q1 = "holds" if all(c["corridors"] for c in tested) else "fails"
    low = [r for r in rows if r["analytic_share"] < 0.05]
    high = [r for r in rows if r["analytic_share"] >= 0.30]
    def part(group):
        p = sum(1 for r in group if r["corridors"]) / len(group)
        return (p, p * (1 - p), len(group))
    ci = asp.interval({"statistic": "share", "confidence": 0.95}, part(low), part(high)) if low and high else None
    q2 = asp.interval_state(ci, 0.0)
    verdict = "holds" if q1 == "holds" and q2 == "holds" else ("fails" if q1 == "fails" or q2 == "fails" else "undecided")
    rows.sort(key=lambda r: (-len(r["corridors"]) if r["corridors"] else 0, r["doors"], r["name"]))
    result = {"format": "mathrpg-external-result/1", "test": "analytic-detour-2b", "rule": "external/analytic-detour/rule-2b.md",
              "controls": controls, "Q1": q1, "Q2": q2,
              "Q2_low": {"with_corridor": part(low)[0], "n": len(low)} if low else None,
              "Q2_high": {"with_corridor": part(high)[0], "n": len(high)} if high else None,
              "Q2_difference_ci": None if ci is None else list(ci), "verdict": verdict,
              "statements": len(rows), "with_corridor": sum(1 for r in rows if r["corridors"]), "rows": rows}
    OUT_2B.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print("verdict", verdict, "Q1", q1, "Q2", q2, result["Q2_low"], result["Q2_high"], ci)
    for k, v in controls.items():
        print(k, "doors", len(v["doors"]), "corridors", v["corridors"][:6], "share", v["analytic_share"])
    print("statements", len(rows), "with corridor", result["with_corridor"], round(time.time() - start), "s")
    return 0


def main(argv: list[str]) -> int:
    if argv[:1] == ["2b"]:
        return main_2b()
    import gateways as gw
    start = time.time()
    modules, arithmetic = read_logic(ROOT / "rank" / "mathlib-logic.tsv")
    g = gw.Graph(ROOT / "rank" / "mathlib.tsv", ROOT / "rank" / "mathlib-edges.tsv")
    flags = bytearray(is_analytic_module(modules.get(n)) for n in g.names)
    analytic = flags.__getitem__
    controls = {}
    for name in CONTROLS:
        controls[name] = named(g.names, detour(g.down, g.id[name], analytic)) if name in g.id else None
    candidates = []
    for name in arithmetic:
        if name not in g.id:
            continue
        r = detour(g.down, g.id[name], analytic)
        if r["detour"]:
            candidates.append({"name": name, "module": modules[name], **named(g.names, r)})
    candidates.sort(key=lambda r: (len(r["corridors"]), r["doors"], r["analytic_share"], r["name"]))
    print("mathlib done", len(arithmetic), "arithmetic,", len(candidates), "with a detour,", round(time.time() - start), "s")
    flt = None
    fm = read_modules(ROOT / "rank" / "flt-modules.tsv")
    fg = gw.Graph(ROOT / "rank" / "flt.tsv", ROOT / "rank" / "flt-edges.tsv")
    if FLT_TARGET in fg.id:
        fflags = bytearray(is_analytic_module(fm.get(n)) for n in fg.names)
        flt = {"name": FLT_TARGET, **named(fg.names, detour(fg.down, fg.id[FLT_TARGET], fflags.__getitem__))}
    n_corr = [len(c["corridors"]) for c in candidates]
    result = {"format": "mathrpg-external-result/1", "test": "analytic-detour", "rule": "external/analytic-detour/rule.md",
              "controls": controls, "verdict": control_verdict({k: v for k, v in controls.items() if v}),
              "arithmetic_statements": len(arithmetic), "with_detour": len(candidates),
              "with_corridor": sum(1 for k in n_corr if k > 0),
              "corridor_histogram": {str(k): n_corr.count(k) for k in sorted(set(n_corr))},
              "candidates": candidates, "flt": flt}
    OUT.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print("verdict", result["verdict"])
    for k, v in controls.items():
        print(k, None if v is None else {x: v[x] for x in ("closure", "analytic_share", "doors", "detour")}, None if v is None else v["corridors"])
    print("arithmetic", len(arithmetic), "detour", len(candidates), "histogram", result["corridor_histogram"])
    if flt:
        print("FLT", {x: flt[x] for x in ("closure", "analytic_share", "doors")}, flt["corridors"])
    print(round(time.time() - start), "s")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

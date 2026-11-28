"""Proof methods from proof-term signatures (21.11.2026; records/design/mathrpg/foundations-methods.md §4). Stdlib only.

    py -3 world/methods.py ivt-cone.json landmarks/*.json     # print the methods detected for each theorem

Lean has no notion of "proof by contradiction"; it checks terms. A method often leaves constants in the term, and the
export lists every constant a declaration uses (its type and its value). This module reads those lists against a
signature table. It is evidence, not a verdict:
  strong  a constant that is used almost only for this method (Classical.byContradiction, Nat.rec, zorn_le, ...)
  weak    a constant that often comes with the method but also elsewhere (False.elim, Exists.intro, ...)
Constants that also occur in the statement (the type) are discounted where the signature says so, because a statement
that mentions ∃ does not make its proof a construction. Author tags are checked against this in a later step.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

# method → (strong constants or patterns, weak constants or patterns); a pattern starts with "re:"
SIGNATURES: dict[str, tuple[list[str], list[str]]] = {
    "contradiction": (["Classical.byContradiction", "Decidable.byContradiction", "by_contra", "Classical.by_contradiction"],
                      ["absurd", "False.elim", "not_not", "Classical.not_not"]),
    "contrapositive": (["mt", "Function.mt", "not_imp_not", "Not.imp", "Function.mtr"], []),
    "cases": (["Or.elim", "Or.casesOn", "Decidable.byCases", "Classical.byCases", "dite"], ["Or.rec", "Or.resolve_left", "Or.resolve_right"]),
    "construction": ([], ["Exists.intro", "Subtype.mk"]),
    "non-constructive choice": (["Classical.choose", "Classical.choose_spec", "Classical.epsilon", "Classical.indefiniteDescription"],
                                ["Classical.em", "Classical.propDecidable", "Classical.dec", "Classical.decEq"]),
    "induction": (["Nat.rec", "Nat.recOn", "Nat.le_induction", "Nat.strong_induction_on", "Nat.strongRecOn", "Nat.decreasingInduction",
                   "Finset.induction", "Finset.induction_on", "List.rec", "re:^Nat\\.\\w*[iI]nduction\\w*$"], ["Nat.brecOn"]),
    "well-founded descent": (["WellFounded.fix", "WellFounded.induction", "WellFounded.min", "WellFounded.min_mem"], ["WellFounded"]),
    "extremal / least upper bound": (["sSup", "csSup", "IsLUB", "IsGLB", "sInf", "Nat.find", "SupSet.sSup", "InfSet.sInf",
                                      "ConditionallyCompleteLattice.isLUB_csSup"], ["iSup", "iInf", "Nat.find_spec", "Nat.find_min"]),
    "pigeonhole": (["re:exists_ne_map_eq_of_card_lt"], []),
    "double counting / bijection / reflection": (["Finset.sum_comm", "Fintype.card_congr", "Finset.card_bij", "Finset.card_nbij", "Finset.card_bij'", "Finset.sum_range_reflect", "Finset.prod_range_reflect"], ["Equiv"]),
    "limits and neighbourhoods": ([], ["Filter.Tendsto", "nhds", "nhdsWithin", "Metric.tendsto_nhds", "Filter.Eventually"]),
    "compactness": (["re:^IsCompact\\."], ["IsCompact"]),
    "diagonalization": (["Function.cantor_surjective", "Function.cantor_injective", "ComputablePred.halting_problem", "Cardinal.cantor"], ["iff_not_self"]),
    "Zorn / transfinite": (["zorn_le", "zorn_subset", "zorn_partialOrder", "zorn_le_nonempty", "re:^zorn", "Ordinal.induction"], []),
    "Baire category": (["dense_iInter_of_isOpen", "re:^BaireSpace"], []),
    "fixed point": (["OrderHom.lfp", "OrderHom.gfp", "re:^ContractingWith\\.fixedPoint"], ["Function.IsFixedPt"]),
    "computation": (["Lean.ofReduceBool", "of_decide_eq_true", "Nat.decEq"], ["Decidable.decide"]),
}
FLAGS = {"Lean.ofReduceBool": "native code (native_decide): trusts the compiler, not only the kernel"}


def matches(entry: str, name: str) -> bool:
    return re.search(entry[3:], name) is not None if entry.startswith("re:") else entry == name


def detect(decl: dict) -> dict:
    # constants of the proof (newer exports); older exports only have type and value together
    used = set(decl["valueDeps"]) if "valueDeps" in decl else set(decl["deps"])
    statement = decl.get("statement", "")
    found = {}
    for method, (strong, weak) in SIGNATURES.items():
        s = sorted({n for n in used for e in strong if matches(e, n)})
        w = sorted({n for n in used for e in weak if matches(e, n)})
        if method == "construction":  # ∃ in the statement does not make a construction; Exists.intro in the proof does
            w = [n for n in w if not (n == "Exists.intro" and "∃" in statement and decl["kind"] != "theorem")]
        if s or w:
            found[method] = {"strength": "strong" if s else "weak", "evidence": s + w}
    flags = [FLAGS[n] for n in used if n in FLAGS]
    return {"name": decl["name"], "kind": decl["kind"], "methods": found, "flags": flags,
            "classical": "Classical.choice" in decl.get("axioms", [])}


def roots(path: Path) -> list[dict]:
    env = json.loads(path.read_text(encoding="utf-8"))
    return [d for d in env["declarations"] if d["name"] == env["root"]]


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    out = []
    for arg in argv:
        path = Path(arg)
        env = json.loads(path.read_text(encoding="utf-8"))
        by_name = {d["name"]: d for d in env["declarations"]}
        root = by_name[env["root"]]
        r = detect(root)
        # methods reached through the theorems the root cites directly (one level down)
        cited = [by_name[n] for n in root["depsInCone"] if by_name[n]["kind"] == "theorem"]
        below = {}
        for d in cited:
            for m, v in detect(d)["methods"].items():
                if v["strength"] == "strong" or m not in below:
                    below.setdefault(m, []).append(d["name"])
        r["through_lemmas"] = {m: sorted(set(ns)) for m, ns in below.items() if m not in r["methods"]}
        out.append(r)
        own = ", ".join(f"{m}{'' if v['strength'] == 'strong' else ' (weak)'}" for m, v in r["methods"].items()) or "direct (no signature)"
        print(f"{'◆' if r['classical'] else ' '} {r['name']}")
        print(f"    in its own term:   {own}")
        if r["through_lemmas"]:
            print("    through lemmas:    " + "; ".join(f"{m} ({', '.join(ns[:2])})" for m, ns in r["through_lemmas"].items()))
        for f in r["flags"]:
            print(f"    flag: {f}")
    Path(__file__).with_name("methods.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

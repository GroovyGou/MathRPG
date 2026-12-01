from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "world"))
import aphorism_spec as asp  # noqa: E402
from aphorism_lab import spearman  # noqa: E402

DESCRIPTION = "External test 1 (MR-0097): Mathlib measures against the reverse-mathematics levels of classical theorems."
MAPPING = ROOT / "external" / "reverse-maths" / "mapping.json"
OUT = ROOT / "rank" / "external-reverse-maths.json"
LOGIC = ROOT / "rank" / "mathlib-logic.tsv"
MEASURES = ("rank", "closure", "fun_n", "n")
PREDICTIONS = {"P1": "rank", "P2": "closure", "P3": "fun_n", "P4": "n"}
CONFIDENCE = 0.95


def scored_rows(mapping: dict, include_unchecked: bool) -> list[dict]:
    return [r for r in mapping["theorems"] if r["scored"] and (include_unchecked or r["confidence"] == "textbook")]


def translations(rows: list[dict]) -> list[tuple[str, dict[str, str]]]:
    primary = {r["id"]: r["mathlib"] for r in rows}
    out = [("primary", primary)]
    for r in rows:
        for alt in r.get("alternatives", []):
            if alt != r["mathlib"]:
                out.append((f"{r['id']}->{alt}", {**primary, r["id"]: alt}))
    return out


def closure_size(down, start: int) -> int:
    seen = {start}
    stack = [start]
    while stack:
        v = stack.pop()
        for u in down(v):
            if u not in seen:
                seen.add(u)
                stack.append(u)
    return len(seen) - 1


def read_logic(path: Path, names: set[str]) -> dict[str, dict[str, float | None]]:
    out = {}
    with open(path, encoding="utf-8") as fh:
        head = fh.readline().rstrip("\n").split("\t")
        col = {k: head.index(k) for k in ("name", "n", "fun_n")}
        for line in fh:
            parts = line.rstrip("\n").split("\t")
            if parts[col["name"]] in names:
                out[parts[col["name"]]] = {k: (float(parts[col[k]]) if col[k] < len(parts) and parts[col[k]].lstrip("-").isdigit() else None)
                                           for k in ("n", "fun_n")}
    return out


def measure_places(names: set[str], ids: dict[str, int], rank, down, logic: dict) -> dict[str, dict]:
    out = {}
    for name in sorted(names):
        i = ids.get(name)
        row = {"rank": None, "closure": None, "n": None, "fun_n": None}
        if i is not None:
            row["rank"] = float(rank[i])
            row["closure"] = float(closure_size(down, i))
        row.update({k: v for k, v in logic.get(name, {}).items()})
        out[name] = row
    return out


def correlate(rows: list[dict], places: dict[str, str], values: dict[str, dict], measure: str, levels: list[str]):
    pairs = [(float(levels.index(r["level"])), values[places[r["id"]]][measure]) for r in rows]
    pairs = [(a, b) for a, b in pairs if b is not None]
    rho = spearman([a for a, _ in pairs], [b for _, b in pairs])
    if rho is None:
        return {"rho": None, "ci": None, "n": len(pairs), "state": "undecided"}
    ci = asp.interval({"statistic": "spearman", "confidence": CONFIDENCE}, (rho, None, len(pairs)), None)
    return {"rho": rho, "ci": list(ci) if ci else None, "n": len(pairs), "state": asp.interval_state(ci, 0.0)}


def evaluate(mapping: dict, values: dict[str, dict], include_unchecked: bool) -> dict:
    rows = scored_rows(mapping, include_unchecked)
    levels = mapping["levels"]
    per = {}
    for label, places in translations(rows):
        per[label] = {p: correlate(rows, places, values, m, levels) for p, m in PREDICTIONS.items()}
    prim = per["primary"]
    alts = [k for k in per if k != "primary"]
    p1_alt = sum(per[k]["P1"]["state"] == "holds" for k in alts)
    p4_ok = prim["P4"]["state"] != "holds" or (prim["P3"]["rho"] is not None and prim["P4"]["rho"] is not None
                                                and prim["P4"]["rho"] < prim["P3"]["rho"])
    if prim["P1"]["state"] == "holds" and (not alts or p1_alt * 2 >= len(alts)):
        verdict = "holds"
    elif prim["P1"]["state"] == "fails":
        verdict = "fails"
    else:
        verdict = "undecided"
    agree = {p: (sum(per[k][p]["state"] == prim[p]["state"] for k in alts) / len(alts) if alts else 1.0)
             for p in PREDICTIONS}
    return {"theorems": len(rows), "translations": len(per), "primary": prim,
            "P1_holds_in_alternatives": [p1_alt, len(alts)], "agreement_with_primary": agree,
            "P2": prim["P2"]["state"], "P3": prim["P3"]["state"], "P4_as_predicted": p4_ok,
            "verdict": verdict, "per_translation": per}


def all_names(mapping: dict) -> set[str]:
    names = set()
    for r in mapping["theorems"] + mapping.get("unscored", []):
        names.add(r["mathlib"])
        names.update(r.get("alternatives", []))
    return names


def main(argv: list[str]) -> int:
    mapping = json.loads(MAPPING.read_text(encoding="utf-8"))
    if mapping.get("status", "").startswith("draft"):
        print("the mapping is still a draft; it is locked by a commit before the run (design/external-tests.md)")
        return 2
    names = all_names(mapping)
    model = asp.MathlibModel(ROOT)
    if model.lite:
        print("needs the full Mathlib tables")
        return 2
    missing = sorted(n for n in names if n not in model.id)
    values = measure_places(names, model.id, model.rank, model.down, read_logic(LOGIC, names))
    result = {"format": "mathrpg-external-result/1", "test": "reverse-maths", "mapping": str(MAPPING.relative_to(ROOT)).replace("\\", "/"),
              "mapping_status": mapping["status"], "missing": missing, "values": values,
              "registered": evaluate(mapping, values, include_unchecked=False),
              "sensitivity_all_scored": evaluate(mapping, values, include_unchecked=True),
              "unscored": {r["id"]: {"theorem": r["theorem"], **values[r["mathlib"]]} for r in mapping.get("unscored", [])}}
    OUT.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    for key in ("registered", "sensitivity_all_scored"):
        r = result[key]
        print(key, "theorems", r["theorems"], "translations", r["translations"], "verdict", r["verdict"])
        for p, v in r["primary"].items():
            print(" ", p, PREDICTIONS[p], v["state"], None if v["rho"] is None else round(v["rho"], 3),
                  None if v["ci"] is None else [round(x, 3) for x in v["ci"]], "n", v["n"])
        print("  P1 holds in alternatives", r["P1_holds_in_alternatives"], "P4 as predicted", r["P4_as_predicted"])
    if missing:
        print("missing", missing)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

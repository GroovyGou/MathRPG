from __future__ import annotations

import json
import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aphorism_spec as asp  # noqa: E402
from aphorism_lab import spearman  # noqa: E402
from tseitin_report import diff_state, lc, rho_ci, slope, Z  # noqa: E402

DESCRIPTION = "Test 4b (MR-0102): E1, E1b, E2, E3, E4 from the encoding-effect run, as locked before the run."
DEGREES = (3, 4, 5, 6)
SEEDS = (11, 12, 13)
BOOT = 2000
BOOT_SEED = 4202


def degree_of(family: str) -> int | None:
    if family.startswith("reg") and "_s" in family:
        return int(family[3:family.index("_s")])
    return None


def both(r: dict) -> bool:
    return lc(r, "base") is not None and lc(r, "split") is not None


def log_ratio(r: dict) -> float:
    return lc(r, "base") - lc(r, "split")


def common_size(inst: list[dict]) -> int | None:
    fams = [f"reg{d}_s{s}" for d in DEGREES for s in SEEDS]
    by = {f: {x["size"]: x for x in inst if x["family"] == f} for f in fams}
    sizes = sorted({x["size"] for f in fams for x in by[f].values()})
    best = None
    for n in sizes:
        if all(all(m in by[f] and both(by[f][m]) for m in sizes if m <= n) for f in fams):
            best = n
        else:
            break
    return best


def e1(inst: list[dict]) -> dict:
    n_max = common_size(inst)
    rows = [x for x in inst if degree_of(x["family"]) is not None and n_max is not None and x["size"] <= n_max and both(x)]
    r = rho_ci([float(degree_of(x["family"])) for x in rows], [log_ratio(x) for x in rows])
    state = "undecided" if len(rows) < 8 else asp.interval_state(None if r["ci"] is None else tuple(r["ci"]), 0.0)
    means = {}
    for d in DEGREES:
        v = [log_ratio(x) for x in rows if degree_of(x["family"]) == d]
        means[str(d)] = sum(v) / len(v) if v else None
    return {"common_size": n_max, **r, "mean_log_ratio_by_degree": means, "state": state}


def e1b(inst: list[dict]) -> dict:
    out = {}
    states = []
    for d in (4, 5, 6):
        pts = [(float(x["size"]), log_ratio(x)) for x in inst if degree_of(x["family"]) == d and both(x)]
        s = slope(pts)
        if s is None:
            out[str(d)] = {"slope": None, "ci": None, "n": len(pts), "state": "undecided"}
            states.append("undecided")
            continue
        ci = [s[0] - Z * math.sqrt(s[1]), s[0] + Z * math.sqrt(s[1])]
        st = asp.interval_state(tuple(ci), 0.0)
        out[str(d)] = {"slope": s[0], "ci": ci, "n": s[2], "state": st}
        states.append(st)
    state = "fails" if "fails" in states else ("holds" if all(x == "holds" for x in states) else "undecided")
    return {"by_degree": out, "state": state}


def boot_diff(a: list[float], b: list[float], y: list[float]) -> dict:
    rng = random.Random(BOOT_SEED)
    n = len(y)
    diffs = []
    dropped = 0
    for _ in range(BOOT):
        idx = [rng.randrange(n) for _ in range(n)]
        ra = spearman([a[i] for i in idx], [y[i] for i in idx])
        rb = spearman([b[i] for i in idx], [y[i] for i in idx])
        if ra is None or rb is None:
            dropped += 1
            continue
        diffs.append(ra - rb)
    diffs.sort()
    if len(diffs) < 100:
        return {"ci": None, "dropped": dropped}
    lo = diffs[int(math.floor(0.025 * (len(diffs) - 1)))]
    hi = diffs[int(math.ceil(0.975 * (len(diffs) - 1)))]
    return {"ci": [lo, hi], "dropped": dropped}


def compare(inst: list[dict], frame: str) -> dict:
    rows = [x for x in inst if lc(x, frame) is not None]
    a = [float(x["expanded"]["treewidth_bound"]) for x in rows]
    b = [float(x["treewidth_bound"]) for x in rows]
    y = [lc(x, frame) for x in rows]
    ra, rb = spearman(a, y), spearman(b, y)
    bd = boot_diff(a, b, y) if len(rows) >= 4 else {"ci": None, "dropped": 0}
    ci = bd["ci"]
    return {"n": len(rows), "rho_expanded": ra, "rho_original": rb,
            "difference": None if ra is None or rb is None else ra - rb, "ci": ci, "dropped_resamples": bd["dropped"],
            "rho_expanded_ci": rho_ci(a, y)["ci"],
            "state": asp.interval_state(None if ci is None else tuple(ci), 0.0)}


def e3(inst: list[dict]) -> dict:
    rows = [x for x in inst if x.get("degree_max", 99) <= 3]
    bad = []
    for x in rows:
        b, s = x["frames"].get("base", {}), x["frames"].get("split", {})
        if not x.get("split_same_cnf_as_base") or b.get("status") != s.get("status") or b.get("conflicts") != s.get("conflicts"):
            bad.append((x["family"], x["size"]))
    return {"instances": len(rows), "disagree": bad, "state": "holds" if rows and not bad else ("fails" if bad else "undecided")}


def e4(inst: list[dict]) -> dict:
    refused = [(x["family"], x["size"], f) for x in inst for f, v in x["frames"].items()
               if str(v.get("own_check", "")).startswith(("refused", "no empty"))]
    unchecked = [(x["family"], x["size"], f) for x in inst for f, v in x["frames"].items()
                 if str(v.get("own_check", "")).startswith("skipped")]
    missing = [(x["family"], x["size"], f) for x in inst for f, v in x["frames"].items()
               if v.get("status") == "unsat" and "own_check" not in v]
    verified = sum(1 for x in inst for v in x["frames"].values() if v.get("own_check") == "verified")
    state = "holds" if not refused and not missing else "fails"
    return {"state": state, "lrat_verified": verified, "refused": refused, "missing": missing,
            "unchecked_too_large": unchecked}


def report(data: dict) -> dict:
    inst = list(data["instances"])
    frames = data["frames"]
    timeouts = {f: sum(1 for x in inst if x["frames"].get(f, {}).get("status") == "timeout") for f in frames}
    split_pair = rho_ci([lc(x, "split") for x in inst], [lc(x, "split_shuffle1") for x in inst])
    return {
        "instances": len(inst), "families": sorted({x["family"] for x in inst}), "timeouts": timeouts,
        "E1": e1(inst), "E1b": e1b(inst), "E2": compare(inst, "split"), "E3": e3(inst), "E4": e4(inst),
        "reported": {"E2_on_base": compare(inst, "base"), "split_vs_split_shuffle1": split_pair},
    }


def main(argv: list[str]) -> int:
    src = Path(argv[0])
    rep = report(json.loads(src.read_text(encoding="utf-8")))
    if len(argv) > 1:
        Path(argv[1]).write_text(json.dumps(rep, indent=1) + "\n", encoding="utf-8")
    print("instances", rep["instances"], "timeouts", rep["timeouts"])
    print("E1", rep["E1"]["state"], "N", rep["E1"]["common_size"], rep["E1"]["rho"], rep["E1"]["ci"], rep["E1"]["n"])
    print("E1b", rep["E1b"]["state"], {d: (v["slope"], v["ci"]) for d, v in rep["E1b"]["by_degree"].items()})
    for k, v in (("E2", rep["E2"]), ("E2 on base", rep["reported"]["E2_on_base"])):
        print(k, v["state"], v["rho_expanded"], v["rho_original"], v["ci"], v["n"])
    print("E3", rep["E3"]["state"], rep["E3"]["instances"], rep["E3"]["disagree"])
    print("E4", rep["E4"]["state"], "verified", rep["E4"]["lrat_verified"], "refused", rep["E4"]["refused"],
          "too large", len(rep["E4"]["unchecked_too_large"]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

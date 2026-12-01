from __future__ import annotations

import itertools
import json
import math
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aphorism_spec as asp  # noqa: E402
from aphorism_lab import spearman  # noqa: E402

DESCRIPTION = "Test 4 (MR-0100): P1-P4 from the Tseitin run, as locked in design/external-tests.md."
EXPANDERS = ("regular3_s1", "regular3_s2", "regular3_s3")
Z = statistics.NormalDist().inv_cdf(0.975)


def lc(r: dict, frame: str) -> float | None:
    f = r["frames"].get(frame, {})
    if f.get("status") != "unsat" or f.get("conflicts") is None:
        return None
    return math.log(f["conflicts"] + 1)


def rho_ci(xs, ys) -> dict:
    pairs = [(a, b) for a, b in zip(xs, ys) if a is not None and b is not None]
    rho = spearman([a for a, _ in pairs], [b for _, b in pairs])
    if rho is None:
        return {"rho": None, "ci": None, "n": len(pairs)}
    if abs(rho) >= 1 and len(pairs) >= 4:
        return {"rho": rho, "ci": [rho, rho], "n": len(pairs)}
    ci = asp.interval({"statistic": "spearman", "confidence": 0.95}, (rho, None, len(pairs)), None)
    return {"rho": rho, "ci": None if ci is None else list(ci), "n": len(pairs)}


def slope(points: list[tuple[float, float]]) -> tuple[float, float, int] | None:
    n = len(points)
    if n < 3:
        return None
    mx = sum(x for x, _ in points) / n
    my = sum(y for _, y in points) / n
    sxx = sum((x - mx) ** 2 for x, _ in points)
    if sxx == 0:
        return None
    b = sum((x - mx) * (y - my) for x, y in points) / sxx
    a = my - b * mx
    resid = sum((y - a - b * x) ** 2 for x, y in points) / (n - 2)
    return b, resid / sxx, n


def diff_state(one, other) -> tuple[list[float] | None, str]:
    if one is None or other is None:
        return None, "undecided"
    d = one[0] - other[0]
    se = math.sqrt(one[1] + other[1])
    ci = [d - Z * se, d + Z * se]
    return ci, asp.interval_state(tuple(ci), 0.0)


def report(data: dict) -> dict:
    inst = [r for r in data["instances"]]
    frames = data["frames"]
    p1 = {}
    worst = None
    for a, b in itertools.combinations(frames, 2):
        r = rho_ci([lc(x, a) for x in inst], [lc(x, b) for x in inst])
        p1[f"{a}|{b}"] = r
        lo = r["ci"][0] if r["ci"] else -1.0
        worst = lo if worst is None else min(worst, lo)
    timeouts = {f: sum(1 for x in inst if x["frames"].get(f, {}).get("status") == "timeout") for f in frames}
    p1_state = "holds" if worst is not None and worst > 0.5 else ("fails" if all(
        (v["ci"] is not None and v["ci"][1] < 0.5) for v in p1.values()) else "undecided")
    p1_fail_pairs = sorted(k for k, v in p1.items() if v["ci"] is not None and v["ci"][1] < 0.5)
    p1_low_pairs = sorted(k for k, v in p1.items() if not (v["ci"] and v["ci"][0] > 0.5))
    if p1_fail_pairs:
        p1_state = "fails"
    p2a = rho_ci([float(x["treewidth_bound"]) for x in inst], [lc(x, "base") for x in inst])
    p2a_state = "holds" if p2a["ci"] and p2a["ci"][0] > 0 else ("fails" if p2a["ci"] and p2a["ci"][1] < 0 else "undecided")
    exp_pts = [(x["vertices"], lc(x, "base")) for x in inst if x["family"] in EXPANDERS and lc(x, "base") is not None]
    grid_pts = [(x["vertices"], lc(x, "base")) for x in inst if x["family"] == "grid" and lc(x, "base") is not None]
    s_exp, s_grid = slope(exp_pts), slope(grid_pts)
    p2b_ci, p2b_state = diff_state(s_exp, s_grid)
    p3a = all(x["gf2"]["row_ops"] <= x["edges"] ** 3 for x in inst)
    ops_pts = [(x["vertices"], math.log(x["gf2"]["row_ops"] + 1)) for x in inst if x["family"] in EXPANDERS
               and lc(x, "base") is not None]
    s_ops = slope(ops_pts)
    p3b_ci, p3b_state = diff_state(s_exp, s_ops)
    p3_state = "fails" if not p3a else p3b_state
    refused = [(x["family"], x["size"], f) for x in inst for f, v in x["frames"].items()
               if str(v.get("own_check", "")).startswith(("refused", "no empty"))]
    unchecked = [(x["family"], x["size"], f) for x in inst for f, v in x["frames"].items()
                 if str(v.get("own_check", "")).startswith("skipped")]
    certs = all(x["gf2"]["certificate_checked"] for x in inst)
    p4_state = "holds" if certs and not refused else "fails"
    verified = sum(1 for x in inst for v in x["frames"].values() if v.get("own_check") == "verified")
    return {
        "instances": len(inst), "families": sorted({x["family"] for x in inst}), "timeouts": timeouts,
        "P1": {"state": p1_state, "worst_lower_bound": worst, "pairs_below_0_5": p1_fail_pairs,
               "pairs_not_above_0_5": p1_low_pairs, "pairs": p1},
        "P2": {"a": {**p2a, "state": p2a_state},
               "b": {"slope_expanders": s_exp and s_exp[0], "slope_grid": s_grid and s_grid[0], "ci": p2b_ci,
                     "state": p2b_state}},
        "P3": {"a_ops_within_m3": p3a, "b": {"slope_conflicts": s_exp and s_exp[0], "slope_row_ops": s_ops and s_ops[0],
                                             "ci": p3b_ci, "state": p3b_state}, "state": p3_state},
        "P4": {"state": p4_state, "gf2_certificates_checked": certs, "lrat_verified": verified,
               "refused": refused, "unchecked_too_large": unchecked},
    }


def main(argv: list[str]) -> int:
    data = json.loads(Path(argv[0]).read_text(encoding="utf-8"))
    rep = report(data)
    Path(argv[1]).write_text(json.dumps(rep, indent=1) + "\n", encoding="utf-8")
    print("instances", rep["instances"], "timeouts", rep["timeouts"])
    print("P1", rep["P1"]["state"], "worst lower bound", rep["P1"]["worst_lower_bound"], "below 0.5:", rep["P1"]["pairs_below_0_5"])
    print("P2a", rep["P2"]["a"]["state"], rep["P2"]["a"]["rho"], rep["P2"]["a"]["ci"])
    print("P2b", rep["P2"]["b"])
    print("P3", rep["P3"]["state"], rep["P3"]["a_ops_within_m3"], rep["P3"]["b"])
    print("P4", rep["P4"]["state"], "verified", rep["P4"]["lrat_verified"], "refused", rep["P4"]["refused"],
          "too large", len(rep["P4"]["unchecked_too_large"]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

"""Aphorism proofs (design/aphorism-proofs.md): how few checkpoints does one step closer need to reach a theorem?
Standard library only; Lean runs as a subprocess.

    py -3 -I world/aphorism_proof.py run SPEC [--out lab/results/<id>.json] [--dry-run]

SPEC is a TOML or JSON file (docs below). The tool starts from an ordered list of candidate checkpoints P1 … Pk with
Pk = T (taken from an existing proof's `have` steps or written by hand), merges neighbouring steps greedily while the
closer C still closes every gap within the heartbeat budget b, and writes `lab/results/<id>.json`.

A **gap** is "C proves Pj from the earlier checkpoints of the chain within b". A chain closes when every gap closes.
Dropping a checkpoint removes it as a target and as a hypothesis of every later gap, so the test for one drop is every
gap from the dropped position to the end of the shortened chain.

How the Lean checks run, and why. Every gap is one line of one Lean file:

    set_option maxHeartbeats b in example (hyp_1 : (P1)) (hyp_2 : (P2)) : (P3) := by C

The file imports Mathlib once, holds one such line per gap still to decide (for every closer, budget and order at
once), one `example : Prop := (Pi)` per checkpoint (does the translation elaborate?) and ends with a `#print` of a
fresh nonce. It is run with `lake env lean --json` (locally) or through the check provider's sandboxed runner
(server/play.py, the same `lean --json`), and a gap closes when its line has no error and no `sorry` warning. The
nonce line proves Lean reached the end of the file; without it nothing of the run is used. Starting Lean and loading
Mathlib costs far more than one closer call, so one process per round of decisions is the cheapest correct way; a
language server would also load Mathlib once, but would add a second protocol for no gain, and `example` keeps every
gap independent of the others (nothing is added to the environment). Results are cached by (closer, budget,
hypotheses, target), so the orders and the necessity check reuse each other's gaps.

The greedy merge is sequential: walk the non-final checkpoints in the order's direction and drop one when the
shortened chain still closes. One Lean run decides every remaining position against the current chain at once; the
first position that can go is dropped and the walk continues after it, which gives exactly the sequential result with
one run per dropped checkpoint (plus one). The orders are `left-to-right` and `right-to-left`; the spread of k over
them is reported, never a minimum.

Necessity: for the final chain of each frame, removing each non-final checkpoint is tested; it is necessary when the
chain no longer closes without it. The final checkpoint is T and always stays.

Faithfulness (does the sentence say what its statement says) is the player's choice: a checkpoint may carry a
`sentence`, which is stored and never judged.

SPEC fields: `id`; `theorem` (Lean statement T); `checkpoints`: a list of {statement, sentence?, source?} (T is
appended when the last statement is not T, as text); `closers` (names from CLOSERS, default simp, aesop, exact?);
`budgets` (heartbeats, default two values); `orders`; `opens` (namespaces to open); `imports` (default Mathlib).
Statements are single Lean terms: comments, string literals, `sorry`, `admit`, `set_option` and unbalanced brackets
are refused, so a statement stays inside the parentheses it is put in.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import secrets
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("proof_audit", ROOT / "world" / "proof_audit.py")
proof_audit = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(proof_audit)

FORMAT = "mathrpg-aphorism-proof/1"
CLOSERS = {c: c for c in ("simp", "simp [*]", "simp_all", "aesop", "exact?", "norm_num", "norm_num [*]", "omega",
                          "linarith", "decide")}
DEFAULT_CLOSERS = ["simp", "aesop", "exact?"]
DEFAULT_BUDGETS = [20000, 200000]
ORDERS = ("left-to-right", "right-to-left")
ID = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_']*(?:\.[A-Za-z_][A-Za-z0-9_']*)*")
WORDS = re.compile(r"(?<![\w.'])(sorry|admit|set_option|maxHeartbeats|maxRecDepth)(?![\w'])")
PAIRS = {")": "(", "]": "[", "}": "{", "⟩": "⟨", "⦄": "⦃", "⟧": "⟦"}
LENGTH = "number of checkpoints (sentences) in a chain that the closer bridges within the heartbeat budget"


class SpecError(Exception):
    def __init__(self, code: str, detail: str):
        super().__init__(detail)
        self.code, self.detail = code, detail


class RunIncomplete(Exception):
    def __init__(self, limit: str | None, detail: str):
        super().__init__(detail)
        self.limit, self.detail = limit, detail


LIMITS = {"checkpoints": 32, "closers": len(CLOSERS), "budgets": 4, "max_budget": 2_000_000, "statement_bytes": 4000,
          "gaps_per_file": 400}


def statement(text, what: str, limits: dict) -> str:
    """One checkpoint's statement as one line, after the refusals."""
    if not isinstance(text, str) or not text.strip():
        raise SpecError("bad_request", f"{what}: the statement must be a non-empty string")
    if len(text.encode("utf-8")) > limits["statement_bytes"]:
        raise SpecError("too_large", f"{what}: the statement is over {limits['statement_bytes']} bytes")
    if "--" in text or "/-" in text:
        raise SpecError("forbidden", f"{what}: comments are not allowed in a statement")
    one = " ".join(text.split())
    code = proof_audit.strip_comments(one)
    m = WORDS.search(code)
    if m:
        raise SpecError("forbidden", f"{what}: `{m.group(1)}` is not allowed in a statement")
    if '"' in one:
        raise SpecError("forbidden", f"{what}: string literals are not allowed in a statement")
    stack = []
    for ch in code:
        if ch in PAIRS.values():
            stack.append(ch)
        elif ch in PAIRS:
            if not stack or stack.pop() != PAIRS[ch]:
                raise SpecError("forbidden", f"{what}: unbalanced brackets")
    if stack:
        raise SpecError("forbidden", f"{what}: unbalanced brackets")
    return one


def load_spec(obj, limits: dict | None = None) -> dict:
    """The validated spec: {id, theorem, checkpoints: [{statement, sentence, source, appended}], closers, budgets,
    orders, opens, imports}."""
    limits = {**LIMITS, **(limits or {})}
    if not isinstance(obj, dict):
        raise SpecError("bad_request", "the spec must be an object")
    sid = obj.get("id", "aphorism-proof")
    if not isinstance(sid, str) or not ID.fullmatch(sid):
        raise SpecError("bad_request", "id must be lower-case letters, digits and dashes")
    theorem = statement(obj.get("theorem"), "theorem", limits)
    raw = obj.get("checkpoints", [])
    if not isinstance(raw, list):
        raise SpecError("bad_request", "checkpoints must be a list")
    cps = []
    for i, c in enumerate(raw, 1):
        if isinstance(c, str):
            c = {"statement": c}
        if not isinstance(c, dict):
            raise SpecError("bad_request", f"checkpoint {i} must be a statement or an object")
        sentence, source = c.get("sentence"), c.get("source")
        for key, val in (("sentence", sentence), ("source", source)):
            if val is not None and (not isinstance(val, str) or len(val) > 2000):
                raise SpecError("bad_request", f"checkpoint {i}: {key} must be a string of at most 2000 characters")
        cps.append({"statement": statement(c.get("statement"), f"checkpoint {i}", limits), "sentence": sentence,
                    "source": source, "appended": False})
    if not cps or cps[-1]["statement"] != theorem:
        cps.append({"statement": theorem, "sentence": None, "source": "the theorem", "appended": True})
    if len(cps) > limits["checkpoints"]:
        raise SpecError("too_large", f"at most {limits['checkpoints']} checkpoints")
    closers = obj.get("closers", DEFAULT_CLOSERS)
    if (not isinstance(closers, list) or not closers or len(closers) > limits["closers"]
            or any(c not in CLOSERS for c in closers) or len(set(closers)) != len(closers)):
        raise SpecError("bad_request", f"closers must be 1 to {limits['closers']} distinct names of {sorted(CLOSERS)}")
    budgets = obj.get("budgets", DEFAULT_BUDGETS)
    if (not isinstance(budgets, list) or not budgets or len(budgets) > limits["budgets"]
            or any(type(b) is not int or not 1 <= b <= limits["max_budget"] for b in budgets)
            or len(set(budgets)) != len(budgets)):
        raise SpecError("bad_request", f"budgets must be 1 to {limits['budgets']} distinct heartbeat counts in "
                                       f"1..{limits['max_budget']}")
    orders = obj.get("orders", list(ORDERS))
    if not isinstance(orders, list) or not orders or any(o not in ORDERS for o in orders) or len(set(orders)) != len(orders):
        raise SpecError("bad_request", f"orders must be a list of {list(ORDERS)}")
    names = {}
    for key, default in (("opens", []), ("imports", ["Mathlib"])):
        val = obj.get(key, default)
        if not isinstance(val, list) or len(val) > 16 or any(not isinstance(n, str) or not NAME.fullmatch(n) for n in val):
            raise SpecError("bad_request", f"{key} must be a list of Lean names")
        names[key] = list(val)
    if not names["imports"]:
        raise SpecError("bad_request", "imports must not be empty")
    return {"id": sid, "theorem": theorem, "checkpoints": cps, "closers": list(closers), "budgets": list(budgets),
            "orders": list(orders), "opens": names["opens"], "imports": names["imports"]}


def read_spec(path: Path, limits: dict | None = None) -> dict:
    import tomllib
    text = Path(path).read_text(encoding="utf-8")
    try:
        obj = json.loads(text) if Path(path).suffix == ".json" else tomllib.loads(text)
    except (ValueError, tomllib.TOMLDecodeError) as error:
        raise SpecError("bad_request", f"{path}: {error}")
    return load_spec(obj, limits)


def gap_line(spec: dict, gap: tuple) -> str:
    closer, budget, hyps, target = gap
    cps = spec["checkpoints"]
    binders = "".join(f" (hyp_{n} : ({cps[h]['statement']}))" for n, h in enumerate(hyps, 1))
    return (f"set_option maxHeartbeats {budget} in example{binders} : ({cps[target]['statement']}) := by "
            f"{CLOSERS[closer]}")


def build_file(spec: dict, gaps: list[tuple], elaborate: bool, nonce: str) -> tuple[str, dict, int]:
    """The Lean source, the map line -> ("gap", gap) | ("elab", index) and the line of the end marker."""
    lines = [f"import {m}" for m in spec["imports"]]
    if spec["opens"]:
        lines.append("open " + " ".join(spec["opens"]))
    where = {}
    if elaborate:
        for i, c in enumerate(spec["checkpoints"]):
            lines.append(f"example : Prop := ({c['statement']})")
            where[len(lines)] = ("elab", i)
    for g in gaps:
        lines.append(gap_line(spec, g))
        where[len(lines)] = ("gap", g)
    lines.append(f'#print "aphorism-proof-end {nonce}"')
    return "\n".join(lines) + "\n", where, len(lines)


def read_messages(messages: list[dict], where: dict, end_line: int, nonce: str) -> dict:
    """Per line of `where`: (True, None) when the line has no error and no sorry warning, else (False, first text)."""
    if not any(m.get("line") == end_line and nonce in (m.get("text") or "") and m.get("severity") == "information"
               for m in messages):
        raise RunIncomplete(None, "Lean did not reach the end of the file")
    bad = {}
    for m in messages:
        sev, text = m.get("severity"), m.get("text") or ""
        if sev == "error" or (sev == "warning" and "sorry" in text):
            bad.setdefault(m.get("line"), " ".join(text.split())[:300])
    return {line: (line not in bad, bad.get(line)) for line in where}


def chain_gaps(chain: list[int], closer: str, budget: int, start: int = 0) -> list[tuple]:
    return [(closer, budget, tuple(chain[:j]), chain[j]) for j in range(start, len(chain))]


def drop_gaps(chain: list[int], c: int, closer: str, budget: int) -> list[tuple]:
    p = chain.index(c)
    return chain_gaps(chain[:p] + chain[p + 1:], closer, budget, p)


def frame_search(n: int, closer: str, budget: int, order: str):
    """A generator: yields the gaps it needs, receives the results (gap -> bool), returns the frame's record."""
    full = list(range(n))
    res = yield chain_gaps(full, closer, budget)
    failed = [g[3] for g in chain_gaps(full, closer, budget) if not res[g]]
    record = {"closer": closer, "tactic": CLOSERS[closer], "budget": budget, "order": order}
    if failed:
        return {**record, "closes": False, "k": None, "chain": None, "dropped": [], "necessity": [],
                "failing_targets": failed}
    chain = full
    pending = full[:-1] if order == "left-to-right" else full[-2::-1]
    dropped = []
    while pending:
        tests = {c: drop_gaps(chain, c, closer, budget) for c in pending}
        res = yield [g for gs in tests.values() for g in gs]
        first = next((c for c in pending if all(res[g] for g in tests[c])), None)
        if first is None:
            break
        chain = [x for x in chain if x != first]
        dropped.append(first)
        pending = pending[pending.index(first) + 1:]
    tests = {c: drop_gaps(chain, c, closer, budget) for c in chain[:-1]}
    res = yield [g for gs in tests.values() for g in gs]
    necessity = [{"checkpoint": c, "necessary": not all(res[g] for g in tests[c])} for c in chain[:-1]]
    necessity.append({"checkpoint": chain[-1], "necessary": True, "theorem": True})
    return {**record, "closes": True, "k": len(chain), "chain": chain, "dropped": dropped, "necessity": necessity,
            "all_necessary": all(x["necessary"] for x in necessity)}


class Gaps:
    """The cache of decided gaps and the Lean runs that decided them."""

    def __init__(self, spec: dict, lean, gaps_per_file: int, should_stop=None, nonce=None):
        self.spec, self.lean = spec, lean
        self.gaps_per_file = gaps_per_file
        self.should_stop = should_stop or (lambda: None)
        self.nonce = nonce or (lambda: secrets.token_hex(8))
        self.results: dict[tuple, bool] = {}
        self.errors: dict[tuple, str] = {}
        self.elaborates: dict[int, bool] = {}
        self.elaboration_errors: dict[int, str] = {}
        self.runs: list[dict] = []

    def ensure(self, gaps: list[tuple]) -> None:
        todo = list(dict.fromkeys(g for g in gaps if g not in self.results))
        first = not self.runs
        if not todo and not first:
            return
        chunks = [todo[i:i + self.gaps_per_file] for i in range(0, len(todo), self.gaps_per_file)] or [[]]
        for i, chunk in enumerate(chunks):
            stop = self.should_stop()
            if stop:
                raise RunIncomplete(stop, "stopped before a Lean run")
            nonce = self.nonce()
            source, where, end = build_file(self.spec, chunk, first and i == 0, nonce)
            out = self.lean(source)
            if not out.get("finished", True):
                raise RunIncomplete(out.get("limit") or "time", "the Lean run did not finish")
            ok = read_messages(out.get("messages", []), where, end, nonce)
            for line, (kind, key) in where.items():
                closes, error = ok[line]
                if kind == "gap":
                    self.results[key] = closes
                    if error:
                        self.errors[key] = error
                else:
                    self.elaborates[key] = closes
                    if error:
                        self.elaboration_errors[key] = error
            self.runs.append({"run": len(self.runs) + 1, "gaps": len(chunk), "seconds": out.get("seconds"),
                              "exit": out.get("exit"), "command": out.get("command"),
                              "source_sha256": hashlib.sha256(source.encode("utf-8")).hexdigest(),
                              **({"source": source} if out.get("keep_source") else {})})


def measure(spec: dict, lean, gaps_per_file: int | None = None, should_stop=None, nonce=None) -> dict:
    """Run every frame (closer × budget × order) in lockstep, one Lean run per round, and return the record."""
    n = len(spec["checkpoints"])
    cache = Gaps(spec, lean, gaps_per_file or LIMITS["gaps_per_file"], should_stop, nonce)
    started = time.monotonic()
    frames = [(c, b, o) for c in spec["closers"] for b in spec["budgets"] for o in spec["orders"]]
    gens = {f: frame_search(n, *f) for f in frames}
    asks = {f: next(g) for f, g in gens.items()}
    done: dict[tuple, dict] = {}
    rounds = 0
    while asks:
        rounds += 1
        cache.ensure([g for gaps in asks.values() for g in gaps])
        nxt = {}
        for f, g in gens.items():
            if f not in asks:
                continue
            try:
                nxt[f] = g.send(cache.results)
            except StopIteration as stop:
                done[f] = stop.value
        asks = nxt
    out_frames = [done[f] for f in frames]
    summary = []
    for c in spec["closers"]:
        for b in spec["budgets"]:
            ks = {fr["order"]: fr["k"] for fr in out_frames if fr["closer"] == c and fr["budget"] == b}
            vals = [k for k in ks.values() if k is not None]
            summary.append({"closer": c, "budget": b, "k_by_order": ks,
                            "spread": [min(vals), max(vals)] if vals else None})
    cps = [{"index": i, **c, "elaborates": cache.elaborates.get(i),
            **({"elaboration_error": cache.elaboration_errors[i]} if i in cache.elaboration_errors else {})}
           for i, c in enumerate(spec["checkpoints"])]
    gaps = [{"closer": g[0], "budget": g[1], "hypotheses": list(g[2]), "target": g[3], "closes": r,
             **({"error": cache.errors[g]} if g in cache.errors else {})} for g, r in cache.results.items()]
    return {"format": FORMAT, "id": spec["id"], "theorem": spec["theorem"], "length": LENGTH,
            "checkpoints": cps, "opens": spec["opens"], "imports": spec["imports"],
            "frames": out_frames, "summary": summary, "gaps": gaps, "rounds": rounds, "runs": cache.runs,
            "seconds": round(time.monotonic() - started, 1),
            "notes": ["k is an upper bound from a greedy merge in the stated order, never a claimed minimum",
                      "every number here comes from the Lean runs listed in runs",
                      "a sentence's faithfulness to its statement is the player's choice and is not judged"]}


def local_lean(folder: Path = ROOT, timeout: float = 1800, run=subprocess.run, wait: bool = True):
    """A runner for `measure`: `lake env lean --json` from the repository, one Lean job at a time on this machine."""
    def lean(source: str) -> dict:
        if wait:
            proof_audit.wait_until_idle(run=run)
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "AphorismProof.lean"
            f.write_text(source, encoding="utf-8", newline="\n")
            cmd = ["lake", "env", "lean", "--json", str(f)]
            t0 = time.monotonic()
            try:
                p = run(cmd, cwd=folder, capture_output=True, text=True, encoding="utf-8", check=False,
                        timeout=timeout)
            except subprocess.TimeoutExpired:
                return {"messages": [], "finished": False, "limit": "time",
                        "seconds": round(time.monotonic() - t0, 1)}
            secs = round(time.monotonic() - t0, 1)
        return {"messages": proof_audit.parse_messages(p.stdout or ""), "finished": True, "exit": p.returncode,
                "seconds": secs, "command": ["lake", "env", "lean", "--json", "AphorismProof.lean"],
                "keep_source": True}
    return lean


def versions(folder: Path = ROOT, run=subprocess.run) -> dict:
    out = {"lean": proof_audit.lean_version(folder, run), "toolchain": None, "mathlib": None}
    try:
        out["toolchain"] = (folder / "lean-toolchain").read_text(encoding="utf-8").strip()
        manifest = json.loads((folder / "lake-manifest.json").read_text(encoding="utf-8"))
        out["mathlib"] = next((p.get("rev") for p in manifest.get("packages", []) if p.get("name") == "mathlib"), None)
    except (OSError, ValueError):
        pass
    return out


def main(argv: list[str]) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("run", help="measure one theorem's aphorism proofs")
    s.add_argument("spec", type=Path)
    s.add_argument("--out", type=Path, help="default lab/results/<id>.json")
    s.add_argument("--dry-run", action="store_true", help="print the first Lean file and do not run Lean")
    s.add_argument("--timeout", type=float, default=1800, help="seconds per Lean run")
    args = ap.parse_args(argv)
    try:
        spec = read_spec(args.spec)
    except SpecError as error:
        print(f"refused ({error.code}): {error.detail}", file=sys.stderr)
        return 2
    if args.dry_run:
        n = len(spec["checkpoints"])
        gaps = [g for c in spec["closers"] for b in spec["budgets"] for g in chain_gaps(list(range(n)), c, b)]
        print(build_file(spec, gaps, True, "dry-run")[0], end="")
        return 0
    if not proof_audit.lean_available():
        print("Lean is not set up here: lake and .lake/packages/mathlib are needed", file=sys.stderr)
        return 2
    try:
        rec = measure(spec, local_lean(timeout=args.timeout))
    except RunIncomplete as error:
        print(f"stopped: {error.detail} ({error.limit or 'no limit'})", file=sys.stderr)
        return 1
    rec["versions"] = versions()
    rec["spec"] = str(args.spec.as_posix())
    out = args.out or ROOT / "lab" / "results" / f"{spec['id']}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rec, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    for row in rec["summary"]:
        print(f"{row['closer']:7} {row['budget']:>8}  k {row['k_by_order']}  spread {row['spread']}")
    print(f"{rec['rounds']} rounds, {len(rec['runs'])} Lean runs, {rec['seconds']} s; wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

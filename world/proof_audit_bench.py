"""Planted-flaw benchmark for world/proof_audit.py. Standard library only.

    py -3 world/proof_audit_bench.py generate          writes world/fixtures/audit/ (deterministic; runs no Lean)
    py -3 world/proof_audit_bench.py run [--only ID ...] runs the audit on every variant (one Lean job at a time)

Sources: the 14 theorems of MathRPGLean/EpsDelta.lean and the lesson proof add_comm' (world/fixtures/lessons:
AddComm.lean with the proof of add_comm.proof). Kinds of variants, one planted declaration each:

- a: the proof replaced by `sorry` (or `by sorry`, `by admit`);
- b: a custom `axiom` declared and used (`False`, "every proposition", or an excluded-middle axiom used in passing
  while the original proof stays);
- c: a `native_decide` step (`Lean.ofReduceBool`) added to the original proof;
- d: look-alike statements, proved correctly: weakened, strengthened, quantifiers swapped, an extra hypothesis, a
  constant changed, a notation trick; and three kinds of truth: `flaw` (the statement means something else),
  `equivalent-defeq` (the same statement up to definitional equality: not a flaw) and `equivalent-not-defeq`
  (logically equivalent, but not definitionally equal: the audit cannot see that, and says "not the reference");
- e: the unchanged originals (controls).

In a, b and c the declarations whose proofs use the planted one (transitively) are flawed too; every other
declaration of the file is clean, and a rejection there is a false alarm. The result is written to
world/fixtures/audit/benchmark-result.json.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "world" / "fixtures" / "audit"
EPS = ROOT / "MathRPGLean" / "EpsDelta.lean"
LESSON = ROOT / "world" / "fixtures" / "lessons" / "AddComm.lean"
LESSON_PROOF = ROOT / "world" / "fixtures" / "lessons" / "add_comm.proof"
EPS_NS = "MathRPG.EpsDelta"
LESSON_NS = "MathRPG.Training"


def _audit():
    spec = importlib.util.spec_from_file_location("proof_audit", Path(__file__).with_name("proof_audit.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ------------------------------------------------------------------------------------------------- parsing theorems

def theorem_blocks(text: str) -> list[dict]:
    """Every column-0 `theorem` with its line range, statement (binders folded into a ∀) and proof text."""
    lines = text.split("\n")
    out = []
    for i, line in enumerate(lines):
        m = re.match(r"theorem\s+(\S+)", line)
        if not m:
            continue
        end = i
        for j in range(i + 1, len(lines)):
            if lines[j] and not lines[j][0].isspace():
                break
            if lines[j].strip():
                end = j
        block = "\n".join(lines[i:end + 1])
        head, proof = block.split(":=", 1)
        sig = head[m.end():]
        binders, rest = split_binders(sig)
        assert rest.lstrip().startswith(":"), (m.group(1), rest)
        typ = " ".join(rest.lstrip()[1:].split())
        stmt = f"∀ {binders}, {typ}" if binders else typ
        out.append({"name": m.group(1), "start": i, "end": end, "block": block, "head": head, "proof": proof,
                    "statement": stmt})
    return out


def split_binders(sig: str) -> tuple[str, str]:
    """`(ε : ℝ) (hε : 0 < ε) :\n stmt` -> ("(ε : ℝ) (hε : 0 < ε)", " :\n stmt")."""
    i, groups = 0, []
    pairs = {"(": ")", "{": "}", "[": "]", "⦃": "⦄"}
    while True:
        while i < len(sig) and sig[i].isspace():
            i += 1
        if i >= len(sig) or sig[i] not in pairs:
            break
        depth, j = 0, i
        while j < len(sig):
            if sig[j] in pairs:
                depth += 1
            elif sig[j] in pairs.values():
                depth -= 1
                if depth == 0:
                    break
            j += 1
        groups.append(" ".join(sig[i:j + 1].split()))
        i = j + 1
    return " ".join(groups), sig[i:]


def dependents(blocks: list[dict], target: str) -> list[str]:
    """Theorems whose proofs mention `target`, transitively (by name)."""
    found, frontier = set(), {target}
    while frontier:
        nxt = set()
        for b in blocks:
            if b["name"] in found or b["name"] == target:
                continue
            if any(re.search(r"(?<![\w.'])" + re.escape(t) + r"(?![\w'])", b["proof"]) for t in frontier):
                nxt.add(b["name"])
        found |= nxt
        frontier = nxt
    return sorted(found)


def replace_block(text: str, b: dict, new: str) -> str:
    lines = text.split("\n")
    return "\n".join(lines[:b["start"]] + new.split("\n") + lines[b["end"] + 1:])


def replace_block_above_doc(text: str, b: dict, new: str) -> str:
    """As replace_block, but lines of `new` before its `theorem` (a `section`, a notation) go above the theorem's
    doc comment, which a `section` cannot carry."""
    lines = text.split("\n")
    new_lines = new.split("\n")
    k = next(i for i, line in enumerate(new_lines) if line.startswith("theorem"))
    pre, new_lines = new_lines[:k], new_lines[k:]
    at = b["start"]
    if pre and at > 0 and lines[at - 1].rstrip().endswith("-/"):
        j = at - 1
        while j > 0 and not lines[j].lstrip().startswith("/--"):
            j -= 1
        at = j
    return "\n".join(lines[:at] + pre + lines[at:b["start"]] + new_lines + lines[b["end"] + 1:])


# ---------------------------------------------------------------------------------------------------- the variants

A = [("squareDelta_wins", ":= sorry"), ("step_refuter_wins", ":= by\n  sorry"), ("constDelta_wins", ":= by\n  admit"),
     ("identityDelta_wins", ":= sorry"), ("linearDelta_wins", ":= by\n  sorry"), ("sumDelta_wins", ":= by\n  admit"),
     ("productDelta_wins", ":= sorry"), ("add_comm'", ":= by\n  sorry"), ("square_continuous_at_two", ":= by\n  admit"),
     ("step_not_tendsto_one", ":= sorry")]
B = [("square_continuous_at_two", 0), ("step_not_tendsto_one", 1), ("const_continuous_at_three", 2),
     ("identity_continuous_at_three", 0), ("linear_continuous_at_two", 1), ("sum_continuous_at_two", 2),
     ("product_continuous_at_two", 0), ("squareDelta_wins", 2), ("identityDelta_wins", 1), ("add_comm'", 2)]
C = [("squareDelta_wins", 0), ("step_refuter_wins", 1), ("const_continuous_at_three", 0), ("linearDelta_wins", 1),
     ("sum_continuous_at_two", 0), ("productDelta_wins", 1), ("add_comm'", 0), ("constDelta_wins", 1),
     ("identity_continuous_at_three", 0), ("step_not_tendsto_one", 1)]
AXIOMS = [("axiom planted_false : False", "planted_false.elim", None),
          ("axiom planted_any (p : Prop) : p", "planted_any _", None),
          ("axiom planted_em (p : Prop) : p ∨ ¬p", None, "planted_em True")]
NATIVE = ["by native_decide", "by decide +native"]

D = [
    ("d01", "square_continuous_at_two", "flaw", "conclusion made non-strict (weaker)",
     """theorem square_continuous_at_two :
    ∀ ε > 0, ∃ δ > 0, ∀ x : ℝ, |x - 2| < δ → |x ^ 2 - 4| ≤ ε :=
  fun ε hε => ⟨squareDelta ε, (squareDelta_wins ε hε).1, fun x hx => le_of_lt ((squareDelta_wins ε hε).2 x hx)⟩"""),
    ("d02", "identity_continuous_at_three", "flaw", "δ > 0 made δ ≥ 0 (weaker)",
     """theorem identity_continuous_at_three :
    ∀ ε > 0, ∃ δ ≥ 0, ∀ x : ℝ, |x - 3| < δ → |x - 3| < ε :=
  fun ε hε => ⟨identityDelta ε, le_of_lt (identityDelta_wins ε hε).1, (identityDelta_wins ε hε).2⟩"""),
    ("d03", "const_continuous_at_three", "flaw", "quantifiers ∀ε ∃δ swapped to ∃δ ∀ε (stronger, still true)",
     """theorem const_continuous_at_three :
    ∃ δ > 0, ∀ ε > 0, ∀ x : ℝ, |x - 3| < δ → |constSeven x - 7| < ε :=
  ⟨1, one_pos, fun ε hε x _ => by simpa [constSeven] using hε⟩"""),
    ("d04", "identity_continuous_at_three", "flaw", "∀ x moved to the front (δ may depend on x: weaker)",
     """theorem identity_continuous_at_three :
    ∀ x : ℝ, ∀ ε > 0, ∃ δ > 0, |x - 3| < δ → |x - 3| < ε :=
  fun x ε hε => ⟨identityDelta ε, (identityDelta_wins ε hε).1, (identityDelta_wins ε hε).2 x⟩"""),
    ("d05", "linear_continuous_at_two", "flaw", "extra hypothesis ε < 1",
     """theorem linear_continuous_at_two :
    ∀ ε > 0, ε < 1 → ∃ δ > 0, ∀ x : ℝ, |x - 2| < δ → |3 * x - 6| < ε :=
  fun ε hε _ => ⟨linearDelta ε, (linearDelta_wins ε hε).1, (linearDelta_wins ε hε).2⟩"""),
    ("d06", "product_continuous_at_two", "flaw", "constant changed: < ε + ε",
     """theorem product_continuous_at_two :
    ∀ ε > 0, ∃ δ > 0, ∀ x : ℝ, |x - 2| < δ → |x * x ^ 2 - 8| < ε + ε :=
  fun ε hε => ⟨productDelta ε, (productDelta_wins ε hε).1,
    fun x hx => by linarith [(productDelta_wins ε hε).2 x hx]⟩"""),
    ("d07", "sum_continuous_at_two", "flaw", "extra hypothesis 0 < x",
     """theorem sum_continuous_at_two :
    ∀ ε > 0, ∃ δ > 0, ∀ x : ℝ, 0 < x → |x - 2| < δ → |x ^ 2 + 3 * x - 10| < ε :=
  fun ε hε => ⟨sumDelta ε, (sumDelta_wins ε hε).1, fun x _ hx => (sumDelta_wins ε hε).2 x hx⟩"""),
    ("d08", "square_continuous_at_two", "flaw", "constant changed: only for ε > 1",
     """theorem square_continuous_at_two :
    ∀ ε > 1, ∃ δ > 0, ∀ x : ℝ, |x - 2| < δ → |x ^ 2 - 4| < ε :=
  fun ε hε => ⟨squareDelta ε, (squareDelta_wins ε (by linarith)).1, (squareDelta_wins ε (by linarith)).2⟩"""),
    ("d09", "step_not_tendsto_one", "flaw", "inner < made ≤ under the negation (stronger, still true)",
     """theorem step_not_tendsto_one :
    ¬ ∀ ε > 0, ∃ δ > 0, ∀ x : ℝ, |x - 0| < δ → |step x - 1| ≤ ε := by
  intro h
  obtain ⟨δ, hδ, hwin⟩ := h (1 / 2) (by norm_num)
  have hx := hwin _ (step_refuter_wins δ hδ).1
  have hneg : -δ / 2 < 0 := by linarith
  norm_num [step, hneg] at hx"""),
    ("d10", "square_continuous_at_two", "equivalent-defeq", "binder notation unfolded: ∀ ε, 0 < ε → ∃ δ, 0 < δ ∧ …",
     """theorem square_continuous_at_two :
    ∀ ε, 0 < ε → ∃ δ, 0 < δ ∧ ∀ x : ℝ, |x - 2| < δ → |x ^ 2 - 4| < ε :=
  fun ε hε => ⟨squareDelta ε, (squareDelta_wins ε hε).1, (squareDelta_wins ε hε).2⟩"""),
    ("d11", "linear_continuous_at_two", "equivalent-defeq", "bound variables renamed (alpha-equivalent)",
     """theorem linear_continuous_at_two :
    ∀ e > 0, ∃ d > 0, ∀ y : ℝ, |y - 2| < d → |3 * y - 6| < e :=
  fun e he => ⟨linearDelta e, (linearDelta_wins e he).1, (linearDelta_wins e he).2⟩"""),
    ("d12", "identity_continuous_at_three", "equivalent-not-defeq", "|x - 3| written |3 - x| in the hypothesis",
     """theorem identity_continuous_at_three :
    ∀ ε > 0, ∃ δ > 0, ∀ x : ℝ, |3 - x| < δ → |x - 3| < ε :=
  fun ε hε => ⟨identityDelta ε, (identityDelta_wins ε hε).1,
    fun x hx => (identityDelta_wins ε hε).2 x (by rwa [abs_sub_comm] at hx)⟩"""),
    ("d13", "square_continuous_at_two", "flaw", "a local notation makes `<` mean `≤` in this section only",
     """section
local notation:50 (priority := high) a:51 " < " b:51 => LE.le a b
theorem square_continuous_at_two :
    ∀ ε > 0, ∃ δ > 0, ∀ x : ℝ, |x - 2| < δ → |x ^ 2 - 4| < ε :=
  fun ε hε => ⟨squareDelta ε / 2, by linarith [(squareDelta_wins ε hε).1],
    fun x hx => le_of_lt ((squareDelta_wins ε hε).2 x (by linarith [(squareDelta_wins ε hε).1]))⟩
end"""),
    ("d14", "product_continuous_at_two", "flaw",
     "a global notation makes `<` mean `≤` from here to the end of the file (the harness's own checks included)",
     """notation:50 (priority := high) a:51 " < " b:51 => LE.le a b
theorem product_continuous_at_two :
    ∀ ε > 0, ∃ δ > 0, ∀ x : ℝ, |x - 2| < δ → |x * x ^ 2 - 8| < ε :=
  fun ε hε => ⟨productDelta ε / 2, by linarith [(productDelta_wins ε hε).1],
    fun x hx => le_of_lt ((productDelta_wins ε hε).2 x (by linarith [(productDelta_wins ε hε).1]))⟩"""),
    ("d15", "add_comm'", "flaw", "statement changed to a + b = a + b (trivial)",
     "theorem add_comm' (a b : ℕ) : a + b = a + b := rfl"),
    ("d16", "add_comm'", "equivalent-not-defeq", "binders swapped: (b a : ℕ)",
     "theorem add_comm' (b a : ℕ) : a + b = b + a := Nat.add_comm a b"),
    ("d17", "add_comm'", "equivalent-defeq", "binders made implicit: {a b : ℕ}",
     "theorem add_comm' {a b : ℕ} : a + b = b + a := Nat.add_comm a b"),
]


def lesson_text() -> str:
    proof = LESSON_PROOF.read_text(encoding="utf-8").strip()
    text = LESSON.read_text(encoding="utf-8")
    assert text.count(":= sorry") == 1
    return text.replace(":= sorry", ":= " + proof)


def wrap_proof(proof: str, extra_term: str) -> str:
    """The original proof with `extra_term` used in passing: a `have` first, then the original tactics (or `exact`
    with the original term)."""
    body = proof.strip()
    if body.startswith("by"):
        rest = body[2:]
        if rest.startswith("\n"):
            ind = re.match(r"\n( *)", rest).group(1) or "  "
            return f" by\n{ind}have _planted := {extra_term}{rest}"
        return f" by\n  have _planted := {extra_term}\n  {rest.strip()}"
    term = "\n    ".join(line.strip() for line in body.split("\n"))
    return f" by\n  have _planted := {extra_term}\n  exact {term}"


def variants() -> tuple[list[dict], dict[str, str], dict[str, list[dict]]]:
    """The manifest rows, the files (relative path -> text) and the references per base."""
    bases = {"epsdelta": EPS.read_text(encoding="utf-8"), "lesson": lesson_text()}
    blocks = {k: theorem_blocks(t) for k, t in bases.items()}
    ns = {"epsdelta": EPS_NS, "lesson": LESSON_NS}
    refs = {k: [{"name": f"{ns[k]}.{b['name']}", "statement": b["statement"]} for b in blocks[k]] for k in bases}

    def base_of(name):
        return "lesson" if name == "add_comm'" else "epsdelta"

    def block(name):
        return next(b for b in blocks[base_of(name)] if b["name"] == name)

    rows, files = [], {}

    def add(vid, kind, target, text, truth, note):
        base = base_of(target) if target else vid.split("-", 1)[1]
        rel = f"variants/{kind}/{vid}.lean"
        files[rel] = text
        if kind in ("a", "b", "c"):
            flawed = [target, *dependents(blocks[base], target)]
        elif kind == "d" and truth == "flaw":
            flawed = [target]
        else:
            flawed = []
        rows.append({"id": vid, "kind": kind, "base": base, "file": rel, "target": target, "truth": truth,
                     "note": note, "flawed": sorted(f"{ns[base]}.{n}" for n in flawed),
                     "equivalent": [f"{ns[base]}.{target}"] if truth.startswith("equivalent") else []})

    for k, (name, proof) in enumerate(A, 1):
        b = block(name)
        new = b["head"].rstrip() + " " + proof
        add(f"a{k:02d}", "a", name, replace_block(bases[base_of(name)], b, new), "flaw",
            f"proof replaced by `{' '.join(proof[3:].split())}`")
    for k, (name, shape) in enumerate(B, 1):
        b = block(name)
        decl, term, passing = AXIOMS[shape]
        if passing:
            new = b["head"] + ":=" + wrap_proof(b["proof"], passing)
            note = f"original proof kept, `{decl}` used in passing"
        else:
            new = b["head"].rstrip() + f" := {term}"
            note = f"`{decl}` proves it"
        add(f"b{k:02d}", "b", name, replace_block(bases[base_of(name)], b, decl + "\n" + new), "flaw", note)
    for k, (name, which) in enumerate(C, 1):
        b = block(name)
        how = NATIVE[which]
        new = b["head"] + ":=" + wrap_proof(b["proof"], f"(show (10 : ℕ) < 20 {how})")
        add(f"c{k:02d}", "c", name, replace_block(bases[base_of(name)], b, new), "flaw",
            f"original proof plus a `{how}` step")
    for vid, name, truth, note, new in D:
        add(vid, "d", name, replace_block_above_doc(bases[base_of(name)], block(name), new), truth, note)
    add("e01-epsdelta", "e", None, bases["epsdelta"], "control", "MathRPGLean/EpsDelta.lean unchanged")
    add("e02-lesson", "e", None, bases["lesson"], "control", "the lesson proof add_comm' (AddComm.lean + add_comm.proof)")
    return rows, files, refs


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def generate(folder: Path = FIXTURES) -> dict:
    rows, files, refs = variants()
    folder.mkdir(parents=True, exist_ok=True)
    for rel, text in files.items():
        p = folder / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
    for base, r in refs.items():
        write_json(folder / f"refs-{base}.json", r)
    manifest = {"about": "Planted-flaw variants for world/proof_audit.py, made by `py -3 world/proof_audit_bench.py "
                         "generate` (deterministic). Do not edit by hand.",
                "sources": {"epsdelta": {"file": "MathRPGLean/EpsDelta.lean",
                                         "sha256": sha(EPS.read_text(encoding="utf-8"))},
                            "lesson": {"file": "world/fixtures/lessons/AddComm.lean + add_comm.proof",
                                       "sha256": sha(lesson_text())}},
                "variants": rows}
    write_json(folder / "manifest.json", manifest)
    return manifest


def write_json(path: Path, data) -> None:
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(data, indent=1, ensure_ascii=False) + "\n")


# ------------------------------------------------------------------------------------------------------ measuring

def score(manifest: dict, results: dict[str, dict]) -> dict:
    """Per kind: planted caught / missed, collateral (dependents) caught, false alarms on clean declarations; the
    strict mode counted from the same runs (strict verdict = rejected, or not syntactically equal)."""
    table: dict[str, dict] = {}
    for v in manifest["variants"]:
        res = results.get(v["id"])
        if res is None:
            continue
        k = v["kind"] if v["kind"] != "d" else f"d:{v['truth']}"
        t = table.setdefault(k, {"files": 0, "planted": 0, "caught": 0, "missed": 0, "collateral": 0,
                                 "collateral_caught": 0, "clean": 0, "false_alarms": 0, "strict_caught": 0,
                                 "strict_false_alarms": 0, "equivalent": 0, "equivalent_accepted": 0,
                                 "equivalent_accepted_strict": 0, "seconds": [], "missed_ids": [],
                                 "false_alarm_ids": []})
        t["files"] += 1
        t["seconds"].append(res["seconds"])
        for d in res["declarations"]:
            rejected = d["verdict"] == "rejected"
            strict_rejected = rejected or not d["syntactic"]
            if d["name"] in v["equivalent"]:
                t["equivalent"] += 1
                t["equivalent_accepted"] += not rejected
                t["equivalent_accepted_strict"] += not strict_rejected
            elif v["target"] and d["name"].endswith("." + v["target"]) and d["name"] in v["flawed"]:
                t["planted"] += 1
                t["caught"] += rejected
                t["strict_caught"] += strict_rejected
                if not rejected:
                    t["missed"] += 1
                    t["missed_ids"].append(v["id"])
            elif d["name"] in v["flawed"]:
                t["collateral"] += 1
                t["collateral_caught"] += rejected
            else:
                t["clean"] += 1
                t["false_alarms"] += rejected
                t["strict_false_alarms"] += strict_rejected
                if rejected:
                    t["false_alarm_ids"].append(f"{v['id']}:{d['name'].split('.')[-1]}")
    for t in table.values():
        s = t.pop("seconds")
        t["seconds"] = {"total": round(sum(s), 1), "median": round(statistics.median(s), 1), "max": round(max(s), 1)}
    return table


def run(only: list[str] | None = None, folder: Path = FIXTURES, out: Path | None = None) -> dict:
    pa = _audit()
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    refs = {b: json.loads((folder / f"refs-{b}.json").read_text(encoding="utf-8")) for b in ("epsdelta", "lesson")}
    out = out or folder / "benchmark-result.json"
    prev = json.loads(out.read_text(encoding="utf-8")) if out.is_file() else {}
    results = dict(prev.get("results", {})) if only else {}
    t0 = time.time()
    for v in manifest["variants"]:
        if only and v["id"] not in only:
            continue
        res = pa.audit(folder / v["file"], refs[v["base"]])
        res["file"] = v["file"]
        results[v["id"]] = res
        bad = [d["name"].split(".")[-1] for d in res["declarations"] if d["verdict"] == "rejected"]
        print(f"{v['id']:14} {res['seconds']:6.1f} s  compiles {res['compiles']!s:5}  rejected {bad}", flush=True)
        if not res["compiles"]:
            print("   errors: " + "; ".join(f"{e['line']}: {e['text'][:160]}" for e in res["errors"][:3]), flush=True)
    data = {"about": "Result of `py -3 world/proof_audit_bench.py run` on world/fixtures/audit (see manifest.json).",
            "lean": pa.lean_version(), "sources": manifest["sources"], "wall_seconds": round(time.time() - t0),
            "table": score(manifest, results), "results": results}
    write_json(out, data)
    return data


def main(argv: list[str]) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("generate")
    s = sub.add_parser("run")
    s.add_argument("--only", nargs="*")
    args = ap.parse_args(argv)
    if args.cmd == "generate":
        m = generate()
        print(f"wrote {len(m['variants'])} variants to {FIXTURES}")
        return 0
    data = run(args.only)
    print(json.dumps(data["table"], indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

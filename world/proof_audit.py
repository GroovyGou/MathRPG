"""Proof audit: does a machine-made Lean file prove exactly the statements we asked for, on the standard axioms only?
Standard library only.

    py -3 world/proof_audit.py audit FILE.lean --refs REFS.json [--strict] [--out OUT.json]

REFS.json is a list of {"name": "<full declaration name>", "statement": "<Lean source of the expected statement>"}.
A statement with binders is written as a `∀` (`∀ (ε : ℝ) (hε : 0 < ε), …`); it may use the file's own definitions.

How it works. The file is copied, unchanged, into a temporary *harness* with two additions, and the harness is run
once with `lake env lean --json` from the repository root (one Lean job):

- a **pinned prelude** right after the import block: `def ProofAuditHarness.refN : Prop := <statement>` for every
  reference. It is elaborated before any command of the file, so the file's notations, macros and instances cannot
  change what the reference means. A reference that needs the file's own names cannot be pinned (Lean reports an
  unknown identifier there); its pinned check is then `unavailable`, not failed.
- **checks** after the file, one per line, so every Lean message maps back to one check:
  `#print axioms N`; `example : <statement> := @N` (the declaration's type is definitionally equal to the
  reference, at default transparency, as the elaborator decides); `example : ProofAuditHarness.refN := @N` (the
  same against the pinned reference); `#guard_expr (type_of% @N) =ₛ (<statement>)` (strict: the two elaborated
  expressions are the same term, binder names aside).

A declaration is **accepted** when the file compiles without errors, its axioms are within propext,
Classical.choice and Quot.sound, no `sorry` warning falls inside it, the definitional-equality check holds against
the pinned reference (or, when that is unavailable, against the reference elaborated after the file; a pinned pass
with a post-file failure is kept as a note: the file changed what the reference's notation means), the file runs no metaprogram that could bypass the kernel (lint below) and, with
`--strict`, the syntactic check holds too. Otherwise it is **rejected** and every reason is listed.

Lint (source text, comments removed). `bypass`: tokens that run code or switch checks off in the elaborator
(`debug.skipKernelTC`, `addDeclWithoutChecking`, `modifyEnv`, `setEnv`, `run_cmd`, `run_elab`, `run_meta`, `elab`,
`#eval`, `implemented_by`, `extern`); then the elaborator's own answers (axioms, types) are not trusted and every
declaration of the file is rejected. `meaning`: notations, macros, syntax and instances defined in the file; they are
reported only (the pinned prelude covers references that use Mathlib names alone).

What this does not do: it trusts the elaborator and the kernel of this Lean (re-check a built module with
world/recheck.py); a reference that uses the file's own definitions is compared against those definitions as the
file states them, so a changed definition with an unchanged statement passes the statement check (pin definitions
by listing them as references with their own statements, or keep definitions in a separate checked module).
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STANDARD = ("propext", "Classical.choice", "Quot.sound")
NAME_RE = re.compile(r"[^\W\d][\w'!?]*(?:\.[^\W\d][\w'!?]*)*")
HARNESS_NS = "ProofAuditHarness"

BYPASS = ["debug.skipKernelTC", "addDeclWithoutChecking", "modifyEnv", "setEnv", "run_cmd", "run_elab", "run_meta",
          "elab", "#eval", "implemented_by", "extern"]
MEANING = ["notation", "infix", "infixl", "infixr", "prefix", "postfix", "macro", "macro_rules", "syntax", "instance"]


# ------------------------------------------------------------------------------------------------------ one Lean job

def lean_jobs_running(run=subprocess.run) -> list[str]:
    """Other lean.exe / lake.exe processes on this machine (Windows `tasklist`; `pgrep` elsewhere)."""
    found = []
    for image in ("lean", "lake"):
        if sys.platform == "win32":
            p = run(["tasklist", "/FI", f"IMAGENAME eq {image}.exe", "/NH", "/FO", "CSV"], capture_output=True,
                    text=True, check=False)
            found += [line.split(",")[1].strip('"') + f" {image}.exe" for line in (p.stdout or "").splitlines()
                      if line.lower().startswith(f'"{image}.exe"')]
        else:
            p = run(["pgrep", "-x", image], capture_output=True, text=True, check=False)
            found += [f"{pid} {image}" for pid in (p.stdout or "").split()]
    return found


def wait_until_idle(max_wait: float = 3600, poll: float = 15, run=subprocess.run, sleep=time.sleep,
                    log=print) -> float:
    """Block until no other Lean or Lake job runs (one Lean job at a time on this machine). Returns seconds waited;
    raises TimeoutError after `max_wait`."""
    waited = 0.0
    while True:
        others = lean_jobs_running(run)
        if not others:
            return waited
        if waited >= max_wait:
            raise TimeoutError(f"other Lean jobs still running after {waited:.0f} s: {', '.join(others)}")
        if waited == 0:
            log(f"waiting: other Lean jobs are running ({', '.join(others)})")
        sleep(poll)
        waited += poll


def lean_version(folder: Path = ROOT, run=subprocess.run) -> str | None:
    p = run(["lake", "env", "lean", "--version"], cwd=folder, capture_output=True, text=True, check=False)
    return (p.stdout or "").strip() or None


def lean_available(folder: Path = ROOT) -> bool:
    return shutil.which("lake") is not None and (folder / ".lake" / "packages" / "mathlib").is_dir()


# ------------------------------------------------------------------------------------------------------ the source

def strip_comments(text: str) -> str:
    """Lean source with comments and string literals blanked (newlines kept, so line numbers stay)."""
    out, i, n, depth = [], 0, len(text), 0
    while i < n:
        c = text[i]
        if depth == 0 and text.startswith("--", i):
            j = text.find("\n", i)
            j = n if j < 0 else j
            out.append(" " * (j - i))
            i = j
        elif text.startswith("/-", i):
            depth += 1
            out.append("  ")
            i += 2
        elif depth and text.startswith("-/", i):
            depth -= 1
            out.append("  ")
            i += 2
        elif depth:
            out.append("\n" if c == "\n" else " ")
            i += 1
        elif c == '"':
            j = i + 1
            while j < n and text[j] != '"':
                j += 2 if text[j] == "\\" else 1
            seg = text[i:j + 1]
            out.append("".join("\n" if ch == "\n" else " " for ch in seg))
            i = j + 1
        else:
            out.append(c)
            i += 1
    return "".join(out)


def lint(text: str) -> list[dict]:
    """Bypass and meaning tokens, with their lines."""
    code = strip_comments(text)
    found = []
    for kind, words in (("bypass", BYPASS), ("meaning", MEANING)):
        for w in words:
            rx = re.compile(r"(?<![\w.'#])" + re.escape(w) + r"(?![\w'])")
            for m in rx.finditer(code):
                found.append({"kind": kind, "token": w, "line": code.count("\n", 0, m.start()) + 1})
    return sorted(found, key=lambda f: (f["line"], f["token"]))


def import_end(text: str) -> int:
    """Index of the line after the last `import` line (0 when there is none)."""
    last = 0
    for i, line in enumerate(strip_comments(text).splitlines()):
        if re.match(r"\s*import\s", line):
            last = i + 1
    return last


DECL_RE = re.compile(r"^(?:@\[[^\]]*\]\s*)?(?:(?:private|protected|noncomputable|nonrec|partial|unsafe)\s+)*"
                     r"(theorem|lemma|def|abbrev|instance|axiom|opaque|example)\s+([^\s(:{\[]+)", re.MULTILINE)


def declaration_spans(text: str) -> dict[str, tuple[int, int]]:
    """Short name -> (first line, last line) of each top-level declaration (1-based; up to the next column-0 line)."""
    code = strip_comments(text)
    lines = code.splitlines()
    spans = {}
    for m in DECL_RE.finditer(code):
        start = code.count("\n", 0, m.start())
        end = start
        for j in range(start + 1, len(lines)):
            if lines[j] and not lines[j][0].isspace():
                break
            if lines[j].strip():
                end = j
        spans[m.group(2).split(".")[-1]] = (start + 1, end + 1)
    return spans


# ------------------------------------------------------------------------------------------------------ the harness

def one_line(statement: str) -> str:
    if "--" in statement or "/-" in statement:
        raise ValueError("a reference statement must not contain comments")
    return " ".join(statement.split())


def check_refs(refs: list[dict]) -> list[dict]:
    out = []
    for r in refs:
        name, stmt = r.get("name"), r.get("statement")
        if not isinstance(name, str) or not NAME_RE.fullmatch(name):
            raise ValueError(f"{name!r} is not a declaration name")
        if not isinstance(stmt, str) or not stmt.strip():
            raise ValueError(f"{name}: empty statement")
        out.append({"name": name, "statement": one_line(stmt)})
    return out


def namespace_of(name: str) -> str:
    return name.rsplit(".", 1)[0] if "." in name else ""


def harness(text: str, refs: list[dict]) -> tuple[str, dict[int, tuple[int, str]], int, int]:
    """The harness text, the map line -> (reference index, check), the line where the prelude starts (1-based) and
    the number of prelude lines."""
    refs = check_refs(refs)
    lines = text.splitlines()
    at = import_end(text)
    prelude = [f"-- proof_audit: pinned references (before the file's own commands)"]
    checks: dict[int, tuple[int, str]] = {}
    for i, r in enumerate(refs):
        checks[at + len(prelude) + 1] = (i, "pinned_ref")
        prelude.append(f"def {HARNESS_NS}.ref{i} : Prop := {r['statement']}")
    body = lines[:at] + prelude + lines[at:]
    tail = ["", "-- proof_audit: checks (generated)", "set_option autoImplicit false"]
    for i, r in enumerate(refs):
        n, ns = r["name"], namespace_of(r["name"])
        opener = f"open {ns} in " if ns else ""
        for check, cmd in (("axioms", f"#print axioms {n}"),
                           ("defeq", f"{opener}example : {r['statement']} := @{n}"),
                           ("defeq_pinned", f"example : {HARNESS_NS}.ref{i} := @{n}"),
                           ("syntactic", f"{opener}#guard_expr (type_of% @{n}) =ₛ ({r['statement']})")):
            tail.append(cmd)
            checks[len(body) + len(tail)] = (i, check)
    return "\n".join(body + tail) + "\n", checks, at + 1, len(prelude)


def parse_messages(stdout: str) -> list[dict]:
    """`lean --json` prints one JSON object per message; other lines (a crash, a plain message) are kept as errors."""
    msgs = []
    for line in stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            m = json.loads(line)
        except ValueError:
            msgs.append({"severity": "error", "line": None, "text": line})
            continue
        if not isinstance(m, dict):
            continue
        pos = m.get("pos") or {}
        msgs.append({"severity": m.get("severity", "error"), "line": pos.get("line"), "text": m.get("data", "")})
    return msgs


AXIOMS_RE = re.compile(r"depends on axioms:\s*\[(.*)\]", re.DOTALL)


def parse_axioms(text: str) -> list[str] | None:
    if "does not depend on any axioms" in text:
        return []
    m = AXIOMS_RE.search(text)
    if not m:
        return None
    return [a.strip() for a in m.group(1).replace("\n", " ").split(",") if a.strip()]


def classify_axiom(a: str) -> str:
    if a == "sorryAx":
        return "sorry"
    if a in ("Lean.ofReduceBool", "Lean.ofReduceNat", "Lean.trustCompiler") or "_native" in a:
        return "native"
    return "custom"


def judge(text: str, refs: list[dict], messages: list[dict], checks: dict[int, tuple[int, str]],
          prelude_at: int, prelude_len: int, strict: bool = False) -> dict:
    """The verdicts from the harness's messages."""
    refs = check_refs(refs)
    original_lines = len(text.splitlines())

    def original_line(h: int | None) -> int | None:
        """Harness line -> line of the audited file (None for a harness line)."""
        if h is None:
            return None
        if h < prelude_at:
            return h
        if h < prelude_at + prelude_len:
            return None
        o = h - prelude_len
        return o if o <= original_lines else None

    per = [{"axioms_msgs": [], "errors": {c: [] for c in ("axioms", "defeq", "defeq_pinned", "syntactic", "pinned_ref")}}
           for _ in refs]
    file_errors, sorry_lines, other = [], [], []
    for m in messages:
        hit = checks.get(m["line"]) if m["line"] is not None else None
        if hit:
            i, check = hit
            if m["severity"] == "error":
                per[i]["errors"][check].append(m["text"])
            elif check == "axioms":
                per[i]["axioms_msgs"].append(m["text"])
            continue
        o = original_line(m["line"])
        if m["severity"] == "error":
            if o is None and m["line"] is not None:
                other.append(m)   # an error in the harness outside a check line: a harness bug, reported
            file_errors.append({"line": o, "text": m["text"][:500]})
        elif m["severity"] == "warning" and re.search(r"declaration uses .sorry.", m["text"]) and o is not None:
            sorry_lines.append(o)
    lints = lint(text)
    bypass = sorted({f["token"] for f in lints if f["kind"] == "bypass"})
    spans = declaration_spans(text)
    decls = []
    for i, r in enumerate(refs):
        p = per[i]
        reasons = []
        axioms = None
        for t in p["axioms_msgs"]:
            axioms = parse_axioms(t)
            if axioms is not None:
                break
        if p["errors"]["axioms"]:
            reasons.append("declaration not found: " + p["errors"]["axioms"][0].splitlines()[0][:200])
        elif axioms is None:
            reasons.append("no `#print axioms` answer")
        extra = sorted(a for a in axioms or [] if a not in STANDARD)
        for a in extra:
            reasons.append({"sorry": "uses sorry (sorryAx)", "native": f"uses native code ({a}: native_decide)",
                            "custom": f"rests on the non-standard axiom {a}"}[classify_axiom(a)])
        short = r["name"].split(".")[-1]
        span = spans.get(short)
        sorry_here = [s for s in sorry_lines if span and span[0] <= s <= span[1]]
        if sorry_here and "uses sorry (sorryAx)" not in reasons:
            reasons.append(f"sorry warning at line {sorry_here[0]}")
        defeq = not p["errors"]["defeq"]
        notes = []
        if p["errors"]["pinned_ref"]:
            pinned = "unavailable"
            if not defeq:
                reasons.append("type is not definitionally equal to the reference statement")
        else:
            # the pinned reference means what we asked for, whatever the file does to notation: it decides
            pinned = not p["errors"]["defeq_pinned"]
            if not pinned:
                reasons.append("type is not definitionally equal to the pinned reference (elaborated before the file)")
            elif not defeq:
                notes.append("the reference elaborated after the file differs from the pinned one: the file changes "
                             "what the reference's notation or names mean")
        syntactic = not p["errors"]["syntactic"]
        if strict and not syntactic:
            reasons.append("type is not syntactically equal to the reference statement (strict mode)")
        if bypass:
            reasons.append("the file uses " + ", ".join(bypass) + ": its elaborator results are not trusted here")
        if file_errors:
            reasons.append(f"the file has {len(file_errors)} error(s)")
        decls.append({"name": r["name"], "axioms": axioms, "nonstandard_axioms": extra,
                      "sorry": "sorryAx" in extra or bool(sorry_here), "defeq": defeq, "defeq_pinned": pinned,
                      "syntactic": syntactic, "verdict": "rejected" if reasons else "accepted", "reasons": reasons, "notes": notes,
                      "check_errors": {k: [e.splitlines()[0][:300] for e in v] for k, v in p["errors"].items() if v}})
    return {"compiles": not file_errors, "errors": file_errors[:20], "harness_errors": [m["text"][:300] for m in other],
            "sorry_warnings": sorted(set(sorry_lines)), "lint": lints, "strict": strict, "declarations": decls,
            "accepted": sum(1 for d in decls if d["verdict"] == "accepted"),
            "rejected": sum(1 for d in decls if d["verdict"] == "rejected")}


def audit(path: Path, refs: list[dict], strict: bool = False, folder: Path = ROOT, timeout: float | None = 1800,
          run=subprocess.run, wait=True) -> dict:
    """Audit one Lean file against its references (one `lake env lean --json` run)."""
    text = Path(path).read_text(encoding="utf-8")
    refs = check_refs(refs)
    h, checks, at, plen = harness(text, refs)
    waited = wait_until_idle(run=run) if wait else 0.0
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / "ProofAuditHarness.lean"
        f.write_text(h, encoding="utf-8", newline="\n")
        t0 = time.time()
        try:
            proc = run(["lake", "env", "lean", "--json", str(f)], cwd=folder, capture_output=True, text=True,
                       encoding="utf-8", check=False, timeout=timeout)
            out, code = (proc.stdout or "") + "\n" + (proc.stderr or ""), proc.returncode
        except subprocess.TimeoutExpired:
            out, code = '{"severity":"error","pos":null,"data":"lean timed out"}', None
        secs = time.time() - t0
    res = judge(text, refs, parse_messages(out), checks, at, plen, strict)
    return {"file": str(path), "exit": code, "seconds": round(secs, 1), "waited_seconds": round(waited), **res}


# ------------------------------------------------------------------------------------------------------------ CLI

def main(argv: list[str]) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("audit")
    s.add_argument("file", type=Path)
    s.add_argument("--refs", type=Path, required=True)
    s.add_argument("--strict", action="store_true")
    s.add_argument("--out", type=Path)
    args = ap.parse_args(argv)
    refs = json.loads(args.refs.read_text(encoding="utf-8"))
    res = audit(args.file, refs, args.strict)
    text = json.dumps(res, indent=1, ensure_ascii=False) + "\n"
    if args.out:
        args.out.write_text(text, encoding="utf-8", newline="\n")
    for d in res["declarations"]:
        print(f"{d['verdict']:9} {d['name']}" + (": " + "; ".join(d["reasons"]) if d["reasons"] else ""))
    print(f"compiles {res['compiles']}; {res['accepted']} accepted, {res['rejected']} rejected; {res['seconds']} s")
    return 0 if res["rejected"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

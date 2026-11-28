"""Re-check this repository's own built Lean modules with `leanchecker` and keep a record (manifesto §15).
Standard library only.

    py -3 world/recheck.py [MODULE ...] [--fresh] [--out world/data/recheck.json]
    py -3 world/recheck.py status          which records still match the built .olean files

Default modules: the leaf modules MathRPGLean.EpsDelta and MathRPGLean.Basic. The root module `MathRPGLean` (imports
only) is left out: on this machine leanchecker of Lean 4.36.0 crashes on it with an access violation (exit
3221225477, twice, 28.11.2026; `import MathRPGLean` itself works); not investigated. For each one it runs `lake env leanchecker <Module>` from the
repository root (world/trust.py `recheck`: argv only, no shell) and records the module, the Lean version, the exit
code, the time, and the SHA-256 of the module's .olean (`.lake/build/lib/lean/<Module>.olean`) and of its .lean
source. The records go to world/data/recheck.json. Before each run it waits until no other Lean or Lake job runs.

What leanchecker re-checks: it loads the compiled module (.olean) and replays its declarations through Lean's kernel
again, in a process of its own that runs none of the elaborator, tactics or metaprograms that made them. Without
`--fresh` the module's imports are taken as they are stored; with `--fresh` every import is replayed too (for
MathRPGLean.EpsDelta that is all of Mathlib: much slower). So it catches a declaration that reached the .olean without
a sound kernel check (a metaprogram writing to the environment directly, `debug.skipKernelTC`, a corrupted file).

What it does not re-check: it is the same kernel implementation (the C++ kernel of this Lean version), so a bug in
that kernel would pass twice. It checks the .olean, not the .lean source: a record is current only while both
hashes match (`status`). It says nothing about whether a statement means what we want (world/proof_audit.py) or
which axioms a proof uses (`#print axioms`). A truly independent check needs another implementation of Lean's type
theory (an external checker such as nanoda or lean4lean, reading an export of the environment): future work, not
installed here.

States. `ok`: exit 0. `rejected`: a non-zero exit with a kernel error in the output (the kernel refused a
declaration). `checker-crashed`: a non-zero exit with no kernel error message (an access violation, a segfault, a
missing file): the checker said nothing about the declarations, so it is not a rejection. `no-olean`: the module is
not built. `result` stays "ok" or "failed" for world/trust.py; only `ok` and `rejected` records are used.

Coverage. A record vouches for the declarations of its own module only: `MathRPGLean` would not cover
`MathRPGLean.EpsDelta` (`covers`). world/dominion.py reads the current records with this rule: a place whose
module has an `ok` record is kernel "rechecked", one with a `rejected` record "failed"; a crashed record counts as
"not rechecked".
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MODULES = ["MathRPGLean.EpsDelta", "MathRPGLean.Basic"]
KERNEL_ERROR = re.compile(r"\(kernel\)|kernel (?:error|exception)|declaration type mismatch|type checker", re.IGNORECASE)
USED_STATES = ("ok", "rejected")
OUT = ROOT / "world" / "data" / "recheck.json"


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(f"{name}.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def module_path(module: str) -> Path:
    return Path(*module.split("."))


def olean(module: str, folder: Path = ROOT) -> Path:
    return folder / ".lake" / "build" / "lib" / "lean" / module_path(module).with_suffix(".olean")


def source(module: str, folder: Path = ROOT) -> Path:
    return folder / module_path(module).with_suffix(".lean")


def sha256(path: Path) -> str | None:
    if not path.is_file():
        return None
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def state_of(exit_code: int | None, output: list[str]) -> str:
    """ok, rejected (the kernel refused something) or checker-crashed (non-zero exit, no kernel error message)."""
    if exit_code == 0:
        return "ok"
    if any(KERNEL_ERROR.search(line) for line in output):
        return "rejected"
    return "checker-crashed"


def covers(record: dict, module: str) -> bool:
    """A record covers its own module only (a `--fresh` replay covers every module of the environment it loaded)."""
    if not module or module == "(this file)":
        return False
    return bool(record.get("fresh")) or module == record.get("module")


def usable(record: dict) -> bool:
    """A record that says something about the kernel: ok or rejected; a crashed or not-run checker says nothing."""
    st = record.get("state")
    if st is None:      # an older record (world/trust.py): a failure without a kernel message is a crash too
        st = "ok" if record.get("result") == "ok" else state_of(record.get("exit", 1), record.get("tail") or [])
    return st in USED_STATES


def recheck_one(module: str, folder: Path = ROOT, fresh: bool = False, run=None, trust=None) -> dict:
    """One leanchecker run, as world/trust.py records it, plus the hashes of the .olean and the source."""
    trust = trust or _load("trust")
    kw = {"run": run} if run else {}
    before = sha256(olean(module, folder))
    r = trust.recheck("mathrpg-lean", module, folder=folder, fresh=fresh, **kw)
    after = sha256(olean(module, folder))
    rel = olean(module, folder)
    r.update({"olean": rel.relative_to(folder).as_posix() if rel.is_relative_to(folder) else str(rel),
              "olean_sha256": after, "source_sha256": sha256(source(module, folder))})
    r["state"] = state_of(r["exit"], r.get("tail") or [])
    if before != after:
        r["state"] = "checker-crashed"
        r["note"] = "the .olean changed during the re-check"
    if after is None:
        r["state"] = "no-olean"
        r["note"] = "no .olean: build the module first (lake build)"
    r["result"] = "ok" if r["state"] == "ok" else "failed"
    return r


def recheck(modules: list[str] | None = None, folder: Path = ROOT, fresh: bool = False, out: Path | None = OUT,
            run=None, wait=None, trust=None) -> dict:
    """Re-check each module (one Lean job at a time) and write the records to `out`."""
    wait = wait or _load("proof_audit").wait_until_idle
    records = []
    for m in modules or DEFAULT_MODULES:
        wait()
        r = recheck_one(m, folder, fresh, run, trust)
        records.append(r)
        print(f"recheck {r['checker']} on {m}{' (fresh)' if fresh else ''}: {r['state']} (exit {r['exit']}, "
              f"{r['seconds']} s, olean {str(r['olean_sha256'])[:12]})", flush=True)
    data = {"about": "Records of `py -3 world/recheck.py`: leanchecker replays of this repository's own modules. "
                     "A record counts only while olean_sha256 and source_sha256 match the files (world/recheck.py "
                     "status). See the module header of world/recheck.py for what it does and does not re-check.",
            "records": records}
    if out is not None:
        out.parent.mkdir(parents=True, exist_ok=True)
        with open(out, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(data, indent=1, ensure_ascii=False) + "\n")
    return data


def current_records(path: Path = OUT, folder: Path = ROOT) -> list[dict]:
    """The records whose .olean and source still match the files on disk (stale ones are left out)."""
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return []
    out = []
    for r in data.get("records", []) if isinstance(data, dict) else []:
        m = r.get("module")
        if not isinstance(m, str) or not r.get("olean_sha256"):
            continue
        if sha256(olean(m, folder)) == r["olean_sha256"] and sha256(source(m, folder)) == r.get("source_sha256"):
            out.append(r)
    return out


def main(argv: list[str]) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("modules", nargs="*", help=f"modules (default {' '.join(DEFAULT_MODULES)}), or `status`")
    ap.add_argument("--fresh", action="store_true", help="replay every import too (slow)")
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args(argv)
    if args.modules == ["status"]:
        cur = {r["module"] for r in current_records(args.out)}
        data = json.loads(args.out.read_text(encoding="utf-8")) if args.out.is_file() else {"records": []}
        for r in data["records"]:
            print(f"{r['module']}: {r.get('state', r['result'])}, {'current' if r['module'] in cur else 'STALE (rebuilt or edited)'}")
        return 0
    trust = _load("trust")
    for m in args.modules:
        if not trust.MODULE_RE.fullmatch(m):
            print(f"recheck: {m!r} is not a module name", file=sys.stderr)
            return 2
    data = recheck(args.modules or None, fresh=args.fresh, out=args.out, trust=trust)
    return 0 if all(r["state"] == "ok" for r in data["records"]) else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

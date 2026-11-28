"""The trust ledger: what "proved" means for every place on the map (MR-0010; records/design/mathrpg/raid-and-entry.md
§2.2). Standard library only.

    py -3 world/trust.py ledger <world> --edges E.tsv --modules M.tsv [--recheck R.json ...] [--out rank/<world>-trust.json]
    py -3 world/trust.py recheck <world> --module Mathlib [--fresh] [--checker leanchecker] [--checker-version V] [--in DIR] [--out JSON]
    py -3 world/trust.py modules <out.tsv> [names ...]          runs MathRank.lean's `#place_modules` (four columns)
    py -3 world/trust.py annotate <scene.json|.html|data.js> <trust.json> <out>

A place is **land** only when three things hold:

1. **Kernel**: its module was re-checked by an independent replay (`leanchecker`, shipped with the Lean toolchain since lean4checker moved into Lean), not only by the build that made it.
2. **Axioms**: it rests on `propext`, `Quot.sound` and `Classical.choice` at most. `sorryAx`, `Lean.ofReduceBool`
   (`native_decide`), `Lean.trustCompiler` and project axioms (FLT's `knownin1980s`) are scaffolding, never land.
3. Nothing it stands on fails 1 or 2. Otherwise it is **assumed**.

`ledger` reads MathRank.lean's `#place_edges` (stands on) and `#place_modules` (module, direct flags and, in the
fourth column, the transitive axioms) and writes one entry per place: `kernel` (rechecked, failed, not rechecked),
`axioms` (the transitive list, when the TSV has it), `assumed`, `reason` (why yes, or why no) and, for an assumed
place, `first_assumption` (the nearest place that is itself a source: flagged, scaffolding or failed) with `steps`.
A three-column modules TSV (before MR-0010) still works: then only the direct flags are propagated.

A source is a place with a direct flag, or whose own axioms go beyond the three while nothing it stands on does
(scaffolding reached through auxiliary declarations, or the place is itself a project axiom), or whose kernel
re-check failed. An axiom declared in Lean's own core (`sorryAx` in Init.Prelude) is bedrock, not a place of the
world, and is left out of the ledger.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LAND = ("propext", "Quot.sound", "Classical.choice")
NATIVE = ("Lean.ofReduceBool", "Lean.ofReduceNat")
CORE_MODULES = ("Init", "Lean", "Std")
MODULE_RE = re.compile(r"[^\W\d][\w'!?]*(?:\.[^\W\d][\w'!?]*)*")
SCENE_LINE = re.compile(r"^((?:const S|window\.MATHRPG) = )(.+);$", re.MULTILINE)


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(f"{name}.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


fractal = _load("fractal")


# ----------------------------------------------------------------------------------------------------------- reading

def read_modules(path: str | Path) -> dict[str, dict]:
    """name -> {module, flags, axioms}; `axioms` is None for a three-column TSV."""
    rows = {}
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 2 or not parts[0]:
                continue
            rows[parts[0]] = {"module": parts[1],
                              "flags": [f for f in (parts[2] if len(parts) > 2 else "").split(",") if f],
                              "axioms": [a for a in parts[3].split(",") if a] if len(parts) > 3 else None}
    return rows


def is_native(axiom: str) -> bool:
    """`Lean.ofReduceBool`, or the auxiliary axiom newer Lean versions make for each `native_decide`."""
    return axiom in NATIVE or "._native." in axiom or axiom.startswith("_native.")


def label(axiom: str) -> str:
    """How a scaffolding axiom is named in a reason."""
    if axiom == "sorryAx":
        return "sorry"
    if is_native(axiom):
        return f"native_decide ({axiom})"
    if axiom == "Lean.trustCompiler":
        return "trustCompiler (Lean.trustCompiler)"
    return f"the axiom {axiom}"


def flag_text(flag: str) -> str:
    """A `#place_modules` third-column flag in words."""
    if flag.startswith("axiom:"):
        return label(flag[len("axiom:"):])
    return {"sorry": "sorry", "native_decide": "native_decide (Lean.ofReduceBool)",
            "trustCompiler": "trustCompiler (Lean.trustCompiler)"}.get(flag, flag)


def scaffolding(axioms: list[str] | None) -> list[str]:
    return sorted(a for a in axioms or [] if a not in LAND)


def join(words: list[str]) -> str:
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


# ----------------------------------------------------------------------------------------------------------- kernel

def covers(record: dict, module: str) -> bool:
    """Whether a re-check record covers a module: a `--fresh` replay covers every module of the environment it
    loaded; otherwise the named module and the modules below it."""
    if not module or module == "(this file)":
        return False
    if record.get("fresh"):
        return True
    m = record.get("module", "")
    return module == m or module.startswith(m + ".")


def kernel_status(records: list[dict], module: str) -> str:
    hits = [r for r in records if covers(r, module)]
    if not hits:
        return "not rechecked"
    return "failed" if any(r.get("result") != "ok" for r in hits) else "rechecked"


# ----------------------------------------------------------------------------------------------------------- ledger

def build(names: list[str], down: list[list[int]], rows: dict[str, dict], records: list[dict] | None = None) -> dict:
    """The ledger of every place in the graph (and of every place only listed in the modules table)."""
    records = records or []
    index = {n: i for i, n in enumerate(names)}
    names, down = list(names), [list(d) for d in down]
    for n in rows:
        if n not in index:
            index[n] = len(names)
            names.append(n)
            down.append([])
    row = [rows.get(n) for n in names]
    core = {i for i, r in enumerate(row) if names[i] == "sorryAx" or (
        r and r["module"].split(".")[0] in CORE_MODULES and r["axioms"] is not None and names[i] in r["axioms"])}
    up: list[list[int]] = [[] for _ in names]
    for p, qs in enumerate(down):
        for q in qs:
            if q not in core and p not in core:
                up[q].append(p)
    kernel = [kernel_status(records, r["module"] if r else "") for r in row]
    bad = [i not in core and r is not None and bool(scaffolding(r["axioms"])) for i, r in enumerate(row)]
    why: dict[int, str] = {}
    for i, r in enumerate(row):
        if i in core or r is None:
            continue
        if kernel[i] == "failed":
            why[i] = "its kernel re-check failed (leanchecker)"
        elif r["flags"]:
            why[i] = "rests on " + join([flag_text(f) for f in r["flags"]])
        elif bad[i] and not any(bad[q] for q in down[i] if q not in core):
            own = scaffolding(r["axioms"])
            why[i] = (f"is itself {label(names[i])}" if names[i] in own and len(own) == 1 else
                      "rests on " + join([label(a) for a in own]))
    # nearest source, level by level; ties go to the smaller source name, so every run gives the same answer
    src: dict[int, int] = {i: i for i in why}
    dist: dict[int, int] = {i: 0 for i in why}
    frontier = sorted(why, key=lambda i: names[i])
    level = 0
    while frontier:
        level += 1
        nxt: dict[int, int] = {}
        for u in frontier:
            for w in up[u]:
                if w in dist:
                    continue
                s = src[u]
                if w not in nxt or names[s] < names[nxt[w]]:
                    nxt[w] = s
        for w, s in nxt.items():
            src[w], dist[w] = s, level
        frontier = sorted(nxt, key=lambda i: names[i])
    # a scaffolding place no source reaches (only inside a cycle) is its own source
    for i in range(len(names)):
        if bad[i] and i not in dist:
            src[i], dist[i] = i, 0
            why[i] = "rests on " + join([label(a) for a in scaffolding(row[i]["axioms"])])
    places = {}
    for i, n in enumerate(names):
        if i in core:
            continue
        r = row[i]
        e = {"kernel": kernel[i], "axioms": r["axioms"] if r else None, "assumed": i in dist}
        if i in dist:
            s = src[i]
            e["first_assumption"] = names[s]
            e["steps"] = dist[i]
            e["reason"] = why[s] if s == i else (
                f"stands on {names[s]} ({dist[i]} step{'s' if dist[i] != 1 else ''} down), which {why[s]}")
        elif r is None:
            e["reason"] = "no flagged place below (not listed in the modules table: its own axioms are unknown)"
        elif r["axioms"] is None:
            e["reason"] = "no flagged place below (transitive axioms not listed: three-column modules table)"
        elif r["axioms"]:
            e["reason"] = "axioms within the whitelist: " + ", ".join(r["axioms"])
        else:
            e["reason"] = "no axioms"
        places[n] = {k: v for k, v in e.items() if v is not None}
    counts = {"places": len(places), "assumed": sum(1 for e in places.values() if e["assumed"]),
              "sources": sum(1 for n, e in places.items() if e.get("first_assumption") == n),
              "kernel": {k: sum(1 for e in places.values() if e["kernel"] == k)
                         for k in ("rechecked", "failed", "not rechecked")},
              "axioms_listed": sum(1 for e in places.values() if "axioms" in e)}
    counts["land"] = sum(1 for e in places.values() if e["kernel"] == "rechecked" and not e["assumed"])
    return {"whitelist": list(LAND), "recheck": records, "core_axioms_left_out": sorted(names[i] for i in core),
            **counts, "ledger": places}


def ledger_files(edges: str | Path, modules: str | Path, recheck: list[str | Path] = ()) -> dict:
    names, down = fractal.read_edges(str(edges))
    records = []
    for p in recheck:
        data = json.loads(Path(p).read_text(encoding="utf-8"))
        records += data if isinstance(data, list) else [data]
    return build(names, down, read_modules(modules), records)


def write_json(path: str | Path, data, compact: bool = False) -> None:
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":")) if compact else json.dumps(
        data, indent=1, ensure_ascii=False)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text + "\n")


# ----------------------------------------------------------------------------------------------------- the re-check

def checker_version(folder: Path) -> str | None:
    """A separately pinned checker's revision (the old lean4checker package), when lake-manifest.json lists one.
    The bundled `leanchecker` has no entry: its version is the toolchain's, recorded as `lean`."""
    manifest = folder / "lake-manifest.json"
    if not manifest.is_file():
        return None
    try:
        packages = json.loads(manifest.read_text(encoding="utf-8")).get("packages", [])
    except ValueError:
        return None
    for p in packages:
        if p.get("name") == "lean4checker":
            return p.get("rev")
    return None


CHECKER = "leanchecker"  # bundled with the Lean toolchain (lake env finds it); lean4checker is deprecated upstream


def recheck_command(module: str, fresh: bool = False, checker: str = CHECKER) -> list[str]:
    if not MODULE_RE.fullmatch(module):
        raise ValueError(f"{module!r} is not a Lean module name")
    if checker.startswith("-") or any(c in checker for c in "\r\n\0"):
        raise ValueError(f"{checker!r} is not a checker path")
    return ["lake", "env", checker, *(["--fresh"] if fresh else []), module]


def recheck(world: str, module: str, folder: Path = ROOT, fresh: bool = False, checker: str = CHECKER,
            version: str | None = None, run=subprocess.run) -> dict:
    """Replay the built environment with leanchecker (no shell; argv only) and record what it said. Measured 22.11.2026
    with Lean 4.36.0: `lake env leanchecker Mathlib.Logic.Function.Basic` took 18 s, with `--fresh` 94 s (exit 0)."""
    argv = recheck_command(module, fresh, checker)
    t0 = time.time()
    lean = run(["lake", "env", "lean", "--version"], cwd=folder, capture_output=True, text=True, check=False)
    proc = run(argv, cwd=folder, capture_output=True, text=True, check=False)
    out = ((proc.stdout or "") + (proc.stderr or "")).splitlines()
    lean_version = (lean.stdout or "").strip() or None
    return {"world": world, "checker": Path(checker).name, "checker_path": checker,
            "version": version or checker_version(folder) or (f"bundled with {lean_version}" if lean_version else "unknown"),
            "lean": lean_version, "module": module, "fresh": fresh, "command": argv,
            "exit": proc.returncode, "result": "ok" if proc.returncode == 0 else "failed",
            "seconds": round(time.time() - t0), "tail": out[-20:]}


# ----------------------------------------------------------------------------------------------- Lean (MathRank head)

def lean_str(path: Path) -> str:
    return '"' + path.as_posix().replace("\\", "\\\\").replace('"', '\\"') + '"'


def lean_ident(name: str) -> str | None:
    """A declaration name as an identifier (every component in «»), or None when it cannot be one (numeric parts)."""
    parts, cur, quoted = [], "", False
    for c in name:
        if c == "«":
            quoted = True
        elif c == "»":
            quoted = False
        if c == "." and not quoted:
            parts.append(cur)
            cur = ""
        else:
            cur += c
    parts.append(cur)
    out = []
    for p in parts:
        if not p or p.isdigit():
            return None
        if p.startswith("«") and p.endswith("»"):
            out.append(p)
        elif "»" in p or "«" in p:
            return None
        else:
            out.append(f"«{p}»")
    return ".".join(out)


def runner_text(body: str) -> str:
    """MathRank.lean's head (definitions only, no command run), then `body`."""
    head = _load("dominion").mathrank_head((ROOT / "MathRank.lean").read_text(encoding="utf-8"))
    return "-- Generated by world/trust.py from MathRank.lean's head. Do not edit.\n" + head + "\n" + body


def modules_command(out: Path, names: list[str] = ()) -> str:
    idents = [i for i in (lean_ident(n) for n in names) if i]
    return f"set_option maxHeartbeats 0 in\n#place_modules {lean_str(out)}" + "".join(f" {i}" for i in idents) + "\n"


def edges_command(out: Path, names: list[str]) -> str:
    idents = [i for i in (lean_ident(n) for n in names) if i]
    return f"set_option maxHeartbeats 0 in\n#place_edges {lean_str(out)}" + "".join(f" {i}" for i in idents) + "\n"


def run_lean(text: str, folder: Path = ROOT, timeout: int | None = None, run=subprocess.run):
    """`lake env lean` on a generated file (in a temporary folder), from the project folder."""
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / "TrustRunner.lean"
        f.write_text(text, encoding="utf-8", newline="\n")
        return run(["lake", "env", "lean", str(f)], cwd=folder, capture_output=True, text=True, check=False,
                   timeout=timeout)


def lean_available(folder: Path = ROOT) -> bool:
    return shutil.which("lake") is not None and (folder / ".lake" / "packages" / "mathlib").is_dir()


# ---------------------------------------------------------------------------------------------------------- scenes

def annotate(scene: dict, trust: dict) -> int:
    """Give every node (`nodes`, the world3d scene) or entity (`entities`, the relief) found in the ledger a
    `ledger` field, and `assumed: true` when it is assumed (the flow light turns stone there). Returns the count."""
    led = trust["ledger"]
    k = 0
    for key in ("nodes", "entities"):
        for item in scene.get(key, []):
            e = led.get(item.get("name")) if isinstance(item, dict) else None
            if e is None:
                continue
            item["ledger"] = {x: e[x] for x in ("kernel", "axioms", "reason", "first_assumption", "steps") if x in e}
            if e["assumed"]:
                item["assumed"] = True
            else:
                item.pop("assumed", None)
            k += 1
    return k


def annotate_file(src: Path, trust: dict, out: Path) -> int:
    text = src.read_text(encoding="utf-8")
    if src.suffix == ".json":
        scene = json.loads(text)
        k = annotate(scene, trust)
        write_json(out, scene, compact=True)
        return k
    m = SCENE_LINE.search(text)
    if not m:
        raise ValueError(f"{src}: no `const S = …;` or `window.MATHRPG = …;` line")
    scene = json.loads(m.group(2))
    k = annotate(scene, trust)
    data = json.dumps(scene, ensure_ascii=False, separators=(",", ":"))
    if src.suffix == ".html":
        data = data.replace("</", "<\\/")
    new = text[:m.start()] + m.group(1) + data + ";" + text[m.end():]
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(new)
    return k


# ------------------------------------------------------------------------------------------------------------- CLI

def main(argv: list[str]) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("ledger")
    s.add_argument("world")
    s.add_argument("--edges", required=True, type=Path)
    s.add_argument("--modules", required=True, type=Path)
    s.add_argument("--recheck", action="append", default=[], type=Path)
    s.add_argument("--out", type=Path)
    s = sub.add_parser("recheck")
    s.add_argument("world")
    s.add_argument("--module", required=True)
    s.add_argument("--fresh", action="store_true", help="replay every import from scratch (slow, independent)")
    s.add_argument("--checker", default=CHECKER)
    s.add_argument("--checker-version")
    s.add_argument("--in", dest="folder", type=Path, default=ROOT, help="the built project (a dominion's src in the VM)")
    s.add_argument("--out", type=Path)
    s = sub.add_parser("modules")
    s.add_argument("out", type=Path)
    s.add_argument("names", nargs="*")
    s = sub.add_parser("annotate")
    s.add_argument("scene", type=Path)
    s.add_argument("trust", type=Path)
    s.add_argument("out", type=Path)
    args = ap.parse_args(argv)
    world_re = re.compile(r"[a-z][a-z0-9-]{0,31}")
    if getattr(args, "world", None) is not None and not world_re.fullmatch(args.world):
        print(f"trust: {args.world!r} is not a world name", file=sys.stderr)
        return 2
    t0 = time.time()
    if args.cmd == "ledger":
        res = {"world": args.world, **ledger_files(args.edges, args.modules, args.recheck)}
        res["seconds"] = round(time.time() - t0)
        out = args.out or ROOT / "rank" / f"{args.world}-trust.json"
        write_json(out, res, compact=True)
        print(f"{res['places']:,} places: {res['assumed']:,} assumed ({res['sources']} sources), {res['land']:,} land; "
              f"kernel {res['kernel']}; axioms listed for {res['axioms_listed']:,}; wrote {out}")
        return 0
    if args.cmd == "recheck":
        try:
            res = recheck(args.world, args.module, args.folder.resolve(), args.fresh, args.checker, args.checker_version)
        except (ValueError, OSError) as e:
            print(f"trust: {e}", file=sys.stderr)
            return 2
        out = args.out or ROOT / "rank" / f"{args.world}-recheck.json"
        write_json(out, res)
        print(f"{res['checker']} {res['version']} on {res['module']}{' (fresh)' if res['fresh'] else ''}: {res['result']} "
              f"(exit {res['exit']}, {res['seconds']} s); wrote {out}")
        return 0 if res["result"] == "ok" else 1
    if args.cmd == "modules":
        out = args.out.resolve()
        proc = run_lean(runner_text(modules_command(out, args.names)))
        print((proc.stdout or "") + (proc.stderr or ""), end="")
        return proc.returncode
    trust = json.loads(args.trust.read_text(encoding="utf-8"))
    k = annotate_file(args.scene, trust, args.out)
    print(f"{k} nodes annotated; wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

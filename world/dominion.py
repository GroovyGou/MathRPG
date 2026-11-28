"""Dominions: outside Lean projects, pinned, built in the agent VM and measured like FLT (MR-0009). Standard library only.

    py -3 world/dominion.py plan <name>                       what will be downloaded and built; runs nothing
    py -3 world/dominion.py build <name> [--distro D] [--user U] [--out DIR] [--in-vm]
    py -3 world/dominion.py measure <name> [--in DIR] [--out JSON]

A dominion is described by `dominions/<name>.toml` (see dominions/README.md): the repository, a pinned commit, the
toolchain, the licence and its THIRD_PARTY.md row, the extra imports and the landmarks to rank.

Building a Lean project runs its code (macros, `#eval`, `initialize`, tactics). So `build` never builds on Windows: it
starts one fixed bash script inside the WSL VM (`wsl.exe --exec /bin/bash -s`, the script on stdin) and hands it the
validated TOML values as positional arguments. No value is ever put into a shell command line or into the script text.
The script clones at the pinned commit, runs `lake exe cache get` and `lake build`, then the runner generated from
MathRank.lean's head (rank, edges, modules). Only the four exported TSV and JSON files are copied back; a built tree is
never copied out. `--in-vm` runs the same script directly, for a caller that already is inside the VM (Linux only).

After a successful build, the kernel re-check (MR-0015, world/trust.py `recheck`) replays each of the dominion's own
imports with `leanchecker` (bundled with the Lean toolchain) in the built tree, in the VM: `--recheck fresh` (default,
every import replayed from scratch), `quick` (the module and those below it) or `none`. trust.py runs on this side; each
command it makes reaches the VM through a second fixed script (`VM_EXEC_SCRIPT`), the module names as arguments. When
the dominion's toolchain has no `leanchecker`, the re-check is skipped with a message (no failure). The records go to
`<out>/<name>-recheck.json` (an empty list when skipped, so an older record never outlives a new build).

`measure` reads those exports: the dominion's districts (one per top-level module directory, `FLT.Patching`, ...), the
places resting directly on `sorry` or an extra axiom (flagged) and everything standing on them (assumed), with the
reciprocity analysis (world/reciprocity.py). Then it builds the trust ledger (world/trust.py `ledger`, with the
re-check records when there are any) and writes it to `rank/<name>-trust.json`. It compares the counts with the TOML's
`[expected]` table; `ledger_assumed` there is the ledger's assumed count (transitive axioms and failed re-checks
included, so it can exceed `assumed`).

The ledger also takes this repository's own re-check records (world/recheck.py, world/data/recheck.json) while they
match the built .olean and source: a place in one of those modules (`MathRPGLean.EpsDelta`, ...) is then kernel
"rechecked". They never count as a fresh replay of the dominion. Every re-check record (the build's and ours) is
matched by world/recheck.py: a non-fresh record covers its own module only, and a checker crash (non-zero exit, no
kernel error message) leaves its places "not rechecked"; only a kernel rejection makes them "failed".
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import time
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOMINIONS = ROOT / "dominions"
MATHRANK = ROOT / "MathRank.lean"
THIRD_PARTY = ROOT / "THIRD_PARTY.md"

def local_sandbox(key: str, default: str, path: Path = ROOT / "local.toml") -> str:
    """A value of this machine's reference sandbox from the untracked local.toml ([sandbox]), else the public default."""
    try:
        return str(tomllib.loads(path.read_text(encoding="utf-8")).get("sandbox", {}).get(key, default))
    except (OSError, tomllib.TOMLDecodeError):
        return default


DISTRO = local_sandbox("distro", "mathrpg-sandbox")
VM_USER = "agent"
RUNNER = "MathRankRunner.lean"
MAX_EXPORT_BYTES = 4 * 1024 ** 3

# ---------------------------------------------------------------------------------------------------------- validation

NAME_RE = re.compile(r"[a-z][a-z0-9-]{0,31}")
URL_RE = re.compile(r"https://[A-Za-z0-9.-]+(?::[0-9]{1,5})?/[A-Za-z0-9._~/-]+")
COMMIT_RE = re.compile(r"[0-9a-f]{7,40}")
TOOLCHAIN_RE = re.compile(r"leanprover/lean4:v[0-9]+\.[0-9]+\.[0-9]+(?:-rc[0-9]+)?")
LEAN_NAME_RE = re.compile(r"[^\W\d][\w'!?]*(?:\.[^\W\d][\w'!?]*)*")     # Unicode letters allowed, no space or symbol
LICENCE_RE = re.compile(r"[A-Za-z0-9.+-]+(?: (?:AND|OR|WITH) [A-Za-z0-9.+-]+)*")
USER_RE = re.compile(r"[a-z_][a-z0-9_-]{0,31}")
DISTRO_RE = re.compile(r"[A-Za-z0-9._-]{1,64}")

KEYS = {"name", "title", "repository", "commit", "toolchain", "licence", "third_party", "imports", "landmarks", "roots",
        "estimate", "expected"}
REQUIRED = ["name", "repository", "commit", "toolchain", "licence", "third_party", "imports", "landmarks"]
ESTIMATE_KEYS = {"download_gb", "disk_gb", "minutes"}
EXPECTED_KEYS = {"places", "flagged", "assumed", "ledger_assumed"}
RECHECK_MODES = ("fresh", "quick", "none")


class DominionError(ValueError):
    """A dominion TOML that must not be used; `problems` lists every reason."""

    def __init__(self, problems: list[str]):
        super().__init__("; ".join(problems))
        self.problems = problems


def third_party_rows(path: Path = THIRD_PARTY) -> dict[str, str]:
    """First column -> licence column of THIRD_PARTY.md's table."""
    rows = {}
    if not path.exists():
        return rows
    for line in path.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 2 and cells[0] and cells[0] not in ("Name",) and not set(cells[0]) <= set("-: "):
            rows[cells[0]] = cells[1]
    return rows


def _full(rx: re.Pattern, value) -> bool:
    return isinstance(value, str) and rx.fullmatch(value) is not None


def validate(data: dict, stem: str | None = None, third_party: Path = THIRD_PARTY) -> dict:
    """The dominion with defaults filled in, or DominionError with every problem found."""
    p: list[str] = []
    for k in sorted(set(data) - KEYS):
        p.append(f"unknown key {k!r}")
    for k in REQUIRED:
        if k not in data:
            p.append(f"{k} is required" + (" (a pinned commit; a branch or tag is not a pin)" if k == "commit" else ""))
    name = data.get("name")
    if "name" in data and not _full(NAME_RE, name):
        p.append("name must be lower-case letters, digits and '-', starting with a letter (at most 32)")
    elif stem is not None and name != stem:
        p.append(f"name {name!r} differs from the file name {stem!r}")
    url = data.get("repository")
    if "repository" in data and (not _full(URL_RE, url) or ".." in url or "//" in url[len("https://"):]):
        p.append("repository must be a plain https:// URL (letters, digits, . _ ~ / -)")
    commit = data.get("commit")
    if "commit" in data and not _full(COMMIT_RE, commit):
        p.append("commit must be a pinned commit: 7 to 40 lower-case hex digits (not a branch or tag)")
    tc = data.get("toolchain")
    if "toolchain" in data and not _full(TOOLCHAIN_RE, tc):
        p.append("toolchain must look like leanprover/lean4:v4.35.0 (as in the project's lean-toolchain)")
    lic = data.get("licence")
    if "licence" in data and not _full(LICENCE_RE, lic):
        p.append("licence must be an SPDX expression such as Apache-2.0")
    if "title" in data and (not isinstance(data["title"], str) or any(c in data["title"] for c in "\r\n\0")):
        p.append("title must be one line of text")
    for key in ("imports", "landmarks", "roots"):
        if key not in data:
            continue
        v = data[key]
        if not isinstance(v, list) or not v or len(v) > 64:
            p.append(f"{key} must be a non-empty list (at most 64)")
            continue
        for x in v:
            if not _full(LEAN_NAME_RE, x) or len(x) > 200:
                p.append(f"{key}: {x!r} is not a Lean name")
    if "roots" in data and isinstance(data["roots"], list):
        for x in data["roots"]:
            if isinstance(x, str) and "." in x:
                p.append(f"roots: {x!r} must be a single module component")
    for key, allowed in (("estimate", ESTIMATE_KEYS), ("expected", EXPECTED_KEYS)):
        if key not in data:
            continue
        t = data[key]
        if not isinstance(t, dict):
            p.append(f"[{key}] must be a table")
            continue
        for k in sorted(set(t) - allowed):
            p.append(f"[{key}] unknown key {k!r}")
        for k in allowed & set(t):
            if isinstance(t[k], bool) or not isinstance(t[k], (int, float)) or t[k] < 0:
                p.append(f"[{key}] {k} must be a number >= 0")
    tp = data.get("third_party")
    if "third_party" in data:
        rows = third_party_rows(third_party)
        if not isinstance(tp, str) or tp not in rows:
            p.append(f"third_party {tp!r} is not a row of THIRD_PARTY.md: add and approve the row first")
        elif isinstance(lic, str) and rows[tp] != lic:
            p.append(f"licence {lic!r} differs from THIRD_PARTY.md's {rows[tp]!r}")
    if p:
        raise DominionError(p)
    dom = dict(data)
    dom.setdefault("title", name)
    dom.setdefault("roots", sorted({x.split(".")[0] for x in dom["imports"]}))
    dom.setdefault("estimate", {})
    dom.setdefault("expected", {})
    return dom


def load(name: str, folder: Path = DOMINIONS, third_party: Path = THIRD_PARTY) -> dict:
    """`dominions/<name>.toml`, validated. The name is checked before it touches a path."""
    if not _full(NAME_RE, name):
        raise DominionError([f"{name!r} is not a dominion name"])
    path = folder / f"{name}.toml"
    if not path.is_file():
        raise DominionError([f"no dominion file {path}"])
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as e:
        raise DominionError([f"{path.name}: {e}"]) from e
    return validate(data, stem=name, third_party=third_party)


# ---------------------------------------------------------------------------------------------------------- the runner

def mathrank_head(text: str) -> str:
    """MathRank.lean up to and including the first `end MathRank`: the definitions, without any command run."""
    lines = text.splitlines(keepends=True)
    for i, line in enumerate(lines):
        if line.rstrip() == "end MathRank":
            return "".join(lines[: i + 1])
    raise ValueError("MathRank.lean has no `end MathRank` line")


def exports(name: str) -> list[str]:
    """The only files that come back from the VM."""
    return [f"{name}.tsv", f"{name}.json", f"{name}-edges.tsv", f"{name}-modules.tsv"]


def runner(dom: dict, mathrank: str | None = None) -> str:
    """The Lean file run inside the dominion (`lake env lean`, from its source folder): MathRank.lean's head with the
    dominion's imports after `import Mathlib`, then the three exports into ../out (as FLTRank.lean was made by hand)."""
    head = mathrank_head(mathrank if mathrank is not None else MATHRANK.read_text(encoding="utf-8"))
    extra = "".join(f"import {m}\n" for m in dom["imports"] if m != "Mathlib")
    if "import Mathlib\n" not in head:
        raise ValueError("MathRank.lean's head does not import Mathlib")
    head = head.replace("import Mathlib\n", "import Mathlib\n" + extra, 1)
    tsv, summary, edges, modules = (f"../out/{f}" for f in exports(dom["name"]))
    marks = " ".join(dom["landmarks"])
    return (f"-- Generated by world/dominion.py from MathRank.lean's head for the dominion {dom['name']} "
            f"(commit {dom['commit']}). Do not edit.\n" + head +
            f'\nset_option maxHeartbeats 0 in\n#math_rank "{tsv}" "{summary}" {marks}\n'
            f'\nset_option maxHeartbeats 0 in\n#place_edges "{edges}"\n'
            f'\nset_option maxHeartbeats 0 in\n#place_modules "{modules}"\n')


# ------------------------------------------------------------------------------------------------------ the VM script

# Fixed text: the TOML values arrive as $1..$4 and are only ever used quoted. Never format this string.
BUILD_SCRIPT = r"""set -euo pipefail
name="$1"; url="$2"; commit="$3"; toolchain="$4"
root="$HOME/dominions/$name"; src="$root/src"; out="$root/out"
case "$name" in (*/*|.*|"") echo "dominion: bad name" >&2; exit 2;; esac
mkdir -p "$out"
[ -f "$root/MathRankRunner.lean" ] || { echo "dominion: runner missing at $root/MathRankRunner.lean" >&2; exit 2; }
command -v elan >/dev/null || { echo "dominion: elan is not installed in this VM" >&2; exit 3; }
elan toolchain list | grep -qF -- "$toolchain" || { echo "dominion: toolchain $toolchain is not installed (elan toolchain install $toolchain)" >&2; exit 3; }
if [ ! -d "$src/.git" ]; then
  git init -q "$src"
  git -C "$src" remote add origin "$url"
fi
[ "$(git -C "$src" remote get-url origin)" = "$url" ] || { echo "dominion: $src has another origin" >&2; exit 4; }
echo "== clone $url at $commit"
if [ "${#commit}" -eq 40 ]; then
  git -C "$src" fetch --depth 1 origin "$commit"
  git -C "$src" checkout -q --detach FETCH_HEAD
else
  git -C "$src" fetch --filter=blob:none origin
  git -C "$src" checkout -q --detach "$commit^{commit}"
fi
head="$(git -C "$src" rev-parse HEAD)"
case "$head" in ("$commit"*) ;; (*) echo "dominion: HEAD $head is not the pin $commit" >&2; exit 4;; esac
found="$(tr -d '[:space:]' < "$src/lean-toolchain")"
[ "$found" = "$toolchain" ] || { echo "dominion: lean-toolchain says $found, the TOML says $toolchain" >&2; exit 5; }
cd "$src"
echo "== lake exe cache get"
lake exe cache get
echo "== lake build"
lake build
echo "== exports"
rm -f "$out"/*.tsv "$out"/*.json
lake env lean "$root/MathRankRunner.lean"
ls -l "$out"
"""


# Fixed text for the re-check: $1 is the (validated) dominion name, the rest is one argv that trust.py made
# (`lake env leanchecker [--fresh] <module>`, the module name validated there). Never format this string.
VM_EXEC_SCRIPT = r"""set -euo pipefail
name="$1"; shift
case "$name" in (*/*|.*|"") echo "dominion: bad name" >&2; exit 2;; esac
src="$HOME/dominions/$name/src"
[ -d "$src/.git" ] || { echo "dominion: no built tree at $src" >&2; exit 2; }
cd "$src"
exec "$@"
"""

# Whether the checker is on lake env's PATH; the checker name is an argument, the -c text is fixed.
PROBE = 'command -v -- "$1"'


def vm_args(dom: dict) -> list[str]:
    """The script's positional arguments, in its order."""
    return [dom["name"], dom["repository"], dom["commit"], dom["toolchain"]]


def build_command(dom: dict, distro: str = DISTRO, user: str = VM_USER, in_vm: bool = False) -> list[str]:
    """The argv that runs BUILD_SCRIPT (given on stdin). No shell on the Windows side: wsl.exe --exec starts bash
    directly, and bash -s reads the fixed script and takes the values as $1..$4."""
    if not _full(DISTRO_RE, distro):
        raise DominionError([f"distro {distro!r} is not a WSL distribution name"])
    if not _full(USER_RE, user):
        raise DominionError([f"user {user!r} is not a Linux user name"])
    bash = ["/bin/bash", "-s", "--", *vm_args(dom)]
    if in_vm:
        return bash
    return ["wsl.exe", "--distribution", distro, "--user", user, "--exec", *bash]


def vm_root(dom: dict, distro: str, user: str, in_vm: bool) -> Path:
    """The dominion's folder in the VM, seen from here (directly inside the VM, else through \\\\wsl.localhost)."""
    if in_vm:
        return Path.home() / "dominions" / dom["name"]
    return Path(f"\\\\wsl.localhost\\{distro}\\home\\{user}\\dominions\\{dom['name']}")


def fetch_exports(out_vm: Path, dest: Path, name: str) -> list[Path]:
    """Copy only the four export files back: regular files (no links, no folders), TSV or JSON, size-capped."""
    dest.mkdir(parents=True, exist_ok=True)
    copied = []
    for f in exports(name):
        src = out_vm / f
        try:
            st = os.lstat(src)
        except FileNotFoundError:
            raise DominionError([f"export {f} is missing in the VM"]) from None
        if not stat.S_ISREG(st.st_mode):
            raise DominionError([f"export {f} is not a regular file: refused"])
        if st.st_size > MAX_EXPORT_BYTES:
            raise DominionError([f"export {f} is larger than {MAX_EXPORT_BYTES} bytes: refused"])
        if Path(f).suffix not in (".tsv", ".json"):
            raise DominionError([f"export {f} is not TSV or JSON: refused"])
        shutil.copyfile(src, dest / f, follow_symlinks=False)
        copied.append(dest / f)
    return copied


def default_out(name: str) -> Path:
    return ROOT / "rank" / f"dominion-{name}"


def recheck_file(name: str, folder: Path) -> Path:
    return folder / f"{name}-recheck.json"


def default_trust_out(name: str) -> Path:
    return ROOT / "rank" / f"{name}-trust.json"


# ----------------------------------------------------------------------------------------------- the kernel re-check

def _trust():
    spec = importlib.util.spec_from_file_location("trust", Path(__file__).with_name("trust.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def vm_runner(dom: dict, distro: str = DISTRO, user: str = VM_USER, in_vm: bool = False, run=subprocess.run):
    """A `run` for trust.py that executes one argv in the dominion's built tree in the VM: directly (`--in-vm`), or
    through wsl.exe with VM_EXEC_SCRIPT on stdin and the dominion's name and the argv as its arguments."""
    def call(argv, cwd=None, **kw):
        if in_vm:
            return run(list(argv), cwd=vm_root(dom, distro, user, True) / "src", **kw)
        script = VM_EXEC_SCRIPT if kw.get("text") else VM_EXEC_SCRIPT.encode("utf-8")
        return run(["wsl.exe", "--distribution", distro, "--user", user, "--exec", "/bin/bash", "-s", "--",
                    dom["name"], *argv], input=script, **kw)
    return call


def recheck_modules(dom: dict) -> list[str]:
    """The dominion's own imports (Mathlib is not the dominion's: it is re-checked as part of a fresh replay)."""
    return [m for m in dom["imports"] if m != "Mathlib"]


def checker_found(vrun, checker: str) -> bool:
    proc = vrun(["lake", "env", "bash", "-c", PROBE, "probe", checker], capture_output=True, text=True, check=False)
    return proc.returncode == 0


def recheck_dominion(dom: dict, dest: Path, mode: str = "fresh", distro: str = DISTRO, user: str = VM_USER,
                     in_vm: bool = False, run=subprocess.run, trust=None) -> list[dict] | None:
    """Re-check the built dominion's imports with leanchecker (world/trust.py `recheck`) and write the records to
    `<dest>/<name>-recheck.json`. Returns the records, or None when skipped (mode `none` writes nothing; a missing
    checker writes an empty list). A failed re-check is data for the ledger, not an error here."""
    if mode not in RECHECK_MODES:
        raise DominionError([f"recheck mode {mode!r} is not one of {', '.join(RECHECK_MODES)}"])
    if mode == "none":
        print("recheck skipped (--recheck none): every place keeps kernel 'not rechecked'")
        return None
    trust = trust or _trust()
    vrun = vm_runner(dom, distro, user, in_vm, run)
    out = recheck_file(dom["name"], dest)
    dest.mkdir(parents=True, exist_ok=True)
    if not checker_found(vrun, trust.CHECKER):
        print(f"recheck skipped: {trust.CHECKER} was not found in the dominion's toolchain ({dom['toolchain']}); "
              f"it ships with Lean since lean4checker moved into Lean. Every place keeps kernel 'not rechecked'. "
              f"Wrote an empty {out.name}.")
        trust.write_json(out, [])
        return None
    src = vm_root(dom, distro, user, in_vm) / "src"     # trust.py reads lake-manifest.json there; commands run in the VM
    records = []
    for m in recheck_modules(dom):
        r = trust.recheck(dom["name"], m, folder=src, fresh=(mode == "fresh"), run=vrun)
        records.append(r)
        print(f"recheck {r['checker']} on {m}{' (fresh)' if r['fresh'] else ''}: {r['result']} "
              f"(exit {r['exit']}, {r['seconds']} s)", file=sys.stdout if r["result"] == "ok" else sys.stderr)
    trust.write_json(out, records)
    print(f"recheck records: {out}")
    return records


# ---------------------------------------------------------------------------------------------------------------- plan

def plan_text(dom: dict, distro: str = DISTRO, user: str = VM_USER, out: Path | None = None) -> str:
    est, exp = dom["estimate"], dom["expected"]
    n = dom["name"]
    short = len(dom["commit"]) < 40
    root = f"~{user}/dominions/{n}"
    lines = [
        f"Dominion {n}: {dom['title']}",
        f"  repository  {dom['repository']}",
        f"  commit      {dom['commit']}" + ("  (short pin: a blobless clone, then checkout; a full 40-character SHA "
                                            "allows a depth-1 clone)" if short else "  (depth-1 clone)"),
        f"  toolchain   {dom['toolchain']} (must already be installed in the VM; the build checks lean-toolchain)",
        f"  licence     {dom['licence']}; THIRD_PARTY.md row: {dom['third_party']}",
        f"  imports     Mathlib, {', '.join(dom['imports'])}",
        f"  landmarks   {', '.join(dom['landmarks'])}",
        f"  districts   top-level modules under {', '.join(dom['roots'])}",
        "",
        "Expected size: download about {} GB, disk about {} GB, about {} minutes.".format(
            est.get("download_gb", "?"), est.get("disk_gb", "?"), est.get("minutes", "?")),
        "",
        f"Runs inside the WSL VM {distro} as {user} (nothing of the dominion runs on Windows):",
        "  " + " ".join(build_command(dom, distro, user)) + "   < the fixed build script on stdin",
        "Steps of the script, in the VM:",
        f"  git init {root}/src; git remote add origin {dom['repository']}",
        (f"  git fetch --depth 1 origin {dom['commit']}; git checkout --detach FETCH_HEAD" if not short else
         f"  git fetch --filter=blob:none origin; git checkout --detach {dom['commit']}"),
        f"  check: HEAD starts with {dom['commit']}; lean-toolchain is {dom['toolchain']}",
        "  lake exe cache get",
        "  lake build",
        f"  lake env lean {root}/{RUNNER}   (generated from MathRank.lean's head)",
        "Files that come back (nothing else; no built tree):",
        *(f"  {f}" for f in exports(n)),
        f"  into {(out or default_out(n)).relative_to(ROOT) if (out or default_out(n)).is_relative_to(ROOT) else out}",
        "Then the kernel re-check, in the built tree (world/trust.py recheck; --recheck fresh|quick|none):",
        *(f"  lake env leanchecker --fresh {m}" for m in recheck_modules(dom)),
        "  (skipped with a message when the toolchain has no leanchecker; records in "
        f"{recheck_file(n, Path('.')).name})",
        f"measure {n} then writes the trust ledger: rank/{n}-trust.json",
    ]
    if exp:
        lines += ["", "A re-measure must give: " + ", ".join(f"{k} {v:,}" for k, v in sorted(exp.items()))]
    lines += ["", "plan only: nothing was downloaded, built or run."]
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------------------------------------------- build

def build(dom: dict, distro: str = DISTRO, user: str = VM_USER, out: Path | None = None, in_vm: bool = False,
          run=subprocess.run, recheck: str = "fresh") -> int:
    if in_vm and sys.platform == "win32":
        raise DominionError(["--in-vm runs the build here: refused on Windows (outside code never builds there)"])
    if recheck not in RECHECK_MODES:
        raise DominionError([f"recheck mode {recheck!r} is not one of {', '.join(RECHECK_MODES)}"])
    argv = build_command(dom, distro, user, in_vm)
    root = vm_root(dom, distro, user, in_vm)
    root.mkdir(parents=True, exist_ok=True)
    with open(root / RUNNER, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(runner(dom))
    print(f"runner written: {root / RUNNER}")
    proc = run(argv, input=BUILD_SCRIPT.encode("utf-8"), check=False)
    if proc.returncode != 0:
        print(f"build failed in the VM (exit {proc.returncode}); nothing was copied back", file=sys.stderr)
        return proc.returncode or 1
    dest = out or default_out(dom["name"])
    for f in fetch_exports(root / "out", dest, dom["name"]):
        print(f"copied back: {f}")
    recheck_dominion(dom, dest, recheck, distro, user, in_vm, run)
    return 0


# ------------------------------------------------------------------------------------------------------------- measure

def _reciprocity():
    spec = importlib.util.spec_from_file_location("reciprocity", Path(__file__).with_name("reciprocity.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def district_of(module: str, roots: list[str]) -> str:
    """`FLT.Patching.Over` -> `FLT.Patching`; a root module itself (`FLT`) -> `FLT._root`; outside the roots -> ''."""
    parts = module.split(".")
    if not parts or parts[0] not in roots:
        return ""
    return ".".join(parts[:2]) if len(parts) > 1 else parts[0] + "._root"


LOCAL_RECHECK = ROOT / "world" / "data" / "recheck.json"


def _recheck():
    spec = importlib.util.spec_from_file_location("recheck", Path(__file__).with_name("recheck.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def local_recheck_records(modules: dict[str, dict], path: Path = LOCAL_RECHECK) -> list[dict]:
    """world/recheck.py's records of this repository's own modules (world/data/recheck.json) that still match the
    built .olean and source and are about a module of the ledger. Applied as non-fresh records: that replay loaded
    this repository's environment, not the dominion's, so it vouches for its own module only."""
    if not path.is_file():
        return []
    mods = {r["module"] for r in modules.values()}
    return [{**r, "fresh": False} for r in _recheck().current_records(path) if r.get("module") in mods]


def ledger(dom: dict, folder: Path, out: Path | None = None, trust=None, local: Path = LOCAL_RECHECK) -> dict:
    """world/trust.py `ledger` on the exports, with `<name>-recheck.json` when the build left one and the current
    world/recheck.py records of this repository's modules; written to `out`.

    Re-check records are matched by world/recheck.py `covers` and `usable`: a non-fresh record covers its own module
    only (not the modules named below it), and a checker crash (non-zero exit, no kernel error message) leaves its
    places "not rechecked" instead of "failed"."""
    trust = trust or _trust()
    rc = _recheck()
    n = dom["name"]
    _, _, edges, modules = (folder / f for f in exports(n))
    rec = recheck_file(n, folder)
    t0 = time.time()
    rows = trust.read_modules(modules)
    records = []
    if rec.is_file():
        data = json.loads(rec.read_text(encoding="utf-8"))
        records += data if isinstance(data, list) else [data]
    records += local_recheck_records(rows, local)
    names, down = trust.fractal.read_edges(str(edges))
    original = trust.covers
    trust.covers = lambda r, m: rc.usable(r) and rc.covers(r, m)
    try:
        res = {"world": n, **trust.build(names, down, rows, records)}
    finally:
        trust.covers = original
    res["seconds"] = round(time.time() - t0)
    if out is not None:
        out.parent.mkdir(parents=True, exist_ok=True)
        trust.write_json(out, res, compact=True)
    return res


def measure(dom: dict, folder: Path, rc=None, trust_out: Path | None = None, trust=None) -> dict:
    """The counts, the districts and the trust ledger (written to `trust_out` when given)."""
    rc = rc or _reciprocity()
    n = dom["name"]
    tsv, summary, edges, modules = (folder / f for f in exports(n))
    names, down = rc.fractal.read_edges(str(edges))
    rank_t, mod_t, flag_t = rc.read_table(str(tsv)), rc.read_table(str(modules)), rc.read_table(str(modules), 2)
    ranks = [int(rank_t.get(x, 0)) for x in names]
    dmods = [district_of(mod_t.get(x, ""), dom["roots"]) for x in names]
    flagged = {i for i, x in enumerate(names) if flag_t.get(x)}
    keys = sorted({d for d in dmods if d})
    res = rc.analyse(names, down, ranks, dmods, ladder=[(k, [k]) for k in keys], focus=("", ""), flagged=flagged)
    places = None
    if summary.exists():
        places = json.loads(summary.read_text(encoding="utf-8")).get("places")
    led = ledger(dom, folder, trust_out, trust)
    counts = {"places": places if places is not None else len(mod_t), "flagged": len(flagged),
              "assumed": res["assumed_places"], "ledger_assumed": led["assumed"]}
    mismatches = [f"{k}: measured {counts[k]}, expected {v}" for k, v in sorted(dom["expected"].items())
                  if counts.get(k) != v]
    summary_led = {k: led[k] for k in ("places", "assumed", "sources", "land", "kernel", "axioms_listed")}
    summary_led["recheck"] = [{k: r.get(k) for k in ("module", "fresh", "result", "version")} for r in led["recheck"]]
    if trust_out is not None:
        summary_led["file"] = str(trust_out)
    return {"dominion": n, "commit": dom["commit"], "toolchain": dom["toolchain"], **counts,
            "places_listed": len(mod_t), "places_in_graph": len(names),
            "expected": dom["expected"], "reproduces": not mismatches, "mismatches": mismatches,
            "ledger": summary_led,
            "assumed_in_district": res["assumed_in_district"], "districts": res["districts"], "pairs": res["pairs"]}


# ----------------------------------------------------------------------------------------------------------------- CLI

def main(argv: list[str]) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for c in ("plan", "build", "measure"):
        s = sub.add_parser(c)
        s.add_argument("name")
        if c in ("plan", "build"):
            s.add_argument("--distro", default=DISTRO)
            s.add_argument("--user", default=VM_USER)
            s.add_argument("--out", type=Path, help="where the exports are copied (default rank/dominion-<name>)")
        if c == "build":
            s.add_argument("--in-vm", action="store_true", help="run the script here (Linux, inside the VM)")
            s.add_argument("--recheck", choices=RECHECK_MODES, default="fresh",
                           help="kernel re-check with leanchecker after the build (default fresh)")
        if c == "measure":
            s.add_argument("--in", dest="inp", type=Path, help="folder of the exports (default rank/dominion-<name>)")
            s.add_argument("--out", type=Path, help="measure JSON (default <in>/<name>-measure.json)")
            s.add_argument("--trust-out", type=Path, help="trust ledger (default rank/<name>-trust.json)")
    args = ap.parse_args(argv)
    try:
        dom = load(args.name)
        if args.cmd == "plan":
            build_command(dom, args.distro, args.user)
            print(plan_text(dom, args.distro, args.user, args.out), end="")
            return 0
        if args.cmd == "build":
            return build(dom, args.distro, args.user, args.out, args.in_vm, recheck=args.recheck)
        t0 = time.time()
        folder = args.inp or default_out(dom["name"])
        missing = [f for f in exports(dom["name"]) if not (folder / f).is_file()]
        if missing:
            raise DominionError([f"{folder} lacks {', '.join(missing)}: run `build {dom['name']}` first"])
        trust_out = args.trust_out or default_trust_out(dom["name"])
        res = measure(dom, folder, trust_out=trust_out)
        res["seconds"] = round(time.time() - t0)
        out = args.out or folder / f"{dom['name']}-measure.json"
        with open(out, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(res, indent=1, ensure_ascii=False) + "\n")
        print(f"{res['places']:,} places, {res['flagged']} flagged, {res['assumed']} assumed; "
              f"{len(res['districts'])} districts; wrote {out}")
        led = res["ledger"]
        print(f"ledger: {led['assumed']:,} assumed ({led['sources']} sources), {led['land']:,} land; "
              f"kernel {led['kernel']}; wrote {trust_out}")
        print("reproduces [expected]" if res["reproduces"] else "DOES NOT reproduce: " + "; ".join(res["mismatches"]))
        return 0 if res["reproduces"] else 1
    except DominionError as e:
        for msg in e.problems:
            print(f"dominion: {msg}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

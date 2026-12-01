from __future__ import annotations

import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import claims as cl  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SCREENS = ROOT / "claims" / "screens.json"
USES = ("screen", "claim", "input", "command-only", "planned")
DATA_RE = re.compile(r"^(rank|topology)/[^/]+\.(json|tsv|gz|xz|txt)$")
TASK_RE = re.compile(r"MR-\d{4}")


def tracked(root: Path) -> list[str]:
    try:
        out = subprocess.run(["git", "ls-files", "rank", "topology"], cwd=root, capture_output=True, text=True,
                             check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return sorted(str(p.relative_to(root)).replace("\\", "/") for d in ("rank", "topology")
                      for p in (root / d).glob("*") if p.is_file())
    return sorted(f for f in out.split() if DATA_RE.match(f))


def web_text(root: Path) -> str:
    return "".join(p.read_text(encoding="utf-8", errors="ignore") for p in (root / "web").rglob("*")
                   if p.is_file() and p.suffix in (".js", ".html"))


def audit(root: Path = ROOT, files: list[str] | None = None) -> tuple[list[str], Counter]:
    declared = json.loads((root / "claims" / "screens.json").read_text(encoding="utf-8"))["files"]
    files = tracked(root) if files is None else files
    registry = cl.load(root / "claims" / "registry.json")
    evidence = {c["evidence"]["file"]: c["id"] for c in registry["claims"]}
    routes = cl.routes_of(root)
    web = web_text(root)
    problems = []
    uses = Counter()
    for f in files:
        d = declared.get(f)
        if d is None:
            problems.append(f"{f}: not declared in claims/screens.json")
            continue
        use = d.get("use")
        uses[use] += 1
        if use not in USES:
            problems.append(f"{f}: use {use!r} is not one of {USES}")
        elif use == "screen":
            if Path(f).name not in web:
                problems.append(f"{f}: declared on a screen, but no file under web/ names it")
            if d.get("where", "").lstrip("#") not in routes:
                problems.append(f"{f}: screen {d.get('where')} is not a game route")
        elif use == "claim":
            if f not in evidence:
                problems.append(f"{f}: declared as claim evidence, but no claim in claims/registry.json uses it")
        elif use == "input":
            consumer = root / d.get("where", "")
            if not consumer.is_file() or Path(f).name not in consumer.read_text(encoding="utf-8", errors="ignore"):
                problems.append(f"{f}: declared as input of {d.get('where')}, which does not name it")
        elif use == "command-only":
            if not d.get("why"):
                problems.append(f"{f}: command-only needs a 'why'")
        elif use == "planned":
            task = d.get("where", "")
            if not TASK_RE.fullmatch(task) or not list((root / "tasks").glob(f"{task}-*.md")):
                problems.append(f"{f}: planned in {task!r}, which is not a task file")
    for f in declared:
        if f not in files:
            problems.append(f"{f}: declared but not a tracked data file")
    return problems, uses


def main(argv: list[str]) -> int:
    problems, uses = audit()
    for p in problems:
        print(p)
    print(", ".join(f"{u} {uses[u]}" for u in USES) + f"; {len(problems)} problems")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STANDARD = ["propext", "Classical.choice", "Quot.sound"]
LINE = re.compile(r"^'([^']+)' (?:depends on axioms: \[([^\]]*)\]|does not depend on any axioms)\s*$")


def parse(text: str) -> dict[str, list[str]]:
    out = {}
    for line in text.splitlines():
        m = LINE.match(line.strip())
        if m:
            out[m.group(1)] = [a.strip() for a in m.group(2).split(",")] if m.group(2) else []
    return out


def record(file: str, text: str, toolchain: str) -> dict:
    theorems = parse(text)
    return {
        "format": "mathrpg-lean-axioms/1",
        "file": file,
        "toolchain": toolchain,
        "theorems": theorems,
        "standard_only": bool(theorems) and all(set(a) <= set(STANDARD) for a in theorems.values()),
        "sorry": any("sorryAx" in a for a in theorems.values()),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Run a Lean file with #print axioms lines and record the axioms of each theorem.")
    ap.add_argument("file")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    run = subprocess.run(["lake", "env", "lean", a.file], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    if run.returncode != 0:
        print(run.stdout + run.stderr, file=sys.stderr)
        return run.returncode or 1
    toolchain = (ROOT / "lean-toolchain").read_text(encoding="utf-8").strip()
    doc = record(a.file, run.stdout, toolchain)
    if not doc["theorems"]:
        print("no #print axioms output found", file=sys.stderr)
        return 1
    (ROOT / a.out).write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    print(f"{len(doc['theorems'])} theorems; standard axioms only: {doc['standard_only']}; sorry: {doc['sorry']}")
    return 0 if doc["standard_only"] and not doc["sorry"] else 1


if __name__ == "__main__":
    sys.exit(main())

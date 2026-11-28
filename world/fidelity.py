"""MathRPG MR-0013 (22.11.2026): statement fidelity (records/design/mathrpg/raid-and-entry.md §2.3).

The kernel shows that *a* statement is proved; a raid must show it is *the* statement. Standard library only.

    py -3 world/fidelity.py goal --goal RiemannHypothesis --claim Raid.rh --export claim.json --pinned rh.json [--binding b.toml]
        The claim's type must be literally the goal constant: matched by name, and the goal's entry in the claim's
        export must carry the same type and body hashes as the goal in the pinned Mathlib (`--pinned`, written by
        `#unfold_statement RiemannHypothesis` against the pinned Mathlib). Strict by default. Only a binding with
        `[goal] allow_unfolded = true` also accepts a claim whose type hash equals the goal's body hash (the goal
        stated unfolded).

    py -3 world/fidelity.py audit --binding b.toml --export x.json --auditor person:<id> --date YYYY-MM-DD
                                  --reading "..." --verdict faithful|"not faithful"|unclear --depth 3
        Records one person's audit of the binding's goal (binding language V8), pinned to the goal's type hash in the
        export. Refused when it breaks V8 (a second audit by the same person, a machine auditor, a bad verdict ...).

    py -3 world/fidelity.py status --binding b.toml --export x.json
        audited (two different persons say faithful, and V8 holds) or not audited.

Exports: the JSON of `#unfold_statement` (Unfold.lean) or of `#export_cone` (Export.lean); several may be given.
"""
from __future__ import annotations

import argparse
import datetime
import importlib.util
import json
import sys
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _world():
    spec = importlib.util.spec_from_file_location("world", HERE / "world.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


world = _world()


# --- exports ------------------------------------------------------------------------------------------------------
def body_hash(decl: dict) -> str | None:
    """The hash of a definition's body: Unfold.lean's `bodyHash`, or Export.lean's `valueHash` of a definition."""
    if decl.get("bodyHash"):
        return str(decl["bodyHash"])
    if decl.get("kind") == "definition" and decl.get("valueHash"):
        return str(decl["valueHash"])
    return None


def type_const(decl: dict) -> str | None:
    """The constant the declaration's type literally is. Unfold.lean records it; for an Export.lean cone (which does
    not), the statement must print as exactly that one name and the name must be among its dependencies."""
    if "typeConst" in decl:
        return decl["typeConst"]
    text = decl.get("statement", "").strip()
    return text if text and " " not in text and text in decl.get("deps", []) else None


def merge(exports: list[dict]) -> tuple[dict, list[str]]:
    """Name → declaration over all exports. Two exports that disagree on a name come from different environments."""
    decls, problems = {}, []
    for export in exports:
        for decl in export.get("declarations", []):
            name = decl["name"]
            if name in decls:
                old = decls[name]
                if str(old.get("typeHash")) != str(decl.get("typeHash")) or body_hash(old) != body_hash(decl):
                    problems.append(f"{name}: the exports disagree on its hashes (two different environments?)")
                continue
            decls[name] = decl
    return decls, problems


# --- goal ---------------------------------------------------------------------------------------------------------
def check_goal(goal: str, claim: str, decls: dict, pinned: dict, allow_unfolded: bool = False) -> list[str]:
    """Problems with `claim` as a proof of the goal `goal`; empty when it is the goal. `decls` is the claim's side
    (merged exports), `pinned` the goal's side (the pinned Mathlib's export)."""
    pin = pinned.get(goal)
    if pin is None:
        return [f"the pinned export has no {goal}"]
    goal_body = body_hash(pin)
    if pin.get("kind") != "definition" or goal_body is None:
        return [f"{goal} is not a definition in the pinned export, so it is not a goal constant"]
    c = decls.get(claim)
    if c is None:
        return [f"the claim {claim} is not in the export"]
    if type_const(c) == goal:
        mine = decls.get(goal)
        if mine is None:
            return [f"{claim} states {goal}, but the export does not carry {goal}'s entry to match its hash "
                    f"(unfold the claim to depth 1 or more)"]
        if str(mine.get("typeHash")) != str(pin.get("typeHash")) or body_hash(mine) != goal_body:
            return [f"{claim} states a {goal}, but not the pinned one: its type or body hash differs"]
        return []
    if str(c.get("typeHash")) == goal_body:
        if allow_unfolded:
            return []
        return [f"{claim} states {goal} unfolded; the binding does not allow that (allow_unfolded = false, the default)"]
    return [f"{claim} does not state {goal}: its type is not the goal constant ({c.get('statement', '?')!r})"]


# --- audits (V8) ----------------------------------------------------------------------------------------------------
def toml_value(value) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, datetime.date):
        return value.isoformat()
    return json.dumps(str(value), ensure_ascii=False)   # a JSON string is a TOML basic string


def audit_block(audit: dict) -> str:
    keys = ("auditor", "date", "reading", "verdict", "depth", "type_hash")
    return "\n[[audit]]\n" + "".join(f"{key} = {toml_value(audit[key])}\n" for key in keys)


def add_audit(binding_path: Path, env: dict, auditor: str, date: str, reading: str, verdict: str, depth: int) -> list[str]:
    """Append one audit to the binding file. Returns the problems that refused it (nothing is written then)."""
    text = binding_path.read_text(encoding="utf-8")
    binding = tomllib.loads(text)
    goal = (binding.get("goal") or {}).get("lean")
    if not goal:
        return ["V8: the binding has no [goal] table naming the statement to audit"]
    target = {d["name"]: d for d in env["declarations"]}.get(goal)
    if target is None:
        return [f"V8: goal {goal} is not a declaration of the export"]
    try:
        day = datetime.date.fromisoformat(date)
    except ValueError:
        return ["V8: date must be YYYY-MM-DD"]
    audit = {"auditor": auditor, "date": day, "reading": reading, "verdict": verdict, "depth": depth,
             "type_hash": str(target["typeHash"])}
    before = set(world.check_audits(env, binding))
    after = world.check_audits(env, binding | {"audit": binding.get("audit", []) + [audit]})
    new = [p for p in after if p not in before]
    if new:
        return new
    updated = text + ("" if text.endswith("\n") else "\n") + audit_block(audit)
    if tomllib.loads(updated).get("audit", [])[-1] != audit:
        return ["internal: the written audit does not read back as given; nothing written"]
    binding_path.write_text(updated, encoding="utf-8")
    return []


# --- command line -----------------------------------------------------------------------------------------------------
def load_exports(paths: list[str]) -> tuple[dict, list[str]]:
    return merge([json.loads(Path(p).read_text(encoding="utf-8")) for p in paths])


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(prog="fidelity.py", description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    g = sub.add_parser("goal")
    g.add_argument("--goal", required=True)
    g.add_argument("--claim", required=True)
    g.add_argument("--export", action="append", required=True)
    g.add_argument("--pinned", action="append", required=True)
    g.add_argument("--binding")
    a = sub.add_parser("audit")
    a.add_argument("--binding", required=True)
    a.add_argument("--export", action="append", required=True)
    a.add_argument("--auditor", required=True)
    a.add_argument("--date", required=True)
    a.add_argument("--reading", required=True)
    a.add_argument("--verdict", required=True)
    a.add_argument("--depth", type=int, required=True)
    s = sub.add_parser("status")
    s.add_argument("--binding", required=True)
    s.add_argument("--export", action="append", required=True)
    args = parser.parse_args(argv)

    decls, problems = load_exports(args.export)
    env = {"declarations": list(decls.values())}
    if args.command == "goal":
        pinned, more = load_exports(args.pinned)
        allow = False
        if args.binding:
            goal_table = tomllib.loads(Path(args.binding).read_text(encoding="utf-8")).get("goal") or {}
            if goal_table.get("lean") != args.goal:
                problems.append(f"the binding's goal is {goal_table.get('lean')!r}, not {args.goal}")
            allow = goal_table.get("allow_unfolded", False) is True
        problems += more + check_goal(args.goal, args.claim, decls, pinned, allow)
        if problems:
            print(f"goal NOT met by {args.claim}:\n  " + "\n  ".join(problems))
            return 1
        how = "literally" if type_const(decls[args.claim]) == args.goal else "unfolded (allowed by the binding)"
        print(f"goal met: {args.claim} states {args.goal} {how}, hashes match the pinned export")
        return 0
    if problems:
        print("exports refused:\n  " + "\n  ".join(problems))
        return 1
    if args.command == "audit":
        problems = add_audit(Path(args.binding), env, args.auditor, args.date, args.reading, args.verdict, args.depth)
        if problems:
            print("audit refused:\n  " + "\n  ".join(problems))
            return 1
        print(f"audit by {args.auditor} recorded in {args.binding}")
    status = world.audit_status(env, tomllib.loads(Path(args.binding).read_text(encoding="utf-8")))
    print(f"{status['goal']}: {status['status']} (faithful: {', '.join(status['faithful']) or 'none'}; "
          f"dissent: {', '.join(status['dissent']) or 'none'})")
    for problem in status["problems"]:
        print("  " + problem)
    return 0 if status["status"] == "audited" or args.command == "audit" else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

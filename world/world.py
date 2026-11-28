"""MathRPG prototype F2 (21.11.2026): the canonical encoder ι₀, the decoder r, the laws, and an ASCII renderer.

Input: the JSON written by ../Export.lean (one declaration's dependency cone). Standard library only.

    py -3 world/world.py check  ivt-cone.json     # encode, decode, check L2-L5, print the verdict
    py -3 world/world.py render ivt-cone.json     # ASCII view of the world around the root
    py -3 world/world.py lock ivt-cone.json world/ivt.binding.toml   # pin the binding's names (writes .lock.json)
    py -3 world/world.py bind ivt-cone.json world/ivt.binding.toml   # check V1-V6 against the lock, then render

formal-foundations.md: §2.2 world sorts, §2.4 laws, §3.1 canonical encoder.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ANCHOR_FIELDS = ("name", "kind", "statement", "deps", "axioms", "typeHash", "valueHash", "distance", "frontier", "value", "fields", "valueDeps", "projection")


def content_hash(decl: dict) -> str:
    """The provenance hash of one declaration (L5): everything about it except its place in the cone."""
    core = {key: decl[key] for key in ("name", "kind", "statement", "deps", "axioms", "typeHash", "valueHash")}
    return hashlib.sha256(json.dumps(core, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


def namespace(name: str) -> str:
    return name.rsplit(".", 1)[0] if "." in name else "_root_"


def sort_of(kind: str) -> str:
    return {"theorem": "Being", "axiom": "Ground"}.get(kind, "Site")


# --- ι₀: environment → world ------------------------------------------------------------------------------------
def encode(env: dict) -> dict:
    entities, regions, paths = {}, {}, []
    by_name = {}
    for decl in env["declarations"]:
        entity_id = "a:" + content_hash(decl)
        region = namespace(decl["name"])
        regions.setdefault(region, {"id": "r:" + region, "sort": "Region", "name": region, "contains": []})
        regions[region]["contains"].append(entity_id)
        entities[entity_id] = {"id": entity_id, "sort": sort_of(decl["kind"]), "region": "r:" + region,
                               "anchor": {key: decl[key] for key in ANCHOR_FIELDS if key != "deps" and key in decl} |
                                         {"externalDeps": sorted(set(decl["deps"]) - set(decl["depsInCone"]))}}
        by_name[decl["name"]] = entity_id
    for decl in env["declarations"]:
        for dep in decl["depsInCone"]:
            paths.append({"from": by_name[decl["name"]], "to": by_name[dep]})
    # the free part (L4): one gate per region, scenery only, no anchor
    scenery = [{"id": "s:gate:" + name, "sort": "Scenery", "region": region["id"], "label": "gate"}
               for name, region in regions.items()]
    return {"root": by_name[env["root"]], "meta": {"depth": env["depth"], "lean": env["lean"]},
            "regions": sorted(regions.values(), key=lambda r: r["name"]), "entities": entities,
            "paths": sorted(paths, key=lambda p: (p["from"], p["to"])), "scenery": scenery}


# --- r: world ⇀ environment (defined on the anchored part only) --------------------------------------------------
def decode(world: dict) -> dict:
    names = {eid: e["anchor"]["name"] for eid, e in world["entities"].items()}
    out = []
    for eid, entity in world["entities"].items():
        anchor = entity["anchor"]
        in_cone = sorted(names[p["to"]] for p in world["paths"] if p["from"] == eid)
        decl = {key: anchor[key] for key in ANCHOR_FIELDS if key != "deps" and key in anchor}
        decl["deps"] = sorted(set(anchor["externalDeps"]) | set(in_cone))
        decl["depsInCone"] = in_cone
        out.append(decl)
    return {"root": names[world["root"]], "depth": world["meta"]["depth"], "lean": world["meta"]["lean"],
            "declarations": out}


def normal(env: dict) -> dict:
    decls = sorted(({**d, "deps": sorted(d["deps"]), "depsInCone": sorted(d["depsInCone"]),
                     "axioms": sorted(d["axioms"])} for d in env["declarations"]), key=lambda d: d["name"])
    return {"root": env["root"], "depth": env["depth"], "lean": env["lean"], "declarations": decls}


def check(env: dict, world: dict | None = None) -> list[str]:
    """L2 round trip, L3 functoriality, L4 conservativity, L5 provenance. Returns the problems found.

    With `world` given (a world loaded from elsewhere, possibly tampered with), the laws are checked on that world
    against the environment; without it, on the canonical encoding ι₀(E)."""
    names_in_env = {d["name"] for d in env.get("declarations", [])}
    problems = []
    if not names_in_env:
        return ["E: the environment has no declarations"]
    if env.get("root") not in names_in_env:
        return [f"E: the root {env.get('root')} is not a declaration of the environment"]
    for d in env["declarations"]:
        for dep in d["depsInCone"]:
            if dep not in names_in_env:
                problems.append(f"E: {d['name']} lists {dep} in its cone, but {dep} is not exported")
    if problems:
        return problems
    world = world if world is not None else encode(env)
    decoded = decode(world)
    if normal(decoded) != normal(env):
        problems.append("L2: r(ι(E)) differs from E")
    names = {e["anchor"]["name"]: eid for eid, e in world["entities"].items()}
    edges = {(p["from"], p["to"]) for p in world["paths"]}
    for decl in env["declarations"]:
        for dep in decl["depsInCone"]:
            if (names.get(decl["name"]), names.get(dep)) not in edges:
                problems.append(f"L3: no path {decl['name']} -> {dep}")
    if len(edges) != sum(len(d["depsInCone"]) for d in env["declarations"]):
        problems.append("L3: paths that are not dependencies")
    if any("anchor" in s for s in world.get("scenery", [])):
        problems.append("L4: scenery carries an anchor")
    # L5: every entity's id is the hash of what it claims to be (its own anchor and paths), and of the declaration
    by_name = {d["name"]: d for d in decoded["declarations"]}
    env_by_name = {d["name"]: d for d in env["declarations"]}
    for eid, entity in world["entities"].items():
        name = entity["anchor"]["name"]
        if eid != "a:" + content_hash(by_name[name]):
            problems.append(f"L5: {name}: the entity's id is not the hash of its own anchor (tampered or stale)")
        elif name not in env_by_name or eid != "a:" + content_hash(env_by_name[name]):
            problems.append(f"L5: {name}: the entity does not match the declaration in the environment")
    if len(world["entities"]) != len(names_in_env):
        problems.append("L2: two declarations share one entity, or an entity is missing")
    return problems


# --- an ASCII renderer (one presentation P among many) -----------------------------------------------------------
MARK = {"Being": "T", "Site": "D", "Ground": "A"}


def render(env: dict, width: int = 100) -> str:
    world = encode(env)
    ents = world["entities"]
    root = ents[world["root"]]
    anchor = root["anchor"]
    lines = []
    bar = "+" + "-" * (width - 2) + "+"
    lines += [bar, "| " + f"BEING  {anchor['name']}".ljust(width - 4) + " |", bar]
    for chunk in wrap(anchor["statement"], width - 6):
        lines.append("|  " + chunk.ljust(width - 6) + "  |")
    ground = ", ".join(anchor["axioms"]) or "none (constructive)"
    lines += [bar, "| " + f"stands on: {ground}".ljust(width - 4) + " |", bar, ""]
    lines.append("Roads out of this place (direct dependencies), grouped by region:")
    direct = sorted((ents[p["to"]] for p in world["paths"] if p["from"] == world["root"]),
                    key=lambda e: (e["region"], e["anchor"]["name"]))
    region = None
    for entity in direct:
        if entity["region"] != region:
            region = entity["region"]
            lines.append(f"  [{region[2:]}]")
        a = entity["anchor"]
        onward = sum(1 for p in world["paths"] if p["from"] == entity["id"])
        tail = " ..." if a["frontier"] else f"  ({onward} roads on)"
        lines.append(f"    {MARK[entity['sort']]}  {a['name'].rsplit('.', 1)[-1]:<38} {a['kind']:<11}{tail}")
    counts = {}
    for entity in ents.values():
        counts[entity["sort"]] = counts.get(entity["sort"], 0) + 1
    lines += ["", "Legend: T being (theorem)  D site (definition, structure, class)  A ground (axiom)  ... frontier",
              f"World: {len(ents)} anchored entities ({', '.join(f'{k} {v}' for k, v in sorted(counts.items()))}), "
              f"{len(world['regions'])} regions, {len(world['paths'])} roads, {len(world['scenery'])} scenery objects"]
    return "\n".join(lines)


def wrap(text: str, width: int) -> list[str]:
    words, lines, line = " ".join(text.split()).split(" "), [], ""
    for word in words:
        if line and len(line) + 1 + len(word) > width:
            lines.append(line)
            line = word
        else:
            line = f"{line} {word}".strip()
    return lines + ([line] if line else [])


# --- bindings (§3.1, §24; spec: records/design/mathrpg/binding-language.md, version 1) ------------------------------
VOCABULARY = {
    None: {"binding", "root", "world", "informal", "condition", "road", "infrastructure", "scenery",
           "goal", "audit",   # V8 (MR-0013): V8 checks their keys, V1 only admits the two tables
           "paper", "fog"},   # V9 (MR-0007): an author's paper and its untagged statements
    "goal": {"lean", "allow_unfolded"},
    "audit": {"auditor", "date", "reading", "verdict", "depth", "type_hash"},
    "world": {"title", "epithet"},
    "informal": {"claim", "motivation", "reading"},
    "condition": {"lean", "says"},
    "road": {"lean", "role"},
    "infrastructure": {"prefixes", "regions"},
    "scenery": {"label"},
    # V9 (MR-0007, 22.11): environments imported from an author's paper, and the statements it leaves untagged
    "paper": {"label", "kind", "title", "statement", "lean", "uses", "proof", "leanok"},
    "fog": {"label"},
}
PAPER_KINDS = {"definition", "lemma", "proposition", "theorem", "corollary", "example", "conjecture", "remark"}


def check_paper(env: dict, binding: dict) -> list[str]:
    """V9: [[paper]] entries have known keys, unique labels, known kinds, `uses` that resolve, Lean names present in
    the export, and `leanok` only where every linked name rests on the three standard axioms; [[fog]] names a paper
    label that has no Lean name."""
    decls = {d["name"]: d for d in env["declarations"]}
    standard = {"propext", "Quot.sound", "Classical.choice"}
    problems, labels = [], {}
    for item in binding.get("paper", []):
        if not isinstance(item, dict):
            problems.append("V9: a [[paper]] entry is not a table")
            continue
        for key in item:
            if key not in VOCABULARY["paper"]:
                problems.append(f"V9: unknown key 'paper.{key}'")
        label = item.get("label")
        if not isinstance(label, str) or not label:
            problems.append("V9: a [[paper]] entry has no label")
            continue
        if label in labels:
            problems.append(f"V9: label '{label}' appears twice")
        labels[label] = item
        if item.get("kind") not in PAPER_KINDS:
            problems.append(f"V9: '{label}' has unknown kind {item.get('kind')!r}")
        for name in item.get("lean", []):
            if name not in decls:
                problems.append(f"V9: '{label}' names '{name}', which is not in the export")
            elif item.get("leanok") and not set(decls[name].get("axioms", [])) <= standard:
                problems.append(f"V9: '{label}' is marked leanok but '{name}' rests on "
                                f"{sorted(set(decls[name].get('axioms', [])) - standard)}")
    for item in binding.get("paper", []):
        if isinstance(item, dict):
            for used in item.get("uses", []):
                if used not in labels:
                    problems.append(f"V9: '{item.get('label')}' uses unknown label '{used}'")
    for item in binding.get("fog", []):
        label = item.get("label") if isinstance(item, dict) else None
        if label not in labels:
            problems.append(f"V9: [[fog]] names unknown label {label!r}")
        elif labels[label].get("lean"):
            problems.append(f"V9: '{label}' is fog but has Lean names")
    return problems


def binding_names(binding: dict) -> list[str]:
    """Every Lean name the binding refers to (§3)."""
    return [binding.get("root", "")] + [item.get("lean", "") for key in ("condition", "road") for item in binding.get(key, [])]


def lock(env: dict, binding: dict) -> dict:
    """The pins (§1): name → content hash of that declaration in this cone."""
    decls = {d["name"]: d for d in env["declarations"]}
    return {"binding": 1, "lean": env["lean"],
            "pins": {name: content_hash(decls[name]) for name in sorted(set(binding_names(binding))) if name in decls}}


def check_binding(env: dict, binding: dict, pins: dict | None = None) -> list[str]:
    """V1-V6 and V8 of the spec (V7 is the encounter check in encounter.py). A binding that passes keeps laws L1-L5
    (spec §5); one without `goal` and `audit` is checked exactly as before V8."""
    decls = {d["name"]: d for d in env["declarations"]}
    problems = []
    # V1: version and closed vocabulary
    if binding.get("binding") != 1:
        problems.append("V1: unknown binding language version")
    for key in binding:
        if key not in VOCABULARY[None]:
            problems.append(f"V1: unknown key '{key}'")
    for table in ("world", "informal", "infrastructure"):
        for key in binding.get(table, {}):
            if key not in VOCABULARY[table]:
                problems.append(f"V1: unknown key '{table}.{key}'")
    for table in ("condition", "road", "scenery"):
        for item in binding.get(table, []):
            for key in item:
                if key not in VOCABULARY[table] and not (table == "scenery" and key == "lean"):
                    problems.append(f"V1: unknown key '{table}.{key}'")
    # V5: the root
    if binding.get("root") != env["root"]:
        problems.append("V5: binding root is not the cone's root")
    # V2: references resolve, and match the lock
    for name in binding_names(binding):
        if name not in decls:
            problems.append(f"V2: {name or '(empty)'} is not a declaration of the cone")
    if pins is None:
        problems.append("V2: no lock file; run 'world.py lock' and read what it pins")
    else:
        for name in sorted(set(binding_names(binding))):
            if name in decls and pins.get("pins", {}).get(name) != content_hash(decls[name]):
                problems.append(f"V2: {name} changed since it was locked (or is not locked)")
    # V3: roads are direct dependencies of the root
    root = decls.get(env["root"], {"depsInCone": []})
    roads = [item.get("lean") for item in binding.get("road", [])]
    for name in roads:
        if name in decls and name not in root["depsInCone"]:
            problems.append(f"V3: road {name} is not a direct dependency of the root")
    # V4: scenery carries no anchor
    for item in binding.get("scenery", []):
        if "lean" in item:
            problems.append("V4: scenery may not name a declaration")
    # V6: no duplicate roads, the root is not its own condition
    if len(roads) != len(set(roads)):
        problems.append("V6: a road is named twice")
    if any(item.get("lean") == env["root"] for item in binding.get("condition", [])):
        problems.append("V6: the root cannot be its own condition")
    problems += check_paper(env, binding)   # V9: an author's paper imported with world/latex_import.py
    return problems + check_audits(env, binding)


# --- V8: the goal and its audits (MR-0013; design/binding-language.md §V8) ----------------------------------------
VERDICTS = ("faithful", "not faithful", "unclear")


def check_audits(env: dict, binding: dict) -> list[str]:
    """V8. A binding without `goal` and `audit` passes untouched. Each audit is one person's reading of the goal's
    statement, pinned to the type hash they read; one auditor audits a goal once; a machine never audits."""
    import datetime
    goal, audits = binding.get("goal"), binding.get("audit", [])
    if goal is None and not audits:
        return []
    problems = []
    if not isinstance(goal, dict):
        return ["V8: audits need a [goal] table naming the statement they read"]
    for key in goal:
        if key not in VOCABULARY["goal"]:
            problems.append(f"V8: unknown key 'goal.{key}'")
    if not isinstance(goal.get("allow_unfolded", False), bool):
        problems.append("V8: goal.allow_unfolded must be true or false")
    decls = {d["name"]: d for d in env.get("declarations", [])}
    name = goal.get("lean", "")
    target = decls.get(name)
    if target is None:
        problems.append(f"V8: goal {name or '(empty)'} is not a declaration of the export")
    if not isinstance(audits, list):
        return problems + ["V8: audit must be an array of tables ([[audit]])"]
    seen = set()
    for i, audit in enumerate(audits, 1):
        who = audit.get("auditor", "")
        label = f"audit {i} ({who or 'no auditor'})"
        for key in audit:
            if key not in VOCABULARY["audit"]:
                problems.append(f"V8: {label}: unknown key 'audit.{key}'")
        for key in sorted(VOCABULARY["audit"]):
            if key not in audit:
                problems.append(f"V8: {label}: missing '{key}'")
        if not (isinstance(who, str) and who.startswith("person:") and len(who) > len("person:")):
            problems.append(f"V8: {label}: an auditor is a person ('person:<id>'); a machine cannot audit")
        elif who in seen:
            problems.append(f"V8: {label}: {who} has already audited this goal; one audit per auditor")
        else:
            seen.add(who)
        date = audit.get("date")
        if not isinstance(date, datetime.date) or isinstance(date, datetime.datetime):
            try:
                datetime.date.fromisoformat(str(date))
            except ValueError:
                problems.append(f"V8: {label}: date must be YYYY-MM-DD")
        if not (isinstance(audit.get("reading"), str) and audit["reading"].strip()):
            problems.append(f"V8: {label}: the informal reading is empty")
        if audit.get("verdict") not in VERDICTS:
            problems.append(f"V8: {label}: verdict must be one of {', '.join(VERDICTS)}")
        depth = audit.get("depth")
        if not (isinstance(depth, int) and not isinstance(depth, bool) and depth >= 0):
            problems.append(f"V8: {label}: depth must be a whole number ≥ 0 (the unfold depth the auditor saw)")
        if target is not None and "type_hash" in audit and str(audit["type_hash"]) != str(target.get("typeHash")):
            problems.append(f"V8: {label}: read a different statement of {name} (type hash {audit['type_hash']}, "
                            f"now {target.get('typeHash')}); the audit is stale")
    return problems


def audit_status(env: dict, binding: dict) -> dict:
    """`audited` when V8 holds and two different persons say `faithful`; otherwise `not audited`."""
    problems = check_audits(env, binding)
    audits = binding.get("audit", []) if isinstance(binding.get("audit", []), list) else []
    faithful = sorted({a.get("auditor") for a in audits if a.get("verdict") == "faithful"})
    dissent = sorted({a.get("auditor") for a in audits if a.get("verdict") in ("not faithful", "unclear")})
    audited = not problems and len(faithful) >= 2
    return {"goal": (binding.get("goal") or {}).get("lean"), "status": "audited" if audited else "not audited",
            "faithful": faithful, "dissent": dissent, "problems": problems}


def render_bound(env: dict, binding: dict, width: int = 100) -> str:
    world = encode(env)
    ents, root_id = world["entities"], world["root"]
    by_name = {e["anchor"]["name"]: e for e in ents.values()}
    roads = {r["lean"]: r["role"] for r in binding.get("road", [])}
    infra = binding.get("infrastructure", {})
    bar = "+" + "-" * (width - 2) + "+"
    row = lambda text: "| " + text.ljust(width - 4) + " |"
    lines = [bar, row(binding["world"]["title"].upper()), row(f"the {binding['world']['epithet']}"), bar]
    for chunk in wrap(binding["informal"]["claim"], width - 4):
        lines.append(row(chunk))
    lines += [row(""), row("Lean: " + env["root"] + "   stands on: " + ", ".join(by_name[env["root"]]["anchor"]["axioms"])), bar, ""]
    lines.append("Conditions of the encounter (the Refuter may challenge each):")
    for item in binding.get("condition", []):
        lines.append(f"  ?  {item['says']:<62} [{item['lean']}]")
    lines += ["", "The idea road:"]
    for i, (name, role) in enumerate(roads.items(), 1):
        onward = sum(1 for p in world["paths"] if p["from"] == by_name[name]["id"])
        lines.append(f"  {i}. {role:<62} [{name}, {onward} roads on]")
    direct = [ents[p["to"]]["anchor"]["name"] for p in world["paths"] if p["from"] == root_id]
    hidden = [n for n in direct if n not in roads and (namespace(n) in infra.get("regions", [])
              or n.rsplit(".", 1)[-1].startswith(tuple(infra.get("prefixes", []))))]
    other = [n for n in direct if n not in roads and n not in hidden]
    lines += ["", f"Infrastructure roads (collapsed): {len(hidden)}",
              f"Other sites on the way: {', '.join(sorted(n.rsplit('.', 1)[-1] for n in other))}",
              "", "Scenery: " + "; ".join(s["label"] for s in binding.get("scenery", []))]
    return "\n".join(lines)


def load_binding(path: str) -> tuple[dict, dict | None]:
    import tomllib
    binding = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    lock_path = Path(path).with_suffix(".lock.json")
    pins = json.loads(lock_path.read_text(encoding="utf-8")) if lock_path.exists() else None
    return binding, pins


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")  # the Windows console defaults to cp1254, which has no ι₀
    if len(argv) == 3 and argv[0] in ("bind", "lock"):
        env = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
        binding, pins = load_binding(argv[2])
        if argv[0] == "lock":
            pins = lock(env, binding)
            Path(argv[2]).with_suffix(".lock.json").write_text(json.dumps(pins, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            print(f"locked {len(pins['pins'])} names:")
            for name, digest in pins["pins"].items():
                print(f"  {digest}  {name}")
        problems = check(env) + check_binding(env, binding, pins)
        if problems:
            print("binding refused:\n  " + "\n  ".join(problems))
            return 1
        if argv[0] == "bind":
            print(render_bound(env, binding))
        return 0
    if len(argv) != 2 or argv[0] not in ("check", "render"):
        print(__doc__)
        return 2
    env = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
    if argv[0] == "render":
        print(render(env))
        return 0
    problems = check(env)
    print(f"{len(env['declarations'])} declarations: " + ("laws L2-L5 hold" if not problems else "PROBLEMS"))
    for problem in problems:
        print("  " + problem)
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

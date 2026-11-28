"""Build a mathrpg-paper/1 document from a world package and a verified contribution log slice."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

if __package__:
    from . import contrib
else:
    import contrib

SCHEMA = "mathrpg-paper/1"
CREDIT = {
    "route": ("Methodology", "Software"),
    "fog": ("Investigation", "Software"),
    "audit": ("Validation",),
    "replicate": ("Validation",),
}
AI_MODES = {"ai-recorded": "recorded", "ai-declared": "declared"}


def strings(values):
    return sorted(set(values))


def by_key(rows, key):
    indexed = {}
    for row in rows:
        value = row[key]
        if value in indexed:
            raise ValueError(f"duplicate {key}: {value}")
        indexed[value] = row
    return indexed


def paragraph_digest(text):
    return contrib.sha256(text)


def build_spec(world, log, *, start=0, stop=None, editors=()):
    """Build from effective entries with original sequence numbers in [start, stop)."""
    problems = contrib.verify(log)
    if problems:
        raise ValueError("invalid contribution log: " + "; ".join(problems))
    if stop is None:
        stop = len(log)
    if not 0 <= start <= stop <= len(log):
        raise ValueError("invalid contribution log slice bounds")
    effective, _ = contrib.effective(log, editors)
    places = by_key(world["lean"]["declarations"], "name")
    members = by_key(world["members"], "id")
    metadata = world.get("places", {})
    if metadata.keys() - places.keys():
        raise ValueError("paper metadata contains a place absent from the Lean view")

    theorems = []
    bib_keys = set()
    arxiv_ids = set()
    for name, declaration in sorted(places.items()):
        place = metadata.get(name, {})
        bib_keys.update(place.get("bib", []))
        arxiv_ids.update(place.get("arxiv", []))
        # Compare claims even for non-theorem places represented in the view.
        uses = strings(dep for dep in declaration["depsInCone"] if dep in places)
        if "uses" in place and strings(place["uses"]) != uses:
            raise ValueError(f"{name}: claimed uses differ from Lean dependencies in view")
        if declaration["kind"] == "theorem":
            theorems.append({
                "lean": name,
                "hash": declaration["typeHash"],
                "review": place.get("review", "unreviewed"),
                "statement": declaration["statement"],
                "uses": uses,
            })

    roles = {}
    ai_use = []
    drafted = set()
    approved = set()
    for _, entry in effective:
        if entry["retracted"] or not start <= entry["seq"] < stop:
            continue
        who, kind, how = entry["who"], entry["kind"], entry["how"]
        mode = how["mode"]
        member = members[who]
        if member["type"] == "human":
            roles.setdefault(who, set()).update(CREDIT[kind])
        elif member["type"] != "ai":
            raise ValueError(f"unknown member type for {who}")
        if mode == "human":
            if member["type"] != "human":
                raise ValueError(f"AI member {who} cannot make a human contribution")
            if kind == "audit":
                approved.update(set(entry["on"]) & drafted)
        else:
            model, version = how.get("model"), how.get("version")
            ai_use.append({
                "model": model, "version": version,
                "step": kind, "evidence": AI_MODES[mode],
            })
            drafted.update(entry["what"])
            approved.difference_update(entry["what"])

    paragraphs = []
    for text in world["paragraphs"]:
        digest = paragraph_digest(text)
        paragraphs.append({"text": text, "ai_drafted": digest in drafted,
                           "human_approved": digest in approved})

    records = world.get("references", {})
    bib = records.get("bib", {})
    arxiv = records.get("arxiv", {})
    # A referenced BibTeX record can link to a specific cached arXiv version.
    arxiv_ids.update(bib[key]["arxiv"] for key in bib_keys if bib[key].get("arxiv"))
    verification = world["verification"]
    return {
        "schema": SCHEMA,
        "title": world["title"],
        "authors": [{"id": who, "name": members[who]["name"], "roles": strings(roles[who])}
                    for who in sorted(roles)],
        "ai_use": ai_use,
        "theorems": theorems,
        "paragraphs": paragraphs,
        "references": {"bib": {key: bib[key] for key in sorted(bib_keys)},
                       "arxiv": {key: arxiv[key] for key in sorted(arxiv_ids)}},
        "verification": {
            "toolchain": verification["toolchain"],
            "mathlib": verification["mathlib"],
            "axioms": strings(axiom for place in places.values() for axiom in place["axioms"]),
            "build_hash": verification["build_hash"],
            "reproduce": verification["reproduce"],
        },
    }


def validate_spec(spec, world, log, *, start=0, stop=None, editors=()):
    """Check the full document against the original inputs."""
    if spec != build_spec(world, log, start=start, stop=stop, editors=editors):
        raise ValueError("paper spec differs from the world package and contribution slice")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("world", type=Path)
    parser.add_argument("log", type=Path)
    parser.add_argument("--start", type=int, default=0, help="first original sequence number")
    parser.add_argument("--stop", type=int, help="exclusive original sequence bound")
    parser.add_argument("--editor", action="append", default=[], help="authorized log editor ID")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        spec = build_spec(json.loads(args.world.read_text(encoding="utf-8")),
                          contrib.load(args.log), start=args.start, stop=args.stop, editors=args.editor)
        args.output.write_bytes((json.dumps(spec, indent=2, sort_keys=True, ensure_ascii=False)
                                 + "\n").encode("utf-8"))
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(2, f"paper: {error}\n")
    print(f"wrote {args.output}")


if __name__ == "__main__":
    main()

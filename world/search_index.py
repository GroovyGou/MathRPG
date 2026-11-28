"""Write a place search index from a world3d scene using only the standard library."""

import argparse
import json
from pathlib import Path
import re


def build_index(scene):
    """Keep scene order and omit hidden map anchors, which are not places."""
    return [
        {
            "name": node["name"],
            "parts": [part for part in re.split(r"[._]", node["name"]) if part],
            "rank": node["rank"],
            "district": node.get("district", node.get("group")),
        }
        for node in scene["nodes"] if not node.get("hidden")
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    scene = json.loads(args.scene.read_text(encoding="utf-8"))
    with args.out.open("w", encoding="utf-8", newline="\n") as output:
        json.dump(build_index(scene), output, ensure_ascii=False, indent=2)
        output.write("\n")


if __name__ == "__main__":
    main()

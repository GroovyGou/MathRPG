"""Numbers of places in a world: rank.item (records/design/mathrpg/visual-grammar.md §3). Standard library only.

One function, used by every view (web page, LaTeX, board), so a place has the same number everywhere.
  rank  the true mathematical rank (MathRank.lean, read from a rank TSV: name, rank, next)
  item  the position, by name, among the places of the same rank that the world shows
A world shows the places of its exported cone that have a rank (plumbing, members and ground have none). Numbering
inside the shown set, not inside the whole closure, keeps numbers short and without gaps (1, 2, 3 … per rank).
"""
from __future__ import annotations

from collections import defaultdict
from pathlib import Path


def read_ranks(path: str | Path) -> dict[str, int]:
    ranks = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.strip():
            name, rank, _next = line.split("\t")
            ranks[name] = int(rank)
    return ranks


def numbers(shown: list[str] | set[str], ranks: dict[str, int]) -> dict[str, str]:
    by_rank = defaultdict(list)
    for name in set(shown):
        if name in ranks:
            by_rank[ranks[name]].append(name)
    out = {}
    for rank, names in by_rank.items():
        for i, name in enumerate(sorted(names), 1):
            out[name] = f"{rank}.{i}"
    return out


def world_numbers(env: dict, ranks: dict[str, int]) -> dict[str, str]:
    """The numbers of a world: every declaration of the exported cone that has a rank."""
    return numbers([d["name"] for d in env["declarations"]], ranks)

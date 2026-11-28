"""Reduced Betti numbers over GF(2) of a realm's proper part (22.11.2026, MR-0006). Standard library only.

    py -3 world/homology.py ivt-cone.json [--top NAME] [--max-chains N]
    py -3 world/homology.py ivt-cone.json ivt-cone-d6.json --highest 12 --json rank/homology-ivt.json

A realm is the cone below one place; its proper part is everything strictly below that place. world/topology.py gives
its reduced Euler characteristic, the Möbius number mu (Hall's theorem). Here the homology itself:

* the proper part is a finite T0 space; its order complex (chains as simplices) has the same weak homotopy type
  (McCord), so the reduced Betti numbers of the order complex are those of the realm's proper part;
* first a reduction: a beat point (exactly one lower cover, or exactly one upper cover) can be removed without
  changing the homotopy type (Stong). Removing them until none is left gives the core, often much smaller;
* then the chains of the core are enumerated (refused beyond --max-chains) and the boundary matrices are reduced by
  Gaussian elimination over GF(2), one Python int per simplex as a bit set of its faces;
* the alternating sum of the reduced Betti numbers must equal mu (Euler-Poincaré); the command fails loudly if not.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path

_spec = importlib.util.spec_from_file_location("topology", Path(__file__).with_name("topology.py"))
topo = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(topo)

MAX_CHAINS = 2_000_000


class TooManyChains(ValueError):
    """The order complex has more chains than the limit allows."""


def _bitsets(elements, below: dict) -> tuple[list, list[int], list[int]]:
    """Index the elements along a linear extension (fewer elements below first) and give each its strictly-below
    and strictly-above sets as bit sets, restricted to the elements."""
    elems = sorted(elements, key=lambda x: (len(below[x]), str(x)))
    at = {x: i for i, x in enumerate(elems)}
    down = [0] * len(elems)
    for i, x in enumerate(elems):
        m = 0
        for y in below[x]:
            j = at.get(y)
            if j is not None:
                m |= 1 << j
        down[i] = m
    up = [0] * len(elems)
    for i, m in enumerate(down):
        while m:
            low = m & -m
            up[low.bit_length() - 1] |= 1 << i
            m ^= low
    return elems, down, up


def reduce_beat_points(elements, below: dict) -> tuple[set, int]:
    """Stong's reduction: repeatedly remove a point whose strictly-below set has a maximum (one lower cover) or
    whose strictly-above set has a minimum (one upper cover). Returns the core and the number of points removed.

    Along a linear extension the maximum of a set can only be its highest index and the minimum its lowest, so each
    test is two bit-set operations."""
    elems, down, up = _bitsets(elements, below)
    alive = (1 << len(elems)) - 1
    removed = 0
    changed = True
    forward = True
    while changed:
        changed = False
        order = range(len(elems)) if forward else range(len(elems) - 1, -1, -1)
        for i in order:
            bit = 1 << i
            if not alive & bit:
                continue
            b = down[i] & alive
            if b:
                top = b.bit_length() - 1
                if (down[top] & alive) | (1 << top) == b:      # b has a maximum: one lower cover
                    alive ^= bit
                    removed += 1
                    changed = True
                    continue
            a = up[i] & alive
            if a:
                low = (a & -a).bit_length() - 1
                if (up[low] & alive) | (1 << low) == a:        # a has a minimum: one upper cover
                    alive ^= bit
                    removed += 1
                    changed = True
        forward = not forward
    return {x for i, x in enumerate(elems) if alive >> i & 1}, removed


def chain_counts(elements, below: dict) -> list[int]:
    """Number of chains with k + 1 elements (k-simplices of the order complex), k = 0, 1, ..."""
    elems, down, _ = _bitsets(elements, below)
    ending = []                       # ending[i][k] = chains of k + 1 elements with top element i
    totals: list[int] = []
    for i, m in enumerate(down):
        c = [1]
        while m:
            low = m & -m
            j = low.bit_length() - 1
            for k, v in enumerate(ending[j]):
                if k + 1 < len(c):
                    c[k + 1] += v
                else:
                    c.append(v)
            m ^= low
        ending.append(c)
        for k, v in enumerate(c):
            if k < len(totals):
                totals[k] += v
            else:
                totals.append(v)
    return totals


def order_complex(elements, below: dict, max_chains: int = MAX_CHAINS) -> dict:
    """The order complex: chains[k] lists the k-simplices, each a tuple of vertex indices increasing along the order.
    Refuses (TooManyChains) before building anything when there are more than max_chains chains in all."""
    counts = chain_counts(elements, below)
    if sum(counts) > max_chains:
        raise TooManyChains(f"the order complex has {sum(counts):,} chains (per dimension {counts}), more than "
                            f"--max-chains {max_chains:,}: refused")
    elems, down, up = _bitsets(elements, below)
    chains: list[list[tuple[int, ...]]] = [[(i,) for i in range(len(elems))]] if elems else []
    while chains and chains[-1]:
        longer = []
        for c in chains[-1]:
            m = up[c[-1]]
            while m:
                low = m & -m
                longer.append(c + (low.bit_length() - 1,))
                m ^= low
        if not longer:
            break
        chains.append(longer)
    return {"vertices": elems, "chains": chains}


def _rank_gf2(rows: list[int]) -> int:
    """Rank over GF(2) of rows given as bit sets (sparse Gaussian elimination, pivots by highest bit)."""
    pivots: dict[int, int] = {}
    for v in rows:
        while v:
            h = v.bit_length() - 1
            p = pivots.get(h)
            if p is None:
                pivots[h] = v
                break
            v ^= p
    return len(pivots)


def betti_gf2(complex_: dict) -> dict[int, int]:
    """Reduced Betti numbers over GF(2), {dimension: value} from -1 to the top dimension (-1 only for the empty
    complex, whose reduced homology is GF(2) in degree -1)."""
    chains = complex_["chains"]
    if not chains:
        return {-1: 1}
    ranks = [1]                       # rank of the augmentation C_0 -> GF(2): one, since C_0 is not empty
    for k in range(1, len(chains)):
        index = {s: i for i, s in enumerate(chains[k - 1])}
        rows = []
        for s in chains[k]:
            v = 0
            for j in range(len(s)):
                v |= 1 << index[s[:j] + s[j + 1:]]
            rows.append(v)
        ranks.append(_rank_gf2(rows))
    ranks.append(0)
    return {k: len(chains[k]) - ranks[k] - ranks[k + 1] for k in range(len(chains))}


def homology(elements, below: dict, *, reduce: bool = True, max_chains: int = MAX_CHAINS) -> dict:
    """Reduced GF(2) Betti numbers of the poset (elements, strictly below), with the beat-point reduction first."""
    elements = set(elements)
    core, removed = reduce_beat_points(elements, below) if reduce else (elements, 0)
    cx = order_complex(core, below, max_chains)
    betti = betti_gf2(cx)
    return {"size": len(elements), "removed": removed, "core": len(core), "chains": [len(c) for c in cx["chains"]],
            "betti": betti, "euler": sum(-b if k % 2 else b for k, b in betti.items())}


def realm(top: str, below: dict, max_chains: int = MAX_CHAINS) -> dict:
    """The proper part of the realm under top: Betti numbers, and the Euler-Poincaré check against mobius_to_top."""
    mu = topo.mobius_to_top(top, below)
    out = {"top": top, "mu": mu}
    try:
        h = homology(below[top], below, max_chains=max_chains)
    except TooManyChains as error:
        out["refused"] = str(error)
        return out
    out.update(h)
    out["euler_ok"] = h["euler"] == mu
    nonzero = [k for k, b in h["betti"].items() if b]
    out["degrees"] = nonzero
    return out


def world_order(env: dict) -> tuple[dict, dict, str]:
    """ranks, strictly-below sets and the root place of a world, exactly as topology.analyse finds them."""
    m = topo.rank.math_rank(env)
    down, ranks = topo.place_order(env, m)
    below = topo.below_sets(down, ranks)
    root = min(m["chain"][0].split(" = "))          # as in topology.analyse
    root = root if root in ranks else next(r for r in ranks if r in m["chain"][0])
    return ranks, below, root


def describe(r: dict, ranks: dict) -> list[str]:
    lines = [f"{r['top']} (rank {ranks.get(r['top'], '?')}): mu = {r['mu']}"]
    if "refused" in r:
        return lines + [f"  {r['refused']}"]
    lines.append(f"  proper part {r['size']} places; beat points removed {r['removed']}; core {r['core']} places")
    lines.append(f"  chains per dimension {r['chains']}")
    lines.append("  reduced Betti numbers over GF(2): " +
                 ", ".join(f"b~{k} = {b}" for k, b in r["betti"].items()))
    if r["euler_ok"]:
        where = ", ".join(f"degree {k}" for k in r["degrees"]) or "nowhere (all reduced Betti numbers are 0)"
        lines.append(f"  Euler-Poincaré: alternating sum {r['euler']} = mu {r['mu']}; homology in {where}")
    else:
        lines.append(f"  EULER-POINCARÉ FAILED: alternating sum {r['euler']} != mu {r['mu']}")
    return lines


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("inputs", type=Path, nargs="+", help="world exports (ivt-cone.json ...)")
    parser.add_argument("--top", help="the place whose realm is computed (default: the world's root)")
    parser.add_argument("--max-chains", type=int, default=MAX_CHAINS)
    parser.add_argument("--highest", type=int, default=0, help="also the K highest places (as topology's loops_under)")
    parser.add_argument("--json", type=Path, help="write all results as JSON")
    args = parser.parse_args(argv)
    report, failed = {"max_chains": args.max_chains, "worlds": {}}, False
    for path in args.inputs:
        env = json.loads(path.read_text(encoding="utf-8"))
        ranks, below, root = world_order(env)
        top = args.top or root
        if top not in below:
            print(f"{path}: {top} is not a place of this world")
            return 1
        tops = [top] + [p for p in sorted(ranks, key=lambda x: -ranks[x])[:args.highest] if p != top]
        print(f"{path.name}: {len(ranks)} places")
        results = []
        for t in tops:
            r = realm(t, below, args.max_chains)
            r["rank"] = ranks[t]
            results.append(r)
            print("\n".join(describe(r, ranks)))
            failed |= r.get("euler_ok") is False
        report["worlds"][path.name] = {
            "places": len(ranks), "root": root, "results": results,
            "refused": [r["top"] for r in results if "refused" in r]}
    if args.json:
        args.json.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
        print(f"wrote {args.json}")
    if failed:
        print("FAILED: Euler-Poincaré does not hold for at least one realm (see above)", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main(sys.argv[1:]))
    except ValueError as error:          # a world with nothing to rank: say so, no traceback
        print(f"cannot rank: {error}")
        raise SystemExit(1)

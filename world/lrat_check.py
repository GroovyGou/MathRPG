from __future__ import annotations

import sys
from pathlib import Path

DESCRIPTION = "An independent LRAT checker (RUP steps with hints, deletions); RAT steps are refused."


class LratError(ValueError):
    pass


def read_cnf(path: Path) -> list[list[int]]:
    clauses, cur = [], []
    with open(path, encoding="ascii") as fh:
        for line in fh:
            if not line.strip() or line[0] in "cp%":
                continue
            for tok in line.split():
                x = int(tok)
                if x == 0:
                    clauses.append(cur)
                    cur = []
                else:
                    cur.append(x)
    if cur:
        clauses.append(cur)
    return clauses


def check(clauses: list[list[int]], proof_lines, limit_steps: int | None = None) -> dict:
    db: dict[int, list[int]] = {i + 1: c for i, c in enumerate(clauses)}
    steps = deletions = 0
    empty = False
    for raw in proof_lines:
        tok = raw.split()
        if not tok or tok[0] == "c":
            continue
        cid = int(tok[0])
        if tok[1] == "d":
            for t in tok[2:]:
                k = int(t)
                if k == 0:
                    break
                db.pop(k, None)
            deletions += 1
            continue
        i = 1
        lits = []
        while tok[i] != "0":
            lits.append(int(tok[i]))
            i += 1
        hints = [int(t) for t in tok[i + 1:-1]]
        if tok[-1] != "0":
            raise LratError(f"step {cid}: line does not end with 0")
        if any(h < 0 for h in hints):
            raise LratError(f"step {cid}: RAT hints are not supported")
        if cid in db:
            raise LratError(f"step {cid}: id already used")
        assign = {-l for l in lits}
        ok = False
        for h in hints:
            c = db.get(h)
            if c is None:
                raise LratError(f"step {cid}: hint {h} is not an active clause")
            free = [l for l in c if -l not in assign]
            if any(l in assign for l in free):
                raise LratError(f"step {cid}: hint {h} is already satisfied")
            if not free:
                ok = True
                break
            if len(free) > 1:
                raise LratError(f"step {cid}: hint {h} is not unit")
            assign.add(free[0])
        if not ok:
            raise LratError(f"step {cid}: hints do not reach a conflict")
        db[cid] = lits
        steps += 1
        if not lits:
            empty = True
            break
        if limit_steps is not None and steps >= limit_steps:
            break
    return {"steps": steps, "deletions": deletions, "empty_clause": empty}


def main(argv: list[str]) -> int:
    clauses = read_cnf(Path(argv[0]))
    with open(argv[1], encoding="ascii") as fh:
        try:
            r = check(clauses, fh)
        except LratError as e:
            print("refused:", e)
            return 1
    print("verified" if r["empty_clause"] else "no empty clause", r)
    return 0 if r["empty_clause"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

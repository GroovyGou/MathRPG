"""Pack the lite Mathlib tables for the aphorism lab in the browser (web/play/aphorism/).

    py -3 -I world/aphorism_pack.py                 write rank/aphorism-web/ (about 7 MB, generated output)
    py -3 -I world/aphorism_pack.py --out DIR       write somewhere else

The pack holds the places the 213 worlds stand on, what each one uses directly, its rank, folder, axioms and
statement form. Every world's view is the same as with the full tables, so world results match the command line tool.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import importlib.util
import json
import sys
from array import array
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FORMAT = "mathrpg-aphorism-web/1"
OUT = ROOT / "rank" / "aphorism-web"


def _spec_module():
    spec = importlib.util.spec_from_file_location("aphorism_spec", ROOT / "world" / "aphorism_spec.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["aphorism_spec"] = module
    spec.loader.exec_module(module)
    return module


def varints(rows) -> bytes:
    out = bytearray()

    def put(v: int) -> None:
        while v >= 128:
            out.append((v & 127) | 128)
            v >>= 7
        out.append(v)

    for row in rows:
        put(len(row))
        prev = 0
        for j in row:
            put(j - prev)
            prev = j
    return bytes(out)


def build(model, out: Path) -> dict:
    n = len(model.names)
    rows = [sorted(set(model.down(i))) for i in range(n)]
    folders = model.folders
    table: list[str] = []
    index: dict[str, int] = {}
    folder_ids = array("H")
    for f in folders:
        if f is None:
            folder_ids.append(0)
            continue
        if f not in index:
            index[f] = len(table) + 1
            table.append(f)
        folder_ids.append(index[f])
    try:
        axbits = bytes(model.axbits)
        has_axioms = True
    except Exception:
        axbits = bytes([255]) * n
        has_axioms = False
    try:
        logic = bytearray()
        for form in model.logic:
            logic.extend([255, 255, 255, 255] if form is None else [min(254, v) for v in form])
        has_logic = True
    except Exception:
        logic = bytearray([255]) * (4 * n)
        has_logic = False
    ranks = array("i", model.rank)
    if sys.byteorder != "little":
        ranks.byteswap()
        folder_ids.byteswap()
    parts = {
        "names.txt.gz": "\n".join(model.names).encode("utf-8"),
        "ranks.i32.gz": ranks.tobytes(),
        "edges.varint.gz": varints(rows),
        "folders.u16.gz": folder_ids.tobytes(),
        "axioms.u8.gz": axbits,
        "logic.u8x4.gz": bytes(logic),
    }
    out.mkdir(parents=True, exist_ok=True)
    shas = {}
    for name, data in parts.items():
        packed = gzip.compress(data, 9, mtime=0)
        (out / name).write_bytes(packed)
        shas[name] = hashlib.sha256(packed).hexdigest()
    lite_manifest = ROOT / "rank" / "mathlib-lite.json"
    rev = json.loads(lite_manifest.read_text(encoding="utf-8")).get("mathlib_rev") if lite_manifest.exists() else None
    meta = {"format": FORMAT, "mathlib_rev": rev, "places": n, "edges": sum(len(r) for r in rows),
            "worlds": dict(sorted(model.worlds.items())), "folders": table,
            "has_axioms": has_axioms, "has_logic": has_logic, "notes": list(model.notes), "sha256": shas}
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    return meta


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args(argv)
    sp = _spec_module()
    model = sp.MathlibModel(ROOT, lite_only=True)
    meta = build(model, args.out)
    size = sum((args.out / f).stat().st_size for f in meta["sha256"])
    print(f"packed {meta['places']} places, {meta['edges']} edges, {len(meta['worlds'])} worlds: "
          f"{size / 1e6:.1f} MB in {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

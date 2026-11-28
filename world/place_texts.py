"""Place texts (MR-0016): Mathlib's docstrings and readable statements per place, in 256 lazy shards, plus our own
short texts per kind and for the three axioms that count as land.

    python3 -I world/place_texts.py export [--from LO] [--to HI] [--dir web/texts]
        runs MathRank.lean's `#place_texts_part` (head + the place-texts tail, `lake env lean`) for the shards LO..HI
        (default 0..255) and records the run in <dir>/index.json; split a full export into parts of a few minutes
    python3 -I world/place_texts.py texts [--dir web/texts]
        writes kinds.json and axioms.json (the draft texts, verbatim) and index.json's fixed fields
    python3 -I world/place_texts.py --check [--dir web/texts] [--max-bytes N]
        fails when a shard is over 1 MB, a name is in two shards, or a name is in the wrong shard
    python3 -I world/place_texts.py manifest [--dir web/texts] [--manifest rank/texts-manifest.json]
        records what the shards were made from (toolchain, Mathlib revision) and each shard's SHA-256; with --verify,
        checks the shards on disk against the recorded manifest instead
    python3 -I world/place_texts.py round-trip [--from LO] [--to HI] [--dir web/texts] [--summary FILE] [--tally FILE]
        MR-0018: runs `#statement_round_trip_part` for the shards LO..HI: rewrites them with each place's `roundTrip`
        (ok / explicit / failed, see MathRank.lean's round-trip tail) and, when not ok, `statementExplicit`; merges
        the part's counts into rank/round-trip-mathlib.json (outcomes, kinds, top failure reasons, run time)
    python3 -I world/place_texts.py round-trip-sample --before TALLY --after TALLY [--from LO] [--to HI] [--out FILE]
        MR-0021: compares two kept tallies (`round-trip --tally`) of the same shards, without and with the recovery of
        "metavariables left", into rank/round-trip-sample.json

`export` and `round-trip` run one fresh `lake env lean` per chunk of at most `--per-process N` shards (default 4, at
most 8; MR-0021: bounded memory per Lean process), each under a 30-minute timeout; the chunks make one part.

The shards are generated output and stay out of git (22.11.2026: Mathlib's texts outside git, ours inside).
The manifest is in git, so the published texts can be rebuilt and proved identical: same toolchain, same Mathlib
revision, same code, then `manifest --verify`.

Shard of a name: the first two hex digits of FNV-1a 32 over the UTF-8 bytes of the name (`shard_of`). A shard is one
JSON object `{name: {doc, statement, module}}`, one place per line, sorted. `doc` is Mathlib's docstring as its
authors wrote it, or null; nothing here is generated or translated. Links to the source are made from `module` and
index.json's `doc_base`; nothing is fetched at run time.
"""
import argparse
import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

try:
    import fcntl  # Linux and macOS: parallel `round-trip` parts; on Windows run the parts one after another
except ImportError:
    fcntl = None

ROOT = Path(__file__).resolve().parent.parent
MATHRANK = ROOT / "MathRank.lean"
DIR = ROOT / "web" / "texts"
MAX_BYTES = 1_000_000
TAIL_MARKER = "\n/-\nTail: place texts"
DOC_BASE = "https://leanprover-community.github.io/mathlib4_docs/"
SHARD_RE = re.compile(r"^[0-9a-f]{2}\.json$")
MANIFEST = ROOT / "rank" / "texts-manifest.json"
ROUND_TRIP = ROOT / "rank" / "round-trip-mathlib.json"

# The draft texts (tasks/MR-0016-place-texts-export.md, "Draft texts"), copied verbatim.
KINDS = {
    "definition": "A definition gives a name to a new object or notion. It is neither true nor false; it is useful or not.",
    "theorem": "A theorem is a statement with a proof the kernel accepted. Everything it stands on is lit below it.",
    "structure": "A structure bundles data with laws, for example a group: a set, an operation and the rules it obeys.",
    "axiom": "An axiom is accepted without proof. Only three count as land: propext, Quot.sound and Classical.choice.",
    "bedrock": "Bedrock is Lean's own logic and core types: the ground every place is built on.",
    # The task lists this layer but gives no draft text: left empty, to be written.
    "plumbing": None,
}
AXIOMS = {
    "propext": "Two propositions that imply each other are equal.",
    "Quot.sound": "Things that are related become equal in the quotient: gluing by a relation really glues.",
    "Classical.choice": "From the bare fact that something exists, you may pick one. This is the axiom of choice; "
                        "proofs that avoid it are constructive.",
}
# "a line for bedrock core types": the bedrock kind text, used for every core type (Eq, And, Nat, …).
BEDROCK_LINE = KINDS["bedrock"]


def fnv1a32(s: str) -> int:
    h = 2166136261
    for b in s.encode("utf-8"):
        h = ((h ^ b) * 16777619) & 0xFFFFFFFF
    return h


def shard_of(name: str) -> str:
    return f"{fnv1a32(name) >> 24:02x}"


def dump(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def write(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


# ------------------------------------------------------------------------------------------------------- Lean runner

def tail_block(text: str) -> str:
    i = text.index(TAIL_MARKER)
    return text[i:]


def runner_text(body: str, prelude: str = "", mathrank: str | None = None) -> str:
    """MathRank.lean's head (definitions only), the place-texts tail, then `prelude` (fixtures) and `body`."""
    spec = importlib.util.spec_from_file_location("dominion", ROOT / "world" / "dominion.py")
    dom = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(dom)
    text = mathrank if mathrank is not None else MATHRANK.read_text(encoding="utf-8")
    return ("-- Generated by world/place_texts.py from MathRank.lean. Do not edit.\n" + dom.mathrank_head(text) +
            tail_block(text) + "\n" + prelude + "\nset_option maxHeartbeats 0 in\n" + body + "\n")


def lean_str(path: Path) -> str:
    return '"' + path.as_posix().replace("\\", "\\\\").replace('"', '\\"') + '"'


LEAN_TIMEOUT = 30 * 60  # seconds per Lean process (MR-0021: every `lake env lean` under a 30-minute timeout)
PER_PROCESS = 4  # MR-0021: shards per Lean process by default (`--per-process`)
MAX_PER_PROCESS = 8  # MR-0021's memory rule: never more shards than this in one Lean process


def chunks(lo: int, hi: int, per_process: int = PER_PROCESS) -> list[tuple[int, int]]:
    """lo..hi (inclusive) as consecutive runs of at most per_process shards: 0..9 by 4 is 0..3, 4..7, 8..9."""
    if not 1 <= per_process <= MAX_PER_PROCESS:
        raise ValueError(f"--per-process must be 1..{MAX_PER_PROCESS}, not {per_process}")
    return [(a, min(a + per_process - 1, hi)) for a in range(lo, hi + 1, per_process)]


def run_lean(text: str, timeout: int | None = LEAN_TIMEOUT):
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / "PlaceTextsRunner.lean"
        write(f, text)
        return subprocess.run(["lake", "env", "lean", str(f)], cwd=ROOT, capture_output=True, text=True,
                              check=False, timeout=timeout)


def lean_available() -> bool:
    return shutil.which("lake") is not None and (ROOT / ".lake" / "packages" / "mathlib").is_dir()


DONE_RE = re.compile(r"place texts: (\d+) places; (\d+) ms")


def parse_done(out: str) -> tuple[int, int]:
    m = DONE_RE.search(out)
    if not m:
        raise RuntimeError("no `place texts:` line in Lean's output:\n" + out[-4000:])
    return int(m.group(1)), int(m.group(2))


def export(out_dir: Path, lo: int, hi: int, per_process: int = PER_PROCESS, run=run_lean) -> dict:
    """Shards lo..hi, one fresh Lean process per chunk of at most per_process shards; one part in index.json."""
    t0 = time.time()
    places = ms = 0
    for a, b in chunks(lo, hi, per_process):
        proc = run(runner_text(f"#place_texts_part {lean_str(out_dir.resolve())} {a} {b}"))
        out = proc.stdout + proc.stderr
        if proc.returncode != 0:
            raise RuntimeError(f"lean exit {proc.returncode} (shards {a}..{b}):\n" + out[-4000:])
        n, t = parse_done(out)
        places, ms = places + n, ms + t
    part = {"from": lo, "to": hi, "places": places, "place_texts_ms": ms, "wall_seconds": round(time.time() - t0),
            "processes": len(chunks(lo, hi, per_process))}
    index = read_index(out_dir)
    parts = [p for p in index.get("parts", []) if p["to"] < lo or p["from"] > hi] + [part]
    index["parts"] = sorted(parts, key=lambda p: p["from"])
    write(out_dir / "index.json", dump(index))
    return part


# -------------------------------------------------------------------------------------------------- our own texts

def read_index(out_dir: Path) -> dict:
    p = out_dir / "index.json"
    index = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    index.update({
        "shards": 256,
        "shard_of": "first two hex digits of FNV-1a 32 (offset 2166136261, prime 16777619) over the UTF-8 bytes "
                    "of the name",
        "entry": {"doc": "Mathlib's docstring as written, or null", "statement": "ppExpr of the type",
                  "module": "declaring module, or null",
                  "roundTrip": "after `round-trip` (MR-0018): {outcome: ok | explicit | failed, check: syntactic | "
                               "instances | reducible, +proof-holes (when a text round-tripped), +sort or +analyze "
                               "(MR-0021: the default text left metavariables and a recovery step passed; reason "
                               "then still says so), reason (why the statement did not), explicitReason (why "
                               "statementExplicit did not either), explicitLength}",
                  "statementAnalyzed": "after `round-trip`, when roundTrip.check ends in +analyze: the pp.analyze "
                                       "print, the text that was checked (MR-0021)",
                  "statementExplicit": "after `round-trip`, when roundTrip.outcome is not ok: the explicit print "
                                       "(pp.explicit, pp.coercions.types, pp.proofs.withType); left out when longer "
                                       "than 2000 characters (roundTrip.explicitLength gives its length)"},
        "card_rule": CARD_RULE,
        "doc_base": DOC_BASE,
        "doc_link": "doc_base + module with '.' replaced by '/' + '.html#' + name",
        "attribution": "from Mathlib's documentation (Apache-2.0); see THIRD_PARTY.md",
    })
    return index


def write_texts(out_dir: Path):
    write(out_dir / "kinds.json", dump(KINDS))
    write(out_dir / "axioms.json", dump({"axioms": AXIOMS, "bedrock": BEDROCK_LINE}))
    write(out_dir / "index.json", dump(read_index(out_dir)))


# ----------------------------------------------------------------------------------------------------------- check

def check(out_dir: Path, max_bytes: int = MAX_BYTES) -> tuple[list[str], dict]:
    errors: list[str] = []
    seen: dict[str, str] = {}
    sizes: dict[str, int] = {}
    places = 0
    for f in sorted(out_dir.iterdir()):
        if not SHARD_RE.match(f.name):
            continue
        raw = f.read_bytes()
        sizes[f.name] = len(raw)
        if len(raw) > max_bytes:
            errors.append(f"{f.name}: {len(raw)} bytes, over {max_bytes}")
        if b"\r" in raw:
            errors.append(f"{f.name}: CR in file (LF only)")
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as e:
            errors.append(f"{f.name}: not UTF-8 JSON ({e})")
            continue
        for name in data:
            places += 1
            if name in seen:
                errors.append(f"{name}: in two shards ({seen[name]} and {f.name})")
            seen[name] = f.name
            if shard_of(name) + ".json" != f.name:
                errors.append(f"{name}: in {f.name}, belongs in {shard_of(name)}.json")
    if not sizes:
        errors.append(f"{out_dir}: no shards")
    largest = max(sizes.items(), key=lambda kv: kv[1]) if sizes else ("", 0)
    stats = {"shards": len(sizes), "places": places, "total_bytes": sum(sizes.values()),
             "largest_shard": largest[0], "largest_bytes": largest[1]}
    return errors, stats


# -------------------------------------------------------------------------------------------------------- manifest

def sources(root: Path = ROOT) -> dict:
    """What the shards are made from: the Lean toolchain and the pinned revision of every lake package."""
    toolchain = (root / "lean-toolchain").read_text(encoding="utf-8").strip() if (root / "lean-toolchain").is_file() else None
    packages = {}
    lake = root / "lake-manifest.json"
    if lake.is_file():
        for pkg in json.loads(lake.read_text(encoding="utf-8")).get("packages", []):
            packages[pkg.get("name")] = pkg.get("rev")
    return {"toolchain": toolchain, "packages": dict(sorted(packages.items()))}


def manifest(out_dir: Path, root: Path = ROOT) -> dict:
    shards = {f.name: hashlib.sha256(f.read_bytes()).hexdigest()
              for f in sorted(out_dir.iterdir()) if SHARD_RE.match(f.name)}
    errors, stats = check(out_dir)
    if errors:
        raise SystemExit(f"manifest: the shards fail the check ({len(errors)} errors); run --check")
    return {"made_from": sources(root), "shards": stats["shards"], "places": stats["places"],
            "total_bytes": stats["total_bytes"], "sha256": shards}


def verify(out_dir: Path, recorded: dict, root: Path = ROOT) -> list[str]:
    now = manifest(out_dir, root)
    problems = []
    if now["made_from"] != recorded.get("made_from"):
        problems.append("the toolchain or a package revision differs from the manifest")
    for name, digest in recorded.get("sha256", {}).items():
        if now["sha256"].get(name) != digest:
            problems.append(f"{name}: {'missing' if name not in now['sha256'] else 'different bytes'}")
    for name in sorted(set(now["sha256"]) - set(recorded.get("sha256", {}))):
        problems.append(f"{name}: not in the manifest")
    return problems


# ------------------------------------------------------------------------------------------- round trip (MR-0018)

RT_DONE_RE = re.compile(r"round trip: (\d+) places; ok (\d+), explicit (\d+), failed (\d+); (\d+) ms")
OUTCOMES = ("ok", "explicit", "failed")
TOP_REASONS = 20
EXPLICIT_CAP = 2000  # MathRank.lean's `explicitCap`: longer explicit texts are checked but not stored in a shard
# The card rule for MR-0017 (tasks/MR-0018-statement-round-trip.md, "Do" 4), keyed by `roundTrip.outcome`.
CARD_RULE = {
    "ok": {"show": "statement", "label": "Same as Lean's statement (checked)"},
    "explicit": {"show": "statementExplicit", "label": "the shorter form could not be checked"},
    "failed": {"show": "statementExplicit", "label": "not checked"},
    # Proposal (MR-0021), not in the task: an ok through the analyze step checked statementAnalyzed, not statement.
    "ok_analyze": {"show": "statementAnalyzed", "label": "Same as Lean's statement (checked)"},
    # Proposal, not in the task: a shard has no statementExplicit when it is longer than EXPLICIT_CAP characters.
    "explicit_too_long": {"show": "statement", "label": "explicit form too long to show (roundTrip.explicitLength "
                                                        "characters); the label of the outcome still applies"},
}


def reason_key(reason: str) -> str:
    """A reason with its particulars (quoted names and terms, numbers) left out, so like failures group together."""
    r = re.sub(r"`[^`]*`|'[^']*'|\"[^\"]*\"", "…", reason)
    r = re.sub(r"\d+", "N", r)
    return r[:90]


def read_tally(path: Path) -> list[dict]:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line:
            continue
        name, kind, outcome, check_, reason, reason2, length = (line.split("\t") + [""] * 7)[:7]
        rows.append({"name": name, "kind": kind, "outcome": outcome, "check": check_, "reason": reason,
                     "explicitReason": reason2, "explicitLength": int(length or 0)})
    return rows


def tally_part(rows: list[dict]) -> dict:
    """Counts of one run: per outcome, per kind and outcome, per passing check, and per failure reason (the default
    text's reason for every place that is not `ok`; the explicit text's reason for every `failed` place), each reason
    with its first example."""
    outcomes = {o: 0 for o in OUTCOMES}
    kinds: dict[str, dict[str, int]] = {}
    checks: dict[str, int] = {}
    reasons: dict[str, list] = {}
    explicit_reasons: dict[str, list] = {}
    omitted = 0
    for r in sorted(rows, key=lambda r: r["name"]):
        o = r["outcome"]
        if o != "ok" and r.get("explicitLength", 0) > EXPLICIT_CAP:
            omitted += 1
        outcomes[o] = outcomes.get(o, 0) + 1
        kinds.setdefault(r["kind"], {x: 0 for x in OUTCOMES})[o] += 1
        if r["check"]:
            checks[f"{o}:{r['check']}"] = checks.get(f"{o}:{r['check']}", 0) + 1
        for table, text in ((reasons, r["reason"]), (explicit_reasons, r["explicitReason"])):
            if text:
                k = reason_key(text)
                if k in table:
                    table[k][0] += 1
                else:
                    table[k] = [1, r["name"], text]
    return {"places": len(rows), "outcomes": outcomes, "explicit_not_stored": omitted,
            "kinds": dict(sorted(kinds.items())), "checks": dict(sorted(checks.items())),
            "reasons": dict(sorted(reasons.items())), "explicit_reasons": dict(sorted(explicit_reasons.items()))}


def merge_tables(tables: list[dict]) -> dict:
    out: dict[str, list] = {}
    for t in tables:
        for k, (n, name, text) in t.items():
            if k in out:
                out[k][0] += n
            else:
                out[k] = [n, name, text]
    return out


def top_reasons(table: dict, total: int) -> list[dict]:
    ranked = sorted(table.items(), key=lambda kv: (-kv[1][0], kv[0]))[:TOP_REASONS]
    return [{"reason": k, "count": n, "share": round(n / total, 4) if total else 0.0,
             "example": {"name": name, "reason": text}} for k, (n, name, text) in ranked]


def summarise(parts: list[dict], root: Path = ROOT) -> dict:
    """rank/round-trip-mathlib.json from the parts' tallies."""
    places = sum(p["places"] for p in parts)
    outcomes = {o: sum(p["outcomes"].get(o, 0) for p in parts) for o in OUTCOMES}
    kinds: dict[str, dict[str, int]] = {}
    checks: dict[str, int] = {}
    for p in parts:
        for k, c in p["kinds"].items():
            row = kinds.setdefault(k, {o: 0 for o in OUTCOMES})
            for o in OUTCOMES:
                row[o] += c.get(o, 0)
        for k, n in p["checks"].items():
            checks[k] = checks.get(k, 0) + n
    covered = sorted({s for p in parts for s in range(p["from"], p["to"] + 1)})
    not_ok = outcomes["explicit"] + outcomes["failed"]
    return {
        "what": "MR-0018: round trip of every place's readable statement (Lean's default print parsed, elaborated "
                "and compared with the kernel's type; else the explicit print). See MathRank.lean, tail "
                "'statement round trip'.",
        "made_from": sources(root),
        "heartbeats_per_text": 200000,
        "complete": covered == list(range(256)),
        "shards_covered": len(covered),
        "places": places,
        "outcomes": outcomes,
        "shares": {o: round(outcomes[o] / places, 4) if places else 0.0 for o in OUTCOMES},
        "explicit_cap_chars": EXPLICIT_CAP,
        "explicit_not_stored": sum(p.get("explicit_not_stored", 0) for p in parts),
        "checks": dict(sorted(checks.items())),
        "kinds": {k: {**v, "places": sum(v.values()),
                      "share_ok": round(v["ok"] / sum(v.values()), 4) if sum(v.values()) else 0.0}
                  for k, v in sorted(kinds.items())},
        "top_reasons": top_reasons(merge_tables([p["reasons"] for p in parts]), not_ok),
        "top_explicit_reasons": top_reasons(merge_tables([p["explicit_reasons"] for p in parts]), outcomes["failed"]),
        "run_time": {"lean_seconds": round(sum(p["round_trip_ms"] for p in parts) / 1000),
                     "wall_seconds": sum(p["wall_seconds"] for p in parts)},
        "card_rule": CARD_RULE,
        "parts": sorted(parts, key=lambda p: p["from"]),
    }


def parse_rt_done(out: str) -> dict:
    m = RT_DONE_RE.search(out)
    if not m:
        raise RuntimeError("no `round trip:` line in Lean's output:\n" + out[-4000:])
    places, ok, ex, failed, ms = map(int, m.groups())
    return {"places": places, "ok": ok, "explicit": ex, "failed": failed, "ms": ms}


def round_trip(out_dir: Path, lo: int, hi: int, summary_path: Path, keep_tally: Path | None = None,
               per_process: int = PER_PROCESS, run=run_lean) -> dict:
    """Shards lo..hi rewritten with `roundTrip` (and `statementExplicit`); the part's tally into summary_path.
    MR-0021: one fresh Lean process per chunk of at most per_process shards (`chunks`), so a process never holds more
    than that; the chunks' tallies make one part, as one big run would. With keep_tally, Lean's tallies (flushed
    after every place) are kept there, chunk after chunk, to find a place that hangs."""
    t0 = time.time()
    rows: list[dict] = []
    ms = places = 0
    if keep_tally:
        keep_tally.parent.mkdir(parents=True, exist_ok=True)
        keep_tally.write_text("", encoding="utf-8")
    for a, b in chunks(lo, hi, per_process):
        with tempfile.TemporaryDirectory() as tmp:
            tally = Path(tmp) / "tally.tsv"
            proc = run(runner_text(f"#statement_round_trip_part {lean_str(out_dir.resolve())} "
                                   f"{lean_str(tally.resolve())} {a} {b}"))
            out = proc.stdout + proc.stderr
            text = tally.read_text(encoding="utf-8") if tally.exists() else ""
            if keep_tally:
                with open(keep_tally, "a", encoding="utf-8", newline="\n") as f:
                    f.write(text)
            if proc.returncode != 0:
                raise RuntimeError(f"lean exit {proc.returncode} (shards {a}..{b}):\n" + out[-4000:])
            done = parse_rt_done(out)
            chunk_rows = read_tally(tally)
        if len(chunk_rows) != done["places"]:
            raise RuntimeError(f"shards {a}..{b}: tally has {len(chunk_rows)} lines, Lean reports {done['places']} places")
        rows += chunk_rows
        ms += done["ms"]
        places += done["places"]
    done = {"places": places, "ms": ms}
    part = {"from": lo, "to": hi, **tally_part(rows), "round_trip_ms": done["ms"],
            "wall_seconds": round(time.time() - t0), "processes": len(chunks(lo, hi, per_process))}
    # Parts may run side by side (one Lean process each): the read-modify-write of the summary and index.json is
    # done under an exclusive lock on the summary file.
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    with open(summary_path, "a+", encoding="utf-8") as lock:
        if fcntl:
            fcntl.flock(lock, fcntl.LOCK_EX)
        lock.seek(0)
        raw = lock.read()
        old = json.loads(raw) if raw.strip() else {}
        parts = [p for p in old.get("parts", []) if p["to"] < lo or p["from"] > hi] + [part]
        write(summary_path, dump(summarise(parts)))
        index = read_index(out_dir)
        rt_parts = [p for p in index.get("round_trip_parts", []) if p["to"] < lo or p["from"] > hi]
        rt_parts.append({"from": lo, "to": hi, "places": done["places"], "round_trip_ms": done["ms"],
                         "wall_seconds": part["wall_seconds"]})
        index["round_trip_parts"] = sorted(rt_parts, key=lambda p: p["from"])
        write(out_dir / "index.json", dump(index))
    return part


MVARS_LEFT = "elaboration error: metavariables left (the text does not fix every argument)"  # MathRank's rtMVarsLeft
SAMPLE = ROOT / "rank" / "round-trip-sample.json"


def sample(before: list[dict], after: list[dict], lo: int, hi: int, root: Path = ROOT) -> dict:
    """MR-0021: rank/round-trip-sample.json from two tallies of the same shards, before and after the recovery of
    "metavariables left" (MathRank.lean's `recoverMVars`): outcomes before and after, what became of every place whose
    default text left metavariables before, and the top reasons after."""
    b = {r["name"]: r for r in before}
    a = {r["name"]: r for r in after}
    if set(a) != set(b):
        raise ValueError(f"the tallies hold different places ({len(set(a) ^ set(b))} differ)")
    count = lambda rows: {o: sum(1 for r in rows if r["outcome"] == o) for o in OUTCOMES}
    left = sorted(n for n, r in b.items() if r["reason"] == MVARS_LEFT)
    became: dict[str, int] = {}
    examples: dict[str, list[str]] = {}
    for n in left:
        r = a[n]
        step = r["check"].rsplit("+", 1)[-1] if r["outcome"] == "ok" and "+" in r["check"] else None
        key = f"ok via {step}" if step in ("sort", "analyze") else f"{b[n]['outcome']} -> {r['outcome']}"
        became[key] = became.get(key, 0) + 1
        examples.setdefault(key, [])
        if len(examples[key]) < 5:
            examples[key].append(n)
    changed = sorted(n for n in a if a[n]["outcome"] != b[n]["outcome"])
    part = tally_part(after)
    out_after = count(after)
    not_ok = out_after["explicit"] + out_after["failed"]
    return {
        "what": "MR-0021: round trip (MR-0018) of shards lo..hi with the recovery of 'metavariables left' (the default "
                "text elaborated against the sort of the type, then the pp.analyze print), against the same shards "
                "without it. A sample: the 256 shards and rank/round-trip-mathlib.json are not rewritten; the full "
                "re-run is for the host.",
        "made_from": sources(root),
        "shards": {"from": lo, "to": hi},
        "places": len(after),
        "before": count(before),
        "after": out_after,
        "metavariables_left": {"before": len(left), "after": sum(1 for r in after if r["reason"] == MVARS_LEFT),
                               "became": dict(sorted(became.items())), "examples": dict(sorted(examples.items()))},
        "outcome_changed": {"places": len(changed), "other_than_recovery": [n for n in changed if n not in set(left)]},
        "checks_after": part["checks"],
        "top_reasons_after": top_reasons(part["reasons"], not_ok),
        "top_explicit_reasons_after": top_reasons(part["explicit_reasons"], out_after["failed"]),
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", nargs="?", choices=["export", "texts", "manifest", "round-trip", "round-trip-sample"])
    ap.add_argument("--summary", default=str(ROUND_TRIP))
    ap.add_argument("--per-process", type=int, default=PER_PROCESS,
                    help=f"export, round-trip: shards per Lean process (1..{MAX_PER_PROCESS}, default {PER_PROCESS})")
    ap.add_argument("--before", help="round-trip-sample: the tally without the recovery")
    ap.add_argument("--after", help="round-trip-sample: the tally with it")
    ap.add_argument("--out", default=str(SAMPLE), help="round-trip-sample: where to write the comparison")
    ap.add_argument("--tally", default=None, help="round-trip: keep Lean's per-place tally in this file")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--dir", default=str(DIR))
    ap.add_argument("--from", dest="lo", type=int, default=0)
    ap.add_argument("--to", dest="hi", type=int, default=255)
    ap.add_argument("--max-bytes", type=int, default=MAX_BYTES)
    ap.add_argument("--manifest", default=str(MANIFEST))
    ap.add_argument("--verify", action="store_true")
    a = ap.parse_args(argv)
    out_dir = Path(a.dir)
    if a.command in ("export", "round-trip"):
        try:
            chunks(a.lo, a.hi, a.per_process)
        except ValueError as e:
            ap.error(str(e))
    if a.command == "export":
        part = export(out_dir, a.lo, a.hi, a.per_process)
        print(f"shards {a.lo}..{a.hi}: {part['places']} places; #place_texts_part {part['place_texts_ms']} ms; "
              f"{part['processes']} Lean processes; wall {part['wall_seconds']} s")
    elif a.command == "round-trip":
        part = round_trip(out_dir, a.lo, a.hi, Path(a.summary), Path(a.tally) if a.tally else None, a.per_process)
        o = part["outcomes"]
        print(f"round trip shards {a.lo}..{a.hi}: {part['places']} places; ok {o['ok']}, explicit {o['explicit']}, "
              f"failed {o['failed']}; #statement_round_trip_part {part['round_trip_ms']} ms; "
              f"{part['processes']} Lean processes; wall {part['wall_seconds']} s")
    elif a.command == "round-trip-sample":
        if not (a.before and a.after):
            ap.error("round-trip-sample needs --before and --after")
        s = sample(read_tally(Path(a.before)), read_tally(Path(a.after)), a.lo, a.hi)
        write(Path(a.out), dump(s))
        m = s["metavariables_left"]
        print(f"round trip sample shards {a.lo}..{a.hi}: {s['places']} places; before {s['before']}; after "
              f"{s['after']}; metavariables left {m['before']} -> {m['after']}; became {m['became']} -> {a.out}")
    elif a.command == "texts":
        write_texts(out_dir)
        print(f"wrote kinds.json, axioms.json, index.json in {out_dir}")
    elif a.command == "manifest":
        path = Path(a.manifest)
        if a.verify:
            problems = verify(out_dir, json.loads(path.read_text(encoding="utf-8")))
            for p in problems[:50]:
                print("FAIL", p)
            print(f"verify: {len(problems)} problems against {path}")
            return 1 if problems else 0
        m = manifest(out_dir)
        write(path, dump(m))
        print(f"manifest: {m['shards']} shards, {m['places']} places, {m['total_bytes']} bytes -> {path}")
    if a.check:
        errors, stats = check(out_dir, a.max_bytes)
        for e in errors[:50]:
            print("FAIL", e)
        print(f"check: {stats['shards']} shards, {stats['places']} places, {stats['total_bytes']} bytes; largest "
              f"{stats['largest_shard']} {stats['largest_bytes']} bytes; {len(errors)} errors")
        return 1 if errors else 0
    if not a.command:
        ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())

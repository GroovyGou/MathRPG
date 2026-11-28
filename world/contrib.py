"""mathrpg-log/1: the append-only contribution log (docs/specs/log-1.md).

    python3 world/contrib.py verify LOG.jsonl
    python3 world/contrib.py priority LOG.jsonl sha256:... [--editor ID ...]

A log is a list of entry dicts (one JSON object per line on disk). `append` builds and chains a new entry, `verify`
returns the problems of a log (empty when valid), `effective` applies corrections and `priority` finds the first
holder of a hash. `category_of` gives an entry's run category (log-1.md §3a): the declared one, or the one mapped
from `how` for entries written before the field existed.
"""
import argparse
import hashlib
import json
import re
import sys

FORMAT = "mathrpg-log/1"
GENESIS = "sha256:" + "0" * 64
KINDS = ("route", "fog", "audit", "replicate")  # F6, design/atlas.md §5
CORRECTION = "correction"
HOW_MODES = ("human", "ai-recorded", "ai-declared")
CATEGORIES = ("human", "ai-assisted", "automated")  # the run category, design note D3 (log-1.md §3a)
SETTABLE = ("how", "kind", "on", "what", "category")

HASH_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
MEMBER_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
TIME_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
ENTRY_FIELDS = {"v", "seq", "who", "what", "on", "how", "kind", "at", "prev", "hash"}
CORRECTION_FIELDS = ENTRY_FIELDS | {"corrects", "fix"}
OPTIONAL_FIELDS = {"category"}  # on non-correction entries only; entries without it are valid (log-1.md §3a)


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sha256(data):
    if isinstance(data, str):
        data = data.encode("utf-8")
    return "sha256:" + hashlib.sha256(data).hexdigest()


def entry_hash(entry):
    return sha256(canonical({k: v for k, v in entry.items() if k != "hash"}))


def is_hash(x):
    return isinstance(x, str) and HASH_RE.match(x) is not None


# ---------------------------------------------------------------- run category (log-1.md §3a)

def category_of(entry):
    """The run category of an entry: its declared `category`, else mapped from `how` (human -> human, the AI modes ->
    ai-assisted). `automated` is never inferred: only a declaration gives it."""
    if entry.get("category") in CATEGORIES:
        return entry["category"]
    mode = entry.get("how", {}).get("mode") if isinstance(entry.get("how"), dict) else None
    return "human" if mode == "human" else "ai-assisted"


def category_problems(category, how):
    """A declared category must agree with `how`: human exactly when the mode is human."""
    if category not in CATEGORIES:
        return ["category must be one of " + ", ".join(CATEGORIES)]
    mode = how.get("mode") if isinstance(how, dict) else None
    if mode in HOW_MODES and (category == "human") != (mode == "human"):
        return [f"category {category} does not agree with how mode {mode}"]
    return []


# ---------------------------------------------------------------- shape checks

def how_problems(how):
    if not isinstance(how, dict) or how.get("mode") not in HOW_MODES:
        return ["how: mode must be one of " + ", ".join(HOW_MODES)]
    mode = how["mode"]
    allowed = {"human": {"mode"},
               "ai-recorded": {"mode", "model", "version", "demo"},
               "ai-declared": {"mode", "model", "version", "note"}}[mode]
    out = [f"how: unknown field {k!r} for {mode}" for k in sorted(set(how) - allowed)]
    if mode == "ai-recorded":
        for k in ("model", "version"):
            if not isinstance(how.get(k), str) or not how.get(k):
                out.append(f"how: ai-recorded needs {k}")
        if "demo" in how and not is_hash(how["demo"]):
            out.append("how: demo must be a hash")
    if mode == "ai-declared":
        for k in ("model", "version", "note"):
            if k in how and not isinstance(how[k], str):
                out.append(f"how: {k} must be a string")
    return out


def hash_list_problems(name, xs, allow_empty):
    if not isinstance(xs, list):
        return [f"{name}: must be a list"]
    out = []
    if not xs and not allow_empty:
        out.append(f"{name}: must not be empty")
    if any(not is_hash(x) for x in xs):
        out.append(f"{name}: every item must be a hash")
    elif len(set(xs)) != len(xs):
        out.append(f"{name}: duplicate hashes")
    return out


def shape_problems(e):
    """Problems with one entry on its own (no chain context)."""
    if not isinstance(e, dict):
        return ["not an object"]
    is_corr = e.get("kind") == CORRECTION
    fields = CORRECTION_FIELDS if is_corr else ENTRY_FIELDS
    out = []
    if not is_corr and OPTIONAL_FIELDS & set(e):
        fields = fields | (OPTIONAL_FIELDS & set(e))
    if set(e) != fields:
        missing, extra = sorted(fields - set(e)), sorted(set(e) - fields)
        if missing:
            out.append(f"missing fields {missing}")
        if extra:
            out.append(f"unknown fields {extra}")
        return out
    if e["v"] != FORMAT:
        out.append(f"v must be {FORMAT}")
    if not isinstance(e["seq"], int) or isinstance(e["seq"], bool) or e["seq"] < 0:
        out.append("seq must be a non-negative integer")
    if not isinstance(e["who"], str) or not MEMBER_RE.match(e["who"]):
        out.append("who must be a member id")
    if e["kind"] not in KINDS + (CORRECTION,):
        out.append("kind must be one of " + ", ".join(KINDS + (CORRECTION,)))
    if not isinstance(e["at"], str) or not TIME_RE.match(e["at"]):
        out.append("at must be YYYY-MM-DDTHH:MM:SSZ")
    for k in ("prev", "hash"):
        if not is_hash(e[k]):
            out.append(f"{k} must be a hash")
    out += how_problems(e["how"])
    if is_corr:
        if e["what"] != [] or e["on"] != []:
            out.append("a correction has empty what and on")
        if not is_hash(e["corrects"]):
            out.append("corrects must be a hash")
        out += fix_problems(e["fix"])
    else:
        out += hash_list_problems("what", e["what"], allow_empty=False)
        out += hash_list_problems("on", e["on"], allow_empty=True)
        if "category" in e:
            out += category_problems(e["category"], e["how"])
    return out


def fix_problems(fix):
    if fix == {"retract": True}:
        return []
    if not isinstance(fix, dict) or set(fix) != {"set"} or not isinstance(fix["set"], dict) or not fix["set"]:
        return ['fix must be {"retract": true} or {"set": {...}}']
    s = fix["set"]
    out = [f"fix: cannot set {k!r}" for k in sorted(set(s) - set(SETTABLE))]
    if "how" in s:
        out += ["fix: " + p for p in how_problems(s["how"])]
    if "kind" in s and s["kind"] not in KINDS:
        out.append("fix: kind must be an F6 kind")
    if "on" in s:
        out += ["fix: " + p for p in hash_list_problems("on", s["on"], allow_empty=True)]
    if "what" in s:
        out += ["fix: " + p for p in hash_list_problems("what", s["what"], allow_empty=True)]
    if "category" in s:
        out += ["fix: " + p for p in category_problems(s["category"], s.get("how"))]
    return out


# ---------------------------------------------------------------- append and verify

def append(log, who, what, how, kind, at, on=(), corrects=None, fix=None, category=None):
    """Build, chain and append one entry to `log` (a list); returns the entry. Raises ValueError if invalid.

    `at` is the server's time: the server calls this, never the client. `category` is the player's declared run
    category (log-1.md §3a); it is left out when None, as in logs written before the field existed."""
    prev = log[-1]["hash"] if log else GENESIS
    e = {"v": FORMAT, "seq": len(log), "who": who, "what": list(what), "on": list(on), "how": how,
         "kind": kind, "at": at, "prev": prev}
    if category is not None:
        if kind == CORRECTION:
            raise ValueError("a correction sets a category through fix, not as a field")
        e["category"] = category
    if kind == CORRECTION:
        e["corrects"] = corrects
        e["fix"] = fix
    elif corrects is not None or fix is not None:
        raise ValueError("corrects and fix belong to correction entries only")
    e["hash"] = entry_hash(e)
    problems = verify(log + [e])
    if problems:
        raise ValueError("; ".join(problems))
    log.append(e)
    return e


def correct(log, who, target_hash, fix, at, how=None):
    return append(log, who, [], how or {"mode": "human"}, CORRECTION, at, corrects=target_hash, fix=fix)


def verify(log):
    """Problems of a whole log, as 'entry N: ...' strings; empty when valid (log-1.md §4)."""
    out = []
    prev_hash, prev_at = GENESIS, None
    by_hash = {}
    for i, e in enumerate(log):
        shape = shape_problems(e)
        if shape:
            out += [f"entry {i}: {p}" for p in shape]
            return out  # without a well-formed entry the chain cannot be followed
        if e["seq"] != i:
            out.append(f"entry {i}: seq is {e['seq']}")
        if e["prev"] != prev_hash:
            out.append(f"entry {i}: prev does not match the previous entry's hash")
        if e["hash"] != entry_hash(e):
            out.append(f"entry {i}: hash does not match its content")
        if prev_at is not None and e["at"] < prev_at:
            out.append(f"entry {i}: at goes back in time")
        if e["kind"] == CORRECTION:
            target = by_hash.get(e["corrects"])
            if target is None:
                out.append(f"entry {i}: corrects an entry that is not earlier in the log")
            elif target["kind"] == CORRECTION:
                out.append(f"entry {i}: corrects a correction")
            elif "set" in e["fix"] and "what" in e["fix"]["set"] and not set(e["fix"]["set"]["what"]) <= set(target["what"]):
                out.append(f"entry {i}: a correction can only withdraw from what, never add")
            elif "set" in e["fix"] and ("how" in e["fix"]["set"] or "category" in e["fix"]["set"]):
                merged = dict(target, **e["fix"]["set"])
                if "category" in merged and category_problems(merged["category"], merged["how"]):
                    out.append(f"entry {i}: the corrected category does not agree with the corrected how")
        by_hash[e["hash"]] = e
        prev_hash, prev_at = e["hash"], e["at"]
    return out


def load(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def dump(log, path):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for e in log:
            f.write(json.dumps(e, sort_keys=True, ensure_ascii=False) + "\n")


# ---------------------------------------------------------------- corrections and priority

def effective(log, editors=()):
    """Apply corrections (log-1.md §5). Returns (view, disputes).

    view: list of (entry_hash, effective entry dict with a `retracted` flag), in log order, corrections left out;
    disputes: correction entries that were not applied (filed by someone who is neither the author nor an editor)."""
    editors = set(editors)
    state, order, disputes = {}, [], []
    for e in log:
        if e["kind"] != CORRECTION:
            state[e["hash"]] = dict(e, retracted=False)
            order.append(e["hash"])
            continue
        target = state.get(e["corrects"])
        if target is None or (e["who"] != target["who"] and e["who"] not in editors):
            disputes.append(e)
            continue
        if target["retracted"]:
            continue  # retraction is final
        if e["fix"] == {"retract": True}:
            target["retracted"] = True
        else:
            target.update(e["fix"]["set"])
    return [(h, state[h]) for h in order], disputes


def priority(log, h, editors=()):
    """The priority holder of hash h: first non-retracted entry, in effective view, whose what holds h; or None."""
    view, _ = effective(log, editors)
    for _, e in view:
        if not e["retracted"] and h in e["what"]:
            return e
    return None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("verify")
    v.add_argument("log")
    p = sub.add_parser("priority")
    p.add_argument("log")
    p.add_argument("hash")
    p.add_argument("--editor", action="append", default=[])
    a = ap.parse_args(argv)
    log = load(a.log)
    problems = verify(log)
    if a.cmd == "verify" or problems:
        report = {"entries": len(log), "ok": not problems, "problems": problems}
        if not problems:  # run categories of the counted entries, after the authors' own corrections
            cats = [category_of(e) for _, e in effective(log)[0] if not e["retracted"]]
            report["categories"] = {c: cats.count(c) for c in CATEGORIES}
        print(json.dumps(report, indent=2))
        return 0 if not problems else 1
    e = priority(log, a.hash, a.editor)
    print(json.dumps({"hash": a.hash, "holder": None if e is None else
                      {"seq": e["seq"], "who": e["who"], "at": e["at"], "entry": e["hash"]}}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

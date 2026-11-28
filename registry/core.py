"""mathrpg-registry/1: records, the signed append-only chain, and the claiming rules (docs/specs/registry-1.md).

Standard library only, so that a university, a class or another game can run it by copying this folder.

A registry file is a list of entries (one JSON object per line on disk). `Registry.add` checks one entry against
everything before it and indexes it; `verify_lines` re-checks a whole file offline; `Registry.quest_state` and
`Registry.credits` apply the claiming rules of design/claiming.md section 1. Every rule here is a pure function of
the file, so any client can repeat it.
"""
import datetime as _dt
import hashlib
import json
import re

try:
    from . import ed25519
except ImportError:  # run as a script from this folder
    import ed25519

FORMAT = "mathrpg-registry/1"
GENESIS = "sha256:" + "0" * 64
ENTRY_FIELDS = {"v", "seq", "prev", "at", "rec", "hash", "wsig"}
RECORD_MSG = b"mathrpg-registry/1 record "
ENTRY_MSG = b"mathrpg-registry/1 entry "
PPM = 1_000_000
DAY = 86400
HEADER_MAX_BYTES = 4096

HASH_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
KEY_RE = re.compile(r"^ed25519:[0-9a-f]{64}$")
SIG_RE = re.compile(r"^[0-9a-f]{128}$")
TIME_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")

CATEGORIES = ("human", "ai-assisted", "automated")  # run categories, design note D3 (game-shell.md)
RESULT_KINDS = ("proof", "writeup", "video")
VERDICTS = ("reject", "uphold")
# CRediT contributor roles (credit.niso.org), written in kebab case.
CREDIT_ROLES = ("conceptualization", "data-curation", "formal-analysis", "funding-acquisition", "investigation",
                "methodology", "project-administration", "resources", "software", "supervision", "validation",
                "visualization", "writing-original-draft", "writing-review-editing")

# Fields of each record type besides "type", "by" and "sigs". (required, optional)
RECORD_FIELDS = {
    "registry": ({"name", "lapse_days", "route_threshold", "max_record_bytes", "committee", "quorum"}, set()),
    "player": ({"name"}, set()),
    "declaration": ({"quest"}, {"party"}),
    "witness": ({"head"}, set()),
    "attempt": ({"quest", "head"}, {"party"}),
    "result": ({"quest", "kind", "category"}, {"party", "proof", "demo", "head", "closure", "distances", "of",
                                                "file"}),
    "party": ({"name", "members"}, set()),
    "decision": ({"about", "verdict", "committee", "evidence", "note"}, set()),
}
RESULT_KIND_FIELDS = {"proof": {"proof", "demo", "head", "closure", "distances"},
                      "writeup": {"of", "file"}, "video": {"of", "file"}}


# ---------------------------------------------------------------- encoding

def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sha256(data):
    if isinstance(data, str):
        data = data.encode("utf-8")
    return "sha256:" + hashlib.sha256(data).hexdigest()


def is_hash(x):
    return isinstance(x, str) and HASH_RE.match(x) is not None


def is_key(x):
    return isinstance(x, str) and KEY_RE.match(x) is not None


def is_int(x):
    return isinstance(x, int) and not isinstance(x, bool)


def key_of(seed):
    return "ed25519:" + ed25519.public_key(seed).hex()


def record_message(rec):
    return RECORD_MSG + canonical({k: v for k, v in rec.items() if k != "sigs"})


def sign_record(rec, seed):
    """Add this seed's signature to `rec["sigs"]` (in place) and return rec."""
    sig = ed25519.sign(seed, record_message(rec)).hex()
    rec.setdefault("sigs", {})[key_of(seed)] = sig
    return rec


def entry_hash(entry):
    return sha256(canonical({k: v for k, v in entry.items() if k not in ("hash", "wsig")}))


def parse_time(s):
    return int(_dt.datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=_dt.timezone.utc).timestamp())


def format_time(seconds):
    return _dt.datetime.fromtimestamp(seconds, _dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def make_entry(prev_entry, rec, at, registry_seed):
    """Chain `rec` after `prev_entry` (None for the first) at server time `at` and sign it as the registry."""
    entry = {"v": FORMAT, "seq": 0 if prev_entry is None else prev_entry["seq"] + 1,
             "prev": GENESIS if prev_entry is None else prev_entry["hash"], "at": at, "rec": rec}
    entry["hash"] = entry_hash(entry)
    entry["wsig"] = ed25519.sign(registry_seed, ENTRY_MSG + entry["hash"].encode("ascii")).hex()
    return entry


def jaccard_ppm(a, b):
    """Jaccard distance of two sets in parts per million, rounded down; 0 when both are empty."""
    a, b = set(a), set(b)
    union = len(a | b)
    if union == 0:
        return 0
    return (union - len(a & b)) * PPM // union


def closure_hash(names):
    return sha256(canonical(sorted(set(names))))


# ---------------------------------------------------------------- shape

def _text_problems(name, x, max_len):
    if not isinstance(x, str) or not x or len(x) > max_len or CONTROL_RE.search(x):
        return [f"{name}: must be 1-{max_len} characters without control characters"]
    return []


def _display_name_problems(name, x):
    out = _text_problems(name, x, 40)
    if not out and ("@" in x or x != x.strip()):
        out.append(f"{name}: a display name has no '@' and no leading or trailing spaces")
    return out


def _key_list_problems(name, xs, allow_empty=False):
    if not isinstance(xs, list) or (not xs and not allow_empty):
        return [f"{name}: must be a {'' if allow_empty else 'non-empty '}list of keys"]
    if any(not is_key(x) for x in xs):
        return [f"{name}: every item must be a key"]
    if len(set(xs)) != len(xs):
        return [f"{name}: duplicate keys"]
    return []


def record_shape_problems(rec):
    """Problems of a record's own fields and signatures (not of its references)."""
    if not isinstance(rec, dict):
        return ["rec: must be an object"]
    t = rec.get("type")
    if t not in RECORD_FIELDS:
        return [f"rec: type must be one of {', '.join(RECORD_FIELDS)}"]
    required, optional = RECORD_FIELDS[t]
    if t == "result" and rec.get("kind") in RESULT_KIND_FIELDS:
        required = required | RESULT_KIND_FIELDS[rec["kind"]]
        optional = {"party"}
    fields = set(rec) - {"type", "by", "sigs"}
    out = [f"rec: missing field {k!r}" for k in sorted(required - fields)]
    out += [f"rec: unknown field {k!r} for {t}" for k in sorted(fields - required - optional)]
    if not is_key(rec.get("by")):
        out.append("rec: by must be a key ed25519:<64 hex>")
    if out:
        return out

    if "quest" in rec:
        out += _text_problems("quest", rec["quest"], 200)
    for k in ("head", "party", "proof", "demo", "closure", "of", "file", "about"):
        if k in rec and not is_hash(rec[k]):
            out.append(f"{k}: must be a hash")
    if t == "registry":
        out += _text_problems("name", rec["name"], 64)
        if not is_int(rec["lapse_days"]) or rec["lapse_days"] < 1:
            out.append("lapse_days: must be a positive integer")
        if not is_int(rec["route_threshold"]) or not 0 < rec["route_threshold"] <= PPM:
            out.append("route_threshold: must be an integer in 1..1000000 (parts per million)")
        if not is_int(rec["max_record_bytes"]) or not 256 <= rec["max_record_bytes"] <= 65536:
            out.append("max_record_bytes: must be an integer in 256..65536")
        out += _key_list_problems("committee", rec["committee"], allow_empty=True)
        if not is_int(rec["quorum"]) or rec["quorum"] < 1:
            out.append("quorum: must be a positive integer")
    elif t == "player":
        out += _display_name_problems("name", rec["name"])
    elif t == "result":
        if rec["kind"] not in RESULT_KINDS:
            out.append(f"kind: must be one of {', '.join(RESULT_KINDS)}")
        if rec["category"] not in CATEGORIES:
            out.append(f"category: must be one of {', '.join(CATEGORIES)}")
        if "distances" in rec:
            ds = rec["distances"]
            if not isinstance(ds, dict) or any(not is_hash(k) for k in ds):
                out.append("distances: must map entry hashes to integers")
            elif any(not is_int(v) or not 0 <= v <= PPM for v in ds.values()):
                out.append("distances: every value must be an integer in 0..1000000 (parts per million)")
    elif t == "party":
        out += _display_name_problems("name", rec["name"])
        ms = rec["members"]
        if not isinstance(ms, list) or not ms:
            out.append("members: must be a non-empty list")
        else:
            keys = []
            for m in ms:
                if not isinstance(m, dict) or set(m) != {"key", "roles"} or not is_key(m.get("key")):
                    out.append("members: each member is {key, roles}")
                    continue
                keys.append(m["key"])
                rs = m["roles"]
                if not isinstance(rs, list) or not rs or any(r not in CREDIT_ROLES for r in rs) \
                        or len(set(rs)) != len(rs):
                    out.append("members: roles must be a non-empty list of distinct CRediT roles")
            if len(set(keys)) != len(keys):
                out.append("members: duplicate keys")
            elif rec["by"] not in keys:
                out.append("members: the party's author must be a member")
    elif t == "decision":
        if rec["verdict"] not in VERDICTS:
            out.append(f"verdict: must be one of {', '.join(VERDICTS)}")
        out += _key_list_problems("committee", rec["committee"])
        ev = rec["evidence"]
        if not isinstance(ev, list) or any(not is_hash(h) for h in ev) or len(set(ev)) != len(ev):
            out.append("evidence: must be a list of distinct hashes")
        if not isinstance(rec["note"], str) or len(rec["note"]) > 280 or CONTROL_RE.search(rec["note"]):
            out.append("note: at most 280 characters without control characters")
        if isinstance(rec["committee"], list) and rec["by"] not in rec["committee"]:
            out.append("committee: the decision's author must be on the committee")
    if out:
        return out
    return signature_problems(rec)


def required_signers(rec):
    if rec["type"] == "party":
        return {m["key"] for m in rec["members"]}
    if rec["type"] == "decision":
        return set(rec["committee"])
    return {rec["by"]}


def signature_problems(rec):
    sigs = rec.get("sigs")
    if not isinstance(sigs, dict):
        return ["sigs: must be an object {key: signature}"]
    need = required_signers(rec)
    out = [f"sigs: missing signature of {k}" for k in sorted(need - set(sigs))]
    out += [f"sigs: unexpected signer {k}" for k in sorted(set(sigs) - need)]
    if out:
        return out
    msg = record_message(rec)
    for k in sorted(sigs):
        s = sigs[k]
        if not isinstance(s, str) or not SIG_RE.match(s) or \
                not ed25519.verify(bytes.fromhex(k[8:]), msg, bytes.fromhex(s)):
            out.append(f"sigs: bad signature of {k}")
    return out


# ---------------------------------------------------------------- the chain and its indexes

class Registry:
    """The entries of one registry file, checked one by one, with the indexes the rules need."""

    def __init__(self):
        self.entries = []
        self.by_hash = {}
        self.header = None
        self.key = None
        self.names = {}            # key -> latest display name
        self.parties = {}          # entry hash -> set of member keys
        self.attempts = {}         # (quest, actor, head) -> first attempt entry
        self.live = {}             # (quest, actor) -> {"since", "last", "declarations"}
        self.attempt_live = {}     # attempt entry hash -> bool
        self.proofs = {}           # quest -> [proof result entries in order]
        self.decisions = {}        # entry hash -> [decision entries in order]
        self.quests = {}           # quest -> [(actor) in first-declaration order]

    # -- checking

    def check(self, entry):
        """Problems of `entry` as the next line; empty when it may be appended."""
        if not isinstance(entry, dict) or set(entry) != ENTRY_FIELDS:
            return ["entry: must have exactly the fields " + ", ".join(sorted(ENTRY_FIELDS))]
        out = []
        n = len(self.entries)
        if entry["v"] != FORMAT:
            out.append(f"v: must be {FORMAT!r}")
        if entry["seq"] != n or not is_int(entry["seq"]):
            out.append(f"seq: expected {n}")
        if entry["prev"] != (self.entries[-1]["hash"] if self.entries else GENESIS):
            out.append("prev: does not match the previous entry's hash")
        if not isinstance(entry["at"], str) or not TIME_RE.match(entry["at"]):
            out.append("at: must be YYYY-MM-DDTHH:MM:SSZ")
        elif self.entries and parse_time(entry["at"]) < parse_time(self.entries[-1]["at"]):
            out.append("at: earlier than the previous entry")
        if entry["hash"] != entry_hash(entry):
            out.append("hash: does not match the entry")
        rec = entry["rec"]
        if n == 0:
            if not isinstance(rec, dict) or rec.get("type") != "registry":
                return out + ["rec: the first entry must be the registry record"]
            limit, key = HEADER_MAX_BYTES, rec.get("by")
        else:
            if isinstance(rec, dict) and rec.get("type") == "registry":
                return out + ["rec: only the first entry may be a registry record"]
            limit, key = self.header["max_record_bytes"], self.key
        size = len(canonical(rec))
        if size > limit:
            return out + [f"rec: {size} bytes, over the limit of {limit}"]
        shape = record_shape_problems(rec)
        if shape:
            return out + shape
        if not (isinstance(entry["wsig"], str) and SIG_RE.match(entry["wsig"]) and
                ed25519.verify(bytes.fromhex(key[8:]), ENTRY_MSG + entry["hash"].encode("ascii"),
                               bytes.fromhex(entry["wsig"]))):
            out.append("wsig: not the registry's signature of this entry")
        return out + self.reference_problems(rec)

    def actor(self, rec):
        return rec.get("party", rec["by"])

    def reference_problems(self, rec):
        out = []
        t = rec["type"]
        if "party" in rec:
            members = self.parties.get(rec["party"])
            if members is None:
                out.append("party: not an earlier party record")
            elif rec["by"] not in members:
                out.append("party: the author is not a member of that party")
        if t == "result" and rec["kind"] == "proof" and not out:
            if (rec["quest"], self.actor(rec), rec["head"]) not in self.attempts:
                out.append("head: no earlier attempt on this quest by this author with this head")
            earlier = {e["hash"] for e in self.proofs.get(rec["quest"], [])}
            if set(rec["distances"]) != earlier:
                out.append("distances: must name exactly the earlier proof results on this quest")
        if t == "result" and rec["kind"] != "proof":
            target = self.by_hash.get(rec["of"])
            if target is None or target["rec"]["type"] != "result" or target["rec"]["kind"] != "proof" \
                    or target["rec"]["quest"] != rec["quest"]:
                out.append("of: not an earlier proof result on this quest")
        if t == "decision":
            if rec["about"] not in self.by_hash:
                out.append("about: not an earlier entry")
            pool = set(self.header["committee"])
            if not set(rec["committee"]) <= pool:
                out.append("committee: members must be in the registry's committee pool")
            if len(rec["committee"]) < self.header["quorum"]:
                out.append(f"committee: needs at least {self.header['quorum']} members")
        return out

    # -- indexing

    def add(self, entry):
        """Check and append `entry`; returns its problems (and does not append) when there are any."""
        problems = self.check(entry)
        if problems:
            return problems
        self.entries.append(entry)
        self.by_hash[entry["hash"]] = entry
        rec, t, at = entry["rec"], entry["rec"]["type"], parse_time(entry["at"])
        if t == "registry":
            self.header, self.key = rec, rec["by"]
        elif t == "player":
            self.names[rec["by"]] = rec["name"]
        elif t == "party":
            self.parties[entry["hash"]] = {m["key"] for m in rec["members"]}
        elif t == "declaration":
            k = (rec["quest"], self.actor(rec))
            st = self.live.get(k)
            if st is None or self._lapsed(st, at):
                st = self.live[k] = {"since": at, "last": at, "declarations": (st or {}).get("declarations", 0)}
            else:
                st["last"] = at
            st["declarations"] += 1
            order = self.quests.setdefault(rec["quest"], [])
            if k[1] not in order:
                order.append(k[1])
        elif t == "attempt":
            k = (rec["quest"], self.actor(rec))
            st = self.live.get(k)
            live = st is not None and not self._lapsed(st, at)
            if live:
                st["last"] = at
            self.attempt_live[entry["hash"]] = live
            self.attempts.setdefault((rec["quest"], k[1], rec["head"]), entry)
        elif t == "result" and rec["kind"] == "proof":
            self.proofs.setdefault(rec["quest"], []).append(entry)
        elif t == "decision":
            self.decisions.setdefault(rec["about"], []).append(entry)
        return []

    def _lapsed(self, st, at):
        return at - st["last"] >= self.header["lapse_days"] * DAY

    # -- the claiming rules

    def verdict(self, entry_hash_):
        ds = self.decisions.get(entry_hash_)
        return ds[-1]["rec"]["verdict"] if ds else None

    def credits(self):
        """{result entry hash: {"credit": first|route|writeup|video|none, "reason": ...}} for every result."""
        out = {}
        credited = {}  # quest -> [credited proof entries]
        threshold = self.header["route_threshold"]
        for e in self.entries:
            rec = e["rec"]
            if rec["type"] != "result":
                continue
            h = e["hash"]
            if self.verdict(h) == "reject":
                out[h] = {"credit": "none", "reason": "rejected by a committee"}
                continue
            if rec["kind"] != "proof":
                ok = out.get(rec["of"], {}).get("credit") in ("first", "route")
                out[h] = {"credit": rec["kind"], "reason": "of a credited proof"} if ok else \
                    {"credit": "none", "reason": "of a proof without credit"}
                continue
            first = self.attempts[(rec["quest"], self.actor(rec), rec["head"])]
            if not self.attempt_live[first["hash"]]:
                out[h] = {"credit": "none", "reason": "no live declaration before the first witnessed check",
                          "first_check": first["hash"]}
                continue
            prior = credited.setdefault(rec["quest"], [])
            if not prior:
                out[h] = {"credit": "first", "reason": "first credited proof; closes the quest",
                          "first_check": first["hash"]}
            else:
                nearest = min(rec["distances"][p["hash"]] for p in prior)
                if nearest < threshold:
                    out[h] = {"credit": "none", "reason": f"same route: distance {nearest} < {threshold} ppm",
                              "first_check": first["hash"]}
                    continue
                out[h] = {"credit": "route", "reason": f"new route: distance {nearest} >= {threshold} ppm",
                          "first_check": first["hash"]}
            prior.append(e)
        return out

    def quest_state(self, quest, now=None):
        """Who declared, the last attempt, lapsed or not, results and routes, as of `now` (default: last entry)."""
        now_s = parse_time(now) if now else parse_time(self.entries[-1]["at"])
        credits = self.credits()
        declarers = []
        for actor in self.quests.get(quest, []):
            st = self.live[(quest, actor)]
            last_attempt = None
            for e in self.entries:
                r = e["rec"]
                if r["type"] == "attempt" and r["quest"] == quest and self.actor(r) == actor:
                    last_attempt = e["at"]
            is_party = actor in self.parties
            declarers.append({
                "actor": actor,
                "name": self.by_hash[actor]["rec"]["name"] if is_party else self.names.get(actor),
                "party": is_party,
                "since": format_time(st["since"]),
                "last_activity": format_time(st["last"]),
                "last_attempt": last_attempt,
                "declarations": st["declarations"],
                "lapsed": now_s - st["last"] >= self.header["lapse_days"] * DAY,
            })
        results = []
        for e in self.entries:
            r = e["rec"]
            if r["type"] == "result" and r["quest"] == quest:
                results.append({"entry": e["hash"], "at": e["at"], "kind": r["kind"], "by": r["by"],
                                "actor": self.actor(r), "category": r["category"], **credits[e["hash"]]})
        closed_by = next((x["entry"] for x in results if x["credit"] == "first"), None)
        return {"quest": quest, "as_of": format_time(now_s), "closed": closed_by is not None, "closed_by": closed_by,
                "declarers": declarers, "results": results,
                "routes": [x["entry"] for x in results if x["credit"] in ("first", "route")]}


# ---------------------------------------------------------------- whole files

def read_lines(text):
    """Parse a registry file's text into entries; returns (entries, problems)."""
    entries, problems = [], []
    for i, line in enumerate(text.splitlines()):
        try:
            entries.append(json.loads(line))
        except json.JSONDecodeError as exc:
            problems.append(f"line {i}: not JSON ({exc.msg})")
            entries.append(None)
    return entries, problems


def verify_text(text, closures=None):
    """Re-check a whole registry file offline. `closures` maps closure hashes to name lists (optional);
    when given, every proof result's distances are recomputed. Returns (registry, problems)."""
    entries, problems = read_lines(text)
    reg = Registry()
    if not text.endswith("\n") and text:
        problems.append("file: the last line has no newline")
    for i, e in enumerate(entries):
        if e is None:
            break
        ps = reg.add(e)
        if ps:
            problems += [f"line {i}: {p}" for p in ps]
            break  # later lines chain on a broken one; stop at the first break
    if closures is not None and not problems:
        problems += closure_problems(reg, closures)
    return reg, problems


def closure_problems(reg, closures):
    out = []
    by_entry = {}
    for e in reg.entries:
        r = e["rec"]
        if r["type"] != "result" or r["kind"] != "proof":
            continue
        names = closures.get(r["closure"])
        if names is None:
            out.append(f"seq {e['seq']}: closure {r['closure']} not given")
            continue
        if closure_hash(names) != r["closure"]:
            out.append(f"seq {e['seq']}: closure file does not hash to {r['closure']}")
            continue
        by_entry[e["hash"]] = names
        for other, d in sorted(r["distances"].items()):
            if other in by_entry and jaccard_ppm(names, by_entry[other]) != d:
                out.append(f"seq {e['seq']}: distance to {other} is {jaccard_ppm(names, by_entry[other])}, "
                           f"not {d}")
    return out

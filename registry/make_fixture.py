"""Build the fixture registry in registry/fixtures/registry-1/ (deterministic: fixed times, fixed test keys).

    python3 -B registry/make_fixture.py [OUT_DIR]

The keys are TEST KEYS derived from public labels (`seed = SHA-256("mathrpg-registry-1 test key: " + label)`), so
anyone can rebuild the fixture byte for byte. Never use them for anything else.

The story, on quest `ivt` (the intermediate value theorem) unless noted:
- ada declares, checks and posts the first proof: credit `first`, the quest closes;
- bob checks before he declares, then declares and posts that proof: no credit (proof before declaration);
- cy declares and posts a proof far from ada's (distance >= the threshold): credit `route`;
- dee declares, goes quiet for 64 days, checks: the declaration had lapsed, no credit; dee renews, checks again and
  posts a proof with ada's closure (distance 0): no credit, same route;
- bob posts a write-up of ada's proof: credit `writeup`;
- a party of ada and bob declares quest `evt`, checks and posts the first proof; a committee of two rejects it.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import core  # noqa: E402

OUT = Path(__file__).resolve().parent / "fixtures" / "registry-1"
BASE = core.parse_time("2026-01-01T00:00:00Z")
THRESHOLD = 200_000


def test_seed(label):
    return bytes.fromhex(core.sha256("mathrpg-registry-1 test key: " + label)[7:])


def day(n, minute=0):
    return core.format_time(BASE + n * core.DAY + minute * 60)


CLOSURES = {
    "ada": ["Continuous", "IsPreconnected", "IsPreconnected.intermediate_value", "OrderTopology", "Real",
            "Set.Icc", "isPreconnected_Icc"],
    "bob": ["Continuous", "IsCompact", "IsCompact.exists_isMinOn", "Real", "Set.Icc", "sSup", "Real.sSup_le"],
    "cy": ["Continuous", "Filter.Tendsto", "Real", "Real.exists_floor", "Set.Icc", "intermediate_value_Icc_bisect",
           "Nat.rec"],
    "dee": ["Continuous", "IsPreconnected", "IsPreconnected.intermediate_value", "OrderTopology", "Real",
            "Set.Icc", "isPreconnected_Icc"],
    "party": ["Continuous", "IsCompact", "IsCompact.exists_isMaxOn", "Real", "Set.Icc"],
}


class Builder:
    def __init__(self):
        self.reg = core.Registry()
        self.seed = test_seed("registry")
        self.keys = {}

    def key(self, label):
        self.keys.setdefault(label, test_seed(label))
        return core.key_of(self.keys[label])

    def post(self, at, rec, *signers):
        for s in signers:
            core.sign_record(rec, self.keys[s] if s in self.keys else test_seed(s))
        last = self.reg.entries[-1] if self.reg.entries else None
        entry = core.make_entry(last, rec, at, self.seed)
        problems = self.reg.add(entry)
        if problems:
            raise AssertionError(problems)
        return entry["hash"]

    def proof(self, at, who, quest, head, closure_label, party=None, signer=None):
        rec = {"type": "result", "by": self.key(who), "quest": quest, "kind": "proof", "category": "human",
               "proof": core.sha256(f"proof file of {closure_label}"),
               "demo": core.sha256(f"demo file of {closure_label}"), "head": head,
               "closure": core.closure_hash(CLOSURES[closure_label]),
               "distances": {p["hash"]: core.jaccard_ppm(CLOSURES[closure_label], self.closure_of[p["hash"]])
                             for p in self.reg.proofs.get(quest, [])}}
        if party:
            rec["party"] = party
        h = self.post(at, rec, signer or who)
        self.closure_of[h] = CLOSURES[closure_label]
        return h


def build():
    b = Builder()
    b.closure_of = {}
    k = b.key
    committee = [k("c1"), k("c2"), k("c3")]
    b.post(day(0), {"type": "registry", "by": core.key_of(b.seed), "name": "MathRPG fixture registry",
                    "lapse_days": 60, "route_threshold": THRESHOLD, "max_record_bytes": 2048,
                    "committee": committee, "quorum": 2}, "registry")
    names = {"ada": "Ada", "bob": "Bob", "cy": "Cy", "dee": "Dee"}
    for i, (label, name) in enumerate(names.items()):
        b.post(day(0, 1 + i), {"type": "player", "by": k(label), "name": name}, label)
    head = {x: core.sha256(f"demo head {x}") for x in ("ada1", "bob1", "cy1", "dee1", "dee2", "party1", "wit")}
    att = lambda at, who, quest, h, party=None: b.post(  # noqa: E731
        at, dict({"type": "attempt", "by": k(who), "quest": quest, "head": h}, **({"party": party} if party else {})),
        who)
    decl = lambda at, who, quest, party=None: b.post(  # noqa: E731
        at, dict({"type": "declaration", "by": k(who), "quest": quest}, **({"party": party} if party else {})), who)

    decl(day(0, 10), "ada", "ivt")
    att(day(1), "bob", "ivt", head["bob1"])                 # bob checks before declaring
    decl(day(2), "bob", "ivt")
    att(day(3), "ada", "ivt", head["ada1"])
    ada = b.proof(day(3, 5), "ada", "ivt", head["ada1"], "ada")
    b.proof(day(4), "bob", "ivt", head["bob1"], "bob")      # no credit: checked before declaring
    decl(day(5), "cy", "ivt")
    att(day(6), "cy", "ivt", head["cy1"])
    b.proof(day(6, 5), "cy", "ivt", head["cy1"], "cy")      # a new route
    decl(day(6, 10), "dee", "ivt")
    att(day(70), "dee", "ivt", head["dee1"])                # 64 days quiet: lapsed
    b.proof(day(70, 5), "dee", "ivt", head["dee1"], "dee")
    decl(day(71), "dee", "ivt")                              # renewal
    att(day(72), "dee", "ivt", head["dee2"])
    b.proof(day(72, 5), "dee", "ivt", head["dee2"], "dee")  # same route as ada
    b.post(day(73), {"type": "result", "by": k("bob"), "quest": "ivt", "kind": "writeup", "category": "human",
                     "of": ada, "file": core.sha256("write-up of ada's proof")}, "bob")
    b.post(day(73, 5), {"type": "witness", "by": k("ada"), "head": head["wit"]}, "ada")
    party = b.post(day(74), {"type": "party", "by": k("ada"), "name": "Ada and Bob",
                             "members": [{"key": k("ada"), "roles": ["methodology", "software"]},
                                         {"key": k("bob"), "roles": ["validation", "writing-original-draft"]}]},
                   "ada", "bob")
    decl(day(74, 5), "ada", "evt", party)
    att(day(75), "bob", "evt", head["party1"], party)
    evt = b.proof(day(75, 5), "bob", "evt", head["party1"], "party", party=party)
    b.post(day(80), {"type": "decision", "by": k("c1"), "about": evt, "verdict": "reject",
                     "committee": [k("c1"), k("c2")], "evidence": [core.sha256("committee evidence bundle")],
                     "note": "The proof file does not check against the quest's pinned statement."}, "c1", "c2")
    return b


def write(out=OUT):
    b = build()
    out = Path(out)
    (out / "closures").mkdir(parents=True, exist_ok=True)
    text = "".join(core.canonical(e).decode("utf-8") + "\n" for e in b.reg.entries)
    (out / "registry.jsonl").write_text(text, encoding="utf-8")
    for label, names in CLOSURES.items():
        (out / "closures" / f"{label}.json").write_text(json.dumps(sorted(set(names)), indent=1) + "\n",
                                                        encoding="utf-8")
    expected = {"credits": b.reg.credits(),
                "ivt": b.reg.quest_state("ivt"), "evt": b.reg.quest_state("evt")}
    (out / "expected.json").write_text(json.dumps(expected, indent=1, sort_keys=True, ensure_ascii=False) + "\n",
                                       encoding="utf-8")
    return b


if __name__ == "__main__":
    write(sys.argv[1] if len(sys.argv) > 1 else OUT)
    print(f"wrote {OUT if len(sys.argv) < 2 else sys.argv[1]}")

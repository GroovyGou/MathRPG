"""Tests for the registry (mathrpg-registry/1) and its Ed25519.

    python3 -B -m unittest -v registry.test_registry
    python3 -B registry/test_registry.py

Test data: RFC 8032 ("Edwards-Curve Digital Signature Algorithm (EdDSA)", S. Josefsson and I. Liusvaara, IETF,
January 2017), section 7.1, "Test Vectors for Ed25519": TEST 1, TEST 2, TEST 3 and TEST SHA(abc), copied as
published. TEST 1024 is not included here (its 1023-byte message was not copied).
"""
import contextlib
import copy
import hashlib
import io
import importlib.util
import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import core  # noqa: E402
import ed25519  # noqa: E402
import make_fixture as mf  # noqa: E402

# registry/registry.py by path: under `python3 -m unittest registry.test_registry` the name `registry` is the folder.
_spec = importlib.util.spec_from_file_location("registry_server", HERE / "registry.py")
server = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(server)

FIXTURE = HERE / "fixtures" / "registry-1"

# RFC 8032 section 7.1: (secret key, public key, message, signature), all hex.
RFC8032_7_1 = [
    ("TEST 1",
     "9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60",
     "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a",
     "",
     "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b"),  # noqa: E501
    ("TEST 2",
     "4ccd089b28ff96da9db6c346ec114e0f5b8a319f35aba624da8cf6ed4fb8a6fb",
     "3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c",
     "72",
     "92a009a9f0d4cab8720e820b5f642540a2b27b5416503f8fb3762223ebdb69da085ac1e43e15996e458f3613d0f11d8c387b2eaeb4302aeeb00d291612bb0c00"),  # noqa: E501
    ("TEST 3",
     "c5aa8df43f9f837bedb7442f31dcb7b166d38535076f094b85ce3a2e0b4458f7",
     "fc51cd8e6218a1a38da47ed00230f0580816ed13ba3303ac5deb911548908025",
     "af82",
     "6291d657deec24024827e69c3abe01a30ce548a284743a445e3680d7db5ac3ac18ff9b538d16f290ae67f760984dc6594a7c15e9716ed28dc027beceea1ec40a"),  # noqa: E501
    ("TEST SHA(abc)",
     "833fe62409237b9d62ec77587520911e9a759cec1d19755b7da901b96dca3d42",
     "ec172b93ad5e563bf4932c70e1245034c35467ef2efd4d64ebf819683467e2bf",
     "ddaf35a193617abacc417349ae20413112e6fa4e89a97ea20a9eeee64b55d39a2192992a274fc1a836ba3c23a3feebbd454d4423643ce80e2a9ac94fa54ca49f",  # noqa: E501
     "dc2a4459e7369633a52b1bf277839a00201009a3efbf3ecb69bea2186c26b58909351fc9ac90b3ecfdfbc7c66431e0303dca179c138ac17ad9bef1177331a704"),  # noqa: E501
]


class Ed25519Test(unittest.TestCase):
    def test_rfc8032_vectors(self):
        for name, sk, pk, msg, sig in RFC8032_7_1:
            with self.subTest(name):
                sk, pk, msg, sig = map(bytes.fromhex, (sk, pk, msg, sig))
                self.assertEqual(ed25519.public_key(sk), pk)
                self.assertEqual(ed25519.sign(sk, msg), sig)
                self.assertTrue(ed25519.verify(pk, msg, sig))

    def test_sha_abc_message_is_sha512_of_abc(self):
        self.assertEqual(RFC8032_7_1[3][3], hashlib.sha512(b"abc").hexdigest())

    def test_rejects_changes(self):
        _, _, pk, msg, sig = RFC8032_7_1[2]
        pk, msg, sig = map(bytes.fromhex, (pk, msg, sig))
        self.assertFalse(ed25519.verify(pk, msg + b"\x00", sig))
        for i in (0, 31, 32, 63):
            bad = bytearray(sig)
            bad[i] ^= 1
            self.assertFalse(ed25519.verify(pk, msg, bytes(bad)))
        other = bytes.fromhex(RFC8032_7_1[0][2])
        self.assertFalse(ed25519.verify(other, msg, sig))
        # S + L is the same scalar but non-canonical: must be refused (RFC 8032 section 5.1.7)
        s = int.from_bytes(sig[32:], "little") + ed25519.L
        self.assertFalse(ed25519.verify(pk, msg, sig[:32] + s.to_bytes(32, "little")))
        self.assertFalse(ed25519.verify(pk[:31], msg, sig))


# ---------------------------------------------------------------- helpers

def chain(lapse_days=60):
    """An in-memory registry with the fixture's header and test keys."""
    b = mf.Builder()
    b.closure_of = {}
    b.post(mf.day(0), {"type": "registry", "by": core.key_of(b.seed), "name": "test", "lapse_days": lapse_days,
                       "route_threshold": mf.THRESHOLD, "max_record_bytes": 2048,
                       "committee": [b.key("c1"), b.key("c2"), b.key("c3")], "quorum": 2}, "registry")
    return b


def declare(b, at, who, quest="q"):
    return b.post(at, {"type": "declaration", "by": b.key(who), "quest": quest}, who)


def attempt(b, at, who, head, quest="q"):
    return b.post(at, {"type": "attempt", "by": b.key(who), "quest": quest, "head": head}, who)


def cli(*args):
    """Run the command line quietly; returns (exit code, printed JSON)."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = server.main([str(a) for a in args])
    return code, json.loads(out.getvalue())


def fixture_text():
    return (FIXTURE / "registry.jsonl").read_text(encoding="utf-8")


def fixture_registry():
    reg, problems = core.verify_text(fixture_text(), server.load_closures(FIXTURE / "closures"))
    assert not problems, problems
    return reg


class RecordTest(unittest.TestCase):
    def test_every_record_round_trips(self):
        reg = fixture_registry()
        types = set()
        for line in fixture_text().splitlines():
            entry = json.loads(line)
            types.add(entry["rec"]["type"])
            self.assertEqual(core.canonical(entry).decode("utf-8"), line)
            self.assertEqual(core.entry_hash(entry), entry["hash"])
            self.assertEqual(core.record_shape_problems(entry["rec"]), [])
            self.assertEqual(json.loads(core.canonical(json.loads(line))), entry)
        self.assertEqual(types, set(core.RECORD_FIELDS))
        self.assertEqual(len(reg.entries), len(fixture_text().splitlines()))

    def test_records_stay_small(self):
        for e in fixture_registry().entries:
            self.assertLess(len(core.canonical(e["rec"])), 2048, e["rec"]["type"])

    def test_no_personal_data_fields(self):
        b = chain()
        rec = {"type": "player", "by": b.key("ada"), "name": "ada@example.org"}
        core.sign_record(rec, mf.test_seed("ada"))
        self.assertIn("name: a display name has no '@' and no leading or trailing spaces",
                      core.record_shape_problems(rec))
        rec = {"type": "declaration", "by": b.key("ada"), "quest": "q", "email": "x"}
        core.sign_record(rec, mf.test_seed("ada"))
        self.assertIn("rec: unknown field 'email' for declaration", core.record_shape_problems(rec))

    def test_size_limit(self):
        b = chain()
        rec = {"type": "declaration", "by": b.key("ada"), "quest": "q" * 200}
        b.post(mf.day(1), rec, "ada")
        big = {"type": "decision", "by": b.key("c1"), "about": b.reg.entries[-1]["hash"], "verdict": "uphold",
               "committee": [b.key("c1"), b.key("c2")], "evidence": [core.sha256(str(i)) for i in range(40)],
               "note": ""}
        with self.assertRaises(AssertionError) as cm:
            b.post(mf.day(2), big, "c1", "c2")
        self.assertIn("over the limit of 2048", str(cm.exception))

    def test_signatures_required(self):
        b = chain()
        party = {"type": "party", "by": b.key("ada"), "name": "Two",
                 "members": [{"key": b.key("ada"), "roles": ["software"]}, {"key": b.key("bob"), "roles": ["validation"]}]}
        with self.assertRaises(AssertionError) as cm:
            b.post(mf.day(1), copy.deepcopy(party), "ada")
        self.assertIn("missing signature", str(cm.exception))
        b.post(mf.day(1), party, "ada", "bob")
        # a record signed by someone other than its `by`
        rec = {"type": "declaration", "by": b.key("ada"), "quest": "q"}
        core.sign_record(rec, mf.test_seed("bob"))
        self.assertTrue(any("signature" in p or "signer" in p for p in core.record_shape_problems(rec)))

    def test_committee_rules(self):
        b = chain()
        h = declare(b, mf.day(1), "ada")
        one = {"type": "decision", "by": b.key("c1"), "about": h, "verdict": "uphold",
               "committee": [b.key("c1")], "evidence": [], "note": ""}
        with self.assertRaises(AssertionError) as cm:
            b.post(mf.day(2), one, "c1")
        self.assertIn("needs at least 2 members", str(cm.exception))
        outsider = {"type": "decision", "by": b.key("c1"), "about": h, "verdict": "uphold",
                    "committee": [b.key("c1"), b.key("zed")], "evidence": [], "note": ""}
        with self.assertRaises(AssertionError) as cm:
            b.post(mf.day(2), outsider, "c1", "zed")
        self.assertIn("committee pool", str(cm.exception))


class RulesTest(unittest.TestCase):
    def test_proof_before_declaration_earns_no_credit(self):
        b = chain()
        head = core.sha256("head")
        attempt(b, mf.day(1), "ada", head)         # checked before declaring
        declare(b, mf.day(2), "ada")
        attempt(b, mf.day(3), "ada", head)         # the same head again, now declared: still not the first check
        h = b.proof(mf.day(3, 1), "ada", "q", head, "ada")
        credit = b.reg.credits()[h]
        self.assertEqual(credit["credit"], "none")
        self.assertIn("no live declaration", credit["reason"])
        # a new check after declaring earns credit
        head2 = core.sha256("head 2")
        attempt(b, mf.day(4), "ada", head2)
        h2 = b.proof(mf.day(4, 1), "ada", "q", head2, "ada")
        self.assertEqual(b.reg.credits()[h2]["credit"], "first")

    def test_a_result_needs_a_witnessed_check(self):
        b = chain()
        declare(b, mf.day(1), "ada")
        with self.assertRaises(AssertionError) as cm:
            b.proof(mf.day(2), "ada", "q", core.sha256("never witnessed"), "ada")
        self.assertIn("no earlier attempt", str(cm.exception))

    def test_lapse_at_60_days_and_renewal(self):
        b = chain()
        declare(b, mf.day(0, 10), "ada")
        a1 = attempt(b, mf.day(59, 10), "ada", core.sha256("a1"))          # 59 days: live, renews activity
        self.assertTrue(b.reg.attempt_live[a1])
        st = b.reg.quest_state("q", mf.day(119, 9))                          # 59 d 23 h 59 m after a1
        self.assertFalse(st["declarers"][0]["lapsed"])
        st = b.reg.quest_state("q", mf.day(119, 10))                         # exactly 60 days: lapsed
        self.assertTrue(st["declarers"][0]["lapsed"])
        a2 = attempt(b, mf.day(119, 10), "ada", core.sha256("a2"))
        self.assertFalse(b.reg.attempt_live[a2])                             # a lapsed declaration is not renewed
        a3 = attempt(b, mf.day(120), "ada", core.sha256("a3"))               # ... by attempts
        self.assertFalse(b.reg.attempt_live[a3])
        declare(b, mf.day(121), "ada")                                       # renewal
        st = b.reg.quest_state("q", mf.day(121))
        self.assertEqual(st["declarers"][0]["declarations"], 2)              # the history stays
        self.assertEqual(st["declarers"][0]["since"], mf.day(121))
        self.assertFalse(st["declarers"][0]["lapsed"])
        a4 = attempt(b, mf.day(122), "ada", core.sha256("a4"))
        self.assertTrue(b.reg.attempt_live[a4])
        h = b.proof(mf.day(122, 1), "ada", "q", core.sha256("a4"), "ada")
        self.assertEqual(b.reg.credits()[h]["credit"], "first")

    def test_lapse_days_comes_from_the_header(self):
        b = chain(lapse_days=1)
        declare(b, mf.day(0), "ada")
        self.assertFalse(b.reg.attempt_live[attempt(b, mf.day(1), "ada", core.sha256("x"))])

    def test_several_declarations_on_one_quest(self):
        st = fixture_registry().quest_state("ivt")
        self.assertEqual([d["name"] for d in st["declarers"]], ["Ada", "Bob", "Cy", "Dee"])
        self.assertEqual(len(st["results"]), 6)                               # nobody was blocked
        self.assertTrue(st["closed"])
        dee = st["declarers"][3]
        self.assertEqual((dee["declarations"], dee["lapsed"]), (2, False))

    def test_route_credit_by_distance(self):
        reg = fixture_registry()
        st = reg.quest_state("ivt")
        by_name = {}
        for r in st["results"]:
            by_name.setdefault(reg.names[r["by"]], []).append(r)
        self.assertEqual(by_name["Ada"][0]["credit"], "first")
        self.assertEqual(by_name["Bob"][0]["credit"], "none")                 # proof before declaration
        self.assertEqual(by_name["Cy"][0]["credit"], "route")
        self.assertEqual([r["credit"] for r in by_name["Dee"]], ["none", "none"])
        self.assertIn("no live declaration", by_name["Dee"][0]["reason"])   # checked after the lapse
        self.assertIn("same route: distance 0", by_name["Dee"][1]["reason"])
        self.assertEqual(by_name["Bob"][1]["credit"], "writeup")
        self.assertEqual(st["routes"], [by_name["Ada"][0]["entry"], by_name["Cy"][0]["entry"]])
        # the distances are the Jaccard distances of the published closures
        self.assertEqual(core.jaccard_ppm(mf.CLOSURES["cy"], mf.CLOSURES["ada"]), 727272)
        self.assertEqual(core.jaccard_ppm(mf.CLOSURES["dee"], mf.CLOSURES["ada"]), 0)
        self.assertEqual(core.jaccard_ppm([], []), 0)

    def test_committee_rejection_and_party(self):
        st = fixture_registry().quest_state("evt")
        self.assertEqual(st["declarers"][0]["name"], "Ada and Bob")
        self.assertTrue(st["declarers"][0]["party"])
        self.assertEqual(st["results"][0]["reason"], "rejected by a committee")
        self.assertFalse(st["closed"])

    def test_non_member_cannot_use_a_party(self):
        b = chain()
        p = b.post(mf.day(1), {"type": "party", "by": b.key("ada"), "name": "Solo",
                               "members": [{"key": b.key("ada"), "roles": ["software"]}]}, "ada")
        with self.assertRaises(AssertionError) as cm:
            b.post(mf.day(2), {"type": "declaration", "by": b.key("bob"), "quest": "q", "party": p}, "bob")
        self.assertIn("not a member", str(cm.exception))


class VerifyTest(unittest.TestCase):
    def test_offline_verify_of_the_fixture(self):
        out = Path(tempfile.mkdtemp())
        code, report = cli("verify", FIXTURE / "registry.jsonl", "--closures", FIXTURE / "closures")
        self.assertEqual((code, report["ok"], report["entries"], report["closures_checked"]), (0, True, 27, True))
        reg = fixture_registry()
        expected = json.loads((FIXTURE / "expected.json").read_text(encoding="utf-8"))
        self.assertEqual(json.loads(json.dumps(reg.credits())), expected["credits"])
        self.assertEqual(json.loads(json.dumps(reg.quest_state("ivt"))), expected["ivt"])
        self.assertEqual(json.loads(json.dumps(reg.quest_state("evt"))), expected["evt"])
        # the fixture rebuilds byte for byte (fixed times, deterministic signatures)
        mf.write(out)
        self.assertEqual((out / "registry.jsonl").read_text(encoding="utf-8"), fixture_text())

    def _problems(self, lines, closures=None):
        return core.verify_text("".join(line + "\n" for line in lines), closures)[1]

    def test_tampered_record_is_detected(self):
        lines = fixture_text().splitlines()
        i = 5  # ada's declaration on ivt
        e = json.loads(lines[i])
        self.assertEqual(e["rec"]["type"], "declaration")

        changed = copy.deepcopy(e)
        changed["rec"]["quest"] = "evt"
        bad = lines[:i] + [core.canonical(changed).decode()] + lines[i + 1:]
        self.assertTrue(any(p.startswith(f"line {i}: hash") for p in self._problems(bad)))

        changed["hash"] = core.entry_hash(changed)        # recompute the hash: the signatures break
        bad = lines[:i] + [core.canonical(changed).decode()] + lines[i + 1:]
        ps = self._problems(bad)
        self.assertTrue(any(p.startswith(f"line {i}: sigs: bad signature") for p in ps), ps)

        core.sign_record(changed["rec"], mf.test_seed("mallory"))   # re-sign the record as someone else
        del changed["rec"]["sigs"][core.key_of(mf.test_seed("ada"))]
        changed["hash"] = core.entry_hash(changed)
        bad = lines[:i] + [core.canonical(changed).decode()] + lines[i + 1:]
        self.assertTrue(any("sigs:" in p for p in self._problems(bad)))

        re_signed = copy.deepcopy(e)                       # a back-dated time, re-hashed, signed by a fake registry
        re_signed["at"] = "2025-12-31T00:00:00Z"
        re_signed["hash"] = core.entry_hash(re_signed)
        re_signed["wsig"] = ed25519.sign(mf.test_seed("fake registry"),
                                         core.ENTRY_MSG + re_signed["hash"].encode()).hex()
        bad = lines[:i] + [core.canonical(re_signed).decode()] + lines[i + 1:]
        ps = self._problems(bad)
        self.assertTrue(any("wsig" in p for p in ps) and any("at: earlier" in p for p in ps), ps)

        self.assertTrue(any(p.startswith(f"line {i}: prev") for p in self._problems(lines[:i] + lines[i + 1:])))
        self.assertTrue(any("seq" in p for p in self._problems(lines[:i] + [lines[i + 1], lines[i]])))

    def test_wrong_closure_is_detected(self):
        closures = server.load_closures(FIXTURE / "closures")
        cy = core.closure_hash(mf.CLOSURES["cy"])
        closures[cy] = mf.CLOSURES["ada"]
        ps = self._problems(fixture_text().splitlines(), closures)
        self.assertTrue(any("does not hash" in p for p in ps), ps)


class ServerTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.log = self.dir / "reg.jsonl"
        self.seed = mf.test_seed("local registry")
        server.init_registry(self.log, self.seed, "local test", "2026-11-23T00:00:00Z")
        self.now = [core.parse_time("2026-11-23T00:00:00Z")]
        self.svc = server.Service(self.log, self.seed, clock=lambda: self.now[0], per_key=(5, 0.0))
        self.srv = server.make_server(self.svc, "127.0.0.1", 0)
        self.url = f"http://127.0.0.1:{self.srv.server_port}{server.API}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()

    def post(self, rec, raw=None):
        data = raw if raw is not None else json.dumps(rec).encode()
        req = urllib.request.Request(self.url + "/records", data=data, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read())

    def get(self, path):
        with urllib.request.urlopen(self.url + path) as r:
            return r.read().decode()

    def signed(self, who, rec):
        rec["by"] = core.key_of(mf.test_seed(who))
        return core.sign_record(rec, mf.test_seed(who))

    def test_runs_locally(self):
        info = json.loads(self.get("/info"))
        self.assertEqual(info["key"], core.key_of(self.seed))
        self.assertEqual(self.post(self.signed("ada", {"type": "player", "name": "Ada"}))[0], 201)
        status, entry = self.post(self.signed("ada", {"type": "declaration", "quest": "ivt"}))
        self.assertEqual(status, 201)
        self.assertEqual(entry["at"], "2026-11-23T00:00:00Z")   # the registry's time, not the client's
        self.now[0] += 3600
        head = core.sha256("demo head")
        self.assertEqual(self.post(self.signed("ada", {"type": "attempt", "quest": "ivt", "head": head}))[0], 201)
        status, entry = self.post(self.signed("ada", {
            "type": "result", "quest": "ivt", "kind": "proof", "category": "human", "proof": core.sha256("p"),
            "demo": core.sha256("d"), "head": head, "closure": core.closure_hash(["A"]), "distances": {}}))
        self.assertEqual(status, 201, entry)
        st = json.loads(self.get("/quest?id=ivt"))
        self.assertTrue(st["closed"])
        self.assertEqual(st["declarers"][0]["name"], "Ada")
        self.assertEqual(st["declarers"][0]["last_attempt"], "2026-11-23T01:00:00Z")
        lines = self.get("/entries?from=0").splitlines()
        self.assertEqual(len(lines), 5)
        # the file on disk verifies offline and equals what the server serves
        self.assertEqual(cli("verify", self.log)[0], 0)
        self.assertEqual(self.log.read_text(encoding="utf-8").splitlines(), lines)

    def test_refusals(self):
        status, body = self.post(self.signed("ada", {"type": "player", "name": "a@b"}))
        self.assertEqual(status, 400)
        bad = self.signed("ada", {"type": "declaration", "quest": "ivt"})
        bad["quest"] = "evt"                                      # signature no longer matches
        self.assertEqual(self.post(bad)[0], 400)
        self.assertEqual(self.post(None, raw=b"x" * 5000)[0], 413)
        self.assertEqual(self.post(None, raw=b"{not json")[0], 400)
        for i in range(4):                                        # 5 records per key, then 429
            self.assertEqual(self.post(self.signed("bob", {"type": "declaration", "quest": f"q{i}"}))[0], 201)
        self.assertEqual(self.post(self.signed("bob", {"type": "declaration", "quest": "q9"}))[0], 201)
        self.assertEqual(self.post(self.signed("bob", {"type": "declaration", "quest": "qa"}))[0], 429)
        self.assertEqual(cli("verify", self.log)[0], 0)


if __name__ == "__main__":
    unittest.main()

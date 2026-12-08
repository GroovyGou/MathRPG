"""Tests of the check provider. Unit tests run anywhere; live tests need a running provider:

    set MATHRPG_PLAY_URL=http://127.0.0.1:8801     (Windows; the provider runs in WSL, see server/deploy.py)
    py -3 -I -B server/test_server.py
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check  # noqa: E402
import play  # noqa: E402

TRAINING = HERE / "fixtures" / "training"
NAMES = ["MathRPG.Training.add_comm'", "MathRPG.Training.le_two_mul", "MathRPG.Training.sq_nonneg'",
         "MathRPG.Training.mean_between"]
URL = os.environ.get("MATHRPG_PLAY_URL")


def data_dir() -> Path:
    d = Path(tempfile.mkdtemp())
    (d / "sources").mkdir()
    src = d / "sources" / "training" / "MathRPG"
    src.mkdir(parents=True)
    (src / "Training.lean").write_bytes((TRAINING / "MathRPG" / "Training.lean").read_bytes().replace(b"\r\n", b"\n"))
    (d / "worlds.json").write_text(json.dumps({"training": {"environment": "mathlib", "source": "sources/training",
                                                            "names": NAMES}}), encoding="utf-8")
    return d


class Rebuild(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.quests = check.load_worlds(data_dir())

    def q(self, short="add_comm'"):
        return self.quests[f"training/MathRPG.Training.{short}"]

    def test_all_training_quests_found(self):
        self.assertEqual(sorted(k.split("/")[1] for k in self.quests), sorted(NAMES))

    def test_rebuild_is_byte_exact(self):
        q = self.q()
        body, facts = check.rebuild(q, "sorry")
        self.assertEqual(body, q.source + f"#print axioms _root_.{q.name}\n")      # same proof: same file plus the line
        self.assertTrue(facts["statement_ok"])
        self.assertEqual(facts["axioms_line"], q.source.count("\n") + 1)

    def test_rebuild_replaces_only_the_proof(self):
        q = self.q()
        body, _ = check.rebuild(q, "by\n  omega")
        self.assertIn("theorem add_comm' (a b : ℕ) : a + b = b + a := by\n  omega\n", body)
        self.assertEqual(body.count("sorry"), q.source.count("sorry") - 1)

    def test_changed_statement_is_refused(self):
        q = self.q()
        bad = check.Quest(q.world, q.name, q.environment, q.file,
                          q.source.replace("a + b = b + a", "a + b = a + b"), q.card)
        with self.assertRaises(check.Refused) as cm:
            check.rebuild(bad, "rfl")
        self.assertEqual(cm.exception.code, "statement_changed")

    def test_forbidden_constructs(self):
        for proof in ("by\n  set_option debug.skipKernelTC true in\n  omega", "by skipKernelTC"):
            with self.assertRaises(check.Refused) as cm:
                check.rebuild(self.q(), proof)
            self.assertEqual(cm.exception.code, "forbidden")
        check.rebuild(self.q(), "by\n  -- skipKernelTC in a comment is harmless\n  omega")

    def test_too_large(self):
        with self.assertRaises(check.Refused) as cm:
            check.rebuild(self.q(), "x" * (check.MAX_PROOF_BYTES + 1))
        self.assertEqual(cm.exception.code, "too_large")

    def test_crlf_proof_is_normalised(self):
        body, _ = check.rebuild(self.q(), "by\r\n  omega")
        self.assertNotIn("\r", body)


class Hardening(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.quests = check.load_worlds(data_dir())

    def q(self):
        return self.quests["training/MathRPG.Training.add_comm'"]

    def test_proofs_that_run_code_or_leave_the_declaration_are_refused(self):
        for proof in ("by\n  trivial\n\n#eval IO.println 1", "by\n  run_tac pure ()", "by_elab pure default",
                      "by\n  trivial\nend MathRPG.Training", "by\n  trivial\n\ntheorem x : True := trivial",
                      "by\n  native_decide", "by\n  trivial\nnamespace Z"):
            with self.subTest(proof=proof), self.assertRaises(check.Refused) as r:
                check.rebuild(self.q(), proof)
            self.assertEqual(r.exception.code, "forbidden")
        body, _ = check.rebuild(self.q(), 'by\n  -- #eval in a comment\n  have h : "#eval" = "#eval" := rfl\n  omega')
        self.assertTrue(body.endswith("#print axioms _root_.MathRPG.Training.add_comm'\n"))

    def test_axioms_of_another_name_do_not_count(self):
        facts = {"axioms_line": 9, "statement_ok": True, "target": "A.t"}
        msg = {"line": 9, "column": 0, "end_line": 9, "end_column": 1, "severity": "information"}
        _, v = check.verdict([{**msg, "text": "'B.A.t' does not depend on any axioms"}], facts)
        self.assertFalse(v["accepted"])
        _, v = check.verdict([{**msg, "text": "'A.t' does not depend on any axioms"}], facts)
        self.assertTrue(v["accepted"])

    def test_only_local_same_site_json_requests(self):
        ok = {"Host": "127.0.0.1:8801", "Content-Type": "application/json"}
        self.assertIsNone(play.local_refusal(ok, "POST"))
        self.assertIsNone(play.local_refusal({**ok, "Origin": "http://localhost:8799"}, "POST"))
        self.assertIsNone(play.local_refusal({"Host": "localhost:8801"}, "GET"))
        self.assertIsNotNone(play.local_refusal({**ok, "Host": "evil.example:8801"}, "POST"))
        self.assertIsNotNone(play.local_refusal({**ok, "Origin": "https://evil.example"}, "POST"))
        self.assertIsNotNone(play.local_refusal({**ok, "Origin": "null"}, "POST"))
        self.assertIsNotNone(play.local_refusal({**ok, "Sec-Fetch-Site": "cross-site"}, "POST"))
        self.assertIsNotNone(play.local_refusal({**ok, "Content-Type": "text/plain"}, "POST"))
        self.assertIsNotNone(play.local_refusal({}, "GET"))

    def test_bad_content_length(self):
        for value in ("-1", "x"):
            with self.subTest(value=value), self.assertRaises(check.Refused):
                play.content_length({"Content-Length": value})
        self.assertEqual(play.content_length({}), 0)


class Verdict(unittest.TestCase):
    facts = {"axioms_line": 9, "statement_ok": True}

    def msg(self, line, sev, text):
        return {"line": line, "column": 0, "end_line": line, "end_column": 1, "severity": sev, "text": text}

    def test_accepted(self):
        shown, v = check.verdict([self.msg(9, "information", "'X' depends on axioms: [propext, Quot.sound]")],
                                 self.facts)
        self.assertEqual(shown, [])
        self.assertTrue(v["accepted"])
        self.assertEqual(v["axioms"], ["Quot.sound", "propext"])

    def test_name_with_apostrophe(self):
        _, v = check.verdict([self.msg(9, "information", "'MathRPG.Training.add_comm'' does not depend on any axioms")],
                             self.facts)
        self.assertTrue(v["axioms_known"] and v["accepted"])
        _, v = check.verdict([self.msg(9, "information", "'f'' depends on axioms: [propext]")], self.facts)
        self.assertEqual(v["axioms"], ["propext"])

    def test_no_axioms(self):
        _, v = check.verdict([self.msg(9, "information", "'X' does not depend on any axioms")], self.facts)
        self.assertTrue(v["accepted"] and v["axioms_known"])

    def test_apostrophe_in_axioms_name(self):
        name = "MathRPG.Training.add_comm'"
        cases = [(name, "does not depend on any axioms", [], True),
                 (name, "depends on axioms: [sorryAx]", ["sorryAx"], False),
                 ("MathRPG.Training.«quoted' name»", "depends on axioms: [sorryAx]", ["sorryAx"], False)]
        for target, suffix, axioms, accepted in cases:
            with self.subTest(target=target, suffix=suffix):
                facts = {**self.facts, "target": target}
                msg = self.msg(9, "information", f"'{target}' {suffix}")
                shown, v = check.verdict([msg], facts)
                self.assertEqual(shown, [])
                self.assertTrue(v["axioms_known"])
                self.assertEqual(v["axioms"], axioms)
                self.assertEqual(v["accepted"], accepted)

    def test_sorry(self):
        _, v = check.verdict([self.msg(3, "warning", "declaration uses 'sorry'"),
                              self.msg(9, "information", "'X' depends on axioms: [sorryAx]")], self.facts)
        self.assertTrue(v["sorry"])
        self.assertFalse(v["accepted"])

    def test_extra_axiom(self):
        _, v = check.verdict([self.msg(9, "information", "'X' depends on axioms: [propext, MathRPG.cheat]")],
                             self.facts)
        self.assertFalse(v["standard_axioms"] or v["accepted"])

    def test_missing_axioms_answer_fails_closed(self):
        _, v = check.verdict([], self.facts)
        self.assertFalse(v["axioms_known"] or v["accepted"])

    def test_error_elsewhere(self):
        _, v = check.verdict([self.msg(4, "error", "unsolved goals"),
                              self.msg(9, "information", "'X' does not depend on any axioms")], self.facts)
        self.assertFalse(v["compiles"] or v["accepted"])


HEALTHY = {"user": "mathrpg-check", "network_blocked": True, "cgroup": True, "windows_closed": True,
           "environments": {"mathlib": {"available": True}}}


class Queue(unittest.TestCase):
    """The provider with a fake runner: order, cancellation, time limit."""

    def test_order_and_states(self):
        seen = []

        def runner(payload, timeout=330):
            if payload.get("health"):
                return 0, {"user": "mathrpg-check", "network_blocked": True, "cgroup": True, "windows_closed": True,
                           "environments": {"mathlib": {"available": True}}}
            seen.append(payload["source"].count("omega"))
            time.sleep(0.05)
            line = payload["source"].count("\n")
            return 0, {"messages": [{"line": line, "column": 0, "end_line": line, "end_column": 1,
                                     "severity": "information", "text": f"'{NAMES[0]}' does not depend on any axioms"}],
                       "goal": "```lean\n⊢ True\n```", "finished": True, "lean_died": False, "seconds": 0.1}
        p = play.Provider(data_dir(), Path(tempfile.mkdtemp()), runner)
        key = "training/MathRPG.Training.add_comm'"
        jobs = [p.submit({"quest": key, "proof": "by\n" + "  omega\n" * (i + 1)})["job"] for i in range(3)]
        cancelled = p.submit({"quest": key, "proof": "by omega"})["job"]
        self.assertTrue(p.cancel(cancelled))
        for _ in range(100):
            if all(p.job(j)["state"] == "done" for j in jobs):
                break
            time.sleep(0.05)
        self.assertEqual(seen, [1, 2, 3])
        self.assertEqual(p.job(cancelled)["state"], "cancelled")
        j = p.job(jobs[0])
        self.assertTrue(j["verdict"]["accepted"])
        self.assertEqual(j["goal"], "⊢ True")

    def test_time_limit_and_missing_isolation(self):
        def runner(payload, timeout=330):
            if payload.get("health"):
                return 0, {"user": "mathrpg-check", "network_blocked": True, "cgroup": True, "windows_closed": True,
                           "environments": {"mathlib": {"available": True}}}
            return 124, {}
        p = play.Provider(data_dir(), Path(tempfile.mkdtemp()), runner)
        jid = p.submit({"quest": "training/MathRPG.Training.add_comm'", "proof": "by omega"})["job"]
        for _ in range(100):
            if p.job(jid)["state"] != "queued" and p.job(jid)["state"] != "running":
                break
            time.sleep(0.02)
        self.assertEqual((p.job(jid)["state"], p.job(jid)["limit"]), ("failed", "time"))

        def closed(payload, timeout=330):
            return 0, {"error": "isolation_missing"} if not payload.get("health") else \
                {"user": "mathrpg-check", "network_blocked": False, "cgroup": True, "environments": {}}
        p2 = play.Provider(data_dir(), Path(tempfile.mkdtemp()), closed)
        with self.assertRaises(check.Refused) as cm:
            p2.submit({"quest": "training/MathRPG.Training.add_comm'", "proof": "by omega"})
        self.assertEqual(cm.exception.code, "environment_missing")

    def test_witness(self):
        p = play.Provider(data_dir(), Path(tempfile.mkdtemp()), lambda payload, timeout=0: (0, {}))
        rec = p.witness({"head": "sha256:" + "a" * 64})
        self.assertRegex(rec["at"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        with self.assertRaises(check.Refused):
            p.witness({"head": "nope"})

    def test_worker_survives_a_runner_crash(self):
        calls = []

        def runner(payload, timeout=330):
            if payload.get("health"):
                return 0, HEALTHY
            calls.append(1)
            if len(calls) == 1:
                raise OSError("disk full")
            line = payload["source"].count("\n")
            return 0, {"messages": [{"line": line, "column": 0, "end_line": line, "end_column": 1,
                                     "severity": "information", "text": f"'{NAMES[0]}' does not depend on any axioms"}],
                       "goal": None, "finished": True, "lean_died": False, "seconds": 0.1}
        p = play.Provider(data_dir(), Path(tempfile.mkdtemp()), runner)
        key = "training/MathRPG.Training.add_comm'"
        first = p.submit({"quest": key, "proof": "by omega"})["job"]
        second = p.submit({"quest": key, "proof": "by omega"})["job"]
        for _ in range(100):
            if p.job(second)["state"] == "done":
                break
            time.sleep(0.02)
        self.assertEqual((p.job(first)["state"], p.job(first)["error"]), ("failed", "runner_failed"))
        self.assertIn("disk full", p.job(first)["detail"])
        self.assertEqual(p.job(second)["state"], "done")
        self.assertIsNone(p.current)

    def test_bad_health_is_checked_again(self):
        ready = []

        def runner(payload, timeout=330):
            if not ready:
                return 0, {"error": "isolation_missing"}
            return 0, HEALTHY
        old = play.HEALTH_SECONDS
        play.HEALTH_SECONDS = 0
        try:
            p = play.Provider(data_dir(), Path(tempfile.mkdtemp()), runner)
            self.assertFalse(p.available("mathlib"))
            ready.append(True)
            time.sleep(0.01)
            self.assertTrue(p.available("mathlib"))
        finally:
            play.HEALTH_SECONDS = old

    def test_good_health_is_not_rechecked_on_every_request(self):
        count = []

        def runner(payload, timeout=330):
            count.append(1)
            return 0, HEALTHY
        old = play.HEALTH_SECONDS
        play.HEALTH_SECONDS = 0
        try:
            p = play.Provider(data_dir(), Path(tempfile.mkdtemp()), runner)
            for _ in range(5):
                self.assertTrue(p.available("mathlib"))
                time.sleep(0.005)
            self.assertEqual(len(count), 1)
        finally:
            play.HEALTH_SECONDS = old

    def test_unexpected_error_answers_json(self):
        import threading
        from http.server import ThreadingHTTPServer
        p = play.Provider(data_dir(), Path(tempfile.mkdtemp()), lambda payload, timeout=0: (0, HEALTHY))

        def broken(fresh=False):
            raise RuntimeError("boom")
        p.health = broken
        server = ThreadingHTTPServer(("127.0.0.1", 0), play.make_handler(p))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            req = urllib.request.Request(f"http://127.0.0.1:{server.server_address[1]}/api/health")
            with self.assertRaises(urllib.error.HTTPError) as cm:
                urllib.request.urlopen(req, timeout=10)
            self.assertEqual(cm.exception.code, 500)
            body = json.loads(cm.exception.read())
            self.assertEqual(body["error"], "internal")
            self.assertNotIn("boom", body["detail"])
        finally:
            server.shutdown()
            server.server_close()


def api(method, path, body=None):
    req = urllib.request.Request(URL + path, method=method, data=None if body is None else json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    for attempt in range(5):         # WSL's localhost forwarding drops a connection now and then (seen 23.11)
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())
        except urllib.error.URLError:
            if attempt == 4 or method != "GET":
                raise
            time.sleep(2)


def run_check(quest, proof, cursor=None, limit=330):
    status, sub = api("POST", "/api/check", {"quest": quest, "proof": proof, "cursor": cursor})
    if status != 202:
        return status, sub
    end = time.time() + limit
    while time.time() < end:
        _, j = api("GET", f"/api/job/{sub['job']}")
        if j["state"] not in ("queued", "running"):
            return 200, j
        time.sleep(1)
    raise AssertionError("job did not finish")


@unittest.skipUnless(URL, "set MATHRPG_PLAY_URL to a running provider")
class Live(unittest.TestCase):
    Q = "training/MathRPG.Training.mean_between"

    def test_health(self):
        _, h = api("GET", "/api/health")
        self.assertEqual(h["isolation"], {"user": True, "network_blocked": True, "cgroup": True, "windows_closed": True})

    def test_accepted_with_goal(self):
        _, q = api("GET", f"/api/quest/{self.Q}")
        line = q["source"].split("\n").index(next(l for l in q["source"].split("\n") if "mean_between" in l)) + 1
        _, j = run_check(self.Q, "by\n  constructor <;> linarith", cursor={"line": line + 1, "column": 2})
        self.assertEqual(j["state"], "done", j)
        self.assertTrue(j["verdict"]["accepted"], j)
        self.assertIn("a < (a + b) / 2", j["goal"] or "")

    def test_sorry_rejected(self):
        _, j = run_check(self.Q, "sorry")
        self.assertTrue(j["verdict"]["sorry"])
        self.assertFalse(j["verdict"]["accepted"])

    def test_extra_axiom_rejected(self):
        _, j = run_check(self.Q, "by\n  exact cheat a b h\naxiom cheat (a b : ℝ) (h : a < b) : a < (a + b) / 2 ∧ (a + b) / 2 < b")
        self.assertFalse(j["verdict"]["accepted"])

    def test_no_network_no_home(self):
        proof = ("by\n  constructor <;> linarith\n"
                 "#eval show IO Unit from do\n"
                 "  let r ← IO.Process.output {cmd := \"python3\", args := #[\"-c\", "
                 "\"import socket; socket.create_connection(('github.com', 443), timeout=5); print('NET-OPEN')\"]}\n"
                 "  IO.println (r.stdout ++ r.stderr)\n"
                 "#eval show IO Unit from do\n"
                 "  let r ← (IO.FS.readFile \"/home/agent/.bashrc\").toBaseIO\n"
                 "  IO.println (match r with | .ok _ => \"HOME-READ\" | .error e => s!\"home: {e}\")\n")
        _, j = run_check(self.Q, proof)
        texts = " ".join(m["text"] for m in j["messages"])
        self.assertNotIn("NET-OPEN", texts)
        self.assertNotIn("HOME-READ", texts)
        self.assertRegex(texts, r"(?i)(not permitted|unreachable|timed out|errno)")
        self.assertIn("home:", texts)

    def test_time_limit(self):
        _, j = run_check(self.Q, "by\n  constructor <;> linarith\n"
                                 "#eval show IO Unit from do\n  IO.sleep 400000", limit=400)
        self.assertEqual((j["state"], j["limit"]), ("failed", "time"))


if __name__ == "__main__":
    unittest.main(verbosity=1)

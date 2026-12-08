"""Tests of the check provider's aphorism-proof jobs (POST /api/aphorism-proof), with a fake runner: no Lean needed.

    py -3 -I -B -m unittest server.test_aphorism_proof
"""
from __future__ import annotations

import json
import re
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check
import play
from test_server import HEALTHY, data_dir

GAP = re.compile(r"^set_option maxHeartbeats (\d+) in example((?: \(hyp_\d+ : \([^()]*\)\))*) : \(([^()]*)\) "
                 r":= by (.*)$")
HYP = re.compile(r"\(hyp_\d+ : \(([^()]*)\)\)")
END = re.compile(r'^#print "aphorism-proof-end (\w+)"$')
RULES = {"A": [set()], "B": [set()], "C": [set()], "T": [{"A"}, {"B", "C"}]}
SPEC = {"id": "toy", "theorem": "T", "checkpoints": ["A", "B", "C", "T"], "closers": ["simp"], "budgets": [1000]}


def runner_for(rules, payloads=None, delay=0.0, code=0):
    def runner(payload, timeout=330):
        if payload.get("health"):
            return 0, HEALTHY
        if payloads is not None:
            payloads.append(payload)
        time.sleep(delay)
        if code:
            return code, {}
        msgs = []
        for n, line in enumerate(payload["source"].split("\n"), 1):
            m = GAP.match(line)
            if m and not any(r <= frozenset(HYP.findall(m.group(2))) for r in rules.get(m.group(3), [])):
                msgs.append({"line": n, "column": 0, "end_line": n, "end_column": 1, "severity": "error",
                             "text": "unsolved goals"})
            e = END.match(line)
            if e:
                msgs.append({"line": n, "column": 0, "end_line": n, "end_column": 1, "severity": "information",
                             "text": f"aphorism-proof-end {e.group(1)}"})
        return 0, {"messages": msgs, "goal": None, "finished": True, "lean_died": False, "seconds": 0.1}
    return runner


def wait(p, jid, states=("queued", "running")):
    for _ in range(200):
        j = p.job(jid)
        if j["state"] not in states:
            return j
        time.sleep(0.02)
    raise AssertionError("job did not finish")


class Jobs(unittest.TestCase):
    def provider(self, runner):
        return play.Provider(data_dir(), Path(tempfile.mkdtemp()), runner)

    def test_job_runs_the_merge_in_the_sandbox_runner(self):
        payloads = []
        p = self.provider(runner_for(RULES, payloads))
        jid = p.submit_aphorism({"spec": SPEC})["job"]
        j = wait(p, jid)
        self.assertEqual(j["state"], "done", j)
        self.assertEqual(j["kind"], "aphorism-proof")
        self.assertEqual(j["result"]["summary"][0]["spread"], [2, 3])
        self.assertEqual(j["runs"], len(payloads))
        self.assertTrue(all(pl["env"] == "mathlib" and pl["cursor"] is None for pl in payloads))
        self.assertTrue(all(pl["source"].startswith("import Mathlib\n") for pl in payloads))
        self.assertNotIn("source", j["result"]["runs"][0])
        self.assertFalse(any(k.startswith("_") for k in j))

    def test_time_limit_of_a_run(self):
        p = self.provider(runner_for(RULES, code=124))
        j = wait(p, p.submit_aphorism({"spec": SPEC})["job"])
        self.assertEqual((j["state"], j["limit"], j["error"]), ("failed", "time", "incomplete"))

    def test_runner_error_fails_the_job(self):
        def runner(payload, timeout=330):
            return (0, HEALTHY) if payload.get("health") else (0, {"error": "isolation_missing"})
        p = self.provider(runner)
        j = wait(p, p.submit_aphorism({"spec": SPEC})["job"])
        self.assertEqual(j["state"], "failed")
        self.assertIn("isolation_missing", j["detail"])

    def test_cancel_while_running(self):
        p = self.provider(runner_for(RULES, delay=0.2))
        jid = p.submit_aphorism({"spec": SPEC})["job"]
        wait(p, jid, ("queued",))
        self.assertTrue(p.cancel(jid))
        self.assertEqual(wait(p, jid)["state"], "cancelled")

    def test_refusals(self):
        p = self.provider(runner_for(RULES))
        cases = [({"spec": {**SPEC, "checkpoints": ["A", "native_decide = x"]}}, 400, "forbidden"),
                 ({"spec": {**SPEC, "checkpoints": ["#check A"]}}, 400, "forbidden"),
                 ({"spec": {**SPEC, "checkpoints": ["A ∧ (by skipKernelTC)"]}}, 400, "forbidden"),
                 ({"spec": {**SPEC, "theorem": "T", "checkpoints": ["sorry"]}}, 400, "forbidden"),
                 ({"spec": {**SPEC, "checkpoints": ["A -- x"]}}, 400, "forbidden"),
                 ({"spec": {**SPEC, "checkpoints": ["(A"]}}, 400, "forbidden"),
                 ({"spec": {**SPEC, "budgets": [play.APHORISM_LIMITS["max_budget"] + 1]}}, 400, "bad_request"),
                 ({"spec": {**SPEC, "closers": ["simp", "aesop", "exact?", "omega"]}}, 400, "bad_request"),
                 ({"spec": {**SPEC, "closers": ["decide; sorry"]}}, 400, "bad_request"),
                 ({"spec": {**SPEC, "imports": ["Mathlib", "Other"]}}, 400, "bad_request"),
                 ({"spec": {**SPEC, "checkpoints": ["A"] * 13}}, 413, "too_large"),
                 ({"spec": SPEC, "environment": "../x"}, 400, "bad_request"),
                 ({"spec": "T"}, 400, "bad_request")]
        for body, status, code in cases:
            with self.subTest(body=body), self.assertRaises(check.Refused) as cm:
                p.submit_aphorism(body)
            self.assertEqual((cm.exception.status, cm.exception.code), (status, code))
        with self.assertRaises(check.Refused) as cm:
            p.submit_aphorism({"spec": SPEC, "environment": "other"})
        self.assertEqual(cm.exception.code, "environment_missing")

    def test_route_and_job_polling(self):
        p = self.provider(runner_for(RULES))
        server = ThreadingHTTPServer(("127.0.0.1", 0), play.make_handler(p))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{server.server_address[1]}"
        try:
            req = urllib.request.Request(base + "/api/aphorism-proof", method="POST", data=json.dumps({"spec": SPEC}).encode(),
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=10) as r:
                self.assertEqual(r.status, 202)
                jid = json.loads(r.read())["job"]
            for _ in range(200):
                with urllib.request.urlopen(base + f"/api/job/{jid}", timeout=10) as r:
                    j = json.loads(r.read())
                if j["state"] == "done":
                    break
                time.sleep(0.02)
            self.assertEqual(j["api"], check.API)
            self.assertEqual(j["result"]["summary"][0]["k_by_order"], {"left-to-right": 3, "right-to-left": 2})
            bad = urllib.request.Request(base + "/api/aphorism-proof", method="POST",
                                         data=json.dumps({"spec": {**SPEC, "checkpoints": ["#eval 1"]}}).encode(),
                                         headers={"Content-Type": "application/json"})
            with self.assertRaises(urllib.error.HTTPError) as cm:
                urllib.request.urlopen(bad, timeout=10)
            self.assertEqual(cm.exception.code, 400)
            self.assertEqual(json.loads(cm.exception.read())["error"], "forbidden")
            cm.exception.close()
            cross = urllib.request.Request(base + "/api/aphorism-proof", method="POST", data=b"",
                                           headers={"Content-Type": "application/json", "Origin": "https://evil.example"})
            with self.assertRaises(urllib.error.HTTPError) as cm:
                urllib.request.urlopen(cross, timeout=10)
            self.assertEqual(cm.exception.code, 403)
            cm.exception.close()
        finally:
            server.shutdown()
            server.server_close()

    def test_check_jobs_still_work_beside_aphorism_jobs(self):
        def runner(payload, timeout=330):
            if payload.get("health") or "aphorism-proof-end" in payload.get("source", ""):
                return runner_for(RULES)(payload, timeout)
            line = payload["source"].count("\n")
            return 0, {"messages": [{"line": line, "column": 0, "end_line": line, "end_column": 1,
                                     "severity": "information",
                                     "text": "'MathRPG.Training.add_comm'' does not depend on any axioms"}],
                       "goal": None, "finished": True, "lean_died": False, "seconds": 0.1}
        p = self.provider(runner)
        a = p.submit_aphorism({"spec": SPEC})["job"]
        c = p.submit({"quest": "training/MathRPG.Training.add_comm'", "proof": "by omega"})["job"]
        self.assertEqual(wait(p, a)["state"], "done")
        self.assertTrue(wait(p, c)["verdict"]["accepted"])


if __name__ == "__main__":
    unittest.main(verbosity=1)

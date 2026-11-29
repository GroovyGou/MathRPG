"""Tests: the session's demo, the save, the write-up and the journal, with a fake Lean runner.

    python3 -I -B server/test_save.py

The PDF test runs pdflatex when it is installed (TeX Live in the sandbox) and is skipped otherwise.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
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
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import save  # noqa: E402
import test_server  # noqa: E402

contrib, demo_mod = save.contrib, save.demo_mod
QUEST = "training/MathRPG.Training.add_comm'"
NOTES = r"Swap the summands: by induction on $b$, $a + (b+1) = (a+b)+1$. \emph{Commutativity} is \texttt{omega}'s job."


def runner(payload, timeout=330):
    """A pretend Lean: `sorry` gives sorryAx, `simp` an error, anything else is accepted; the goal at the cursor is
    answered when one was asked for."""
    if payload.get("health"):
        return 0, {"user": "mathrpg-check", "network_blocked": True, "cgroup": True, "windows_closed": True,
                   "environments": {"mathlib": {"toolchain": "leanprover--lean4---v4.15.0", "available": True}}}
    line = payload["source"].count("\n")
    target = payload["source"].rstrip("\n").rsplit("_root_.", 1)[1]
    proof = payload["source"].split("b + a := ", 1)[1].split("\n\n", 1)[0]
    msgs = [{"line": line, "column": 0, "end_line": line, "end_column": 1, "severity": "information",
             "text": f"'{target}' depends on axioms: " + ("[sorryAx]" if "sorry" in proof else "[propext]")}]
    if "simp" in proof:
        msgs.append({"line": 16, "column": 2, "end_line": 16, "end_column": 6, "severity": "error",
                     "text": "simp made no progress"})
    goal = "```lean\na b : ℕ\n⊢ a + b = b + a\n```" if payload.get("cursor") else None
    return 0, {"messages": msgs, "goal": goal, "finished": True, "lean_died": False, "seconds": 0.1}


class Fixed(save.SavingProvider):
    """Server times and the session id fixed, so two runs of the same session give the same bytes."""
    def __init__(self, *a, **kw):
        self._n = 0
        super().__init__(*a, clock=lambda: "2026-11-23T13:00:00Z", **kw)

    def witness(self, body):
        super().witness(body)                       # the provider still keeps its own copy
        self._n += 1
        return {"head": body["head"], "at": f"2026-11-23T12:{self._n:02d}:00Z"}

    def new_session_id(self):
        return "fixture-session-0001"


def provider(play_data=None, tex_runner=save.run_pdflatex, cls=Fixed):
    return cls(test_server.data_dir(), Path(tempfile.mkdtemp()), runner,
               play_data=play_data or Path(tempfile.mkdtemp()) / "play-data", tex_runner=tex_runner)


def wait(p, jid):
    for _ in range(200):
        if p.job(jid)["state"] not in ("queued", "running"):
            return p.job(jid)
        time.sleep(0.02)
    raise AssertionError("job did not finish")


def session(p, player=None):
    """A fixture session: a sorry check, a wrong try, then the accepted proof with a goal."""
    extra = {} if player is None else {"player": player}
    for proof, cursor in (("sorry", None), ("by\n  simp", None), ("by\n  omega", {"line": 15, "column": 2})):
        j = wait(p, p.submit({"quest": QUEST, "proof": proof, "cursor": cursor, **extra})["job"])
    return j


def no_tex(tex, pdf, epoch):
    return False, "TeX not used in this test"


class Demo(unittest.TestCase):
    def test_checks_are_recorded_as_edits_checks_and_witnesses(self):
        p = provider(tex_runner=no_tex)
        session(p)
        rec = p.sessions[("player", QUEST)].recorder
        types = [e["type"] for e in rec.events]
        self.assertEqual(types, ["check", "edit", "check", "edit", "check"])
        self.assertEqual(len(rec.witnesses), 3)
        self.assertFalse(rec.events[0]["verdict"]["accepted"])
        self.assertTrue(rec.events[4]["verdict"]["accepted"])
        self.assertEqual(rec.events[4]["goal"], contrib.sha256("a b : ℕ\n⊢ a + b = b + a"))
        self.assertIsNone(rec.events[0]["goal"])
        edit = rec.events[3]
        self.assertEqual(edit["diff"], [{"at": 15, "del": ["  simp\n"], "add": ["  omega\n"]}])
        self.assertFalse(rec.events[2]["verdict"]["compiles"])

    def test_players_have_their_own_sessions(self):
        p = provider(tex_runner=no_tex)
        session(p)
        session(p, "ada")
        self.assertEqual(sorted(p.sessions), [("ada", QUEST), ("player", QUEST)])
        self.assertEqual(p.sessions[("ada", QUEST)].recorder.header["who"], "ada")

    def test_saved_demo_replays_and_verifies_with_the_cli(self):
        p = provider(tex_runner=no_tex)
        session(p)
        out = p.save({"quest": QUEST, "category": "human"})
        path = p.play_data / "player" / out["demo"]
        r = subprocess.run([sys.executable, "-I", "-B", str(ROOT / "world" / "demo.py"), "verify", str(path)],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        report = json.loads(r.stdout)
        self.assertTrue(report["ok"])
        self.assertEqual(report["events"], 6)
        d = demo_mod.load(path)
        self.assertEqual(d["events"][-1]["type"], "end")
        self.assertEqual(d["witnesses"][-1]["head"], d["events"][-1]["hash"])
        final, _ = demo_mod.replay(d)
        self.assertEqual(final["MathRPG/Training.lean"].encode(),
                         (p.play_data / "player" / out["files"]["proof"]["path"]).read_bytes())
        text = path.read_text(encoding="utf-8")
        for word in ("keystroke", "duration", "client_time", "mouse"):
            self.assertNotIn(word, text)


class Save(unittest.TestCase):
    def test_refusals(self):
        p = provider(tex_runner=no_tex)
        with self.assertRaises(save.check.Refused) as cm:
            p.save({"quest": QUEST, "category": "human"})
        self.assertEqual(cm.exception.code, "not_accepted")
        wait(p, p.submit({"quest": QUEST, "proof": "sorry"})["job"])
        with self.assertRaises(save.check.Refused) as cm:
            p.save({"quest": QUEST, "category": "human"})
        self.assertEqual(cm.exception.code, "not_accepted")
        wait(p, p.submit({"quest": QUEST, "proof": "by omega"})["job"])
        for body, code in (({"quest": QUEST}, "bad_request"), ({"quest": QUEST, "category": "robot"}, "bad_request"),
                           ({"quest": QUEST, "category": "human", "player": "Ada Lovelace"}, "bad_request"),
                           ({"quest": "training/nope", "category": "human"}, "no_such_quest")):
            with self.assertRaises(save.check.Refused) as cm:
                p.save(body)
            self.assertEqual(cm.exception.code, code, body)
        p.save({"quest": QUEST, "category": "automated", "model": "example-model", "version": "0"})
        wait(p, p.submit({"quest": QUEST, "proof": "by omega"})["job"])
        with self.assertRaises(save.check.Refused) as cm:
            p.save({"quest": QUEST, "category": "human"})
        self.assertEqual(cm.exception.code, "already_saved")

    def test_files_log_and_category(self):
        p = provider(tex_runner=no_tex)
        session(p)
        out = p.save({"quest": QUEST, "category": "ai-assisted", "model": "example-model", "note": "hints"})
        folder = p.play_data / "player"
        self.assertTrue((p.play_data / ".gitignore").read_text(encoding="utf-8").strip().endswith("*"))
        for k in ("proof", "demo", "tex"):
            self.assertTrue((folder / out["files"][k]["path"]).is_file(), k)
        self.assertEqual(out["files"]["proof"]["path"], "proofs/training/MathRPG.Training.add_comm'.lean")
        self.assertIsNone(out["writeup_pdf"])
        log = contrib.load(folder / "log.jsonl")
        self.assertEqual(contrib.verify(log), [])
        (e,) = log
        self.assertEqual(e, out["log_entry"])
        self.assertEqual((e["category"], e["how"]), ("ai-assisted", {"mode": "ai-declared", "model": "example-model",
                                                                     "note": "hints"}))
        self.assertEqual(e["what"], [out["files"]["proof"]["hash"], out["files"]["demo"]["hash"]])
        self.assertEqual(e["kind"], "route")
        self.assertEqual(e["at"], "2026-11-23T13:00:00Z")
        r = subprocess.run([sys.executable, "-I", "-B", str(ROOT / "world" / "contrib.py"), "verify",
                            str(folder / "log.jsonl")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(json.loads(r.stdout)["categories"], {"human": 0, "ai-assisted": 1, "automated": 0})

    def test_save_appends_to_an_old_log(self):
        """A log written before the category field (the paper fixture) still verifies with a saved entry after it."""
        pd = Path(tempfile.mkdtemp()) / "play-data"
        (pd / "player").mkdir(parents=True)
        shutil.copyfile(ROOT / "world" / "fixtures" / "paper" / "log.jsonl", pd / "player" / "log.jsonl")
        old = contrib.load(pd / "player" / "log.jsonl")
        p = provider(pd, tex_runner=no_tex)
        session(p)
        p.save({"quest": QUEST, "category": "human"})
        log = contrib.load(pd / "player" / "log.jsonl")
        self.assertEqual(contrib.verify(log), [])
        self.assertEqual(log[:len(old)], old)
        self.assertEqual([contrib.category_of(e) for e in log][-1], "human")
        self.assertTrue(all("category" not in e for e in log[:len(old)]))

    def test_appendix_hashes_match_the_files(self):
        p = provider(tex_runner=no_tex)
        session(p)
        out = p.save({"quest": QUEST, "category": "human", "notes": NOTES})
        folder = p.play_data / "player"
        tex = (folder / out["writeup_tex"]).read_text(encoding="utf-8")
        found = dict(re.findall(r"\\textbf\{([^}]*):\}\\\\\{\\footnotesize\\texttt\{(.*?)\}\}\\par", tex))
        sha = lambda rel: contrib.sha256((folder / rel).read_bytes())  # noqa: E731
        self.assertEqual(found["Proof file hash"], sha(out["files"]["proof"]["path"]))
        self.assertEqual(found["Demo hash"], sha(out["demo"]))
        self.assertEqual(found["Log entry hash"], contrib.load(folder / "log.jsonl")[-1]["hash"])
        q = p.quests[QUEST]
        self.assertEqual(found["Statement hash"], "sha256:" + save.check.quests.sha256(q.card["statement_lean"]))
        self.assertEqual(found["Axioms"], "propext")
        self.assertEqual(found["Lean version"], "leanprover-{}-{}lean4-{}-{}-{}v4.15.0")   # no -- ligature in tt
        self.assertEqual(found["Pin"], "environment mathlib (this provider records no pin)")
        self.assertIn(save.MACHINE_CHECKED, tex)
        self.assertIn(r"\section{Notes by the author}" + "\n" + NOTES, tex)
        self.assertIn(r"\section{The Lean proof}", tex)
        self.assertIn(r"\mbox{}\ \ omega\par", tex)

    def test_writeup_tex_is_byte_stable(self):
        """Two separate runs of the same session write the same .tex bytes; the renderer is a pure function."""
        texts = []
        for _ in range(2):
            p = provider(tex_runner=no_tex)
            session(p)
            out = p.save({"quest": QUEST, "category": "human", "notes": NOTES})
            texts.append((p.play_data / "player" / out["writeup_tex"]).read_bytes())
        self.assertEqual(texts[0], texts[1])
        self.assertTrue(texts[0].endswith(b"\\end{document}\n"))
        rec = {"format": save.WRITEUP, "title": "T", "who": "ada", "at": "2026-11-23T13:00:00Z",
               "category": "human", "file": "F.lean", "statement_lean": "theorem t : 1 = 1",
               "declaration": "theorem t : 1 = 1 := rfl", "notes": "", "blueprint": None,
               "verification": {k: "v" for k in ("quest", "lean", "environment", "pin", "statement_hash",
                                                  "proof_path", "proof_hash", "demo_path", "demo_hash",
                                                  "log_entry_hash", "log_entry")} | {"axioms": []}}
        self.assertEqual(save.render_writeup(rec), save.render_writeup(json.loads(json.dumps(rec))))

    def test_blueprint_statement_is_used_when_the_card_has_it(self):
        p = provider(tex_runner=no_tex)
        p.quests[QUEST].card["blueprint"] = {"label": "thm:comm", "latex": r"For all $a, b \in \mathbb{N}$, $a+b=b+a$."}
        session(p)
        out = p.save({"quest": QUEST, "category": "human"})
        tex = (p.play_data / "player" / out["writeup_tex"]).read_text(encoding="utf-8")
        self.assertIn(r"For all $a, b \in \mathbb{N}$, $a+b=b+a$.", tex)
        self.assertIn("thm:comm", tex)


@unittest.skipUnless(shutil.which("pdflatex"), "pdflatex is not installed")
class Pdf(unittest.TestCase):
    def test_pdf_builds_and_is_repeatable(self):
        pdfs = []
        for _ in range(2):
            p = provider()
            session(p)
            out = p.save({"quest": QUEST, "category": "human", "notes": NOTES})
            self.assertEqual(out["writeup_pdf"], "training/MathRPG.Training.add_comm'.pdf", out.get("writeup_error"))
            data = (p.play_data / "player" / out["writeup_pdf"]).read_bytes()
            self.assertTrue(data.startswith(b"%PDF-"))
            self.assertEqual(out["files"]["pdf"]["hash"], contrib.sha256(data))
            pdfs.append(data)
        self.assertEqual(pdfs[0], pdfs[1])

    def test_no_shell_escape_and_no_reading_outside(self):
        p = provider()
        session(p)
        out = p.save({"quest": QUEST, "category": "human",
                      "notes": r"\immediate\write18{touch /tmp/mathrpg-pwned}\input{/etc/hostname}"})
        self.assertIsNone(out["writeup_pdf"])            # \input of an absolute path is refused (openin_any=p)
        self.assertFalse(Path("/tmp/mathrpg-pwned").exists())


class Journal(unittest.TestCase):
    def test_journal_lists_and_verifies(self):
        p = provider(tex_runner=no_tex)
        self.assertEqual(p.journal("player")["proofs"], [])
        session(p)
        out = p.save({"quest": QUEST, "category": "human"})
        j = p.journal("player")
        self.assertTrue(j["log"]["ok"])
        (item,) = j["proofs"]
        self.assertEqual(item["quest"], QUEST)
        self.assertEqual(item["files"]["demo"]["path"], out["demo"])
        self.assertEqual(item["files"]["tex"]["hash"], out["files"]["tex"]["hash"])
        self.assertIsNone(item["files"]["pdf"])
        self.assertEqual(item["log_entry"]["category"], "human")
        self.assertEqual(item["verified"], {"log": True, "in_log": True, "demo": True})
        # a changed proof file is no longer the one on record
        f = p.play_data / "player" / item["files"]["proof"]["path"]
        f.write_text(f.read_text(encoding="utf-8") + "-- changed\n", encoding="utf-8")
        self.assertEqual(p.journal("player")["proofs"][0]["verified"]["in_log"], False)

    def test_http_routes(self):
        p = provider(tex_runner=no_tex)
        server = ThreadingHTTPServer(("127.0.0.1", 0), save.make_handler(p))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{server.server_address[1]}"

        def call(method, path, body=None):
            req = urllib.request.Request(url + path, method=method, headers={"Content-Type": "application/json"},
                                         data=None if body is None else json.dumps(body).encode())
            try:
                with urllib.request.urlopen(req, timeout=30) as r:
                    return r.status, r.read(), r.headers.get("Content-Type")
            except urllib.error.HTTPError as e:
                return e.code, e.read(), e.headers.get("Content-Type")
        try:
            status, body, _ = call("POST", "/api/save", {"quest": QUEST, "category": "human"})
            self.assertEqual((status, json.loads(body)["error"]), (409, "not_accepted"))
            session(p)
            status, body, _ = call("POST", "/api/save", {"quest": QUEST, "category": "human"})
            self.assertEqual(status, 200, body)
            saved = json.loads(body)
            self.assertEqual(saved["api"], "play-api-1")
            status, body, _ = call("GET", "/api/journal")
            self.assertEqual(json.loads(body)["proofs"][0]["quest"], QUEST)
            status, body, ctype = call("GET", "/api/journal/file/" + urllib.request.quote(saved["writeup_tex"]))
            self.assertEqual((status, ctype), (200, "text/x-tex; charset=utf-8"))
            self.assertEqual(contrib.sha256(body), saved["files"]["tex"]["hash"])
            status, _, _ = call("GET", "/api/journal/file/..%2F..%2Fetc%2Fpasswd")
            self.assertEqual(status, 404)
            status, body, _ = call("GET", "/api/health")     # play.py's routes still answer
            self.assertEqual(status, 200)
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main(verbosity=1)

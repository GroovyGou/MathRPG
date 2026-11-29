"""Tests: the upstream patch, the pull-request text and the four freshness outcomes, on a fixture git
repository made in a temporary folder (the FLT sources are not needed) and a fake Lean runner.

    python3 -I -B server/test_upstream.py
"""
from __future__ import annotations

import json
import os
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
sys.path.insert(0, str(HERE))
import upstream  # noqa: E402

check, quests, contrib = upstream.check, upstream.quests, upstream.contrib
NAME = "FLT.Toy.two_add_two"
QUEST = "flt/" + NAME
FILE = "FLT/Toy/Basic.lean"
REPO = "https://github.com/example/ToyFLT"
GUIDE = "https://github.com/example/ToyFLT/blob/main/CONTRIBUTING.md"
PROOF = "by\n  norm_num"
AUTHOR = {"author_name": "Ada Example", "author_email": "ada@example.org"}

BASIC = """import Mathlib

/-! A toy file in the shape of FLT: one open declaration with `sorry`. -/

namespace FLT.Toy

theorem one_add_one : 1 + 1 = 2 := by
  norm_num

theorem two_add_two : 2 + 2 = 4 := by
  sorry

theorem three_add_three : 3 + 3 = 6 := by
  norm_num

end FLT.Toy
"""
OTHER = "namespace FLT.Other\n\ntheorem x : True := trivial\n\nend FLT.Other\n"


def run(*args, cwd):
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(cwd), "GIT_CONFIG_NOSYSTEM": "1",
           "GIT_CONFIG_GLOBAL": os.devnull, "GIT_AUTHOR_NAME": "Fixture", "GIT_AUTHOR_EMAIL": "fixture@example.org",
           "GIT_COMMITTER_NAME": "Fixture", "GIT_COMMITTER_EMAIL": "fixture@example.org",
           "GIT_AUTHOR_DATE": "2026-11-01T00:00:00Z", "GIT_COMMITTER_DATE": "2026-11-01T00:00:00Z"}
    r = subprocess.run(["git", "-c", "init.defaultBranch=main", "-c", "gc.auto=0", *args], cwd=cwd, env=env,
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise AssertionError(f"git {args}: {r.stderr}")
    return r.stdout.strip()


def write(repo: Path, rel: str, text: str) -> None:
    (repo / rel).parent.mkdir(parents=True, exist_ok=True)
    (repo / rel).write_text(text, encoding="utf-8", newline="\n")


def commit(repo: Path, msg: str) -> str:
    run("add", "-A", cwd=repo)
    run("commit", "-q", "-m", msg, cwd=repo)
    return run("rev-parse", "HEAD", cwd=repo)


def fixture_mirror() -> tuple[Path, str, dict]:
    """A mirror with the pin on `main` and one branch per freshness outcome, each one commit after the pin."""
    repo = Path(tempfile.mkdtemp(prefix="toyflt-")) / "mirror"
    repo.mkdir()
    run("init", "-q", cwd=repo)
    write(repo, FILE, BASIC)
    write(repo, "FLT/Other.lean", OTHER)
    pin = commit(repo, "pin")
    branches = {
        "still_open": lambda: write(repo, "FLT/Other.lean", OTHER + "-- unrelated change\n"),
        "closed_upstream": lambda: write(repo, FILE, BASIC.replace("  sorry", "  rfl")),
        "moved": lambda: (os.replace(repo / FILE, repo / "FLT/Toy/Arith.lean"),),
        "patch_does_not_apply": lambda: write(repo, FILE, BASIC.replace("theorem three_add_three : 3 + 3 = 6",
                                                                        "theorem three_add_three : 3 + 3 = 3 * 2")),
        "statement_changed": lambda: write(repo, FILE, BASIC.replace("2 + 2 = 4", "2 + 2 = 2 * 2")),
        "removed": lambda: write(repo, FILE, BASIC.replace("theorem two_add_two : 2 + 2 = 4 := by\n  sorry\n\n", "")),
    }
    for b, change in branches.items():
        run("checkout", "-q", "-b", b, pin, cwd=repo)
        change()
        commit(repo, b)
    run("checkout", "-q", "main", cwd=repo)
    return repo, pin, branches


def data_dir(mirror: Path, pin: str, ref: str = "HEAD") -> Path:
    d = Path(tempfile.mkdtemp())
    src = d / "sources" / "flt"
    write(src, FILE, BASIC)                     # the provider's source: the file at the pin
    found = quests.find_declaration(BASIC, NAME)
    card = {"name": NAME, "file": FILE, "statement_sha256": found["statement_sha256"],
            "unlocks": {"impact": 7, "waiting_quests": ["FLT.Toy.four_add_four"], "critical_path_position": 2,
                        "next_on_critical_path": []},
            "blueprint": {"label": "thm:two-add-two", "latex": r"$2+2=4$."},
            "project": {"repository": REPO, "commit": pin[:12],
                        "file_url": f"{REPO}/blob/{pin[:12]}/{FILE}#L10-L11", "issues_url": f"{REPO}/issues"},
            "upstream_note": quests.UPSTREAM_NOTE}
    (d / "cards.json").write_text(json.dumps({"format": "mathrpg-quests/1", "quests": [card]}), encoding="utf-8")
    (d / "worlds.json").write_text(json.dumps({"flt": {
        "environment": "flt", "source": "sources/flt", "cards": "cards.json",
        "upstream": {"mirror": str(mirror), "ref": ref, "contributing_url": GUIDE}}}), encoding="utf-8")
    return d


def runner(payload, timeout=330):
    """A pretend Lean: a file with `sorry` in its code depends on sorryAx, anything else on propext only."""
    if payload.get("health"):
        return 0, {"user": "mathrpg-check", "network_blocked": True, "cgroup": True, "windows_closed": True,
                   "environments": {"flt": {"toolchain": "leanprover/lean4:v4.15.0", "available": True}}}
    line = payload["source"].count("\n")
    body = payload["source"].rsplit("#print axioms", 1)[0].split("-/", 1)[1]        # after the doc comment
    msgs = [{"line": line, "column": 0, "end_line": line, "end_column": 1, "severity": "information",
             "text": f"'{NAME}' depends on axioms: " + ("[sorryAx]" if "sorry" in body else "[propext]")}]
    return 0, {"messages": msgs, "goal": None, "finished": True, "lean_died": False, "seconds": 0.1}


def no_tex(tex, pdf, epoch):
    return False, "TeX not used in this test"


class Fixed(upstream.UpstreamProvider):
    def __init__(self, *a, **kw):
        self._n = 0
        super().__init__(*a, clock=lambda: "2026-11-23T13:00:00Z", **kw)

    def witness(self, body):
        super().witness(body)
        self._n += 1
        return {"head": body["head"], "at": f"2026-11-23T12:{self._n:02d}:00Z"}

    def new_session_id(self):
        return "fixture-session-0001"


def wait(p, jid):
    for _ in range(200):
        if p.job(jid)["state"] not in ("queued", "running"):
            return p.job(jid)
        time.sleep(0.02)
    raise AssertionError("job did not finish")


def saved_provider(mirror, pin, ref="HEAD", category="ai-assisted"):
    p = Fixed(data_dir(mirror, pin, ref), Path(tempfile.mkdtemp()), runner,
              play_data=Path(tempfile.mkdtemp()) / "play-data", tex_runner=no_tex)
    assert not wait(p, p.submit({"quest": QUEST, "proof": "sorry"})["job"])["verdict"]["accepted"]
    assert wait(p, p.submit({"quest": QUEST, "proof": PROOF})["job"])["verdict"]["accepted"]
    p.save({"quest": QUEST, "category": category, "model": "example-model", "version": "1"}
           if category != "human" else {"quest": QUEST, "category": category})
    return p


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mirror, cls.pin, _ = fixture_mirror()


class Patch(Base):
    def test_patch_applies_at_the_pin_and_changes_only_the_proof(self):
        p = saved_provider(self.mirror, self.pin)
        out = p.patch({"quest": QUEST, **AUTHOR})
        self.assertEqual(out["pin"], self.pin)
        self.assertFalse(out["posted"])
        patch = out["patch"]
        self.assertTrue(patch.startswith("From "))
        self.assertIn("From: Ada Example <ada@example.org>", patch)
        self.assertIn("Subject: [PATCH] Prove two_add_two", patch)
        self.assertIn(f"diff --git a/{FILE} b/{FILE}", patch)
        self.assertEqual(patch.count("diff --git"), 1)
        changed = [x for x in patch.splitlines() if x[:1] in ("+", "-") and not x.startswith(("+++", "---"))]
        self.assertEqual(changed, ["-  sorry", "+  norm_num"])
        # a fresh clone at the pin: `git am` applies it, and the result is the saved proof file byte for byte
        work = Path(tempfile.mkdtemp()) / "clone"
        run("clone", "-q", str(self.mirror), str(work), cwd=self.mirror.parent)
        run("checkout", "-q", self.pin, cwd=work)
        (work.parent / "p.patch").write_text(patch, encoding="utf-8", newline="\n")
        run("am", "-q", str(work.parent / "p.patch"), cwd=work)
        saved = (p.play_data / "player" / "proofs" / "flt" / f"{NAME}.lean").read_bytes()
        self.assertEqual((work / FILE).read_bytes(), saved)
        self.assertEqual(run("log", "-1", "--format=%an <%ae>", cwd=work), "Ada Example <ada@example.org>")
        self.assertEqual(run("diff", "--stat", self.pin, "HEAD", "--", "FLT/Other.lean", cwd=work), "")
        # files the player can copy
        folder = p.play_data / "player"
        self.assertEqual((folder / out["patch_file"]).read_text(encoding="utf-8"), patch)
        self.assertEqual((folder / out["pr_file"]).read_text(encoding="utf-8"), out["pr_text"])

    def test_the_mirror_is_not_written(self):
        before = run("count-objects", "-v", cwd=self.mirror)
        refs = run("show-ref", cwd=self.mirror)
        p = saved_provider(self.mirror, self.pin)
        p.patch({"quest": QUEST, **AUTHOR})
        self.assertEqual(run("count-objects", "-v", cwd=self.mirror), before)
        self.assertEqual(run("show-ref", cwd=self.mirror), refs)

    def test_patch_is_repeatable(self):
        a = saved_provider(self.mirror, self.pin).patch({"quest": QUEST, **AUTHOR})
        b = saved_provider(self.mirror, self.pin).patch({"quest": QUEST, **AUTHOR})
        self.assertEqual(a["patch"], b["patch"])
        self.assertEqual(a["pr_text"], b["pr_text"])

    def test_author_comes_only_from_the_request(self):
        p = saved_provider(self.mirror, self.pin)
        for bad in ({}, {"author_name": "Ada"}, {"author_name": "", "author_email": "a@b.c"},
                    {"author_name": "Ada\nEvil: x", "author_email": "a@b.c"},
                    {"author_name": "Ada", "author_email": "not an address"},
                    {"author_name": "Ada", "author_email": "a@b.c>\nX: y"}):
            with self.assertRaises(check.Refused) as cm:
                p.patch({"quest": QUEST, **bad})
            self.assertEqual(cm.exception.code, "bad_request", bad)
        # GIT_* author variables in the server's own environment are not used
        old = {k: os.environ.get(k) for k in ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "EMAIL")}
        os.environ.update(GIT_AUTHOR_NAME="Server Env", GIT_AUTHOR_EMAIL="env@example.org", EMAIL="env@example.org")
        try:
            out = p.patch({"quest": QUEST, "author_name": "Grace", "author_email": "grace@example.org"})
        finally:
            for k, v in old.items():
                os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
        self.assertIn("From: Grace <grace@example.org>", out["patch"])
        self.assertNotIn("env@example.org", out["patch"])
        self.assertNotIn("Fixture", out["patch"].split("\n---\n")[0])

    def test_refusals(self):
        p = Fixed(data_dir(self.mirror, self.pin), Path(tempfile.mkdtemp()), runner,
                  play_data=Path(tempfile.mkdtemp()) / "play-data", tex_runner=no_tex)
        with self.assertRaises(check.Refused) as cm:
            p.patch({"quest": QUEST, **AUTHOR})
        self.assertEqual(cm.exception.code, "not_saved")
        with self.assertRaises(check.Refused) as cm:
            p.patch({"quest": "flt/FLT.Toy.nope", **AUTHOR})
        self.assertEqual(cm.exception.code, "no_such_quest")
        p = saved_provider(self.mirror, self.pin)
        with self.assertRaises(check.Refused) as cm:
            p.patch({"quest": QUEST, "writeup_url": "javascript:alert(1)", **AUTHOR})
        self.assertEqual(cm.exception.code, "bad_request")
        p.worlds["flt"]["upstream"]["mirror"] = "https://github.com/example/ToyFLT.git"
        with self.assertRaises(check.Refused) as cm:
            p.patch({"quest": QUEST, **AUTHOR})
        self.assertEqual(cm.exception.code, "mirror_missing")
        p.worlds["flt"]["upstream"]["mirror"] = "git@github.com:example/ToyFLT.git"
        with self.assertRaises(check.Refused) as cm:
            p.patch({"quest": QUEST, **AUTHOR})
        self.assertEqual(cm.exception.code, "mirror_missing")
        del p.worlds["flt"]["upstream"]
        with self.assertRaises(check.Refused) as cm:
            p.patch({"quest": QUEST, **AUTHOR})
        self.assertEqual(cm.exception.code, "no_upstream")

    def test_a_tampered_saved_file_is_refused(self):
        p = saved_provider(self.mirror, self.pin)
        f = p.play_data / "player" / "proofs" / "flt" / f"{NAME}.lean"
        f.write_text(f.read_text(encoding="utf-8").replace("1 + 1 = 2", "1 + 1 = 3"), encoding="utf-8")
        with self.assertRaises(check.Refused) as cm:
            p.patch({"quest": QUEST, **AUTHOR})
        self.assertEqual(cm.exception.code, "not_verified")       # no longer the file on record in the log
        q = p.quests[QUEST]
        with self.assertRaises(check.Refused) as cm:
            upstream.proof_from_file(q, q.source.replace("1 + 1 = 2", "1 + 1 = 3"))
        self.assertEqual(cm.exception.code, "not_the_proof_only")
        self.assertEqual(upstream.proof_from_file(q, q.source), "by\n  sorry")


class PullRequestText(Base):
    def test_text_from_the_fixture(self):
        p = saved_provider(self.mirror, self.pin)
        out = p.patch({"quest": QUEST, "writeup_url": "https://example.org/ada/two_add_two.pdf", **AUTHOR})
        t, rec = out["pr_text"], out["pr_record"]
        self.assertEqual(t, upstream.render_pr(json.loads(json.dumps(rec))))      # made from the record alone
        self.assertEqual(out["pr_title"], "Prove two_add_two")
        for part in ("# Prove `two_add_two`",
                     "## What is proved", "```lean\ntheorem two_add_two : 2 + 2 = 4 :=\n```",
                     f"`{NAME}` (blueprint `thm:two-add-two`), in [{FILE}, line 10]({REPO}/blob/{self.pin[:12]}/"
                     f"{FILE}#L10-L11) at `{self.pin[:12]}`",
                     "## What it closes", "- Impact on the dependency graph: 7.",
                     "- Waiting on it: `FLT.Toy.four_add_four`.", "- Position on the critical path: 2.",
                     "## Run category", "AI-assisted (model: example-model; version: 1), as declared by the author.",
                     "## Check summary", "- Lean: leanprover/lean4:v4.15.0 (environment `flt`)",
                     f"at the pin `{self.pin}`", "- Axioms of the target: `propext`.",
                     "Checked by Lean on the author's check provider; the project's own CI is the check that counts.",
                     f"(`{self.pin[:12]}`): still open.",
                     "## Write-up", "https://example.org/ada/two_add_two.pdf",
                     "MathRPG did not post, push or open anything.", f"Contributing guide: {GUIDE}"):
            self.assertIn(part, t)
        self.assertNotIn("ada@example.org", t)                      # the e-mail is in the patch only
        log = contrib.load(p.play_data / "player" / "log.jsonl")
        self.assertIn(log[-1]["hash"], t)
        self.assertEqual(out["contributing_url"], GUIDE)
        self.assertEqual(out["issues_url"], f"{REPO}/issues")

    def test_no_writeup_link_unless_shared_and_human_category(self):
        p = saved_provider(self.mirror, self.pin, category="human")
        t = p.patch({"quest": QUEST, **AUTHOR})["pr_text"]
        self.assertNotIn("## Write-up", t)
        self.assertIn("## Run category\n\nHuman, as declared by the author.", t)

    def test_rendering_is_pure(self):
        rec = {"format": upstream.PR_FORMAT, "name": "A.b", "file": "A.lean", "line_start": None,
               "statement_lean": "theorem b : True", "statement_sha256": "0" * 64, "blueprint_label": None,
               "quest": "flt/A.b", "file_url": None, "impact": None, "waiting_quests": [],
               "critical_path_position": None, "repository": REPO, "pin": "a" * 40, "category": "automated",
               "how": {"mode": "ai-declared"}, "lean": "v", "environment": "flt", "axioms": [],
               "log_entry_hash": "sha256:x", "demo_hash": "sha256:y", "writeup_url": None,
               "contributing_url": GUIDE, "freshness": None}
        t = upstream.render_pr(rec)
        self.assertEqual(t, upstream.render_pr(dict(rec)))
        self.assertIn("- Waiting on it: no other open quest.", t)
        self.assertIn("- Axioms of the target: none.", t)
        self.assertIn("Automated, as declared", t)
        with self.assertRaises(ValueError):
            upstream.render_pr({**rec, "format": "x"})


class Freshness(Base):
    def outcome(self, ref, via_patch=True):
        p = saved_provider(self.mirror, self.pin, ref=ref)
        if via_patch:
            return p.patch({"quest": QUEST, **AUTHOR})["freshness"]
        return p.freshness({"quest": QUEST, "player": "player"})["freshness"]

    def test_at_the_pin_still_open(self):
        f = self.outcome("main")
        self.assertEqual((f["outcome"], f["label"], f["behind"], f["pin_is_old"]), ("still_open", "still open", 0,
                                                                                   False))

    def test_still_open(self):
        f = self.outcome("still_open")
        self.assertEqual((f["outcome"], f["label"]), ("still_open", "still open"))
        self.assertEqual((f["behind"], f["pin_is_old"]), (1, True))

    def test_closed_upstream(self):
        f = self.outcome("closed_upstream")
        self.assertEqual((f["outcome"], f["label"], f["why"]), ("closed_upstream", "closed upstream", "proved"))

    def test_moved(self):
        f = self.outcome("moved")
        self.assertEqual((f["outcome"], f["label"], f["why"], f["found_in"]),
                         ("moved", "moved", "file_moved", "FLT/Toy/Arith.lean"))
        self.assertEqual((self.outcome("statement_changed")["why"], self.outcome("removed", False)["why"]),
                         ("statement_changed", "not_found"))

    def test_patch_does_not_apply(self):
        f = self.outcome("patch_does_not_apply")
        self.assertEqual((f["outcome"], f["label"]), ("patch_does_not_apply", "the patch does not apply"))
        self.assertIn(FILE, f["detail"])

    def test_freshness_alone_and_through_http(self):
        p = saved_provider(self.mirror, self.pin, ref="closed_upstream")
        self.assertEqual(p.freshness({"quest": QUEST})["freshness"]["outcome"], "closed_upstream")
        server = ThreadingHTTPServer(("127.0.0.1", 0), upstream.make_handler(p))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{server.server_address[1]}"

        def call(path, body):
            req = urllib.request.Request(url + path, method="POST", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=30) as r:
                    return r.status, json.loads(r.read())
            except urllib.error.HTTPError as e:
                return e.code, json.loads(e.read())
        try:
            status, body = call("/api/upstream/patch", {"quest": QUEST, **AUTHOR})
            self.assertEqual((status, body["api"], body["freshness"]["label"]), (200, "play-api-1", "closed upstream"))
            status, body = call("/api/upstream/freshness", {"quest": QUEST, "player": "player"})
            self.assertEqual((status, body["freshness"]["outcome"]), (200, "closed_upstream"))
            status, body = call("/api/upstream/patch", {"quest": QUEST})
            self.assertEqual((status, body["error"]), (400, "bad_request"))
            status, body = call("/api/save", {"quest": QUEST, "category": "human"})      # save.py still answers
            self.assertEqual((status, body["error"]), (409, "not_accepted"))
        finally:
            server.shutdown()
            server.server_close()


class NeverPosts(unittest.TestCase):
    def test_no_network_code(self):
        src = (HERE / "upstream.py").read_text(encoding="utf-8")
        for word in ("urllib", "http.client", "socket", "requests", "push", "fetch", "remote"):
            self.assertNotIn(f"import {word}", src)
        for cmd in ('"push"', '"fetch"', '"send-email"', '"request-pull"', '"remote"'):
            self.assertNotIn(cmd, src)


if __name__ == "__main__":
    if shutil.which("git") is None:
        print("git is not installed; these tests need it")
        sys.exit(1)
    unittest.main(verbosity=1)

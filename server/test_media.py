"""Provider media tests. Run with python3 -I -B server/test_media.py."""

import base64
from io import BytesIO
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import threading
import unittest
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_save
import save

QUEST = test_save.QUEST


class Media(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(prefix=".media-test-", dir=HERE)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        data = self.root / "data"
        src = data / "sources" / "training" / "MathRPG"
        src.mkdir(parents=True)
        fixture = HERE / "fixtures" / "training" / "MathRPG" / "Training.lean"
        shutil.copyfile(fixture, src / fixture.name)
        (data / "worlds.json").write_text(json.dumps({
            "training": {"environment": "mathlib", "source": "sources/training", "names": [QUEST.split("/")[1]]},
        }), encoding="utf-8")
        self.started = threading.Event()
        self.resume = threading.Event()
        self.addCleanup(self.resume.set)
        self.calls = []

        def fake(kind, payload, work):
            self.calls.append((kind, payload))
            if kind == "notes":
                self.started.set()
                if not self.resume.wait(2):
                    raise RuntimeError("test did not release blocking render")
                if payload == "$":
                    return [], [{"line": 1, "severity": "error", "text": "Missing $"}], "TeX failed."
                files = {"notes.pdf": b"%PDF-fake", "page-01.svg": b"<svg/>"}
            else:
                scene = save.media.render.read_spec(payload)
                self.assertTrue(scene["steps"])
                files = {"scene.mp4": b"fake movie", "scene.manifest.json": b"{}"}
            for filename, contents in files.items():
                (work / filename).write_bytes(contents)
            return [work / filename for filename in files], [], None

        def writeup(tex, pdf, epoch):
            pdf.write_bytes(b"%PDF-fake write-up")
            return True, ""

        self.provider = test_save.Fixed(data, self.root / "state", test_save.runner,
                                        play_data=self.root / "players", tex_runner=writeup, media_runner=fake)

    def route(self, method, path, data=None):
        # Exercise the real handler and body parsing without requiring a listen socket.
        handler_type = save.make_handler(self.provider)
        handler = handler_type.__new__(handler_type)
        handler.path = path
        body = b"" if data is None else json.dumps(data).encode()
        handler.headers = {"Content-Length": len(body), "Host": "127.0.0.1:8801", "Content-Type": "application/json"}
        handler.rfile = BytesIO(body)
        handler.wfile = BytesIO()
        statuses = []
        handler.send_response = lambda status: statuses.append(status)
        handler.send_header = lambda *_: None
        handler.end_headers = lambda: None
        getattr(handler, "do_" + method)()
        result = json.loads(handler.wfile.getvalue())
        self.assertEqual(result["api"], "play-api-1")
        return statuses[0], result

    def post(self, path, **fields):
        status, reply = self.route("POST", path, {"quest": QUEST, **fields})
        self.assertEqual(status, 202, reply)
        return reply["job"]

    def test_media_jobs_share_the_check_queue_and_save_verified_attachments(self):
        notes = self.post("/api/notes/render", tex="Proof notes.")
        self.assertTrue(self.started.wait(2))
        card = self.post("/api/video", mode="card")
        proof = self.post("/api/check", proof="by\n  omega")
        self.assertEqual(self.route("GET", f"/api/job/{card}")[1]["position"], 1)
        self.assertEqual(self.route("GET", f"/api/job/{proof}")[1]["position"], 2)
        self.assertEqual(len(self.calls), 1)
        self.resume.set()
        for jid in (notes, card, proof):
            self.assertEqual(test_save.wait(self.provider, jid)["state"], "done")
        replay = self.post("/api/video", mode="replay")
        self.assertEqual(test_save.wait(self.provider, replay)["state"], "done")
        self.assertIn("Accepted", json.loads(self.calls[-1][1])["steps"][-1]["text"])
        arg = self.post("/api/video", spec={
            **save.media.scene_base("Argument", "notes.tex", "x+1"),
            "kind": "argument", "steps": [{"tex": "x+1", "caption": "Start", "transform": {"kind": "write"}}],
        })
        self.assertEqual(test_save.wait(self.provider, arg)["state"], "done")
        code, svg = self.route("GET", f"/api/media/{notes}/page-01.svg")
        self.assertEqual(code, 200)
        self.assertEqual(base64.b64decode(svg["base64"]), b"<svg/>")
        self.assertEqual(self.route("GET", f"/api/media/{notes}/page-01.svg?player=another")[0], 404)
        fields = {"quest": QUEST, "category": "human", "notes": "Proof notes.", "check_job": proof}
        self.assertEqual(self.route("POST", "/api/save", {**fields, "check_job": card})[0], 409)
        self.assertEqual(self.route("POST", "/api/save", {**fields, "media_jobs": ["nonexistent"]})[0], 409)
        self.assertEqual(self.route("POST", "/api/save", {**fields, "media_jobs": [notes, card, replay, arg, arg]})[0], 200)
        _, journal = self.route("GET", "/api/journal")
        item, = journal["proofs"]
        self.assertTrue(item["verified"]["demo"])
        self.assertEqual(item["witness_at"], "2026-11-23T12:02:00Z")
        self.assertEqual(item["log_entry"]["category"], "human")
        self.assertTrue(item["files"]["pdf"])
        self.assertEqual(len(item["attachments"]), 8)
        self.assertTrue(all(f["verified"] for f in item["attachments"]))
        demo_path = self.root / "players" / "player" / item["files"]["demo"]["path"]
        demo = save.demo_mod.load(demo_path)
        hashes = {e["path"]: e["content"] for e in demo["events"] if e["type"] == "read"}
        for attachment in item["attachments"]:
            path = attachment["path"]
            _, artifact = self.route("GET", "/api/journal/file/" + path + "?encoding=base64")
            self.assertEqual(hashes[path], save.contrib.sha256(base64.b64decode(artifact["base64"])))
        self.assertEqual(self.route("GET", "/api/journal/file/../state/witnesses.jsonl?encoding=base64")[0], 404)
        movie = next(f for f in item["attachments"] if f["path"].endswith(".mp4"))
        (self.root / "players" / "player" / movie["path"]).write_bytes(b"changed")
        listing = self.route("GET", "/api/journal")[1]["proofs"][0]
        self.assertFalse(next(f for f in listing["attachments"] if f["path"] == movie["path"])["verified"])

    def test_refusals_and_tex_error_lines(self):
        for tex in [r"\input{/etc/hostname}", r"^^5cinput{file}", r"\begin{filecontents}{x}"]:
            with self.subTest(tex=tex):
                status, reply = self.route("POST", "/api/notes/render", {"tex": tex})
                self.assertEqual(status, 400)
                self.assertEqual(reply["error"], "invalid_media")
        self.assertEqual(self.route("POST", "/api/video", {"quest": QUEST, "mode": "replay"})[0], 409)
        spec = save.media.card_scene(self.provider.quests[QUEST])
        spec["steps"][1]["at"] = "1/0"
        self.assertEqual(self.route("POST", "/api/video", {"spec": spec})[0], 400)
        self.assertEqual(self.calls, [])
        self.resume.set()
        jid = self.post("/api/notes/render", tex="$")
        result = test_save.wait(self.provider, jid)
        self.assertEqual(result["state"], "failed")
        self.assertEqual(result["messages"][0]["line"], 1)
        spec["steps"][1]["at"] = "2"
        self.assertEqual(test_save.wait(self.provider, self.post("/api/video", spec=spec))["state"], "done")

    @unittest.skipUnless(shutil.which("pdflatex") and (shutil.which("pdftocairo") or shutil.which("dvisvgm")),
                         "notes toolchain unavailable")
    def test_real_notes_pages_and_source_lines(self):
        with TemporaryDirectory(dir=self.root) as folder:
            files, messages, detail = save.media.notes_files(r"First: $\frac{1}{2}$. \newpage Second: $x^2$.",
                                                              Path(folder))
            self.assertEqual([p.name for p in files], ["notes.pdf", "page-01.svg", "page-02.svg"])
            self.assertTrue(files[0].read_bytes().startswith(b"%PDF-"))
            self.assertTrue(all(b"<svg" in p.read_bytes() for p in files[1:]))
            self.assertEqual((messages, detail), ([], None))
            print("Notes fixture produced a PDF and 2 SVG pages.", flush=True)
        with TemporaryDirectory(dir=self.root) as folder:
            files, messages, detail = save.media.notes_files("First line\n$1+2", Path(folder))
            self.assertFalse(files)
            self.assertTrue(detail)
            self.assertEqual(messages[0]["line"], 2)
            print("pdfLaTeX diagnostic mapped to source line 2.", flush=True)


if __name__ == "__main__":
    unittest.main()

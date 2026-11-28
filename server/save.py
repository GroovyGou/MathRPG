"""MR-0057: saving an accepted proof (docs/specs/writeup-1.md, log-1.md §3a, demo-1.md §1). Standard library only.

The provider of server/play.py, extended with the session's demo, `POST /api/save` and `GET /api/journal`:
    python3 -I -B server/save.py --data DATA [--port 8801] [--play-data play-data]

Every check job a player runs is recorded in that player's session for the quest (`mathrpg-demo/1`): an `edit` with
the proof span's diff when the checked file changed, one `check` event with the verdict and the goal's hash, and a
server witness of the new chain head. Nothing records client time, keystrokes or timing.

On save the player declares the run category; the server closes the demo and writes under play-data/<player>/:
    proofs/<world>/<name>.lean      the checked file
    <world>/<name>.demo.json        the session's demo
    log.jsonl                       the player's mathrpg-log/1, one `route` entry per saved proof
    <world>/<name>.tex, .pdf        the write-up (pdflatex, no shell escape)
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import uuid
from http.server import ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(1, str(ROOT / "world"))
sys.path.append(str(ROOT))
import check  # noqa: E402
import play  # noqa: E402
import contrib  # noqa: E402
import demo as demo_mod  # noqa: E402
from latex import escape  # noqa: E402
import paper_tex  # noqa: E402
import media  # noqa: E402

WRITEUP = "mathrpg-writeup/1"
DEFAULT_PLAYER = "player"
TEX_TIMEOUT = 120
MACHINE_CHECKED = "Only the Lean proof is machine-checked."
STANDARD_DISCLAIMER = (MACHINE_CHECKED + " The statement as typeset and the notes are text written by people; nothing "
                       "here checks that they agree with the Lean proof.")


def now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


# ------------------------------------------------------------------------------------------------- the write-up

def tt(text: str) -> str:
    """latex.escape for typewriter text: `-{}` so that T1's -- and --- ligatures cannot turn code into dashes."""
    return escape(text).replace("-", "-{}")


def _tt_line(line: str) -> str:
    return r"\mbox{}" + tt(line).replace(" ", "\\ ") + r"\par"


def listing(text: str) -> str:
    """Lean code as a pdflatex-safe listing: one paragraph per line, spaces kept, Unicode through latex.MATH."""
    lines = text.rstrip("\n").split("\n")
    return "\n".join([r"\begin{leanlisting}"] + [_tt_line(x) for x in lines] + [r"\end{leanlisting}"])


def _field(label: str, value: str, code: bool = True) -> str:
    v = tt(value) if code else escape(value)
    return r"\noindent\textbf{" + label + r":}\\" + (r"{\footnotesize\texttt{" + v + "}}" if code else v) + r"\par"


PREAMBLE = paper_tex.PREAMBLE + r"""\newenvironment{leanlisting}{\par\begingroup\footnotesize\ttfamily\raggedright\setlength{\parindent}{0pt}\setlength{\parskip}{0pt}\medskip}{\medskip\par\endgroup}
"""


def render_writeup(w: dict) -> str:
    """The write-up's LaTeX from a `mathrpg-writeup/1` record (writeup-1.md §2). Same record, same bytes."""
    if w.get("format") != WRITEUP:
        raise ValueError("not a mathrpg-writeup/1 record")
    out = [PREAMBLE, r"\title{" + escape(w["title"]) + "}", r"\author{" + escape(w["who"]) + "}",
           r"\date{" + escape(w["at"]) + "}", r"\begin{document}", r"\maketitle", "",
           r"\noindent\textbf{" + escape(MACHINE_CHECKED) + "}" + escape(STANDARD_DISCLAIMER[len(MACHINE_CHECKED):])
           + r"\par", "", r"\section{Statement}"]
    bp = w.get("blueprint")
    if bp:
        label = f" ({bp['label']})" if bp.get("label") else ""
        out += [r"\noindent\textit{From the project's blueprint" + escape(label) + r":}\par", "", bp["latex"].strip(),
                "", r"\noindent\textit{As Lean states it:}\par"]
    out += [listing(w["statement_lean"]), "", r"\section{Notes by the author}"]
    notes = (w.get("notes") or "").strip()
    out += [notes if notes else r"\noindent\textit{The author left no notes.}\par", "",
            r"\section{The Lean proof}", r"\noindent " + escape(f"The declaration as checked, from {w['file']}:")
            + r"\par", listing(w["declaration"]), "", r"\appendix", r"\section{Verification}",
            r"\noindent " + escape(f"Accepted by Lean on this provider: it compiles, it uses no sorry, its axioms are "
                                    f"within propext, Classical.choice and Quot.sound, and its statement is "
                                    f"byte-identical to the quest's. Run category declared by the author: "
                                    f"{w['category']}.") + r"\par", ""]
    v = w["verification"]
    for label, key in (("Quest", "quest"), ("Lean version", "lean"), ("Lean environment", "environment"),
                       ("Pin", "pin"), ("Axioms", "axioms"), ("Statement hash", "statement_hash"),
                       ("Proof file", "proof_path"), ("Proof file hash", "proof_hash"), ("Demo", "demo_path"),
                       ("Demo hash", "demo_hash"), ("Log entry hash", "log_entry_hash"), ("Log entry", "log_entry")):
        value = v[key]
        if key == "axioms":
            value = ", ".join(value) or "none"
        out += [_field(label, value), ""]
    out += [r"\noindent To repeat the checks:\\{\footnotesize\texttt{"
            + tt(f"python3 world/demo.py verify {v['demo_path']} --lean") + r"}}\\{\footnotesize\texttt{"
            + tt("python3 world/contrib.py verify log.jsonl") + r"}}\par", "", r"\end{document}", ""]
    return "\n".join(out)


def run_pdflatex(tex: Path, pdf: Path, epoch: int, timeout: int = TEX_TIMEOUT) -> tuple[bool, str]:
    """Build `tex` into `pdf` with pdflatex in a fresh temporary folder: no shell escape, files read and written only
    there (openin_any/openout_any = p), a time limit; SOURCE_DATE_EPOCH makes the PDF repeatable."""
    exe = shutil.which("pdflatex")
    if exe is None:
        return False, "pdflatex is not installed"
    with tempfile.TemporaryDirectory(prefix="mathrpg-tex-") as tmp:
        shutil.copyfile(tex, Path(tmp) / "writeup.tex")
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": tmp, "openin_any": "p", "openout_any": "p",
               "shell_escape": "f", "SOURCE_DATE_EPOCH": str(epoch), "FORCE_SOURCE_DATE": "1"}
        try:
            r = subprocess.run([exe, "-no-shell-escape", "-interaction=nonstopmode", "-halt-on-error",
                                "writeup.tex"], cwd=tmp, env=env, stdin=subprocess.DEVNULL, capture_output=True,
                               text=True, errors="replace", timeout=timeout)
        except subprocess.TimeoutExpired:
            return False, f"pdflatex took over {timeout} s"
        built = Path(tmp) / "writeup.pdf"
        if r.returncode != 0 or not built.is_file():
            return False, (r.stdout + r.stderr)[-1500:]
        shutil.copyfile(built, pdf)
    return True, ""


# ------------------------------------------------------------------------------------------------- the provider

def _member(x) -> str:
    x = DEFAULT_PLAYER if x is None else x
    if not isinstance(x, str) or not contrib.MEMBER_RE.match(x):
        raise check.Refused(400, "bad_request", "player must be a member id ([a-z0-9][a-z0-9._-]{0,63})")
    return x


def _how(body: dict, category: str) -> dict:
    if category == "human":
        return {"mode": "human"}
    how = {"mode": "ai-declared"}
    for k in ("model", "version", "note"):
        if body.get(k) is not None:
            if not isinstance(body[k], str) or len(body[k]) > 500:
                raise check.Refused(400, "bad_request", f"{k} must be a short string")
            how[k] = body[k]
    return how


class Session:
    """One player's work on one quest since the last save: the demo recorder and the last check."""

    def __init__(self, q: check.Quest, who: str, session_id: str):
        self.recorder = demo_mod.Recorder(session_id, who, {q.file: q.source})
        self.last = None   # {"file": text, "proof": text, "verdict": dict}


class SavingProvider(play.Provider):
    def __init__(self, data: Path, state: Path, runner=play.run_wrapper, play_data: Path = ROOT / "play-data",
                 tex_runner=run_pdflatex, clock=now, media_runner=media.run_media):
        self.play_data = Path(play_data)
        self.tex_runner = tex_runner
        self.clock = clock
        self.sessions: dict[tuple[str, str], Session] = {}
        self.render_lock = threading.Lock()
        self.media = media.MediaJobs(self, media_runner)

        def run(payload, *args):
            if "_media" not in payload:
                return runner(payload, *args)
            with self.render_lock:
                return self.media.run(payload["_media"], payload["data"])

        super().__init__(data, state, run)
        try:
            self.worlds = json.loads((Path(data) / "worlds.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.worlds = {}

    # -------------------------------------------------------------------------------------- recording checks
    def submit(self, body: dict) -> dict:
        player = _member(body.get("player"))
        with self.lock:          # a Condition over an RLock: the job cannot finish before it knows its player
            r = super().submit(body)
            j = self.jobs[r["job"]]
            j["_player"] = player
            j["_proof"] = check.quests.normalise(body["proof"])
        return r

    def _finish(self, j: dict, code: int, res: dict) -> None:
        if j["kind"] != "check":
            return self.media.finish(j, code, res)
        super()._finish(j, code, res)
        if j["state"] not in demo_mod.CHECK_STATES or "_player" not in j:
            return               # cancelled jobs did not check anything
        q = self.quests[j["quest"]]
        key = (j["_player"], q.key)
        s = self.sessions.get(key)
        if s is None:
            s = self.sessions[key] = Session(q, j["_player"], self.new_session_id())
        tail = f"#print axioms {q.name}\n"
        text = j["_payload"]["source"][:-len(tail)]
        rec = s.recorder
        if rec.state[q.file] != text:
            rec.edit(q.file, text)
        goal = j.get("goal")
        rec.check(q.file, j["state"], j["verdict"], goal if isinstance(goal, str) else None)
        rec.witnesses.append(self.witness({"head": rec.head()}))
        s.last = {"file": text, "proof": j["_proof"], "verdict": j["verdict"], "job": j["job"]}

    def job(self, jid: str) -> dict | None:
        with self.lock:
            self._prune()
            return super().job(jid)

    def new_session_id(self) -> str:
        return uuid.uuid4().hex

    def witness(self, body: dict) -> dict:
        rec = super().witness(body)
        return {"head": rec["head"], "at": rec["at"]}

    # -------------------------------------------------------------------------------------------- the files
    def player_dir(self, player: str) -> Path:
        d = self.play_data / player
        d.mkdir(parents=True, exist_ok=True)
        ignore = self.play_data / ".gitignore"
        if not ignore.exists():  # play-data/ is the player's, never the repository's
            ignore.write_text("# MR-0057: the player's files (server/save.py); never committed\n*\n", encoding="utf-8")
        return d

    @staticmethod
    def quest_paths(q: check.Quest) -> dict[str, str]:
        if q.name.startswith(".") or "/" in q.name or "\\" in q.name:
            raise check.Refused(400, "bad_request", "this quest's name cannot be a file name")
        base = f"{q.world}/{q.name}"
        return {"proof": f"proofs/{base}.lean", "demo": f"{base}.demo.json", "tex": f"{base}.tex",
                "pdf": f"{base}.pdf", "log": "log.jsonl"}

    def submit_media(self, kind, body):
        player = _member(body.get("player"))
        key = body.get("quest")
        quest = self.quests.get(key) if isinstance(key, str) else None
        if key is not None and quest is None:
            raise check.Refused(404, "no_such_quest", f"unknown quest {key!r}")
        try:
            if kind == "notes":
                payload = media.validate_notes(body.get("tex"))
            else:
                mode = body.get("mode")
                if mode == "card" and quest:
                    spec = media.card_scene(quest)
                elif mode == "replay" and quest:
                    with self.lock:
                        session = self.sessions.get((player, key))
                        saved = self.play_data / player / self.quest_paths(quest)["demo"]
                        if session:
                            spec = media.replay_scene(quest, session.recorder.demo())
                        elif saved.is_file():
                            spec = media.replay_scene(quest, demo_mod.load(saved))
                        else:
                            raise check.Refused(409, "no_demo", "Check a proof before rendering its replay.")
                elif mode is None and isinstance(body.get("spec"), dict):
                    spec = body["spec"]
                else:
                    raise ValueError("choose a quest card, proof replay, or argument scene")
                payload = json.dumps(spec, ensure_ascii=False).encode("utf-8")
                media.render.read_spec(payload)
                if mode is None and "kind" not in spec:
                    problems = media.SCENES.validate(spec)
                    if problems:
                        raise ValueError(problems[0])
        except (ValueError, ZeroDivisionError) as error:
            raise check.Refused(400, "invalid_media", str(error)) from None
        return self.media.submit(kind, player, key, payload)

    def pin(self, q: check.Quest) -> str:
        project = q.card.get("project")
        if isinstance(project, dict) and project.get("commit"):
            return f"{project.get('repository', '')} {project['commit']}".strip()
        w = self.worlds.get(q.world, {})
        return str(w["pin"]) if w.get("pin") else f"environment {q.environment} (this provider records no pin)"

    def save(self, body: dict) -> dict:
        key = body.get("quest")
        q = self.quests.get(key) if isinstance(key, str) else None
        if q is None:
            raise check.Refused(404, "no_such_quest", f"unknown quest {key!r}")
        player = _member(body.get("player"))
        category = body.get("category")
        if category not in contrib.CATEGORIES:
            raise check.Refused(400, "bad_request", "category must be declared: " + ", ".join(contrib.CATEGORIES))
        notes = body.get("notes") or ""
        if not isinstance(notes, str):
            raise check.Refused(400, "bad_request", "notes must be LaTeX text")
        try:
            notes = media.validate_notes(notes)
            notes_error = None
        except ValueError as error:
            notes_error = str(error)
            notes = ""  # Save the accepted proof without inserting refused commands into its write-up.
        how = _how(body, category)
        paths = self.quest_paths(q)
        with self.lock:
            s = self.sessions.get((player, q.key))
            if s is None or s.last is None or not (s.last["verdict"] or {}).get("accepted"):
                raise check.Refused(409, "not_accepted", "the last check of this quest was not accepted")
            if "check_job" in body and body["check_job"] != s.last["job"]:
                raise check.Refused(409, "proof_changed", "The last accepted check used a different proof.")
            folder = self.player_dir(player)
            if any((folder / paths[k]).exists() for k in ("proof", "demo", "tex")):
                raise check.Refused(409, "already_saved", f"{q.key} is already saved for {player}")
            log_path = folder / paths["log"]
            log = contrib.load(log_path) if log_path.exists() else []
            if contrib.verify(log):
                raise check.Refused(409, "log_invalid", f"{log_path.name} does not verify; it is left as it is")
            attachments = self.media.attachments(player, q.key, body.get("media_jobs", []))
            for path, data in attachments.items():
                target = folder / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
            rec = s.recorder
            for path, data in attachments.items():
                # A read can reference an external artifact by hash without recording its bytes.
                rec.read(path, data)
            rec.end()
            rec.witnesses.append(self.witness({"head": rec.head()}))
            demo = rec.demo()
            report = demo_mod.verify(demo)
            if not report["ok"]:
                raise check.Refused(409, "demo_invalid", json.dumps(report["steps"]))
            del self.sessions[(player, q.key)]
            files = {}
            for k in ("proof", "demo", "tex", "pdf"):
                (folder / paths[k]).parent.mkdir(parents=True, exist_ok=True)
            proof_bytes = s.last["file"].encode("utf-8")
            (folder / paths["proof"]).write_bytes(proof_bytes)
            demo_mod.dump(demo, folder / paths["demo"])
            demo_bytes = (folder / paths["demo"]).read_bytes()
            files["proof"] = {"path": paths["proof"], "hash": contrib.sha256(proof_bytes)}
            files["demo"] = {"path": paths["demo"], "hash": contrib.sha256(demo_bytes)}
            at = max(self.clock(), log[-1]["at"]) if log else self.clock()
            entry = contrib.append(log, player, [files["proof"]["hash"], files["demo"]["hash"]], how, "route", at,
                                   on=["sha256:" + q.card["statement_sha256"]], category=category)
            with open(log_path, "a", encoding="utf-8", newline="\n") as fh:
                fh.write(json.dumps(entry, sort_keys=True, ensure_ascii=False) + "\n")
            files["log"] = {"path": paths["log"], "entry": entry["hash"], "seq": entry["seq"]}
            w = self.writeup_record(q, player, notes, s.last, entry, files)
            tex_bytes = render_writeup(w).encode("utf-8")
            (folder / paths["tex"]).write_bytes(tex_bytes)
            files["tex"] = {"path": paths["tex"], "hash": contrib.sha256(tex_bytes)}
        epoch = int(datetime.datetime.strptime(entry["at"], "%Y-%m-%dT%H:%M:%SZ")
                    .replace(tzinfo=datetime.timezone.utc).timestamp())
        with self.render_lock:
            ok, detail = (False, notes_error) if notes_error else self.tex_runner(folder / paths["tex"],
                                                                                folder / paths["pdf"], epoch)
        files["pdf"] = {"path": paths["pdf"], "hash": contrib.sha256((folder / paths["pdf"]).read_bytes())} if ok \
            else None
        out = {"player": player, "quest": q.key, "category": category, "log_entry": entry, "files": files,
               "demo": files["demo"]["path"], "writeup_tex": files["tex"]["path"],
               "writeup_pdf": files["pdf"]["path"] if ok else None}
        if not ok:
            out["writeup_error"] = detail
        return out

    def writeup_record(self, q: check.Quest, player: str, notes: str, last: dict, entry: dict, files: dict) -> dict:
        """The `mathrpg-writeup/1` record (writeup-1.md §2): everything the .tex is made from."""
        s, p = q.card["statement_span"], q.card["proof_span"]
        raw = q.source.encode("utf-8")
        statement = raw[s["byte_start"]:s["byte_end"]].decode("utf-8")
        declaration = raw[s["byte_start"]:p["byte_start"]].decode("utf-8") + last["proof"]
        env = self.health()["environments"].get(q.environment, {})
        bp = q.card.get("blueprint")
        return {"format": WRITEUP, "title": q.name, "who": player, "at": entry["at"], "category": entry["category"],
                "file": q.file, "statement_lean": statement, "declaration": declaration, "notes": notes,
                "blueprint": {"label": bp.get("label"), "latex": bp["latex"]}
                if isinstance(bp, dict) and bp.get("latex") else None,
                "verification": {"quest": q.key, "lean": env.get("toolchain") or "not reported by the provider",
                                 "environment": q.environment, "pin": self.pin(q),
                                 "axioms": list(last["verdict"]["axioms"]),
                                 "statement_hash": "sha256:" + q.card["statement_sha256"],
                                 "proof_path": files["proof"]["path"], "proof_hash": files["proof"]["hash"],
                                 "demo_path": files["demo"]["path"], "demo_hash": files["demo"]["hash"],
                                 "log_entry_hash": entry["hash"],
                                 "log_entry": f"{files['log']['path']} entry {entry['seq']}, {entry['at']}"}}

    # -------------------------------------------------------------------------------------------- the journal
    def journal(self, player: str) -> dict:
        """The player's saved proofs, each with its files, hashes and whether they verify (writeup-1.md §4)."""
        folder = self.play_data / player
        log_path = folder / "log.jsonl"
        log = contrib.load(log_path) if log_path.is_file() else []
        problems = contrib.verify(log)
        view = {} if problems else {e["hash"]: e for _, e in contrib.effective(log)[0]}
        by_proof = {}
        for e in view.values():
            for h in e["what"]:
                by_proof.setdefault(h, e)
        proofs = []
        for f in sorted((folder / "proofs").rglob("*.lean")) if (folder / "proofs").is_dir() else []:
            rel = f.relative_to(folder / "proofs").as_posix()[:-len(".lean")]
            world, _, name = rel.partition("/")
            base = f"{world}/{name}"
            item = {"quest": base, "files": {}}
            for k, path in (("proof", f"proofs/{base}.lean"), ("demo", f"{base}.demo.json"), ("tex", f"{base}.tex"),
                            ("pdf", f"{base}.pdf")):
                p = folder / path
                item["files"][k] = {"path": path, "hash": contrib.sha256(p.read_bytes())} if p.is_file() else None
            e = by_proof.get(item["files"]["proof"]["hash"])
            demo_ok = False
            demo = None
            if item["files"]["demo"]:
                try:
                    demo = demo_mod.load(folder / item["files"]["demo"]["path"])
                    demo_ok = demo_mod.verify(demo)["ok"]
                except (OSError, ValueError):
                    demo_ok = False
            item["log_entry"] = None if e is None else {"seq": e["seq"], "hash": e["hash"], "at": e["at"],
                                                        "category": contrib.category_of(e),
                                                        "retracted": e["retracted"]}
            item["verified"] = {"log": not problems, "in_log": e is not None,
                                "demo": demo_ok and e is not None and item["files"]["demo"]["hash"] in e["what"]}
            item["witness_at"] = demo["witnesses"][-1]["at"] if item["verified"]["demo"] else None
            item["attachments"] = []
            if item["verified"]["demo"]:
                for event in demo["events"]:
                    if event["type"] != "read" or not event["path"].startswith(media.ATTACHMENTS):
                        continue
                    path = event["path"]
                    artifact = self.journal_file(player, path)
                    item["attachments"].append({"path": path, "hash": event["content"],
                                                "verified": artifact is not None and
                                                contrib.sha256(artifact.read_bytes()) == event["content"]})
            proofs.append(item)
        return {"player": player, "log": {"path": "log.jsonl", "entries": len(log), "ok": not problems,
                                          "problems": problems}, "proofs": proofs}

    def journal_file(self, player: str, rel: str) -> Path | None:
        base = (self.play_data / player).resolve()
        p = (base / rel).resolve()
        if base not in p.parents or not p.is_file() or p.suffix not in TYPES:
            return None
        return p


TYPES = {".pdf": "application/pdf", ".json": "application/json", ".jsonl": "application/jsonl",
         ".tex": "text/x-tex; charset=utf-8", ".lean": "text/plain; charset=utf-8",
         ".svg": "image/svg+xml", ".mp4": "video/mp4"}


def make_handler(provider: SavingProvider):
    base = play.make_handler(provider)

    class Handler(base):
        def _query(self) -> dict:
            from urllib.parse import parse_qs, urlsplit
            return {k: v[-1] for k, v in parse_qs(urlsplit(self.path).query).items()}

        def _route(self, method: str) -> None:
            from urllib.parse import unquote

            path = self.path.split("?", 1)[0]
            try:
                if method == "POST" and path in ("/api/notes/render", "/api/video"):
                    kind = "video" if path == "/api/video" else "notes"
                    return self._send(202, provider.submit_media(kind, self._body()))
                if method == "GET" and path.startswith("/api/media/"):
                    jid, _, name = path[len("/api/media/"):].partition("/")
                    name = unquote(name)
                    data = provider.media.file(_member(self._query().get("player")), jid, name)
                    if data is None:
                        return self._send(404, {"error": "not_found", "detail": path})
                    return self._send(200, media.encoded_file(name, data))
                if method == "POST" and path == "/api/save":
                    return self._send(200, provider.save(self._body()))
                if method == "GET" and path == "/api/journal":
                    return self._send(200, provider.journal(_member(self._query().get("player"))))
                if method == "GET" and path.startswith("/api/journal/file/"):
                    f = provider.journal_file(_member(self._query().get("player")),
                                              unquote(path[len("/api/journal/file/"):]))
                    if f is None:
                        return self._send(404, {"error": "not_found", "detail": path})
                    data = f.read_bytes()
                    if self._query().get("encoding") == "base64":
                        return self._send(200, media.encoded_file(f.name, data))
                    self.send_response(200)
                    self.send_header("Content-Type", TYPES[f.suffix])
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                    return None
            except check.Refused as r:
                return self._send(r.status, {"error": r.code, "detail": r.detail})
            return super()._route(method)
    return Handler


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data", type=Path, required=True, help="folder with worlds.json, sources and cards")
    ap.add_argument("--port", type=int, default=8801)
    ap.add_argument("--state", type=Path, default=Path.home() / ".mathrpg-play",
                    help="where the witnesses this provider gave are kept")
    ap.add_argument("--play-data", type=Path, default=ROOT / "play-data", help="the players' saved files")
    args = ap.parse_args(argv)
    provider = SavingProvider(args.data, args.state, play_data=args.play_data)
    h = provider.health(fresh=True)
    print(f"check provider with saving on http://127.0.0.1:{args.port}/api/health; {len(provider.quests)} quests; "
          f"isolation {h['isolation']}; play data {args.play_data}", flush=True)
    with ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(provider)) as server:
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())

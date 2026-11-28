"""Notes and video jobs for the saving provider."""
from base64 import b64encode
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
import uuid

import check
import play
from contrib import sha256
from video import render

SCENES = render.world_scenes
MAX_TEX_BYTES = 200_000
MAX_PAGES = 20
MAX_JOB_BYTES = 24_000_000
MAX_CACHE_BYTES = 96_000_000
MAX_ATTACHMENTS = 20
ATTACHMENTS = "attachments/"
TYPES = {".pdf": "application/pdf", ".svg": "image/svg+xml", ".mp4": "video/mp4",
         ".json": "application/json", ".jsonl": "application/jsonl", ".lean": "text/plain", ".tex": "text/plain"}
NOTES_COMMANDS = SCENES.TEX_COMMANDS | set(r"""
    \\ \[ \] \( \) \par \noindent \emph \textit \textnormal \section \subsection
    \begin \end \item \newpage \displaystyle \sum \prod \int \lim \sin \cos \log
    \infty \alpha \beta \gamma \pi \theta \lambda \mu \sigma \partial \nabla \mathcal
    \subset \subseteq \cap \cup \land \lor \Rightarrow \Leftrightarrow \neq \leq \geq
    \textsf \underline \ldots \subsubsection \title \author \date \maketitle \qed
""".split())
# amsthm's theorem-like environments are declared by the provider's own prefix (the notes cannot define them).
THEOREMS = ("theorem", "lemma", "proposition", "corollary", "definition", "example", "remark",
            "conjecture", "claim", "exercise")
UPRIGHT = {"definition", "example", "remark", "exercise"}   # amsthm's definition style; the rest are italic
NOTES_ENVIRONMENTS = {"equation", "equation*", "align", "align*", "aligned", "gather", "gather*",
                      "cases", "itemize", "enumerate", "displaymath", "pmatrix", "bmatrix", "matrix",
                      "proof", *THEOREMS}
NOTES_PREFIX = ("\\documentclass{article}\n\\usepackage{amsmath,amssymb,amsthm}\n"
                + "".join(f"\\theoremstyle{{{'definition' if name in UPRIGHT else 'plain'}}}"
                          f"\\newtheorem{{{name}}}{{{name.capitalize()}}}\n" for name in THEOREMS)
                + "\\begin{document}\n")
LINE_ERROR = re.compile(r"(?:^|[\r\n])\./notes\.tex:(\d+):\s*([^\r\n]+)")


def validate_notes(tex):
    if not isinstance(tex, str):
        raise ValueError("notes must be a LaTeX fragment")
    tex = tex.replace("\r\n", "\n").replace("\r", "\n")
    try:
        size = len(tex.encode("utf-8"))
    except UnicodeEncodeError:
        raise ValueError("notes must be UTF-8 text") from None
    if size > MAX_TEX_BYTES:
        raise check.Refused(413, "too_large", "notes exceed 200,000 bytes")
    if "^^" in tex or any(not c.isprintable() and c not in "\n\r\t" for c in tex):
        raise ValueError("notes contain forbidden character notation")
    # Scan commands even inside comments. Only the provider can set up the document or load packages.
    for match in SCENES.TEX_TOKEN.finditer(tex):
        token = match[0]
        if token.startswith("\\") and token not in NOTES_COMMANDS:
            raise ValueError(f"line {tex.count(chr(10), 0, match.start()) + 1}: forbidden TeX command {token}")
        if token in (r"\begin", r"\end"):
            env = re.match(r"\{([a-z]+\*?)\}", tex[match.end():])
            if not env or env[1] not in NOTES_ENVIRONMENTS:
                raise ValueError(f"line {tex.count(chr(10), 0, match.start()) + 1}: unsupported TeX environment")
    return tex


def notes_files(tex, work):
    source = work / "notes.tex"
    source.write_text(NOTES_PREFIX + tex + "\n\\end{document}\n", encoding="utf-8")
    pdflatex = shutil.which("pdflatex")
    if pdflatex is None:
        raise RuntimeError("pdflatex is not installed")
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(work),
           "openin_any": "p", "openout_any": "p", "shell_escape": "f"}
    def compile_tex(*flags):
        return subprocess.run(
            [pdflatex, "-no-shell-escape", "-interaction=nonstopmode", "-halt-on-error",
             "-file-line-error", *flags, source.name],
            cwd=work, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", timeout=120,
        )

    result = compile_tex()
    pdf = work / "notes.pdf"
    if result.returncode or not pdf.is_file():
        log = result.stdout + result.stderr
        lines = tex.count("\n") + 1
        messages = [{"line": min(lines, max(1, int(line) - NOTES_PREFIX.count("\n"))),
                     "severity": "error", "text": message} for line, message in LINE_ERROR.findall(log)]
        detail = "TeX did not produce a page." if "No pages of output" in log else "pdfLaTeX could not render the notes."
        return [], messages, detail
    converter = shutil.which("pdftocairo")
    if converter:
        # pdftocairo emits one SVG per invocation. Ask for a single page and stop at end of document.
        for page in range(1, MAX_PAGES + 2):
            output = work / f"page-{page:02d}.svg"
            converted = subprocess.run(
                [converter, "-svg", "-f", str(page), "-l", str(page), pdf.name, output.name],
                cwd=work, env=env, capture_output=True, timeout=15,
            )
            if converted.returncode:
                if page > 1 and b"Wrong page range" in converted.stderr:
                    break
                raise RuntimeError("pdftocairo could not convert the notes PDF")
    elif converter := shutil.which("dvisvgm"):
        # The PDF backend needs a compatible Ghostscript or mutool. DVI works without either.
        if compile_tex("-output-format=dvi").returncode:
            raise RuntimeError("pdfLaTeX could not produce DVI for the SVG preview")
        subprocess.run([converter, f"--page=1-{MAX_PAGES + 1}", "--bbox=papersize",
                        "--output=page-%2p.svg", "notes.dvi"],
                       cwd=work, env=env, stdin=subprocess.DEVNULL, capture_output=True, check=True, timeout=60)
    else:
        return [pdf], [{"line": None, "severity": "warning", "text": "SVG preview requires pdftocairo or dvisvgm."}], None
    pages = sorted(work.glob("page-*.svg"))
    if not pages or len(pages) > MAX_PAGES:
        raise RuntimeError(f"notes preview must have 1 to {MAX_PAGES} pages")
    return [pdf, *pages], [], None


def run_media(kind, payload, work):
    if kind == "notes":
        return notes_files(payload, work)
    source = work / "scene.json"
    source.write_bytes(payload)
    return render.render(source, work), [], None


def scene_base(title, source, data):
    digest = sha256(data).removeprefix("sha256:")
    return {"spec": "mathrpg-scene/1", "id": "scene", "layer": "V0", "seed": digest[:16],
            "banner": render.BANNER, "title": title, "sources": [{"path": source, "sha256": digest}]}


def card_scene(quest):
    statement = quest.card["statement_lean"]
    spec = scene_base(quest.name, quest.file, quest.source)
    spec["steps"] = [
        {"op": "title", "at": "0", "text": quest.name, "subtitle": quest.world},
        {"op": "statement", "at": "2", "text": statement, "label": "Lean statement"},
    ]
    return spec


def replay_scene(quest, demo):
    title = f"Proof replay · {quest.name}"
    spec = scene_base(title, "demo.json", json.dumps(demo, ensure_ascii=False, sort_keys=True))
    steps = [{"op": "title", "at": "0", "text": title, "subtitle": quest.world}]
    for i, event in enumerate(demo["events"][-20:], 1):
        if event["type"] == "edit":
            body = "".join(line for h in event["diff"] for line in h["add"]).strip()
            label = "Proof edit"
        elif event["type"] == "check":
            verdict = event["verdict"]
            label = "Lean check"
            body = "Accepted" if verdict and verdict["accepted"] else "Rejected" if verdict else "Check failed"
        else:
            continue
        steps.append({"op": "statement", "at": str(2 * i), "text": body[:1200] or "(lines removed)", "label": label})
    spec["steps"] = steps
    return spec


def encoded_file(name, data):
    return {"name": name, "type": TYPES[Path(name).suffix], "base64": b64encode(data).decode("ascii")}


class MediaJobs:
    def __init__(self, provider, runner):
        self.provider = provider
        self.runner = runner

    def submit(self, kind, player, quest, payload):
        p = self.provider
        with p.lock:
            p._prune()
            if len(p.order) >= play.MAX_QUEUE:
                raise check.Refused(429, "queue_full", "too many jobs are waiting")
            jid = uuid.uuid4().hex
            p.jobs[jid] = {"job": jid, "kind": kind, "state": "queued", "files": [], "messages": [],
                           "seconds": None, "limit": None, "_done_at": None,
                           "_payload": {"_media": kind, "data": payload}, "_owner": (player, quest)}
            p.order.append(jid)
            p.lock.notify()
            return {"job": jid, "position": len(p.order) - 1 + bool(p.current)}

    def run(self, kind, payload):
        start = time.monotonic()
        try:
            with tempfile.TemporaryDirectory(prefix="mathrpg-media-") as tmp:
                paths, messages, detail = self.runner(kind, payload, Path(tmp))
                if sum(path.stat().st_size for path in paths) > MAX_JOB_BYTES:
                    raise RuntimeError("render output exceeded 24 MB")
                files = {path.name: path.read_bytes() for path in paths}
        except subprocess.TimeoutExpired:
            return 124, {}
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
            return 1, {"error": "render_failed", "detail": str(error)}
        return (1 if detail else 0), {"seconds": round(time.monotonic() - start, 3),
                                      "messages": messages, "detail": detail, "_files": files}

    def finish(self, job, code, result):
        job["_done_at"] = time.time()
        if job.get("_cancel"):
            job["state"] = "cancelled"
            return
        if code == 124:
            job.update(state="failed", limit="time")
            return
        job.update({key: value for key, value in result.items() if not key.startswith("_")})
        job["state"] = "failed" if code else "done"
        files = result.get("_files", {})
        if code or not files:
            return
        cache_size = sum(len(data) for j in self.provider.jobs.values() for data in j.get("_files", {}).values())
        if cache_size + sum(map(len, files.values())) > MAX_CACHE_BYTES:
            job.update(state="failed", error="media_cache_full", detail="The preview cache is full.")
            return
        job["_files"] = files
        job["files"] = [{"name": name, "hash": sha256(data), "type": TYPES[Path(name).suffix]} for name, data in files.items()]

    def file(self, player, jid, name):
        p = self.provider
        with p.lock:
            p._prune()
            job = p.jobs.get(jid)
            if job and job.get("_owner", (None,))[0] == player:
                return job.get("_files", {}).get(name)
        return None

    def attachments(self, player, quest, ids):
        if not isinstance(ids, list) or len(ids) > MAX_ATTACHMENTS or not all(isinstance(i, str) for i in ids):
            raise check.Refused(400, "bad_request", f"media_jobs must list at most {MAX_ATTACHMENTS} job ids")
        self.provider._prune()
        result = {}
        for jid in dict.fromkeys(ids):
            job = self.provider.jobs.get(jid)
            if not job or job.get("_owner") != (player, quest) or job["state"] != "done":
                raise check.Refused(409, "media_not_ready", "A selected render is unavailable. Render it again before saving.")
            for name, data in job.get("_files", {}).items():
                result[f"{ATTACHMENTS}{jid}/{name}"] = data
        return result

"""MR-0059: sending a proof upstream (design/game-shell.md §6, play-api-1 §8). Standard library and git only.

The saving provider of server/save.py, extended for outside projects (FLT):
    python3 -I -B server/upstream.py --data DATA [--port 8801] [--play-data play-data]

`POST /api/upstream/patch` turns a saved, accepted proof into
- a `git format-patch` against the project's pin that changes the quest's proof and nothing else, authored by the
  name and e-mail the player typed into this request (no git configuration is read: system and global config are
  switched off, HOME is a fresh temporary folder);
- a pull-request text made from data (the card, the saved demo, the log entry and the provider's health);
- the freshness of the quest at the newest commit of the local mirror: `still_open`, `closed_upstream`, `moved` or
  `patch_does_not_apply`.
`POST /api/upstream/freshness` answers the freshness alone.

**Never posts.** Nothing here opens a network connection: the mirror must be a local folder, git's transports are
switched off except `file`, and nothing is pushed. The player opens the pull request themself, under their own
account, after reading the project's contributing guide.

A world sends upstream when worlds.json gives it an `upstream` object:
    "flt": {"environment": "flt", "source": "...", "cards": "...",
            "upstream": {"mirror": "<local git folder>", "ref": "HEAD", "pin": "<commit>",
                         "repository": "https://github.com/...", "contributing_url": "https://..."}}
`pin` and `repository` default to the card's `project`; `ref` is the mirror's newest commit to compare with.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from http.server import ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import check  # noqa: E402
import save  # noqa: E402

contrib, demo_mod, quests = save.contrib, save.demo_mod, check.quests

PR_FORMAT = "mathrpg-upstream-pr/1"
GIT_TIMEOUT = 300
OUTCOMES = {"still_open": "still open", "closed_upstream": "closed upstream", "moved": "moved",
            "patch_does_not_apply": "the patch does not apply"}
CATEGORY_LABELS = {"human": "Human", "ai-assisted": "AI-assisted", "automated": "Automated"}
NAME_RE = re.compile(r"[^\x00-\x1f<>\x7f]{1,200}")
EMAIL_RE = re.compile(r"[^\s<>@\x00-\x1f\x7f]{1,64}@[^\s<>@\x00-\x1f\x7f]{1,190}")
URL_RE = re.compile(r"https?://[^\s<>()\[\]`]{1,500}")
COMMIT_RE = re.compile(r"[0-9a-f]{7,40}")
NEVER_POSTED = ("MathRPG did not post, push or open anything. The player submits this pull request themself, under "
                "their own account, following the project's contributing guide.")


# --------------------------------------------------------------------------------------------------------- git

def _git_env(home: str, extra: dict | None = None) -> dict:
    """No system or global configuration, no prompts, no hooks from anywhere: only what this module passes."""
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": home, "XDG_CONFIG_HOME": home,
           "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C",
           "GIT_ALLOW_PROTOCOL": "file"}
    env.update(extra or {})
    return env


GIT_OPTS = ["-c", "protocol.allow=never", "-c", "protocol.file.allow=always", "-c", "core.hooksPath=" + os.devnull,
            "-c", "gc.auto=0", "-c", "core.autocrlf=false", "-c", "commit.gpgsign=false"]


def git(repo: Path, *args: str, home: str, extra_env: dict | None = None, input: bytes | None = None,
        check_ok: bool = True) -> subprocess.CompletedProcess:
    r = subprocess.run(["git", *GIT_OPTS, "-C", str(repo), *args], input=input, capture_output=True,
                       env=_git_env(home, extra_env), timeout=GIT_TIMEOUT, stdin=None if input is not None
                       else subprocess.DEVNULL)
    if check_ok and r.returncode != 0:
        raise check.Refused(409, "git_failed", f"git {args[0]}: " + r.stderr.decode("utf-8", "replace")[-500:])
    return r


def _out(r: subprocess.CompletedProcess) -> str:
    return r.stdout.decode("utf-8").strip()


class Mirror:
    """A throw-away clone of the local mirror (objects shared, nothing checked out): new objects are written here,
    never into the player's mirror."""

    def __init__(self, mirror: Path):
        self.mirror = mirror
        self._tmp = tempfile.TemporaryDirectory(prefix="mathrpg-upstream-")
        self.home = self._tmp.name
        self.repo = Path(self._tmp.name) / "repo"

    def __enter__(self) -> "Mirror":
        r = subprocess.run(["git", *GIT_OPTS, "clone", "--quiet", "--shared", "--no-checkout", "--no-tags",
                            str(self.mirror), str(self.repo)], capture_output=True, env=_git_env(self.home),
                           stdin=subprocess.DEVNULL, timeout=GIT_TIMEOUT)
        if r.returncode != 0:
            self._tmp.cleanup()
            raise check.Refused(503, "mirror_missing", "the local mirror cannot be read: "
                                + r.stderr.decode("utf-8", "replace")[-300:])
        return self

    def __exit__(self, *exc) -> None:
        self._tmp.cleanup()

    def g(self, *args, **kw) -> subprocess.CompletedProcess:
        return git(self.repo, *args, home=self.home, **kw)

    def commit_of(self, ref: str, where: Path | None = None) -> str | None:
        """The full commit id of `ref`; `where` = the mirror itself (its own branches and HEAD), else this clone."""
        repo = where or self.repo
        r = git(repo, "rev-parse", "--verify", "--quiet", ref + "^{commit}", home=self.home, check_ok=False)
        return _out(r) if r.returncode == 0 else None

    def show(self, commit: str, path: str) -> str | None:
        r = self.g("show", f"{commit}:{path}", check_ok=False)
        return r.stdout.decode("utf-8") if r.returncode == 0 else None

    def files_naming(self, commit: str, word: str) -> list[str]:
        r = self.g("grep", "-l", "-F", "-e", word, commit, "--", "*.lean", check_ok=False)
        prefix = commit + ":"
        return sorted(x[len(prefix):] if x.startswith(prefix) else x
                      for x in r.stdout.decode("utf-8").splitlines() if x)

    def commit_file(self, parent: str, path: str, data: bytes, message: str, author: tuple[str, str],
                    date: str) -> str:
        """A commit on `parent` with `path` replaced by `data`, through a temporary index (no checkout)."""
        mode = _out(self.g("ls-tree", parent, "--", path)).split(" ", 1)[0] or "100644"
        blob = _out(self.g("hash-object", "-w", "--stdin", input=data))
        index = {"GIT_INDEX_FILE": str(Path(self.home) / "index")}
        self.g("read-tree", parent, extra_env=index)
        self.g("update-index", "--cacheinfo", f"{mode},{blob},{path}", extra_env=index)
        tree = _out(self.g("write-tree", extra_env=index))
        who = {"GIT_AUTHOR_NAME": author[0], "GIT_AUTHOR_EMAIL": author[1], "GIT_AUTHOR_DATE": date,
               "GIT_COMMITTER_NAME": author[0], "GIT_COMMITTER_EMAIL": author[1], "GIT_COMMITTER_DATE": date}
        return _out(self.g("commit-tree", tree, "-p", parent, "-F", "-", input=message.encode("utf-8"),
                           extra_env=who))

    def format_patch(self, commit: str) -> str:
        return self.g("format-patch", "-1", "--stdout", "--no-signature", "--no-numbered", "--encoding=UTF-8",
                      commit).stdout.decode("utf-8")

    def applies(self, commit: str, patch: str) -> tuple[bool, str]:
        index = {"GIT_INDEX_FILE": str(Path(self.home) / "index-check")}
        self.g("read-tree", commit, extra_env=index)
        r = self.g("apply", "--check", "--cached", "-", input=patch.encode("utf-8"), extra_env=index, check_ok=False)
        return r.returncode == 0, r.stderr.decode("utf-8", "replace").strip()[-500:]


# --------------------------------------------------------------------------------------------------- pure parts

def proof_from_file(q: check.Quest, saved: str) -> str:
    """The proof text in a saved file, after checking that everything else is the quest's source byte for byte."""
    raw, p = q.source.encode("utf-8"), q.card["proof_span"]
    before, after = raw[:p["byte_start"]], raw[p["byte_end"]:]
    data = saved.encode("utf-8")
    if not after.endswith(b"\n") and data.endswith(after + b"\n"):
        data = data[:-1]                    # check.rebuild ended the file with a newline the source did not have
    if not (data.startswith(before) and data.endswith(after) and len(data) >= len(before) + len(after)):
        raise check.Refused(409, "not_the_proof_only", "the saved file differs from the quest's source outside the "
                                                       "proof")
    return data[len(before):len(data) - len(after)].decode("utf-8")


def with_proof(text: str, decl: dict, proof: str) -> str:
    raw, p = text.encode("utf-8"), decl["proof_span"]
    return (raw[:p["byte_start"]] + proof.encode("utf-8") + raw[p["byte_end"]:]).decode("utf-8")


def author_of(body: dict) -> tuple[str, str]:
    """The author exactly as the player typed it into this request; nothing is looked up anywhere else."""
    name, email = body.get("author_name"), body.get("author_email")
    if not isinstance(name, str) or not NAME_RE.fullmatch(name) or not name.strip():
        raise check.Refused(400, "bad_request", "author_name must be typed in: 1-200 characters, no <, > or newline")
    if not isinstance(email, str) or not EMAIL_RE.fullmatch(email):
        raise check.Refused(400, "bad_request", "author_email must be typed in: an address like name@example.org")
    return name.strip(), email


def commit_message(q: check.Quest) -> str:
    short = q.name.rsplit(".", 1)[-1]
    return f"Prove {short}\n\nFill in the proof of `{q.name}` in {q.file}.\n"


def pr_record(q: check.Quest, upstream: dict, saved: dict, freshness: dict | None, writeup_url: str | None) -> dict:
    """Everything the pull-request text is made from (`mathrpg-upstream-pr/1`)."""
    unlocks = q.card.get("unlocks") or {}
    bp = q.card.get("blueprint")
    project = q.card.get("project") or {}
    return {"format": PR_FORMAT, "name": q.name, "file": q.file, "line_start": q.card.get("line_start"),
            "statement_lean": q.card["statement_lean"], "statement_sha256": q.card["statement_sha256"],
            "blueprint_label": bp.get("label") if isinstance(bp, dict) else None,
            "quest": q.key, "file_url": project.get("file_url"),
            "impact": unlocks.get("impact"), "waiting_quests": list(unlocks.get("waiting_quests") or []),
            "critical_path_position": unlocks.get("critical_path_position"),
            "repository": upstream["repository"], "pin": upstream["pin"],
            "category": saved["category"], "how": saved["how"],
            "lean": saved["lean"], "environment": q.environment, "axioms": saved["axioms"],
            "log_entry_hash": saved["log_entry_hash"], "demo_hash": saved["demo_hash"],
            "writeup_url": writeup_url, "contributing_url": upstream["contributing_url"],
            "freshness": None if freshness is None else {k: freshness[k] for k in ("outcome", "label", "newest",
                                                                                     "behind")}}


def render_pr(r: dict) -> str:
    """The pull-request text (Markdown) from a `mathrpg-upstream-pr/1` record. Same record, same bytes."""
    if r.get("format") != PR_FORMAT:
        raise ValueError("not a mathrpg-upstream-pr/1 record")
    short = r["name"].rsplit(".", 1)[-1]
    where = f"{r['file']}" + (f", line {r['line_start']}" if r.get("line_start") else "")
    if r.get("file_url"):
        where = f"[{where}]({r['file_url']})"
    out = [f"# Prove `{short}`", "", "## What is proved", "",
           f"`{r['name']}`" + (f" (blueprint `{r['blueprint_label']}`)" if r.get("blueprint_label") else "")
           + f", in {where} at `{r['pin'][:12]}`:", "", "```lean", r["statement_lean"].rstrip("\n"), "```", "",
           "The statement is unchanged; this patch replaces the `sorry` in its proof and changes nothing else.", "",
           "## What it closes", ""]
    if r.get("impact") is not None:
        out.append(f"- Impact on the dependency graph: {r['impact']}.")
    waiting = r.get("waiting_quests") or []
    out.append("- Waiting on it: " + (", ".join(f"`{w}`" for w in waiting) if waiting else "no other open quest")
               + ".")
    if r.get("critical_path_position") is not None:
        out.append(f"- Position on the critical path: {r['critical_path_position']}.")
    out += ["- No issue number is claimed here; please link the issue that tracks this declaration if there is one.",
            "", "## Run category", ""]
    label = CATEGORY_LABELS.get(r["category"], r["category"])
    how = r.get("how") or {}
    extra = [f"{k}: {how[k]}" for k in ("model", "version", "note") if how.get(k)]
    out += [f"{label}" + (f" ({'; '.join(extra)})" if extra else "") + ", as declared by the author.", "",
            "## Check summary", "",
            f"- Lean: {r['lean']} (environment `{r['environment']}`), at the pin `{r['pin']}`.",
            "- Axioms of the target: " + (", ".join(f"`{a}`" for a in r["axioms"]) or "none") + ".",
            "- The file compiles, the target uses no `sorry`, and its statement bytes are the pin's "
            f"(sha256 `{r['statement_sha256'][:16]}…`).",
            f"- Record: log entry `{r['log_entry_hash']}`, demo `{r['demo_hash']}`.",
            "- Checked by Lean on the author's check provider; the project's own CI is the check that counts."]
    f = r.get("freshness")
    if f:
        same = f["behind"] == 0
        out.append(f"- At the newest commit the author had (`{f['newest'][:12]}`"
                   + ("" if same else f", {f['behind']} commits after the pin") + f"): {f['label']}.")
    if r.get("writeup_url"):
        out += ["", "## Write-up", "", f"The author's write-up (notes and a verification appendix): {r['writeup_url']}"]
    out += ["", "---", "", NEVER_POSTED + f" Contributing guide: {r['contributing_url']}", ""]
    return "\n".join(out)


# --------------------------------------------------------------------------------------------------- the provider

class UpstreamProvider(save.SavingProvider):
    def upstream(self, q: check.Quest) -> dict:
        w = self.worlds.get(q.world, {})
        u = w.get("upstream")
        if not isinstance(u, dict):
            raise check.Refused(404, "no_upstream", f"world {q.world!r} has no upstream project")
        project = q.card.get("project") or {}
        pin = u.get("pin") or project.get("commit")
        repository = u.get("repository") or project.get("repository")
        mirror = u.get("mirror")
        if not isinstance(pin, str) or not COMMIT_RE.fullmatch(pin) or not repository:
            raise check.Refused(503, "no_pin", f"world {q.world!r} records no pinned commit or repository")
        # "host:path" is git's remote syntax; a one-letter drive (C:\...) is a local Windows path (integration fix)
        if not isinstance(mirror, str) or "://" in mirror or re.match(r"^[^/\\]{2,}:", mirror):
            raise check.Refused(503, "mirror_missing", "the mirror must be a local folder, never a URL")
        path = Path(self.data) / mirror
        if not path.is_dir():
            raise check.Refused(503, "mirror_missing", f"the local mirror of {q.world!r} is not there")
        return {"mirror": path, "ref": u.get("ref") or "HEAD", "pin": pin, "repository": repository,
                "contributing_url": u.get("contributing_url") or repository}

    def saved(self, q: check.Quest, player: str) -> dict:
        """The player's saved proof of q, verified against their log: file, category and the accepted check."""
        paths = self.quest_paths(q)
        folder = self.play_data / player
        item = next((p for p in self.journal(player)["proofs"] if p["quest"] == q.key), None)
        if item is None:
            raise check.Refused(409, "not_saved", f"{q.key} has no saved proof for {player}; save it first")
        if not (item["verified"]["log"] and item["verified"]["in_log"] and item["verified"]["demo"]):
            raise check.Refused(409, "not_verified", "the saved proof, its demo or the log do not verify")
        if item["log_entry"]["retracted"]:
            raise check.Refused(409, "retracted", "this proof was retracted in the log")
        demo = demo_mod.load(folder / paths["demo"])
        checks = [e for e in demo["events"] if e.get("type") == "check"]
        if not checks or not (checks[-1].get("verdict") or {}).get("accepted"):
            raise check.Refused(409, "not_accepted", "the demo's last check is not accepted")
        log = contrib.load(folder / "log.jsonl")
        entry = next(e for e in log if e["hash"] == item["log_entry"]["hash"])
        env = self.health()["environments"].get(q.environment, {})
        return {"file": (folder / paths["proof"]).read_bytes().decode("utf-8"), "category": item["log_entry"]["category"],
                "how": entry.get("how") or {}, "at": entry["at"], "axioms": list(checks[-1]["verdict"]["axioms"]),
                "lean": env.get("toolchain") or "not reported by the provider",
                "log_entry_hash": entry["hash"], "demo_hash": item["files"]["demo"]["hash"]}

    def _quest(self, body: dict) -> check.Quest:
        key = body.get("quest")
        q = self.quests.get(key) if isinstance(key, str) else None
        if q is None:
            raise check.Refused(404, "no_such_quest", f"unknown quest {key!r}")
        return q

    # ------------------------------------------------------------------------------------------ freshness
    def _freshness(self, m: Mirror, q: check.Quest, u: dict, pin: str, patch: str | None) -> dict:
        newest = m.commit_of(u["ref"], where=u["mirror"])
        if newest is None:
            raise check.Refused(503, "mirror_missing", f"{u['ref']!r} is not a commit in the mirror")
        behind = int(_out(m.g("rev-list", "--count", f"{pin}..{newest}")))
        res = {"pin": pin, "newest": newest, "ref": u["ref"], "behind": behind, "pin_is_old": behind > 0,
               "file": q.file, "detail": ""}
        found, where = None, None
        text = m.show(newest, q.file)
        if text is not None:
            found = quests.find_declaration(quests.normalise(text), q.name)
            where = q.file if found else None
        if found is None:
            for f in m.files_naming(newest, q.name.rsplit(".", 1)[-1]):
                t = m.show(newest, f)
                d = quests.find_declaration(quests.normalise(t), q.name) if t is not None else None
                if d is not None:
                    found, where, text = d, f, t
                    break
        res["found_in"] = where
        if found is None:
            return {**res, "outcome": "moved", "why": "not_found",
                    "detail": f"no declaration {q.name} in any .lean file at {newest[:12]}; it was renamed or removed"}
        if found["proof_span"] is not None and not found["proof_has_sorry"]:
            return {**res, "outcome": "closed_upstream", "why": "proved",
                    "detail": f"{q.name} has a proof without sorry in {where} at {newest[:12]}"}
        if where != q.file:
            return {**res, "outcome": "moved", "why": "file_moved",
                    "detail": f"{q.name} is now in {where} at {newest[:12]}, not in {q.file}"}
        if found["statement_sha256"] != q.card["statement_sha256"]:
            return {**res, "outcome": "moved", "why": "statement_changed",
                    "detail": f"the statement of {q.name} changed at {newest[:12]}"}
        if patch is not None:
            ok, err = m.applies(newest, patch)
            if not ok:
                return {**res, "outcome": "patch_does_not_apply", "why": "conflict",
                        "detail": f"the patch does not apply at {newest[:12]}: {err}"}
        return {**res, "outcome": "still_open", "why": "open",
                "detail": f"{q.name} still has sorry at {newest[:12]}" + (" and the patch applies"
                                                                         if patch is not None else "")}

    def _patch(self, m: Mirror, q: check.Quest, u: dict, proof: str, author: tuple[str, str], date: str) -> \
            tuple[str, str]:
        pin = m.commit_of(u["pin"])
        if pin is None:
            raise check.Refused(503, "no_pin", f"the pin {u['pin']} is not in the local mirror")
        at_pin = m.show(pin, q.file)
        if at_pin is None or at_pin != q.source:
            raise check.Refused(409, "source_not_at_pin", f"{q.file} at the pin is not the file this provider checks "
                                                         "(or it is not LF-normalised)")
        new = with_proof(at_pin, q.card, proof)
        commit = m.commit_file(pin, q.file, new.encode("utf-8"), commit_message(q), author, date)
        return pin, m.format_patch(commit)

    def freshness(self, body: dict) -> dict:
        q = self._quest(body)
        u = self.upstream(q)
        with Mirror(u["mirror"]) as m:
            pin = m.commit_of(u["pin"])
            if pin is None:
                raise check.Refused(503, "no_pin", f"the pin {u['pin']} is not in the local mirror")
            patch = None
            if body.get("player") is not None or body.get("with_patch"):
                player = save._member(body.get("player"))
                s = self.saved(q, player)
                _, patch = self._patch(m, q, u, proof_from_file(q, s["file"]), ("MathRPG check", "check@invalid"),
                                       s["at"])
            f = self._freshness(m, q, u, pin, patch)
        return {"quest": q.key, "freshness": {**f, "label": OUTCOMES[f["outcome"]]}}

    def patch(self, body: dict) -> dict:
        q = self._quest(body)
        player = save._member(body.get("player"))
        author = author_of(body)
        url = body.get("writeup_url")
        if url is not None and (not isinstance(url, str) or not URL_RE.fullmatch(url)):
            raise check.Refused(400, "bad_request", "writeup_url must be an http(s) link the player chose to share")
        u = self.upstream(q)
        s = self.saved(q, player)
        proof = proof_from_file(q, s["file"])
        with Mirror(u["mirror"]) as m:
            pin, patch = self._patch(m, q, u, proof, author, s["at"])
            f = self._freshness(m, q, u, pin, patch)
        f["label"] = OUTCOMES[f["outcome"]]
        rec = pr_record(q, {**u, "pin": pin}, s, f, url)
        text = render_pr(rec)
        folder = self.player_dir(player) / "upstream" / q.world
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{q.name}.patch").write_bytes(patch.encode("utf-8"))
        (folder / f"{q.name}.pr.md").write_bytes(text.encode("utf-8"))
        return {"quest": q.key, "player": player, "pin": pin, "repository": u["repository"],
                "patch": patch, "patch_file": f"upstream/{q.world}/{q.name}.patch",
                "pr_title": f"Prove {q.name.rsplit('.', 1)[-1]}", "pr_text": text,
                "pr_file": f"upstream/{q.world}/{q.name}.pr.md", "pr_record": rec,
                "freshness": f, "contributing_url": u["contributing_url"], "issues_url":
                (q.card.get("project") or {}).get("issues_url"), "posted": False, "note": NEVER_POSTED}


def make_handler(provider: UpstreamProvider):
    base = save.make_handler(provider)

    class Handler(base):
        def _route(self, method: str) -> None:
            path = self.path.split("?", 1)[0]
            try:
                if method == "POST" and path == "/api/upstream/patch":
                    return self._send(200, provider.patch(self._body()))
                if method == "POST" and path == "/api/upstream/freshness":
                    return self._send(200, provider.freshness(self._body()))
            except check.Refused as r:
                return self._send(r.status, {"error": r.code, "detail": r.detail})
            return super()._route(method)
    return Handler


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data", type=Path, required=True, help="folder with worlds.json, sources, cards and mirrors")
    ap.add_argument("--port", type=int, default=8801)
    ap.add_argument("--state", type=Path, default=Path.home() / ".mathrpg-play",
                    help="where the witnesses this provider gave are kept")
    ap.add_argument("--play-data", type=Path, default=ROOT / "play-data", help="the players' saved files")
    args = ap.parse_args(argv)
    provider = UpstreamProvider(args.data, args.state, play_data=args.play_data)
    h = provider.health(fresh=True)
    print(f"check provider with saving and upstream patches on http://127.0.0.1:{args.port}/api/health; "
          f"{len(provider.quests)} quests; isolation {h['isolation']}; play data {args.play_data}", flush=True)
    with ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(provider)) as server:
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())

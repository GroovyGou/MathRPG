"""mathrpg-demo/1: write and verify demo files (docs/specs/demo-1.md).

    python3 world/demo.py verify FILE.demo.json [--lean]

`Recorder` writes a demo from semantic steps; `verify` checks shape, chain, witnesses and replay, and with
`lean=True` rebuilds each final .lean file with `lake env lean` (10 minutes at most) and records its axioms.
Nothing here records keystrokes, timing or the screen; events carry no client time.
"""
import argparse
import difflib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from contrib import GENESIS, MEMBER_RE, TIME_RE, canonical, entry_hash, is_hash, sha256  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
FORMAT = "mathrpg-demo/1"
LEAN_TIMEOUT = 600   # seconds; Python's own timeout, so it works where `timeout` is not GNU coreutils (Windows)
COMMON = {"seq", "type", "prev", "hash"}
EVENT_FIELDS = {
    "read": {"path", "content"},
    "edit": {"path", "before", "after", "diff"},
    "tactic": {"path", "decl", "tactic", "ok", "before", "after", "message"},
    "encounter": {"encounter", "move", "state"},
    "ai": {"tool", "model", "version", "prompt", "response"},
    "check": {"path", "file", "state", "verdict", "goal"},     # demo-1.md §1, added in MR-0057
    "end": {"files"},
}
CHECK_STATES = ("done", "failed")
VERDICT_FIELDS = {"compiles", "sorry", "axioms", "axioms_known", "standard_axioms", "statement_ok", "accepted"}


class DemoError(ValueError):
    pass


# ---------------------------------------------------------------- diffs (demo-1.md §3)

def make_diff(old, new):
    a, b = old.splitlines(keepends=True), new.splitlines(keepends=True)
    hunks = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag != "equal":
            hunks.append({"at": i1, "del": a[i1:i2], "add": b[j1:j2]})
    return hunks


def apply_diff(old, hunks):
    """Apply hunks to old text; raise DemoError when a hunk does not match."""
    a = old.splitlines(keepends=True)
    out, pos = [], 0
    for k, h in enumerate(hunks):
        at, dele, add = h["at"], h["del"], h["add"]
        if at < pos or at + len(dele) > len(a):
            raise DemoError(f"hunk {k} out of order or out of range")
        if a[at:at + len(dele)] != dele:
            raise DemoError(f"hunk {k} does not match the file at line {at}")
        out += a[pos:at] + add
        pos = at + len(dele)
    return "".join(out + a[pos:])


# ---------------------------------------------------------------- writing

class Recorder:
    """Records one session. The server's clock comes in through `witness(at)`; nothing else is timed."""

    def __init__(self, session, who, start):
        self.state = dict(start)
        self.header = {"session": session, "who": who,
                       "start": {p: {"hash": sha256(t), "text": t} for p, t in sorted(start.items())}}
        self.events, self.witnesses = [], []

    def head(self):
        return self.events[-1]["hash"] if self.events else sha256(canonical(self.header))

    def _add(self, type_, **fields):
        if self.events and self.events[-1]["type"] == "end":
            raise DemoError("session already ended")
        e = {"seq": len(self.events), "type": type_, "prev": self.head(), **fields}
        e["hash"] = entry_hash(e)
        self.events.append(e)
        return e

    def read(self, path, text):
        return self._add("read", path=path, content=sha256(text))

    def edit(self, path, new_text):
        old = self.state.get(path)
        e = self._add("edit", path=path, before=None if old is None else sha256(old), after=sha256(new_text),
                      diff=make_diff(old or "", new_text))
        self.state[path] = new_text
        return e

    def tactic(self, path, decl, tactic, before, after, message=None):
        goal = lambda t: None if t is None else {"hash": sha256(t), "text": t}  # noqa: E731
        return self._add("tactic", path=path, decl=decl, tactic=tactic, ok=after is not None,
                         before=goal(before), after=goal(after), message=message)

    def encounter(self, encounter, move, state_hash):
        return self._add("encounter", encounter=encounter, move=move, state=state_hash)

    def ai(self, tool, model, version, prompt, response):
        return self._add("ai", tool=tool, model=model, version=version, prompt=sha256(prompt), response=sha256(response))

    def check(self, path, state, verdict, goal=None):
        """A check of the current `path` by the provider (play-api-1 §3): its state, its verdict (None when the job
        failed) and the hash of the goal text, if a goal was asked for. The checked file is the replayed state."""
        return self._add("check", path=path, file=sha256(self.state[path]), state=state, verdict=verdict,
                         goal=None if goal is None else sha256(goal))

    def end(self):
        return self._add("end", files={p: sha256(t) for p, t in sorted(self.state.items())})

    def witness(self, at):
        """The server's answer for the current head: its own time."""
        self.witnesses.append({"head": self.head(), "at": at})

    def demo(self):
        return {"format": FORMAT, "header": self.header, "events": self.events, "witnesses": self.witnesses}


def dump(demo, path):
    Path(path).write_text(json.dumps(demo, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


# ---------------------------------------------------------------- verifying

def _goal_ok(g, nullable):
    if g is None:
        return nullable
    return isinstance(g, dict) and set(g) == {"hash", "text"} and isinstance(g["text"], str) and is_hash(g["hash"])


def _event_shape(i, e):
    if not isinstance(e, dict) or e.get("type") not in EVENT_FIELDS:
        return [f"event {i}: unknown type"]
    want = COMMON | EVENT_FIELDS[e["type"]]
    if set(e) != want:
        return [f"event {i}: fields {sorted(set(e))} should be {sorted(want)}"]
    out = []
    bad = lambda what: out.append(f"event {i}: {what}")  # noqa: E731
    if not is_hash(e["prev"]) or not is_hash(e["hash"]):
        bad("prev and hash must be hashes")
    t = e["type"]
    if t in ("read", "edit", "tactic") and not (isinstance(e["path"], str) and e["path"]):
        bad("path must be a non-empty string")
    if t == "read" and not is_hash(e["content"]):
        bad("content must be a hash")
    if t == "edit":
        if not (e["before"] is None or is_hash(e["before"])) or not is_hash(e["after"]):
            bad("before/after must be hashes")
        d = e["diff"]
        if not isinstance(d, list) or not all(
                isinstance(h, dict) and set(h) == {"at", "del", "add"} and isinstance(h["at"], int)
                and all(isinstance(x, str) for x in h["del"] + h["add"]) for h in d):
            bad("diff must be a list of {at, del, add} hunks")
    if t == "tactic":
        if not all(isinstance(e[k], str) for k in ("decl", "tactic")) or not isinstance(e["ok"], bool):
            bad("decl and tactic must be strings, ok a boolean")
        if not _goal_ok(e["before"], False) or not _goal_ok(e["after"], True) or e["ok"] != (e["after"] is not None):
            bad("before/after must be goal states; after is null exactly when ok is false")
        if not (e["message"] is None or isinstance(e["message"], str)):
            bad("message must be a string or null")
    if t == "encounter" and not (isinstance(e["encounter"], str) and isinstance(e["move"], str) and is_hash(e["state"])):
        bad("encounter and move must be strings, state a hash")
    if t == "ai" and not (all(isinstance(e[k], str) and e[k] for k in ("tool", "model", "version"))
                          and is_hash(e["prompt"]) and is_hash(e["response"])):
        bad("tool, model, version must be strings; prompt and response hashes")
    if t == "check":
        if not (isinstance(e["path"], str) and e["path"]) or not is_hash(e["file"]):
            bad("path must be a non-empty string, file a hash")
        if e["state"] not in CHECK_STATES:
            bad("state must be one of " + ", ".join(CHECK_STATES))
        v = e["verdict"]
        if v is None:
            if e["state"] == "done":
                bad("a done check has a verdict")
        elif not (isinstance(v, dict) and set(v) == VERDICT_FIELDS and isinstance(v["axioms"], list)
                  and all(isinstance(a, str) for a in v["axioms"])
                  and all(isinstance(v[k], bool) for k in VERDICT_FIELDS - {"axioms"})):
            bad("verdict must be null or the play-api-1 verdict object")
        if not (e["goal"] is None or is_hash(e["goal"])):
            bad("goal must be a hash or null")
    if t == "end" and not (isinstance(e["files"], dict) and all(is_hash(v) for v in e["files"].values())):
        bad("files must map paths to hashes")
    return out


def check_shape(demo):
    if not isinstance(demo, dict) or set(demo) != {"format", "header", "events", "witnesses"}:
        return ["demo must have exactly format, header, events, witnesses"]
    out = []
    if demo["format"] != FORMAT:
        out.append(f"format must be {FORMAT}")
    h = demo["header"]
    if not isinstance(h, dict) or set(h) != {"session", "who", "start"}:
        return out + ["header must have exactly session, who, start"]
    if not isinstance(h["session"], str) or not h["session"]:
        out.append("header: session must be a non-empty string")
    if not isinstance(h["who"], str) or not MEMBER_RE.match(h["who"]):
        out.append("header: who must be a member id")
    if not isinstance(h["start"], dict) or not all(
            isinstance(f, dict) and set(f) == {"hash", "text"} and isinstance(f["text"], str) for f in h["start"].values()):
        out.append("header: start must map paths to {hash, text}")
    if not isinstance(demo["events"], list) or not demo["events"]:
        return out + ["events must be a non-empty list"]
    for i, e in enumerate(demo["events"]):
        out += _event_shape(i, e)
    w = demo["witnesses"]
    if not isinstance(w, list) or not all(
            isinstance(x, dict) and set(x) == {"head", "at"} and is_hash(x["head"])
            and isinstance(x["at"], str) and TIME_RE.match(x["at"]) for x in w):
        out.append("witnesses must be a list of {head, at} with server times")
    return out


def check_chain(demo):
    out = []
    prev = sha256(canonical(demo["header"]))
    for i, e in enumerate(demo["events"]):
        if e["seq"] != i:
            out.append(f"event {i}: seq is {e['seq']}")
        if e["prev"] != prev:
            out.append(f"event {i}: prev does not match the previous hash (reordered, inserted or removed event)")
        if e["hash"] != entry_hash(e):
            out.append(f"event {i}: hash does not match its content (tampered event)")
        prev = e["hash"]
    ends = [i for i, e in enumerate(demo["events"]) if e["type"] == "end"]
    if ends != [len(demo["events"]) - 1]:
        out.append("exactly one end event, and it must be last")
    return out


def check_witnesses(demo):
    pos = {e["hash"]: i for i, e in enumerate(demo["events"])}
    w = demo["witnesses"]
    if not w:
        return ["no witnesses: the session was never timestamped by the server"]
    out, last_i, last_at = [], -1, None
    for k, x in enumerate(w):
        i = pos.get(x["head"])
        if i is None:
            out.append(f"witness {k}: head is not in the chain (missing witnessed event)")
            continue
        if i <= last_i:
            out.append(f"witness {k}: heads out of chain order")
        if last_at is not None and x["at"] < last_at:
            out.append(f"witness {k}: server time goes back")
        last_i, last_at = i, x["at"]
    if pos.get(w[-1]["head"]) != len(demo["events"]) - 1:
        out.append("the last witness must be the end event")
    return out


def replay(demo):
    """Rebuild the files from header.start through the edits. Returns (final {path: text}, problems)."""
    out = []
    state = {}
    for p, f in demo["header"]["start"].items():
        if sha256(f["text"]) != f["hash"]:
            out.append(f"start {p}: text does not match its hash")
        state[p] = f["text"]
    for i, e in enumerate(demo["events"]):
        t = e["type"]
        if t == "read" and e["path"] in state and sha256(state[e["path"]]) != e["content"]:
            out.append(f"event {i}: read {e['path']} does not match the replayed file")
        elif t == "check" and (e["path"] not in state or sha256(state[e["path"]]) != e["file"]):
            out.append(f"event {i}: the checked {e['path']} does not match the replayed file")
        elif t == "tactic":
            for k in ("before", "after"):
                if e[k] is not None and sha256(e[k]["text"]) != e[k]["hash"]:
                    out.append(f"event {i}: goal state {k} does not match its hash")
        elif t == "edit":
            cur = state.get(e["path"])
            if (None if cur is None else sha256(cur)) != e["before"]:
                out.append(f"event {i}: {e['path']} before the edit does not match the replayed file")
                return state, out
            try:
                new = apply_diff(cur or "", e["diff"])
            except DemoError as err:
                out.append(f"event {i}: {err}")
                return state, out
            if sha256(new) != e["after"]:
                out.append(f"event {i}: replay mismatch: {e['path']} after the edit does not match the recorded hash")
                return state, out
            state[e["path"]] = new
        elif t == "end":
            got = {p: sha256(x) for p, x in state.items()}
            if got != e["files"]:
                out.append("end: recorded final files do not match the replay")
    return state, out


DECL_RE = re.compile(r"^\s*(?:@\[[^\]]*\]\s*)?(?:private\s+|protected\s+)?(?:theorem|lemma)\s+([^\s:({\[]+)", re.M)
AXIOMS_RE = re.compile(r"'([^']+)' depends on axioms: \[([^\]]*)\]|'([^']+)' does not depend on any axioms", re.S)


def lean_check(path, text):
    """Check one final file with `lake env lean` (one process, at most LEAN_TIMEOUT seconds) and read its axioms."""
    decls = DECL_RE.findall(text)
    body = text + ("" if text.endswith("\n") else "\n") + "".join(f"#print axioms {d}\n" for d in decls)
    with tempfile.TemporaryDirectory(prefix="mathrpg-demo-") as tmp:
        f = Path(tmp) / Path(path).name
        f.write_text(body, encoding="utf-8")
        try:
            r = subprocess.run(["lake", "env", "lean", str(f)], cwd=ROOT, capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=LEAN_TIMEOUT)
            output, code = r.stdout + r.stderr, r.returncode
        except subprocess.TimeoutExpired:
            output, code = "", 124
    axioms = {}
    for m in AXIOMS_RE.finditer(output):
        if m.group(1):
            axioms[m.group(1)] = [a.strip() for a in m.group(2).split(",") if a.strip()]
        else:
            axioms[m.group(3)] = []
    errors = [ln for ln in output.splitlines() if ": error" in ln]
    sorry = any("sorryAx" in a for a in axioms.values())
    ok = code == 0 and not errors and set(axioms) == set(decls) and not sorry
    return {"path": path, "ok": ok, "exit": code, "decls": decls, "axioms": axioms,
            "sorry": sorry, "errors": errors[:20]}


def verify(demo, lean=False):
    """Report dict: ok, problems by step, and with lean=True the Lean results per final .lean file."""
    report = {"format": FORMAT, "ok": False, "steps": {}}
    for name, step in (("shape", check_shape), ("chain", check_chain), ("witnesses", check_witnesses)):
        report["steps"][name] = step(demo)
        if report["steps"][name] and name == "shape":
            return report
    final, problems = replay(demo)
    report["steps"]["replay"] = problems
    report["events"] = len(demo["events"])
    report["witnesses"] = len(demo["witnesses"])
    if lean:
        report["lean"] = [lean_check(p, t) for p, t in sorted(final.items()) if p.endswith(".lean")]
        report["steps"]["lean"] = [f"lean: {r['path']} failed" for r in report["lean"] if not r["ok"]]
    report["ok"] = not any(report["steps"].values())
    return report


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("verify")
    v.add_argument("demo")
    v.add_argument("--lean", action="store_true", help="rebuild final .lean files and record their axioms")
    a = ap.parse_args(argv)
    try:
        demo = load(a.demo)
    except (OSError, json.JSONDecodeError) as err:
        print(json.dumps({"ok": False, "steps": {"load": [str(err)]}}, indent=2))
        return 1
    report = verify(demo, lean=a.lean)
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())

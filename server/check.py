"""the pure part of a check (play-api-1 §2-3): quests, the rebuilt file, refusals and the verdict.

No process is started here; `server/play.py` runs the jobs and `server/runner.py` talks to Lean in the sandbox.
Standard library only. Sources are LF-normalised before anything is measured, as in world/quests.py.
"""
from __future__ import annotations

import importlib.util
import json
import re
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("quests", ROOT / "world" / "quests.py")
quests = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(quests)

API = "play-api-1"
STANDARD_AXIOMS = frozenset({"propext", "Classical.choice", "Quot.sound"})
MAX_PROOF_BYTES = 200_000
NAME = re.compile(r"[A-Za-z0-9_'.À-῿⁰-⯿]+")      # Lean names as they occur in our cards
ENV = re.compile(r"[a-z0-9][a-z0-9-]{0,31}")
# Constructs that can switch checking off (play-api-1 §2). Matched on the proof's code, comments and strings masked.
FORBIDDEN = [(re.compile(r"\bset_option\s+debug\."), "set_option debug.*"),
             (re.compile(r"skipKernelTC"), "skipKernelTC"),
             (re.compile(r"#[A-Za-z_]"), "a # command"),
             (re.compile(r"(?<![\w.'])(?:run_cmd|run_elab|run_meta|run_tac|by_elab|elab|elab_rules|macro|macro_rules|syntax|"
                         r"declare_syntax_cat|initialize|builtin_initialize|notation|infix|infixl|infixr|prefix|postfix|"
                         r"namespace|section|end|theorem|lemma|def|abbrev|axiom|opaque|structure|class|inductive|"
                         r"instance|example|mutual|attribute|export|universe|variable|unsafe|implemented_by|extern|"
                         r"native_decide|unsafeBaseIO|unsafeIO|unsafePerformIO|unsafeEIO)(?![\w'])"),
              "a command or code that runs during checking")]
# Lean puts single quotes around the printed name, which can itself contain apostrophes.
AXIOMS_LINE = re.compile(
    r"^'(?P<name>[^\r\n]+?)' (?:depends on axioms: \[(?P<list>[^\]]*)\]|does not depend on any axioms)\s*\Z"
)


class Refused(Exception):
    def __init__(self, status: int, code: str, detail: str):
        super().__init__(detail)
        self.status, self.code, self.detail = status, code, detail


@dataclass
class Quest:
    world: str
    name: str
    environment: str
    file: str
    source: str          # LF-normalised text of the file
    card: dict           # quests.find_declaration fields, plus the card's own fields when the world has cards

    @property
    def key(self) -> str:
        return f"{self.world}/{self.name}"

    def public(self, available: bool, with_source: bool = False) -> dict:
        rec = {"world": self.world, "name": self.name, "environment": self.environment, "available": available,
               "file": self.file}
        for k in ("keyword", "line_start", "line_end", "statement_lean", "statement_sha256", "proof_lean",
                  "proof_has_sorry", "blueprint", "unlocks", "project", "upstream_note"):
            if k in self.card:
                rec[k] = self.card[k]
        if with_source:
            rec["source"] = self.source
        return rec


def load_worlds(data: Path) -> dict[str, Quest]:
    """Read `data/worlds.json`:
    {"<world>": {"environment": "<env>", "source": "<dir>", "names": [...]}            (names found in the sources)
     "<world>": {"environment": "<env>", "source": "<dir>", "cards": "<mathrpg-quests/1 file>"}}
    A card's statement is located again in the provider's source; a quest whose declaration is missing is skipped."""
    spec = json.loads((data / "worlds.json").read_text(encoding="utf-8"))
    out: dict[str, Quest] = {}
    for world, w in sorted(spec.items()):
        if not ENV.fullmatch(world) or not ENV.fullmatch(w["environment"]):
            raise ValueError(f"bad world or environment name: {world!r}")
        src = data / w["source"]
        if "cards" in w:
            doc = json.loads((data / w["cards"]).read_text(encoding="utf-8"))
            items = [(c["name"], c["file"], c) for c in doc["quests"] if c.get("file")]
        else:
            items = []
            for name in w["names"]:
                for f in sorted(src.rglob("*.lean")):
                    if quests.find_declaration(quests.normalise(f.read_text(encoding="utf-8")), name):
                        items.append((name, f.relative_to(src).as_posix(), {}))
                        break
        for name, rel, card in items:
            path = src / rel
            if not path.is_file():
                continue
            text = quests.normalise(path.read_text(encoding="utf-8"))
            found = quests.find_declaration(text, name)
            if not found or found["proof_span"] is None:
                continue
            merged = {**card, **found}
            if card.get("statement_sha256"):
                merged["statement_sha256"] = card["statement_sha256"]    # the card's hash is the one to keep
            q = Quest(world, name, w["environment"], rel, text, merged)
            out[q.key] = q
    return out


def mask_code(text: str) -> str:
    """The proof's code with comments, strings and character literals blanked (quests.Masked)."""
    m = quests.Masked(text)
    return m.code_only(0, len(text))


def rebuild(q: Quest, proof: str) -> tuple[str, dict]:
    """The file with `proof` in place of the quest's proof span, after the refusals of play-api-1 §2.
    Returns the text and facts the verdict needs: the target line of the appended `#print axioms`."""
    if not isinstance(proof, str):
        raise Refused(400, "bad_request", "proof must be a string")
    if len(proof.encode("utf-8")) > MAX_PROOF_BYTES:
        raise Refused(413, "too_large", f"the proof is over {MAX_PROOF_BYTES} bytes")
    proof = quests.normalise(proof)
    code = mask_code(proof)
    for pattern, label in FORBIDDEN:
        if pattern.search(code):
            raise Refused(400, "forbidden", f"the proof contains {label}, which can switch checking off")
    text, card = q.source, q.card
    raw = text.encode("utf-8")
    s, p = card["statement_span"], card["proof_span"]
    statement = raw[s["byte_start"]:s["byte_end"]].decode("utf-8")
    if quests.sha256(statement) != card["statement_sha256"]:
        raise Refused(400, "statement_changed", "the provider's source does not match the quest's statement")
    before, after = raw[:p["byte_start"]].decode("utf-8"), raw[p["byte_end"]:].decode("utf-8")
    body = before + proof + after
    if not body.endswith("\n"):
        body += "\n"
    axioms_line = body.count("\n") + 1                     # 1-based line of the appended command
    body += f"#print axioms _root_.{q.name}\n"
    # The statement bytes are unchanged by construction; recorded so the verdict states it, not assumes it.
    ok = body.encode("utf-8")[s["byte_start"]:s["byte_end"]].decode("utf-8") == statement
    return body, {"axioms_line": axioms_line, "statement_ok": ok, "target": q.name}


def verdict(messages: list[dict], facts: dict) -> tuple[list[dict], dict]:
    """Messages without our own `#print axioms` answer, and the verdict (play-api-1 §3)."""
    shown, axioms, known = [], [], False
    for msg in messages:
        if msg.get("line") == facts["axioms_line"]:
            m = AXIOMS_LINE.match(msg.get("text", ""))
            if m and msg.get("severity") == "information" and facts.get("target") in (None, m.group("name")):
                known = True
                axioms = sorted(a.strip() for a in (m.group("list") or "").split(",") if a.strip())
            elif msg.get("severity") == "error":
                shown.append(msg)          # e.g. the target was not added: keep the error visible
            continue
        shown.append(msg)
    compiles = not any(m.get("severity") == "error" for m in messages)
    sorry = "sorryAx" in axioms
    standard = known and set(axioms) <= STANDARD_AXIOMS
    v = {"compiles": compiles, "sorry": sorry, "axioms": axioms, "axioms_known": known,
         "standard_axioms": standard, "statement_ok": bool(facts["statement_ok"])}
    v["accepted"] = compiles and known and standard and not sorry and v["statement_ok"]
    return shown, v

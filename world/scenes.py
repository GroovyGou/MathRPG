"""Scene specs for generated videos (MR-0026): `mathrpg-scene/1`, computed from Lean data and the engine. No Manim.

    python3 -I world/scenes.py encounters [--out scenes]
        V1 encounter replays, one per encounter in world/encounters.toml
    python3 -I world/scenes.py place NAME --texts DIR [--cone FILE] [--out scenes]
        a V0 card scene for one place, from its shard entry (DIR/<shard>.json) and, with --cone, a cone export
    python3 -I world/scenes.py check DIR
        validates every *.json in DIR, checks it is written canonically under <id>.json, and that every source's
        SHA-256 still matches the file on disk

Principle: Lean and the engine compute, the renderer (MR-0027) only draws. Every number and text in a spec comes
from a Lean export, a shard or the encounter engine (world/encounter.py), which this module imports and calls; no
formula is copied here. Numbers are exact rationals written as strings ("3", "-1/2"); floats are refused.
Standard library only.
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import importlib.util
import io
import json
import re
import sys
from decimal import Decimal, localcontext
from fractions import Fraction as Q
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPEC = "mathrpg-scene/1"
BANNER = "picture, not proof"
MAX_SECONDS = {"V0": 60, "V1": 90}
TOP_FIELDS = {"spec", "id", "layer", "title", "seed", "banner", "sources", "steps"}
# op -> {field: kind}; every field is required, no other field is allowed (besides `at` and `op`)
OPS = {
    "title": {"text": "str", "subtitle": "str"},
    "statement": {"text": "str", "label": "str"},
    "caption": {"text": "str", "tex": "tex"},
    "axes": {"x": "range", "y": "range"},
    "plot": {"samples": "samples"},
    "band": {"axis": "y", "center": "num", "half": "pos", "label": "str"},
    "window": {"axis": "x", "center": "num", "half": "pos", "label": "str"},
    "point": {"x": "num", "y": "num", "label": "str"},
    "verdict": {"holds": "bool", "text": "str", "tex": "tex"},
    "certificate": {"name": "str", "axioms": "strs"},
    "cone": {"nodes": "nodes", "edges": "edges", "path": "strs"},
}
TEX_OPS = {"caption", "verdict"}
OPTIONAL = {"certificate": {"axioms"}, **{op: {"tex"} for op in TEX_OPS}}
TEX_COMMANDS = frozenset(r"""
    \textbf \texttt \text \textbackslash \textasciicircum \textasciitilde
    \textless \textgreater \textbar \textbullet \tfrac \frac \sqrt
    \approx \ge \le \ne \varepsilon \epsilon \delta \mapsto \to
    \times \cdot \forall \exists \in \mid \mathbb \left \right \lvert \rvert
    \{ \} \$ \& \# \% \_ \, \quad
""".split())
# Math symbols and layout only (25.11, for the workbench's scene templates). None of them reads or writes a
# file, defines a macro or changes category codes; web/play/workbench/scene.js keeps the same list.
MATH_COMMANDS = frozenset(r"""
    \alpha \beta \gamma \zeta \eta \theta \vartheta \iota \kappa \lambda \mu \nu \xi \pi \varpi \rho \sigma
    \tau \upsilon \phi \varphi \chi \psi \omega \Gamma \Delta \Theta \Lambda \Xi \Pi \Sigma \Upsilon \Phi \Psi
    \Omega \pm \mp \div \ast \star \circ \bullet \oplus \otimes \neq \leq \geq \ll \gg \equiv \sim \simeq
    \cong \propto \perp \parallel \subset \subseteq \supset \supseteq \cup \cap \setminus \emptyset \varnothing
    \notin \ni \land \lor \neg \lnot \wedge \vee \implies \iff \Rightarrow \Leftarrow \Leftrightarrow
    \rightarrow \leftarrow \leftrightarrow \longrightarrow \uparrow \downarrow \therefore \because
    \sum \prod \int \iint \oint \lim \limsup \liminf \sup \inf \max \min \sin \cos \tan \cot \sec \csc
    \arcsin \arccos \arctan \sinh \cosh \tanh \log \ln \exp \det \dim \ker \deg \gcd \arg \bmod \pmod
    \infty \partial \nabla \prime \ldots \cdots \vdots \dots \langle \rangle \lfloor \rfloor \lceil \rceil
    \| \ell \hbar \aleph \Re \Im \dfrac \binom \overline \underline \hat \bar \vec \tilde \dot \ddot
    \widehat \widetilde \overbrace \underbrace \mathrm \mathbf \mathcal \mathit \operatorname \boldsymbol
    \; \: \! \qquad
""".split())
TEX_COMMANDS = TEX_COMMANDS | MATH_COMMANDS
TEX_TOKEN = re.compile(r"\\(?:[a-zA-Z]+|[^\n])|.")
MAX_TEX_LENGTH = 400
NUM_RE = re.compile(r"^-?(0|[1-9][0-9]*)(/[1-9][0-9]*)?$")
ID_RE = re.compile(r"^[A-Za-z0-9_.\-]+$")
HEX16 = re.compile(r"^[0-9a-f]{16}$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "world" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


engine = _load("encounter")
place_texts = _load("place_texts")
rank = _load("rank")


# ------------------------------------------------------------------------------------------------------- the spec

def num(q) -> str:
    """An exact rational as the spec writes it: '3', '-1/2'."""
    return str(Q(q))


def is_num(v) -> bool:
    return isinstance(v, str) and bool(NUM_RE.match(v)) and str(Q(v)) == v


def validate_tex(value) -> None:
    if not isinstance(value, str) or not value.strip() or len(value) > MAX_TEX_LENGTH:
        raise ValueError(f"expected nonempty TeX of at most {MAX_TEX_LENGTH} characters")
    # Reject TeX's superscript character translation before scanning control sequences.
    if "^^" in value or any(not char.isprintable() for char in value):
        raise ValueError("TeX contains forbidden character notation")
    depth = 0
    for token in TEX_TOKEN.findall(value):
        if token.startswith("\\") and token not in TEX_COMMANDS:
            raise ValueError(f"forbidden TeX command {token}")
        if token in "%#&~":
            raise ValueError(f"unescaped TeX character {token}")
        if token == "{":
            depth += 1
        elif token == "}":
            depth -= 1
            if depth < 0:
                break
    if depth:
        raise ValueError("unbalanced TeX braces")


def _floats(v, where: str, errors: list[str]):
    if isinstance(v, float):
        errors.append(f"{where}: float {v!r} (numbers are exact rationals written as strings)")
    elif isinstance(v, dict):
        for k, x in v.items():
            _floats(x, f"{where}.{k}", errors)
    elif isinstance(v, list):
        for i, x in enumerate(v):
            _floats(x, f"{where}[{i}]", errors)


def _field(kind: str, v, where: str) -> list[str]:
    bad = [f"{where}: expected {kind}, got {json.dumps(v, ensure_ascii=False)[:60]}"]
    if kind == "str":
        return [] if isinstance(v, str) else bad
    if kind == "tex":
        try:
            validate_tex(v)
        except ValueError as error:
            return [f"{where}: {error}"]
        return []
    if kind in ("x", "y"):
        return [] if v == kind else bad
    if kind == "num":
        return [] if is_num(v) else bad
    if kind == "pos":
        return [] if is_num(v) and Q(v) > 0 else bad
    if kind == "bool":
        return [] if isinstance(v, bool) else bad
    if kind == "strs":
        return [] if isinstance(v, list) and all(isinstance(s, str) for s in v) else bad
    if kind == "range":
        return [] if (isinstance(v, list) and len(v) == 2 and all(map(is_num, v)) and Q(v[0]) < Q(v[1])) else bad
    if kind == "samples":
        ok = isinstance(v, list) and v and all(isinstance(p, list) and len(p) == 2 and all(map(is_num, p)) for p in v)
        return [] if ok else bad
    if kind == "edges":
        return [] if isinstance(v, list) and all(isinstance(e, list) and len(e) == 2 and all(isinstance(s, str) for s in e)
                                                 for e in v) else bad
    if kind == "nodes":
        if not isinstance(v, list):
            return bad
        errs = []
        for i, n in enumerate(v):
            if not isinstance(n, dict) or set(n) != {"name", "kind", "rank"}:
                errs.append(f"{where}[{i}]: a node has exactly name, kind, rank")
            elif not (isinstance(n["name"], str) and isinstance(n["kind"], str) and is_num(n["rank"])):
                errs.append(f"{where}[{i}]: name and kind are strings, rank a number string")
        return errs
    return [f"{where}: unknown field kind {kind}"]


def validate(spec) -> list[str]:
    """The errors of a scene spec; empty when it is valid."""
    errors: list[str] = []
    if not isinstance(spec, dict):
        return ["the spec is not an object"]
    _floats(spec, "spec", errors)
    for k in sorted(set(spec) - TOP_FIELDS):
        errors.append(f"unknown field '{k}'")
    for k in sorted(TOP_FIELDS - set(spec)):
        errors.append(f"missing field '{k}'")
    if spec.get("spec") != SPEC:
        errors.append(f"spec must be '{SPEC}'")
    if not (isinstance(spec.get("id"), str) and ID_RE.match(spec["id"])):
        errors.append("id must be letters, digits, '_', '.', '-'")
    layer = spec.get("layer")
    if layer not in MAX_SECONDS:
        errors.append("layer must be 'V0' or 'V1'")
    if not isinstance(spec.get("title"), str):
        errors.append("title must be a string")
    if not (isinstance(spec.get("seed"), str) and HEX16.match(spec["seed"])):
        errors.append("seed must be 16 lowercase hex characters")
    if spec.get("banner") != BANNER:
        errors.append(f"banner must be '{BANNER}'")
    sources = spec.get("sources")
    if not isinstance(sources, list) or not sources:
        errors.append("sources must be a non-empty list")
    else:
        for i, s in enumerate(sources):
            if not isinstance(s, dict) or set(s) != {"path", "sha256"}:
                errors.append(f"sources[{i}]: exactly path and sha256")
            elif not (isinstance(s["path"], str) and isinstance(s["sha256"], str) and HEX64.match(s["sha256"])):
                errors.append(f"sources[{i}]: path is a string, sha256 64 lowercase hex")
    steps = spec.get("steps")
    if not isinstance(steps, list) or not steps:
        errors.append("steps must be a non-empty list")
        return errors
    last = None
    for i, step in enumerate(steps):
        where = f"steps[{i}]"
        if not isinstance(step, dict):
            errors.append(f"{where}: not an object")
            continue
        at, op = step.get("at"), step.get("op")
        if not (is_num(at) and Q(at) >= 0):
            errors.append(f"{where}: at must be a number string >= 0")
            at = None
        else:
            if last is not None and Q(at) < last:
                errors.append(f"{where}: at {at} comes before the previous step's {num(last)} (steps sorted by at)")
            last = Q(at)
            if layer in MAX_SECONDS and Q(at) > MAX_SECONDS[layer]:
                errors.append(f"{where}: at {at} s is past the {layer} limit of {MAX_SECONDS[layer]} s")
        if op not in OPS:
            errors.append(f"{where}: unknown op {op!r}")
            continue
        fields = OPS[op]
        for k in sorted(set(step) - set(fields) - {"at", "op"}):
            errors.append(f"{where}: unknown field '{k}' for op {op}")
        for k, kind in fields.items():
            if k not in step:
                if k not in OPTIONAL.get(op, ()):
                    errors.append(f"{where}: op {op} needs '{k}'")
                continue
            errors += _field(kind, step[k], f"{where}.{k}")
        if op == "cone" and not any(e.startswith(where) for e in errors):
            names = {n["name"] for n in step["nodes"]}
            for e in step["edges"] + [[p, p] for p in step["path"]]:
                if not set(e) <= names:
                    errors.append(f"{where}: edge or path names a node not in nodes: {e}")
                    break
    return errors


def dumps(spec: dict) -> str:
    return json.dumps(spec, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def write(spec: dict, out_dir) -> Path:
    """Write <id>.json canonically (sorted keys, LF); refuse an invalid spec."""
    errors = validate(spec)
    if errors:
        raise ValueError(f"invalid scene spec {spec.get('id', '?')}:\n  " + "\n  ".join(errors))
    out = Path(out_dir) / f"{spec['id']}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(dumps(spec), encoding="utf-8", newline="\n")
    return out


def check(dir_) -> list[str]:
    """Every spec in dir_ valid, canonical, named <id>.json, and its sources unchanged on disk."""
    problems = []
    files = sorted(Path(dir_).glob("*.json"))
    if not files:
        return [f"{dir_}: no scene specs"]
    for f in files:
        raw = f.read_bytes()
        try:
            spec = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as e:
            problems.append(f"{f.name}: not UTF-8 JSON ({e})")
            continue
        problems += [f"{f.name}: {e}" for e in validate(spec)]
        if isinstance(spec, dict) and spec.get("id") and f.name != f"{spec['id']}.json":
            problems.append(f"{f.name}: id is {spec['id']}")
        if raw != dumps(spec).encode("utf-8"):
            problems.append(f"{f.name}: not written canonically (sorted keys, indent 2, LF)")
        for s in spec.get("sources", []) if isinstance(spec, dict) else []:
            p = ROOT / s.get("path", "")
            if not p.is_file():
                problems.append(f"{f.name}: source {s.get('path')} is missing")
            elif sha256_file(p) != s.get("sha256"):
                problems.append(f"{f.name}: source {s['path']} changed since the scene was made")
    return problems


def sha256_file(p: Path) -> str:
    """SHA-256 of the file as git stores it: a text file's CRLF line ends (a Windows checkout with core.autocrlf)
    count as LF, so the same commit gives the same hash on Linux and on Windows."""
    raw = p.read_bytes()
    if b"\0" not in raw:
        raw = raw.replace(b"\r\n", b"\n")
    return hashlib.sha256(raw).hexdigest()


def seed_of(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def source(p: Path) -> dict:
    p = Path(p).resolve()
    try:
        rel = p.relative_to(ROOT).as_posix()
    except ValueError:
        rel = p.as_posix()
    return {"path": rel, "sha256": sha256_file(p)}


def step(at, op: str, **fields) -> dict:
    if op == "caption":
        tex = caption_tex(fields["text"])
        if len(tex) <= MAX_TEX_LENGTH:
            fields["tex"] = tex
    return {"at": num(at), "op": op, **fields}


PROSE_TEX = {
    "\\": r"\textbackslash{}", "^": r"\textasciicircum{}", "~": r"\textasciitilde{}",
    "<": "$<$", ">": "$>$", "|": "$|$",
    "ε": r"$\varepsilon$", "δ": r"$\delta$", "↦": r"$\mapsto$", "²": r"$^{2}$",
    "−": "$-$", "·": r"$\cdot$",
    **{char: "\\" + char for char in "{}$&#%_"},
}
INLINE_MARKDOWN = re.compile(r"\x60([^\x60]+)\x60|\$((?:\\.|[^$\\])+)\$|\*\*(.+?)\*\*")


def prose_tex(text: str) -> str:
    return "".join(PROSE_TEX.get(char, char) for char in text)


def caption_tex(text: str, *, bold: bool = True) -> str:
    """Translate inline Markdown and quote the surrounding prose for Tex."""
    parts = []
    start = 0
    for match in INLINE_MARKDOWN.finditer(text):
        parts.append(prose_tex(text[start:match.start()]))
        code, math, strong = match.groups()
        if code is not None:
            parts.append(r"\texttt{" + prose_tex(code) + "}")
        elif math is not None:
            validate_tex(math)
            parts.append(f"${math}$")
        elif bold:
            parts.append(r"\textbf{" + caption_tex(strong, bold=False) + "}")
        else:
            parts.append(prose_tex(match[0]))
        start = match.end()
    parts.append(prose_tex(text[start:]))
    return "".join(parts)


def tex_value(value: Q) -> str:
    if value.denominator <= 9999:
        exact = str(value.numerator) if value.denominator == 1 else (
            ("-" if value < 0 else "") + rf"\tfrac{{{abs(value.numerator)}}}{{{value.denominator}}}"
        )
        return "=" + exact
    with localcontext() as ctx:
        ctx.prec = 6
        rounded = Decimal(value.numerator) / Decimal(value.denominator)
        rounded = rounded.quantize(Decimal(1).scaleb(rounded.adjusted() - 5))
    digits, exponent, power = str(rounded).partition("E")
    return r"\approx " + (rf"{digits}\times 10^{{{int(power)}}}" if exponent else digits)


def verdict_tex(enc: dict, eps: Q, x: Q, holds: bool) -> str:
    limit = Q(enc["L"])
    target = tex_value(limit)[1:] if limit.denominator <= 9999 else str(limit)
    if limit < 0:
        target = f"({target})"
    y = engine.FUNCTIONS[enc["f"]](x)
    comparison = "<" if holds else r"\ge"
    return (
        rf"x{tex_value(x)},\quad f(x){tex_value(y)},\quad "
        rf"|f(x)-{target}|{tex_value(engine.gap(enc, x))}{comparison}\varepsilon{tex_value(eps)}"
    )


# --------------------------------------------------------------------------------------------- V1: encounter replays

ENCOUNTERS = ROOT / "world" / "encounters.toml"
SAMPLES = 17                 # f at 17 evenly spaced rational points of the x range
X_HALF = Q(2)                # the axes' x range: x0 ± 2 (a drawing choice; every window δ ≤ 1 fits)
REFUTER_DELTAS = [Q(1), Q(1, 10), Q(1, 1000)]   # δs shown against a certified Refuter (a drawing choice)
# Where the build already records `#print axioms` of the certificates, word for word or in prose.
AXIOM_RECORDS = [
    # Lean's output for the five pack-1 certificates, word for word (MR-0020's handover; a shipped data file, so a
    # public copy without the planning notes makes the same scenes)
    (ROOT / "world" / "data" / "axiom-records.json",
     re.compile(r"\"'(?P<name>[\w.]+)' depends on axioms: \[(?P<axioms>[^\]]*)\]\"")),
    # design/visual-grammar.md records the check for the first two encounter certificates
    (ROOT / "design" / "visual-grammar.md",
     re.compile(r"`#print axioms` shows that both encounter certificates \(`(?P<a>\w+)` and `(?P<b>\w+)`\) use "
                r"(?P<axioms>`[\w.]+`(?:, `[\w.]+`)*(?: and `[\w.]+`)?)")),
]
LEAN_NAMESPACE = "MathRPG.EpsDelta."


def recorded_axioms() -> tuple[dict[str, list[str]], list[Path]]:
    """{certificate: axioms} from the records above, and the files that recorded something."""
    found: dict[str, list[str]] = {}
    used = []
    for path, pattern in AXIOM_RECORDS:
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        hit = False
        for m in pattern.finditer(text):
            hit = True
            if "name" in m.groupdict():
                found[m["name"]] = [a.strip() for a in m["axioms"].split(",") if a.strip()]
            else:
                axioms = re.findall(r"`([\w.]+)`", m["axioms"])
                for short in (m["a"], m["b"]):
                    found.setdefault(LEAN_NAMESPACE + short, axioms)
        if hit:
            used.append(path)
    return found, used


def toml_tables(text: str) -> list[str]:
    """The raw text of each [[encounter]] table (trailing comments and blank lines left out), in file order."""
    parts = re.split(r"^(?=\[\[encounter\]\]\s*$)", text, flags=re.M)[1:]
    out = []
    for part in parts:
        lines = part.splitlines()
        while lines and (not lines[-1].strip() or lines[-1].lstrip().startswith("#")):
            lines.pop()
        out.append("\n".join(lines) + "\n")
    return out


def engine_verdict(enc: dict, eps: Q, x: Q) -> tuple[bool, str]:
    """The engine's verdict and the line it prints for it."""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        holds = engine.verdict(enc, eps, x)
    return holds, buf.getvalue().strip()


def refuter_x(enc: dict, eps: Q, delta: Q) -> tuple[Q, bool]:
    """The Refuter's x from the engine's own search; when it finds no breach, its farthest try (passed through
    `simplest`, which keeps it unless a shorter breach exists). Second value: whether the search found a breach."""
    x = engine.search_breach(enc, eps, delta)
    if x is not None:
        return x, True
    return engine.simplest(enc, eps, delta, Q(enc["x0"]) + delta * Q(63, 64)), False


def plot_frame(enc: dict) -> tuple[list, list, list]:
    f = engine.FUNCTIONS[enc["f"]]
    x0, L = Q(enc["x0"]), Q(enc["L"])
    lo, hi = x0 - X_HALF, x0 + X_HALF
    xs = [lo + (hi - lo) * Q(i, SAMPLES - 1) for i in range(SAMPLES)]
    samples = [[num(x), num(f(x))] for x in xs]
    ys = [f(x) for x in xs] + [L - 1, L + 1]
    return [num(lo), num(hi)], [num(min(ys)), num(max(ys))], samples


def encounter_scene(enc: dict, table_text: str, lean_text: str, axioms: dict, sources: list[dict]) -> dict:
    cert = enc["certified"]
    side = cert["side"]
    x0, L = Q(enc["x0"]), Q(enc["L"])
    f = engine.FUNCTIONS[enc["f"]]
    strategy = engine.STRATEGIES[cert["strategy"]]
    # the engine's own reading of the claim (the V7 check uses it); it starts after the theorem's name, at ':'
    claim = engine.lean_claim_text(lean_text, enc["lean_claim"])
    if claim is None:
        raise ValueError(f"{enc['id']}: cannot read the statement of {enc['lean_claim']}")
    claim = claim[1:].strip() if claim.startswith(":") else claim
    xr, yr, samples = plot_frame(enc)
    steps = [
        step(0, "title", text=enc["title"], subtitle=f"the {enc['epithet']}"),
        step(4, "statement", text=claim, label=f"Lean source · {enc['lean_claim']}"),
        step(9, "caption", text=enc["claim"]),
        step(15, "axes", x=xr, y=yr),
        step(16, "plot", samples=samples),
    ]
    if side == "Prover":
        rounds = [(eps, strategy["delta"](eps)) for eps in engine.REFUTER_SCHEDULE]
    else:
        rounds = [(strategy["eps"](), delta) for delta in REFUTER_DELTAS]
    t = 18
    for n, (eps, delta) in enumerate(rounds, 1):
        if side == "Prover":
            x, breach = refuter_x(enc, eps, delta)
            who_x = "Refuter's x" if breach else "Refuter's farthest try (no breach found)"
            say_delta = f"Prover (certified): δ = {engine.show(delta)}"
        else:
            x = strategy["x"](x0, delta)
            who_x = "Refuter (certified)"
            say_delta = f"Prover: δ = {engine.show(delta)}"
        holds, line = engine_verdict(enc, eps, x)
        steps += [
            step(t, "caption", text=f"Play {n}: the Refuter names ε = {engine.show(eps)}"),
            step(t + 1, "band", axis="y", center=num(L), half=num(eps), label=f"ε = {engine.show(eps)}"),
            step(t + 4, "caption", text=say_delta),
            step(t + 4, "window", axis="x", center=num(x0), half=num(delta), label=f"δ = {engine.show(delta)}"),
            step(t + 7, "point", x=num(x), y=num(f(x)), label=f"{who_x}: x = {engine.show(x)}"),
            step(t + 10, "verdict", holds=holds, text=line, tex=verdict_tex(enc, eps, x, holds)),
        ]
        t += 14
    if enc.get("link"):
        steps.append(step(t, "caption", text=enc["link"]))
        t += 4
    steps.append(step(t, "caption", text=f"The {side} holds a kernel-checked winning strategy: {cert['says']}"))
    certificate = {"name": cert["lean_certificate"]}
    if cert["lean_certificate"] in axioms:
        certificate["axioms"] = axioms[cert["lean_certificate"]]
    steps.append(step(t + 4, "certificate", **certificate))
    return {"spec": SPEC, "id": f"encounter-{enc['id']}", "layer": "V1", "title": enc["title"],
            "seed": seed_of(table_text), "banner": BANNER, "sources": sources, "steps": steps}


def encounter_scenes() -> list[dict]:
    raw = ENCOUNTERS.read_text(encoding="utf-8")
    data = engine.load()
    problems = engine.check_bindings(data)
    if problems:
        raise ValueError("encounters.toml refused by the engine:\n  " + "\n  ".join(problems))
    lean_path = ROOT / data["lean_file"]
    lean_text = lean_path.read_text(encoding="utf-8")
    tables = toml_tables(raw)
    if len(tables) != len(data["encounter"]):
        raise ValueError(f"{len(tables)} [[encounter]] tables in the text, {len(data['encounter'])} parsed")
    axioms, records = recorded_axioms()
    sources = [source(p) for p in [ENCOUNTERS, ROOT / "world" / "encounter.py", lean_path] + records]
    return [encounter_scene(enc, table, lean_text, axioms, sources)
            for enc, table in zip(data["encounter"], tables)]


# ------------------------------------------------------------------------------------------------ V0: card scenes

# MR-0018's round trip, as MR-0026 states it: outcome -> (field shown, label)
LABELS = {
    "ok": ("statement", "Lean · same as the kernel's statement (checked)"),
    "explicit": ("statementExplicit", "Lean · explicit form (the shorter form could not be checked)"),
    "failed": ("statementExplicit", "Lean · not checked"),
    None: ("statement", "Lean · printed view (not checked)"),
}


def statement_and_label(entry: dict) -> tuple[str, str]:
    outcome = (entry.get("roundTrip") or {}).get("outcome")
    if outcome not in LABELS:
        outcome = None
    field, label = LABELS[outcome]
    text = entry.get(field)
    if text is None and outcome == "explicit":
        # statementExplicit is not stored when it is too long (place_texts.EXPLICIT_CAP): only the unchecked
        # default print is left, so it is labelled as that
        return entry["statement"], LABELS[None][1]
    return (text if text is not None else entry["statement"]), label


def first_sentence(doc: str | None) -> str | None:
    if not doc or not doc.strip():
        return None
    text = " ".join(doc.split())
    m = re.search(r"(?<=[.!?])\s", text)
    return text[:m.start()] if m else text


def cone_step(cone: dict) -> dict:
    """nodes = the cone's places with their mathematical rank (world/rank.py), edges = rank's contracted edges,
    path = rank's longest chain from the root."""
    m = rank.math_rank(cone)
    decls = {d["name"]: d for d in cone["declarations"]}
    nodes = [{"name": p, "kind": decls[p]["kind"], "rank": num(r)} for p, r in sorted(m["rank"].items())]
    edges = [[a, b] for a in sorted(m["edges"]) for b in m["edges"][a]]
    path = [c.split(" = ")[0] for c in m["chain"]]   # a condensed cycle is drawn at its first name
    return {"nodes": nodes, "edges": edges, "path": path}


def place_scene(name: str, texts_dir, cone_path=None) -> dict:
    shard = Path(texts_dir) / f"{place_texts.shard_of(name)}.json"
    if not shard.is_file():
        raise FileNotFoundError(f"{name}: its shard {shard} is not there")
    entries = json.loads(shard.read_text(encoding="utf-8"))
    if name not in entries:
        raise KeyError(f"{name} is not in {shard}")
    entry = entries[name]
    text, label = statement_and_label(entry)
    subtitle = entry.get("module") or ""
    steps = [step(0, "title", text=name, subtitle=subtitle), step(3, "statement", text=text, label=label)]
    sentence = first_sentence(entry.get("doc"))
    if sentence:
        steps.append(step(10, "caption", text=sentence))
    sources = [source(shard)]
    if cone_path:
        cone = json.loads(Path(cone_path).read_text(encoding="utf-8"))
        if cone.get("root") != name:
            raise ValueError(f"the cone's root is {cone.get('root')}, not {name}")
        steps.append(step(16, "cone", **cone_step(cone)))
        sources.append(source(Path(cone_path)))
    safe = re.sub(r"[^A-Za-z0-9_.\-]", "_", name)
    return {"spec": SPEC, "id": f"place-{safe}", "layer": "V0", "title": name, "seed": seed_of(entry["statement"]),
            "banner": BANNER, "sources": sources, "steps": steps}


# ----------------------------------------------------------------------------------------------------------- CLI

def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    e = sub.add_parser("encounters")
    e.add_argument("--out", default="scenes")
    p = sub.add_parser("place")
    p.add_argument("name")
    p.add_argument("--texts", required=True)
    p.add_argument("--cone")
    p.add_argument("--out", default="scenes")
    c = sub.add_parser("check")
    c.add_argument("dir")
    a = ap.parse_args(argv)
    if a.command == "encounters":
        for spec in encounter_scenes():
            print(f"wrote {write(spec, a.out)} ({len(spec['steps'])} steps, last at {spec['steps'][-1]['at']} s)")
    elif a.command == "place":
        spec = place_scene(a.name, a.texts, a.cone)
        print(f"wrote {write(spec, a.out)} ({len(spec['steps'])} steps)")
    else:
        problems = check(a.dir)
        for problem in problems:
            print("FAIL", problem)
        print(f"check {a.dir}: {len(list(Path(a.dir).glob('*.json')))} specs, {len(problems)} problems")
        return 1 if problems else 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

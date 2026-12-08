from __future__ import annotations

import argparse
import gzip
import hashlib
import importlib.util
import json
import re
import lzma
import math
import statistics
import sys
import time
import tomllib
from collections import deque
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DESCRIPTION = "Measure an aphorism written in a TOML file on Mathlib or on a toy model (docs/aphorism-specs.md)."
FORMAT = "mathrpg-aphorism-spec/1"
KINDS = ("relation", "translations")
CONTEXTS = ("worlds", "whole")
STATISTICS = ("spearman", "share", "mean")
TIES = ("small", "large")
AXIOM_BITS = {"choice": 1, "propext": 2, "quot": 4, "other": 8}
AXIOM_ALIASES = {"Classical.choice": "choice", "choice": "choice", "propext": "propext", "Quot.sound": "quot",
                 "quot": "quot"}
TRANSLATION_PLACES_CAP = 400

MEASURES = {
    "rank": "the place's rank in the whole model: the longest chain of places below it",
    "rank_in_view": "the longest chain below the place inside the view (the context cut at the frame's depth)",
    "closure": "how many places of the view the place stands on, directly or not",
    "uses": "how many places the place uses directly",
    "used_by": "how many places of the view use the place directly",
    "distance": "steps from the context's top down to the place, inside the view",
    "on_chain": "1 if the place is on the longest chain from the top chosen by the frame's tie-break, else 0",
    "near_chain": "1 if the place is on that chain or uses or is used by a place on it directly, else 0",
    "choice": "1 if the place rests on Classical.choice, directly or not, else 0",
    "propext": "1 if the place rests on propext, directly or not, else 0",
    "quot": "1 if the place rests on Quot.sound, directly or not, else 0",
    "other": "1 if the place rests on any other axiom (sorryAx included), directly or not, else 0",
    "folder:<prefix>": "1 if the place's folder (its module in Mathlib) starts with <prefix>, else 0",
    "name:<text>": "1 if the place's name contains <text>, else 0",
    "logic_n": "the level n of the place's statement as written (Πn or Σn; 0 without a quantifier); none for data",
    "sigma": "1 if the statement's outermost quantifier block is existential (Σn), else 0; none for data",
    "hidden": "how many leaves of the statement are defined predicates that could hide quantifiers; none for data",
    "higher": "1 if a quantifier of the statement ranges over functions or sets, else 0; none for data",
}
LOGIC_MEASURES = {"logic_n", "sigma", "hidden", "higher"}
LOGIC_LABEL = re.compile(r"0|[ΠΣ][1-9][0-9]*")
TIE_MEASURES = {"on_chain", "near_chain"}
VIEW_MEASURES = {"rank_in_view", "closure", "used_by", "distance"}

RELATION_KEYS = {"text", "kind", "model", "contexts", "worlds", "statistic", "x", "y", "at_least", "among", "versus",
                 "verdict", "confidence",
                 "threshold", "frames", "note"}
TRANSLATION_KEYS = {"text", "kind", "model", "contexts", "worlds", "measures", "frames", "note"}
FRAME_KEYS = {"cut", "tie"}


class SpecError(ValueError):
    pass


def _module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Model:
    def __init__(self, label: str, names: list[str], down: list[list[int]], rank: list[int], worlds: dict[str, int],
                 axbits: bytearray | None = None, folders: list[str | None] | None = None,
                 logic: list[tuple[int, int, int, int] | None] | None = None):
        self.label = label
        self.names = names
        self.id = {n: i for i, n in enumerate(names)}
        self._down = down
        self.rank = rank
        self.worlds = worlds
        self.axbits = axbits
        self.folders = folders
        self.logic = logic
        self.notes: list[str] = []

    def down(self, i: int):
        return self._down[i]


TABLES = {
    "ranks": ["rank/mathlib.tsv", "rank/mathlib.tsv.xz"],
    "edges": ["rank/mathlib-edges.tsv", "rank/mathlib-edges.tsv.xz"],
    "modules": ["rank/mathlib-modules.tsv", "rank/mathlib-modules.tsv.xz"],
}
LITE = {"ranks": "rank/mathlib-lite.tsv.xz", "edges": "rank/mathlib-lite-edges.tsv.xz",
        "modules": "rank/mathlib-lite-modules.tsv.xz"}
LITE_MANIFEST = "rank/mathlib-lite.json"
FULL_NAMES = {"ranks": "mathlib.tsv.xz", "edges": "mathlib-edges.tsv.xz", "modules": "mathlib-modules.tsv.xz"}


def _open_text(path: Path):
    if str(path).endswith(".xz"):
        return lzma.open(path, "rt", encoding="utf-8")
    if str(path).endswith(".gz"):
        return gzip.open(path, "rt", encoding="utf-8")
    return open(path, encoding="utf-8")


def find_tables(root: Path) -> tuple[dict, bool]:
    full = {k: next((root / q for q in paths if (root / q).exists()), None) for k, paths in TABLES.items()}
    if full["ranks"] is not None and full["edges"] is not None:
        return full, False
    lite = {k: (root / q if (root / q).exists() else None) for k, q in LITE.items()}
    if lite["ranks"] is not None and lite["edges"] is not None:
        return lite, True
    return full, False


class MathlibModel(Model):
    def __init__(self, root: Path = ROOT, lite_only: bool = False):
        if lite_only:
            tables = {k: (root / q if (root / q).exists() else None) for k, q in LITE.items()}
            lite = True
        else:
            tables, lite = find_tables(root)
        if tables["ranks"] is None or tables["edges"] is None or not (root / "topology/world-heights.json").exists():
            raise SpecError("model 'mathlib' needs the Mathlib tables (rank/mathlib-lite*.tsv.xz ship with the "
                            "repository; the full tables are made with Lean or downloaded: docs/aphorism-specs.md, "
                            "'Mathlib data'); a toy model needs nothing")
        self.root = root
        self.lite = lite
        self.tables = tables
        gw = _module(ROOT / "world/gateways.py", "gateways")
        self.graph = gw.Graph(tables["ranks"], tables["edges"])
        heights = json.loads((root / "topology/world-heights.json").read_text(encoding="utf-8"))["worlds"]
        self.label = "mathlib"
        self.names = self.graph.names
        self.id = self.graph.id
        self.rank = self.graph.rank
        self.worlds = {w: self.graph.id[v["top"]] for w, v in sorted(heights.items()) if v["top"] in self.graph.id}
        self._axbits = None
        self._folders = None
        self._logic = None
        self.notes = []
        if lite:
            self.notes.append(f"lite tables: only the places the {len(self.worlds)} worlds stand on "
                              f"({len(self.names)} places); the full tables cover all of Mathlib (docs/aphorism-specs.md)")

    def down(self, i: int):
        return self.graph.down(i)

    @property
    def axbits(self):
        if self._axbits is None:
            path = self.root / "rank/mathlib-axioms.tsv.gz"
            if not path.exists():
                raise SpecError("axiom measures on Mathlib need rank/mathlib-axioms.tsv.gz")
            bit = {"c": 1, "p": 2, "q": 4, "x": 8}
            bits = bytearray([255]) * len(self.names)
            with gzip.open(path, "rt", encoding="utf-8") as fh:
                for line in fh:
                    name, _, code = line.rstrip("\n").partition("\t")
                    i = self.id.get(name)
                    if i is not None:
                        b = 0
                        for ch in code:
                            b |= bit.get(ch, 8)
                        bits[i] = b
            self._axbits = bits
        return self._axbits

    @property
    def logic(self):
        if self._logic is None:
            full = self.root / "rank/mathlib-logic.tsv"
            forms = self.root / "rank/statement-forms.json"
            out: list[tuple[int, int, int, int] | None] = [None] * len(self.names)
            if full.exists():
                with open(full, encoding="utf-8") as fh:
                    header = fh.readline().rstrip("\n").split("\t")
                    for line in fh:
                        r = dict(zip(header, line.rstrip("\n").split("\t")))
                        i = self.id.get(r["name"])
                        if i is not None:
                            out[i] = logic_tuple(r.get("kind", "-"), r.get("n", ""), r.get("hidden", ""),
                                                 r.get("q_fun", ""))
            elif forms.exists():
                data = json.loads(forms.read_text(encoding="utf-8"))
                prev = ""
                for line in data["names"].split("\n") if data["names"] else []:
                    k, c, _, suffix = line.split("\t", 3)
                    name = prev[:int(k)] + suffix
                    prev = name
                    i = self.id.get(name)
                    code = data["codes"][int(c)]
                    if i is not None and len(code) > 1:
                        out[i] = logic_tuple(code[0][0] if code[0] != "0" else "0", code[0][1:] or "0", code[1],
                                             code[4])
                self.notes.append("logic measures from rank/statement-forms.json: only the places on the maps")
            else:
                raise SpecError("logic measures on Mathlib need rank/mathlib-logic.tsv (MathLogic.lean) or "
                                "rank/statement-forms.json (world/statement_audit.py build)")
            self._logic = out
        return self._logic

    @property
    def folders(self):
        if self._folders is None:
            path = self.tables["modules"]
            if path is None:
                raise SpecError("folder measures on Mathlib need rank/mathlib-modules.tsv or a .xz of it")
            out: list[str | None] = [None] * len(self.names)
            with _open_text(path) as fh:
                for line in fh:
                    parts = line.rstrip("\n").split("\t")
                    i = self.id.get(parts[0])
                    if i is not None and len(parts) > 1 and parts[1]:
                        out[i] = parts[1]
            self._folders = out
        return self._folders


def logic_tuple(kind: str, n, hidden, q_fun) -> tuple[int, int, int, int] | None:
    if kind in ("-", "?", ""):
        return None
    n = int(n or 0)
    return (n, 1 if kind == "Σ" and n > 0 else 0, int(hidden or 0), 1 if int(q_fun or 0) > 0 else 0)


def toy_model(data: dict, label: str) -> Model:
    if not isinstance(data, dict):
        raise SpecError("a toy model is a table with [places]")
    unknown = set(data) - {"name", "places", "worlds", "note"}
    if unknown:
        raise SpecError(f"toy model: unknown keys {sorted(unknown)} (allowed: name, places, worlds, note)")
    places = data.get("places")
    if not isinstance(places, dict) or not places:
        raise SpecError("toy model: [places] is missing or empty")
    names = list(places)
    entries: list[dict] = []
    for name in names:
        entry = places[name]
        if isinstance(entry, list):
            entry = {"uses": entry}
        if not isinstance(entry, dict):
            raise SpecError(f"toy model: place '{name}' must be a list of the places it uses or a table")
        bad = set(entry) - {"uses", "axioms", "folder", "logic", "hidden", "higher"}
        if bad:
            raise SpecError(f"toy model: place '{name}' has unknown keys {sorted(bad)} (allowed: uses, axioms, folder, "
                            "logic, hidden, higher)")
        uses = entry.get("uses", [])
        if not isinstance(uses, list) or not all(isinstance(u, str) for u in uses):
            raise SpecError(f"toy model: 'uses' of '{name}' must be a list of names")
        axioms = entry.get("axioms", [])
        if not isinstance(axioms, list) or not all(isinstance(a, str) for a in axioms):
            raise SpecError(f"toy model: 'axioms' of '{name}' must be a list of names")
        folder = entry.get("folder")
        if folder is not None and not isinstance(folder, str):
            raise SpecError(f"toy model: 'folder' of '{name}' must be text")
        level = entry.get("logic")
        if level is not None and (not isinstance(level, str) or not LOGIC_LABEL.fullmatch(level)):
            raise SpecError(f"toy model: 'logic' of '{name}' must be a level such as Π2, Σ1 or 0")
        hidden = entry.get("hidden", 0)
        if not isinstance(hidden, int) or isinstance(hidden, bool) or hidden < 0:
            raise SpecError(f"toy model: 'hidden' of '{name}' must be a whole number")
        higher = entry.get("higher", False)
        if not isinstance(higher, bool):
            raise SpecError(f"toy model: 'higher' of '{name}' must be true or false")
        if level is None and ("hidden" in entry or "higher" in entry):
            raise SpecError(f"toy model: '{name}' has 'hidden' or 'higher' but no 'logic' level")
        form = None if level is None else logic_tuple("0" if level == "0" else level[0], level[1:] or "0", hidden,
                                                     1 if higher else 0)
        entries.append({"uses": uses, "axioms": axioms, "folder": folder, "logic": form})
    index = {n: i for i, n in enumerate(names)}
    implicit = []
    for entry in list(entries):
        for u in entry["uses"]:
            if u not in index:
                index[u] = len(names)
                names.append(u)
                entries.append({"uses": [], "axioms": [], "folder": None, "logic": None})
                implicit.append(u)
    n = len(names)
    down = [sorted({index[u] for u in e["uses"] if index[u] != i}) for i, e in enumerate(entries)]
    rank = _toy_ranks(names, down)
    own = bytearray(n)
    for i, e in enumerate(entries):
        for a in e["axioms"]:
            own[i] |= AXIOM_BITS[AXIOM_ALIASES.get(a, "other")]
    axbits = bytearray(n)
    for v in sorted(range(n), key=lambda i: rank[i]):
        b = own[v]
        for u in down[v]:
            b |= axbits[u]
        axbits[v] = b
    folders = [e["folder"] for e in entries]
    worlds_raw = data.get("worlds")
    if worlds_raw is None:
        used = {u for d in down for u in d}
        worlds = {names[i]: i for i in range(n) if i not in used}
    else:
        if not isinstance(worlds_raw, dict) or not worlds_raw:
            raise SpecError("toy model: [worlds] must map world names to top places")
        worlds = {}
        for w, top in worlds_raw.items():
            if top not in index:
                raise SpecError(f"toy model: world '{w}' has top '{top}', which is not a place")
            worlds[w] = index[top]
    model = Model(label, names, down, rank, worlds, axbits, folders, [e["logic"] for e in entries])
    if implicit:
        model.notes.append("places named only in 'uses' (added with no uses of their own): " + ", ".join(implicit))
    return model


def _toy_ranks(names: list[str], down: list[list[int]]) -> list[int]:
    n = len(names)
    rank = [-1] * n
    state = bytearray(n)
    for start in range(n):
        if state[start]:
            continue
        stack = [(start, 0)]
        path = [start]
        state[start] = 1
        while stack:
            v, k = stack[-1]
            if k < len(down[v]):
                stack[-1] = (v, k + 1)
                u = down[v][k]
                if state[u] == 1:
                    cycle = path[path.index(u):] + [u]
                    raise SpecError("toy model has a cycle: " + " uses ".join(names[i] for i in cycle))
                if state[u] == 0:
                    state[u] = 1
                    stack.append((u, 0))
                    path.append(u)
            else:
                rank[v] = max((rank[u] + 1 for u in down[v]), default=0)
                state[v] = 2
                stack.pop()
                path.pop()
    return rank


def load_spec(path: Path) -> dict:
    try:
        with open(path, "rb") as fh:
            spec = tomllib.load(fh)
    except FileNotFoundError:
        raise SpecError(f"{path}: no such file") from None
    except tomllib.TOMLDecodeError as e:
        raise SpecError(f"{path}: not valid TOML ({e})") from None
    return spec


def load_model(spec: dict, base: Path) -> Model:
    model = spec.get("model", "mathlib")
    if model == "mathlib":
        return MathlibModel()
    if isinstance(model, dict):
        return toy_model(model, model.get("name", "inline toy model"))
    if isinstance(model, str):
        path = (base / model).resolve()
        data = load_spec(path)
        return toy_model(data, data.get("name", path.name))
    raise SpecError("'model' must be \"mathlib\", the path of a toy model file, or a [model] table")


def _measure_ok(name: str) -> bool:
    if "<" in name or ">" in name:
        return False
    if name in MEASURES:
        return True
    for prefix in ("folder:", "name:"):
        if name.startswith(prefix) and len(name) > len(prefix):
            return True
    return False


def _need_measure(spec: dict, key: str, required: bool = True) -> str | None:
    value = spec.get(key)
    if value is None:
        if required:
            raise SpecError(f"'{key}' is missing: one of the measures (run: aphorism_spec.py measures)")
        return None
    if not isinstance(value, str) or not _measure_ok(value):
        raise SpecError(f"'{key}' = {value!r} is not a measure (run: aphorism_spec.py measures)")
    return value


def validate(spec: dict) -> dict:
    if not isinstance(spec.get("text"), str) or not spec["text"].strip():
        raise SpecError("'text' is missing: the aphorism in words (it is a label; it is not interpreted)")
    kind = spec.get("kind", "relation")
    if kind not in KINDS:
        raise SpecError(f"'kind' = {kind!r}: use one of {', '.join(KINDS)}")
    allowed = RELATION_KEYS if kind == "relation" else TRANSLATION_KEYS
    unknown = set(spec) - allowed
    if unknown:
        raise SpecError(f"unknown keys {sorted(unknown)} for kind '{kind}' (allowed: {', '.join(sorted(allowed))})")
    contexts = spec.get("contexts", "worlds")
    if contexts not in CONTEXTS:
        raise SpecError(f"'contexts' = {contexts!r}: use one of {', '.join(CONTEXTS)}")
    worlds = spec.get("worlds")
    if worlds is not None and (not isinstance(worlds, list) or not all(isinstance(w, str) for w in worlds)):
        raise SpecError("'worlds' must be a list of world names")
    frames = spec.get("frames", {})
    if not isinstance(frames, dict) or set(frames) - FRAME_KEYS:
        raise SpecError("[frames] takes only 'cut' and 'tie'")
    cuts = frames.get("cut", ["all"])
    if not isinstance(cuts, list) or not cuts:
        raise SpecError("frames.cut must be a non-empty list of \"all\" and depths (whole numbers >= 1)")
    for c in cuts:
        if not (c == "all" or (isinstance(c, int) and not isinstance(c, bool) and c >= 1)):
            raise SpecError(f"frames.cut: {c!r} is neither \"all\" nor a depth >= 1")
    if contexts == "whole" and cuts != ["all"]:
        raise SpecError("contexts = \"whole\" has no cut: leave frames.cut out or set it to [\"all\"]")
    ties = frames.get("tie", ["small"])
    if not isinstance(ties, list) or not ties or any(t not in TIES for t in ties):
        raise SpecError(f"frames.tie must be a non-empty list of {', '.join(TIES)}")
    verdict = spec.get("verdict", "point")
    if verdict not in ("point", "interval"):
        raise SpecError(f"'verdict' = {verdict!r}: use \"point\" or \"interval\"")
    confidence = spec.get("confidence", 0.95)
    if not isinstance(confidence, (int, float)) or isinstance(confidence, bool) or not 0.5 <= confidence < 1:
        raise SpecError("'confidence' must be a number from 0.5 to below 1 (default 0.95)")
    if kind == "translations" and ("verdict" in spec or "confidence" in spec):
        raise SpecError("'verdict' and 'confidence' are for kind \"relation\"")
    out = {"text": spec["text"], "kind": kind, "verdict": verdict, "confidence": confidence, "contexts": contexts, "worlds": worlds,
           "cuts": [None if c == "all" else c for c in cuts], "ties": ties}
    if kind == "relation":
        statistic = spec.get("statistic")
        if statistic not in STATISTICS:
            raise SpecError(f"'statistic' = {statistic!r}: use one of {', '.join(STATISTICS)}")
        out["statistic"] = statistic
        out["x"] = _need_measure(spec, "x")
        out["y"] = _need_measure(spec, "y", required=statistic == "spearman")
        if statistic != "spearman" and out["y"] is not None:
            raise SpecError(f"'y' is used only by spearman, not by {statistic}")
        at_least = spec.get("at_least", 1)
        if statistic != "share" and "at_least" in spec:
            raise SpecError("'at_least' is used only by share")
        if not isinstance(at_least, (int, float)) or isinstance(at_least, bool):
            raise SpecError("'at_least' must be a number")
        out["at_least"] = at_least
        out["among"] = _need_measure(spec, "among", required=False)
        out["versus"] = _need_measure(spec, "versus", required=False)
        if out["versus"] is not None and statistic == "spearman":
            raise SpecError("'versus' works with share and mean (a difference of two groups), not with spearman")
        threshold = spec.get("threshold")
        if not isinstance(threshold, (int, float)) or isinstance(threshold, bool):
            raise SpecError("'threshold' is missing: the verdict holds when the statistic is at least this number")
        out["threshold"] = threshold
        used = [m for m in (out["x"], out["y"], out["among"], out["versus"]) if m]
    else:
        measures = spec.get("measures")
        if not isinstance(measures, list) or len(measures) < 2:
            raise SpecError("'measures' must list at least two measures (the translations to compare)")
        for m in measures:
            if not isinstance(m, str) or not _measure_ok(m):
                raise SpecError(f"'measures': {m!r} is not a measure (run: aphorism_spec.py measures)")
        out["measures"] = measures
        used = list(measures)
    out["used"] = used
    return out


def view_of(model: Model, top: int, cut: int | None, whole: bool) -> dict[int, int | None]:
    if whole:
        dist: dict[int, int | None] = {i: None for i in range(len(model.names))}
        dist[top] = 0
        queue = deque([top])
        while queue:
            v = queue.popleft()
            for u in model.down(v):
                if dist[u] is None and u != top:
                    dist[u] = dist[v] + 1
                    queue.append(u)
        return dist
    dist = {top: 0}
    queue = deque([top])
    while queue:
        v = queue.popleft()
        if cut is not None and dist[v] == cut:
            continue
        for u in model.down(v):
            if u not in dist:
                dist[u] = dist[v] + 1
                queue.append(u)
    return dist


def longest_chain(model: Model, top: int, tie: str) -> list[int]:
    chain = [top]
    v = top
    while model.rank[v] > 0:
        options = sorted((u for u in set(model.down(v)) if model.rank[u] == model.rank[v] - 1),
                         key=lambda u: model.names[u])
        if not options:
            break
        v = options[0] if tie == "small" else options[-1]
        chain.append(v)
    return chain


def whole_top(model: Model, tie: str) -> int:
    best = max(model.rank)
    options = sorted((i for i, r in enumerate(model.rank) if r == best), key=lambda i: model.names[i])
    return options[0] if tie == "small" else options[-1]


class View:
    def __init__(self, model: Model, top: int, dist: dict[int, int | None]):
        self.model = model
        self.top = top
        self.dist = dist
        self.places = sorted(dist, key=lambda i: (model.rank[i], model.names[i]))
        self.inside = set(self.places)
        self._cache: dict[str, dict[int, float | None]] = {}

    def measure(self, name: str, chain: list[int] | None) -> dict[int, float | None]:
        key = name if name not in TIE_MEASURES else f"{name}@{','.join(map(str, chain or []))}"
        if key not in self._cache:
            self._cache[key] = self._compute(name, chain)
        return self._cache[key]

    def _compute(self, name: str, chain: list[int] | None) -> dict[int, float | None]:
        m = self.model
        places = self.places
        if name == "rank":
            return {i: float(m.rank[i]) for i in places}
        if name == "uses":
            return {i: float(len(set(m.down(i)))) for i in places}
        if name == "distance":
            return {i: (None if self.dist[i] is None else float(self.dist[i])) for i in places}
        if name == "used_by":
            count = dict.fromkeys(places, 0)
            for v in places:
                for u in set(m.down(v)):
                    if u in self.inside:
                        count[u] += 1
            return {i: float(c) for i, c in count.items()}
        if name == "rank_in_view":
            r: dict[int, int] = {}
            for v in places:
                rv = m.rank[v]
                r[v] = max((r[u] + 1 for u in m.down(v) if u in self.inside and m.rank[u] < rv), default=0)
            return {i: float(x) for i, x in r.items()}
        if name == "closure":
            pos = {v: k for k, v in enumerate(places)}
            bits: dict[int, int] = {}
            for v in places:
                b = 0
                rv = m.rank[v]
                for u in m.down(v):
                    if u in self.inside and m.rank[u] < rv:
                        b |= bits[u] | (1 << pos[u])
                bits[v] = b
            return {i: float(b.bit_count()) for i, b in bits.items()}
        if name in ("on_chain", "near_chain"):
            on = set(chain or [])
            if name == "near_chain":
                near = set(on)
                for v in on:
                    near.update(m.down(v))
                for v in places:
                    if on.intersection(m.down(v)):
                        near.add(v)
                on = near
            return {i: (1.0 if i in on else 0.0) for i in places}
        if name in AXIOM_BITS:
            bits = m.axbits
            bit = AXIOM_BITS[name]
            return {i: (None if bits[i] == 255 else (1.0 if bits[i] & bit else 0.0)) for i in places}
        if name.startswith("folder:"):
            prefix = name[len("folder:"):]
            folders = m.folders
            return {i: (None if folders[i] is None and m.label == "mathlib" else
                        (1.0 if (folders[i] or "").startswith(prefix) else 0.0)) for i in places}
        if name in LOGIC_MEASURES:
            forms = m.logic
            if forms is None:
                raise SpecError(f"measure {name!r}: this model has no logic levels (toy places take a logic level such as Π2)")
            k = ("logic_n", "sigma", "hidden", "higher").index(name)
            return {i: (None if forms[i] is None else float(forms[i][k])) for i in places}
        if name.startswith("name:"):
            text = name[len("name:"):]
            return {i: (1.0 if text in m.names[i] else 0.0) for i in places}
        raise SpecError(f"unknown measure {name!r}")


def _group(view: View, among: str | None, chain) -> list[int]:
    if among is None:
        return view.places
    flag = view.measure(among, chain)
    return [i for i in view.places if flag[i] is not None and flag[i] >= 1]


def _one_statistic(view: View, s: dict, group: list[int], chain, spearman) -> tuple[float, float | None, int] | None:
    xs = view.measure(s["x"], chain)
    if s["statistic"] == "spearman":
        ys = view.measure(s["y"], chain)
        pairs = [(xs[i], ys[i]) for i in group if xs[i] is not None and ys[i] is not None]
        rho = spearman([a for a, _ in pairs], [b for _, b in pairs])
        return None if rho is None else (rho, None, len(pairs))
    values = [xs[i] for i in group if xs[i] is not None]
    if not values:
        return None
    n = len(values)
    if s["statistic"] == "share":
        p = sum(v >= s["at_least"] for v in values) / n
        return (p, p * (1 - p), n)
    mean = sum(values) / n
    var = sum((v - mean) ** 2 for v in values) / (n - 1) if n > 1 else 0.0
    return (mean, var, n)


T975 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262, 10: 2.228,
        11: 2.201, 12: 2.179, 13: 2.160, 14: 2.145, 15: 2.131, 16: 2.120, 17: 2.110, 18: 2.101, 19: 2.093, 20: 2.086,
        21: 2.080, 22: 2.074, 23: 2.069, 24: 2.064, 25: 2.060, 26: 2.056, 27: 2.052, 28: 2.048, 29: 2.045, 30: 2.042,
        40: 2.021, 60: 2.000, 120: 1.980}


def t_quantile(df: int, confidence: float) -> float:
    z = statistics.NormalDist().inv_cdf(0.5 + confidence / 2)
    if abs(confidence - 0.95) > 1e-12 or df > 120:
        return z
    keys = sorted(T975)
    for k in keys:
        if df <= k:
            return T975[k]
    return z


def wilson(p: float, n: int, z: float) -> tuple[float, float]:
    c = (p + z * z / (2 * n)) / (1 + z * z / n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return (c - h, c + h)


def interval(s: dict, one, other) -> tuple[float, float] | None:
    z = statistics.NormalDist().inv_cdf(0.5 + s["confidence"] / 2)
    value, var, n = one
    if other is None:
        if s["statistic"] == "spearman":
            if n < 4 or abs(value) >= 1:
                return None
            se = math.sqrt((1 + value * value / 2) / (n - 3))
            return (math.tanh(math.atanh(value) - z * se), math.tanh(math.atanh(value) + z * se))
        if s["statistic"] == "share":
            return wilson(value, n, z)
        if n < 2:
            return None
        h = t_quantile(n - 1, s["confidence"]) * math.sqrt(var / n)
        return (value - h, value + h)
    value2, var2, n2 = other
    se = math.sqrt(var / n + var2 / n2)
    d = value - value2
    return (d - z * se, d + z * se)


def relation_value(view: View, s: dict, chain, spearman) -> tuple[float, tuple[float, float] | None] | None:
    one = _one_statistic(view, s, _group(view, s["among"], chain), chain, spearman)
    if one is None:
        return None
    if s["versus"] is None:
        return one[0], (interval(s, one, None) if s["verdict"] == "interval" else None)
    other = _one_statistic(view, s, _group(view, s["versus"], chain), chain, spearman)
    if other is None:
        return None
    return one[0] - other[0], (interval(s, one, other) if s["verdict"] == "interval" else None)


def interval_state(ci: tuple[float, float] | None, threshold: float) -> str:
    if ci is None:
        return "undecided"
    if ci[0] > threshold:
        return "holds"
    if ci[1] < threshold:
        return "fails"
    return "undecided"


def summarise_interval(per_context: dict, threshold: float, reference: str) -> dict:
    out = {}
    for key, shift in (("at", 0.0), ("minus", -0.1), ("plus", 0.1)):
        t = threshold + shift
        decided_same = undecided_ref = holds = fails = counted = 0
        for frames in per_context.values():
            states = [interval_state(v["ci"], t) for v in frames.values() if v is not None]
            ref = frames.get(reference)
            if not states or ref is None:
                continue
            counted += 1
            r = interval_state(ref["ci"], t)
            holds += r == "holds"
            fails += r == "fails"
            undecided_ref += r == "undecided"
            decided_same += states[0] != "undecided" and all(x == states[0] for x in states)
        out[key] = {"contexts": counted,
                    "invariance": round(decided_same / counted, 4) if counted else None,
                    "holds": round(holds / counted, 4) if counted else None,
                    "fails": round(fails / counted, 4) if counted else None,
                    "undecided": round(undecided_ref / counted, 4) if counted else None}
    return out


def frame_name(cut: int | None, tie: str) -> str:
    return f"cut {'all' if cut is None else cut}, tie {tie}"


def contexts_of(model: Model, s: dict) -> list[str]:
    if s["contexts"] == "whole":
        return ["whole model"]
    names = list(model.worlds)
    if s["worlds"] is not None:
        missing = [w for w in s["worlds"] if w not in model.worlds]
        if missing:
            raise SpecError(f"worlds not in model '{model.label}': {', '.join(missing[:10])}")
        names = list(s["worlds"])
    if not names:
        raise SpecError(f"model '{model.label}' has no worlds")
    return names


def run(spec: dict, model: Model, log=lambda *a: None) -> dict:
    t0 = time.time()
    lab = _module(ROOT / "world/aphorism_lab.py", "aphorism_lab")
    s = validate(spec)
    for m in s["used"]:
        if m in AXIOM_BITS:
            model.axbits
        if m.startswith("folder:"):
            model.folders
    contexts = contexts_of(model, s)
    whole = s["contexts"] == "whole"
    if whole and model.label == "mathlib":
        raise SpecError("contexts = \"whole\" is for toy models; Mathlib is too large for one view: use \"worlds\"")
    frames = [(c, t) for c in s["cuts"] for t in s["ties"]]
    reference = frame_name(*frames[0])
    result = {"format": FORMAT, "spec": spec, "model": {"label": model.label, "places": len(model.names)},
              "notes": list(model.notes), "contexts": len(contexts), "frames": [frame_name(*f) for f in frames],
              "reference_frame": reference}
    if s["kind"] == "relation":
        per_context: dict[str, dict[str, float | None]] = {}
        per_context_ci: dict[str, dict[str, dict | None]] = {}
        for k, ctx in enumerate(contexts):
            per_context[ctx] = {}
            per_context_ci[ctx] = {}
            for cut in s["cuts"]:
                view = None
                for tie in s["ties"]:
                    top = whole_top(model, tie) if whole else model.worlds[ctx]
                    if view is None or view.top != top:
                        view = View(model, top, view_of(model, top, cut, whole))
                    chain = longest_chain(model, top, tie) if set(s["used"]) & TIE_MEASURES else None
                    v = relation_value(view, s, chain, lab.spearman)
                    name = frame_name(cut, tie)
                    per_context[ctx][name] = None if v is None else round(v[0], 6)
                    per_context_ci[ctx][name] = None if v is None else {
                        "value": round(v[0], 6), "ci": None if v[1] is None else [round(v[1][0], 6), round(v[1][1], 6)]}
            if k % 25 == 0 and len(contexts) > 25:
                log(f"  {k + 1}/{len(contexts)} contexts ({time.time() - t0:.0f} s)")
        refs = [v[reference] for v in per_context.values() if v.get(reference) is not None]
        result["threshold"] = s["threshold"]
        result["summary"] = lab.summarise(per_context, s["threshold"], reference)
        if s["verdict"] == "interval":
            result["verdict"] = {"kind": "interval", "confidence": s["confidence"]}
            result["summary_interval"] = summarise_interval(per_context_ci, s["threshold"], reference)
            result["per_context_ci"] = per_context_ci
        result["reference_values"] = ({"n": len(refs), "min": min(refs), "median": statistics.median(refs),
                                       "max": max(refs)} if refs else {"n": 0})
        result["per_context"] = per_context
    else:
        cut, tie = frames[0]
        if whole:
            top = whole_top(model, tie)
            view = View(model, top, view_of(model, top, cut, True))
            units = view.places
            if len(units) > TRANSLATION_PLACES_CAP:
                raise SpecError(f"translations over the places of the whole model need at most "
                                f"{TRANSLATION_PLACES_CAP} places (this model has {len(units)}): use contexts = \"worlds\"")
            chain = longest_chain(model, top, tie)
            columns = {m: [view.measure(m, chain)[i] for i in units] for m in s["measures"]}
            labels = [model.names[i] for i in units]
        else:
            columns = {m: [] for m in s["measures"]}
            labels = []
            for ctx in contexts:
                top = model.worlds[ctx]
                view = View(model, top, view_of(model, top, cut, False))
                chain = longest_chain(model, top, tie)
                for m in s["measures"]:
                    columns[m].append(view.measure(m, chain)[top])
                labels.append(ctx)
        keep = [k for k in range(len(labels)) if all(columns[m][k] is not None for m in s["measures"])]
        columns = {m: [float(columns[m][k]) for k in keep] for m in s["measures"]}
        if len(keep) < 3:
            raise SpecError(f"translations need at least 3 units with every measure defined (found {len(keep)})")
        result["units"] = "places of the whole model" if whole else "the tops of the worlds"
        result["translations"] = lab.contradiction(columns)
        result["values"] = {labels[k]: {m: columns[m][j] for m in s["measures"]} for j, k in enumerate(keep)}
    result["seconds"] = round(time.time() - t0, 3)
    return result


def _xz(lines, path: Path, extreme: bool) -> str:
    preset = 9 | lzma.PRESET_EXTREME if extreme else 6
    with lzma.open(path, "wt", encoding="utf-8", preset=preset, newline="\n") as fh:
        for line in lines:
            fh.write(line + "\n")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _mathlib_rev(root: Path) -> str | None:
    try:
        manifest = json.loads((root / "lake-manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return next((p.get("rev") for p in manifest.get("packages", []) if p.get("name") == "mathlib"), None)


def pack(root: Path, lite_dir: Path | None, full_dir: Path | None, log=print) -> dict:
    tables, is_lite = find_tables(root)
    if is_lite or any(tables[k] is None for k in ("ranks", "edges", "modules")):
        raise SpecError("pack needs the full tables rank/mathlib.tsv, rank/mathlib-edges.tsv and rank/mathlib-modules.tsv")
    model = MathlibModel(root)
    g = model.graph
    out = {"mathlib_rev": _mathlib_rev(root), "files": {}}
    if lite_dir is not None:
        mask = g.closure(list(model.worlds.values()))
        keep = [i for i in range(len(g.names)) if mask[i]]
        names = {g.names[i] for i in keep}
        lite_dir.mkdir(parents=True, exist_ok=True)
        with _open_text(tables["ranks"]) as fh:
            rank_lines = [line.rstrip("\n") for line in fh if line.split("\t", 1)[0] in names]
        with _open_text(tables["modules"]) as fh:
            module_lines = [line.rstrip("\n") for line in fh if line.split("\t", 1)[0] in names]
        edge_lines = ["\t".join([g.names[i]] + [g.names[j] for j in g.down(i)]) for i in keep]
        sha = {}
        for key, lines in (("ranks", rank_lines), ("edges", edge_lines), ("modules", module_lines)):
            path = lite_dir / Path(LITE[key]).name
            log(f"writing {path} ({len(lines)} lines)")
            sha[Path(LITE[key]).name] = _xz(lines, path, extreme=True)
        out["files"].update(sha)
        manifest = {"format": "mathlib-lite/1", "mathlib_rev": out["mathlib_rev"], "worlds": len(model.worlds),
                    "places": len(keep), "of_places": len(g.names),
                    "edges": sum(len(g.down(i)) for i in keep), "of_edges": g.edges, "sha256": sha}
        (lite_dir / Path(LITE_MANIFEST).name).write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    if full_dir is not None:
        full_dir.mkdir(parents=True, exist_ok=True)
        sums = []
        for key, name in FULL_NAMES.items():
            path = full_dir / name
            log(f"writing {path}")
            with _open_text(tables[key]) as fh:
                digest = _xz((line.rstrip("\n") for line in fh), path, extreme=False)
            out["files"][name] = digest
            sums.append(f"{digest}  {name}")
        (full_dir / "SHA256SUMS").write_text("\n".join(sums) + "\n", encoding="utf-8")
        (full_dir / "MATHLIB_REV").write_text(f"{out['mathlib_rev']}\n", encoding="utf-8")
    return out


def report(result: dict) -> list[str]:
    spec = result["spec"]
    lines = [f"Aphorism: {spec['text']}",
             f"Model: {result['model']['label']} ({result['model']['places']} places); contexts: {result['contexts']}",
             f"Frames: {'; '.join(result['frames'])} (reference: {result['reference_frame']})"]
    lines += [f"Note: {n}" for n in result["notes"]]
    if "summary" in result:
        r = result["reference_values"]
        if r["n"]:
            lines.append(f"Statistic in the reference frame: min {r['min']:.4g}, median {r['median']:.4g}, "
                         f"max {r['max']:.4g} over {r['n']} contexts; threshold {result['threshold']}")
        else:
            lines.append("Statistic in the reference frame: undefined in every context")
        for key, label in (("at", "at the threshold"), ("minus", "threshold - 0.1"), ("plus", "threshold + 0.1")):
            v = result["summary"][key]
            lines.append(f"  {label:17} contexts {v['contexts']:>4}  invariance {_fmt(v['invariance'])}  "
                         f"universality {_fmt(v['universality'])}")
        lines.append("Invariance: share of contexts whose verdict is the same in every frame. Universality: share of "
                     "contexts where the verdict holds in the reference frame. Computed, not proved.")
        if "summary_interval" in result:
            lines.append(f"Interval verdicts ({result['verdict']['confidence']:.0%} confidence): holds when the interval lies "
                         "above the threshold, fails when below, undecided otherwise")
            for key, label in (("at", "at the threshold"), ("minus", "threshold - 0.1"), ("plus", "threshold + 0.1")):
                v = result["summary_interval"][key]
                lines.append(f"  {label:17} invariance {_fmt(v['invariance'])}  holds {_fmt(v['holds'])}  "
                             f"fails {_fmt(v['fails'])}  undecided {_fmt(v['undecided'])}")
    else:
        t = result["translations"]
        lines.append(f"Translations over {t['worlds']} units ({result['units']}): {', '.join(t['readings'])}")
        lines.append(f"  pairs on which two translations give opposite orders: {t['disagreeing_pairs']} of "
                     f"{t['pairs']} ({_fmt(t['disagreeing_share'])})")
        lines.append(f"  3-cycles of the majority order: {t['majority_3_cycles']} of {t['triples']} triples")
        for pair, rho in t["spearman"].items():
            lines.append(f"  spearman {pair}: {_fmt(rho)}")
        lines.append("A claim is clear when its translations agree. Computed, not proved.")
    lines.append(f"({result['seconds']} s)")
    return lines


def _fmt(v) -> str:
    return "n/a" if v is None or (isinstance(v, float) and math.isnan(v)) else f"{v:.4g}"


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=DESCRIPTION)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("measures", help="list the measures and statistics")
    c = sub.add_parser("check", help="check a spec and its model without measuring")
    c.add_argument("spec", type=Path)
    r = sub.add_parser("run", help="measure a spec")
    r.add_argument("spec", type=Path)
    r.add_argument("--out", type=Path)
    k = sub.add_parser("pack", help="write the compressed Mathlib tables (needs the full tables)")
    k.add_argument("--lite", type=Path, help="folder for the lite tables (the repository's rank/)")
    k.add_argument("--full", type=Path, help="folder for the full tables (release files; outside the repository)")
    args = ap.parse_args(argv)
    if args.cmd == "pack":
        if args.lite is None and args.full is None:
            print("error: give --lite, --full or both", file=sys.stderr)
            return 2
        try:
            result = pack(ROOT, args.lite, args.full)
        except SpecError as e:
            print(f"error: {e}", file=sys.stderr)
            return 2
        for name, digest in result["files"].items():
            print(f"{digest}  {name}")
        return 0
    if args.cmd == "measures":
        for name, about in MEASURES.items():
            print(f"{name:18} {about}")
        print(f"\nstatistics: {', '.join(STATISTICS)}; kinds: {', '.join(KINDS)}; contexts: {', '.join(CONTEXTS)}; "
              f"ties: {', '.join(TIES)}")
        return 0
    try:
        spec = load_spec(args.spec)
        s = validate(spec)
        model = load_model(spec, args.spec.resolve().parent)
        contexts = contexts_of(model, s)
        if args.cmd == "check":
            print(f"ok: '{s['text']}' ({s['kind']}) on {model.label}, {len(model.names)} places, "
                  f"{len(contexts)} contexts, {len(s['cuts']) * len(s['ties'])} frames")
            for n in model.notes:
                print(f"note: {n}")
            return 0
        result = run(spec, model, log=lambda m: print(m, file=sys.stderr, flush=True))
    except SpecError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    print("\n".join(report(result)))
    if args.out:
        args.out.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

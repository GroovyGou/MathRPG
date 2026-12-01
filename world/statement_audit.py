from __future__ import annotations

import argparse
import gzip
import hashlib
import importlib.util
import json
import lzma
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FORMAT = "mathrpg-statement-audit/1"
FORMS_FORMAT = "mathrpg-statement-forms/1"
COLUMNS = ("name", "kind", "n", "quantifiers", "hidden", "mixed", "source", "module", "q_fun", "q_type", "fun_kind",
           "fun_n")
CLASSES = ("0", "Π1", "Π2", "Π3+", "Σ")
HIDDEN_CAP = 12
PROJECT = "RH project"
RH_NAMED = frozenset({"Development", "GroundTheory", "Main"})
RH_TOP = "riemannHypothesis"
TARGET = "mathrpg_audit_target"
DEFINITION = ("The form of a statement as Lean writes it (MathLogic.lean, design/logical-complexity.md): its level Πn "
              "or Σn (alternating quantifier blocks along the deepest path, outermost kind first), its hidden leaves "
              "(defined predicates that could add quantifiers if unfolded), and whether a quantifier ranges over "
              "functions or sets (higher). Nothing is unfolded: the form is an upper bound for the statement as "
              "written, never the least level of the mathematics.")


def _module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def open_text(path: Path):
    s = str(path)
    if s.endswith(".gz"):
        return gzip.open(path, "rt", encoding="utf-8")
    if s.endswith(".xz"):
        return lzma.open(path, "rt", encoding="utf-8")
    return open(path, encoding="utf-8")


def label_of(kind: str, n) -> str:
    if kind in ("-", "?", ""):
        return kind or "-"
    if kind == "0" or str(n) == "0":
        return "0"
    return f"{kind}{n}"


def split_label(label: str) -> tuple[str, int | None]:
    if label in ("-", "?"):
        return label, None
    if label == "0":
        return "0", 0
    return label[0], int(label[1:])


def _int(value) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def form_of(row: dict) -> dict:
    label = label_of(row.get("kind", "-"), row.get("n", ""))
    if label in ("-", "?"):
        return {"label": label, "source": row.get("source", "none")}
    fun_kind = row.get("fun_kind") or ""
    return {
        "label": label,
        "hidden": _int(row.get("hidden")),
        "quantifiers": _int(row.get("quantifiers")),
        "mixed": row.get("mixed") == "1",
        "source": row.get("source", "type"),
        "q_fun": _int(row.get("q_fun")),
        "q_type": _int(row.get("q_type")),
        "fun_label": label_of(fun_kind, row.get("fun_n", "")) if fun_kind else None,
    }


def class_of(label: str) -> str | None:
    kind, n = split_label(label)
    if n is None:
        return None
    if n == 0:
        return "0"
    if kind == "Σ":
        return "Σ"
    return "Π1" if n == 1 else "Π2" if n == 2 else "Π3+"


def read_rows(path: Path):
    with open_text(path) as fh:
        header = fh.readline().rstrip("\n").split("\t")
        if header[:3] != ["name", "kind", "n"]:
            raise ValueError(f"{path}: not a #place_logic table (header {header[:3]})")
        for line in fh:
            parts = line.rstrip("\n").split("\t")
            yield dict(zip(header, parts + [""] * (len(header) - len(parts))))


class Distribution:
    def __init__(self):
        self.places = 0
        self.labels: dict[str, int] = {}
        self.n: dict[int, int] = {}
        self.hidden: dict[int, int] = {}
        self.hidden_sum = 0
        self.higher = 0
        self.fun: dict[str, int] = {}

    def add(self, form: dict):
        self.places += 1
        label = form["label"]
        self.labels[label] = self.labels.get(label, 0) + 1
        _, n = split_label(label)
        if n is None:
            return
        self.n[n] = self.n.get(n, 0) + 1
        h = min(form["hidden"], HIDDEN_CAP)
        self.hidden[h] = self.hidden.get(h, 0) + 1
        self.hidden_sum += form["hidden"]
        self.higher += form["q_fun"] > 0
        f = form.get("fun_label") or "0"
        self.fun[f] = self.fun.get(f, 0) + 1

    @property
    def levelled(self) -> int:
        return sum(self.n.values())

    def classes(self) -> dict[str, int]:
        out = dict.fromkeys(CLASSES, 0)
        for label, c in self.labels.items():
            k = class_of(label)
            if k is not None:
                out[k] += c
        return out

    def to_json(self) -> dict:
        lv = self.levelled
        cls = self.classes()
        sigma = cls["Σ"]
        return {
            "places": self.places,
            "levelled": lv,
            "labels": [[k, self.labels[k]] for k in sorted(self.labels, key=label_order)],
            "n": [[k, self.n[k]] for k in sorted(self.n)],
            "classes": [[k, cls[k]] for k in CLASSES],
            "hidden": [[k, self.hidden[k]] for k in sorted(self.hidden)],
            "hidden_cap": HIDDEN_CAP,
            "mean_hidden": round(self.hidden_sum / lv, 6) if lv else None,
            "higher": self.higher,
            "share_higher": round(self.higher / lv, 6) if lv else None,
            "share_n_ge_2": round(sum(c for k, c in self.n.items() if k >= 2) / lv, 6) if lv else None,
            "share_sigma": round(sigma / lv, 6) if lv else None,
            "fun": [[k, self.fun[k]] for k in sorted(self.fun, key=label_order)],
        }


def label_order(label: str) -> tuple:
    kind, n = split_label(label)
    if n is None:
        return (2, 0, label)
    return (0 if n == 0 else 1, n, 0 if kind == "Π" else 1)


def counts_of(dist: dict, key: str) -> dict:
    return {(int(k) if key in ("n", "hidden") else k): v for k, v in dist.get(key, [])}


def standing(dist: dict, label: str, hidden: int | None = None) -> dict | None:
    kind, n = split_label(label)
    total = dist.get("levelled") or 0
    if n is None or not total:
        return None
    ns = counts_of(dist, "n")
    below = sum(c for k, c in ns.items() if k < n)
    same = ns.get(n, 0)
    labels = counts_of(dist, "labels")
    out = {
        "levelled": total,
        "below": round(below / total, 6),
        "at_least": round((total - below) / total, 6),
        "percentile": round(100 * (below + same / 2) / total, 2),
        "label_share": round(labels.get(label, 0) / total, 6),
    }
    if hidden is not None:
        hs = counts_of(dist, "hidden")
        h = min(hidden, dist.get("hidden_cap", HIDDEN_CAP))
        out["hidden_percentile"] = round(100 * (sum(c for k, c in hs.items() if k < h) + hs.get(h, 0) / 2) / total, 2)
    return out


def rarity(share: float | None) -> str:
    if share is None:
        return "unknown"
    if share >= 0.05:
        return "common"
    if share >= 0.005:
        return "uncommon"
    return "rare"


def refutation(label: str) -> dict:
    kind, n = split_label(label)
    if n is None:
        return {"refute": "Nothing to refute: this place is data, a type or a structure, not a statement.",
                "prove": "", "moves": []}
    if n == 0:
        return {"refute": "No quantifier as written: it is one claim about fixed objects. Showing that claim false "
                          "refutes it; there is no instance to search for.",
                "prove": "A proof shows the claim itself.", "moves": []}
    first = "refuter" if kind == "Π" else "prover"
    moves = [("refuter" if (k % 2 == 0) == (first == "refuter") else "prover") for k in range(n)]
    if label == "Π1":
        refute = "One counterexample refutes it: a single instance where the claim fails."
        prove = "A proof must cover every instance."
    elif label == "Σ1":
        refute = "A refutation must show that no instance works."
        prove = "One witness proves it: a single instance where the claim holds."
    elif label == "Π2":
        refute = ("One counterexample point refutes it: an input for which no witness exists. Showing that no "
                  "witness exists is itself a claim about every candidate.")
        prove = "A proof gives a witness function: for each input, a witness."
    elif label == "Σ2":
        refute = "A refutation gives a function that answers every candidate with a counterexample."
        prove = "A proof gives one witness, and then must cover every instance for that witness."
    else:
        refute = (f"A game of {n} moves, the {first} moving first. A refutation is a winning strategy for the "
                  "refuter: a counterexample for each universal block, chosen from the moves before it.")
        prove = ("A proof is a winning strategy for the prover: a witness function for each existential block, "
                 "chosen from the moves before it.")
    return {"refute": refute, "prove": prove, "moves": moves}


def notes_for(form: dict) -> list[str]:
    out = []
    if form.get("mixed"):
        out.append("Its deepest paths start with both kinds (a top-level and, or, implication or iff of a ∀ and a ∃ "
                   "side); in prenex form it is one level higher on both sides.")
    if form.get("hidden"):
        out.append(f"{form['hidden']} hidden {'leaves' if form['hidden'] != 1 else 'leaf'}: defined predicates that could "
                   "add quantifiers if unfolded. The level is that of the statement as written, a floor of what a "
                   "full unfolding would ask.")
    if form.get("q_fun"):
        fl = form.get("fun_label") or "0"
        out.append(f"{form['q_fun']} quantifier{'s' if form['q_fun'] != 1 else ''} over functions or sets "
                   f"(level {fl} counting only those): a witness or a counterexample may have to be a function or a "
                   "set, not a number.")
    elif form["label"] not in ("-", "?", "0"):
        out.append("Every quantifier ranges over first-order objects or types as written (numbers, points, "
                   "structures, instances): a counterexample is an object, not a function or a set. Structures that "
                   "carry a set are counted as objects, so this is a lower bound on quantification over sets.")
    return out


def audit(form: dict, mathlib: dict | None, area: str | None = None, area_dist: dict | None = None,
          extra: dict | None = None) -> dict:
    label = form["label"]
    out = {"form": form, "refutation": refutation(label), "notes": notes_for(form) if label not in ("-", "?") else []}
    if label in ("-", "?"):
        return out
    if mathlib:
        s = standing(mathlib, label, form.get("hidden"))
        out["mathlib"] = s
        out["rarity"] = rarity(s["label_share"]) if s else "unknown"
    if area and area_dist:
        out["area"] = {"area": area, **(standing(area_dist, label, form.get("hidden")) or {})}
    for key, dist in (extra or {}).items():
        out[key] = standing(dist, label, form.get("hidden"))
    return out


def num(x) -> str:
    return str(int(x)) if float(x).is_integer() else repr(float(x))


def pct(x: float | None) -> str:
    return "?" if x is None else f"{100 * x:.1f} %" if x >= 0.001 or x == 0 else f"{100 * x:.3f} %"


def audit_lines(name: str, a: dict) -> list[str]:
    f = a["form"]
    if f["label"] in ("-", "?"):
        return [f"{name}: no level ({'data, a type or a structure' if f['label'] == '-' else 'a reading error'})."]
    head = f"{name}: {f['label']}"
    if f.get("mixed"):
        head += " (mixed)"
    head += f", {f['hidden']} hidden, {f['quantifiers']} quantifiers"
    head += f", over functions or sets {f['fun_label']}" if f.get("q_fun") else ", none over functions or sets"
    lines = [head + "."]
    m = a.get("mathlib")
    if m:
        n = split_label(f["label"])[1]
        reach = f", {pct(m['at_least'])} reach n ≥ {n}" if n else ""
        lines.append(f"  Mathlib: percentile {num(m['percentile'])} of {m['levelled']:,} statements; {pct(m['label_share'])} "
                     f"are {f['label']}{reach} ({a['rarity']}).")
    ar = a.get("area")
    if ar and ar.get("levelled"):
        lines.append(f"  {ar['area']}: percentile {num(ar['percentile'])}; {pct(ar['label_share'])} are {f['label']}.")
    r = a["refutation"]
    lines.append(f"  Refute: {r['refute']}")
    lines.append(f"  Prove: {r['prove']}")
    lines.extend("  " + n for n in a["notes"])
    return lines


def mathlib_summary(rows) -> tuple[dict, dict]:
    whole = Distribution()
    areas: dict[str, Distribution] = {}
    forms: dict[str, tuple[dict, str]] = {}
    comp = _module(ROOT / "world/composition.py", "composition")
    for r in rows:
        form = form_of(r)
        area = comp.area_of(r["module"]) if r.get("module") else "Core"
        whole.add(form)
        areas.setdefault(area, Distribution()).add(form)
        forms[r["name"]] = (form, area)
    return ({"whole": whole.to_json(), "areas": {a: d.to_json() for a, d in sorted(areas.items())}}, forms)


def form_code(form: dict) -> list:
    if form["label"] in ("-", "?"):
        return [form["label"]]
    return [form["label"], form["hidden"], form["quantifiers"], 1 if form["mixed"] else 0, form["q_fun"],
            form.get("fun_label") or "0"]


def code_form(code: list) -> dict:
    if len(code) == 1:
        return {"label": code[0], "source": "none" if code[0] == "-" else "error"}
    return {"label": code[0], "hidden": code[1], "quantifiers": code[2], "mixed": bool(code[3]), "q_fun": code[4],
            "fun_label": code[5]}


def encode_forms(entries: dict[str, tuple[dict, str]]) -> dict:
    codes: list = []
    index: dict = {}
    areas: list[str] = []
    aindex: dict[str, int] = {}
    lines = []
    prev = ""
    for name in sorted(entries):
        form, area = entries[name]
        key = json.dumps(form_code(form), ensure_ascii=False)
        if key not in index:
            index[key] = len(codes)
            codes.append(form_code(form))
        if area not in aindex:
            aindex[area] = len(areas)
            areas.append(area)
        k = 0
        limit = min(len(prev), len(name))
        while k < limit and prev[k] == name[k]:
            k += 1
        lines.append(f"{k}\t{index[key]}\t{aindex[area]}\t{name[k:]}")
        prev = name
    return {"format": FORMS_FORMAT, "places": len(lines), "codes": codes, "areas": areas, "names": "\n".join(lines)}


def decode_forms(data: dict) -> dict[str, tuple[dict, str]]:
    out = {}
    prev = ""
    for line in data["names"].split("\n") if data["names"] else []:
        k, c, a, suffix = line.split("\t", 3)
        name = prev[:int(k)] + suffix
        out[name] = (code_form(data["codes"][int(c)]), data["areas"][int(a)])
        prev = name
    return out


def map_names(root: Path = ROOT) -> set[str]:
    names: set[str] = set()
    lite = root / "rank/mathlib-lite.tsv.xz"
    if lite.exists():
        with lzma.open(lite, "rt", encoding="utf-8") as fh:
            for line in fh:
                names.add(line.split("\t", 1)[0])
    for key in ("ivt", "reciprocity"):
        p = root / f"topology/{key}-composition.json"
        if p.exists():
            names.update(r["name"] for r in json.loads(p.read_text(encoding="utf-8"))["places"])
    for key in ("flt", "rh"):
        p = root / f"topology/{key}-world-3d.json"
        if p.exists():
            names.update(n["name"] for n in json.loads(p.read_text(encoding="utf-8"))["nodes"])
    return names


def own_or_mathlib(group: str) -> str:
    return "own" if group.startswith(PROJECT) else "mathlib"


def read_chain(path: Path) -> list[tuple[int, str]]:
    out = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0].isdigit():
            out.append((int(parts[0]), parts[1]))
    return out


def tvd(a: dict, b: dict) -> float:
    ta, tb = sum(a.values()), sum(b.values())
    return round(sum(abs(a.get(k, 0) / ta - b.get(k, 0) / tb) for k in CLASSES) / 2, 6) if ta and tb else None


def class_shares(dist: dict) -> dict:
    cls = dict(dist["classes"])
    total = sum(cls.values())
    return {k: round(cls.get(k, 0) / total, 6) if total else None for k in CLASSES}


def score_predictions(mathlib: dict, rh: dict) -> list[dict]:
    m = mathlib["whole"]
    side = rh["sides"]
    ms, rs = class_shares(m), class_shares(side["mathlib"])
    worst = max(abs(ms[k] - rs[k]) for k in CLASSES)
    own = side["own"]
    chain = rh["chain"]
    chain_n = sorted(split_label(c["label"])[1] for c in chain if split_label(c["label"])[1] is not None)
    median = chain_n[(len(chain_n) - 1) // 2] if chain_n else None
    chain_ge2 = sum(1 for n in chain_n if n >= 2) / len(chain_n) if chain_n else None
    return [
        {"id": "P1", "rule": "Mathlib and Core places of the RH table: every class share within 1.0 point of Mathlib's",
         "value": round(100 * worst, 3), "pass": worst <= 0.01},
        {"id": "P2", "rule": "own places: share with a quantifier over functions or sets is at least 35 %",
         "value": round(100 * own["share_higher"], 3), "pass": own["share_higher"] >= 0.35},
        {"id": "P3", "rule": "own places: mean hidden leaves above Mathlib's",
         "value": [own["mean_hidden"], m["mean_hidden"]], "pass": own["mean_hidden"] > m["mean_hidden"]},
        {"id": "P4", "rule": "own places: share of n >= 2 above Mathlib's (weak: informed by the README totals)",
         "value": [own["share_n_ge_2"], m["share_n_ge_2"]], "pass": own["share_n_ge_2"] > m["share_n_ge_2"]},
        {"id": "P5", "rule": "chain places: median n is 1, and their share of n >= 2 is below the own places' share",
         "value": [median, round(chain_ge2, 6) if chain_ge2 is not None else None, own["share_n_ge_2"]],
         "pass": median == 1 and chain_ge2 is not None and chain_ge2 < own["share_n_ge_2"]},
    ]


def rh_summary(rows, chain: list[tuple[int, str]], log=print) -> dict:
    groups: dict[str, Distribution] = {}
    sides = {"own": Distribution(), "mathlib": Distribution()}
    whole = Distribution()
    want = {name: rank for rank, name in chain}
    chain_forms: dict[str, dict] = {}
    cache: dict[str, str] = {}
    anatomy = _module(ROOT / "world/anatomy.py", "anatomy")
    for k, r in enumerate(rows):
        form = form_of(r)
        mod = r.get("module", "")
        if mod not in cache:
            cache[mod] = anatomy.module_folder(mod, PROJECT, set(RH_NAMED))
        g = cache[mod]
        groups.setdefault(g, Distribution()).add(form)
        sides[own_or_mathlib(g)].add(form)
        whole.add(form)
        if r["name"] in want:
            chain_forms[r["name"]] = {**form, "group": g}
        if log and k and k % 200000 == 0:
            log(f"  {k:,} rows")
    chain_rows = []
    for rank, name in chain:
        f = chain_forms.get(name)
        chain_rows.append({"name": name, "rank": rank, **(f or {"label": "?", "missing": True})})
    out = {
        "whole": whole.to_json(),
        "sides": {k: d.to_json() for k, d in sides.items()},
        "groups": {g: d.to_json() for g, d in sorted(groups.items())},
        "chain": chain_rows,
        "chain_missing": sum(1 for c in chain_rows if c.get("missing")),
    }
    return out


def chain_distribution(chain: list[dict]) -> dict:
    d = Distribution()
    for c in chain:
        if not c.get("missing"):
            d.add(c)
    return d.to_json()


def compare(rh: dict, mathlib: dict) -> dict:
    m = dict(mathlib["whole"]["classes"])
    out = {"classes": list(CLASSES), "mathlib": class_shares(mathlib["whole"])}
    for key in ("whole",):
        out["rh_" + key] = class_shares(rh[key])
        out["tvd_" + key] = tvd(dict(rh[key]["classes"]), m)
    for side in ("own", "mathlib"):
        out[f"rh_{side}"] = class_shares(rh["sides"][side])
        out[f"tvd_{side}"] = tvd(dict(rh["sides"][side]["classes"]), m)
    return out


def check_names(rh: dict, chain_names: set[str]) -> list[str]:
    bad = []
    for g in rh["groups"]:
        if g.startswith(PROJECT) and g not in {f"{PROJECT}: {x}" for x in RH_NAMED} | {f"{PROJECT}: other modules"}:
            bad.append(g)
    for c in rh["chain"]:
        if c["name"] not in chain_names:
            bad.append(c["name"])
    return bad


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def build(logic: Path, rh_logic: Path | None, chain: Path | None, log=print) -> tuple[dict, dict]:
    mathlib, forms = mathlib_summary(read_rows(logic))
    log(f"Mathlib: {mathlib['whole']['places']:,} places, {mathlib['whole']['levelled']:,} with a level")
    keep = map_names()
    shipped = {n: forms[n] for n in keep if n in forms}
    doc = {"format": FORMAT, "definition": DEFINITION, "classes": list(CLASSES), "mathlib": mathlib,
           "inputs": {"mathlib_logic": {"file": logic.name, "sha256": sha(logic)}}}
    if rh_logic and chain:
        chain_list = read_chain(chain)
        rh = rh_summary(read_rows(rh_logic), chain_list, log)
        bad = check_names(rh, {n for _, n in chain_list})
        if bad:
            raise ValueError(f"names that may not ship: {bad[:5]}")
        rh["chain_distribution"] = chain_distribution(rh["chain"])
        rh["comparison"] = compare(rh, mathlib)
        rh["predictions"] = score_predictions(mathlib, rh)
        rh["note"] = ("Exact, from the formalisation's own logic table (1 row per place, measured on its main pin). "
                      "Only counts and the longest chain's places are published; the formalisation has no licence. "
                      "The project's modules are named only for Development, GroundTheory and Main; the others are "
                      "one group.")
        doc["rh"] = rh
        doc["inputs"]["rh_logic"] = {"file": rh_logic.name, "sha256": sha(rh_logic)}
        doc["inputs"]["rh_chain"] = {"file": chain.name, "sha256": sha(chain)}
    return doc, encode_forms(shipped)


def write_json(path: Path, doc: dict, indent: int | None = 1) -> str:
    data = json.dumps(doc, ensure_ascii=False, sort_keys=True, indent=indent, separators=None if indent else (",", ":"))
    path.write_text(data + "\n", encoding="utf-8", newline="\n")
    return hashlib.sha256((data + "\n").encode()).hexdigest()


def load_published(root: Path = ROOT) -> tuple[dict | None, dict | None]:
    a = root / "rank/statement-audit.json"
    f = root / "rank/statement-forms.json"
    return (json.loads(a.read_text(encoding="utf-8")) if a.exists() else None,
            json.loads(f.read_text(encoding="utf-8")) if f.exists() else None)


def place_audit(name: str, doc: dict, forms: dict[str, tuple[dict, str]]) -> dict | None:
    mathlib = doc["mathlib"]
    if name in forms:
        form, area = forms[name]
        return audit(form, mathlib["whole"], area, mathlib["areas"].get(area))
    rh = doc.get("rh")
    for c in (rh or {}).get("chain", []):
        if c["name"] == name and not c.get("missing"):
            form = {k: c[k] for k in ("label", "hidden", "quantifiers", "mixed", "q_fun", "fun_label") if k in c}
            if form["label"] in ("-", "?"):
                return audit(form, None)
            return audit(form, mathlib["whole"], "RH project, own places", rh["sides"]["own"])
    return None


MESSAGE_LEVEL = re.compile(r"(?P<name>[\w.']+): (?P<label>0|[ΠΣ]\d+) hidden (?P<hidden>\d+) \(source (?P<source>\w+), "
                           r"quantifiers (?P<q>\d+), mixed (?P<mixed>true|false)\)")
MESSAGE_DOMAIN = re.compile(r"(?P<name>[\w.']+): functions or sets (?P<qf>\d+), types (?P<qt>\d+), level over functions "
                            r"or sets (?P<fl>0|[ΠΣ]\d+)")


def parse_messages(text: str) -> dict | None:
    a = MESSAGE_LEVEL.search(text)
    b = MESSAGE_DOMAIN.search(text)
    if not a or not b:
        return None
    return {"label": a["label"], "hidden": int(a["hidden"]), "quantifiers": int(a["q"]),
            "mixed": a["mixed"] == "true", "source": a["source"], "q_fun": int(b["qf"]), "q_type": int(b["qt"]),
            "fun_label": b["fl"]}


def statement_file(statement: str, opens: list[str]) -> str:
    head = "import MathLogic\n" + "".join(f"open {o}\n" for o in opens)
    return (head + f"theorem {TARGET} : {statement} := by\n  sorry\n"
            f"#logic_expect {TARGET} \"0\" 0 0\n#logic_domain_expect {TARGET} 0 0 \"0\" 0\n")


def lean_ready(root: Path = ROOT) -> str | None:
    if os.environ.get("MATHRPG_SKIP_LEAN"):
        return "MATHRPG_SKIP_LEAN is set"
    if not shutil.which("lake"):
        return "lake is not on PATH"
    if not (root / ".lake/build/lib/lean/MathLogic.olean").exists():
        return "MathLogic.olean is not built (see the header of MathLogic.lean)"
    return None


def read_statement(statement: str, opens: list[str], root: Path = ROOT, timeout: int = 600) -> dict:
    why = lean_ready(root)
    if why:
        raise RuntimeError(f"reading a new statement needs Lean: {why}")
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "Audit.lean"
        p.write_text(statement_file(statement, opens), encoding="utf-8")
        proc = subprocess.run(["lake", "env", "lean", str(p)], cwd=root, capture_output=True, text=True,
                              encoding="utf-8", timeout=timeout)
    form = parse_messages(proc.stdout + proc.stderr)
    if form is None:
        raise RuntimeError("Lean did not read the statement:\n" + (proc.stdout + proc.stderr)[-2000:])
    return form


def main(argv: list[str]) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="The statement audit: the logical form of a statement or a place, its "
                                             "standing in Mathlib's distribution, and what could refute it.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="write rank/statement-audit.json and rank/statement-forms.json")
    b.add_argument("--logic", type=Path, default=ROOT / "rank/mathlib-logic.tsv")
    b.add_argument("--rh-logic", type=Path)
    b.add_argument("--rh-chain", type=Path)
    b.add_argument("--out", type=Path, default=ROOT / "rank/statement-audit.json")
    b.add_argument("--forms", type=Path, default=ROOT / "rank/statement-forms.json")
    p = sub.add_parser("place", help="audit a place by name (from the published files)")
    p.add_argument("name")
    p.add_argument("--json", action="store_true")
    s = sub.add_parser("statement", help="audit a new Lean statement (needs Lean and the built MathLogic olean)")
    s.add_argument("statement")
    s.add_argument("--open", action="append", default=[])
    s.add_argument("--json", action="store_true")
    lv = sub.add_parser("level", help="the refutation shape and Mathlib standing of a level such as Π2")
    lv.add_argument("label")
    sub.add_parser("rh", help="print the RH audit from the published file")
    args = ap.parse_args(argv)
    if args.cmd == "build":
        if bool(args.rh_logic) != bool(args.rh_chain):
            print("--rh-logic and --rh-chain go together", file=sys.stderr)
            return 2
        doc, forms = build(args.logic, args.rh_logic, args.rh_chain)
        h1 = write_json(args.out, doc)
        h2 = write_json(args.forms, forms, indent=None)
        print(f"wrote {args.out.name} (sha256 {h1}) and {args.forms.name} ({forms['places']:,} places, sha256 {h2})")
        for line in rh_lines(doc):
            print(line)
        return 0
    doc, fdata = load_published()
    if doc is None:
        print("rank/statement-audit.json is not in this copy (made by: statement_audit.py build)", file=sys.stderr)
        return 1
    if args.cmd == "place":
        forms = decode_forms(fdata) if fdata else {}
        a = place_audit(args.name, doc, forms)
        if a is None:
            print(f"{args.name}: not in the published forms (Mathlib places on the maps and the RH chain)",
                  file=sys.stderr)
            return 1
        print(json.dumps(a, ensure_ascii=False, indent=1) if args.json else "\n".join(audit_lines(args.name, a)))
        return 0
    if args.cmd == "statement":
        try:
            form = read_statement(args.statement, args.open)
        except (RuntimeError, subprocess.TimeoutExpired) as e:
            print(str(e), file=sys.stderr)
            return 1
        a = audit(form, doc["mathlib"]["whole"])
        print(json.dumps(a, ensure_ascii=False, indent=1) if args.json else "\n".join(audit_lines("statement", a)))
        return 0
    if args.cmd == "level":
        label = args.label.replace("P", "Π").replace("S", "Σ")
        if not re.fullmatch(r"0|[ΠΣ][1-9]\d*", label):
            print("a level is 0, Πn or Σn (P2 and S1 work too)", file=sys.stderr)
            return 2
        a = audit({"label": label, "hidden": 0, "quantifiers": 0, "mixed": False, "q_fun": 0, "fun_label": "0"},
                  doc["mathlib"]["whole"])
        lines = audit_lines(label, a)
        print("\n".join(lines[1:-1] if label != "0" else lines[1:]))
        return 0
    for line in rh_lines(doc):
        print(line)
    return 0


def rh_lines(doc: dict) -> list[str]:
    rh = doc.get("rh")
    if not rh:
        return []
    c = rh["comparison"]
    out = ["class: " + "  ".join(f"{k:>5}" for k in CLASSES)]
    for key, title in (("mathlib", "Mathlib"), ("rh_whole", "RH all"), ("rh_own", "RH own"),
                       ("rh_mathlib", "RH's Mathlib")):
        out.append(f"{title}: " + "  ".join(f"{100 * c[key][k]:5.1f}" for k in CLASSES))
    out.append(f"total variation vs Mathlib: all {c['tvd_whole']}, own {c['tvd_own']}, Mathlib side {c['tvd_mathlib']}")
    for p in rh["predictions"]:
        out.append(f"{p['id']} {'pass' if p['pass'] else 'FAIL'}: {p['rule']} ({p['value']})")
    return out


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

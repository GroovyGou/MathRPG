from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REGISTRY = ROOT / "claims" / "registry.json"
FORMAT = "mathrpg-claims/1"
CONJECTURES = ROOT / "claims" / "conjectures.json"
CONJ_FORMAT = "mathrpg-conjectures/1"
CONJ_STATES = ("registered", "planned", "none")
CONJ_REQUIRED = ("id", "text", "text_tr", "basis", "basis_tr", "test", "since")
CONJ_ID_RE = re.compile(r"J-\d{4}")
CONJ_LABELS = {
    "en": {"title": "Open conjectures", "basis": "Basis", "test": "Test",
           "state": {"registered": "registered, design locked", "planned": "planned", "none": "no test yet"}},
    "tr": {"title": "Açık sanılar", "basis": "Dayanak", "test": "Test",
           "state": {"registered": "kayıtlı, tasarım kilitli", "planned": "planlandı", "none": "henüz test yok"}},
    "de": {"title": "Offene Vermutungen", "basis": "Grundlage", "test": "Test",
           "state": {"registered": "registriert, Design festgelegt", "planned": "geplant", "none": "noch kein Test"}},
}
CONJ_OPTIONAL = ("text_de", "basis_de")
KINDS = ("Lean-checked", "computed", "translation", "frame", "known", "reading")
STATUSES = ("proved", "holds", "fails", "frame-dependent", "undecided", "measured")
REQUIRED = {"id": str, "kind": str, "status": str, "text": str, "text_tr": str, "evidence": dict, "value": object,
            "command": str, "since": str}
OPTIONAL = {"detail": str, "detail_tr": str, "text_de": str, "detail_de": str, "tolerance": (int, float), "also_on": list}
ID_RE = re.compile(r"C-\d{4}")
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
LABELS = {
    "en": {"kind": {"Lean-checked": "Lean-checked", "computed": "Computed", "translation": "Translation",
                    "frame": "Frame", "known": "Known", "reading": "Reading"},
           "status": {"proved": "proved", "holds": "holds", "fails": "fails", "frame-dependent": "depends on the frame",
                      "undecided": "undecided", "measured": "measured"},
           "value": "Value", "evidence": "Evidence", "command": "Reproduce", "since": "Since"},
    "tr": {"kind": {"Lean-checked": "Lean'de denetlendi", "computed": "Hesaplandı", "translation": "Çeviri",
                    "frame": "Çerçeve", "known": "Bilinen", "reading": "Okuma"},
           "status": {"proved": "ispatlandı", "holds": "tutar", "fails": "tutmaz", "frame-dependent": "çerçeveye bağlı",
                      "undecided": "karar verilemez", "measured": "ölçüldü"},
           "value": "Değer", "evidence": "Kanıt", "command": "Yeniden üret", "since": "Tarih"},
    "de": {"kind": {"Lean-checked": "Von Lean geprüft", "computed": "Berechnet", "translation": "Übersetzung",
                    "frame": "Rahmen", "known": "Bekannt", "reading": "Lesart"},
           "status": {"proved": "bewiesen", "holds": "gilt", "fails": "gilt nicht", "frame-dependent": "hängt vom Rahmen ab",
                      "undecided": "unentschieden", "measured": "gemessen"},
           "value": "Wert", "evidence": "Beleg", "command": "Nachrechnen", "since": "Seit"},
}


def local(obj: dict, key: str, lang: str):
    return obj.get(f"{key}_{lang}") if lang != "en" and obj.get(f"{key}_{lang}") else obj.get(key)


class ClaimError(Exception):
    pass


def load(path: Path = REGISTRY) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise ClaimError(f"{path}: {e}") from None
    if data.get("format") != FORMAT or not isinstance(data.get("claims"), list):
        raise ClaimError(f"{path}: not a {FORMAT} registry")
    return data


def follow(root: Path, file: str, path: list) -> object:
    target = (root / file).resolve()
    if root.resolve() not in target.parents:
        raise ClaimError(f"evidence file {file} is outside the repository")
    if not target.exists():
        raise ClaimError(f"evidence file {file} does not exist")
    node = json.loads(target.read_text(encoding="utf-8"))
    for step in path:
        if isinstance(node, list) and isinstance(step, int) and -len(node) <= step < len(node):
            node = node[step]
        elif isinstance(node, dict) and step in node:
            node = node[step]
        else:
            raise ClaimError(f"{file}: no {step!r} along {path}")
    return node


def actual(root: Path, evidence: dict) -> object:
    file = evidence.get("file")
    if not isinstance(file, str):
        raise ClaimError("evidence needs a 'file'")
    if "paths" in evidence:
        return [follow(root, file, p) for p in evidence["paths"]]
    if "sum" in evidence:
        value = sum(follow(root, file, p) for p in evidence["sum"])
    elif "path" in evidence:
        value = follow(root, file, evidence["path"])
    else:
        raise ClaimError("evidence needs a 'path', 'paths' or 'sum'")
    if "divide_by" in evidence:
        denominator = follow(root, file, evidence["divide_by"])
        value = value / denominator
    return value


def same(recorded: object, found: object, tolerance: float) -> bool:
    if isinstance(recorded, bool) or isinstance(found, bool):
        return recorded == found
    if isinstance(recorded, (int, float)) and isinstance(found, (int, float)):
        return math.isclose(recorded, found, rel_tol=0, abs_tol=tolerance)
    if isinstance(recorded, list) and isinstance(found, list) and len(recorded) == len(found):
        return all(same(a, b, tolerance) for a, b in zip(recorded, found))
    return recorded == found


def command_target(root: Path, command: str) -> Path | None:
    for token in command.split():
        if token.endswith((".py", ".lean")):
            return root / token
    return None


def routes_of(root: Path) -> set[str]:
    text = (root / "web" / "play" / "routes.js").read_text(encoding="utf-8")
    return {m.group(1) for m in re.finditer(r'"(/[a-z/:]*)"\s*:', text)}


def check(data: dict, root: Path = ROOT) -> list[str]:
    problems = []
    seen = set()
    routes = routes_of(root)
    for i, c in enumerate(data["claims"]):
        label = c.get("id", f"claim #{i + 1}")
        missing = [k for k in REQUIRED if k not in c]
        unknown = [k for k in c if k not in REQUIRED and k not in OPTIONAL]
        if missing or unknown:
            problems.append(f"{label}: missing {missing} unknown {unknown}")
            continue
        if not ID_RE.fullmatch(c["id"]) or c["id"] in seen:
            problems.append(f"{label}: id must be C-NNNN and unique")
        seen.add(c["id"])
        if c["kind"] not in KINDS:
            problems.append(f"{label}: kind {c['kind']!r} is not one of {KINDS}")
        if c["status"] not in STATUSES:
            problems.append(f"{label}: status {c['status']!r} is not one of {STATUSES}")
        if not DATE_RE.fullmatch(c["since"]):
            problems.append(f"{label}: since must be YYYY-MM-DD")
        try:
            found = actual(root, c["evidence"])
            if not same(c["value"], found, c.get("tolerance", 1e-9)):
                problems.append(f"{label}: recorded value {c['value']!r}, evidence gives {found!r}")
        except ClaimError as e:
            problems.append(f"{label}: {e}")
        target = command_target(root, c["command"])
        if target is None or not target.exists():
            problems.append(f"{label}: the command names no existing .py or .lean file: {c['command']}")
        for route in c.get("also_on", []):
            if route.lstrip("#") not in routes:
                problems.append(f"{label}: screen {route} is not a game route")
    return problems


def load_conjectures(path: Path = CONJECTURES) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise ClaimError(f"{path}: {e}") from None
    if data.get("format") != CONJ_FORMAT or not isinstance(data.get("conjectures"), list):
        raise ClaimError(f"{path}: not a {CONJ_FORMAT} list")
    return data


def check_conjectures(data: dict) -> list[str]:
    problems, seen = [], set()
    for k in ("about", "about_tr"):
        if not isinstance(data.get(k), str) or not data[k]:
            problems.append(f"conjectures: {k} must be a non-empty string")
    for i, c in enumerate(data["conjectures"]):
        label = c.get("id", f"conjecture #{i + 1}")
        missing = [k for k in CONJ_REQUIRED if k not in c]
        unknown = [k for k in c if k not in CONJ_REQUIRED and k not in CONJ_OPTIONAL]
        if missing or unknown:
            problems.append(f"{label}: missing {missing} unknown {unknown}")
            continue
        if not CONJ_ID_RE.fullmatch(c["id"]) or c["id"] in seen:
            problems.append(f"{label}: id must be J-NNNN and unique")
        seen.add(c["id"])
        for k in ("text", "text_tr", "basis", "basis_tr"):
            if not isinstance(c[k], str) or not c[k].strip():
                problems.append(f"{label}: {k} must be a non-empty string")
        t = c["test"]
        if not isinstance(t, dict) or t.get("state") not in CONJ_STATES or not isinstance(t.get("note"), str):
            problems.append(f"{label}: test must be {{state: one of {CONJ_STATES}, note: text}}")
        if not DATE_RE.fullmatch(str(c["since"])):
            problems.append(f"{label}: since must be YYYY-MM-DD")
    return problems


def markdown_conjectures(data: dict, lang: str) -> str:
    L = CONJ_LABELS[lang]
    out = [f"## {L['title']}\n", f"{local(data, 'about', lang)}\n"]
    for c in data["conjectures"]:
        text = local(c, "text", lang)
        basis = local(c, "basis", lang)
        out.append(f"**{c['id']}. {text}**\n")
        out.append(f"- {L['basis']}: {basis}\n- {L['test']}: {L['state'][c['test']['state']]}. {c['test']['note']}\n"
                   f"- {LABELS[lang]['since']}: {c['since']}\n")
    return "\n".join(out)


def show_value(value: object) -> str:
    if isinstance(value, float):
        return f"{value:.4g}"
    if isinstance(value, list):
        return ", ".join(show_value(v) for v in value)
    return str(value)


def markdown(data: dict, lang: str) -> str:
    L = LABELS[lang]
    out = []
    for kind in KINDS:
        group = [c for c in data["claims"] if c["kind"] == kind]
        if not group:
            continue
        out.append(f"## {L['kind'][kind]}\n")
        for c in group:
            text = local(c, "text", lang)
            detail = local(c, "detail", lang)
            out.append(f"**{c['id']}. {text}** ({L['status'][c['status']]})\n")
            if detail:
                out.append(f"{detail}\n")
            ev = c["evidence"]
            where = "/".join(str(p) for p in ev["path"]) if "path" in ev else ("several values" if "paths" in ev else "sum")
            out.append(f"- {L['value']}: {show_value(c['value'])}\n- {L['evidence']}: `{ev['file']}` ({where})\n"
                       f"- {L['command']}: `{c['command']}`\n- {L['since']}: {c['since']}\n")
    return "\n".join(out)


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="Check and list the claims registry (claims/registry.json).")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check")
    lst = sub.add_parser("list")
    lst.add_argument("--lang", choices=("en", "tr", "de"), default="en")
    args = ap.parse_args(argv)
    try:
        data = load()
        conj = load_conjectures()
    except ClaimError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    if args.cmd == "check":
        problems = check(data) + check_conjectures(conj)
        for p in problems:
            print(p)
        print(f"{len(data['claims'])} claims, {len(conj['conjectures'])} conjectures; {len(problems)} problems")
        return 1 if problems else 0
    print(markdown(data, args.lang))
    print(markdown_conjectures(conj, args.lang))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

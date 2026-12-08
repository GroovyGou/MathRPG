"""Results as notes (design/go-live.md §8): check `site/notes/*/` and render them. Standard library only.

    py -3 -I tools/notes.py check            check every note; prints one line per note, exits 1 on a problem
    py -3 -I tools/notes.py list             the notes, newest first

A note is a folder `site/notes/<date>-<slug>/` with:
    data.json     the facts; every number the page shows comes from here
    note.md       a short English text; `{{results.rank}}`-style fields insert values from data.json
    note.tr.md    optional Turkish text (same fields)
    note.de.md    optional German text (same fields)
    *.svg|*.png   optional pictures (CC BY 4.0), listed in data.json "files" with their SHA-256

A new result reaches the site by adding a folder: tools/demo_site.py renders every note it finds; no code changes.
The renderer here is a small Markdown subset (headings, paragraphs, nested lists, quotes, tables, rules, code, bold,
italics, links) that escapes all HTML, so a note can never inject markup or load anything.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NOTES = ROOT / "site" / "notes"

KINDS = {"build", "rank-record", "route", "map", "essay"}
FOLDER_RE = re.compile(r"(\d{4}-\d{2}-\d{2})-[a-z0-9]+(?:-[a-z0-9]+)*")
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
SHA_RE = re.compile(r"[0-9a-f]{64}")
COMMIT_RE = re.compile(r"[0-9a-f]{7,40}")
WHERE = {"note", "repository", "not published"}
PICTURE = {".svg", ".png"}
DATA = {".txt"}                      # plain-text data files (for example a chain of names), linked from the note
FIELD_RE = re.compile(r"\{\{\s*([a-z_]+(?:\.[A-Za-z0-9_]+)*)\s*\}\}")
REQUIRED = {"id": str, "date": str, "title": str, "kind": str, "subject": str, "pin": dict, "results": dict,
            "files": list, "scripts": list, "credit": list}
OPTIONAL = {"summary": str, "title_tr": str, "summary_tr": str, "title_de": str, "summary_de": str, "links": list,
            "record": dict}
TEXTS = {"en": "note.md", "tr": "note.tr.md", "de": "note.de.md"}


class NoteError(Exception):
    def __init__(self, problems: list[str]):
        super().__init__("; ".join(problems))
        self.problems = problems


@dataclass
class Note:
    folder: Path
    data: dict
    text: str
    text_tr: str | None
    text_de: str | None = None

    @property
    def id(self) -> str:
        return self.data["id"]


# ------------------------------------------------------------------------------------------------------------ checking

def _check_data(folder: Path, data: object) -> list[str]:
    p: list[str] = []
    if not isinstance(data, dict):
        return ["data.json is not an object"]
    for key, typ in REQUIRED.items():
        if key not in data:
            p.append(f"missing field {key!r}")
        elif not isinstance(data[key], typ):
            p.append(f"field {key!r} must be {typ.__name__}")
    for key in set(data) - set(REQUIRED) - set(OPTIONAL):
        p.append(f"unknown field {key!r}")
    for key, typ in OPTIONAL.items():
        if key in data and not isinstance(data[key], typ):
            p.append(f"field {key!r} must be {typ.__name__}")
    if p:
        return p
    m = FOLDER_RE.fullmatch(folder.name)
    if not m:
        p.append(f"folder name {folder.name!r} is not <YYYY-MM-DD>-<slug>")
    if data["id"] != folder.name:
        p.append(f"id {data['id']!r} differs from the folder name")
    if not DATE_RE.fullmatch(data["date"]):
        p.append("date must be YYYY-MM-DD")
    elif m and m.group(1) != data["date"]:
        p.append("the folder name must start with the date")
    if data["kind"] not in KINDS:
        p.append(f"kind must be one of {sorted(KINDS)}")
    pin = data["pin"]
    for key in ("repo", "commit", "lean", "mathlib"):
        if not isinstance(pin.get(key), str) or not pin.get(key):
            p.append(f"pin.{key} missing")
    if isinstance(pin.get("commit"), str) and not COMMIT_RE.fullmatch(pin["commit"]):
        p.append("pin.commit must be a hex commit")
    if isinstance(pin.get("repo"), str) and not pin["repo"].startswith("https://"):
        p.append("pin.repo must be an https URL")
    for i, f in enumerate(data["files"]):
        if not isinstance(f, dict) or not isinstance(f.get("path"), str) or not SHA_RE.fullmatch(str(f.get("sha256"))):
            p.append(f"files[{i}] needs path and a 64-digit sha256")
            continue
        where = f.get("where", "note")
        if where not in WHERE:
            p.append(f"files[{i}].where must be one of {sorted(WHERE)}")
            continue
        rel = Path(f["path"])
        if rel.is_absolute() or ".." in rel.parts:
            p.append(f"files[{i}].path must be relative, without '..'")
            continue
        if where == "not published":
            if not f.get("why"):
                p.append(f"files[{i}] is not published: say why")
            continue
        target = (folder if where == "note" else ROOT) / rel
        if not target.is_file():
            p.append(f"files[{i}] {f['path']} not found ({where})")
        elif hashlib.sha256(target.read_bytes()).hexdigest() != f["sha256"]:
            p.append(f"files[{i}] {f['path']}: SHA-256 differs")
    if not all(isinstance(s, str) and s for s in data["scripts"]):
        p.append("scripts must be non-empty strings")
    for i, c in enumerate(data["credit"]):
        if not isinstance(c, dict) or not c.get("work") or not c.get("authors") or not c.get("licence"):
            p.append(f"credit[{i}] needs work, authors and licence")
    for i, link in enumerate(data.get("links", [])):
        if not isinstance(link, dict) or not str(link.get("url", "")).startswith("https://") or not link.get("text"):
            p.append(f"links[{i}] needs text and an https url")
    return p


def _check_text(name: str, text: str, data: dict) -> list[str]:
    p = []
    for m in FIELD_RE.finditer(text):
        try:
            lookup(data, m.group(1))
        except KeyError:
            p.append(f"{name}: unknown field {{{{{m.group(1)}}}}}")
    if re.search(r"<[A-Za-z!/]", text):
        p.append(f"{name}: raw HTML is not allowed")
    return p


def load(folder: Path) -> Note:
    problems: list[str] = []
    try:
        data = json.loads((folder / "data.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise NoteError([f"data.json: {e}"])
    problems += _check_data(folder, data)
    texts = {}
    for name in TEXTS.values():
        f = folder / name
        if f.is_file():
            texts[name] = f.read_text(encoding="utf-8")
            if not problems:
                problems += _check_text(name, texts[name], data)
        elif name == "note.md":
            problems.append("note.md missing")
    listed = {f.get("path") for f in data.get("files", []) if isinstance(f, dict)} if isinstance(data, dict) else set()
    for f in folder.iterdir():
        if f.name == "data.json" or f.name in TEXTS.values():
            continue
        if f.suffix not in PICTURE | DATA or f.is_dir():
            problems.append(f"{f.name}: only data.json, note.md, note.tr.md, note.de.md, .svg/.png pictures and .txt data belong in a note")
        elif f.name not in listed:
            problems.append(f"{f.name}: file not listed in files")
    if problems:
        raise NoteError([f"{folder.name}: {x}" for x in problems])
    return Note(folder, data, texts["note.md"], texts.get("note.tr.md"), texts.get("note.de.md"))


def load_all(root: Path = NOTES) -> list[Note]:
    """Every note, newest first (date, then id). Raises NoteError with all problems of all notes."""
    notes, problems = [], []
    if root.is_dir():
        for folder in sorted(x for x in root.iterdir() if x.is_dir()):
            try:
                notes.append(load(folder))
            except NoteError as e:
                problems += e.problems
    if problems:
        raise NoteError(problems)
    ids = [n.id for n in notes]
    if len(set(ids)) != len(ids):
        raise NoteError(["duplicate note ids"])
    return sorted(notes, key=lambda n: (n.data["date"], n.id), reverse=True)


# ---------------------------------------------------------------------------------------------------------- formatting

def lookup(data: dict, path: str):
    """`results.rank`; a key may itself hold dots (`results.landmarks.Complex.exists_root`): the longest one wins."""
    value, parts = data, path.split(".")
    while parts:
        if isinstance(value, dict):
            for n in range(len(parts), 0, -1):
                key = ".".join(parts[:n])
                if key in value:
                    value, parts = value[key], parts[n:]
                    break
            else:
                raise KeyError(path)
        elif isinstance(value, list) and parts[0].isdigit() and int(parts[0]) < len(value):
            value, parts = value[int(parts[0])], parts[1:]
        else:
            raise KeyError(path)
    return value


def number(value, lang: str = "en") -> str:
    if isinstance(value, bool):
        return str(value).lower()
    if isinstance(value, int):
        s = f"{value:,}"
        return s.replace(",", ".") if lang in ("tr", "de") else s
    if isinstance(value, float):
        s = f"{value:,.2f}".rstrip("0").rstrip(".")
        return s.replace(",", "\0").replace(".", ",").replace("\0", ".") if lang in ("tr", "de") else s
    if isinstance(value, list):
        return ", ".join(number(v, lang) for v in value)
    return str(value)


def fill(text: str, data: dict, lang: str = "en") -> str:
    return FIELD_RE.sub(lambda m: number(lookup(data, m.group(1)), lang), text)


# ---------------------------------------------------------------------------------------------------- a small markdown

def inline(text: str) -> str:
    """Escape, then code spans, links, bold and italics. Links must be https, mailto or relative."""
    out, pos = [], 0
    for m in re.finditer(r"`([^`]+)`", text):
        out.append(_inline_plain(text[pos:m.start()]))
        out.append(f"<code>{html.escape(m.group(1))}</code>")
        pos = m.end()
    out.append(_inline_plain(text[pos:]))
    return "".join(out)


def _inline_plain(text: str) -> str:
    links: list[str] = []

    def keep_link(m: re.Match) -> str:
        label, url = m.group(1), m.group(2).strip()
        relative = re.fullmatch(r"[A-Za-z0-9_.#-][A-Za-z0-9_./#?=&-]*", url) is not None and "//" not in url  # a query opens a world
        if not (url.startswith(("https://", "mailto:")) or relative):
            return m.group(0)
        attrs = ' rel="noopener noreferrer"' if url.startswith("https://") else ""
        links.append(f'<a href="{html.escape(url, quote=True)}"{attrs}>{_emphasis(html.escape(label, quote=False))}</a>')
        return f"\0{len(links) - 1}\0"

    text = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", keep_link, text)
    text = _emphasis(html.escape(text, quote=False))
    return re.sub(r"\0(\d+)\0", lambda m: links[int(m.group(1))], text)


def _emphasis(text: str) -> str:
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    return re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", text)


def _slug(text: str) -> str:
    s = re.sub(r"[^\w\s-]", "", text.lower(), flags=re.UNICODE)
    return re.sub(r"[\s_]+", "-", s).strip("-")[:60]


def markdown(text: str, heading_offset: int = 0) -> str:
    lines = text.replace("\r\n", "\n").split("\n")
    out: list[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        if re.fullmatch(r"\s*(-{3,}|\*{3,})\s*", line):
            out.append("<hr>")
            i += 1
            continue
        m = re.match(r"(#{1,6})\s+(.*)", line)
        if m:
            level = min(6, len(m.group(1)) + heading_offset)
            title = m.group(2).strip()
            out.append(f'<h{level} id="{_slug(title)}">{inline(title)}</h{level}>')
            i += 1
            continue
        if line.startswith(">"):
            block = []
            while i < len(lines) and lines[i].startswith(">"):
                block.append(lines[i][1:].lstrip())
                i += 1
            out.append(f"<blockquote>{markdown(chr(10).join(block))}</blockquote>")
            continue
        if line.startswith("|") and i + 1 < len(lines) and re.fullmatch(r"\|?(\s*:?-+:?\s*\|)+\s*:?-*:?\s*", lines[i + 1]):
            head = _cells(line)
            i += 2
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                rows.append(_cells(lines[i]))
                i += 1
            t = ["<table><thead><tr>", *(f"<th>{inline(c)}</th>" for c in head), "</tr></thead><tbody>"]
            for r in rows:
                t += ["<tr>", *(f"<td>{inline(c)}</td>" for c in r), "</tr>"]
            out.append("".join(t) + "</tbody></table>")
            continue
        if re.match(r"\s*([-*]|\d+\.)\s+", line):
            block = []
            while i < len(lines) and lines[i].strip() and (re.match(r"\s*([-*]|\d+\.)\s+", lines[i]) or lines[i].startswith("  ")):
                block.append(lines[i])
                i += 1
            out.append(_list(block))
            continue
        para = []
        while i < len(lines) and lines[i].strip() and not re.match(r"(#{1,6}\s|>|\||\s*([-*]|\d+\.)\s+|\s*-{3,}\s*$)", lines[i]):
            para.append(lines[i].strip())
            i += 1
        if not para:                       # a line no rule above took: treat it as text
            para, i = [line.strip()], i + 1
        out.append(f"<p>{inline(' '.join(para))}</p>")
    return "\n".join(out)


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _list(block: list[str]) -> str:
    indent = len(block[0]) - len(block[0].lstrip())
    ordered = bool(re.match(r"\s*\d+\.", block[0]))
    items: list[list[str]] = []
    for line in block:
        here = len(line) - len(line.lstrip())
        m = re.match(r"\s*([-*]|\d+\.)\s+(.*)", line)
        if m and here <= indent:
            items.append([m.group(2)])
        elif items:
            items[-1].append(line[indent + 2:] if line[:indent + 2].strip() == "" else line.strip())
    tag = "ol" if ordered else "ul"
    parts = []
    for item in items:
        first, rest = item[0], item[1:]
        sub = [r for r in rest if re.match(r"\s*([-*]|\d+\.)\s+", r)]
        cont = [r.strip() for r in rest if r not in sub]
        body = inline(" ".join([first, *cont]))
        parts.append(f"<li>{body}{_list(sub) if sub else ''}</li>")
    return f"<{tag}>{''.join(parts)}</{tag}>"


# ------------------------------------------------------------------------------------------------------ note rendering

LABELS = {
    "en": {"measured": "What was measured", "pin": "Pin", "repo": "Repository", "commit": "Commit", "lean": "Lean",
           "mathlib": "Mathlib", "results": "Results", "files": "Files (SHA-256)", "scripts": "To reproduce",
           "credit": "Credit", "licence": "Licence", "links": "Links", "data": "The data of this note (data.json)",
           "kind": {"build": "build", "rank-record": "rank record", "route": "route", "map": "map", "essay": "essay"},
           "not published": "not published", "repository": "in the repository", "note": "with this note",
           "english_only": ""},
    "tr": {"measured": "Ne ölçüldü", "pin": "Sabitlenen sürüm", "repo": "Depo", "commit": "Commit", "lean": "Lean",
           "mathlib": "Mathlib", "results": "Sonuçlar", "files": "Dosyalar (SHA-256)", "scripts": "Yeniden üretmek için",
           "credit": "Emeği geçenler", "licence": "Lisans", "links": "Bağlantılar", "data": "Bu notun verisi (data.json)",
           "kind": {"build": "derleme", "rank-record": "rank rekoru", "route": "rota", "map": "harita", "essay": "deneme"},
           "not published": "yayımlanmadı", "repository": "depoda", "note": "bu notla birlikte",
           "english_only": "Bu notun metni şimdilik yalnızca İngilizce."},
    "de": {"measured": "Was gemessen wurde", "pin": "Festgelegte Version", "repo": "Repository", "commit": "Commit",
           "lean": "Lean", "mathlib": "Mathlib", "results": "Ergebnisse", "files": "Dateien (SHA-256)",
           "scripts": "Zum Nachrechnen", "credit": "Mitwirkende", "licence": "Lizenz", "links": "Links",
           "data": "Die Daten dieser Notiz (data.json)",
           "kind": {"build": "Build", "rank-record": "Rangrekord", "route": "Route", "map": "Karte", "essay": "Essay"},
           "not published": "nicht veröffentlicht", "repository": "im Repository", "note": "mit dieser Notiz",
           "english_only": "Der Text dieser Notiz liegt vorerst nur auf Englisch vor."},
}


def local(obj: dict, key: str, lang: str, default: str = "") -> str:
    return obj.get(f"{key}_{lang}") if lang != "en" and obj.get(f"{key}_{lang}") else obj.get(key, default)


def result_rows(data: dict, lang: str) -> list[tuple[str, str]]:
    rows = []
    for key, value in data["results"].items():
        if isinstance(value, dict):
            for k, v in value.items():
                rows.append((f"{key}.{k}", number(v, lang)))
        else:
            rows.append((key, number(value, lang)))
    return rows


def render_body(note: Note, lang: str = "en") -> str:
    """The note's article (without the page frame): text, results, pin, files, scripts, credit, links."""
    L, d = LABELS[lang], note.data
    own = {"en": note.text, "tr": note.text_tr, "de": note.text_de}.get(lang)
    text = own or note.text
    parts = []
    if not own:
        parts.append(f'<p class="hint">{L["english_only"]}</p>')
    parts.append(f'<div class="note-text">{markdown(fill(text, d, lang), heading_offset=1)}</div>')
    for f in d["files"]:                     # pictures shipped with the note are shown, with their caption
        if f.get("where", "note") == "note" and Path(f["path"]).suffix in PICTURE:
            cap = local(f, "caption", lang)
            src = html.escape(Path(f["path"]).name, quote=True)
            figcap = f"<figcaption>{html.escape(cap)}</figcaption>" if cap else ""
            parts.append(f'<figure class="note-picture"><a href="{src}"><img src="{src}" '
                         f'alt="{html.escape(cap, quote=True)}" loading="lazy"></a>{figcap}</figure>')
    parts.append(f'<h2>{L["results"]}</h2><table class="facts"><tbody>')
    parts += [f"<tr><th>{html.escape(k)}</th><td>{html.escape(v)}</td></tr>" for k, v in result_rows(d, lang)]
    parts.append("</tbody></table>")
    pin = d["pin"]
    parts.append(f'<h2>{L["pin"]}</h2><table class="facts"><tbody>')
    parts.append(f'<tr><th>{L["repo"]}</th><td><a href="{html.escape(pin["repo"], quote=True)}" rel="noopener noreferrer">'
                 f'{html.escape(pin["repo"])}</a></td></tr>')
    for key in ("commit", "lean", "mathlib"):
        parts.append(f"<tr><th>{L[key]}</th><td><code>{html.escape(pin[key])}</code></td></tr>")
    parts.append("</tbody></table>")
    if d["files"]:
        parts.append(f'<h2>{L["files"]}</h2><ul class="files">')
        for f in d["files"]:
            where = f.get("where", "note")
            name = html.escape(f["path"])
            if where == "note":
                name = f'<a href="{html.escape(Path(f["path"]).name, quote=True)}">{name}</a>'
            why = f" — {html.escape(f['why'])}" if f.get("why") else ""
            parts.append(f"<li>{name} <span class=\"where\">({L[where]}{why})</span><br>"
                         f"<code class=\"sha\">{f['sha256']}</code></li>")
        parts.append("</ul>")
    if d["scripts"]:
        parts.append(f'<h2>{L["scripts"]}</h2><pre><code>{html.escape(chr(10).join(d["scripts"]))}</code></pre>')
    parts.append(f'<h2>{L["credit"]}</h2><ul>')
    for c in d["credit"]:
        extra = f" {inline(c['note'])}" if c.get("note") else ""
        parts.append(f"<li><strong>{inline(c['work'])}</strong> — {inline(c['authors'])}. "
                     f"{L['licence']}: {inline(c['licence'])}.{extra}</li>")
    parts.append("</ul>")
    if d.get("links"):
        parts.append(f'<h2>{L["links"]}</h2><ul>')
        parts += [f'<li><a href="{html.escape(x["url"], quote=True)}" rel="noopener noreferrer">{html.escape(x["text"])}</a></li>'
                  for x in d["links"]]
        parts.append("</ul>")
    parts.append(f'<p><a href="data.json">{L["data"]}</a></p>')
    return "\n".join(parts)


def title(note: Note, lang: str) -> str:
    return local(note.data, "title", lang)


def summary(note: Note, lang: str) -> str:
    s = local(note.data, "summary", lang)
    return fill(s, note.data, lang)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", choices=["check", "list"])
    ap.add_argument("--root", type=Path, default=NOTES)
    args = ap.parse_args(argv)
    try:
        notes = load_all(args.root)
    except NoteError as e:
        for p in e.problems:
            print(f"PROBLEM  {p}")
        return 1
    for n in notes:
        print(f"{n.data['date']}  {n.data['kind']:<11}  {n.id}  {n.data['title']}")
    if args.cmd == "check":
        print(f"ok: {len(notes)} notes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Build the static demo site 'MathRPG: Army of Truth - Platonist Playground'. Standard library only.

    py -3 -I tools/demo_site.py build --out DIR [--no-game]     build into DIR (empty or missing, outside the repository)
    py -3 -I tools/demo_site.py check DIR                       check a built folder (no external requests, no storage)

Sources, all in this repository:
- site/site.toml        the site's settings (repository link, host, controller's name, privacy contact and date);
- site/content/<lang>/  the pages in English (en) and Turkish (tr), in the Markdown subset of tools/notes.py;
- site/notes/*/         the results (design/go-live.md §8); every folder found becomes a page, newest first;
- site/assets/          the style sheet and the storage guard;
- web/, topology/, worlds/ and three rank files: the game, copied under game/ with the repository's layout, so its
  relative paths work unchanged. Every game page gets assets/no-storage.js first, so the demo keeps nothing in the
  browser (go-live §5): progress and settings live only while the tab is open.

The site loads nothing from other hosts. `check` scans every built page and style sheet for references to other
origins (scripts, styles, images, frames, fonts, fetches), for cookies and storage calls outside the guard, and for
names that must not be published (the untracked local.toml, [site] forbidden).
"""
from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import notes as nt  # noqa: E402
import claims as cl

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
BRAND = ROOT / "web" / "art" / "brand"
LANGS = ("en", "tr", "de")
PAGES = ["index", "play", "notes", "claims", "records", "manifesto", "copy", "about", "privacy"]
NAV = {
    "en": {"index": "Home", "play": "Play", "notes": "Results", "claims": "Claims", "records": "Records", "manifesto": "Manifesto",
           "copy": "Copy it", "about": "About", "privacy": "Privacy", "name": "English", "languages": "Language",
           "skip": "Skip to the text", "studio": "A Groove Studies game.", "foot": "Experimental, not released; licences are drafts. No cookies, no "
           "tracking, nothing stored.", "missing": "[to be filled in before publishing]"},
    "tr": {"index": "Ana sayfa", "play": "Oyna", "notes": "Sonuçlar", "claims": "İddialar", "records": "Rekorlar", "manifesto": "Manifesto",
           "copy": "Kopyala", "about": "Hakkında", "privacy": "Gizlilik", "name": "Türkçe", "languages": "Dil",
           "skip": "Metne geç", "studio": "Bir Groove Studies oyunu.", "foot": "Deneysel, yayımlanmadı; lisanslar taslak. Çerez yok, izleme "
           "yok, hiçbir şey saklanmıyor.", "missing": "[yayımlamadan önce doldurulacak]"},
    "de": {"index": "Start", "play": "Spielen", "notes": "Ergebnisse", "claims": "Behauptungen", "records": "Rekorde",
           "manifesto": "Manifest", "copy": "Kopieren", "about": "Über", "privacy": "Datenschutz", "name": "Deutsch",
           "languages": "Sprache", "skip": "Zum Text springen", "studio": "Ein Spiel von Groove Studies.",
           "foot": "Experimentell, nicht veröffentlicht; die Lizenzen sind Entwürfe. Keine Cookies, kein Tracking, "
           "nichts wird gespeichert.", "missing": "[vor der Veröffentlichung auszufüllen]"},
}
LOCALES = {"en": "en_GB", "tr": "tr_TR", "de": "de_DE"}
GLOBE = ('<svg class="globe" viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" focusable="false" '
         'fill="none" stroke="currentColor" stroke-width="1.6"><circle cx="12" cy="12" r="9"/>'
         '<path d="M3 12h18M12 3c2.5 2.6 3.8 5.6 3.8 9s-1.3 6.4-3.8 9c-2.5-2.6-3.8-5.6-3.8-9s1.3-6.4 3.8-9z"/></svg>')
HOSTS = {
    "cloudflare": {
        "name": "Cloudflare Pages (Cloudflare, Inc.)",
        "policy": "https://www.cloudflare.com/privacypolicy/",
        "logs_en": "To deliver the pages and protect them from attacks, Cloudflare processes each visitor's IP address, "
                   "the requested address, the time, and the browser's user-agent string, and keeps them in its logs "
                   "for a limited time under its own policy.",
        "logs_de": "Um die Seiten auszuliefern und vor Angriffen zu schützen, verarbeitet Cloudflare die IP-Adresse jedes "
                   "Besuchers, die aufgerufene Adresse, die Uhrzeit und die User-Agent-Kennung des Browsers und speichert "
                   "sie nach seiner eigenen Richtlinie für begrenzte Zeit in seinen Protokollen.",
        "logs_tr": "Sayfaları ulaştırmak ve saldırılara karşı korumak için Cloudflare her ziyaretçinin IP adresini, "
                   "istenen adresi, zamanı ve tarayıcının kimlik dizesini (user-agent) işler ve bunları kendi "
                   "politikasına göre sınırlı bir süre kayıtlarında tutar.",
    },
    "github": {
        "name": "GitHub Pages (GitHub, Inc.)",
        "policy": "https://docs.github.com/en/site-policy/privacy-policies/github-general-privacy-statement",
        "logs_en": "To deliver the pages and keep the service secure, GitHub records each visitor's IP address, as "
                   "GitHub's documentation for GitHub Pages says, and keeps it under its own policy.",
        "logs_de": "Um die Seiten auszuliefern und den Dienst sicher zu halten, speichert GitHub die IP-Adresse jedes "
                   "Besuchers, wie die Dokumentation von GitHub Pages sagt, und bewahrt sie nach seiner eigenen Richtlinie auf.",
        "logs_tr": "Sayfaları ulaştırmak ve hizmeti güvende tutmak için GitHub, GitHub Pages belgelerinde yazdığı "
                   "gibi her ziyaretçinin IP adresini kaydeder ve kendi politikasına göre saklar.",
    },
}
GAME_FILES = ["rank/flt.json", "rank/raid-flt.json", "rank/raid-masullo.json", "rank/raid-rh.json", "rank/aphorism-lab.json",
              "rank/meme-lab.json", "rank/anatomy-worlds.json", "rank/anatomy-rh.json", "rank/contribution-rh.json", "rank/statement-audit.json", "rank/statement-forms.json", "rank/texts-manifest.json", "worlds/manifest.json",
              "claims/registry.json", "claims/conjectures.json",
              "LICENSE", "LICENSE-CC-BY", "NOTICE", "THIRD_PARTY.md",
              "docs/how-the-game-works.md"]                     # linked from the game's Help ("How the game works")
GAME_TREES = [("web", ("*",)), ("topology", ("*",)), ("worlds", ("*-world-3d.html",)),
              ("rank", ("aphorism-web/*",)), ("lab", ("results/*",)), ("aphorisms", ("examples/*",))]
GAME_PAGES = ["web/index.html", "web/play/index.html", "web/world3d/index.html"]
SOCIAL_IMAGE = ROOT / "docs" / "images" / "social-preview.png"
SKIP_SUFFIXES = {".py", ".pyc", ".log", ".tsv"}

EXTERNAL = re.compile(
    rb"""(?ix)
    (?:<(?:script|img|iframe|frame|embed|source|audio|video|track|object|input)\b[^>]*?\b(?:src|data|poster|srcset)\s*=\s*["']?\s*(?:https?:)?//)
    | (?:<link\b(?=[^>]*\brel\s*=\s*["']?(?:stylesheet|preload|prefetch|preconnect|dns-prefetch|modulepreload|icon|manifest))[^>]*\bhref\s*=\s*["']?\s*(?:https?:)?//)
    | (?:@import\s+(?:url\()?\s*["']?(?:https?:)?//)
    | (?:(?<![\w.$])(?-i:url)\(\s*["']?(?:https?:)?//)       # CSS url(); JavaScript's `new URL(` is not a request
    | (?:\b(?:fetch|importScripts|EventSource|WebSocket|sendBeacon)\s*\(\s*["'`](?:https?:|wss?:)?//)
    | (?:\bimport\s*(?:[\w*{}\s,]+from\s*)?["'](?:https?:)?//)
    """)
STORAGE = re.compile(rb"document\.cookie|\bindexedDB\b|\bcaches\.open\b|navigator\.serviceWorker")
WEB_STORAGE = re.compile(rb"\b(?:localStorage|sessionStorage)\b")


def settings(path: Path = SITE / "site.toml") -> dict:
    return tomllib.loads(path.read_text(encoding="utf-8"))


def forbidden_words(path: Path = ROOT / "local.toml") -> list[str]:
    if not path.is_file():
        return []
    return list(tomllib.loads(path.read_text(encoding="utf-8")).get("site", {}).get("forbidden", []))


# --------------------------------------------------------------------------------------------------------------- pages

def page_name(page: str, lang: str) -> str:
    """The file a page is written to, relative to the site root."""
    base = "index.html" if page == "index" else f"{page}.html"
    return base if lang == "en" else f"{lang}/{base}"


def rel(from_file: str, to_file: str) -> str:
    """A relative link between two files of the built site."""
    depth = from_file.count("/")
    return "../" * depth + to_file if to_file else "../" * depth or "./"


def frame(lang: str, current: str, this_file: str, title: str, body: str, alternates: dict, cfg: dict,
          description: str = "") -> str:
    L = NAV[lang]
    css = rel(this_file, "assets/site.css")
    brand = rel(this_file, "assets/brand/")
    links = []
    for page in PAGES:
        target = rel(this_file, "game/web/play/index.html") if page == "play" else rel(this_file, page_name(page, lang))
        attr = ' aria-current="page"' if page == current else ""
        links.append(f'<a href="{target}"{attr}>{L[page]}</a>')
    langs = "".join(f'<a href="{rel(this_file, alternates[o])}" hreflang="{o}" lang="{o}">{NAV[o]["name"]}</a>'
                    for o in LANGS if o != lang)
    links.append(f'<span class="langs" role="group" aria-label="{L["languages"]}">{GLOBE}{langs}</span>')
    site_title = cfg["title_" + lang] if f"title_{lang}" in cfg else cfg["title"]
    full = site_title if current == "index" else f"{title} · {site_title}"
    description = description or first_paragraph(body)
    desc = f'<meta name="description" content="{html.escape(description, quote=True)}">\n' if description else ""
    desc += social_tags(cfg, lang, this_file, alternates, full, description)
    body_class = ' class="home"' if current == "index" else f' class="page-{current}"'
    lead = (f'<img class="title-mark" src="{brand}mathrpg-shield.svg" alt="" width="72" height="86">\n' if current == "index"
            else f'<p class="kicker">{L[current]}</p>\n')
    return f"""<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer">
<meta name="color-scheme" content="dark">
<title>{html.escape(full)}</title>
{desc}<link rel="icon" type="image/svg+xml" href="{brand}app-icon-32.svg">
<link rel="stylesheet" href="{css}">
</head>
<body{body_class}>
<a class="skip" href="#text">{L["skip"]}</a>
<header class="top">
<a class="brand" href="{rel(this_file, page_name('index', lang))}"><img src="{brand}mathrpg-shield.svg" alt="" width="24" height="29">MathRPG<span>: Army of Truth</span></a>
<nav aria-label="{'Site' if lang == 'en' else 'Site'}">{''.join(links)}</nav>
</header>
<main id="text">
{lead}{body}
</main>
<footer class="foot"><p class="studio"><img src="{brand}groove-studies-mark.svg" alt="" width="28" height="28">{L["studio"]}</p><p>{L["foot"]} <a href="{rel(this_file, page_name('about', lang))}">{L["about"]}</a> ·
<a href="{rel(this_file, page_name('privacy', lang))}">{L["privacy"]}</a></p></footer>
</body>
</html>
"""


def public_path(name: str) -> str:
    if name.endswith("index.html"):
        return "/" + name[: -len("index.html")]
    return "/" + name[: -len(".html")] if name.endswith(".html") else "/" + name


def first_paragraph(body: str, limit: int = 200) -> str:
    m = re.search(r"<p>(.*?)</p>", body, re.S)
    if not m:
        return ""
    text = " ".join(html.unescape(re.sub(r"<[^>]+>", "", m.group(1))).split())
    if len(text) <= limit:
        return text
    end = text.rfind(". ", 0, limit)
    if end >= 80:
        return text[:end + 1]
    cut = text[:limit].rsplit(" ", 1)[0].rstrip(",;:")
    return cut + "…"


def social_tags(cfg: dict, lang: str, this_file: str, alternates: dict, title: str, description: str) -> str:
    base = (cfg.get("site_url") or "").rstrip("/")
    if not base:
        return ""
    e = lambda s: html.escape(s, quote=True)
    tags = [
        f'<link rel="canonical" href="{e(base + public_path(this_file))}">',
        f'<link rel="alternate" hreflang="{lang}" href="{e(base + public_path(this_file))}">',
        *(f'<link rel="alternate" hreflang="{o}" href="{e(base + public_path(alternates[o]))}">'
          for o in LANGS if o != lang and o in alternates),
        '<meta property="og:type" content="website">',
        f'<meta property="og:site_name" content="{e(cfg["title"])}">',
        f'<meta property="og:title" content="{e(title)}">',
        f'<meta property="og:url" content="{e(base + public_path(this_file))}">',
        f'<meta property="og:locale" content="{LOCALES[lang]}">',
        f'<meta property="og:image" content="{e(base + "/assets/" + SOCIAL_IMAGE.name)}">',
        '<meta property="og:image:width" content="1280">',
        '<meta property="og:image:height" content="640">',
        '<meta name="twitter:card" content="summary_large_image">',
    ]
    if description:
        tags.append(f'<meta property="og:description" content="{e(description)}">')
    return "\n".join(tags) + "\n"


def sitemap(cfg: dict, pages: list[str]) -> str:
    base = cfg["site_url"].rstrip("/")
    urls = "".join(f"<url><loc>{html.escape(base + public_path(p))}</loc></url>\n" for p in pages)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + urls + "</urlset>\n")


def site_fields(cfg: dict, lang: str) -> dict:
    host = HOSTS[cfg["host"]]
    missing = NAV[lang]["missing"]
    return {"site": {
        "repo_url": cfg.get("repo_url") or missing,
        "controller": cfg.get("controller") or missing,
        "contact": cfg["privacy_contact"],
        "privacy_date": cfg["privacy_date_" + lang],
        "host_name": host["name"], "host_policy": host["policy"], "host_logs": host["logs_" + lang],
    }}


def content(page: str, lang: str, cfg: dict) -> tuple[str, str]:
    """(title, html) of a content page: the first `# ` heading is the title."""
    text = (SITE / "content" / lang / f"{page}.md").read_text(encoding="utf-8")
    fields = site_fields(cfg, lang)
    text = re.sub(r"\{\{\s*(site\.[a-z_]+)\s*\}\}", lambda m: str(nt.lookup(fields, m.group(1))), text)
    m = re.match(r"#\s+(.+)\n", text)
    title = m.group(1).strip() if m else page
    return title, nt.markdown(text)


def claims_body(lang: str) -> str:
    data = cl.load()
    body = nt.markdown(cl.local(data, "novelty", lang)) + nt.markdown(cl.markdown(data, lang))
    return claim_cards(body + nt.markdown(cl.markdown_conjectures(cl.load_conjectures(), lang)))


VERDICTS = {"holds": "holds", "tutar": "holds", "proved": "proved", "ispatlandı": "proved", "fails": "fails",
            "tutmaz": "fails", "measured": "measured", "ölçüldü": "measured", "undecided": "undecided",
            "karar verilemez": "undecided", "depends on the frame": "frame", "çerçeveye bağlı": "frame",
            "bewiesen": "proved", "gilt": "holds", "gilt nicht": "fails", "gemessen": "measured",
            "unentschieden": "undecided", "hängt vom Rahmen ab": "frame"}
CLAIM = re.compile(r'<p><strong>([A-Z]-\d{4}\.[^<]*)</strong>(?: \(([^)<]*)\))?</p>\n((?:<p>.*?</p>\n)*)(<ul>.*?</ul>)', re.S)


def claim_cards(body: str) -> str:
    def card(m: re.Match) -> str:
        word = m.group(2)
        verdict = VERDICTS.get(word, "open") if word else "open"
        chip = f' <span class="verdict">{word}</span>' if word else ""
        return (f'<section class="claim" data-verdict="{verdict}"><p class="claim-head"><strong>{m.group(1)}</strong>{chip}</p>\n'
                f'{m.group(3)}{m.group(4)}</section>')
    return CLAIM.sub(card, body)


def wrap_tables(body: str) -> str:
    return body.replace("<table>", '<div class="scroll"><table>').replace("<table class=\"facts\">",
            '<div class="scroll"><table class="facts">').replace("</table>", "</table></div>")


def notes_list(notes: list[nt.Note], lang: str, this_file: str) -> str:
    kinds = nt.LABELS[lang]["kind"]
    items = []
    for n in notes:
        href = rel(this_file, note_file(n, lang))
        items.append(f'<li><a href="{href}"><strong>{html.escape(nt.title(n, lang))}</strong></a>'
                     f'<br><span class="meta">{n.data["date"]} · {kinds[n.data["kind"]]}</span>'
                     f'<br>{html.escape(nt.summary(n, lang))}</li>')
    return f'<ul class="notes">{"".join(items)}</ul>'


def note_file(note: nt.Note, lang: str) -> str:
    return f"notes/{note.id}/index.html" if lang == "en" else f"notes/{note.id}/{lang}.html"


def records_table(notes: list[nt.Note], lang: str, this_file: str) -> str:
    head = {"en": ("Declaration", "Rank", "Environment", "Measured", "Note"),
            "tr": ("Bildirim", "Rank", "Ortam", "Ölçüldü", "Not"),
            "de": ("Deklaration", "Rang", "Umgebung", "Gemessen", "Notiz")}[lang]
    rows = []
    for n in notes:
        rec = n.data.get("record")
        if not rec:
            continue
        repo = n.data["pin"]["repo"].rstrip("/").split("/")[-2:]
        rows.append(f"<tr><td><code>{html.escape(rec['declaration'])}</code></td><td>{rec['rank']}</td>"
                    f"<td>{html.escape('/'.join(repo))} <code>{html.escape(n.data['pin']['commit'][:12])}</code></td>"
                    f"<td>{n.data['date']}</td><td><a href=\"{rel(this_file, note_file(n, lang))}\">"
                    f"{html.escape(nt.title(n, lang))}</a></td></tr>")
    return ('<div class="scroll"><table><thead><tr>' + "".join(f"<th>{h}</th>" for h in head) +
            "</tr></thead><tbody>" + "".join(rows) + "</tbody></table></div>")


def build_pages(out: Path, cfg: dict, notes: list[nt.Note]) -> list[str]:
    written = []

    def write(name: str, text: str) -> None:
        f = out / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8", newline="\n")
        written.append(name)

    for lang in LANGS:
        for page in PAGES:
            if page == "play":
                continue
            this = page_name(page, lang)
            title, body = content(page, lang, cfg)
            if page == "notes":
                body += notes_list(notes, lang, this)
            elif page == "records":
                body += records_table(notes, lang, this)
            elif page == "claims":
                body += claims_body(lang)
            elif page == "index":
                body = body.replace("<p>{{latest}}</p>", notes_list(notes[:3], lang, this))
            elif page == "manifesto" and lang != "en":
                body += '<div lang="en">' + content("manifesto", "en", cfg)[1] + "</div>"
            write(this, frame(lang, page, this, title, wrap_tables(body), {o: page_name(page, o) for o in LANGS}, cfg))
        for n in notes:
            this = note_file(n, lang)
            kinds = nt.LABELS[lang]["kind"]
            body = (f'<p class="meta">{n.data["date"]} · {kinds[n.data["kind"]]} · {html.escape(n.data["subject"])}</p>'
                    f'<h1>{html.escape(nt.title(n, lang))}</h1>' + wrap_tables(nt.render_body(n, lang)))
            write(this, frame(lang, "notes", this, nt.title(n, lang), body, {o: note_file(n, o) for o in LANGS}, cfg,
                              nt.summary(n, lang)))
    for n in notes:                                    # the note's own files: data.json and listed pictures
        dest = out / "notes" / n.id
        shutil.copyfile(n.folder / "data.json", dest / "data.json")
        written.append(f"notes/{n.id}/data.json")
        for f in n.data["files"]:
            if f.get("where", "note") == "note":
                shutil.copyfile(n.folder / f["path"], dest / Path(f["path"]).name)
                written.append(f"notes/{n.id}/{Path(f['path']).name}")
    return written


# ---------------------------------------------------------------------------------------------------------------- game

def game_sources(root: Path = ROOT) -> list[str]:
    files = [f for f in GAME_FILES if (root / f).is_file()]
    for top, patterns in GAME_TREES:
        for f in sorted((root / top).rglob("*")):
            r = f.relative_to(root).as_posix()
            if (f.is_file() and not f.is_symlink() and f.suffix not in SKIP_SUFFIXES and "__pycache__" not in r
                    and any(f.match(p) for p in patterns)):
                files.append(r)
    return sorted(set(files))


GUARD_TAG = '<script src="{}"></script>'
SCRIPT_TAG = re.compile(r"<script\b([^>]*)>(.*?)</script>", re.S | re.I)
SCRIPT_SRC = re.compile(r"\bsrc\s*=", re.I)
SCRIPT_TYPE = re.compile(r'\btype\s*=\s*["\']([^"\']*)["\']', re.I)
INLINE_JS_TYPES = {"", "module", "text/javascript", "application/javascript", "text/ecmascript", "application/ecmascript"}


def externalize_scripts(text: str, page: str, out: Path) -> tuple[str, list[str]]:
    written: list[str] = []
    stem, folder = Path(page).stem, Path(page).parent

    def replace(match: re.Match) -> str:
        attrs, body = match.group(1), match.group(2)
        if SCRIPT_SRC.search(attrs):
            return match.group(0)
        kind = SCRIPT_TYPE.search(attrs)
        if (kind.group(1).strip().lower() if kind else "") not in INLINE_JS_TYPES:
            return match.group(0)
        if not body.strip():
            return match.group(0)
        name = f"{stem}.inline-{len(written)}.js"
        (out / "game" / folder / name).write_text(body, encoding="utf-8", newline="\n")
        written.append("game/" + (folder / name).as_posix())
        return f"<script{attrs} src=\"{name}\"></script>"

    return SCRIPT_TAG.sub(replace, text), written


def build_game(out: Path, root: Path = ROOT) -> list[str]:
    written = []
    for r in game_sources(root):
        dest = out / "game" / r
        dest.parent.mkdir(parents=True, exist_ok=True)
        if r in GAME_PAGES:
            text = (root / r).read_text(encoding="utf-8")
            guard = GUARD_TAG.format(rel("game/" + r, "assets/no-storage.js"))
            text, n = re.subn(r"(<meta charset=\"utf-8\">)", r"\1\n" + guard.replace("\\", "\\\\"), text, count=1)
            if n != 1:
                raise SystemExit(f"{r}: no <meta charset> to put the storage guard after")
            if r == "web/play/index.html":
                extra = (f'<meta name="mathrpg-site" content="{rel("game/" + r, "index.html")}">\n'
                         '<meta name="mathrpg-showcase" content="1">')
                text = text.replace(guard, guard + "\n" + extra, 1)
            text, scripts = externalize_scripts(text, r, out)
            dest.write_text(text, encoding="utf-8", newline="\n")
            written.append("game/" + r)
            written += scripts
        else:
            shutil.copyfile(root / r, dest)
            written.append("game/" + r)
    return written


# --------------------------------------------------------------------------------------------------------------- build

def _inside(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


HEADERS_FILE = (
    "/*\n"
    "  Cache-Control: no-cache\n"
    "  X-Content-Type-Options: nosniff\n"
    "  X-Frame-Options: SAMEORIGIN\n"
    "  Referrer-Policy: no-referrer\n"
    "  Cross-Origin-Opener-Policy: same-origin\n"
    "  Strict-Transport-Security: max-age=31536000; includeSubDomains\n"
    "  Permissions-Policy: accelerometer=(), autoplay=(), camera=(), display-capture=(), "
    "geolocation=(), gyroscope=(), magnetometer=(), microphone=(), midi=(), payment=(), usb=(), "
    "xr-spatial-tracking=()\n"
    "  Content-Security-Policy: default-src 'self'; base-uri 'none'; object-src 'none'; "
    "frame-ancestors 'self'; form-action 'self'; img-src 'self' data: blob:; font-src 'self'; "
    "style-src 'self' 'unsafe-inline'; script-src 'self'; worker-src 'self'; "
    "connect-src 'self'; manifest-src 'self'\n"
)


def build(out: Path, game: bool = True, cfg: dict | None = None) -> list[str]:
    cfg = cfg or settings()
    if _inside(out, ROOT):
        raise SystemExit(f"refused: {out} must be outside the repository")
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise SystemExit(f"refused: {out} is not an empty folder")
    notes = nt.load_all()
    claim_problems = cl.check(cl.load()) + cl.check_conjectures(cl.load_conjectures())
    if claim_problems:
        raise SystemExit("refused: claims/registry.json does not match its evidence:\n" + "\n".join(claim_problems))
    out.mkdir(parents=True, exist_ok=True)
    written = []
    for f in sorted((SITE / "assets").iterdir()):
        (out / "assets").mkdir(exist_ok=True)
        shutil.copyfile(f, out / "assets" / f.name)
        written.append(f"assets/{f.name}")
    for f in sorted(BRAND.glob("*.svg")):            # the marks of web/art/brand, for the pages' header and footer
        (out / "assets" / "brand").mkdir(parents=True, exist_ok=True)
        shutil.copyfile(f, out / "assets" / "brand" / f.name)
        written.append(f"assets/brand/{f.name}")
    if SOCIAL_IMAGE.is_file():
        shutil.copyfile(SOCIAL_IMAGE, out / "assets" / SOCIAL_IMAGE.name)
        written.append(f"assets/{SOCIAL_IMAGE.name}")
    pages = build_pages(out, cfg, notes)
    written += pages
    if game:
        written += build_game(out)
    (out / "_headers").write_text(HEADERS_FILE, encoding="utf-8", newline="\n")
    written.append("_headers")
    if cfg.get("site_url"):
        listed = [p for p in pages if p.endswith(".html")] + (["game/web/play/index.html"] if game else [])
        (out / "sitemap.xml").write_text(sitemap(cfg, listed), encoding="utf-8", newline="\n")
        (out / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {cfg['site_url'].rstrip('/')}/sitemap.xml\n",
                                        encoding="utf-8", newline="\n")
        written += ["sitemap.xml", "robots.txt"]
    return written


def check(out: Path, words: list[str] | None = None) -> list[str]:
    """Problems in a built folder: external references, cookies or storage, unpublishable names."""
    words = forbidden_words() if words is None else words
    problems = []
    for f in sorted(out.rglob("*")):
        if not f.is_file():
            continue
        r = f.relative_to(out).as_posix()
        data = f.read_bytes()
        if f.suffix in {".html", ".css", ".js", ".svg", ".mjs"}:
            for m in EXTERNAL.finditer(data):
                problems.append(f"{r}: external reference {m.group()[:90]!r}")
            for m in STORAGE.finditer(data):
                problems.append(f"{r}: cookie or storage call {m.group()!r}")
            if WEB_STORAGE.search(data) and f.suffix == ".html" and r.startswith("game/") is False:
                problems.append(f"{r}: web storage on a site page")
        for w in words:
            if w.encode() in data:
                problems.append(f"{r}: forbidden name {w!r}")
    problems += broken_links(out)
    for page in GAME_PAGES:
        f = out / "game" / page
        if f.is_file() and b"no-storage.js" not in f.read_bytes().split(b"<script", 1)[1][:200]:
            problems.append(f"game/{page}: the storage guard is not the first script")
    return problems


HREF = re.compile(r'(?:href|src)="([^"#?]+)(?:[#?][^"]*)?"')


def broken_links(out: Path) -> list[str]:
    """Relative links and sources of the site's own pages (not the game's) that point to no file."""
    problems = []
    for f in sorted(out.rglob("*.html")):
        r = f.relative_to(out).as_posix()
        if r.startswith("game/"):
            continue
        for m in HREF.finditer(f.read_text(encoding="utf-8")):
            url = m.group(1)
            if re.match(r"[a-z]+:", url) or url.startswith("//"):
                continue
            target = (f.parent / url).resolve()
            if not (out / "game").is_dir() and target.is_relative_to((out / "game").resolve()):
                continue                                   # a --no-game build: the game is not there by design
            if target.is_dir():
                target = target / "index.html"
            if not target.is_file():
                problems.append(f"{r}: broken link {url!r}")
    return problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--out", type=Path, required=True)
    b.add_argument("--no-game", action="store_true", help="the pages only (fast; for tests)")
    c = sub.add_parser("check")
    c.add_argument("out", type=Path)
    args = ap.parse_args(argv)
    if args.cmd == "build":
        cfg = settings()
        for key in ("repo_url", "controller"):
            if not cfg.get(key):
                print(f"WARNING  site.toml: {key} is empty; the pages show a placeholder")
        written = build(args.out, not args.no_game, cfg)
        size = sum((args.out / w).stat().st_size for w in written)
        print(f"built {len(written)} files, {size:,} bytes, into {args.out}")
        problems = check(args.out)
    else:
        problems = check(args.out)
    for p in problems:
        print(f"PROBLEM  {p}")
    print("check: ok" if not problems else f"check: {len(problems)} problems")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())

"""MathRPG: arXiv metadata for the papers the worlds cite (MR-0035, 23.11.2026; decision P3 in
records/design/mathrpg/provenance-and-papers.md). Standard library only.

    python3 world/arxiv.py fetch --bib PATH [--bib PATH …] [--provenance rank/provenance-mathlib.json]
                                 [--out world/data/arxiv-metadata.json]
    python3 world/arxiv.py ids   --bib PATH … [--provenance …]          (list the ids, fetch nothing)

Ids come from bib entries (eprint fields, arXiv URLs, `arXiv:` text, arXiv's DOI 10.48550/arXiv.<id>; the same
rules as world/provenance.py's `cite`) and from MR-0034's per-file `cites`. A version (`v2`) is kept when the source
gives one, and that version is what is fetched.

Fetching uses arXiv's public API (export.arxiv.org/api/query, Atom XML): at most one request every 3 s, at most 50
ids per request, a generic client name and nothing personal in headers or URLs. The output file is also the cache:
an id already in it is never fetched again. Only metadata is stored (title, authors exactly as listed, dates,
abstract, DOI, journal reference, categories, version); PDFs and sources are never fetched. arXiv's metadata is
CC0 1.0, and the file says so.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

_spec = importlib.util.spec_from_file_location("provenance", Path(__file__).with_name("provenance.py"))
provenance = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(provenance)

FORMAT = "mathrpg-arxiv/1"
API = "https://export.arxiv.org/api/query"
USER_AGENT = "mathrpg-metadata/1 (research tool; metadata only)"
MIN_INTERVAL = 3.0
BATCH = 50
BACKOFF = (10.0, 30.0, 60.0)   # pauses after a 429 / 503 answer, unless the server says Retry-After
LICENCE = ("arXiv metadata (titles, authors, abstracts, dates, identifiers) is offered under CC0 1.0; "
           "https://info.arxiv.org/help/api/tou.html. No PDF or source was fetched.")
NS = {"a": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom",
      "os": "http://a9.com/-/spec/opensearch/1.1/"}
ID = re.compile(r"^(?:[a-z-]+(?:\.[A-Z]{2})?/\d{7}|\d{4}\.\d{4,5})(v\d+)?$")


def normalise(raw: str) -> str | None:
    """An arXiv id as written in a source, cleaned: `arXiv:` and URL prefixes removed, `.pdf` dropped. None when it
    is not an id."""
    s = raw.strip()
    s = re.sub(r"^(?:https?://)?(?:www\.)?arxiv\.org/(?:abs|pdf)/", "", s, flags=re.I)
    s = re.sub(r"^arxiv:\s*", "", s, flags=re.I)
    s = re.sub(r"\.pdf$", "", s, flags=re.I)
    return s if ID.match(s) else None


def split_version(i: str) -> tuple[str, int | None]:
    m = re.match(r"^(.*?)(?:v(\d+))?$", i)
    return m.group(1), int(m.group(2)) if m.group(2) else None


def collect(bibs: list[Path], prov: Path | None) -> dict[str, list[str]]:
    """{arXiv id as cited (version kept): [where it was cited]}."""
    found: dict[str, list[str]] = {}

    def add(raw: str, where: str):
        i = normalise(raw)
        if i:
            found.setdefault(i, [])
            if where not in found[i]:
                found[i].append(where)

    for bib in bibs:
        entries = provenance.parse_bib(bib.read_text(encoding="utf-8"))
        for key in entries:
            rec = provenance.cite(key, entries)
            if rec.get("arxiv"):
                add(rec["arxiv"], f"{bib.name}:{key}")
    if prov is not None and prov.exists():
        doc = json.loads(prov.read_text(encoding="utf-8"))
        for path, f in doc.get("files", {}).items():
            for c in f.get("cites", []):
                if c.get("arxiv"):
                    add(c["arxiv"], f"provenance:{c['key']}")
    return dict(sorted(found.items()))


def parse_feed(xml_text: str) -> dict[str, dict]:
    """The entries of one API response, keyed by the id the API echoes (with its version)."""
    root = ET.fromstring(xml_text)
    out = {}
    for e in root.findall("a:entry", NS):
        raw_id = (e.findtext("a:id", "", NS) or "").strip()
        title = " ".join((e.findtext("a:title", "", NS) or "").split())
        if not raw_id.startswith("http") or title == "Error":
            continue
        full = raw_id.rsplit("/abs/", 1)[-1]
        base, version = split_version(full)
        out[full] = {
            "id": base,
            "version": version,
            "title": title,
            # exactly as listed and in order; two people with the same name stay two entries, nothing is merged
            "authors": [" ".join((a.findtext("a:name", "", NS) or "").split()) for a in e.findall("a:author", NS)],
            "published": (e.findtext("a:published", "", NS) or "").strip(),
            "updated": (e.findtext("a:updated", "", NS) or "").strip(),
            "abstract": " ".join((e.findtext("a:summary", "", NS) or "").split()),
            "doi": (e.findtext("arxiv:doi", "", NS) or "").strip() or None,
            "journal_ref": " ".join((e.findtext("arxiv:journal_ref", "", NS) or "").split()) or None,
            "primary_category": (e.find("arxiv:primary_category", NS).get("term")
                                 if e.find("arxiv:primary_category", NS) is not None else None),
            "categories": [c.get("term") for c in e.findall("a:category", NS)],
        }
    return out


class Fetcher:
    """One request at a time, at least MIN_INTERVAL seconds apart. `opener` is replaceable for tests."""

    def __init__(self, opener=None, clock=time.monotonic, sleep=time.sleep, log=print):
        self.opener, self.clock, self.sleep, self.log = opener or self._open, clock, sleep, log
        self.last = None
        self.requests = 0

    @staticmethod
    def _open(url: str) -> str:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.read().decode("utf-8")

    def get(self, ids: list[str]) -> str:
        """One query. A 429 or 503 answer is retried at most len(BACKOFF) times, after the server's Retry-After
        (when it gives one) or the next BACKOFF pause; then the error is raised."""
        url = API + "?" + urllib.parse.urlencode({"id_list": ",".join(ids), "max_results": len(ids)})
        for attempt in range(len(BACKOFF) + 1):
            if self.last is not None:
                wait = MIN_INTERVAL - (self.clock() - self.last)
                if wait > 0:
                    self.sleep(wait)
            self.last = self.clock()
            self.requests += 1
            try:
                return self.opener(url)
            except urllib.error.HTTPError as e:
                if e.code not in (429, 503) or attempt == len(BACKOFF):
                    raise
                after = e.headers.get("Retry-After") if e.headers else None
                pause = float(after) if after and after.isdigit() else BACKOFF[attempt]
                self.log(f"  arXiv answered {e.code}; waiting {pause:.0f} s before retry {attempt + 1}")
                self.sleep(pause)
        raise RuntimeError("unreachable")


def load(out: Path) -> dict:
    if out.exists():
        return json.loads(out.read_text(encoding="utf-8"))
    return {"format": FORMAT, "licence": LICENCE, "papers": {}, "not_found": {}}


def fetch(cited: dict[str, list[str]], doc: dict, fetcher: Fetcher) -> dict:
    """Fill doc["papers"] (keyed by the id as cited) for every cited id not yet in the cache."""
    todo = [i for i in cited if i not in doc["papers"] and i not in doc["not_found"]]
    for k in range(0, len(todo), BATCH):
        batch = todo[k:k + BATCH]
        got = parse_feed(fetcher.get(batch))
        for i in batch:
            base, version = split_version(i)
            hit = got.get(i) if version else next((v for key, v in got.items() if split_version(key)[0] == base), None)
            if hit is None:
                doc["not_found"][i] = {"cited_in": cited[i]}
            else:
                doc["papers"][i] = {**hit, "cited_in": cited[i]}
        fetcher.log(f"  request {fetcher.requests}: {len(batch)} ids, {len(got)} entries")
    for i in doc["papers"]:                 # keep the citing places current even for cached papers
        if i in cited:
            doc["papers"][i]["cited_in"] = cited[i]
    return doc


def dump(doc: dict) -> str:
    return json.dumps(doc, ensure_ascii=False, indent=1, sort_keys=True) + "\n"


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("command", choices=("fetch", "ids"))
    ap.add_argument("--bib", type=Path, action="append", default=[])
    ap.add_argument("--provenance", type=Path)
    ap.add_argument("--out", type=Path, default=Path(__file__).resolve().parent / "data" / "arxiv-metadata.json")
    args = ap.parse_args(argv)
    cited = collect(args.bib, args.provenance)
    print(f"{len(cited)} cited arXiv ids ({sum(1 for i in cited if split_version(i)[1])} with a version)")
    if args.command == "ids":
        for i, where in cited.items():
            print(i, " ".join(where))
        return 0
    t0 = time.time()
    doc = load(args.out)
    fetcher = Fetcher()
    fetch(cited, doc, fetcher)
    doc["sources"] = sorted({w.split(":", 1)[0] for ws in cited.values() for w in ws})
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(dump(doc), encoding="utf-8", newline="\n")
    print(f"{len(doc['papers'])} papers, {len(doc['not_found'])} not found; {fetcher.requests} requests; "
          f"{time.time() - t0:.1f} s; wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

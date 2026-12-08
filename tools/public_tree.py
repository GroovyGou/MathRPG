"""Copy the reviewed public tree of this repository into an empty folder outside it. Standard library only.

    py -3 -I tools/public_tree.py check                 scan what would be copied; copies nothing
    py -3 -I tools/public_tree.py copy --out DIR        copy into DIR (must be empty or missing, outside the repository)
    py -3 -I tools/public_tree.py copy --out DIR --manifest FILE

Candidates are the files that git tracks, plus one kind of generated file: the world pages
`worlds/<id>-world-3d.html` that `worlds/manifest.json` names (git ignores them; they ship by the decision of
28.11.2026, so that every world of the atlas opens in a copy). Other generated output (web/texts shards, the world
cones `worlds/*.cone.json`, video output) never travels. A candidate is copied only when an ALLOW pattern matches it
and no DENY pattern does; the world pages pass the same size limit and scan. The copy is refused as a whole when:
- a world in worlds/manifest.json has no page on disk (build it with world/worlds.py scenes, which needs the cones);
- a candidate is larger than MAX_BYTES;
- the scan flags a candidate: a secret (private keys, tokens), a personal path (a user folder on Windows, macOS or
  Linux), an e-mail address outside ALLOWED_EMAILS, or a word from the untracked local word list (`local.toml`,
  section [public_tree]: the private infrastructure's names and this machine's account names), or the whole word
  "owner" outside the licence texts, code identifiers and the rank model's term (see OWNER_WORD).

The manifest lists every copied file with its size and SHA-256, sorted by path (generated files are marked
"generated"), and the excluded tracked files with the rule that excluded them. In the copy, `.gitignore` gets one
exception line so that a repository made from the copy tracks the world pages.

`referenced_exclusions` (used by the tests) checks statically that no shipped program names an excluded file. The private history never travels: the public repository starts from this folder.
"""
from __future__ import annotations

import argparse
import fnmatch
import gzip
import hashlib
import lzma
import json
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parent.parent
MAX_BYTES = 5 * 1024 * 1024

# Paths are POSIX, relative to the repository root. `**` matches across folders (fnmatch's `*` already does).
ALLOW = [
    "*.lean", "ivt-cone*.json", "MathRPGLean/*", "lakefile.toml", "lake-manifest.json", "lean-toolchain",
    "README.md", "SECURITY.md", "CONTRIBUTING.md", "CITATION.cff", ".github/workflows/tests.yml", "AGENTS.md", "CLAUDE.md", ".claude/skills/*", "THIRD_PARTY.md", "LICENSE", "LICENSE-CC-BY", "NOTICE", "ROADMAP.md", ".gitignore", ".gitattributes",
    "design/*", "docs/*", "dominions/*", "landmarks/*", "rank/*.json", "rank/RULES.md", "rank/mathlib-data-places.txt", "rank/ivt-world.tsv", "rank/mathlib-axioms.tsv.gz", "rank/mathlib-lite.tsv.xz", "rank/mathlib-lite-edges.tsv.xz", "rank/mathlib-lite-modules.tsv.xz", "aphorisms/*", "lab/*", "claims/*", "external/*", "registry/*",
    "scenes/*", "server/*", "site/*", "tools/*", "topology/*", "video/*", "web/*", "world/*", "worlds/manifest.json",
]
# Checked first: a DENY match wins over ALLOW. Each rule has a reason that the manifest prints.
DENY = [
    (".*/*", "hidden folder (studio state or unreviewed workflows)"),
    ("tasks/*", "internal planning notes"),
    ("design/go-live.md", "internal plan"),
    ("*vendor/*", "vendor copies"),
    (".lake/*", "build output"),
    ("*.log", "logs"),
    ("rank/*.tsv", "rank tables are generated; only rank/ivt-world.tsv is listed"),
    ("local.toml", "this machine's private settings"),
    ("*__pycache__/*", "bytecode"),
    ("*_tmp.py", "one-off leftover script"),
    ("site/dist/*", "built site"),
    ("external/tseitin/rule-4b.md", "test 4b predictions, published with the results after review"),
]
ALWAYS_LISTED = {"rank/ivt-world.tsv", ".claude/skills/mathrpg/SKILL.md", ".github/workflows/tests.yml"}   # listed exceptions to a DENY rule
# Generated files that ship although git ignores them: the world page of each world in worlds/manifest.json.
WORLDS_MANIFEST = "worlds/manifest.json"
WORLD_PAGE = re.compile(r"^worlds/[\w-]+-world-3d\.html$")
GITIGNORE_EXCEPTION = ("\n# Public tree: the world pages ship with this copy (tools/public_tree.py)\n"
                       "!/worlds/*-world-3d.html\n")

ALLOWED_EMAILS = {"privacy@groovestudies.com", "git@github.com"}   # the contact; git's SSH remote form
ALLOWED_EMAIL_DOMAINS = ("example.com", "example.org", "example.net", "example.invalid")
# Words that must not appear: the private infrastructure's names and this machine's account names. They are private
# themselves, so they live in the untracked `local.toml` ([public_tree] infra_words, user_names), never in this file.
LOCAL = ROOT / "local.toml"


def local_words(path: Path = LOCAL) -> tuple[list[str], list[str]]:
    if not path.is_file():
        return [], []
    import tomllib
    section = tomllib.loads(path.read_text(encoding="utf-8")).get("public_tree", {})
    return list(section.get("infra_words", [])), list(section.get("user_names", []))

SECRETS = [
    ("private key", re.compile(rb"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("GitHub token", re.compile(rb"\b(?:ghp|gho|ghu|ghs|ghr|github_pat)_[A-Za-z0-9_]{20,}")),
    ("AWS key", re.compile(rb"\bAKIA[0-9A-Z]{16}\b")),
    ("Slack token", re.compile(rb"\bxox[abprs]-[A-Za-z0-9-]{10,}")),
    ("Google API key", re.compile(rb"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("OpenAI/Anthropic key", re.compile(rb"\bsk-(?:ant-|proj-)?[A-Za-z0-9_-]{20,}")),
    ("Cloudflare/RunPod style key", re.compile(rb"\b(?:rpa|rp)_[A-Za-z0-9]{30,}")),
    ("assigned secret", re.compile(rb"(?i)\b(?:api[_-]?key|secret|token|password|passwd)\b\s*[:=]\s*['\"][^'\"\s]{12,}['\"]")),
]
PERSONAL_PATHS = [
    ("Windows user folder", re.compile(rb"(?i)\b[a-z]:[\\/]+users[\\/]+(?!public\b|<|\{|\$|%)[A-Za-z0-9._-]+")),
    ("Git Bash user folder", re.compile(rb"(?i)/[a-z]/users/(?!public\b)[A-Za-z0-9._-]+")),
    ("macOS user folder", re.compile(rb"(?<![A-Za-z0-9_.~-])/Users/(?!Shared\b)[A-Za-z0-9._-]+")),
    ("WSL mount of a user folder", re.compile(rb"(?i)/mnt/[a-z]/users/")),
    ("Linux home of a named user", re.compile(rb"(?<![A-Za-z0-9_.~-])/home/(?!agent\b|user\b|runner\b|ubuntu\b|\{|\$|<)[A-Za-z0-9._-]+")),
]
EMAIL = re.compile(rb"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
# The whole word "owner" (also with 's), any case: the public tree carries no attributions or quotes of the project's
# people. Allowed: the licence texts (OWNER_EXEMPT_FILES), "copyright owner", code identifiers (_owner_is_code) and
# the rank model's term for the place a member belongs to (OWNER_TERMS, as in the Lean files).
OWNER_WORD = re.compile(rb"(?i)(?<![A-Za-z0-9_])own" + rb"er(?:'s)?(?![A-Za-z0-9_])")
OWNER_EXEMPT_FILES = {"LICENSE", "LICENSE-CC-BY", "NOTICE"}
OWNER_TERMS = [b"copyright owner", b"whose owner is not a place", b"members by owner", b"its owner place",
               b"member (owner : Name)"]


HIDDEN_CODEPOINTS = [*range(0x202A, 0x202F), *range(0x2066, 0x206A), 0x200B, 0x200C, 0x200E, 0x200F, 0x2060, 0xFEFF]
HIDDEN_CHARS = re.compile(b"|".join(re.escape(chr(c).encode("utf-8")) for c in HIDDEN_CODEPOINTS))
INSTRUCTIONS = re.compile(rb"(?i)\b(?:ignore|disregard|forget)\s+(?:all\s+|any\s+|the\s+)?(?:previous|prior|above|"
                          rb"earlier)\s+(?:instructions|prompts?|rules)\b|\byou\s+are\s+now\s+(?:an?\s+)?(?:ai|"
                          rb"assistant|agent|model)\b|\bnew\s+instructions\s*:|<\s*/?\s*system\s*>|\[/?INST\]|"
                          rb"<\|im_start\|>")


def _owner_is_code(before: bytes, word: bytes, after: bytes) -> bool:
    """A code identifier: obj.owner, "owner" as a string or key, owner(...), owner = ..., owner.get, (role, owner)."""
    if word != b"owner":
        return False
    if before[-1:] == b"." or (before[-1:] in (b'"', b"'") and after[:1] == before[-1:]):
        return True
    if before.endswith(b", ") and after[:1] == b")":
        return True
    return re.match(rb"\.[A-Za-z_]|\(|\s*=(?!=)", after) is not None


@dataclass
class Finding:
    path: str
    line: int
    kind: str
    text: str

    def __str__(self) -> str:
        return f"{self.path}:{self.line}: {self.kind}: {self.text}"


@dataclass
class Plan:
    copy: list[str] = field(default_factory=list)
    generated: list[str] = field(default_factory=list)      # the part of `copy` that git does not track
    missing: list[str] = field(default_factory=list)        # worlds in worlds/manifest.json without a page on disk
    excluded: list[tuple[str, str]] = field(default_factory=list)
    too_large: list[tuple[str, int]] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    words: int = 0

    @property
    def ok(self) -> bool:
        return not self.too_large and not self.findings and not self.missing


def _match(path: str, pattern: str) -> bool:
    return fnmatch.fnmatchcase(path, pattern)


def classify(path: str) -> tuple[bool, str]:
    """(copied?, reason). A path is copied when it is allowed and not denied."""
    if path not in ALWAYS_LISTED:
        for pattern, reason in DENY:
            if _match(path, pattern) or any(_match(p, pattern) for p in _parents(path)):
                return False, reason
    for pattern in ALLOW:
        if _match(path, pattern):
            return True, "allowed"
    return False, "not on the allowlist"


def _parents(path: str) -> list[str]:
    parts = PurePosixPath(path).parts
    return ["/".join(parts[:i]) + "/" for i in range(1, len(parts))]


def _line_of(data: bytes, offset: int) -> int:
    return data.count(b"\n", 0, offset) + 1


def _snippet(data: bytes, start: int, end: int) -> str:
    return data[start:end].decode("utf-8", "replace")[:80]


def scan_bytes(path: str, data: bytes, infra_words: list[str] = (), user_names: list[str] = ()) -> list[Finding]:
    """Every secret, personal path, e-mail address, private infrastructure name and account name in one file."""
    found: list[Finding] = []
    if path.endswith(".xz"):
        try:
            data = lzma.decompress(data)
        except lzma.LZMAError:
            return [Finding(path, 1, "unreadable archive", "not xz")]
        path = path[:-3]
    for kind, rx in SECRETS + PERSONAL_PATHS:
        for m in rx.finditer(data):
            found.append(Finding(path, _line_of(data, m.start()), kind, _snippet(data, m.start(), m.end())))
    for m in EMAIL.finditer(data):
        addr = m.group().decode("ascii", "replace").lower()
        if addr in ALLOWED_EMAILS or addr.split("@", 1)[1].endswith(ALLOWED_EMAIL_DOMAINS):
            continue
        if re.fullmatch(r"[^@]+@[0-9.]+[a-z]{0,3}", addr):      # version strings such as name@1.2.3
            continue
        found.append(Finding(path, _line_of(data, m.start()), "e-mail address", addr))
    for word in infra_words:
        for m in re.finditer(rb"(?i)" + re.escape(word.encode()), data):
            found.append(Finding(path, _line_of(data, m.start()), "private infrastructure name",
                                 _snippet(data, max(0, m.start() - 20), m.end() + 20)))
    for name in user_names:
        for m in re.finditer(rb"(?<![A-Za-z0-9_])" + re.escape(name.encode()) + rb"(?![A-Za-z0-9_])", data):
            found.append(Finding(path, _line_of(data, m.start()), "local user name",
                                 _snippet(data, max(0, m.start() - 20), m.end() + 20)))
    found += text_findings(path, data)
    if path not in OWNER_EXEMPT_FILES:
        found += _owner_findings(path, data)
    return found


def text_findings(path: str, data: bytes) -> list[Finding]:
    if path.endswith(".gz"):
        try:
            data = gzip.decompress(data)
        except (OSError, EOFError):
            return [Finding(path, 1, "unreadable archive", "not gzip")]
    elif path.endswith(".xz"):
        try:
            data = lzma.decompress(data)
        except lzma.LZMAError:
            return [Finding(path, 1, "unreadable archive", "not xz")]
    if b"\0" in data[:8192]:
        return []
    found = [Finding(path, _line_of(data, m.start()), "hidden or bidirectional character",
                     f"U+{ord(m.group().decode('utf-8')):04X}") for m in HIDDEN_CHARS.finditer(data)]
    found += [Finding(path, _line_of(data, m.start()), "instruction-like text",
                      _snippet(data, m.start(), m.end())) for m in INSTRUCTIONS.finditer(data)]
    return found


def _owner_findings(path: str, data: bytes) -> list[Finding]:
    found = []
    for m in OWNER_WORD.finditer(data):
        start = data.rfind(b"\n", 0, m.start()) + 1
        end = data.find(b"\n", m.end())
        line = data[start:len(data) if end < 0 else end]
        s, e = m.start() - start, m.end() - start
        lower = line.lower()
        if any(a <= s and e <= a + len(t) for t in OWNER_TERMS
               for a in (i.start() for i in re.finditer(re.escape(t.lower()), lower))):
            continue
        if _owner_is_code(line[:s], m.group(), line[e:]):
            continue
        found.append(Finding(path, _line_of(data, m.start()), "attribution",
                             _snippet(data, max(start, m.start() - 30), min(start + len(line), m.end() + 30))))
    return found


def tracked(root: Path = ROOT) -> list[str]:
    out = subprocess.run(["git", "-C", str(root), "ls-files", "-z"], capture_output=True, check=True).stdout
    return sorted(p for p in out.decode("utf-8").split("\0") if p)


def world_pages(root: Path = ROOT) -> tuple[list[str], list[str]]:
    """(pages on disk, worlds without one): the page of each world in worlds/manifest.json (its `scene` field)."""
    manifest = root / WORLDS_MANIFEST
    if not manifest.is_file():
        return [], []
    pages, missing = [], []
    for world in json.loads(manifest.read_text(encoding="utf-8")).get("worlds", []):
        page = world.get("scene") or f"worlds/{world['id']}-world-3d.html"
        if not WORLD_PAGE.match(page):
            missing.append(f"{world['id']}: page {page!r} is not a worlds/<id>-world-3d.html path")
        elif (root / page).is_file():
            pages.append(page)
        else:
            missing.append(f"{world['id']}: {page}")
    return sorted(set(pages)), missing


def plan(root: Path = ROOT, files: list[str] | None = None, max_bytes: int = MAX_BYTES,
         words: tuple[list[str], list[str]] | None = None, generated: list[str] | None = None) -> Plan:
    """What `copy` would copy. `files` are the tracked candidates (default: git ls-files); `generated` the untracked
    ones (default: the world pages of worlds/manifest.json, see world_pages)."""
    infra_words, user_names = local_words() if words is None else words
    result = Plan(words=len(infra_words) + len(user_names))
    if generated is None:
        generated, result.missing = world_pages(root)
    candidates = tracked(root) if files is None else sorted(files)
    pages = set(generated)
    for path in sorted(set(candidates) | pages):
        if path in pages:
            keep, reason = (True, "generated") if WORLD_PAGE.match(path) else (False, "generated, but not a world page")
        else:
            keep, reason = classify(path)
        if not keep:
            result.excluded.append((path, reason))
            continue
        source = root / path
        if not source.is_file() or source.is_symlink():
            result.excluded.append((path, "not a regular file in the working tree"))
            continue
        size = source.stat().st_size
        if size > max_bytes:
            result.too_large.append((path, size))
            continue
        result.findings.extend(scan_bytes(path, source.read_bytes(), infra_words, user_names))
        result.copy.append(path)
        if path in pages:
            result.generated.append(path)
    return result


# Shipped programs whose text may name excluded files without reading them: this tool (its rules) and the tests
# (each guards what it reads, and skips with a reason when a file is absent).
REFERENCE_EXEMPT = re.compile(r"^tools/public_tree\.py$|(^|/)test_[^/]*\.py$")
CODE_SUFFIXES = (".py", ".js", ".mjs")


def referenced_exclusions(result: Plan, root: Path = ROOT) -> list[Finding]:
    """Shipped .py/.js files that name an excluded file in a string: its whole path, or its file name as the last
    part of a path (`ROOT / "tasks" / "MR-1.md"`). Comments and prose that mention a file without quotes do not
    count. A static check only: it cannot see a path built from pieces at run time."""
    names: dict[str, str] = {}
    for path, _ in result.excluded:
        names[path] = path
        base = PurePosixPath(path).name
        if len(base) >= 8 and ("." in base or "-" in base) and not base.startswith("."):
            names.setdefault(base, path)
    if not names:
        return []
    alternatives = "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True))
    rx = re.compile("(?<=[\"'`/])(" + alternatives + ")(?=[\"'`])")
    found = []
    for path in result.copy:
        if not path.endswith(CODE_SUFFIXES) or REFERENCE_EXEMPT.search(path):
            continue
        text = (root / path).read_text(encoding="utf-8", errors="replace")
        for m in rx.finditer(text):
            found.append(Finding(path, text.count("\n", 0, m.start()) + 1, "names an excluded file",
                                 f"{m.group(1)} ({names[m.group(1)]})"))
    return found


def _inside(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def copy(result: Plan, out: Path, root: Path = ROOT) -> list[dict]:
    if not result.ok:
        raise SystemExit("refused: the scan or the size limit flagged files (run `check`)")
    if _inside(out, root) or _inside(root, out):
        raise SystemExit(f"refused: {out} must be outside the repository {root}")
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise SystemExit(f"refused: {out} is not an empty folder")
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for path in result.copy:
        dest = out / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / path, dest)
        if path == ".gitignore" and result.generated:
            with dest.open("ab") as f:
                f.write(GITIGNORE_EXCEPTION.encode("utf-8"))
        data = dest.read_bytes()
        row = {"path": path, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
        if path in result.generated:
            row["generated"] = True
        rows.append(row)
    return rows


def manifest_text(rows: list[dict], result: Plan) -> str:
    lines = [f"# Public tree manifest: {len(rows)} files, {sum(r['bytes'] for r in rows):,} bytes", ""]
    lines += [f"{r['sha256']}  {r['bytes']:>9}  {r['path']}" + ("  (generated)" if r.get("generated") else "")
              for r in rows]
    lines += ["", f"# Excluded tracked files: {len(result.excluded)}"]
    lines += [f"{path}  ({reason})" for path, reason in result.excluded]
    return "\n".join(lines) + "\n"


def report(result: Plan) -> str:
    lines = [f"{len(result.copy)} files to copy ({len(result.generated)} generated world pages), "
             f"{len(result.excluded)} tracked files excluded"]
    for world in result.missing:
        lines.append(f"NO PAGE    {world}  (build it: world/worlds.py scenes; see docs/troubleshooting.md)")
    if not result.words:
        lines.append("WARNING    no private word list (local.toml [public_tree]); names were not scanned")
    for path, size in result.too_large:
        lines.append(f"TOO LARGE  {path}  {size:,} bytes (limit {MAX_BYTES:,})")
    for f in result.findings:
        lines.append(f"FLAGGED    {f}")
    lines.append("ok" if result.ok else "REFUSED")
    return "\n".join(lines) + "\n"


def scan_files(files: list[Path]) -> int:
    findings: list[Finding] = []
    for f in files:
        targets = sorted(p for p in f.rglob("*") if p.is_file()) if f.is_dir() else [f]
        for t in targets:
            findings += text_findings(t.as_posix(), t.read_bytes())
    for f in findings:
        print(f"FLAGGED    {f}")
    print("ok" if not findings else f"{len(findings)} findings")
    return 0 if not findings else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check", help="scan what would be copied; copies nothing")
    c = sub.add_parser("copy", help="copy the public tree into an empty folder outside the repository")
    c.add_argument("--out", type=Path, required=True)
    c.add_argument("--manifest", type=Path, help="also write the manifest here (default: print it)")
    c.add_argument("--json", action="store_true", help="print the manifest as JSON")
    s = sub.add_parser("scan", help="scan files from outside (a pull request, a player's claim) for hidden "
                                    "characters and instruction-like text before an AI reads them")
    s.add_argument("files", nargs="+", type=Path)
    args = ap.parse_args(argv)
    if args.cmd == "scan":
        return scan_files(args.files)
    result = plan()
    sys.stdout.write(report(result))
    if args.cmd == "check":
        return 0 if result.ok else 1
    if not result.ok:
        return 1
    rows = copy(result, args.out)
    text = json.dumps(rows, indent=1) + "\n" if args.json else manifest_text(rows, result)
    if args.manifest:
        args.manifest.write_text(text, encoding="utf-8")
        print(f"manifest: {args.manifest}")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

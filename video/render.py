"""Render a mathrpg-scene/1 JSON file and record its provenance."""

import argparse
from contextlib import contextmanager
from fractions import Fraction
from hashlib import sha256
from importlib.util import find_spec, module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory

MANIM = Path("/opt/manim")
PYTHON = MANIM / "bin/python"
SCENE = Path(__file__).resolve().with_name("scene.py")
SCHEMA = spec_from_file_location("world_scenes", SCENE.parent.parent / "world" / "scenes.py")
world_scenes = module_from_spec(SCHEMA)
SCHEMA.loader.exec_module(world_scenes)
BANNER = "picture, not proof"
QUALITY = {"low": "-ql", "gallery": "-qm"}
RSS_LIMIT_KIB = 3_000_000_000 // 1024
FIELDS = {
    "title": ("text", "subtitle"),
    "statement": ("text", "label"),
    "caption": ("text",),
    "axes": ("x", "y"),
    "plot": ("samples",),
    "band": ("axis", "center", "half", "label"),
    "window": ("axis", "center", "half", "label"),
    "point": ("x", "y", "label"),
    "verdict": ("holds", "text"),
    "certificate": ("name",),
    "cone": ("nodes", "edges", "path"),
}


def argument_parts(tex, term):
    start = tex.find(term)
    if start < 0 or tex.find(term, start + 1) >= 0:
        raise ValueError("the transform term must occur exactly once")
    end = start + len(term)
    before, after = tex[:start], tex[end:]
    for part in (before, term, after):
        if part.strip():
            world_scenes.validate_tex(part)
    # An isolated fragment must not cut a control word in half.
    for match in world_scenes.TEX_TOKEN.finditer(tex):
        if match.start() < start < match.end() or match.start() < end < match.end():
            raise ValueError("the transform term must be a complete TeX fragment")
    return before, term, after


def validate_argument(steps):
    if not 1 <= len(steps) <= 20:
        raise ValueError("an argument needs 1 to 20 steps")
    previous = None
    for index, step in enumerate(steps, 1):
        try:
            if not isinstance(step, dict) or set(step) != {"tex", "caption", "transform"}:
                raise ValueError("expected tex, caption and transform")
            tex, caption, transform = step["tex"], step["caption"], step["transform"]
            world_scenes.validate_tex(tex)
            if not isinstance(caption, str) or len(caption) > 240 or any(not c.isprintable() for c in caption):
                raise ValueError("caption must be plain text of at most 240 characters")
            if not isinstance(transform, dict):
                raise ValueError("expected a transform object")
            kind = transform.get("kind")
            if kind == "write" and set(transform) == {"kind"}:
                pass
            elif previous is None:
                raise ValueError("the first step must write an expression")
            elif kind == "replace" and set(transform) == {"kind", "from", "to"}:
                old, new = transform["from"], transform["to"]
                world_scenes.validate_tex(old)
                world_scenes.validate_tex(new)
                before, _, after = argument_parts(previous, old)
                if tex != before + new + after:
                    raise ValueError("tex must match the preceding expression after replacement")
                argument_parts(tex, new)
            elif kind == "highlight" and set(transform) == {"kind", "term"}:
                term = transform["term"]
                world_scenes.validate_tex(term)
                if tex != previous:
                    raise ValueError("highlight must keep the preceding expression")
                argument_parts(tex, term)
            elif kind == "pause" and set(transform) == {"kind"}:
                if tex != previous:
                    raise ValueError("pause must keep the preceding expression")
            else:
                raise ValueError("expected write, replace (from, to), highlight (term) or pause")
        except ValueError as error:
            raise ValueError(f"argument step {index}: {error}") from error
        previous = tex


def read_spec(raw):
    spec = json.loads(raw)
    if not isinstance(spec, dict) or spec.get("spec") != "mathrpg-scene/1":
        raise ValueError("expected mathrpg-scene/1")
    if spec.get("banner") != BANNER:
        raise ValueError(f"expected banner {BANNER!r}")
    scene_id = spec.get("id")
    if (not isinstance(scene_id, str) or scene_id in ("", ".", "..")
            or any(char in "/\\\x00" for char in scene_id)):
        raise ValueError("expected a file-safe scene id")
    seed = spec.get("seed")
    if not isinstance(seed, str) or not re.fullmatch(r"[0-9a-fA-F]{16}", seed):
        raise ValueError("expected a 16-digit hex seed")
    if spec.get("layer") not in ("V0", "V1") or not isinstance(spec.get("title"), str):
        raise ValueError("expected a V0 or V1 layer and a title")
    sources = spec.get("sources")
    if not isinstance(sources, list) or any(
        not isinstance(source, dict)
        or not isinstance(source.get("path"), str)
        or not isinstance(source.get("sha256"), str)
        or not re.fullmatch(r"[a-fA-F0-9]{64}", source["sha256"])
        for source in sources
    ):
        raise ValueError("expected sources with paths and SHA-256 hashes")
    steps = spec.get("steps")
    if not isinstance(steps, list):
        raise ValueError("expected a list of steps")
    if "kind" in spec:
        if spec["kind"] != "argument":
            raise ValueError("unknown scene kind")
        if not world_scenes.ID_RE.fullmatch(scene_id):
            raise ValueError("argument id must use letters, digits, underscores, dots or hyphens")
        if not spec["title"].strip() or len(spec["title"]) > 160 or any(not c.isprintable() for c in spec["title"]):
            raise ValueError("argument title must be plain text of at most 160 characters")
        validate_argument(steps)
        return spec
    previous = Fraction(0)
    has_axes = False
    for index, step in enumerate(steps):
        if not isinstance(step, dict):
            raise ValueError(f"step {index}: expected an object")
        op = step.get("op")
        if not isinstance(op, str) or op not in FIELDS:
            raise ValueError(f"step {index}: unknown op {op!r}")
        for field in ("at", *FIELDS[op]):
            if field not in step:
                raise ValueError(f"step {index} ({op}): missing {field!r}")
        if "tex" in step:
            if op not in world_scenes.TEX_OPS:
                raise ValueError(f"step {index} ({op}): tex is only allowed on captions and verdicts")
            world_scenes.validate_tex(step["tex"])
        if not isinstance(step["at"], str):
            raise ValueError(f"step {index}: at must be a rational string")
        at = Fraction(step["at"])
        if at < previous:
            raise ValueError(f"step {index}: at must be nonnegative and sorted")
        if op in ("plot", "band", "window", "point") and not has_axes:
            raise ValueError(f"step {index} ({op}): requires an earlier axes step")
        if op in ("axes", "cone", "certificate", "title"):
            has_axes = op == "axes"
        previous = at
    return spec


@contextmanager
def render_slot():
    import fcntl

    # Use the shared script inode so different output directories share the lock.
    with Path(__file__).resolve().open("rb") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("another render is running in this checkout") from None
        yield


def process_tree_rss(pid):
    """Sample the live RSS of timeout, Manim and any worker children in KiB."""
    proc = Path("/proc") / str(pid)
    try:
        status = (proc / "status").read_text().splitlines()
        children = (proc / "task" / str(pid) / "children").read_text()
    except (FileNotFoundError, ProcessLookupError):
        return 0
    rss = next((int(line.split()[1]) for line in status if line.startswith("VmRSS:")), 0)
    return rss + sum(process_tree_rss(int(child)) for child in children.split())


def render_movie(work, quality):
    command = [
        "timeout", "--kill-after=1s", "10m", "/usr/bin/time", "-v", "-o", "timing.txt",
        str(PYTHON), "-IB", "-m", "manim", "render", QUALITY[quality],
        "--renderer", "cairo", "--format", "mp4", "--media_dir", "media",
        "--disable_caching", "--silent", "--progress_bar", "none", "-v", "ERROR",
        "-o", "scene", str(SCENE), "SpecScene",
    ]
    env = dict(os.environ, LC_ALL="C.UTF-8", XDG_CACHE_HOME=str(work / "cache"),
               shell_escape="f", openin_any="p", openout_any="p")
    with subprocess.Popen(command, cwd=work, env=env, start_new_session=True) as worker:
        try:
            while True:
                rss = process_tree_rss(worker.pid)
                if rss > RSS_LIMIT_KIB:
                    raise RuntimeError(f"render exceeded 3 GB RSS ({rss} KiB sampled)")
                try:
                    code = worker.wait(timeout=0.1)
                    break
                except subprocess.TimeoutExpired:
                    continue
        finally:
            if worker.poll() is None:
                os.killpg(worker.pid, signal.SIGKILL)
    if code in (124, 137, -signal.SIGKILL):
        raise RuntimeError("render exceeded the 10-minute timeout")
    if code:
        raise RuntimeError(f"Manim exited with status {code}")
    movies = list((work / "media" / "videos").glob("**/scene.mp4"))
    if len(movies) != 1:
        raise RuntimeError("Manim did not produce exactly one movie")
    probe = subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames",
        "-show_entries", "stream=nb_read_frames,duration", "-of", "json", str(movies[0]),
    ], text=True, timeout=60)
    stream = json.loads(probe)["streams"][0]
    frames = int(stream["nb_read_frames"])
    duration = float(stream["duration"])
    if frames <= 0 or duration <= 0:
        raise RuntimeError("Manim produced an empty movie")
    print((work / "timing.txt").read_text(), file=sys.stderr, end="")
    return movies[0], frames, duration


def render(spec_path, out_dir, quality="low"):
    """Return the paths of the MP4 and its provenance manifest."""
    if quality not in QUALITY:
        raise ValueError(f"unknown quality {quality!r}")
    raw = Path(spec_path).read_bytes()
    spec = read_spec(raw)
    manim_version = (MANIM / "VERSION").read_text().strip()
    ffmpeg_version = subprocess.check_output(
        ["ffmpeg", "-version"], text=True, timeout=10
    ).splitlines()[0].split()[2]
    out_dir = Path(out_dir).resolve()
    with render_slot():
        out_dir.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix=".manim-", dir=out_dir) as directory:
            work = Path(directory)
            (work / "spec.json").write_bytes(raw)
            movie, frames, duration = render_movie(work, quality)
            manifest = {
                "spec_sha256": sha256(raw).hexdigest(),
                "sources": spec["sources"],
                "manim_version": manim_version,
                "ffmpeg_version": ffmpeg_version,
                "quality": quality,
                "frame_count": frames,
                "duration": duration,
            }
            if any("tex" in step for step in spec["steps"]):
                manifest["tex_live_version"] = subprocess.check_output(
                    ["pdflatex", "--version"], text=True, timeout=10
                ).splitlines()[0]
            staged_manifest = work / "manifest.json"
            staged_manifest.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
            video_path = out_dir / (spec["id"] + ".mp4")
            manifest_path = out_dir / (spec["id"] + ".manifest.json")
            movie.replace(video_path)
            staged_manifest.replace(manifest_path)
    return video_path, manifest_path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path)
    parser.add_argument("--out", type=Path, default=Path("video/output"))
    parser.add_argument("--quality", choices=QUALITY, default="low")
    args = parser.parse_args()
    try:
        if find_spec("manim") is None:
            if Path(sys.prefix) == MANIM:
                raise RuntimeError(f"Manim unavailable in {MANIM}")
            os.execv(PYTHON, [str(PYTHON), "-IB", str(Path(__file__).resolve()), *sys.argv[1:]])
        video_path, manifest_path = render(args.spec, args.out, args.quality)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        parser.exit(1, f"render: {error}\n")
    print(f"Wrote {video_path} and {manifest_path}")


if __name__ == "__main__":
    main()

"""copy the check provider and its quest data into the reference sandbox, a WSL distribution (from Windows).

    py -3 -I server/deploy.py [--flt-src ..\\..\\vendor\\FLT] [--setup]

It packs server/*.py, world/*.py and the data folder:
- the training world from server/fixtures/training;
- the FLT cards (topology/flt-quests.json) with the FLT sources at the pin, taken from the checkout by `git archive`.

The pack is sent over stdin to `wsl -u root`, and unpacked into /opt/mathrpg-play (root-owned, read-only for the user
`agent`, who runs the server). With --setup it also runs server/setup-check-sandbox.sh.

Start the provider afterwards (save.py serves checks, saving, notes and videos; play.py serves checks only):
    wsl -d <distro> -u agent -- python3 -I -B /opt/mathrpg-play/server/save.py --data /opt/mathrpg-play/data --play-data /home/agent/.mathrpg-play/play-data
"""
from __future__ import annotations

import argparse
import io
import json
import shlex
import subprocess
import sys
import tarfile
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

def local_sandbox(key: str, default: str, path: Path = ROOT / "local.toml") -> str:
    """A value of this machine's reference sandbox from the untracked local.toml ([sandbox]), else the public default."""
    try:
        return str(tomllib.loads(path.read_text(encoding="utf-8")).get("sandbox", {}).get(key, default))
    except (OSError, tomllib.TOMLDecodeError):
        return default


DISTRO = local_sandbox("distro", "mathrpg-sandbox")        # the WSL distribution
HOOK_ROOT = local_sandbox("hook_root", "/usr/local/lib/boot-hooks")   # its boot-hook runner (setup-check-sandbox.sh)
DEST = "/opt/mathrpg-play"


def add_bytes(tar: tarfile.TarFile, name: str, data: bytes, mode: int = 0o644) -> None:
    info = tarfile.TarInfo(name)
    info.size, info.mode = len(data), mode
    tar.addfile(info, io.BytesIO(data))


def pack(flt_src: Path | None) -> bytes:
    buf = io.BytesIO()
    worlds = {"training": {"environment": "mathlib", "source": "sources/training",
                           "names": ["MathRPG.Training.add_comm'", "MathRPG.Training.le_two_mul",
                                     "MathRPG.Training.sq_nonneg'", "MathRPG.Training.mean_between"]}}
    with tarfile.open(fileobj=buf, mode="w") as tar:
        for folder in ("server", "world", "video"):      # video: media jobs import video.render
            for f in sorted((ROOT / folder).glob("*.py")):
                add_bytes(tar, f"{folder}/{f.name}", f.read_bytes())
        for f in sorted((ROOT / "server" / "fixtures" / "training").rglob("*.lean")):
            rel = f.relative_to(ROOT / "server" / "fixtures" / "training").as_posix()
            add_bytes(tar, f"data/sources/training/{rel}", f.read_bytes().replace(b"\r\n", b"\n"))
        if flt_src is not None:
            cards = json.loads((ROOT / "topology" / "flt-quests.json").read_text(encoding="utf-8"))
            pin = cards["pin"]["commit"]
            head = subprocess.run(["git", "-C", str(flt_src), "rev-parse", "HEAD"], capture_output=True, text=True,
                                  check=True).stdout.strip()
            if not head.startswith(pin):
                sys.exit(f"{flt_src} is at {head[:12]}, the cards are for {pin}")
            archive = subprocess.run(["git", "-C", str(flt_src), "archive", "--format=tar", "HEAD"],
                                     capture_output=True, check=True).stdout
            with tarfile.open(fileobj=io.BytesIO(archive)) as src:
                for m in src.getmembers():
                    if m.isfile() and m.name.endswith(".lean"):
                        add_bytes(tar, f"data/sources/flt/{m.name}", src.extractfile(m).read())
            add_bytes(tar, "data/cards/flt-quests.json", (ROOT / "topology" / "flt-quests.json").read_bytes())
            worlds["flt"] = {"environment": "flt", "source": "sources/flt", "cards": "cards/flt-quests.json"}
        add_bytes(tar, "data/worlds.json", (json.dumps(worlds, indent=1, sort_keys=True) + "\n").encode())
        for f in ("setup-check-sandbox.sh", "install-env.sh"):
            add_bytes(tar, f"server/{f}", (ROOT / "server" / f).read_bytes().replace(b"\r\n", b"\n"), 0o755)
    return buf.getvalue()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--flt-src", type=Path, default=ROOT.parent.parent / "vendor" / "FLT")
    ap.add_argument("--no-flt", action="store_true", help="deploy the training world only")
    ap.add_argument("--setup", action="store_true", help="also run setup-check-sandbox.sh as root")
    args = ap.parse_args(argv)
    data = pack(None if args.no_flt else args.flt_src)
    script = (f"set -e; rm -rf {DEST}.new; mkdir -p {DEST}.new; tar -x -C {DEST}.new; "
              f"chown -R root:root {DEST}.new; chmod -R a+rX,go-w {DEST}.new; "
              f"rm -rf {DEST}; mv {DEST}.new {DEST}; ")
    if args.setup:
        script += f"HOOK_ROOT={shlex.quote(HOOK_ROOT)} sh {DEST}/server/setup-check-sandbox.sh; "
    script += f"echo deployed: $(find {DEST} -type f | wc -l) files"
    p = subprocess.run(["wsl", "-d", DISTRO, "-u", "root", "--exec", "sh", "-c", script], input=data)
    print(f"{len(data)} bytes sent")
    return p.returncode


if __name__ == "__main__":
    sys.exit(main())

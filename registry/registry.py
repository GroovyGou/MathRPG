"""The reference registry for mathrpg-registry/1 (docs/specs/registry-1.md): one process, one append-only file.

    python3 -B registry/registry.py keygen KEYFILE
    python3 -B registry/registry.py init --log REG.jsonl --key KEYFILE --name NAME [--committee KEY ...] [--quorum N]
    python3 -B registry/registry.py serve --log REG.jsonl --key KEYFILE [--host 127.0.0.1] [--port 8765]
    python3 -B registry/registry.py verify REG.jsonl [--closures DIR]
    python3 -B registry/registry.py state REG.jsonl QUEST [--now YYYY-MM-DDTHH:MM:SSZ]
    python3 -B registry/registry.py sign KEYFILE RECORD.json          (adds your signature, in place)
    python3 -B registry/registry.py post URL RECORD.json

Standard library only. No database: the registry file is the state, rebuilt in memory at start. The server keeps no
personal data: records carry public keys and at most a chosen display name; client addresses are used only for the
in-memory rate limit and are never written or logged.
"""
import argparse
import json
import os
import sys
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import core  # noqa: E402

API = "/registry-1"


# ---------------------------------------------------------------- keys

def new_seed():
    return os.urandom(32)


def write_key(path, seed):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(seed.hex() + "\n")


def read_key(path):
    text = Path(path).read_text().strip()
    if len(text) != 64:
        raise ValueError(f"{path}: a key file holds 64 hex digits")
    return bytes.fromhex(text)


# ---------------------------------------------------------------- rate limits

class Buckets:
    """Token buckets by name, in memory only: `capacity` tokens, refilled at `per_second`."""

    def __init__(self, capacity, per_second, clock=time.monotonic):
        self.capacity, self.per_second, self.clock = capacity, per_second, clock
        self.state = {}
        self.lock = threading.Lock()

    def take(self, name):
        with self.lock:
            now = self.clock()
            tokens, last = self.state.get(name, (self.capacity, now))
            tokens = min(self.capacity, tokens + (now - last) * self.per_second)
            if tokens < 1:
                self.state[name] = (tokens, now)
                return False
            self.state[name] = (tokens - 1, now)
            if len(self.state) > 100_000:  # forget idle names so memory stays bounded
                self.state = {k: v for k, v in self.state.items() if now - v[1] < 3600}
            return True


# ---------------------------------------------------------------- the registry service

class Service:
    def __init__(self, log_path, seed, clock=time.time, per_address=(120, 2.0), per_key=(20, 20 / 3600)):
        self.path = Path(log_path)
        self.seed = seed
        self.clock = clock
        self.lock = threading.Lock()
        self.reg, problems = core.verify_text(self.path.read_text(encoding="utf-8"))
        if problems:
            raise ValueError(f"{log_path} does not verify: {problems[:3]}")
        if self.reg.key != core.key_of(seed):
            raise ValueError("the key file does not hold this registry's key")
        self.addresses = Buckets(*per_address)
        self.keys = Buckets(*per_key)

    def max_body(self):
        return self.reg.header["max_record_bytes"] * 2

    def append(self, rec):
        """Witness `rec`: returns (status, body)."""
        if isinstance(rec, dict) and core.is_key(rec.get("by")) and not self.keys.take(rec["by"]):
            return 429, {"error": "rate limit for this key"}
        with self.lock:
            last = self.reg.entries[-1]
            at = core.format_time(max(int(self.clock()), core.parse_time(last["at"])))
            entry = core.make_entry(last, rec, at, self.seed)
            problems = self.reg.add(entry)
            if problems:
                return 400, {"error": "record refused", "problems": problems}
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(core.canonical(entry).decode("utf-8") + "\n")
                f.flush()
                os.fsync(f.fileno())
            return 201, entry

    def info(self):
        return {"format": core.FORMAT, "key": self.reg.key, "header": self.reg.entries[0],
                "count": len(self.reg.entries), "head": self.reg.entries[-1]["hash"]}

    def lines(self, start, limit):
        part = self.reg.entries[start:start + limit]
        return "".join(core.canonical(e).decode("utf-8") + "\n" for e in part)


class Handler(BaseHTTPRequestHandler):
    service = None  # set by make_server
    server_version = "mathrpg-registry/1"

    def log_message(self, fmt, *args):  # no access log: it would hold client addresses
        pass

    def _send(self, status, body, ctype="application/json"):
        data = body.encode("utf-8") if isinstance(body, str) else core.canonical(body)
        self.send_response(status)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(data)

    def _limited(self):
        if not self.service.addresses.take(self.client_address[0]):
            self._send(429, {"error": "rate limit for this address"})
            return True
        return False

    def do_GET(self):
        if self._limited():
            return
        url = urllib.parse.urlsplit(self.path)
        q = dict(urllib.parse.parse_qsl(url.query))
        svc = self.service
        try:
            if url.path == API + "/info":
                return self._send(200, svc.info())
            if url.path == API + "/entries":
                start, limit = int(q.get("from", 0)), min(int(q.get("limit", 1000)), 1000)
                return self._send(200, svc.lines(max(start, 0), max(limit, 0)), "application/x-ndjson")
            if url.path == API + "/quest" and "id" in q:
                if q.get("now") and not core.TIME_RE.match(q["now"]):
                    return self._send(400, {"error": "now: YYYY-MM-DDTHH:MM:SSZ"})
                with svc.lock:
                    return self._send(200, svc.reg.quest_state(q["id"], q.get("now")))
        except ValueError:
            return self._send(400, {"error": "bad query"})
        self._send(404, {"error": "not found"})

    def do_POST(self):
        if self._limited():
            return
        if urllib.parse.urlsplit(self.path).path != API + "/records":
            return self._send(404, {"error": "not found"})
        try:
            n = int(self.headers.get("Content-Length", ""))
        except ValueError:
            return self._send(411, {"error": "Content-Length required"})
        if n > self.service.max_body():
            return self._send(413, {"error": f"record over {self.service.max_body()} bytes"})
        try:
            rec = json.loads(self.rfile.read(n).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return self._send(400, {"error": "body is not JSON"})
        status, body = self.service.append(rec)
        self._send(status, body)


def make_server(service, host="127.0.0.1", port=8765):
    handler = type("BoundHandler", (Handler,), {"service": service})
    return ThreadingHTTPServer((host, port), handler)


def init_registry(log_path, seed, name, at, committee=(), quorum=1, route_threshold=200_000,
                  max_record_bytes=2048, lapse_days=60):
    rec = {"type": "registry", "by": core.key_of(seed), "name": name, "lapse_days": lapse_days,
           "route_threshold": route_threshold, "max_record_bytes": max_record_bytes,
           "committee": list(committee), "quorum": quorum}
    core.sign_record(rec, seed)
    entry = core.make_entry(None, rec, at, seed)
    problems = core.Registry().add(entry)
    if problems:
        raise ValueError(problems)
    with open(log_path, "x", encoding="utf-8") as f:
        f.write(core.canonical(entry).decode("utf-8") + "\n")
    return entry


# ---------------------------------------------------------------- command line

def load_closures(folder):
    out = {}
    for p in sorted(Path(folder).glob("*.json")):
        names = json.loads(p.read_text(encoding="utf-8"))
        out[core.closure_hash(names)] = names
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("keygen")
    p.add_argument("keyfile")
    p = sub.add_parser("init")
    p.add_argument("--log", required=True)
    p.add_argument("--key", required=True)
    p.add_argument("--name", required=True)
    p.add_argument("--committee", nargs="*", default=[])
    p.add_argument("--quorum", type=int, default=1)
    p.add_argument("--route-threshold", type=int, default=200_000)
    p.add_argument("--max-record-bytes", type=int, default=2048)
    p = sub.add_parser("serve")
    p.add_argument("--log", required=True)
    p.add_argument("--key", required=True)
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8765)
    p = sub.add_parser("verify")
    p.add_argument("log")
    p.add_argument("--closures")
    p = sub.add_parser("state")
    p.add_argument("log")
    p.add_argument("quest")
    p.add_argument("--now")
    p = sub.add_parser("sign")
    p.add_argument("keyfile")
    p.add_argument("record")
    p = sub.add_parser("post")
    p.add_argument("url")
    p.add_argument("record")
    a = ap.parse_args(argv)

    if a.cmd == "keygen":
        seed = new_seed()
        write_key(a.keyfile, seed)
        print(core.key_of(seed))
    elif a.cmd == "init":
        if not Path(a.key).exists():
            write_key(a.key, new_seed())
        entry = init_registry(a.log, read_key(a.key), a.name, core.format_time(int(time.time())), a.committee,
                              a.quorum, a.route_threshold, a.max_record_bytes)
        print(json.dumps({"key": entry["rec"]["by"], "genesis": entry["hash"]}))
    elif a.cmd == "serve":
        svc = Service(a.log, read_key(a.key))
        srv = make_server(svc, a.host, a.port)
        print(f"registry {svc.reg.header['name']!r} key {svc.reg.key} on http://{a.host}:{srv.server_port}{API}",
              flush=True)
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            pass
    elif a.cmd == "verify":
        closures = load_closures(a.closures) if a.closures else None
        reg, problems = core.verify_text(Path(a.log).read_text(encoding="utf-8"), closures)
        report = {"file": a.log, "ok": not problems, "entries": len(reg.entries), "key": reg.key,
                  "head": reg.entries[-1]["hash"] if reg.entries else None,
                  "closures_checked": closures is not None, "problems": problems}
        print(json.dumps(report, indent=1, ensure_ascii=False))
        return 0 if not problems else 1
    elif a.cmd == "state":
        reg, problems = core.verify_text(Path(a.log).read_text(encoding="utf-8"))
        if problems:
            print(json.dumps({"ok": False, "problems": problems}, indent=1))
            return 1
        print(json.dumps(reg.quest_state(a.quest, a.now), indent=1, ensure_ascii=False))
    elif a.cmd == "sign":
        seed = read_key(a.keyfile)
        rec = json.loads(Path(a.record).read_text(encoding="utf-8"))
        rec.setdefault("by", core.key_of(seed))
        core.sign_record(rec, seed)
        Path(a.record).write_text(json.dumps(rec, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print(core.key_of(seed))
    elif a.cmd == "post":
        data = Path(a.record).read_bytes()
        req = urllib.request.Request(a.url.rstrip("/") + API + "/records", data=data,
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req) as r:
                print(r.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            print(exc.read().decode("utf-8"))
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

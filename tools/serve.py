"""A local test server for the MathRPG pages that browsers never serve stale files from.

    py -3 -I tools/serve.py            (http://127.0.0.1:8799/web/play/; stop with Ctrl+C)

`python -m http.server` sends no Cache-Control header, so a browser may reuse an old module (for example camera.js)
next to a new one and the viewer fails to start. This server sends `Cache-Control: no-store` with every file. It
listens on 127.0.0.1 only and serves this repository's folder. Standard library only.

Requests under /api/ are forwarded to the check provider (play-api-1), by default the one in the
reference sandbox (a WSL distribution) at http://127.0.0.1:8801 (start it as server/deploy.py says). Without a running
provider those requests answer 503 `provider_offline`; everything else works.
"""
from __future__ import annotations

import argparse
import functools
import http.server
import json
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parent.parent


LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}
HIDDEN = {"local.toml"}
FORWARD_SECONDS = 60
MAX_FORWARD_BODY = 400_000
SLOW_FORWARD_SECONDS = 900
SLOW_PATHS = {"/api/save", "/api/upstream/patch"}


def forward_seconds(method: str, path: str) -> int:
    return SLOW_FORWARD_SECONDS if method == "POST" and path.split("?", 1)[0] in SLOW_PATHS else FORWARD_SECONDS


def timed_out(error: BaseException) -> bool:
    return isinstance(error, TimeoutError) or isinstance(getattr(error, "reason", None), TimeoutError)


def local_refusal(headers, method: str) -> str | None:
    try:
        host = urlsplit("//" + (headers.get("Host") or "")).hostname
        origin = headers.get("Origin")
        origin_host = urlsplit(origin).hostname if origin is not None else None
    except ValueError:
        return "bad host or origin"
    if host not in LOCAL_HOSTS:
        return "only requests to 127.0.0.1 or localhost are served"
    if origin is not None and origin_host not in LOCAL_HOSTS:
        return "requests from other sites are refused"
    if (headers.get("Sec-Fetch-Site") or "") == "cross-site":
        return "requests from other sites are refused"
    if method == "POST" and (headers.get("Content-Type") or "").split(";")[0].strip().lower() != "application/json":
        return "the body must be sent as application/json"
    return None


def hidden(path: str) -> bool:
    parts = [p for p in unquote(urlsplit(path).path).replace("\\", "/").split("/") if p]
    return any(p.startswith(".") or p in HIDDEN for p in parts)


class NoStoreHandler(http.server.SimpleHTTPRequestHandler):
    provider = "http://127.0.0.1:8801"

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def _refuse(self, status: int, error: str, detail: str) -> None:
        data = json.dumps({"api": "play-api-1", "error": error, "detail": detail}).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _allowed(self, method: str) -> bool:
        reason = local_refusal(self.headers, method)
        if reason is not None:
            self._refuse(403, "forbidden_origin", reason)
            return False
        if hidden(self.path):
            self.send_error(404)
            return False
        return True

    def _forward(self, method: str) -> None:
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = -1
        if n < 0:
            return self._refuse(400, "bad_request", "bad Content-Length")
        if n > MAX_FORWARD_BODY:
            return self._refuse(413, "too_large", "request body too large")
        body = self.rfile.read(n) if n else None
        req = urllib.request.Request(self.provider + self.path, data=body, method=method,
                                     headers={"Content-Type": "application/json"})
        seconds = forward_seconds(method, self.path)
        try:
            with urllib.request.urlopen(req, timeout=seconds) as r:
                status, data = r.status, r.read()
        except urllib.error.HTTPError as e:
            status, data = e.code, e.read()
        except (urllib.error.URLError, OSError) as e:
            if timed_out(e):
                status = 504
                data = json.dumps({"api": "play-api-1", "error": "provider_timeout",
                                   "detail": f"the check provider did not answer within {seconds} s; the work may "
                                             "still finish there, so look in the journal before trying again"}).encode()
            else:
                status = 503
                data = json.dumps({"api": "play-api-1", "error": "provider_offline",
                                   "detail": f"no check provider at {self.provider}"}).encode()
        self._reply(status, data)

    def _reply(self, status: int, data: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if not self._allowed("GET"):
            return None
        if self.path.startswith("/api/"):
            return self._forward("GET")
        return super().do_GET()

    def do_HEAD(self):
        if not self._allowed("HEAD"):
            return None
        return super().do_HEAD()

    def do_POST(self):
        if not self._allowed("POST"):
            return None
        if self.path.startswith("/api/"):
            return self._forward("POST")
        self.send_error(405)

    def do_DELETE(self):
        if not self._allowed("DELETE"):
            return None
        if self.path.startswith("/api/"):
            return self._forward("DELETE")
        self.send_error(405)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--port", type=int, default=8799)
    ap.add_argument("--provider", default=NoStoreHandler.provider, help="the check provider's base URL")
    args = ap.parse_args()
    NoStoreHandler.provider = args.provider.rstrip("/")
    handler = functools.partial(NoStoreHandler, directory=str(ROOT))
    with http.server.ThreadingHTTPServer(("127.0.0.1", args.port), handler) as server:
        base = f"http://127.0.0.1:{server.server_port}"
        print(f"Play MathRPG at {base}/web/play/ (Ctrl+C stops)", flush=True)
        print(f"Legacy viewer: {base}/web/world3d/?scene=reciprocity", flush=True)
        print(f"Legacy relief and encounters: {base}/web/", flush=True)
        print(f"Checks (/api/) go to {NoStoreHandler.provider}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("stopped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

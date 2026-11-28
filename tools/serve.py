"""A local test server for the MathRPG pages that browsers never serve stale files from.

    py -3 -I tools/serve.py            (http://127.0.0.1:8799/web/play/; stop with Ctrl+C)

`python -m http.server` sends no Cache-Control header, so a browser may reuse an old module (for example camera.js)
next to a new one and the viewer fails to start. This server sends `Cache-Control: no-store` with every file. It
listens on 127.0.0.1 only and serves this repository's folder. Standard library only.

Requests under /api/ are forwarded to the check provider (play-api-1, MR-0055), by default the one in the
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

ROOT = Path(__file__).resolve().parent.parent


class NoStoreHandler(http.server.SimpleHTTPRequestHandler):
    provider = "http://127.0.0.1:8801"

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def _forward(self, method: str) -> None:
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n) if n else None
        req = urllib.request.Request(self.provider + self.path, data=body, method=method,
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                status, data = r.status, r.read()
        except urllib.error.HTTPError as e:
            status, data = e.code, e.read()
        except (urllib.error.URLError, OSError):
            status = 503
            data = json.dumps({"api": "play-api-1", "error": "provider_offline",
                               "detail": f"no check provider at {self.provider}"}).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path.startswith("/api/"):
            return self._forward("GET")
        return super().do_GET()

    def do_POST(self):
        if self.path.startswith("/api/"):
            return self._forward("POST")
        self.send_error(405)

    def do_DELETE(self):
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

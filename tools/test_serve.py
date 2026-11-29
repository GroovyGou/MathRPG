from __future__ import annotations

import http.server
import json
import sys
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import serve  # noqa: E402


class Rules(unittest.TestCase):
    def test_hidden_paths(self):
        for path in ("/.git/config", "/local.toml", "/web/../.git/HEAD", "/%2Egit/config", "/a/.env"):
            self.assertTrue(serve.hidden(path), path)
        for path in ("/web/play/index.html", "/topology/atlas-islands.json", "/README.md"):
            self.assertFalse(serve.hidden(path), path)

    def test_local_refusal(self):
        ok = {"Host": "127.0.0.1:8799", "Content-Type": "application/json"}
        self.assertIsNone(serve.local_refusal(ok, "POST"))
        self.assertIsNone(serve.local_refusal({"Host": "localhost:8799", "Origin": "http://127.0.0.1:8799"}, "GET"))
        self.assertIsNotNone(serve.local_refusal({**ok, "Host": "rebound.example:8799"}, "POST"))
        self.assertIsNotNone(serve.local_refusal({**ok, "Origin": "https://evil.example"}, "POST"))
        self.assertIsNotNone(serve.local_refusal({**ok, "Content-Type": "text/plain"}, "POST"))


class Server(unittest.TestCase):
    def test_refusals_over_http(self):
        handler = lambda *a, **k: serve.NoStoreHandler(*a, directory=str(serve.ROOT), **k)
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        serve.NoStoreHandler.provider = "http://127.0.0.1:9"
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{server.server_address[1]}"

        def call(path, method="GET", headers=None, data=None):
            req = urllib.request.Request(base + path, method=method, headers=headers or {}, data=data)
            try:
                with urllib.request.urlopen(req, timeout=10) as r:
                    return r.status
            except urllib.error.HTTPError as e:
                return e.code
        try:
            self.assertEqual(call("/README.md"), 200)
            self.assertEqual(call("/.gitignore"), 404)
            self.assertEqual(call("/README.md", headers={"Host": "rebound.example"}), 403)
            body = json.dumps({"quest": "x"}).encode()
            self.assertEqual(call("/api/check", "POST", {"Content-Type": "text/plain"}, body), 403)
            self.assertEqual(call("/api/check", "POST", {"Content-Type": "application/json",
                                                         "Origin": "https://evil.example"}, body), 403)
            self.assertEqual(call("/api/check", "POST", {"Content-Type": "application/json"}, body), 503)
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()

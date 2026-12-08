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


class SlowProvider(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        import time
        time.sleep(1.5)
        self.send_response(200)
        self.end_headers()


class Forwarding(unittest.TestCase):
    def test_slow_routes_wait_longer(self):
        self.assertEqual(serve.forward_seconds("POST", "/api/save"), serve.SLOW_FORWARD_SECONDS)
        self.assertEqual(serve.forward_seconds("POST", "/api/upstream/patch?x=1"), serve.SLOW_FORWARD_SECONDS)
        self.assertEqual(serve.forward_seconds("GET", "/api/save"), serve.FORWARD_SECONDS)
        self.assertEqual(serve.forward_seconds("POST", "/api/check"), serve.FORWARD_SECONDS)
        self.assertTrue(serve.timed_out(TimeoutError()))
        self.assertTrue(serve.timed_out(urllib.error.URLError(TimeoutError())))
        self.assertFalse(serve.timed_out(urllib.error.URLError(ConnectionRefusedError())))

    def test_timeout_and_body_limit_over_http(self):
        provider = http.server.ThreadingHTTPServer(("127.0.0.1", 0), SlowProvider)
        threading.Thread(target=provider.serve_forever, daemon=True).start()
        handler = lambda *a, **k: serve.NoStoreHandler(*a, directory=str(serve.ROOT), **k)
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        old_provider, old_seconds = serve.NoStoreHandler.provider, serve.FORWARD_SECONDS
        serve.NoStoreHandler.provider = f"http://127.0.0.1:{provider.server_address[1]}"
        serve.FORWARD_SECONDS = 0.3
        base = f"http://127.0.0.1:{server.server_address[1]}"
        try:
            with self.assertRaises(urllib.error.HTTPError) as cm:
                urllib.request.urlopen(base + "/api/quests", timeout=10)
            self.assertEqual(cm.exception.code, 504)
            self.assertEqual(json.loads(cm.exception.read())["error"], "provider_timeout")
            req = urllib.request.Request(base + "/api/check", method="POST", data=b"{}",
                                         headers={"Content-Type": "application/json",
                                                  "Content-Length": str(serve.MAX_FORWARD_BODY + 1)})
            with self.assertRaises((urllib.error.HTTPError, ConnectionError)) as cm:
                urllib.request.urlopen(req, timeout=10)
            if isinstance(cm.exception, urllib.error.HTTPError):
                self.assertEqual(cm.exception.code, 413)
        finally:
            serve.NoStoreHandler.provider, serve.FORWARD_SECONDS = old_provider, old_seconds
            for s in (server, provider):
                s.shutdown()
                s.server_close()


if __name__ == "__main__":
    unittest.main()

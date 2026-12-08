"""the check provider (play-api-1), reference server. Standard library only.

Runs as the user `agent` in the reference sandbox (a WSL distribution), on 127.0.0.1 only:
    python3 -I -B server/play.py --data DATA [--port 8801]
Every Lean job goes through `sudo -n /usr/local/sbin/mathrpg-check-run` (server/setup-check-sandbox.sh), one at a
time. The browser reaches it through tools/serve.py on Windows, which forwards /api/ (WSL's localhost forwarding).
"""
from __future__ import annotations

import argparse
import collections
import datetime
import importlib.util
import json
import re
import subprocess
import sys
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check  # noqa: E402

_aspec = importlib.util.spec_from_file_location("aphorism_proof", check.ROOT / "world" / "aphorism_proof.py")
aphorism = importlib.util.module_from_spec(_aspec)
_aspec.loader.exec_module(aphorism)

WRAPPER = ["sudo", "-n", "/usr/local/sbin/mathrpg-check-run"]
MAX_QUEUE = 20
KEEP_SECONDS = 3600
MAX_BODY = 400_000
HEAD = re.compile(r"sha256:[0-9a-f]{64}")
APHORISM_ENV = "mathlib"
APHORISM_LIMITS = {"checkpoints": 12, "closers": 3, "budgets": 2, "max_budget": 400_000, "statement_bytes": 2000,
                   "gaps_per_file": 60}
APHORISM_SECONDS = 1200


def run_wrapper(payload: dict, timeout: int = 330) -> tuple[int, dict]:
    p = subprocess.run(WRAPPER, input=json.dumps(payload), capture_output=True, text=True, timeout=timeout)
    try:
        return p.returncode, json.loads(p.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return p.returncode, {"error": "runner_failed", "detail": (p.stderr or p.stdout)[-500:]}


def strip_fence(goal):
    if not isinstance(goal, str):
        return None
    m = re.fullmatch(r"```lean\n(.*)\n```", goal.strip(), re.S)
    return m.group(1) if m else goal


class Provider:
    def __init__(self, data: Path, state: Path, runner=run_wrapper):
        self.data = data
        self.quests = check.load_worlds(data)
        self.runner = runner
        self.jobs: dict[str, dict] = {}
        self.order: collections.deque[str] = collections.deque()
        self.lock = threading.Condition()
        self.current = None
        state.mkdir(parents=True, exist_ok=True)
        self.witness_file = state / "witnesses.jsonl"
        self._health = None
        self._health_at = 0.0
        self._health_lock = threading.Lock()
        threading.Thread(target=self._work, daemon=True).start()

    # ------------------------------------------------------------------------------------------------- health
    def health(self, fresh: bool = False) -> dict:
        if self._needs_health(fresh):
            with self._health_lock:
                if self._needs_health(fresh):
                    try:
                        _, h = self.runner({"health": True}, 60)
                    except (subprocess.SubprocessError, OSError) as error:
                        h = {"error": "health_failed", "detail": str(error)[-500:]}
                    self._health, self._health_at = h, time.monotonic()
        return self._public_health(self._health)

    def _needs_health(self, fresh: bool) -> bool:
        if self._health is None:
            return True
        if time.monotonic() - self._health_at <= HEALTH_SECONDS:
            return False
        return fresh or not self._healthy(self._health)

    @staticmethod
    def _healthy(h: dict) -> bool:
        return h.get("user") == "mathrpg-check" and all(h.get(k) for k in ("network_blocked", "cgroup", "windows_closed"))             and "error" not in h

    def _public_health(self, h: dict) -> dict:
        iso = {"user": h.get("user") == "mathrpg-check", "network_blocked": bool(h.get("network_blocked")),
               "cgroup": bool(h.get("cgroup")), "windows_closed": bool(h.get("windows_closed"))}
        return {"isolation": iso, "environments": h.get("environments", {}), "queue": len(self.order),
                "error": h.get("error")}

    def available(self, env: str) -> bool:
        h = self.health()
        return all(h["isolation"].values()) and h["environments"].get(env, {}).get("available", False)

    # --------------------------------------------------------------------------------------------------- jobs
    def submit(self, body: dict) -> dict:
        key = body.get("quest")
        q = self.quests.get(key) if isinstance(key, str) else None
        if q is None:
            raise check.Refused(404, "no_such_quest", f"unknown quest {key!r}")
        source, facts = check.rebuild(q, body.get("proof"))
        if not self.available(q.environment):
            raise check.Refused(503, "environment_missing", f"environment {q.environment!r} is not installed, or "
                                "the isolation is missing")
        cursor = body.get("cursor")
        if cursor is not None and not (isinstance(cursor, dict) and isinstance(cursor.get("line"), int)
                                       and isinstance(cursor.get("column"), int)):
            raise check.Refused(400, "bad_request", "cursor must be {line, column}")
        with self.lock:
            if len(self.order) >= MAX_QUEUE:
                raise check.Refused(429, "queue_full", "too many jobs are waiting")
            jid = uuid.uuid4().hex
            self.jobs[jid] = {"job": jid, "kind": "check", "state": "queued", "quest": q.key, "messages": [],
                              "goal": None, "verdict": None, "seconds": None, "limit": None,
                              "_payload": {"env": q.environment, "source": source, "cursor": cursor},
                              "_facts": facts, "_done_at": None}
            self.order.append(jid)
            self.lock.notify()
            return {"job": jid, "position": len(self.order) - 1 + (1 if self.current else 0)}

    def submit_aphorism(self, body: dict) -> dict:
        env = body.get("environment", APHORISM_ENV)
        if not isinstance(env, str) or not check.ENV.fullmatch(env):
            raise check.Refused(400, "bad_request", "environment must be an environment name")
        try:
            spec = aphorism.load_spec(body.get("spec"), APHORISM_LIMITS)
        except aphorism.SpecError as error:
            raise check.Refused(413 if error.code == "too_large" else 400, error.code, error.detail)
        if spec["imports"] != ["Mathlib"]:
            raise check.Refused(400, "bad_request", "imports must be [\"Mathlib\"]")
        texts = [spec["theorem"]] + [c["statement"] for c in spec["checkpoints"]]
        if sum(len(s.encode("utf-8")) for s in texts) > check.MAX_PROOF_BYTES:
            raise check.Refused(413, "too_large", f"the statements are over {check.MAX_PROOF_BYTES} bytes")
        for s in texts:
            code = check.mask_code(check.quests.normalise(s))
            for pattern, label in check.FORBIDDEN:
                if pattern.search(code):
                    raise check.Refused(400, "forbidden", f"a statement contains {label}, which can switch checking off")
        if not self.available(env):
            raise check.Refused(503, "environment_missing", f"environment {env!r} is not installed, or "
                                "the isolation is missing")
        with self.lock:
            if len(self.order) >= MAX_QUEUE:
                raise check.Refused(429, "queue_full", "too many jobs are waiting")
            jid = uuid.uuid4().hex
            self.jobs[jid] = {"job": jid, "kind": "aphorism-proof", "state": "queued", "id": spec["id"],
                              "result": None, "runs": 0, "seconds": None, "limit": None,
                              "_spec": spec, "_env": env, "_done_at": None}
            self.order.append(jid)
            self.lock.notify()
            return {"job": jid, "position": len(self.order) - 1 + (1 if self.current else 0)}

    def _aphorism(self, j: dict) -> dict:
        started = time.monotonic()

        def lean(source: str) -> dict:
            code, res = self.runner({"env": j["_env"], "source": source, "cursor": None})
            if code == 124 or res.get("error") == "timeout":
                return {"finished": False, "limit": "time"}
            if "error" in res:
                raise aphorism.RunIncomplete(None, f"{res['error']}: {res.get('detail') or ''}"[-500:])
            if res.get("lean_died"):
                return {"finished": False, "limit": "memory"}
            if not res.get("finished"):
                return {"finished": False, "limit": "time"}
            with self.lock:
                j["runs"] += 1
            return {"messages": res.get("messages", []), "finished": True, "seconds": res.get("seconds")}

        def stop():
            if j.get("_cancel"):
                return "cancelled"
            if time.monotonic() - started > APHORISM_SECONDS:
                return "time"
            return None

        try:
            result = aphorism.measure(j["_spec"], lean, APHORISM_LIMITS["gaps_per_file"], stop)
        except aphorism.RunIncomplete as error:
            return {"error": "incomplete", "limit": error.limit, "detail": error.detail,
                    "seconds": round(time.monotonic() - started, 1)}
        return {"result": result, "seconds": round(time.monotonic() - started, 1)}

    def _finish_aphorism(self, j: dict, code: int, res: dict) -> None:
        j["_done_at"] = time.time()
        if j.get("_cancel") or res.get("limit") == "cancelled":
            j["state"] = "cancelled"
            return
        if "error" in res:
            j.update(state="failed", error=res["error"], detail=res.get("detail"), limit=res.get("limit"),
                     seconds=res.get("seconds"))
            return
        j.update(state="done", result=res["result"], seconds=res.get("seconds"))

    def job(self, jid: str) -> dict | None:
        with self.lock:
            j = self.jobs.get(jid)
            if j is None:
                return None
            pub = {k: v for k, v in j.items() if not k.startswith("_")}
            pub["position"] = list(self.order).index(jid) + (1 if self.current else 0) if jid in self.order else 0
            return pub

    def cancel(self, jid: str) -> bool:
        with self.lock:
            j = self.jobs.get(jid)
            if j is None:
                return False
            if jid in self.order:
                self.order.remove(jid)
                j["state"] = "cancelled"
                j["_done_at"] = time.time()
            elif j["state"] == "running":
                j["_cancel"] = True          # the result is discarded; the running check finishes in the sandbox
            return True

    def _work(self) -> None:
        while True:
            with self.lock:
                while not self.order:
                    self.lock.wait()
                jid = self.order.popleft()
                j = self.jobs[jid]
                j["state"] = "running"
                self.current = jid
            try:
                if j["kind"] == "aphorism-proof":
                    code, res = 0, self._aphorism(j)
                else:
                    code, res = self.runner(j["_payload"])
            except subprocess.TimeoutExpired:
                code, res = 124, {"error": "timeout"}
            except Exception as error:
                code, res = 1, {"error": "runner_failed", "detail": f"{type(error).__name__}: {error}"[-500:]}
            with self.lock:
                self.current = None
                try:
                    if j["kind"] == "aphorism-proof":
                        self._finish_aphorism(j, code, res)
                    else:
                        self._finish(j, code, res)
                except Exception as error:
                    j.update(state="failed", error="runner_failed", detail=f"{type(error).__name__}: {error}"[-500:],
                             _done_at=time.time())
                self._prune()

    def _finish(self, j: dict, code: int, res: dict) -> None:
        j["_done_at"] = time.time()
        if j.get("_cancel"):
            j["state"] = "cancelled"
            return
        if code == 124 or res.get("error") == "timeout":
            j.update(state="failed", limit="time")
            return
        if "error" in res:
            j.update(state="failed", error=res["error"], detail=res.get("detail"))
            return
        if res.get("lean_died"):
            j["limit"] = "memory"
        elif not res.get("finished"):
            j.update(state="failed", limit="time", seconds=res.get("seconds"))
            return
        messages, v = check.verdict(res.get("messages", []), j["_facts"])
        if not res.get("finished"):
            v["accepted"] = False
        j.update(state="done", messages=messages, goal=strip_fence(res.get("goal")), verdict=v,
                 seconds=res.get("seconds"))

    def _prune(self) -> None:
        now = time.time()
        for jid in [k for k, j in self.jobs.items() if j["_done_at"] and now - j["_done_at"] > KEEP_SECONDS]:
            del self.jobs[jid]

    # ---------------------------------------------------------------------------------------------- witnesses
    def witness(self, body: dict) -> dict:
        head = body.get("head")
        if not isinstance(head, str) or not HEAD.fullmatch(head):
            raise check.Refused(400, "bad_request", "head must be sha256:<64 hex>")
        at = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
        rec = {"head": head, "at": at}
        with self.lock, open(self.witness_file, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec) + "\n")
        return rec


HEALTH_SECONDS = 30
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}


def local_refusal(headers, method: str) -> str | None:
    from urllib.parse import urlsplit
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


def content_length(headers) -> int:
    try:
        n = int(headers.get("Content-Length") or 0)
    except ValueError:
        raise check.Refused(400, "bad_request", "bad Content-Length")
    if n < 0:
        raise check.Refused(400, "bad_request", "bad Content-Length")
    return n


def make_handler(provider: Provider):
    class Handler(BaseHTTPRequestHandler):
        server_version = "mathrpg-play/1"

        def log_message(self, fmt, *args):          # no request log: nothing about players is written
            pass

        def _send(self, status: int, obj: dict) -> None:
            data = json.dumps({"api": check.API, **obj}, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _body(self) -> dict:
            n = content_length(self.headers)
            if n > MAX_BODY:
                raise check.Refused(413, "too_large", "request body too large")
            try:
                obj = json.loads(self.rfile.read(n) or b"{}")
            except ValueError:
                raise check.Refused(400, "bad_request", "body is not JSON")
            if not isinstance(obj, dict):
                raise check.Refused(400, "bad_request", "body must be an object")
            return obj

        def _route(self, method: str) -> None:
            path = self.path.split("?", 1)[0]
            try:
                if method == "GET" and path == "/api/health":
                    return self._send(200, provider.health(fresh=True))
                if method == "GET" and path == "/api/quests":
                    return self._send(200, {"quests": [q.public(provider.available(q.environment))
                                                       for q in provider.quests.values()]})
                if method == "GET" and path.startswith("/api/quest/"):
                    q = provider.quests.get(path[len("/api/quest/"):])
                    if q is None:
                        return self._send(404, {"error": "no_such_quest", "detail": path})
                    return self._send(200, q.public(provider.available(q.environment), with_source=True))
                if method == "POST" and path == "/api/check":
                    return self._send(202, provider.submit(self._body()))
                if method == "POST" and path == "/api/aphorism-proof":
                    return self._send(202, provider.submit_aphorism(self._body()))
                if path.startswith("/api/job/"):
                    jid = path[len("/api/job/"):]
                    if method == "GET":
                        j = provider.job(jid)
                        return self._send(200, j) if j else self._send(404, {"error": "no_such_job", "detail": jid})
                    if method == "DELETE":
                        ok = provider.cancel(jid)
                        return self._send(200 if ok else 404, {"cancelled": ok})
                if method == "POST" and path == "/api/witness":
                    return self._send(200, provider.witness(self._body()))
                if method == "POST" and path in ("/api/notes/render", "/api/video", "/api/save"):
                    return self._send(501, {"error": "not_implemented", "detail": "needs the provider with saving (server/save.py)"})
                return self._send(404, {"error": "not_found", "detail": path})
            except check.Refused as r:
                return self._send(r.status, {"error": r.code, "detail": r.detail})

        def _guarded(self, method: str) -> None:
            reason = local_refusal(self.headers, method)
            if reason is not None:
                return self._send(403, {"error": "forbidden_origin", "detail": reason})
            try:
                return self._route(method)
            except Exception as error:
                return self._send(500, {"error": "internal", "detail": f"the provider failed: {type(error).__name__}"})

        def do_GET(self):
            self._guarded("GET")

        def do_POST(self):
            self._guarded("POST")

        def do_DELETE(self):
            self._guarded("DELETE")
    return Handler


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data", type=Path, required=True, help="folder with worlds.json, sources and cards")
    ap.add_argument("--port", type=int, default=8801)
    ap.add_argument("--state", type=Path, default=Path.home() / ".mathrpg-play",
                    help="where the witnesses this provider gave are kept")
    args = ap.parse_args(argv)
    provider = Provider(args.data, args.state)
    h = provider.health(fresh=True)
    print(f"check provider on http://127.0.0.1:{args.port}/api/health; {len(provider.quests)} quests; "
          f"isolation {h['isolation']}; environments {sorted(h['environments'])}", flush=True)
    with ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(provider)) as server:
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())

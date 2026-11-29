"""runs one Lean check as the unprivileged user `mathrpg-check` (installed as
/usr/local/lib/mathrpg-check/runner.py, started only by /usr/local/sbin/mathrpg-check-run).

stdin: {"env": "<name>", "source": "<file text>", "cursor": {"line": n, "column": n} | null}
   or: {"health": true}
stdout: one JSON object. Positions in and out are 1-based lines and 0-based code-point columns; Lean's LSP speaks
UTF-16, which is converted here.

The environment (toolchain, LEAN_PATH) is read from root-owned /opt/mathrpg-check/envs/<name>/env.json, never from
the input. The file lives in a private temporary directory that is removed afterwards. Standard library only.
"""
from __future__ import annotations

import json
import os
import re
import select
import shutil
import socket
import subprocess
import sys
import tempfile
import time

ENVS = "/opt/mathrpg-check/envs"
ENV = re.compile(r"[a-z0-9][a-z0-9-]{0,31}")
DEADLINE = 280            # seconds; the wrapper's timeout (300) is the hard stop
SEVERITY = {1: "error", 2: "warning", 3: "information", 4: "hint"}


def out(obj) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


# ------------------------------------------------------------------------------------------- UTF-16 <-> code points
def to_utf16(line_text: str, col: int) -> int:
    return len(line_text[:col].encode("utf-16-le")) // 2


def from_utf16(line_text: str, units: int) -> int:
    n = 0
    for i, ch in enumerate(line_text):
        if n >= units:
            return i
        n += 2 if ord(ch) > 0xFFFF else 1
    return len(line_text)


# ------------------------------------------------------------------------------------------------------- LSP client
class Lsp:
    def __init__(self, argv, env, cwd):
        self.p = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                  env=env, cwd=cwd)
        self.buf = b""
        self.next_id = 0
        self.notes = []

    def send(self, obj) -> None:
        data = json.dumps(obj).encode("utf-8")
        self.p.stdin.write(b"Content-Length: %d\r\n\r\n" % len(data) + data)
        self.p.stdin.flush()

    def request(self, method, params):
        self.next_id += 1
        self.send({"jsonrpc": "2.0", "id": self.next_id, "method": method, "params": params})
        return self.next_id

    def notify(self, method, params) -> None:
        self.send({"jsonrpc": "2.0", "method": method, "params": params})

    def read(self, until: float):
        """The next message, or None at the deadline or when Lean has exited."""
        while True:
            head, sep, rest = self.buf.partition(b"\r\n\r\n")
            if sep:
                length = int(re.search(rb"Content-Length: (\d+)", head).group(1))
                if len(rest) >= length:
                    self.buf = rest[length:]
                    return json.loads(rest[:length])
            left = until - time.monotonic()
            if left <= 0:
                return None
            ready, _, _ = select.select([self.p.stdout], [], [], left)
            if not ready:
                return None
            chunk = os.read(self.p.stdout.fileno(), 1 << 16)
            if not chunk:
                return None
            self.buf += chunk

    def wait_for(self, rid, until: float):
        while True:
            msg = self.read(until)
            if msg is None:
                return None
            if msg.get("id") == rid and "method" not in msg:
                return msg
            if "method" in msg:
                if "id" in msg:        # a request from the server: answer with an empty result
                    self.send({"jsonrpc": "2.0", "id": msg["id"], "result": None})
                else:
                    self.notes.append(msg)

    def close(self) -> None:
        try:
            rid = self.request("shutdown", None)
            self.wait_for(rid, time.monotonic() + 5)
            self.notify("exit", None)
        except (BrokenPipeError, OSError):
            pass
        try:
            self.p.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.p.kill()


def goal_at(lean, env, work, path, source, lines, cursor, until):
    """The goal at the cursor from Lean's server (best effort: None when it does not answer in time)."""
    ln, col = int(cursor.get("line", 1)), int(cursor.get("column", 0))
    if not 1 <= ln <= len(lines):
        return None
    lsp = Lsp([lean, "--server"], env, work)
    try:
        uri = "file://" + path
        rid = lsp.request("initialize", {"processId": None, "rootUri": "file://" + work, "capabilities": {}})
        if lsp.wait_for(rid, until) is None:
            return None
        lsp.notify("initialized", {})
        lsp.notify("textDocument/didOpen", {"textDocument": {"uri": uri, "languageId": "lean4", "version": 1,
                                                              "text": source}})
        gid = lsp.request("$/lean/plainGoal", {"textDocument": {"uri": uri},
                                                 "position": {"line": ln - 1, "character": to_utf16(lines[ln - 1], col)}})
        result = (lsp.wait_for(gid, until) or {}).get("result")
        return result.get("rendered") if isinstance(result, dict) else None
    finally:
        lsp.close() if lsp.p.poll() is None else None
        if lsp.p.poll() is None:
            lsp.p.kill()


def check(job: dict) -> dict:
    name = job.get("env", "")
    if not isinstance(name, str) or not ENV.fullmatch(name):
        return {"error": "bad_env"}
    try:
        with open(f"{ENVS}/{name}/env.json", encoding="utf-8") as fh:
            env_spec = json.load(fh)
    except OSError:
        return {"error": "environment_missing"}
    source = job.get("source")
    if not isinstance(source, str):
        return {"error": "bad_request"}
    lines = source.split("\n")
    work = tempfile.mkdtemp(prefix="check-")
    started = time.monotonic()
    until = started + DEADLINE
    try:
        path = os.path.join(work, "Quest.lean")
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(source)
        env = {"PATH": f"{env_spec['toolchain']}/bin:/usr/bin:/bin", "LEAN_PATH": ":".join(env_spec["lean_path"]),
               "HOME": work, "TMPDIR": work, "LANG": "C.UTF-8"}
        lean = f"{env_spec['toolchain']}/bin/lean"
        # Messages and the verdict come from the batch elaborator (`lean --json`): one JSON line per message, with
        # 1-based lines and code-point columns. The LSP's waitForDiagnostics lost the last messages of FLT files.
        try:
            run = subprocess.run([lean, "--json", "Quest.lean"], cwd=work, env=env, capture_output=True,
                                 timeout=max(1, until - time.monotonic()))
        except subprocess.TimeoutExpired:
            return {"messages": [], "goal": None, "finished": False, "lean_died": False,
                    "seconds": round(time.monotonic() - started, 1)}
        msgs, parsed = [], 0
        for raw in run.stdout.decode("utf-8", "replace").splitlines():
            try:
                d = json.loads(raw)
            except ValueError:
                continue
            parsed += 1
            pos, end = d.get("pos") or {"line": 1, "column": 0}, d.get("endPos") or d.get("pos") or {}
            msgs.append({"line": pos.get("line", 1), "column": pos.get("column", 0),
                         "end_line": end.get("line", pos.get("line", 1)), "end_column": end.get("column", 0),
                         "severity": d.get("severity", "error"), "text": d.get("data", "")})
        died = run.returncode < 0 or (run.returncode != 0 and parsed == 0)
        goal = None
        cursor = job.get("cursor")
        if not died and isinstance(cursor, dict) and until - time.monotonic() > 5:
            goal = goal_at(lean, env, work, path, source, lines, cursor, until)
        return {"messages": msgs, "goal": goal, "finished": not died, "lean_died": died,
                "seconds": round(time.monotonic() - started, 1)}
    finally:
        shutil.rmtree(work, ignore_errors=True)


def windows_closed() -> bool:
    if any(os.path.exists(f"/proc/sys/fs/binfmt_misc/{n}") for n in ("WSLInterop", "WSLInterop-late")):
        return False
    try:
        with open("/proc/mounts", encoding="utf-8") as fh:
            return "aname=drvfs" not in fh.read()
    except OSError:
        return False


def health() -> dict:
    """What this process can see of its own isolation: run as the check user, inside the wrapper."""
    def blocked(host, port) -> bool:
        try:
            with socket.create_connection((host, port), timeout=3):
                return False
        except OSError:
            return True
    try:
        cg = open("/proc/self/cgroup", encoding="utf-8").read().strip()
    except OSError:
        cg = ""
    envs = {}
    if os.path.isdir(ENVS):
        for name in sorted(os.listdir(ENVS)):
            try:
                with open(f"{ENVS}/{name}/env.json", encoding="utf-8") as fh:
                    envs[name] = {"toolchain": os.path.basename(json.load(fh)["toolchain"]), "available": True}
            except (OSError, ValueError, KeyError):
                envs[name] = {"available": False}
    import pwd
    return {"user": pwd.getpwuid(os.getuid()).pw_name,
            "network_blocked": blocked("1.1.1.1", 53) and blocked("127.0.0.1", 22) and blocked("10.255.255.254", 53),
            "cgroup": re.search(r"/mathrpg-check(?:/job-\d+)?$", cg) is not None, "windows_closed": windows_closed(),
            "environments": envs}


def main() -> int:
    try:
        job = json.loads(sys.stdin.read() or "{}")
    except ValueError:
        out({"error": "bad_request"})
        return 2
    out(health() if job.get("health") else check(job))
    return 0


if __name__ == "__main__":
    sys.exit(main())

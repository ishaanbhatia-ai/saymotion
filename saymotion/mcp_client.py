"""A small, dependency-free MCP client for EffectCraft's `effectcraft-cli mcp` server (JSON-RPC 2.0 over stdio).

The engine is always started confined to one workspace folder (--automation-read-root / --automation-write-root),
so the agent can only read and write files there, whatever the model asks for.
"""

from __future__ import annotations

import base64
import json
import os
import subprocess
import threading
from dataclasses import dataclass, field
from pathlib import Path


class MCPError(RuntimeError):
    pass


@dataclass
class ToolResult:
    text: str = ""
    images: list[bytes] = field(default_factory=list)
    is_error: bool = False

    def summary(self, limit: int = 4000) -> str:
        t = self.text if len(self.text) <= limit else self.text[:limit] + " …(truncated)"
        if self.images:
            t += f"\n[{len(self.images)} image(s) rendered]"
        return ("ERROR: " if self.is_error else "") + t


class EffectCraft:
    """One engine session. Use as a context manager."""

    def __init__(self, engine: str, workspace: Path, mode: str = "headless", extra_args: list[str] | None = None, timeout: float = 180):
        # The engine runs with the workspace as its working folder, so a relative path to it must be made absolute first.
        if os.sep in engine or (os.altsep and os.altsep in engine):
            engine = str(Path(engine).expanduser().resolve())
        self.engine, self.workspace, self.mode, self.timeout = engine, Path(workspace).resolve(), mode, timeout
        self.extra_args = extra_args or []
        self.proc: subprocess.Popen | None = None
        self._id = 0
        self._lock = threading.Lock()
        self.tools: list[dict] = []

    def command(self) -> list[str]:
        self.workspace.mkdir(parents=True, exist_ok=True)
        root = str(self.workspace)
        args = [self.engine, "mcp", "--automation-read-root", root, "--automation-write-root", root]
        if self.mode == "headless":
            args.append("--headless")
        elif self.mode == "window":  # drive the open EffectCraft window (its AI-agents switch must be on); never launch silently
            args += ["--when-closed", "error"]
        return args + self.extra_args

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, *exc):
        self.close()

    def start(self):
        env = {k: v for k, v in os.environ.items() if not k.upper().endswith(("_KEY", "_TOKEN", "_SECRET", "PASSWORD"))}  # the engine never needs our secrets
        self.proc = subprocess.Popen(self.command(), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                     text=True, encoding="utf-8", bufsize=1, env=env, cwd=self.workspace)
        threading.Thread(target=self._drain_stderr, daemon=True).start()
        init = self.request("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                           "clientInfo": {"name": "saymotion", "version": "0.1.0"}})
        self.notify("notifications/initialized", {})
        self.server_info = init.get("serverInfo", {})
        self.tools = self.request("tools/list", {}).get("tools", [])
        return self

    def _drain_stderr(self):
        self.stderr_tail: list[str] = []
        for line in self.proc.stderr:
            self.stderr_tail = (self.stderr_tail + [line.rstrip()])[-40:]

    def notify(self, method: str, params: dict):
        self._send({"jsonrpc": "2.0", "method": method, "params": params})

    def _send(self, msg: dict):
        if not self.proc or self.proc.poll() is not None:
            raise MCPError("EffectCraft isn't running" + self._why())
        self.proc.stdin.write(json.dumps(msg) + "\n")
        self.proc.stdin.flush()

    def _why(self) -> str:
        tail = getattr(self, "stderr_tail", [])
        return (": " + " | ".join(tail[-3:])) if tail else ""

    def request(self, method: str, params: dict) -> dict:
        with self._lock:
            self._id += 1
            rid = self._id
            self._send({"jsonrpc": "2.0", "id": rid, "method": method, "params": params})
            while True:
                line = self.proc.stdout.readline()
                if not line:
                    raise MCPError(f"EffectCraft stopped while running {method}" + self._why())
                try:
                    msg = json.loads(line)
                except json.JSONDecodeError:
                    continue  # stray output; the protocol is one JSON message per line
                if msg.get("id") != rid:
                    continue  # notifications (progress) and unrelated replies
                if "error" in msg:
                    raise MCPError(f"{method}: {msg['error'].get('message')}")
                return msg.get("result") or {}

    def call(self, name: str, arguments: dict) -> ToolResult:
        res = self.request("tools/call", {"name": name, "arguments": arguments})
        out = ToolResult(is_error=bool(res.get("isError")))
        texts = []
        for c in res.get("content", []):
            if c.get("type") == "text":
                texts.append(c.get("text", ""))
            elif c.get("type") == "image" and c.get("data"):
                out.images.append(base64.b64decode(c["data"]))
        out.text = "\n".join(texts)
        return out

    def close(self):
        if self.proc and self.proc.poll() is None:
            try:
                self.proc.stdin.close()
                self.proc.wait(timeout=10)
            except Exception:
                self.proc.kill()

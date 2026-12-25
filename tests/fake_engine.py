"""A stand-in for `effectcraft-cli mcp`: same JSON-RPC over stdio, records calls, returns a tiny PNG for renders."""
import base64
import json
import os
import sys

PNG = base64.b64encode(bytes.fromhex("89504e470d0a1a0a0000000d4948445200000001000000010806000000"
                                     "1f15c4890000000d49444154789c6360000002000100e221bc330000000049454e44ae426082")).decode()
log = open(os.environ["FAKE_LOG"], "a") if os.environ.get("FAKE_LOG") else None
if log:
    log.write(json.dumps({"argv": sys.argv[1:], "env_keys": sorted(os.environ)}) + "\n")
    log.flush()
TOOLS = [
    {"name": "execute_command", "description": "Run a command", "inputSchema": {"type": "object", "additionalProperties": False, "properties": {
        "command": {"type": "string"}, "params": {"type": "object", "additionalProperties": True}}}},
    {"name": "add_keyframe", "description": "Keys", "inputSchema": {"type": "object", "properties": {
        "layer": {"type": ["integer", "string"]}, "path": {"type": "string"}, "value": {"description": "any"},
        "keys": {"type": "array", "items": {"type": "object", "properties": {"time": {"type": "number"}, "value": {"description": "any"}}}}}}},
    {"name": "render_frame", "description": "Render", "inputSchema": {"type": "object", "properties": {"time": {"type": "number"}}}},
    {"name": "run_script", "description": "JS", "inputSchema": {"type": "object", "properties": {"code": {"type": "string"}}}},
    {"name": "ui_click", "description": "click", "inputSchema": {"type": "object", "properties": {}}},
]
for line in sys.stdin:
    msg = json.loads(line)
    if "id" not in msg:
        continue
    m, p = msg["method"], msg.get("params", {})
    if log:
        log.write(json.dumps({"method": m, "params": p}) + "\n")
        log.flush()
    if m == "initialize":
        res = {"serverInfo": {"name": "effectcraft", "version": "fake"}, "capabilities": {"tools": {}}}
    elif m == "tools/list":
        res = {"tools": TOOLS}
    elif m == "tools/call":
        name, args = p["name"], p.get("arguments", {})
        if name == "render_frame":
            res = {"content": [{"type": "text", "text": "{\"width\":1}"}, {"type": "image", "data": PNG, "mimeType": "image/png"}]}
        elif name == "execute_command" and args.get("command") == "boom":
            res = {"content": [{"type": "text", "text": "unknown command boom"}], "isError": True}
        else:
            res = {"content": [{"type": "text", "text": json.dumps({"ok": True, "echo": args})}]}
        sys.stdout.write("{\"jsonrpc\":\"2.0\",\"method\":\"notifications/progress\",\"params\":{}}\n")  # noise the client must skip
    else:
        sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": msg["id"], "error": {"code": -32601, "message": f"no {m}"}}) + "\n")
        sys.stdout.flush()
        continue
    sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": res}) + "\n")
    sys.stdout.flush()

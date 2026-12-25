"""Which EffectCraft tools the voice agent may use, and how they're described to the model.

Allow-listed on purpose: no scripts, no UI clicking, no running files, no opening outside projects.
The engine's own confinement still applies on top of this.
"""

from __future__ import annotations

import copy

ALLOWED = {
    "get_state", "get_project", "get_comp", "get_layer", "get_property", "doc_inspect",
    "list_commands", "describe_command", "list_effects", "list_fonts",
    "execute_command", "command_batch", "set_property", "add_keyframe", "add_effect",
    "render_frame", "render_preview", "save_project", "undo", "redo", "history",
}

# Engine commands the agent may never run through execute_command / command_batch.
BLOCKED_COMMAND_PREFIXES = (
    "file.runScript", "file.executeFile", "file.reveal", "script.", "app.quit", "app.exit", "file.close",
    "prefs.", "plugins.install", "plugins.download", "library.", "file.open", "file.import",
    "analysis.model.download", "segment.model.download",
)


def blocked(command_id: str | None) -> str | None:
    cid = (command_id or "").strip()
    for p in BLOCKED_COMMAND_PREFIXES:
        if cid == p.rstrip(".") or cid.startswith(p):
            return f"'{cid}' isn't allowed from voice control"
    return None


def check_call(name: str, args: dict) -> str | None:
    """Returns a refusal message, or None if the call may go ahead."""
    if name not in ALLOWED:
        return f"tool '{name}' isn't available to the voice agent"
    if name == "execute_command":
        return blocked(args.get("command") or args.get("id"))
    if name == "command_batch":
        for s in args.get("steps") or []:
            if (why := blocked(s.get("id") or s.get("command"))):
                return why
    return None


_DROP = {"additionalProperties", "$schema", "default", "examples", "title", "minItems", "maxItems", "oneOf", "anyOf", "allOf", "const", "format"}


def _clean(schema):
    """Trim a JSON Schema to the subset Gemini function declarations accept."""
    if isinstance(schema, list):
        return [_clean(s) for s in schema]
    if not isinstance(schema, dict):
        return schema
    out = {}
    for k, v in schema.items():
        if k in _DROP:
            continue
        if k == "type" and isinstance(v, list):  # ["integer","string"] -> string (names and ids both fit); else first non-null
            v = "string" if "string" in v else next((t for t in v if t != "null"), "string")
        if k == "properties":
            out[k] = {pk: _clean(pv) for pk, pv in v.items()}
            continue
        out[k] = _clean(v)
    if out.get("type") == "array" and "items" not in out:
        out["items"] = {"type": "string"}
    if "type" not in out and "properties" not in out:  # untyped values (e.g. a property value): let the model send a string or JSON
        out = {"type": "string", "description": (out.get("description", "") + " (JSON value: a number, an array like [960,540], or a string)").strip()}
    return out


def declarations(mcp_tools: list[dict]) -> list[dict]:
    decls = []
    for t in mcp_tools:
        if t.get("name") not in ALLOWED:
            continue
        params = _clean(copy.deepcopy(t.get("inputSchema") or {"type": "object", "properties": {}}))
        params["type"] = "object"
        params.setdefault("properties", {})
        decls.append({"name": t["name"], "description": (t.get("description") or "")[:1000], "parameters": params})
    return decls


def _num(s: str) -> bool:
    return s.replace(".", "", 1).lstrip("-").isdigit()


def coerce_args(args: dict) -> dict:
    """Values the model sent as strings (because of the schema trim above) become real JSON again:
    "[960,540]" -> [960, 540]; value "50" -> 50; layer/comp "2" -> 2 (an id), while names stay strings."""
    import json
    out = {}
    for k, v in args.items():
        if isinstance(v, str):
            t = v.strip()
            if t.startswith(("[", "{")) or (k == "value" and _num(t)) or (k in ("layer", "comp") and t.isdigit()):
                try:
                    v = json.loads(t)
                except ValueError:
                    pass
        if isinstance(v, dict):
            v = coerce_args(v)
        if isinstance(v, list):
            v = [coerce_args(x) if isinstance(x, dict) else x for x in v]
        out[k] = v
    return out

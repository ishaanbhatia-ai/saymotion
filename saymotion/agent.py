"""The agent loop: a request in, EffectCraft tool calls out, a short spoken-style answer back.

`Brain` is anything with `.step(history, tools) -> Turn`. GeminiBrain is the real one; tests and the
CI demo use ScriptedBrain, so the engine side is exercised for real without needing an API key.
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from .mcp_client import EffectCraft, ToolResult
from .tools import check_call, coerce_args, declarations

SYSTEM = """You are Saymotion, a motion designer who operates EffectCraft (an After Effects-style compositor) for the user by voice.
Work through the tools. Typical flow: get_state or get_comp to see what exists; execute_command comp.new if there's no composition;
execute_command layer.newText / layer.newShape / layer.newSolid (always pass a `name`); add_keyframe to animate
(transform/position, transform/scale, transform/opacity, transform/rotation; times are in seconds; use interpolation easyEase
for natural motion); add_effect for looks (list_effects to find names); render_frame to check your work.
Coordinates are pixels from the top-left of the comp. Scale is percent [x, y]. Opacity is 0-100.
If you are unsure of a command's parameters, call describe_command first. If a tool returns an error, read it and fix the call.
Never claim something worked unless the tool result says so. After finishing, render one frame at an interesting moment.
Reply in one or two short spoken sentences: what you did and one useful next idea. No markdown, no lists, no code."""

MAX_STEPS = 24


@dataclass
class Call:
    name: str
    args: dict


@dataclass
class Turn:
    text: str = ""
    calls: list[Call] = field(default_factory=list)


class Brain(Protocol):
    def step(self, history: list[dict], tools: list[dict]) -> Turn: ...


@dataclass
class Result:
    reply: str
    actions: list[dict]
    frames: list[Path]


class Agent:
    def __init__(self, engine: EffectCraft, brain: Brain, previews: Path | None = None, log=print):
        self.engine, self.brain, self.log = engine, brain, log
        self.previews = Path(previews or Path(engine.workspace) / "previews")
        self.previews.mkdir(parents=True, exist_ok=True)
        self.history: list[dict] = []
        self.tools = declarations(engine.tools)

    def ask(self, request: str) -> Result:
        self.history.append({"role": "user", "text": request})
        actions, frames = [], []
        for _ in range(MAX_STEPS):
            turn = self.brain.step(self.history, self.tools)
            if not turn.calls:
                reply = turn.text.strip() or "Done."
                self.history.append({"role": "model", "text": reply})
                return Result(reply, actions, frames)
            self.history.append({"role": "model", "text": turn.text, "calls": [{"name": c.name, "args": c.args} for c in turn.calls]})
            results = []
            for c in turn.calls:
                args = coerce_args(c.args or {})
                refusal = check_call(c.name, args)
                if refusal:
                    res = ToolResult(text=refusal, is_error=True)
                else:
                    try:
                        res = self.engine.call(c.name, args)
                    except Exception as e:  # keep the session alive; the model sees the error and can recover
                        res = ToolResult(text=str(e), is_error=True)
                for img in res.images:
                    p = self.previews / f"frame-{int(time.time() * 1000)}-{len(frames)}.png"
                    p.write_bytes(img)
                    frames.append(p)
                actions.append({"tool": c.name, "args": args, "ok": not res.is_error, "result": res.summary(300)})
                self.log(f"  {'✓' if not res.is_error else '✗'} {c.name} {json.dumps(args)[:140]}")
                results.append({"name": c.name, "response": {"result": res.summary()}, "image": res.images[-1] if res.images else None})
            self.history.append({"role": "tool", "results": results})
        reply = "I stopped after many steps without finishing. Tell me what to change and I'll continue."
        self.history.append({"role": "model", "text": reply})
        return Result(reply, actions, frames)


# ---------------------------------------------------------------- the real brain
class GeminiBrain:
    def __init__(self, model: str | None = None, api_key: str | None = None):
        from google import genai
        self.genai = genai
        self.client = genai.Client(api_key=api_key or os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"))
        self.model = model or os.environ.get("SAYMOTION_MODEL", "gemini-3.5-flash")

    def _contents(self, history):
        from google.genai import types
        out = []
        for h in history:
            if h["role"] == "user":
                out.append(types.Content(role="user", parts=[types.Part(text=h["text"])]))
            elif h["role"] == "model":
                parts = [types.Part(text=h["text"])] if h.get("text") else []
                parts += [types.Part(function_call=types.FunctionCall(name=c["name"], args=c["args"])) for c in h.get("calls", [])]
                out.append(types.Content(role="model", parts=parts))
            elif h["role"] == "tool":
                parts = [types.Part(function_response=types.FunctionResponse(name=r["name"], response=r["response"])) for r in h["results"]]
                imgs = [r["image"] for r in h["results"] if r.get("image")]
                if imgs:  # let the model see what it rendered
                    parts.append(types.Part.from_bytes(data=imgs[-1], mime_type="image/png"))
                out.append(types.Content(role="user", parts=parts))
        return out

    def step(self, history, tools) -> Turn:
        from google.genai import types
        cfg = types.GenerateContentConfig(system_instruction=SYSTEM, temperature=0.3,
                                          tools=[types.Tool(function_declarations=[types.FunctionDeclaration(**t) for t in tools])],
                                          automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True))
        r = self.client.models.generate_content(model=self.model, contents=self._contents(history), config=cfg)
        parts = (r.candidates[0].content.parts if r.candidates and r.candidates[0].content else None) or []
        text = "".join(p.text for p in parts if getattr(p, "text", None))
        calls = [Call(p.function_call.name, dict(p.function_call.args or {})) for p in parts if getattr(p, "function_call", None)]
        return Turn(text=text, calls=calls)

    def transcribe(self, wav: bytes) -> str:
        from google.genai import types
        r = self.client.models.generate_content(
            model=os.environ.get("SAYMOTION_STT_MODEL", self.model),
            contents=[types.Part.from_bytes(data=wav, mime_type="audio/wav"),
                      "Transcribe exactly what the speaker asks, in English. Output only the words, nothing else."])
        return (r.text or "").strip()


# ---------------------------------------------------------------- scripted brain (tests, CI demo)
class ScriptedBrain:
    """Plays back fixed tool calls, one batch per step, then a fixed reply."""

    def __init__(self, steps: list[list[Call]], reply: str = "Done."):
        self.steps, self.reply, self.i = steps, reply, 0

    def step(self, history, tools) -> Turn:
        if self.i < len(self.steps):
            self.i += 1
            return Turn(calls=self.steps[self.i - 1])
        return Turn(text=self.reply)

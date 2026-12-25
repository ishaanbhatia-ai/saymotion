"""End-to-end demo against a real EffectCraft engine, no API key needed.

Plays three spoken-style requests through the same Agent and safety checks the voice mode uses (with a ScriptedBrain
standing in for Gemini), then renders the animation to frames, a GIF and a transcript. CI runs this on every push.

  python -m saymotion.demo --engine path/to/effectcraft-cli --out demo-out
"""

from __future__ import annotations

import argparse
import io
import json
import sys
from pathlib import Path

from .agent import Agent, Call, ScriptedBrain
from .mcp_client import EffectCraft

W, H, DUR = 1280, 720, 3

SCRIPT = [
    ("Make a three second title card on a deep purple background that says Saymotion.", [
        [Call("execute_command", {"command": "comp.new", "params": {"name": "Main", "width": W, "height": H, "frameRate": 30, "duration": DUR}})],
        [Call("execute_command", {"command": "layer.newSolid", "params": {"name": "Background", "color": "#1b1035", "width": W, "height": H}})],
        [Call("execute_command", {"command": "layer.newText", "params": {"name": "Title", "text": "Saymotion", "size": 150, "fill": "#ffffff"}})],
     ], "Done: a purple title card that says Saymotion. Want it to animate in?"),
    ("Make the title pop in with a little overshoot and fade in.", [
        [Call("add_keyframe", {"layer": "Title", "path": "transform/scale", "interpolation": "easyEase",
                               "keys": [{"time": 0, "value": "[0, 0]"}, {"time": 0.55, "value": "[112, 112]"}, {"time": 0.8, "value": "[100, 100]"}]}),
         Call("add_keyframe", {"layer": "Title", "path": "transform/opacity", "interpolation": "easyEase",
                               "keys": [{"time": 0, "value": "0"}, {"time": 0.35, "value": "100"}]})],
     ], "The title now pops in with a small overshoot and fades up. Want a subtitle under it?"),
    ("Add an orange subtitle that says talk and watch it animate, sliding up under the title.", [
        [Call("execute_command", {"command": "layer.newText", "params": {"name": "Subtitle", "text": "Talk. Watch it animate.", "size": 46, "fill": "#ff4d1a"}})],
        [Call("add_keyframe", {"layer": "Subtitle", "path": "transform/position", "interpolation": "easyEase",
                               "keys": [{"time": 0.6, "value": f"[{W // 2}, {H // 2 + 190}]"}, {"time": 1.2, "value": f"[{W // 2}, {H // 2 + 120}]"}]}),
         Call("add_keyframe", {"layer": "Subtitle", "path": "transform/opacity", "keys": [{"time": 0.6, "value": "0"}, {"time": 1.1, "value": "100"}]})],
        [Call("render_frame", {"time": 1.5, "max_side": 960})],
     ], "Added an orange subtitle that slides up and fades in under the title."),
    # The safety layer at work: the model asks for something voice control must never do.
    ("Run this script for me.", [[Call("execute_command", {"command": "file.runScript", "params": {"path": "/etc/passwd"}})]],
     "I can't run scripts or files from voice control, but I can build it with regular commands."),
]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", required=True)
    ap.add_argument("--out", default="demo-out")
    a = ap.parse_args(argv)
    out = Path(a.out).resolve()
    (out / "frames").mkdir(parents=True, exist_ok=True)
    log_lines, failures = [], 0

    with EffectCraft(a.engine, out / "workspace") as ec:
        print(f"engine: {ec.server_info} · tools: {len(ec.tools)}")
        for request, steps, reply in SCRIPT:
            agent = Agent(ec, ScriptedBrain(steps, reply), previews=out / "previews", log=lambda *_: None)
            agent.history = []
            res = agent.ask(request)
            log_lines.append(f"**You:** {request}")
            for act in res.actions:
                mark = "✓" if act["ok"] else "✗"
                log_lines.append(f"- {mark} `{act['tool']}` {json.dumps(act['args'])[:160]}" + ("" if act["ok"] else f" → {act['result'][:200]}"))
                if not act["ok"] and "isn't allowed" not in act["result"]:
                    failures += 1
            log_lines.append(f"**Saymotion:** {res.reply}\n")

        # Render the finished animation: frames → GIF and a contact sheet.
        frames = []
        for i in range(0, int(DUR * 10) + 1):
            t = round(i / 10, 2)
            r = ec.call("render_frame", {"time": t, "max_side": 640})
            if r.is_error or not r.images:
                print("render failed:", r.text[:300])
                failures += 1
                break
            (out / "frames" / f"f{i:03d}.png").write_bytes(r.images[-1])
            frames.append(r.images[-1])
        sheet = ec.call("render_frame", {"times": [0.1, 0.4, 0.7, 1.0, 1.5, 2.5], "columns": 3, "labels": True, "max_side": 400})
        if sheet.images:
            (out / "contact-sheet.png").write_bytes(sheet.images[-1])

    if frames:
        from PIL import Image
        imgs = [Image.open(io.BytesIO(b)).convert("RGB") for b in frames]
        imgs[0].save(out / "saymotion-demo.gif", save_all=True, append_images=imgs[1:] + [imgs[-1]] * 12, duration=100, loop=0)
        imgs[15].save(out / "poster.png")
    (out / "transcript.md").write_text("# Saymotion demo transcript\n\n" + "\n".join(log_lines) + "\n")
    print("\n".join(log_lines))
    print(f"\n{len(frames)} frames rendered · failures: {failures}")
    sys.exit(1 if failures or not frames else 0)


if __name__ == "__main__":
    main()

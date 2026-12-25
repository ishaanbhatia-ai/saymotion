"""saymotion: talk to EffectCraft.

  saymotion                    push-to-talk voice, headless engine, previews saved to your workspace
  saymotion --text             type instead of talking
  saymotion --window           drive the open EffectCraft window (turn on its AI-agents setting first)
  saymotion --once "make a title that says Hello and fade it in"
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
from pathlib import Path

from .agent import Agent, GeminiBrain
from .mcp_client import EffectCraft, MCPError


def find_engine(explicit: str | None) -> str:
    candidates = [explicit, os.environ.get("EFFECTCRAFT_CLI"), shutil.which("effectcraft-cli"),
                  str(Path.home() / ".saymotion" / "engine" / "effectcraft" / "target" / "release" / "effectcraft-cli"),
                  str(Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/ArtCraft/EffectCraft/effectcraft-cli.exe")]
    for c in candidates:
        if c and (Path(c).exists() or Path(c + ".exe").exists()):
            return c if Path(c).exists() else c + ".exe"
    sys.exit("Couldn't find effectcraft-cli. Run scripts/install_engine (see README), or pass --engine PATH.")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="saymotion", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--engine", help="path to effectcraft-cli")
    ap.add_argument("--workspace", default=str(Path.home() / "Saymotion"), help="the only folder the agent can read or write")
    ap.add_argument("--text", action="store_true", help="type requests instead of speaking")
    ap.add_argument("--window", action="store_true", help="drive the open EffectCraft window instead of a headless session")
    ap.add_argument("--once", help="run one request and exit")
    ap.add_argument("--quiet", action="store_true", help="don't speak replies")
    a = ap.parse_args(argv)
    if not (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")):
        sys.exit("Set GEMINI_API_KEY first (free key from aistudio.google.com). Never paste it into a chat.")

    brain = GeminiBrain()
    speaker = None
    if not a.quiet and not a.text and not a.once:
        from .voice import Speaker
        speaker = Speaker()
    ws = Path(a.workspace).expanduser()
    print(f"Saymotion · workspace {ws} (the agent can't touch anything outside it)")
    try:
        with EffectCraft(find_engine(a.engine), ws, mode="window" if a.window else "headless") as ec:
            agent = Agent(ec, brain)
            print(f"Connected to {ec.server_info.get('name', 'EffectCraft')} {ec.server_info.get('version', '')} · {len(agent.tools)} tools\n")
            while True:
                if a.once:
                    req = a.once
                elif a.text:
                    req = input("you › ").strip()
                else:
                    from .voice import record
                    wav = record()
                    req = brain.transcribe(wav)
                    print(f"you › {req}")
                if not req:
                    continue
                if req.lower() in ("quit", "exit", "bye", "stop"):
                    break
                res = agent.ask(req)
                print(f"saymotion › {res.reply}")
                if res.frames:
                    print(f"  preview: {res.frames[-1]}")
                if speaker:
                    speaker.say(res.reply)
                if a.once:
                    break
    except MCPError as e:
        sys.exit(f"EffectCraft problem: {e}")
    except KeyboardInterrupt:
        print("\nBye.")


if __name__ == "__main__":
    main()

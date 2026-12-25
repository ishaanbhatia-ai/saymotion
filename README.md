# Saymotion

**Talk to a motion-graphics app and watch it animate.**

Saymotion is a voice agent for [EffectCraft](https://github.com/storytold/effectcraft), the open-source,
After Effects-style compositor. You say *"make the title pop in with a little overshoot"*; Saymotion
turns that into real engine commands (layers, keyframes, effects), renders a preview, and answers you out loud.

![Saymotion demo: a title card built by voice requests](docs/saymotion-demo.gif)

The animation above was built and rendered end to end by CI on every push: the real EffectCraft engine, driven
through Saymotion's agent and safety layer. See the [demo transcript](docs/transcript.md).

## How it works

```
 you speak ──► Gemini (speech → text) ──► agent loop ──► EffectCraft MCP server ──► rendered frame
                                            ▲   │            (confined to one folder)        │
                                            │   └─ allow-listed tool calls ─────────────────┘
                                            └──── tool results + the rendered image ◄─────────
 spoken reply ◄── text-to-speech ◄── short answer
```

* **Engine:** `effectcraft-cli mcp` speaks the Model Context Protocol over stdio. Saymotion includes a small
  dependency-free MCP client (`saymotion/mcp_client.py`).
* **Brain:** Gemini with function calling. It sees only an allow-listed set of EffectCraft tools, its JSON
  schemas trimmed to what Gemini accepts, and it sees each rendered frame so it can check its own work.
* **Voice:** push-to-talk recording, transcription by Gemini, offline text-to-speech for replies.
  `--text` lets you type instead.

## Safety

* **Confined to one folder.** The engine always starts with `--automation-read-root` and
  `--automation-write-root` set to your Saymotion workspace, so EffectCraft itself refuses any file outside it.
* **Allow-listed tools.** No scripts, no UI clicking, no running or opening outside files, no preference changes,
  no plug-in or model downloads. Blocked calls are refused before they reach the engine (see `saymotion/tools.py`).
* **No secrets in the engine.** The engine process starts without any `*_KEY`, `*_TOKEN`, `*_SECRET` or password variables.
* **Window mode never launches anything.** `--window` drives the open EffectCraft window only. If it isn't
  open, Saymotion stops instead of starting it.
* **Bounded.** At most 24 tool steps per request, and errors go back to the model so it can correct itself.
* **Patched engine.** The engine is pinned to a tested commit and built with security updates for four known
  RustSec advisories in its dependencies (`url`, `serde_json`). CI runs `cargo audit` on every push.

## Install

1. **Engine:** install [Rust](https://rustup.rs), then run
   `scripts/install_engine.sh` (macOS/Linux) or `.\scripts\install_engine.ps1` (Windows). It builds
   `effectcraft-cli` from the pinned commit with the security updates. Add `--with-app` / `-WithApp` to also
   build the desktop app, so you can watch changes live with `saymotion --window`.
2. **Saymotion:** `pip install -e ".[voice]"`
3. **Gemini key:** get a free key at [aistudio.google.com](https://aistudio.google.com) and set `GEMINI_API_KEY`
   in your environment. Never paste it into a chat or commit it.

```sh
saymotion                       # talk (Enter to start, Enter to stop)
saymotion --text                # type instead
saymotion --window              # drive the open EffectCraft window (turn on its AI-agents setting)
saymotion --once "make a 3 second title that says Hello and fade it in"
```

Previews are saved to `~/Saymotion/previews`, and saved projects go to `~/Saymotion`.

## Develop

```sh
pip install -e ".[dev]"
pytest -q                                   # unit tests with a stand-in engine
EFFECTCRAFT_CLI=/path/to/effectcraft-cli pytest -q   # plus a smoke test against the real engine
python -m saymotion.demo --engine /path/to/effectcraft-cli --out demo-out   # the CI demo, no API key needed
```

## Status

Early prototype. EffectCraft itself is alpha software. It can't open After Effects project files, and its upstream
README says it isn't ready for production client work. Saymotion is the voice layer on top.

## Credits

[EffectCraft](https://github.com/storytold/effectcraft) by the EffectCraft contributors (MIT OR Apache-2.0).
Saymotion doesn't include or redistribute it; see [NOTICE](NOTICE). Saymotion is independent and not affiliated
with the ArtCraft team or Adobe.

Saymotion's own code: MIT, © 2026 Ishaan Bhatia.

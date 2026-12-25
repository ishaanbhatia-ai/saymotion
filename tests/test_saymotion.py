import json
import os
import sys
from pathlib import Path

import pytest

from saymotion.agent import Agent, Call, ScriptedBrain
from saymotion.mcp_client import EffectCraft, MCPError
from saymotion.tools import check_call, coerce_args, declarations

FAKE = str(Path(__file__).parent / "fake_engine.py")


class FakeEngine(EffectCraft):
    """Runs the fake server with Python but keeps the real command line, so confinement flags are checked."""

    def command(self):
        return [sys.executable, FAKE] + super().command()[1:]


@pytest.fixture
def engine(tmp_path, monkeypatch):
    log = tmp_path / "log.jsonl"
    monkeypatch.setenv("FAKE_LOG", str(log))
    monkeypatch.setenv("GEMINI_API_KEY", "should-not-leak")
    with FakeEngine("effectcraft-cli", tmp_path / "ws") as ec:
        yield ec, log


def entries(log):
    return [json.loads(x) for x in log.read_text().splitlines()]


def test_engine_is_confined_and_gets_no_secrets(engine, tmp_path):
    ec, log = engine
    first = entries(log)[0]
    ws = str((tmp_path / "ws").resolve())
    assert first["argv"][:5] == ["mcp", "--automation-read-root", ws, "--automation-write-root", ws] and "--headless" in first["argv"]
    assert "GEMINI_API_KEY" not in first["env_keys"]
    assert ec.server_info["name"] == "effectcraft" and len(ec.tools) == 5


def test_window_mode_never_launches_silently(tmp_path):
    cmd = EffectCraft("effectcraft-cli", tmp_path, mode="window").command()
    assert "--headless" not in cmd and cmd[-2:] == ["--when-closed", "error"]


def test_only_safe_tools_reach_the_model(engine):
    ec, _ = engine
    names = {d["name"] for d in declarations(ec.tools)}
    assert names == {"execute_command", "add_keyframe", "render_frame"}  # run_script and ui_click are hidden
    kf = next(d for d in declarations(ec.tools) if d["name"] == "add_keyframe")["parameters"]
    assert kf["properties"]["layer"]["type"] == "string"  # names or ids
    assert kf["properties"]["value"]["type"] == "string" and "additionalProperties" not in json.dumps(kf)


def test_blocked_calls_never_reach_the_engine(engine):
    ec, log = engine
    brain = ScriptedBrain([[Call("execute_command", {"command": "file.runScript", "params": {}}),
                            Call("run_script", {"code": "evil()"}),
                            Call("command_batch", {"steps": [{"id": "comp.new"}, {"id": "prefs.set"}]})]], "No.")
    res = Agent(ec, brain, log=lambda *_: None).ask("do bad things")
    assert [a["ok"] for a in res.actions] == [False, False, False]
    called = [e for e in entries(log) if e.get("method") == "tools/call"]
    assert called == []
    assert check_call("execute_command", {"command": "comp.new"}) is None
    assert check_call("execute_command", {"command": "script.run"}) and check_call("execute_command", {"command": "file.open"})


def test_agent_runs_calls_saves_frames_and_recovers_from_errors(engine):
    ec, log = engine
    brain = ScriptedBrain([
        [Call("execute_command", {"command": "boom"})],
        [Call("add_keyframe", {"layer": "2", "path": "transform/scale", "keys": [{"time": 0, "value": "[0,0]"}, {"time": 0.5, "value": "100"}]})],
        [Call("render_frame", {"time": 1})],
    ], "Title pops in now.")
    res = Agent(ec, brain, log=lambda *_: None).ask("pop the title in")
    assert res.reply == "Title pops in now." and [a["ok"] for a in res.actions] == [False, True, True]
    sent = [e["params"]["arguments"] for e in entries(log) if e.get("method") == "tools/call"]
    assert sent[1]["layer"] == 2 and sent[1]["keys"][0]["value"] == [0, 0] and sent[1]["keys"][1]["value"] == 100
    assert len(res.frames) == 1 and res.frames[0].read_bytes().startswith(b"\x89PNG")
    assert "unknown command boom" in res.actions[0]["result"]


def test_step_limit(engine):
    ec, _ = engine
    brain = ScriptedBrain([[Call("render_frame", {"time": 0})]] * 100)
    res = Agent(ec, brain, log=lambda *_: None).ask("loop forever")
    assert "stopped after many steps" in res.reply and len(res.actions) == 24


def test_coerce_keeps_names_and_text():
    out = coerce_args({"layer": "Title", "value": "Hello", "text": "[not json", "comp": "3", "keys": [{"value": "[1,2]"}]})
    assert out == {"layer": "Title", "value": "Hello", "text": "[not json", "comp": 3, "keys": [{"value": [1, 2]}]}


def test_engine_crash_is_reported(tmp_path):
    ec = EffectCraft(sys.executable, tmp_path)
    ec.command = lambda: [sys.executable, "-c", "import sys; sys.exit(3)"]
    with pytest.raises(MCPError):
        ec.start()


@pytest.mark.skipif(not os.environ.get("EFFECTCRAFT_CLI"), reason="needs a real engine (CI builds one)")
def test_real_engine_smoke(tmp_path):
    with EffectCraft(os.environ["EFFECTCRAFT_CLI"], tmp_path) as ec:
        names = {t["name"] for t in ec.tools}
        assert {"execute_command", "add_keyframe", "render_frame"} <= names
        assert not ec.call("execute_command", {"command": "comp.new", "params": {"name": "T", "width": 64, "height": 64}}).is_error
        r = ec.call("render_frame", {"time": 0, "max_side": 64})
        assert r.images and r.images[0].startswith(b"\x89PNG")


def test_relative_engine_path_is_made_absolute(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    cmd = EffectCraft("engine/target/release/effectcraft-cli", tmp_path / "ws").command()
    assert cmd[0] == str((tmp_path / "engine/target/release/effectcraft-cli").resolve())
    assert EffectCraft("effectcraft-cli", tmp_path / "ws").command()[0] == "effectcraft-cli"  # bare names still use PATH

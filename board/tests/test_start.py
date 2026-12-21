"""起動の部品: コマンドの組み立てと値の検査(tmux や起動スクリプトは動かさない。runner は偽物)。"""
from __future__ import annotations

import subprocess

import pytest

import start


class FakeRunner:
    def __init__(self, has_session: bool = True, code: int = 0, stdout: str = ""):
        self.calls, self.has_session, self.code, self.stdout = [], has_session, code, stdout

    def __call__(self, cmd, **kw):
        self.calls.append(cmd)
        if cmd[:2] == ["tmux", "has-session"]:
            return subprocess.CompletedProcess(cmd, 0 if self.has_session else 1, "", "")
        return subprocess.CompletedProcess(cmd, self.code, self.stdout, "")


def test_hub_opens_a_window_named_hub_in_the_projects_session_with_the_hub_name():
    runner = FakeRunner(has_session=True)
    conf = {"path": "/work/demo", "hub": "demo hub", "tmux_session": "demo", "hub_script": "/opt/bin/demo-hub.sh"}

    result = start.TmuxLauncher(runner, which=lambda p: p).start_hub(start.hub_plan("demo", conf))

    assert result.ok is True
    assert runner.calls[-1] == ["tmux", "new-window", "-d", "-t", "=demo:", "-n", "hub", "-c", "/work/demo",
                                "-e", "HUB_SESSION_NO_ATTACH=1", "-e", "PARALLEL_SESSION=demo",
                                "/opt/bin/demo-hub.sh", "--name", "demo hub"]


def test_hub_creates_the_session_when_missing_and_prefers_hub_command():
    runner = FakeRunner(has_session=False)
    conf = {"path": "/work/demo", "hub": "demo_hub", "hub_script": "/opt/bin/demo-hub.sh",
            "hub_command": ["/opt/bin/other-hub", "--model", "opus"]}

    start.TmuxLauncher(runner, which=lambda p: p).start_hub(start.hub_plan("demo", conf))

    assert runner.calls[-1] == ["tmux", "new-session", "-d", "-s", "demo", "-n", "hub", "-c", "/work/demo",
                                "-e", "HUB_SESSION_NO_ATTACH=1", "-e", "PARALLEL_SESSION=demo",
                                "/opt/bin/other-hub", "--model", "opus", "--name", "demo_hub"]


def test_hub_plan_refuses_without_script_or_name():
    with pytest.raises(ValueError, match="起動スクリプトが無い"):
        start.hub_plan("demo", {"hub": "demo_hub"})
    with pytest.raises(ValueError, match="hub の名前"):
        start.hub_plan("demo", {"hub_script": "/opt/bin/demo-hub.sh"})
    with pytest.raises(ValueError, match="tmux"):
        start.hub_plan("demo", {"hub": "h", "hub_script": "/x", "tmux_session": "a:b"})


def test_long_wrapper_output_is_cut_to_the_tail():
    out = "\n".join(f"line {i}" for i in range(100))

    assert start.tail(out).splitlines() == [f"line {i}" for i in range(80, 100)]


@pytest.mark.parametrize("conf", [
    {"hub": "x;", "hub_script": "/opt/bin/h"},
    {"hub": "#{pane_id}", "hub_script": "/opt/bin/h"},
    {"hub": "h", "hub_command": ["/opt/bin/h", ";", "kill-server"]},
    {"hub": "h", "hub_script": "/opt/bin/h", "path": "/work/#(touch x)"},
    {"hub": "a\tb", "hub_script": "/opt/bin/h"},
])
def test_hub_plan_refuses_values_tmux_would_read_as_commands_or_formats(conf):
    with pytest.raises(ValueError):
        start.hub_plan("demo", conf)


def test_hub_with_a_script_that_cannot_run_is_not_started():
    runner = FakeRunner()
    conf = {"path": "/work/demo", "hub": "demo_hub", "hub_script": "/opt/bin/demo-hub.sh"}

    result = start.TmuxLauncher(runner, which=lambda p: None).start_hub(start.hub_plan("demo", conf))

    assert (result.ok, result.settled) == (False, True)
    assert "動かせない" in result.output
    assert runner.calls == []


# ---- #34 R9: 窓 hub であると分かるよう、セッション名を渡す ----

def _hub_conf() -> dict:
    return {"path": "/work/dev-flow", "hub": "dev-flow-board-hub", "tmux_session": "dev-flow-board",
            "hub_script": "/opt/bin/dev-flow-hub.sh"}


def test_R9_1_an_existing_session_gets_a_hub_window_with_the_session_name():
    runner = FakeRunner(has_session=True)

    start.TmuxLauncher(runner, which=lambda p: p).start_hub(start.hub_plan("dev-flow", _hub_conf()))

    cmd = runner.calls[-1]
    assert cmd[:7] == ["tmux", "new-window", "-d", "-t", "=dev-flow-board:", "-n", "hub"]
    assert ("-e", "PARALLEL_SESSION=dev-flow-board") in list(zip(cmd, cmd[1:]))


def test_R9_2_a_missing_session_is_created_with_the_session_name_too():
    runner = FakeRunner(has_session=False)

    start.TmuxLauncher(runner, which=lambda p: p).start_hub(start.hub_plan("dev-flow", _hub_conf()))

    cmd = runner.calls[-1]
    assert cmd[:7] == ["tmux", "new-session", "-d", "-s", "dev-flow-board", "-n", "hub"]
    assert ("-e", "PARALLEL_SESSION=dev-flow-board") in list(zip(cmd, cmd[1:]))

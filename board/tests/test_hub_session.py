"""hub-session.py: 同じ名前の hub は開き直し、動いていれば止め、無いときだけ新しく始める。"""
from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path

_PATH = Path(__file__).resolve().parents[2] / "dev-flow" / "parallel" / "hub-session.py"
_spec = importlib.util.spec_from_file_location("hub_session", _PATH)
hs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(hs)

CWD = Path("/work/demo")
IN_HUB = hs.TmuxState(here=("demo", "hub"), session_exists=True, hub_panes=("zsh",))  # 窓 hub の中(その場で起動する)


ELSEWHERE_IN_TMUX = hs.TmuxState(here=("pixel", "main"))  # tmux の中の別の窓(動いている hub の窓へ移る側)


def _plan(name, args, home, **kw):
    """旧 plan() の形((argv か None, 説明))に直して見る。窓 hub の中で叩いた体にする。"""
    p = hs.plan(name, args, home, CWD, session="demo", tmux=kw.pop("tmux", IN_HUB), **kw)
    return (list(p.commands[-1]) if p.commands else None), p.note


def _transcript(home: Path, sid: str, titles: list[str], mtime: float) -> None:
    d = hs.project_dir(home, CWD)
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"{sid}.jsonl"
    lines = [json.dumps({"type": "user", "message": "x"})]
    lines += [json.dumps({"type": "custom-title", "customTitle": t, "sessionId": sid}) for t in titles]
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.utime(p, (mtime, mtime))


def _live(home: Path, name: str, pid: int, tmux: str | None = None) -> None:
    d = home / "sessions"
    d.mkdir(parents=True, exist_ok=True)
    data = {"pid": pid, "sessionId": "live", "name": name, **({"tmux": tmux} if tmux else {})}
    (d / f"{pid}.json").write_text(json.dumps(data), encoding="utf-8")


def test_project_dir_replaces_every_non_alphanumeric(tmp_path: Path):
    assert hs.project_dir(tmp_path, Path("/home/u/projects/ai_video-editor")).name == "-home-u-projects-ai-video-editor"


def test_the_newest_session_with_the_name_is_resumed(tmp_path: Path):
    _transcript(tmp_path, "old", ["demo-hub"], 100)
    _transcript(tmp_path, "new", ["demo-hub"], 200)
    _transcript(tmp_path, "other", ["demo-comments"], 300)

    cmd, _ = _plan("demo-hub", ["--agent", "hub", "--name", "demo-hub"], tmp_path)

    assert cmd == ["claude", "--resume", "new", "--agent", "hub"]


def test_a_session_renamed_away_is_not_picked(tmp_path: Path):
    _transcript(tmp_path, "renamed", ["demo-hub", "demo-hub-old"], 300)
    _transcript(tmp_path, "kept", ["demo-hub"], 100)

    cmd, _ = _plan("demo-hub", [], tmp_path)

    assert cmd == ["claude", "--resume", "kept"]


def test_without_a_session_a_new_one_is_named(tmp_path: Path):
    cmd, note = _plan("demo-hub", ["--model", "opus"], tmp_path)

    assert cmd == ["claude", "--name", "demo-hub", "--model", "opus"]
    assert "新しく" in note


def test_new_starts_fresh_even_when_one_exists(tmp_path: Path):
    _transcript(tmp_path, "old", ["demo-hub"], 100)

    cmd, _ = _plan("demo-hub", ["--new"], tmp_path)

    assert cmd == ["claude", "--name", "demo-hub"]


def test_a_running_hub_is_not_started_again(tmp_path: Path):
    _transcript(tmp_path, "old", ["demo-hub"], 100)
    _live(tmp_path, "demo-hub", os.getpid())

    cmd, note = _plan("demo-hub", [], tmp_path)

    assert cmd is None
    assert "もう動いている" in note


def test_a_dead_session_file_does_not_count_as_running(tmp_path: Path):
    _live(tmp_path, "demo-hub", 2**22 + 12345)

    cmd, _ = _plan("demo-hub", [], tmp_path)

    assert cmd == ["claude", "--name", "demo-hub"]


def test_a_running_hub_in_tmux_is_switched_to_from_inside_tmux(tmp_path: Path):
    _live(tmp_path, "demo-hub", os.getpid(), tmux="pixel:@13.%13")

    cmd, note = _plan("demo-hub", [], tmp_path, tmux=ELSEWHERE_IN_TMUX, interactive=True)

    assert cmd == ["tmux", "select-window", "-t", "@13", ";", "select-pane", "-t", "%13",
                   ";", "switch-client", "-t", "=pixel"]
    assert "窓へ移る" in note


def test_a_running_hub_in_tmux_is_attached_to_from_a_plain_terminal(tmp_path: Path):
    _live(tmp_path, "demo-hub", os.getpid(), tmux="pixel:@13.%13")

    cmd, _ = _plan("demo-hub", [], tmp_path, tmux=hs.TmuxState(), interactive=True)

    assert cmd == ["tmux", "select-window", "-t", "@13", ";", "select-pane", "-t", "%13",
                   ";", "attach-session", "-t", "=pixel"]


def test_no_attach_or_a_non_interactive_caller_only_stops(tmp_path: Path):
    _live(tmp_path, "demo-hub", os.getpid(), tmux="pixel:@13.%13")

    assert _plan("demo-hub", ["--no-attach"], tmp_path, tmux=ELSEWHERE_IN_TMUX, interactive=True)[0] is None
    assert _plan("demo-hub", [], tmp_path, tmux=ELSEWHERE_IN_TMUX, interactive=False)[0] is None


def test_a_running_hub_outside_tmux_only_says_where_it_is(tmp_path: Path):
    _live(tmp_path, "demo-hub", os.getpid())

    cmd, note = _plan("demo-hub", [], tmp_path, tmux=ELSEWHERE_IN_TMUX, interactive=True)

    assert cmd is None
    assert "tmux の外" in note


def test_an_odd_tmux_target_is_not_used(tmp_path: Path):
    _live(tmp_path, "demo-hub", os.getpid(), tmux="pixel:@13.%13;kill-server")

    assert _plan("demo-hub", [], tmp_path, tmux=ELSEWHERE_IN_TMUX, interactive=True)[0] is None


def test_no_attach_is_not_passed_to_claude(tmp_path: Path):
    cmd, _ = _plan("demo-hub", ["--no-attach"], tmp_path)

    assert cmd == ["claude", "--name", "demo-hub"]

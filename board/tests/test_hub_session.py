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


def _transcript(home: Path, sid: str, titles: list[str], mtime: float) -> None:
    d = hs.project_dir(home, CWD)
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"{sid}.jsonl"
    lines = [json.dumps({"type": "user", "message": "x"})]
    lines += [json.dumps({"type": "custom-title", "customTitle": t, "sessionId": sid}) for t in titles]
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.utime(p, (mtime, mtime))


def _live(home: Path, name: str, pid: int) -> None:
    d = home / "sessions"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{pid}.json").write_text(json.dumps({"pid": pid, "sessionId": "live", "name": name}), encoding="utf-8")


def test_project_dir_replaces_every_non_alphanumeric(tmp_path: Path):
    assert hs.project_dir(tmp_path, Path("/home/u/projects/ai_video-editor")).name == "-home-u-projects-ai-video-editor"


def test_the_newest_session_with_the_name_is_resumed(tmp_path: Path):
    _transcript(tmp_path, "old", ["demo-hub"], 100)
    _transcript(tmp_path, "new", ["demo-hub"], 200)
    _transcript(tmp_path, "other", ["demo-comments"], 300)

    cmd, _ = hs.plan("demo-hub", ["--agent", "hub", "--name", "demo-hub"], tmp_path, CWD)

    assert cmd == ["claude", "--resume", "new", "--agent", "hub"]


def test_a_session_renamed_away_is_not_picked(tmp_path: Path):
    _transcript(tmp_path, "renamed", ["demo-hub", "demo-hub-old"], 300)
    _transcript(tmp_path, "kept", ["demo-hub"], 100)

    cmd, _ = hs.plan("demo-hub", [], tmp_path, CWD)

    assert cmd == ["claude", "--resume", "kept"]


def test_without_a_session_a_new_one_is_named(tmp_path: Path):
    cmd, note = hs.plan("demo-hub", ["--model", "opus"], tmp_path, CWD)

    assert cmd == ["claude", "--name", "demo-hub", "--model", "opus"]
    assert "新しく" in note


def test_new_starts_fresh_even_when_one_exists(tmp_path: Path):
    _transcript(tmp_path, "old", ["demo-hub"], 100)

    cmd, _ = hs.plan("demo-hub", ["--new"], tmp_path, CWD)

    assert cmd == ["claude", "--name", "demo-hub"]


def test_a_running_hub_is_not_started_again(tmp_path: Path):
    _transcript(tmp_path, "old", ["demo-hub"], 100)
    _live(tmp_path, "demo-hub", os.getpid())

    cmd, note = hs.plan("demo-hub", [], tmp_path, CWD)

    assert cmd is None
    assert "もう動いている" in note


def test_a_dead_session_file_does_not_count_as_running(tmp_path: Path):
    _live(tmp_path, "demo-hub", 2**22 + 12345)

    cmd, _ = hs.plan("demo-hub", [], tmp_path, CWD)

    assert cmd == ["claude", "--name", "demo-hub"]

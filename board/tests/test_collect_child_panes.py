"""子の窓: プロジェクトの tmux の、hub 以外で claude が動いていて、まだセッションが無い窓だけを読む。"""
from __future__ import annotations

import subprocess
from pathlib import Path

import collect

LISTING = "\n".join([
    "demo\thub\t%1\tclaude\t/work/demo",
    "demo\t7\t%2\tclaude\t/work/demo/.claude/worktrees/7-export",
    "demo\t8\t%3\tclaude\t/work/demo/.claude/worktrees/8-print",
    "demo\t9\t%4\tbash\t/work/demo/.claude/worktrees/9-done",
    "demo-dev\t1\t%5\tclaude\t/work/demo/.claude/worktrees/10-other",  # 名前が前方一致するだけの別のもの
    "demo\t11\t%6\t2.1.351\t/work/demo/.claude/worktrees/11-native",
]) + "\n"


def _collector(tmp_path: Path, read: list[str]) -> collect.Collector:
    def reader(pane: str) -> str:
        read.append(pane)
        return f"表示 {pane}"

    return collect.Collector(tmp_path, "http://127.0.0.1:1/", sessions_dir=tmp_path, pane_reader=reader,
                             transcripts_dir=tmp_path)


def test_only_child_windows_running_claude_without_a_session_are_read(tmp_path, monkeypatch):
    calls = []

    def fake_run(args, **kw):
        calls.append(args)
        return subprocess.CompletedProcess(args, 0, stdout=LISTING, stderr="")

    monkeypatch.setattr(collect.subprocess, "run", fake_run)
    read: list[str] = []
    live = [{"alive": True, "cwd": "/work/demo/.claude/worktrees/8-print"}]

    got = _collector(tmp_path, read).child_panes({"demo": {"path": "/work/demo"}}, live)

    assert got == [{"project": "demo", "cwd": "/work/demo/.claude/worktrees/7-export", "pane": "表示 %2"},
                   {"project": "demo", "cwd": "/work/demo/.claude/worktrees/11-native", "pane": "表示 %6"}]
    assert read == ["%2", "%6"]
    assert calls == [calls[0]] and calls[0][:3] == ["tmux", "list-panes", "-a"]


def test_tmux_failing_or_missing_gives_nothing(tmp_path, monkeypatch):
    def broken(args, **kw):
        raise FileNotFoundError("tmux")

    monkeypatch.setattr(collect.subprocess, "run", broken)

    assert _collector(tmp_path, []).child_panes({"demo": {"path": "/work/demo"}}, []) == []


def test_without_a_pane_reader_nothing_is_run(tmp_path):
    c = collect.Collector(tmp_path, "http://127.0.0.1:1/", sessions_dir=tmp_path, transcripts_dir=tmp_path)

    assert c.child_panes({"demo": {}}, []) == []

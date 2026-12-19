"""hub を起動し直しても、hub が見つからないあいだも、前のセッションの返事を会話に出す。
board は hub のセッション(ID と作業フォルダ)を覚えておき、その会話記録から返事を読む。"""
from __future__ import annotations

import json
from pathlib import Path

from samples import NOW, inputs, session

import collect
import compose
import transcripts

HUB_CWD = "/work/demo"
PROJECTS = {"demo": {"hub": "demo_hub", "path": HUB_CWD}}


def _transcript(base: Path, sid: str, texts: list[tuple[str, str]]) -> None:
    d = base / transcripts.folder_name(HUB_CWD)
    d.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps({"type": "assistant", "timestamp": ts, "message": {"id": f"m{i}", "content": [{"type": "text", "text": t}]}})
             for i, (ts, t) in enumerate(texts)]
    (d / f"{sid}.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _collector(tmp_path: Path) -> collect.Collector:
    return collect.Collector(tmp_path / "devflow", "http://127.0.0.1:1/", sessions_dir=tmp_path / "none",
                             transcripts_dir=tmp_path / "tr")


def test_the_hub_session_is_remembered_and_read_after_it_stops(tmp_path: Path):
    _transcript(tmp_path / "tr", "old-sid", [("2026-09-01T10:00:00+00:00", "前の hub の返事")])
    c = _collector(tmp_path)

    c.hub_said(PROJECTS, [session("demo_hub", HUB_CWD, sid="old-sid")])  # 動いているあいだに覚える
    after = c.hub_said(PROJECTS, [])  # 止まったあと

    assert [u["text"] for u in after["demo"]] == ["前の hub の返事"]
    assert collect.Collector(tmp_path / "devflow", "http://127.0.0.1:1/", sessions_dir=tmp_path / "none",
                             transcripts_dir=tmp_path / "tr").hub_said(PROJECTS, [])["demo"]  # 起動し直しても覚えている


def test_the_live_hub_is_not_read_twice_and_only_a_few_are_kept(tmp_path: Path):
    c = _collector(tmp_path)
    for i in range(5):
        _transcript(tmp_path / "tr", f"sid-{i}", [(f"2026-09-0{i + 1}T10:00:00+00:00", f"返事 {i}")])
        c.hub_said(PROJECTS, [session("demo_hub", HUB_CWD, sid=f"sid-{i}")])

    now_live = c.hub_said(PROJECTS, [session("demo_hub", HUB_CWD, sid="sid-4")])

    assert [u["text"] for u in now_live["demo"]] == ["返事 2", "返事 3"]  # 動いている sid-4 は transcripts の側で読む


def test_a_broken_memory_file_does_not_stop_the_board(tmp_path: Path):
    c = _collector(tmp_path)
    (tmp_path / "devflow").mkdir(parents=True)
    (tmp_path / "devflow" / collect.HUB_MEMORY).write_text("{壊れた", encoding="utf-8")

    assert c.hub_said(PROJECTS, []) == {}


def test_the_hub_row_shows_past_replies_with_the_current_ones_in_time_order():
    data = inputs(projects=PROJECTS, sessions=[session("demo_hub", HUB_CWD)],
                  transcripts={"sid-demo_hub": [{"at": NOW - 30, "text": "いまの返事"}]},
                  hub_said={"demo": [{"at": NOW - 300, "text": "前の返事"}, {"at": NOW - 30, "text": "いまの返事"}]})

    row = compose.compose(data)["tabs"][0]["hub"]["row"]

    assert [t["text"] for t in row["talk"]] == ["前の返事", "いまの返事"]


def test_without_a_live_hub_the_past_replies_still_show():
    data = inputs(projects=PROJECTS, hub_said={"demo": [{"at": NOW - 300, "text": "前の返事"}]})

    row = compose.compose(data)["tabs"][0]["hub"]["row"]

    assert [t["text"] for t in row["talk"]] == ["前の返事"]

"""場面つきの一言: flow say --scene <場面> と、行の line の scene(pixel-agents #162)。"""
from __future__ import annotations

from pathlib import Path

import pytest

import flow
import persona
import records

ARGS = ["--project", "demo", "--topic", "24"]


@pytest.mark.parametrize("scene", ["stuck", "grill", "waiting", "work", "absent", "full"])
def test_say_records_the_scene(board_root: Path, scene: str):
    assert flow.main(["say", "--scene", scene, *ARGS, "--", "ちょっと詰まった、見てほしい"]) == 0

    [entry] = records.read(board_root, "demo", "24")
    assert (entry["kind"], entry["scene"], entry["text"]) == ("say", scene, "ちょっと詰まった、見てほしい")


def test_say_without_scene_is_unchanged(board_root: Path):
    assert flow.main(["say", *ARGS, "--", "テストを足したよ"]) == 0

    [entry] = records.read(board_root, "demo", "24")
    assert "scene" not in entry


@pytest.mark.parametrize("scene", ["Stuck", "busy", ""])
def test_unknown_scene_is_refused(board_root: Path, scene: str, capsys: pytest.CaptureFixture):
    assert flow.main(["say", "--scene", scene, *ARGS, "--", "x"]) == 2

    assert records.read(board_root, "demo", "24") == []
    assert "absent / stuck / full / grill / waiting / work" in capsys.readouterr().err


def test_line_carries_a_known_scene_only():
    say = {"kind": "say", "text": "質問票を出したよ", "stage": "plan"}
    assert persona.line_of([{**say, "scene": "grill"}]) == {"text": "質問票を出したよ", "stage": "plan", "scene": "grill"}
    assert persona.line_of([say]) == {"text": "質問票を出したよ", "stage": "plan"}
    assert persona.line_of([{**say, "scene": "busy"}]) == {"text": "質問票を出したよ", "stage": "plan"}
    assert persona.line_of([{**say, "scene": 3}]) == {"text": "質問票を出したよ", "stage": "plan"}


def test_line_carries_when_it_was_written_in_utc():
    import time
    from datetime import datetime

    ts = "2026-12-20T09:30:00"
    got = persona.line_of([{"kind": "say", "text": "x", "stage": None, "ts": ts}])
    assert got["at"].endswith("+00:00")
    assert datetime.fromisoformat(got["at"]).timestamp() == time.mktime(time.strptime(ts, "%Y-%m-%dT%H:%M:%S"))
    assert "at" not in persona.line_of([{"kind": "say", "text": "x", "ts": "broken"}])


def test_child_prompt_tells_when_to_write_scene_lines(tmp_path: Path):
    from test_parallel_persona import _dry, _prompt

    res = _dry(tmp_path, "cheerful:明るく前に進む")
    assert res.returncode == 0, res.stderr
    tail = _prompt(res.stdout)
    for scene in ("stuck", "grill", "waiting", "work"):
        assert f"flow say --scene {scene}" in tail

"""flow status(いまの調子 = 状態・気分・一言を記録する)。例の ID は docs/test-cases/10-status-feeling.md。"""
from __future__ import annotations

from pathlib import Path

import pytest

import flow
import records

ARGS = ["--project", "demo", "--topic", "10"]


def _last(root: Path) -> dict:
    return records.read(root, "demo", "10")[-1]


def test_r1_1_records_state_mood_and_note(board_root: Path):
    """R1-1: 状態・気分・一言を全部付けて記録できる。"""
    assert flow.main(["status", "ok", "--mood", "good", "--note", "テスト通った", *ARGS]) == 0

    last = _last(board_root)
    assert {k: last[k] for k in ("kind", "state", "mood", "note")} == {
        "kind": "status", "state": "ok", "mood": "good", "note": "テスト通った"}
    assert "ts" in last


def test_r1_2_state_only_leaves_mood_and_note_null(board_root: Path):
    """R1-2: 状態だけで記録でき、気分と一言は null(キーは在る)。"""
    assert flow.main(["status", "stuck", *ARGS]) == 0

    last = _last(board_root)
    assert last["state"] == "stuck"
    assert "mood" in last and last["mood"] is None
    assert "note" in last and last["note"] is None


@pytest.mark.parametrize("mood", ["unsure", "tired"])
def test_r1_3_every_mood_word_is_recorded(board_root: Path, mood: str):
    """R1-3: 気分は 3 語のどれでも記録できる。"""
    assert flow.main(["status", "ok", "--mood", mood, *ARGS]) == 0

    assert _last(board_root)["mood"] == mood


def test_r1_4_note_is_folded(board_root: Path):
    """R1-4: 一言は改行・制御文字を空白にし、空白を 1 つにまとめる。"""
    assert flow.main(["status", "ok", "--note", "あと\n  少し\x1b で", *ARGS]) == 0

    assert _last(board_root)["note"] == "あと 少し で"


def test_r1_5_blank_note_is_recorded_as_null(board_root: Path):
    """R1-5: 空白だけの一言は一言なし(null)。"""
    assert flow.main(["status", "ok", "--note", "   ", *ARGS]) == 0

    assert _last(board_root)["note"] is None


def test_r1_6_topic_project_and_by(board_root: Path, monkeypatch: pytest.MonkeyPatch):
    """R1-6: 題材とプロジェクトは他と同じ決め方で、BOARD_BY があれば by が付く。"""
    env = {"BOARD_ROOT": str(board_root), "BOARD_BY": "board-x"}
    assert flow.main(["status", "ok", "--project", "p", "--topic", "10"], env=env) == 0

    last = records.read(board_root, "p", "10")[-1]
    assert last["state"] == "ok" and last["by"] == "board-x"


def _count(root: Path) -> int:
    return len(records.read(root, "demo", "10"))


@pytest.mark.parametrize("argv", [["fine"], ["--mood", "good"]], ids=["R2-1 unknown state", "R2-2 no state"])
def test_r2_bad_state_is_refused(board_root: Path, argv: list[str]):
    """R2-1 / R2-2: 知らない状態・状態なしは断り(2)、記録を増やさない。"""
    assert flow.main(["status", *argv, *ARGS]) == 2

    assert _count(board_root) == 0


def test_r2_3_unknown_mood_is_refused(board_root: Path):
    """R2-3: 3 語以外の気分は断り(2)、記録を増やさない。"""
    assert flow.main(["status", "ok", "--mood", "happy", *ARGS]) == 2

    assert _count(board_root) == 0


def test_r2_4_note_of_exactly_60_chars_passes(board_root: Path):
    """R2-4: 60 字ちょうどの一言は通る。"""
    assert flow.main(["status", "ok", "--note", "あ" * 60, *ARGS]) == 0

    assert _last(board_root)["note"] == "あ" * 60


def test_r2_5_note_of_61_chars_is_refused(board_root: Path):
    """R2-5: 61 字の一言は断り(2)、記録を増やさない。"""
    assert flow.main(["status", "ok", "--note", "あ" * 61, *ARGS]) == 2

    assert _count(board_root) == 0


def test_r2_6_length_is_counted_after_folding(board_root: Path):
    """R2-6: まとめる前は 61 字を超えても、まとめて 60 字なら通る。"""
    assert flow.main(["status", "ok", "--note", "あ" * 30 + "     " + "あ" * 29, *ARGS]) == 0

    assert len(_last(board_root)["note"]) == 60

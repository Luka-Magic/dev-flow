"""同時に動かす子の数(プロジェクトごとの設定): board が書き、parallel.sh が読む。"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import slots


def test_count_is_written_to_the_projects_settings_file_and_read_back(board_root: Path):
    slots.write(board_root, "demo", 3)

    assert json.loads((board_root / "settings" / "demo.json").read_text())["max_children"] == 3
    assert slots.read(board_root, "demo") == 3
    assert slots.read(board_root, "other") is None


def test_writing_keeps_other_settings(board_root: Path):
    (board_root / "settings").mkdir()
    (board_root / "settings" / "demo.json").write_text('{"note": "x", "max_children": 1}')

    slots.write(board_root, "demo", 4)

    assert json.loads((board_root / "settings" / "demo.json").read_text()) == {"note": "x", "max_children": 4}


@pytest.mark.parametrize("value", [-1, 7, True, "3", 2.5, None])
def test_bad_counts_are_refused(board_root: Path, value):
    with pytest.raises(ValueError):
        slots.check(value, limit=6)


def test_broken_settings_file_reads_as_unset(board_root: Path):
    (board_root / "settings").mkdir()
    (board_root / "settings" / "demo.json").write_text("{broken")

    assert slots.read(board_root, "demo") is None

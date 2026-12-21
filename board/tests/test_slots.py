"""同時に動かす子の数(プロジェクトごとの設定): board が書き、parallel.sh が読む。"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

import slots


def test_count_is_written_to_the_projects_settings_file_and_read_back(board_root: Path):
    slots.write(board_root, "demo", 3)

    assert json.loads((board_root / "settings" / "demo.json").read_text())["max_children_dev"] == 3
    assert slots.read(board_root, "demo") == 3
    assert slots.read(board_root, "other") is None


def test_writing_keeps_other_settings(board_root: Path):
    (board_root / "settings").mkdir()
    (board_root / "settings" / "demo.json").write_text('{"note": "x", "max_children": 1}')

    slots.write(board_root, "demo", 4)

    assert json.loads((board_root / "settings" / "demo.json").read_text()) == {"note": "x", "max_children_dev": 4}


@pytest.mark.parametrize("value", [-1, 7, True, "3", 2.5, None])
def test_bad_counts_are_refused(board_root: Path, value):
    with pytest.raises(ValueError):
        slots.check(value, limit=6)


def test_broken_settings_file_reads_as_unset(board_root: Path):
    (board_root / "settings").mkdir()
    (board_root / "settings" / "demo.json").write_text("{broken")

    assert slots.read(board_root, "demo") is None


def _wrapper(tmp_path: Path, out: str = "4（PARALLEL_MAX）\n", code: int = 0) -> tuple:
    path = tmp_path / "demo-parallel.sh"
    path.write_text("#!/bin/sh\n")
    calls: list = []

    def run(argv, **kw):
        calls.append((argv, kw["env"]["BOARD_ROOT"]))
        return subprocess.CompletedProcess(argv, code, stdout=out, stderr="")
    return str(path), calls, run


def test_wrapper_default_is_read_with_max_once_and_remembered(board_root: Path, tmp_path: Path):
    path, calls, run = _wrapper(tmp_path)
    defaults = slots.WrapperDefaults(board_root, run=run)

    assert defaults.get(path) == 4
    assert defaults.get(path) == 4
    assert calls == [([path, "--max"], str(board_root))]


@pytest.mark.parametrize("out,code", [("", 0), ("知らない\n", 0), ("4\n", 1)])
def test_unreadable_wrapper_default_is_none(board_root: Path, tmp_path: Path, out: str, code: int):
    path, _, run = _wrapper(tmp_path, out, code)

    assert slots.WrapperDefaults(board_root, run=run).get(path) is None


def test_missing_wrapper_is_not_run(board_root: Path, tmp_path: Path):
    _, calls, run = _wrapper(tmp_path)

    assert slots.WrapperDefaults(board_root, run=run).get(str(tmp_path / "none.sh")) is None
    assert calls == []


def test_broken_new_dev_key_falls_back_to_the_old_key_like_parallel_sh(board_root: Path):
    (board_root / "settings").mkdir()
    (board_root / "settings" / "demo.json").write_text('{"max_children_dev": -1, "max_children": 4}')

    assert slots.read(board_root, "demo") == 4

"""R3・R4: 班ごとの枠を平らなキー max_children_<班> で読み書きする。"""
from __future__ import annotations

import json
from pathlib import Path

import slots
import teams


def _settings(root: Path, doc: dict | str | None) -> None:
    if doc is None:
        return
    (root / "settings").mkdir(exist_ok=True)
    (root / "settings" / "p.json").write_text(doc if isinstance(doc, str) else json.dumps(doc))


def _read_all(root: Path) -> dict:
    return {t: slots.read(root, "p", t) for t in teams.TEAMS}


def _after(root: Path) -> dict:
    return json.loads((root / "settings" / "p.json").read_text())


def test_r3_1_per_team_keys_are_read(board_root: Path):
    _settings(board_root, {"max_children_dev": 4, "max_children_design": 3})

    assert _read_all(board_root) == {"dev": 4, "design": 3, "research": None, "test": None, "docs": None}


def test_r3_2_old_key_counts_as_dev(board_root: Path):
    _settings(board_root, {"max_children": 6})

    assert _read_all(board_root) == {"dev": 6, "design": None, "research": None, "test": None, "docs": None}


def test_r3_3_new_key_wins_over_old_key(board_root: Path):
    _settings(board_root, {"max_children": 6, "max_children_dev": 4})

    assert slots.read(board_root, "p", "dev") == 4


def test_r3_4_no_file_means_undecided_for_all(board_root: Path):
    assert _read_all(board_root) == {t: None for t in teams.TEAMS}


def test_r4_1_writing_dev_removes_old_key(board_root: Path):
    _settings(board_root, {"max_children": 3, "redeliver": False})

    slots.write(board_root, "p", 5, "dev")

    assert _after(board_root) == {"max_children_dev": 5, "redeliver": False}


def test_r4_2_writing_other_team_keeps_old_key(board_root: Path):
    _settings(board_root, {"max_children": 3})

    slots.write(board_root, "p", 2, "design")

    assert _after(board_root) == {"max_children": 3, "max_children_design": 2}


def test_r4_3_other_team_keys_are_kept(board_root: Path):
    _settings(board_root, {"max_children_dev": 5, "max_children_test": 2})

    slots.write(board_root, "p", 1, "docs")

    assert _after(board_root) == {"max_children_dev": 5, "max_children_test": 2, "max_children_docs": 1}

"""R1: flow team <班>(自分の班を記録する)。"""
from __future__ import annotations

from pathlib import Path

import flow
import records

ARGS = ["--project", "p", "--topic", "12"]


def test_r1_1_team_is_recorded(board_root: Path):
    assert flow.main(["team", "design", *ARGS]) == 0

    last = records.read(board_root, "p", "12")[-1]
    assert (last["kind"], last["team"]) == ("team", "design")


def test_r1_2_unknown_team_is_refused(board_root: Path, capsys):
    assert flow.main(["team", "sales", *ARGS]) == 1

    assert "sales" in capsys.readouterr().err
    assert records.read(board_root, "p", "12") == []


def test_r1_3_case_differences_are_refused(board_root: Path):
    flow.main(["step", "計画", *ARGS])
    before = len(records.read(board_root, "p", "12"))

    assert flow.main(["team", "Design", *ARGS]) == 1
    assert len(records.read(board_root, "p", "12")) == before


def test_r1_4_can_be_written_twice(board_root: Path):
    assert flow.main(["team", "research", *ARGS]) == 0
    assert flow.main(["team", "test", *ARGS]) == 0

    assert [x["team"] for x in records.read(board_root, "p", "12") if x["kind"] == "team"] == ["research", "test"]

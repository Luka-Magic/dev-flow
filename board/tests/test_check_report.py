"""PM が要件と照らした報告(flow report --check)は、子が先へ進んだ印にしない。"""
from __future__ import annotations

from pathlib import Path

import pytest
from samples import NOW, find_row, five, grill_topic, report, step, ts

import compose
import flow
import records

CHECK = "要件と照らした: 沿っている(board/rows.md)"


def _row(*lines: dict, **over) -> dict:
    data = five(records={("demo", "5"): [step("implement", issue=5), *lines]}, **over)
    return find_row(compose.compose(data), "demo", "5")


def test_check_option_marks_the_report(board_root: Path):
    assert flow.main(["report", CHECK, "--check", "--project", "demo", "--topic", "5"]) == 0

    [entry] = records.read(board_root, "demo", "5")
    assert (entry["kind"], entry["text"], entry["check"]) == ("report", CHECK, True)


def test_a_report_without_the_option_has_no_mark(board_root: Path):
    assert flow.main(["report", "進んだ", "--project", "demo", "--topic", "5"]) == 0

    [entry] = records.read(board_root, "demo", "5")
    assert "check" not in entry


@pytest.mark.parametrize("extra, left", [({"check": True}, ["返事待ち: 詰まった"]), ({}, [])])
def test_only_the_childs_own_report_closes_stuck(extra: dict, left: list[str]):
    stuck = {"ts": ts(NOW - 60), "kind": "stuck", "text": "DB に入れない", "stuck_id": "s1"}

    row = _row(stuck, report(CHECK, ts(NOW - 30), **extra))

    assert [w["label"] for w in row["waiting"]] == left
    assert len(row["asks"]) == len(left)


@pytest.mark.parametrize("extra, count", [({"check": True}, 1), ({}, 0)])
def test_only_the_childs_own_report_means_the_answer_was_received(extra: dict, count: int):
    sheet = grill_topic("demo-5-export", issue=5, state="answered")

    row = _row(report(CHECK, ts(NOW - 300), **extra), grill={"topics": [sheet]},
               answer_files={"demo-5-export-round-1.json": NOW - 600})

    assert len(row["answers"]) == count


def test_the_check_is_shown_as_the_latest_report():
    assert CHECK in str(_row(report(CHECK, ts(NOW - 30), check=True))["latest"])

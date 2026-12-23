"""#57 R1・R2: 今日完了していない完了した行の history を短くする。"""
from __future__ import annotations

import pytest

from board_size_samples import (data, done, get_board, gh, grill_topic, old_lines, report, serve, short_row, stamps,
                                step, tokyo, write)
from samples import issue
from test_server import FakeCollector

pytestmark = pytest.mark.integration


class OtherCollector(FakeCollector):
    """プロジェクトの無い行(「その他」のタブ)の記録を渡す。記録のファイルからは作れないので、材料に直接入れる。"""

    def inputs(self) -> dict:
        return {**self.data, "records": {("", "memo"): old_lines()}}


def test_r1_1_keeps_newest_and_done_record(serve, board_root):
    write(board_root, old_lines())

    row = short_row(serve())

    assert row["status"] == "done"
    assert stamps(row) == ["12-20 report", "12-18 完了"]


def test_r1_2_one_item_when_newest_is_done_record(serve, board_root):
    write(board_root, [report("12-16"), report("12-17"), done("12-18")])

    row = short_row(serve())

    assert stamps(row) == ["12-18 完了"]


def test_r1_3_newest_only_when_no_done_record(serve, board_root):
    write(board_root, [report("12-18"), report("12-19"), report("12-20")])
    sheet = grill_topic("plan-7", state="done", project="pa", issue=7)

    row = short_row(serve(data(gh={}, grill={"topics": [sheet]})))

    assert row["status"] == "done"
    assert stamps(row) == ["12-20 report"]


def test_r1_4_newer_of_two_done_records(serve, board_root):
    write(board_root, [report("12-10"), done("12-12"), done("12-18"), report("12-20")])

    row = short_row(serve())

    assert stamps(row) == ["12-20 report", "12-18 完了"]


def test_r1_5_step_of_another_stage_is_not_a_done_record(serve, board_root):
    write(board_root, [report("12-10"), step("12-19", "implement"), report("12-20")])

    row = short_row(serve())

    assert row["status"] == "done"
    assert stamps(row) == ["12-20 report"]


def test_r1_6_kept_items_are_unchanged(serve, board_root):
    write(board_root, old_lines())

    row = short_row(serve())

    assert row["history"] == [{"ts": "2026-12-20T10:00:00", "kind": "report", "text": "報告 12-20"},
                              {"ts": "2026-12-18T10:00:00", "kind": "step", "text": "段階: 完了"}]


def test_r1_7_applies_to_the_other_tab(serve, board_root):
    collector = OtherCollector(data(gh={}))

    board = get_board(serve(collector))

    other = next(t for t in board["tabs"] if t["project"] is None)
    row = other["rows"][0]
    assert stamps(row) == ["12-20 report", "12-18 完了"]
    assert row["history_short"] is True


def test_r2_1_flag_on_a_shortened_row(serve, board_root):
    write(board_root, old_lines())

    assert short_row(serve())["history_short"] is True


def test_r2_2_no_flag_when_the_two_items_are_all(serve, board_root):
    write(board_root, [done("12-18"), report("12-20")])

    row = short_row(serve())

    assert len(row["history"]) == 2
    assert "history_short" not in row


def test_r2_3_no_flag_on_a_single_item(serve, board_root):
    write(board_root, [done("12-18")])

    row = short_row(serve())

    assert len(row["history"]) == 1
    assert "history_short" not in row


def test_r2_4_empty_history_stays_empty(serve, board_root):
    sheet = grill_topic("plan-7", state="done", project="pa", issue=7)

    row = short_row(serve(data(grill={"topics": [sheet]})))

    assert row["status"] == "done"
    assert row["history"] == []
    assert "history_short" not in row


def test_r2_5_no_flag_on_an_active_row(serve, board_root):
    write(board_root, [step("12-10", "implement")] + [report("12-10", text=f"報告 {i}") for i in range(29)])

    row = short_row(serve(data(gh=gh(prs=[], issues=[issue(7)]))))

    assert row["status"] == "active"
    assert len(row["history"]) == 30
    assert "history_short" not in row

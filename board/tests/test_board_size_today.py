"""#57 R3: 今日完了した行は、history を全部返す。"""
from __future__ import annotations

import pytest

from samples import pr
from board_size_samples import (closed, data, gh, merged, old_lines, report, serve, short_row, stamps, tokyo,
                                write)

pytestmark = pytest.mark.integration

SHORT = ["12-20 report", "12-18 完了"]


def whole(row: dict, count: int = 4) -> None:
    assert len(row["history"]) == count
    assert "history_short" not in row


def test_r3_1_newest_record_is_today(serve, board_root):
    write(board_root, old_lines() + [report("12-23", "00:10:00")])

    whole(short_row(serve()), 5)


def test_r3_2_yesterday_2359_is_not_today(serve, board_root):
    write(board_root, old_lines() + [report("12-22", "23:59:00")])

    row = short_row(serve())

    assert [h["ts"] for h in row["history"]] == ["2026-12-22T23:59:00", "2026-12-18T10:00:00"]
    assert stamps(row) == ["12-22 report", "12-18 完了"]
    assert row["history_short"] is True


def test_r3_3_pr_merged_today_in_local_time(serve, board_root):
    write(board_root, old_lines())

    whole(short_row(serve(data(gh=gh(prs=[merged(at="2026-12-22T15:30:00Z")])))))


def test_r3_4_pr_merged_yesterday_in_local_time(serve, board_root):
    write(board_root, old_lines())

    row = short_row(serve(data(gh=gh(prs=[merged(at="2026-12-22T14:59:59Z")]))))

    assert stamps(row) == SHORT
    assert row["history_short"] is True


def test_r3_5_issue_closed_today(serve, board_root):
    write(board_root, old_lines())

    whole(short_row(serve(data(gh=gh(issues=[closed("2026-12-23T01:00:00Z")])))))


def test_r3_6_one_of_two_prs_merged_today(serve, board_root):
    write(board_root, old_lines())
    prs = [merged(70), merged(71, "2026-12-23T02:00:00Z")]

    whole(short_row(serve(data(gh=gh(prs=prs)))))


@pytest.mark.parametrize("change", ["missing", None, "abc"])
def test_r3_7_unreadable_merged_at_is_not_today(serve, board_root, change):
    write(board_root, old_lines())
    one = merged(at=change)
    if change == "missing":
        del one["mergedAt"]

    row = short_row(serve(data(gh=gh(prs=[one]))))  # short_row は 200 も確かめる

    assert stamps(row) == SHORT
    assert row["history_short"] is True


def test_r3_8_unreadable_closed_at_is_not_today(serve, board_root):
    write(board_root, old_lines())

    row = short_row(serve(data(gh=gh(issues=[closed("abc")]))))

    assert stamps(row) == SHORT
    assert row["history_short"] is True


@pytest.mark.parametrize("topic, head", [("fix-readme", "chore/fix-readme"), ("pr-9", "patch-1")])
def test_pr_of_a_row_without_issue_number_merged_today(serve, board_root, topic, head):
    """番号の無い行の PR(ブランチ名が題材のキー / `pr-<n>` の題材)も、今日のマージなら全部返す。"""
    write(board_root, old_lines(), topic=topic)
    one = {**pr(9, head, state="MERGED"), "mergedAt": "2026-12-23T02:00:00Z"}

    row = short_row(serve(data(gh=gh(prs=[one], issues=[]))), topic)

    assert row["status"] == "done"
    whole(row)


def test_unrelated_pr_without_issue_number_does_not_count(serve, board_root):
    write(board_root, old_lines(), topic="memo")
    one = {**pr(9, "patch-1", state="MERGED"), "mergedAt": "2026-12-23T02:00:00Z"}

    row = short_row(serve(data(gh=gh(prs=[one], issues=[]), grill={"topics": []})), "memo")

    assert row["status"] == "done"
    assert row["history_short"] is True

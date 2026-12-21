"""CI の赤(R3): 開いている PR の CI が失敗のまま 30 分以上なら 1 件。"""
from __future__ import annotations

import pytest
from samples import PR_9, check, child, find_row, step, with_pr

import compose


def _row(data: dict) -> dict:
    return find_row(compose.compose(data), "demo", "5")


def _reds(row: dict) -> list[str]:
    return [w["what"] for w in row["waiting"] if w["what"].startswith("CI が赤い")]


def test_r3_1_forty_five_red_minutes_adds_one_item_with_the_pr_url():
    [item] = _row(with_pr(check("FAILURE", 45 * 60)))["waiting"]

    assert (item["what"], item["label"], item["url"]) == ("CI が赤い(45m)", "知らせ: CI が赤い(45m)", PR_9)
    assert set(item) == {"what", "label", "url", "title"}


def test_r3_2_exactly_thirty_minutes_is_shown():
    assert _reds(_row(with_pr(check("FAILURE", 30 * 60)))) == ["CI が赤い(30m)"]


def test_r3_3_twenty_nine_minutes_fifty_nine_seconds_is_not_shown():
    assert _reds(_row(with_pr(check("FAILURE", 29 * 60 + 59)))) == []


def test_r3_4_counts_from_the_earliest_failed_check():
    data = with_pr(check("FAILURE", 10 * 60), check("FAILURE", 50 * 60), check("SUCCESS", 2 * 3600))

    assert _reds(_row(data)) == ["CI が赤い(50m)"]


@pytest.mark.parametrize("broken", [{}, {"completedAt": "いつか"}, {"completedAt": None}, {"completedAt": 12},
                                    {"completedAt": "0001-01-01T00:00:00Z"}])
def test_r3_5_an_unreadable_start_is_shown_without_a_time(broken: dict):
    row = _row(with_pr({**check("FAILURE"), **broken}))

    assert [(w["what"], w["label"], w["url"]) for w in row["waiting"]] == [("CI が赤い", "知らせ: CI が赤い", PR_9)]


def test_r3_6_green_is_not_shown():
    assert _reds(_row(with_pr(check("SUCCESS", 2 * 3600)))) == []


def test_r3_7_running_without_a_failure_is_not_shown():
    assert _reds(_row(with_pr(check("", status="IN_PROGRESS"), check("SUCCESS", 2 * 3600)))) == []


@pytest.mark.parametrize("state", ["MERGED", "CLOSED"])
def test_r3_8_merged_or_closed_prs_are_not_looked_at(state: str):
    assert _reds(_row(with_pr(check("FAILURE", 2 * 3600), state=state))) == []


def test_r3_9_a_done_row_has_no_red_ci():
    data = with_pr(check("FAILURE", 2 * 3600), records={("demo", "5"): [step("done", issue=5)]})

    row = _row(data)

    assert (row["status"], _reds(row)) == ("done", [])


def test_r3_10_turning_green_makes_it_disappear_without_writing_records():
    records = {("demo", "5"): [step("implement", issue=5)]}
    before = len(records[("demo", "5")])
    assert _reds(_row(with_pr(check("FAILURE", 45 * 60), records=records)))

    assert _reds(_row(with_pr(check("SUCCESS", 60), records=records))) == []
    assert len(records[("demo", "5")]) == before


def test_r3_11_an_idle_session_does_not_turn_into_waiting():
    row = _row(with_pr(check("FAILURE", 45 * 60), sessions=[child(status="idle")]))

    assert _reds(row)
    assert row["session"]["state"] == "idle"


def test_r3_4_two_red_prs_make_one_item_for_the_longer_one():
    data = with_pr(check("FAILURE", 40 * 60))
    first = data["gh"]["demo"]["prs"][0]
    second = {**first, "number": 10, "url": "https://github.com/o/r/pull/10",
              "statusCheckRollup": [check("FAILURE", 90 * 60)]}
    both = {**data, "gh": {"demo": {**data["gh"]["demo"], "prs": [first, second]}}}

    assert [(w["what"], w["url"]) for w in _row(both)["waiting"]] == [("CI が赤い(1h)", second["url"])]

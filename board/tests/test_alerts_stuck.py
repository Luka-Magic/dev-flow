"""止まり(R2): 動いているのに 10 分以上出力が無ければ、返事待ちの欄に 1 件。"""
from __future__ import annotations

from samples import child, find_row, five, session, silent, step

import compose


def _row(seconds: float, **over) -> dict:
    data = five(**{"sessions": [child()], "activity": silent(seconds), **over})
    return find_row(compose.compose(data), "demo", "5")


def _stalls(row: dict) -> list[str]:
    return [w["what"] for w in row["waiting"] if w["what"].startswith("止まっているかも")]


def test_r2_1_twelve_silent_minutes_adds_one_item():
    [item] = _row(12 * 60)["waiting"]

    what = "止まっているかも(出力なし 12m)"
    assert (item["what"], item["label"], item["url"]) == (what, f"知らせ: {what}", None)
    assert set(item) == {"what", "label", "url", "title"}


def test_r2_2_exactly_ten_minutes_is_shown():
    assert _stalls(_row(600)) == ["止まっているかも(出力なし 10m)"]


def test_r2_3_nine_minutes_fifty_nine_seconds_is_not_shown():
    assert _stalls(_row(9 * 60 + 59)) == []


def test_r2_4_the_time_is_written_like_the_rest_of_the_screen():
    assert _stalls(_row(135 * 60)) == ["止まっているかも(出力なし 2h)"]


def test_r2_5_an_idle_session_is_not_stuck():
    assert _stalls(_row(30 * 60, sessions=[child(status="idle")])) == []


def test_r2_6_output_makes_it_disappear_without_writing_records():
    records = {("demo", "5"): [step("implement", issue=5)]}
    before = len(records[("demo", "5")])
    assert _stalls(_row(12 * 60, records=records))

    assert _stalls(_row(60, records=records)) == []
    assert len(records[("demo", "5")]) == before


def test_r2_7_a_done_row_has_no_stall():
    row = _row(20 * 60, records={("demo", "5"): [step("done", issue=5)]})

    assert (row["status"], _stalls(row)) == ("done", [])


def test_r2_8_the_hub_row_shows_it_too():
    hub = session("demo_hub", "/work/demo", status="busy", minutes_ago=60)
    data = five(sessions=[hub], activity=silent(15 * 60, "sid-demo_hub"))

    row = compose.compose(data)["tabs"][0]["hub"]["row"]

    assert [w["what"] for w in row["waiting"]] == ["止まっているかも(出力なし 15m)"]


def test_r2_9_the_session_stays_working():
    row = _row(12 * 60)

    assert row["session"]["state"] == "working"
    assert "Waiting" not in row["session"]["label"]

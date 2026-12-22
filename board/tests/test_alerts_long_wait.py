"""返事待ちの長居(R4): 起点から 3 時間以上の返事待ちは、what と label の後ろに「・<時間> 待ち」。"""
from __future__ import annotations

import os
from pathlib import Path

import pytest
from samples import NOW, find_row, five, grill_topic, step, ts

import briefs
import compose

HOUR = 3600


def _sheet(age: float | None = None, **over) -> dict:
    """#5 の回答待ちの質問票(3 問)。age は updated_at が何秒前か。"""
    stamp = {} if age is None else {"updated_at": ts(NOW - age)}
    return {**grill_topic("demo-5-export", issue=5, kind="計画"), "question_count": 3, **stamp, **over}


def _data(*sheets: dict, **over) -> dict:
    return five(**{"grill": {"topics": list(sheets)}, **over})


def _waiting(data: dict) -> list[dict]:
    return find_row(compose.compose(data), "demo", "5")["waiting"]


def test_r4_1_a_sheet_counts_from_its_updated_at():
    [item] = _waiting(_data(_sheet(4 * HOUR)))

    assert item["what"] == "計画の質問票(3 問)・4h 待ち"
    assert item["label"] == "返事待ち: 計画の質問票(3 問)・4h 待ち"


def test_r4_2_exactly_three_hours_gets_the_suffix():
    assert [w["what"] for w in _waiting(_data(_sheet(3 * HOUR)))] == ["計画の質問票(3 問)・3h 待ち"]


def test_r4_3_two_hours_fifty_nine_minutes_is_left_as_it_is():
    assert [w["what"] for w in _waiting(_data(_sheet(3 * HOUR - 60)))] == ["計画の質問票(3 問)"]


def _ask(ask_id: str, age: float) -> dict:
    return {"ts": ts(NOW - age), "kind": "ask", "ask_id": ask_id, "text": "色は", "options": [], "recommend": None}


def _records(*lines: dict) -> dict:
    return five(records={("demo", "5"): [step("implement", issue=5), *lines]})


def test_r4_4_asks_count_from_the_oldest_one():
    data = _records(_ask("a1", HOUR), _ask("a2", 5 * HOUR))

    assert [w["what"] for w in _waiting(data)] == ["確認 2 件・5h 待ち"]


def test_r4_5_stuck_counts_from_its_record():
    data = _records({"ts": ts(NOW - 26 * HOUR), "kind": "stuck", "text": "DB に入れない", "stuck_id": "s1"})

    [item] = _waiting(data)

    assert item["what"] == "詰まった・1d 待ち"


def test_r4_6_a_draft_counts_from_its_record():
    data = _records({"ts": ts(NOW - 6 * HOUR), "kind": "pr_draft", "draft_id": "d1", "title": "feat: x", "body": "",
                     "issue": 5})

    [item] = _waiting(data)

    assert item["what"] == "PR 案・6h 待ち"


def test_r4_7_a_brief_counts_from_the_page_file_time(tmp_path: Path):
    page = tmp_path / "20261222-plan-5-export.html"
    page.write_text('<title>#5</title><div data-topic="plan-5-export" data-round="1"></div>', encoding="utf-8")
    os.utime(page, (NOW - 3 * HOUR - 600,) * 2)
    data = five(worktrees={"demo": ["5-export"]}, briefs=briefs.scan(tmp_path))

    [item] = _waiting(data)

    assert item["what"] == "実装前の説明・3h 待ち"


def test_r4_8_the_number_of_items_does_not_change():
    fresh = _waiting(_data(_sheet(60)))
    old = _waiting(_data(_sheet(4 * HOUR)))

    assert len(old) == len(fresh) == 1


@pytest.mark.parametrize("stamp", [{}, {"updated_at": None}, {"updated_at": ""}, {"updated_at": "昨日"},
                                   {"updated_at": 1_000}])
def test_r4_9_an_unreadable_start_leaves_the_item_as_it_is(stamp: dict):
    sheet = {k: v for k, v in _sheet().items() if k != "updated_at"}

    [item] = _waiting(_data({**sheet, **stamp}))

    assert (item["what"], item["label"]) == ("計画の質問票(3 問)", "返事待ち: 計画の質問票(3 問)")


def test_r4_10_answering_removes_it_without_writing_records():
    records = {("demo", "5"): [step("implement", issue=5)]}
    before = len(records[("demo", "5")])
    assert _waiting(_data(_sheet(4 * HOUR), records=records))

    answered = _data(_sheet(4 * HOUR, state="answered"), records=records)

    assert _waiting(answered) == []
    assert len(records[("demo", "5")]) == before


def test_r4_11_the_hub_row_gets_it_too():
    data = five(records={("demo", "_hub"): [_ask("h1", 4 * HOUR)]})

    row = compose.compose(data)["tabs"][0]["hub"]["row"]

    assert [w["what"] for w in row["waiting"]] == ["確認 1 件・4h 待ち"]

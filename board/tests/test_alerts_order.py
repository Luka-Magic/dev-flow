"""並び(R5): 答えるもの → 止まり → CI の赤。"""
from __future__ import annotations

from samples import NOW, check, child, find_row, grill_topic, silent, step, ts, with_pr

import compose

HOUR = 3600


def _ask(age: float = 60) -> dict:
    return {"ts": ts(NOW - age), "kind": "ask", "ask_id": "a1", "text": "色は", "options": [], "recommend": None}


def _whats(*lines: dict, **over) -> list[str]:
    data = with_pr(check("FAILURE", HOUR), records={("demo", "5"): [step("implement", issue=5), *lines]},
                   sessions=[child()], activity=silent(20 * 60), **over)
    return [w["what"] for w in find_row(compose.compose(data), "demo", "5")["waiting"]]


def test_r5_1_answers_first_then_the_stall_then_red_ci():
    assert _whats(_ask()) == ["確認 1 件", "止まっているかも(出力なし 20m)", "CI が赤い(1h)"]


def test_r5_2_stall_comes_before_red_ci():
    assert _whats() == ["止まっているかも(出力なし 20m)", "CI が赤い(1h)"]


def test_r5_3_the_order_among_answers_is_unchanged():
    old = 4 * HOUR
    sheet = {**grill_topic("demo-5-export", issue=5), "updated_at": ts(NOW - old)}
    stuck = {"ts": ts(NOW - old), "kind": "stuck", "text": "DB に入れない", "stuck_id": "s1"}

    got = _whats(stuck, _ask(old), grill={"topics": [sheet]})

    assert got[:3] == ["計画の質問票・4h 待ち", "確認 1 件・4h 待ち", "詰まった・4h 待ち"]


def test_r5_1_an_undelivered_answer_also_comes_before_the_alerts():
    sheet = grill_topic("demo-5-export", issue=5, state="answered")
    data = with_pr(check("FAILURE", HOUR), grill={"topics": [sheet]},
                   answer_files={"demo-5-export-round-1.json": NOW - 600})

    got = [w["what"] for w in find_row(compose.compose(data), "demo", "5")["waiting"]]

    assert got == ["回答が子に届いていない", "CI が赤い(1h)"]

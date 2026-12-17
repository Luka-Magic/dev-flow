"""送る欄は、相手のいる行(hub が動いている、子が動いている)にだけ出す。"""
from __future__ import annotations

from samples import find_row, inputs, issue, session, step

import compose


def test_send_box_only_where_a_session_runs():
    data = inputs(
        records={("demo", "7"): [step("implement", issue=7)], ("demo", "2"): [step("done", issue=2)]},
        gh={"demo": {"issues": [issue(7), issue(8), issue(2, state="CLOSED")], "prs": []}},
        sessions=[session("demo-7", "/work/demo/.claude/worktrees/7-export")],
    )

    board = compose.compose(data)

    assert find_row(board, "demo", "7")["can_send"] is True
    assert find_row(board, "demo", "8")["can_send"] is False   # 未着手
    assert find_row(board, "demo", "2")["can_send"] is False   # 完了


def test_hub_row_can_be_sent_to_only_while_the_hub_runs():
    running = compose.compose(inputs(sessions=[session("demo_hub", "/work/demo")]))
    absent = compose.compose(inputs())

    assert running["tabs"][0]["hub"]["row"]["can_send"] is True
    assert absent["tabs"][0]["hub"]["row"]["can_send"] is False

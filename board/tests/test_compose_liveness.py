"""表の行に、セッションのいましていること・送ったものの行方・子の起動中が出る(合成の通し)。"""
from __future__ import annotations

from samples import NOW, find_row, inputs, issue, session, step

import compose
from activity import match_key

CWD = "/work/demo/.claude/worktrees/7-export"


def _data(**over) -> dict:
    return inputs(records={("demo", "7"): over.pop("lines", [step("implement", issue=7)])},
                  gh={"demo": {"issues": [issue(7)], "prs": []}}, **over)


def test_a_working_child_shows_what_it_is_doing():
    data = _data(sessions=[session("demo-7", CWD, status="busy")],
                 activity={"sid-demo-7": {"last_at": NOW, "turn_at": NOW - 600, "doing": "コマンド: テストを流す",
                                          "doing_tool": "Bash", "received": []}})

    s = find_row(compose.compose(data), "demo", "7")["session"]

    assert (s["label"], s["detail"]) == ("Working 10m", "コマンド: テストを流す")


def test_what_the_user_sent_shows_whether_it_was_read():
    lines = [step("implement", issue=7),
             {"kind": "instruct", "deliver_id": "d1", "text": "止めて", "issue": 7},
             {"kind": "sent", "for": "d1", "to": "session", "delivered": True, "sent_at": NOW - 120,
              "text": "board: ユーザーからの指示: 止めて"}]
    data = _data(lines=lines, sessions=[session("demo-7", CWD, status="busy")],
                 activity={"sid-demo-7": {"last_at": NOW, "turn_at": NOW - 600, "doing": None, "doing_tool": None,
                                          "received": [{"key": match_key("board: ユーザーからの指示: 止めて"),
                                                        "at": NOW - 120, "read_at": None}]}})

    got = find_row(compose.compose(data), "demo", "7")["receipts"]

    assert [(r["state"], r["label"]) for r in got] == [("queued", "指示: 届いた。相手は作業中で、区切りで読む(2m 待ち)")]


def test_a_child_window_without_a_session_shows_starting():
    data = _data(child_panes=[{"project": "demo", "cwd": CWD, "pane": "Do you trust this folder?\n❯ 1. Yes"}])

    row = find_row(compose.compose(data), "demo", "7")

    assert row["session"] is None
    assert (row["launch"]["state"], row["launch"]["label"]) == ("starting", "Waiting for you")


def test_a_child_window_of_another_project_is_not_taken():
    data = _data(child_panes=[{"project": "other", "cwd": CWD, "pane": ""}])

    assert find_row(compose.compose(data), "demo", "7")["launch"] is None

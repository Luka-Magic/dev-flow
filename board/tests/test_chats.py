"""質問票のチャット: 返事の無いユーザーの質問を見つけ、その行のセッションへ届ける。"""
from __future__ import annotations

import time

from samples import NOW, find_row, grill_topic, inputs, issue, session

import chats
import compose


def at(seconds_ago: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(NOW - seconds_ago))


def test_only_questions_left_without_a_reply_for_two_minutes_are_unanswered():
    msgs = [{"id": 1, "q": "Q1", "from": "user", "text": "これは?", "at": at(600)},
            {"id": 2, "q": "Q1", "from": "ai", "text": "こうです", "at": at(590)},
            {"id": 3, "q": "Q2", "from": "user", "text": "呼び名は?", "at": at(300)},
            {"id": 4, "q": "Q3", "from": "user", "text": "いま聞いた", "at": at(30)}]

    found = chats.unanswered(msgs, NOW)

    assert [(x["q"], x["id"]) for x in found] == [("Q2", 3)]


def test_unanswered_chat_is_delivered_to_the_rows_session_with_the_reply_command():
    data = inputs(gh={"demo": {"issues": [issue(7)], "prs": []}},
                  grill={"topics": [grill_topic("demo-7-export", issue=7)]},
                  sessions=[session("demo-7", "/work/demo/.claude/worktrees/7-export", minutes_ago=3)],
                  worktrees={"demo": ["7-export"]},
                  chats={"demo-7-export": [{"id": 3, "q": "Q2", "from": "user", "text": "呼び名は?", "at": at(300)}]})

    row = find_row(compose.compose(data), "demo", "7")
    [item] = [o for o in row["outbox"] if o["kind"] == "chat_notice"]

    assert item["auto"] is True and item["to"] == "session_or_hub"
    assert "Q2" in item["text"] and "呼び名は?" in item["text"] and "chat.py reply demo-7-export Q2" in item["text"]

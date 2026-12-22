"""確認ごと(だれが・どの題材で・何を・いつ)とその答え: 質問票・実装前の説明・確認・PR 案・issue 案・詰まった を 1 つの形で。"""
from __future__ import annotations

from samples import NOW, find_row, inputs, issue, report, session, step, ts as local_ts

import compose
import confirms
from rows import Topic


def stuck(text: str, ts: str = "2026-09-01T11:00:00", **extra) -> dict:
    return {"ts": ts, "kind": "stuck", "text": text, **extra}


def test_stuck_waits_for_a_reply_until_answered_or_the_child_moves_on():
    lines = [step("implement", issue=7), stuck("テストの DB に入れない")]
    answered = [*lines, {"ts": "2026-09-01T11:05:00", "kind": "answer", "ask_id": confirms.stuck_id(lines[1]),
                         "answer": "docker を起こして"}]
    moved = [*lines, report("DB を起こして進めた", "2026-09-01T11:10:00")]

    def pending(rec):
        return [c["kind"] for c in confirms.items(Topic("demo", "7", 7, records=rec)) if c["answer"] is None
                and not c["closed"]]

    assert pending(lines) == ["stuck"]
    assert pending(answered) == [] and pending(moved) == []


def test_every_kind_has_the_same_shape():
    lines = [step("review", issue=7), stuck("CI が赤い"),
             {"ts": "2026-09-01T11:00:00", "kind": "ask", "ask_id": "a1", "text": "色は", "options": [],
              "recommend": None, "session_id": "sid-x", "cwd": "/w"},
             {"ts": "2026-09-01T11:01:00", "kind": "pr_draft", "draft_id": "d1", "title": "feat: x", "body": "本文"}]
    t = Topic("demo", "7", 7, records=lines,
              sheets=[{"topic": "plan-7", "kind": "plan", "state": "waiting", "title": "計画", "html_exists": True}])

    got = confirms.items(t, "/grill/")

    assert [c["kind"] for c in got] == ["sheet", "stuck", "ask", "pr_draft"]
    for c in got:
        assert {"id", "kind", "who", "topic", "what", "text", "at", "url", "answer", "closed"} <= set(c)
    assert got[1]["who"] == "child" and got[2]["who"] == "sid-x"


def test_stuck_shows_as_waiting_and_can_be_answered_on_the_row():
    data = inputs(records={("demo", "7"): [step("implement", issue=7), stuck("テストの DB に入れない", local_ts(NOW - 60))]},
                  gh={"demo": {"issues": [issue(7)], "prs": []}},
                  sessions=[session("demo-7", "/work/demo/.claude/worktrees/7-export", minutes_ago=3)])

    row = find_row(compose.compose(data), "demo", "7")

    assert [w["label"] for w in row["waiting"]] == ["返事待ち: 詰まった"]
    assert row["session"]["state"] == "waiting"
    [a] = row["asks"]
    assert (a["kind"], a["text"], a["options"]) == ("stuck", "詰まった: テストの DB に入れない", [])


def test_a_revised_draft_stops_waiting():
    lines = [step("review", issue=7),
             {"ts": "2026-09-01T11:01:00", "kind": "pr_draft", "draft_id": "d1", "title": "feat: x", "body": "本文"},
             {"ts": "2026-09-01T11:02:00", "kind": "revise", "draft_id": "d1", "text": "題を短く"}]
    data = inputs(records={("demo", "7"): lines}, gh={"demo": {"issues": [issue(7)], "prs": []}})

    row = find_row(compose.compose(data), "demo", "7")

    assert (row["waiting"], row["drafts"], row["focus"]) == ([], [], None)


def test_the_reply_to_stuck_reads_as_a_reply_in_the_history():
    first = stuck("DB に入れない", stuck_id="s1")
    lines = [step("implement", issue=7), first,
             {"ts": "2026-09-01T11:05:00", "kind": "answer", "ask_id": "s1", "answer": "docker を起こして"}]
    data = inputs(records={("demo", "7"): lines}, gh={"demo": {"issues": [issue(7)], "prs": []}})

    row = find_row(compose.compose(data), "demo", "7")

    assert row["history"][0]["text"] == "答えた: 詰まった: DB に入れない → docker を起こして"


def test_an_issue_draft_from_the_hub_can_be_read_and_approved_on_the_hub_row():
    draft = {"ts": "2026-09-01T11:00:00", "kind": "issue_draft", "draft_id": "i1", "title": "見出しを固定", "body": "## やること"}
    data = inputs(records={("demo", "_hub"): [draft]}, sessions=[session("demo_hub", "/work/demo")])

    hub_row = compose.compose(data)["tabs"][0]["hub"]["row"]

    assert hub_row["focus"]["type"] == "draft" and hub_row["focus"]["body"] == "## やること"
    assert hub_row["drafts"][0]["label"] == "issue 案"
    assert hub_row["approve"] == {"enabled": True, "reason": None}

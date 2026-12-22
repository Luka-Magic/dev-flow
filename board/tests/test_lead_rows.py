"""#37 R5-4・R16・R17: リーダーの行と、班や PM が解く詰まりの出し方。"""
from __future__ import annotations

import pytest
from samples import NOW, find_row, inputs, issue, session, step, ts

import actions
import compose
import records

CONF = {"path": "/work/p", "hub": "p-hub", "wrapper": "/opt/bin/p-parallel.sh"}


def rec(kind: str, ago: float = 60, **extra) -> dict:
    return {"ts": ts(NOW - ago), "kind": kind, **extra}


def board(lead=True, lead_lines=(), row_lines=(), child=False) -> dict:
    ss = [session("p-hub", "/work/p", minutes_ago=10)]
    if lead:
        ss.append(session("p-design-lead", "/work/p", minutes_ago=10))
    if child:
        ss.append(session("p-12", "/work/p/.claude/worktrees/12-a", minutes_ago=10))
    recs = {("p", "12"): [step("implement", issue=12), rec("team", 3000, team="design"), *row_lines]}
    if lead_lines:
        recs[("p", "_lead-design")] = list(lead_lines)
    return compose.compose(inputs(projects={"p": CONF}, gh={"p": {"issues": [issue(12)], "prs": []}},
                                  records=recs, sessions=ss))


def topics(b: dict) -> list[str]:
    return [r["topic"] for r in b["tabs"][0]["rows"]]


def test_r5_4_the_lead_is_not_counted_as_a_member():
    tab = board()["tabs"][0]

    assert tab["hub"]["slots"]["teams"]["design"]["running"] == 0
    assert tab["hub"]["slots"]["running"] == 0


def test_r16_1_the_lead_row():
    row = find_row(board(), "p", "_lead-design")

    assert (row["title"], row["team"], row["is_lead"], row["group"], row["issue"]) == (
        "デザイン班のリーダー", "design", True, None, None)
    assert row["session"]["name"] == "p-design-lead" and row["can_send"]


def test_r16_2_other_rows_are_not_leads():
    b = board()

    assert find_row(b, "p", "12")["is_lead"] is False
    assert b["tabs"][0]["hub"]["row"]["is_lead"] is False


def test_r16_3_no_lead_and_nothing_left_means_no_row():
    done = rec("report", 60, text="x")
    sent = rec("sent", 30, **{"for": "report:x"}, to="hub", delivered=True, sent_at=NOW - 30)

    delivered = board(lead=False, lead_lines=[done])
    key = find_row(delivered, "p", "_lead-design")["outbox"][0]["key"]
    b = board(lead=False, lead_lines=[done, {**sent, "for": key}])

    assert "_lead-design" not in topics(b)


def test_r16_3_old_undelivered_records_do_not_keep_the_row():
    assert "_lead-design" not in topics(board(lead=False, lead_lines=[rec("report", 90000, text="x")]))


def test_r16_4_an_undelivered_tell_shows_the_row():
    row = find_row(board(lead=False, lead_lines=[rec("tell", tell_id="t", text="x")]), "p", "_lead-design")

    assert [(x["kind"], x["state"]) for x in row["outbox"]] == [("tell", "no_target")]
    assert row["title"] == "デザイン班のリーダー" and row["is_lead"]


def test_r16_5_an_open_question_shows_the_row():
    ask = rec("ask", ask_id="a1", text="色は", options=[], recommend=None)

    row = find_row(board(lead=False, lead_lines=[ask]), "p", "_lead-design")

    assert [w["what"] for w in row["waiting"]] == ["確認 1 件"]


def test_r16_6_the_lead_row_makes_no_group():
    b = compose.compose(inputs(projects={"p": CONF}, sessions=[session("p-design-lead", "/work/p")]))

    assert topics(b) == ["_lead-design"] and b["tabs"][0]["groups"] == []


def test_r16_7_not_on_the_pm_row_nor_in_the_note():
    with_hub = board()["tabs"][0]["hub"]
    without_hub = compose.compose(inputs(projects={"p": CONF}, sessions=[session("p-design-lead", "/work/p")]))

    assert with_hub["row"]["session"]["name"] == "p-hub"
    assert "p-design-lead" not in str(without_hub["tabs"][0]["hub"]["note"])


def test_r16_the_lead_row_is_not_sent_to_the_pm():
    assert "send_to" not in find_row(board(lead=False, lead_lines=[rec("tell", tell_id="t", text="x")]),
                                     "p", "_lead-design")


@pytest.mark.parametrize("act", ["approve", "revise", "answer", "instruct"])
def test_r16_the_usual_actions_work_on_the_lead_topic(board_root, act: str):
    topic = "_lead-design"
    records.append(board_root, "p", topic, {"kind": "pr_draft", "draft_id": "d1", "title": "t", "body": ""})
    records.append(board_root, "p", topic, {"kind": "ask", "ask_id": "a1", "text": "q", "options": []})
    run = {"approve": lambda: actions.approve(board_root, "p", topic, "d1", True),
           "revise": lambda: actions.revise(board_root, "p", topic, "d1", "直して"),
           "answer": lambda: actions.answer(board_root, "p", topic, "a1", None, "青"),
           "instruct": lambda: actions.instruct(board_root, "p", topic, "やって")}[act]

    run()

    assert records.read(board_root, "p", topic)[-1]["deliver_id"]


def stuck(scope: object = None) -> dict:
    return rec("stuck", stuck_id="s1", text="DB に入れない", **({} if scope is None else {"scope": scope}))


def stuck_row(scope: object = None) -> dict:
    return find_row(board(row_lines=[stuck(scope)], child=True), "p", "12")


@pytest.mark.parametrize("scope", ["team", "cross"], ids=["r17_1", "r17_2"])
def test_r17_internal_stuck_is_not_waiting_on_the_user(scope: str):
    row = stuck_row(scope)

    assert not any(w["what"] == "詰まった" for w in row["waiting"])
    assert row["asks"] == [] and row["focus"] is None and row["session"]["state"] != "waiting"


def test_r17_3_history_keeps_the_kind():
    row = stuck_row("team")

    assert "詰まった(team): DB に入れない" in [h["text"] for h in row["history"]]
    assert row["latest"] == "詰まった(team): DB に入れない"


@pytest.mark.parametrize("scope", ["user", None, "boss", 3, ["team"]],
                         ids=["r17_4", "r17_5", "unknown", "number", "list"])
def test_r17_other_stuck_still_waits_on_the_user(scope: object):
    row = stuck_row(scope)

    assert [w["what"] for w in row["waiting"]] == ["詰まった"]
    assert [a["kind"] for a in row["asks"]] == ["stuck"]


def test_r17_a_finished_row_is_still_reopened_by_an_internal_stuck():
    done = step("done", ts=ts(NOW - 100), issue=12)

    assert find_row(board(row_lines=[done, stuck("team")]), "p", "12")["status"] == "active"

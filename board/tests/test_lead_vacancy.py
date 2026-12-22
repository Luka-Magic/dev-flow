"""#37 R15: 空きの知らせ。リーダーがいればリーダーへ、いない班は起動の促し(開発班は今どおり)。"""
from __future__ import annotations

from samples import NOW, inputs, issue, session, ts

import compose
import redeliver

CONF = {"path": "/work/p", "hub": "p-hub", "wrapper": "/opt/bin/p-parallel.sh"}


def team(name: str) -> dict:
    return {"ts": "2026-09-01T10:00:00", "kind": "team", "team": name}


def plan(ready=(("design", 12),), children=(), leads=("design",), counts=None, lead_status="idle",
         hub_status="idle", hub_lines=(), lead_lines=None) -> list[dict]:
    ss = [session("p-hub", "/work/p", status=hub_status, minutes_ago=10)]
    ss += [session(f"p-{t}-lead", "/work/p", status=lead_status, minutes_ago=10) for t in leads]
    issues, recs = [], {}
    for name, n in [*ready, *children]:
        issues.append(issue(n))
        recs[("p", str(n))] = [team(name)]
    ss += [session(f"p-{n}", f"/work/p/.claude/worktrees/{n}-a", minutes_ago=10) for _, n in children]
    recs[("p", "_hub")] = list(hub_lines)
    for name, lines in (lead_lines or {}).items():
        recs[("p", f"_lead-{name}")] = list(lines)
    d = inputs(projects={"p": CONF}, gh={"p": {"issues": issues, "prs": []}}, records=recs, sessions=ss,
               slots={"p": counts or {}})
    return redeliver.plan(compose.compose(d), now=NOW, wait=120)


def sent(action: dict, ago: float = 100) -> dict:
    return {"ts": ts(NOW - ago), "kind": "sent", "redeliver": action["key"], "to": action["to"],
            "sent_at": NOW - ago, "delivered": True}


def test_r15_1_the_free_lead_is_told():
    [action] = plan()

    assert (action["to"], action["topic"], action["target"]["name"]) == ("lead", "_lead-design", "p-design-lead")
    assert action["kind"] == "vacancy" and "空きが 2" in action["text"] and "Todo の上から" in action["text"]


def test_r15_2_an_undecided_count_is_told_too():
    assert [a["to"] for a in plan(counts={})] == ["lead"]


def test_r15_3_no_ready_issue_no_notice():
    assert plan(ready=(), children=(("design", 12),)) == []


def test_r15_4_no_room_no_notice():
    assert plan(children=(("design", 20),), counts={"design": 1}) == []


def test_r15_5_a_working_lead_is_not_told():
    assert plan(lead_status="busy") == []


def test_r15_6_told_once_for_the_same_state():
    [first] = plan()

    assert first["topic"] == "_lead-design"
    assert plan(lead_lines={"design": [sent(first)]}) == []


def test_r15_7_the_lead_row_is_not_a_running_member():
    [action] = plan(lead_lines={"design": [{"ts": ts(NOW - 50), "kind": "report", "text": "x", "check": True}]})

    assert "空きが 2" in action["text"]


def test_r15_8_dev_without_a_lead_is_as_before():
    [action] = plan(ready=(("dev", 12),), children=(("dev", 20), ("dev", 21)), leads=(), counts={"dev": 5})

    assert (action["to"], action["topic"], action["target"]["name"]) == ("hub", "_hub", "p-hub")
    assert action["text"] == ("board: p の開発班の子の空きが 3 ある(子 2 / 5)。次の issue を選んで子を始めて"
                              "(選んだ理由は flow report で 1 行)")


def test_r15_9_dev_without_a_lead_and_without_a_count_is_silent():
    assert plan(ready=(("dev", 12),), leads=()) == []


def test_r15_10_another_team_without_a_lead_asks_the_pm_to_start_one():
    [action] = plan(leads=())

    assert (action["to"], action["topic"], action["target"]["name"]) == ("hub", "_hub", "p-hub")
    assert action["kind"] == "vacancy"
    assert all(w in action["text"] for w in ("デザイン班", "12", "parallel.sh --lead design"))


def test_r15_11_no_start_a_child_notice_for_that_team():
    assert not any("子を始めて" in a["text"] for a in plan(leads=(), counts={"design": 2}))


def test_r15_12_zero_slots_means_no_prompt():
    assert plan(leads=(), counts={"design": 0}) == []


def test_r15_13_told_issues_are_not_repeated():
    [first] = plan(leads=())

    assert plan(leads=(), hub_lines=[sent(first)]) == []


def test_r15_14_a_new_issue_is_told_once():
    [first] = plan(leads=())

    [action] = plan(ready=(("design", 12), ("design", 14)), leads=(), hub_lines=[sent(first)])

    assert action["to"] == "hub" and "12" in action["text"] and "14" in action["text"]


def test_r15_15_counting_restarts_after_the_lead_was_up():
    [first] = plan(leads=())
    ran = {"design": [{"ts": ts(NOW - 50), "kind": "report", "text": "起動した"}]}

    [action] = plan(leads=(), hub_lines=[sent(first)], lead_lines=ran)

    assert action["to"] == "hub" and "12" in action["text"]


def test_r15_15_a_tell_from_the_pm_is_not_a_sign_the_lead_ran():
    [first] = plan(leads=())
    told = {"design": [{"ts": ts(NOW - 50), "kind": "tell", "tell_id": "t", "text": "x"}]}

    assert plan(leads=(), hub_lines=[sent(first)], lead_lines=told) == []


def test_r15_16_dev_with_a_lead_goes_to_the_lead():
    [action] = plan(ready=(("dev", 12),), children=(("dev", 20), ("dev", 21)), leads=("dev",), counts={"dev": 5})

    assert (action["to"], action["target"]["name"]) == ("lead", "p-dev-lead")
    assert "空きが 3" in action["text"]


def test_r15_a_broken_sent_record_does_not_stop_the_board():
    broken = {"ts": ts(NOW - 100), "kind": "sent", "redeliver": "lead:design:\u00b2", "sent_at": NOW - 100}

    assert [a["to"] for a in plan(leads=(), hub_lines=[broken])] == ["hub"]

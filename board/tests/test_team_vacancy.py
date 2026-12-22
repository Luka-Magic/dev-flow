"""#35 R8(#37 で書き直し): リーダーのいない開発班の空きの知らせは、班の名前を入れて、同じ空きの状態では 1 回だけ送る。"""
from __future__ import annotations

from samples import NOW, inputs, issue, session

import compose
import redeliver

CONF = {"path": "/work/demo", "hub": "demo_hub", "wrapper": "/opt/bin/demo-parallel.sh"}


def _team(team: str) -> dict:
    return {"ts": "2026-09-01T10:00:00", "kind": "team", "team": team}


def _plan(counts: dict, running: dict[str, int], ready: dict[str, int], hub_status: str = "idle",
          told: list[str] | None = None, hub_records: list[dict] | None = None) -> list[dict]:
    """running: 班 → 動いている子(番号は 20 番台から)。ready: 班 → 着手できる issue(セッションなし)。"""
    issues, recs, sess, n = [], {}, [session("demo_hub", "/work/demo", status=hub_status, minutes_ago=10)], 20
    for team, how_many in running.items():
        for _ in range(how_many):
            n += 1
            issues.append(issue(n))
            recs[("demo", str(n))] = [_team(team)]
            sess.append(session(f"demo-{n}", f"/work/demo/.claude/worktrees/{n}-a"))
    for team, how_many in ready.items():
        for _ in range(how_many):
            n += 1
            issues.append(issue(n))
            recs[("demo", str(n))] = [_team(team)]
    recs[("demo", "_hub")] = [*({"ts": "2026-09-01T00:00:00", "kind": "sent", "redeliver": k, "to": "hub"} for k in told or []),
                              *(hub_records or [])]
    data = inputs(projects={"demo": CONF}, gh={"demo": {"issues": issues, "prs": []}}, records=recs, sessions=sess,
                  slots={"demo": counts})
    return redeliver.plan(compose.compose(data), now=NOW, wait=120)


def _dev(actions: list[dict]) -> list[dict]:
    return [a for a in actions if "開発班" in a["text"]]


def test_r8_1_free_dev_team_is_told_with_its_name():
    [action] = _plan({"dev": 5}, {"dev": 2}, {"dev": 1})

    assert (action["to"], action["target"]["name"]) == ("hub", "demo_hub")
    assert "開発班" in action["text"] and "空きが 3" in action["text"] and "子 2 / 5" in action["text"]


def test_r8_2_no_ready_issue_of_the_team_means_no_notice():
    assert _dev(_plan({"design": 2, "dev": 5}, {"dev": 2}, {"design": 1})) == []


def test_r8_3_undecided_dev_team_is_not_told():
    assert _dev(_plan({}, {}, {"dev": 1})) == []


def test_r8_4_another_team_is_not_told_to_start_a_child():
    actions = _plan({"dev": 5, "design": 2}, {"dev": 2}, {"dev": 1, "design": 1})

    [start] = [a for a in actions if "子を始めて" in a["text"]]
    assert "開発班" in start["text"]
    [prompt] = [a for a in actions if a is not start]
    assert "デザイン班" in prompt["text"] and "--lead design" in prompt["text"]


def test_r8_5_same_state_is_not_told_twice():
    [first] = _plan({"dev": 5}, {"dev": 2}, {"dev": 1})

    assert _plan({"dev": 5}, {"dev": 2}, {"dev": 1}, told=[first["key"]]) == []


def test_r8_6_a_changed_state_is_told_again():
    [first] = _plan({"dev": 5}, {"dev": 2}, {"dev": 1})

    [action] = _plan({"dev": 5}, {"dev": 1}, {"dev": 1}, told=[first["key"]])

    assert "空きが 4" in action["text"]


def test_r8_7_working_hub_is_not_told():
    assert _plan({"dev": 5}, {"dev": 2}, {"dev": 1}, hub_status="busy") == []

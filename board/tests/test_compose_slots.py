"""hub の行に、同時に動かす子の数と、動いている子の数を出す(並列運用の設定のあるプロジェクトだけ)。"""
from __future__ import annotations

from samples import inputs, issue, session

import compose

CONF = {"path": "/work/demo", "hub": "demo_hub", "wrapper": "/opt/bin/demo-parallel.sh"}


def _hub(**over) -> dict:
    data = inputs(projects={"demo": {**CONF, **over.pop("conf", {})}},
                  gh={"demo": {"issues": [issue(5), issue(6), issue(7)], "prs": []}},
                  sessions=[session("demo-5", "/work/demo/.claude/worktrees/5-a"),
                            session("demo-6", "/work/demo/.claude/worktrees/6-b"),
                            session("demo_hub", "/work/demo")], **over)
    return compose.compose(data)["tabs"][0]["hub"]


def test_hub_line_shows_running_children_and_the_count():
    slots = _hub(slots={"demo": 3})["slots"]

    assert slots == {"max": 3, "effective": 3, "running": 2, "limit": 6, "label": "子 2 / 3",
                     "busy_topics": ["5", "6"], "last_told": None, "changed_at": None,
                     "teams": {"dev": {"max": 3, "effective": 3, "running": 2, "free": 1},
                               **{t: {"max": None, "effective": 2, "running": 0, "free": 2}
                                  for t in ("design", "research", "test", "docs")}},
                     "total": {"running": 2, "effective": 11, "label": "子 2 / 11"}}  # #39: 5 班の合計


def test_without_a_board_setting_the_count_that_works_is_shown_as_a_number():
    # 決めた数 → ラッパーの値(--max) → 設定の slots_default → 5
    assert _hub(slots_default={"demo": 4})["slots"]["label"] == "子 2 / 4"
    assert _hub(conf={"slots_default": 5})["slots"]["label"] == "子 2 / 5"
    unset = _hub()["slots"]
    assert (unset["max"], unset["effective"], unset["label"]) == (None, 5, "子 2 / 5")
    assert _hub(slots={"demo": 1}, slots_default={"demo": 4})["slots"]["label"] == "子 2 / 1"


def test_the_limit_reaches_a_larger_count_from_the_wrapper():
    assert _hub(slots_default={"demo": 8})["slots"]["limit"] == 8


def test_limit_comes_from_config_and_projects_without_a_wrapper_have_no_slots():
    assert _hub(slots={"demo": 3}, conf={"slots_limit": 8})["slots"]["limit"] == 8
    assert _hub(conf={"wrapper": None})["slots"] is None


def _free(hub_minutes=10, hub_status="idle", count=3, extra_records=None, issues=(5, 6, 7), slots_default=None):
    import redeliver
    from samples import NOW

    data = inputs(projects={"demo": CONF}, slots={} if count is None else {"demo": count},
                  slots_default=slots_default or {},
                  gh={"demo": {"issues": [issue(n) for n in issues], "prs": []}},
                  records=extra_records or {},
                  sessions=[session("demo-5", "/work/demo/.claude/worktrees/5-a"),
                            session("demo_hub", "/work/demo", status=hub_status, minutes_ago=hub_minutes)])
    return redeliver.plan(compose.compose(data), now=NOW, wait=120)


def test_free_slot_with_an_open_issue_and_an_idle_hub_is_told_to_the_hub_once():
    [action] = _free()

    assert (action["topic"], action["to"], action["target"]["name"]) == ("_hub", "hub", "demo_hub")
    assert action["text"] == ("board: demo の開発班の子の空きが 2 ある(子 1 / 3)。次の issue を選んで子を始めて"
                              "(選んだ理由は flow report で 1 行)")
    told = {("demo", "_hub"): [{"ts": "2026-09-01T00:00:00", "kind": "sent", "redeliver": action["key"], "to": "hub"}]}
    assert _free(extra_records=told) == []


def test_no_slot_notice_while_the_count_is_not_decided_on_the_board():
    # 画面で数を決めるまでは、効く数(ラッパーの値や 3)に空きがあっても、子を自動で始めさせない
    assert _free(count=None) == []
    assert _free(count=None, slots_default={"demo": 5}) == []


def test_no_slot_notice_when_full_zero_working_hub_just_stopped_or_nothing_to_start():
    assert _free(count=1) == []
    assert _free(count=0) == []
    assert _free(hub_status="busy") == []
    assert _free(hub_minutes=1) == []
    assert _free(issues=(5,)) == []


def test_no_vacancy_notice_while_the_hub_has_not_moved_since_the_count_changed():
    from samples import NOW

    changed = {("demo", "_hub"): [{"ts": "2099-01-01T00:00:00", "kind": "slots", "max": 3, "by": "board"}]}

    assert _free(extra_records=changed) == []


def test_the_same_vacancy_is_told_again_after_another_state_in_between():
    old = {("demo", "_hub"): [
        {"ts": "2026-09-01T00:00:00", "kind": "sent", "redeliver": "slots:3:5", "to": "hub"},
        {"ts": "2026-09-01T01:00:00", "kind": "sent", "redeliver": "slots:3:5,6", "to": "hub"}]}

    [action] = _free(extra_records=old)

    assert action["key"] == "slots:3:5"

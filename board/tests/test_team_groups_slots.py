"""#39 R6・R7: groups の slots と hub の slots.total(凍結: docs/test-cases/39-board-teams-ui.md)。"""
from __future__ import annotations

from samples import inputs, session
from test_team_groups import CONF, _spec, _tab

import compose


def _with_child(spec: dict) -> dict:
    return session(f"demo-{spec['n']}", f"/work/demo/.claude/worktrees/{spec['n']}-a")


def _board(specs: list[dict], running: tuple[int, ...] = (), conf: dict | None = CONF, **over) -> dict:
    """running: セッションを持たせる issue 番号。hub のセッションも付ける。"""
    by_n = {s["n"]: s for s in specs}
    sess = [session("demo_hub", "/work/demo"), *(_with_child(by_n[n]) for n in running)]
    return _tab(specs, conf=conf, sessions=sess, **over)


def _group(tab: dict, team: str) -> dict:
    return next(g for g in tab["groups"] if g["team"] == team)


def test_r6_1_team_slots_are_filled():
    tab = _board([_spec(2, "design")], running=(2,), slots={"demo": {"design": 3}})

    assert _group(tab, "design")["slots"] == {"max": 3, "effective": 3, "running": 1, "free": 2, "limit": 6}


def test_r6_2_dev_group_equals_the_hub_dev_values_plus_limit():
    tab = _board([_spec(1, "dev"), _spec(3, "dev")], running=(1, 3), slots={"demo": {"dev": 5}})
    slots = _group(tab, "dev")["slots"]

    assert (slots["max"], slots["effective"], slots["running"], slots["free"]) == (5, 5, 2, 3)
    assert slots == {**tab["hub"]["slots"]["teams"]["dev"], "limit": tab["hub"]["slots"]["limit"]}


def test_r6_3_team_without_a_count_uses_the_default():
    tab = _board([_spec(4, "research")])

    assert _group(tab, "research")["slots"] == {"max": None, "effective": 2, "running": 0, "free": 2,
                                                 "limit": tab["hub"]["slots"]["limit"]}


def test_r6_4_limit_is_the_hub_limit():
    tab = _board([_spec(1, "dev"), _spec(2, "design")], conf={**CONF, "slots_limit": 10})

    assert [g["slots"]["limit"] for g in tab["groups"]] == [10, 10]


def test_r6_5_without_a_wrapper_slots_are_null():
    tab = _board([_spec(1, "dev"), _spec(2, "design")], conf={"path": "/work/demo", "hub": "demo_hub"})

    assert len(tab["groups"]) == 2 and [g["slots"] for g in tab["groups"]] == [None, None]


def test_r6_6_tab_without_a_hub_has_null_slots():
    tab = _tab([_spec(1, "dev")], conf=None)

    assert tab["hub"] is None and [g["slots"] for g in tab["groups"]] == [None]


# --- R7 ---
def _hub_slots(specs: list[dict], running: tuple[int, ...] = (), conf: dict | None = CONF, **over) -> dict | None:
    return _board(specs, running, conf, **over)["hub"]["slots"]


def test_r7_1_total_sums_the_default_counts():
    specs = [_spec(1, "dev"), _spec(2, "dev"), _spec(3, "design")]

    assert _hub_slots(specs, (1, 2, 3))["total"] == {"running": 3, "effective": 13, "label": "子 3 / 13"}


def test_r7_2_decided_counts_are_added():
    slots = _hub_slots([_spec(1, "dev")], slots={"demo": {"dev": 4, "design": 3, "test": 0}})

    assert slots["total"] == {"running": 0, "effective": 11, "label": "子 0 / 11"}


def test_r7_3_dev_label_is_unchanged():
    specs = [_spec(1, "dev"), _spec(2, "dev"), _spec(3, "design")]

    assert _hub_slots(specs, (1, 2, 3))["label"] == "子 2 / 5"


def test_r7_4_total_matches_the_teams():
    slots = _hub_slots([_spec(1, "dev"), _spec(2, "docs")], (1, 2), slots={"demo": {"dev": 4, "design": 3, "test": 0}})
    teams_ = slots["teams"].values()

    assert slots["total"]["effective"] == sum(t["effective"] for t in teams_)
    assert slots["total"]["running"] == sum(t["running"] for t in teams_) == 2


def test_r7_5_no_wrapper_means_null_slots():
    assert _hub_slots([_spec(1, "dev")], conf={"path": "/work/demo", "hub": "demo_hub"}) is None

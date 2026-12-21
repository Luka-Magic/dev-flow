"""R2: 行の team。R7: hub の slots と slots.teams。"""
from __future__ import annotations

import pytest
from samples import inputs, issue, session, step

import compose

CONF = {"path": "/work/demo", "hub": "demo_hub", "wrapper": "/opt/bin/demo-parallel.sh"}


def _team(ts: str, team: object) -> dict:
    return {"ts": ts, "kind": "team", "team": team}


def _labelled(n: int, *names: str) -> dict:
    return {**issue(n), "labels": [{"name": x} for x in names]}


def _row_team(recs: list[dict] | None = None, labels: tuple[str, ...] = ()) -> str:
    data = inputs(projects={"demo": CONF}, gh={"demo": {"issues": [_labelled(5, *labels)], "prs": []}},
                  records={("demo", "5"): recs or []})
    [row] = compose.compose(data)["tabs"][0]["rows"]
    return row["team"]


def test_r2_1_no_record_no_label_is_dev():
    assert _row_team() == "dev"


def test_r2_2_record_beats_label():
    assert _row_team([_team("2026-09-01T10:00:00", "design")], ("team:research",)) == "design"


def test_r2_3_last_record_wins():
    assert _row_team([_team("2026-09-01T10:00:00", "research"), _team("2026-09-01T11:00:00", "test")]) == "test"


def test_r2_4_broken_records_are_skipped():
    recs = [_team("2026-09-01T10:00:00", "docs"), _team("2026-09-01T11:00:00", "sales"),
            _team("2026-09-01T12:00:00", 123)]

    assert _row_team(recs) == "docs"


def test_r2_5_label_is_used_without_a_record():
    assert _row_team(labels=("bug", "team:test")) == "test"


def test_r2_6_unknown_labels_are_ignored_first_valid_wins():
    assert _row_team(labels=("team:sales", "team:docs", "team:design")) == "docs"


def test_r2_7_nothing_valid_is_dev():
    assert _row_team([_team("2026-09-01T10:00:00", "sales")], ("team:sales",)) == "dev"


def test_r2_8_hub_row_has_no_team():
    data = inputs(projects={"demo": CONF}, sessions=[session("demo_hub", "/work/demo")])

    assert compose.compose(data)["tabs"][0]["hub"]["row"]["team"] is None


# --- R7 ---
def _slots(count: dict | None = None, running: dict[str, int] | None = None, idle: dict[str, int] | None = None,
           conf: dict | None = None) -> dict | None:
    """running: 班 → 動いている子の数。idle: 班 → セッションの無い行の数。"""
    issues, recs, sess, n = [], {}, [session("demo_hub", "/work/demo")], 10
    for team, how_many in (running or {}).items():
        for _ in range(how_many):
            n += 1
            issues.append(issue(n))
            recs[("demo", str(n))] = [_team("2026-09-01T10:00:00", team)]
            sess.append(session(f"demo-{n}", f"/work/demo/.claude/worktrees/{n}-a"))
    for team, how_many in (idle or {}).items():
        for _ in range(how_many):
            n += 1
            issues.append(issue(n))
            recs[("demo", str(n))] = [_team("2026-09-01T10:00:00", team)]
    data = inputs(projects={"demo": {**CONF, **(conf or {})}}, gh={"demo": {"issues": issues, "prs": []}},
                  records=recs, sessions=sess, slots={"demo": count or {}})
    return compose.compose(data)["tabs"][0]["hub"]["slots"]


def test_r7_1_dev_view_counts_only_dev_children():
    view = _slots({"dev": 5}, {"dev": 2, "design": 1})

    assert (view["max"], view["running"]) == (5, 2)


def test_r7_2_five_teams_are_listed():
    view = _slots({"dev": 5}, {"dev": 2, "design": 1})

    assert sorted(view["teams"]) == sorted(["dev", "design", "research", "test", "docs"])


def test_r7_3_per_team_counts_and_free():
    teams_view = _slots({"design": 2}, {"design": 1})["teams"]

    assert teams_view["design"] == {"max": 2, "effective": 2, "running": 1, "free": 1}
    assert teams_view["research"] == {"max": None, "effective": 2, "running": 0, "free": 2}


def test_r7_4_free_is_never_negative():
    teams_view = _slots({"test": 1}, {"test": 3})["teams"]

    assert (teams_view["test"]["free"], teams_view["test"]["running"]) == (0, 3)


def test_r7_5_rows_without_a_session_are_not_counted():
    assert _slots({"design": 3}, {"design": 1}, {"design": 1})["teams"]["design"]["running"] == 1


def test_r7_6_no_wrapper_means_null_slots():
    assert _slots(conf={"wrapper": None}) is None

"""#39 R1〜R5: タブの行の group、rows の班ごとの並び、first_active、groups(凍結: docs/test-cases/39-board-teams-ui.md)。"""
from __future__ import annotations

from samples import inputs, issue, step

import compose

CONF = {"path": "/work/demo", "hub": "demo_hub", "wrapper": "/opt/bin/demo-parallel.sh"}


def _team(team: str) -> list[dict]:
    return [{"ts": "2026-09-01T10:00:00", "kind": "team", "team": team}]


def _spec(n: int, team: str | None = "dev", done: bool = False, parent: int | None = None) -> dict:
    """行の材料: (issue, 記録)。team None は記録もラベルも無い。進行中の行は実装の記録を持つ。"""
    gh = {**issue(n, state="CLOSED" if done else "OPEN"), **({"parent": parent} if parent else {})}
    recs = (_team(team) if team else []) + ([] if done else [step("implement")])
    return {"n": n, "gh": gh, "recs": recs}


def _tab(specs: list[dict], extra_topics: tuple[dict, ...] = (), conf: dict | None = CONF, **over) -> dict:
    data = inputs(projects={"demo": conf} if conf is not None else {},
                  gh={"demo": {"issues": [s["gh"] for s in specs], "prs": []}},
                  records={("demo", str(s["n"])): s["recs"] for s in specs},
                  grill={"topics": list(extra_topics)}, **over)
    board = compose.compose(data)
    return board["tabs"][0]


def _row(tab: dict, n: int) -> dict:
    return next(r for r in tab["rows"] if r["issue"] == n)


def _order(tab: dict) -> list[int]:
    return [r["issue"] for r in tab["rows"] if r["issue"] is not None]


def test_r1_1_dev_row_group_is_dev():
    assert _row(_tab([_spec(5, "dev")]), 5)["group"] == "dev"


def test_r1_2_design_row_group_is_design():
    assert _row(_tab([_spec(6, "design")]), 6)["group"] == "design"


def test_r1_3_no_record_no_label_is_dev():
    row = _row(_tab([_spec(7, None)]), 7)

    assert (row["team"], row["group"]) == ("dev", "dev")


def _plan_sheet() -> dict:
    from samples import grill_topic
    return grill_topic("plan-sheet")


def test_r1_4_row_without_a_number_has_null_group():
    tab = _tab([], (_plan_sheet(),))
    [row] = tab["rows"]

    assert row["issue"] is None and row["group"] is None


def test_r1_5_hub_row_has_no_group():
    from samples import session
    tab = _tab([_spec(5, "dev")], sessions=[session("demo_hub", "/work/demo")])

    assert tab["hub"]["row"].get("group") is None


# --- R2 ---
def test_r2_1_sub_issue_of_another_team_joins_the_parent_group():
    tab = _tab([_spec(10, "dev"), _spec(11, "design", parent=10)])
    row = _row(tab, 11)

    assert (row["group"], row["team"], row["depth"]) == ("dev", "design", 1)


def test_r2_2_sub_issue_follows_its_parent():
    tab = _tab([_spec(10, "dev"), _spec(11, "design", parent=10), _spec(12, "dev")])

    assert _order(tab) == [10, 11, 12]


def test_r2_4_sub_issue_of_the_same_team():
    tab = _tab([_spec(10, "design"), _spec(11, "design", parent=10)])

    assert (_row(tab, 10)["group"], _row(tab, 11)["group"]) == ("design", "design")


def test_r2_5_sub_issue_whose_parent_is_not_in_the_tab_keeps_its_team():
    tab = _tab([_spec(21, "test", parent=20)])

    assert _row(tab, 21)["group"] == "test"


# --- R3 ---
def test_r3_1_rows_are_gathered_in_the_fixed_team_order():
    specs = [_spec(1, "docs"), _spec(2, "design"), _spec(3, "dev"), _spec(4, "research"), _spec(5, "test")]

    assert _order(_tab(specs)) == [3, 2, 4, 5, 1]


def test_r2_6_sub_issue_follows_the_parent_team_even_if_not_dev():
    tab = _tab([_spec(30, "research"), _spec(31, "dev", parent=30), _spec(32, "dev")])

    assert _row(tab, 31)["group"] == "research"
    assert _order(tab) == [32, 30, 31] and [_row(tab, n)["group"] for n in _order(tab)] == ["dev", "research", "research"]


def test_r3_2_inside_a_team_numbers_stay_in_order():
    specs = [_spec(9, "design"), _spec(2, "dev"), _spec(4, "design"), _spec(7, "dev")]

    assert _order(_tab(specs)) == [2, 7, 4, 9]


def test_r3_3_all_dev_keeps_the_number_order():
    assert _order(_tab([_spec(3), _spec(1), _spec(2)])) == [1, 2, 3]


def test_r3_4_rows_without_a_number_are_kept():
    specs = [_spec(9, "design"), _spec(2, "dev"), _spec(4, "design"), _spec(7, "dev")]
    tab = _tab(specs, (_plan_sheet(),))

    assert len(tab["rows"]) == 5 and _order(tab) == [2, 7, 4, 9]


def test_r3_5_done_rows_are_gathered_by_the_same_rule():
    assert _order(_tab([_spec(1, "design", done=True), _spec(2, "dev")])) == [2, 1]


def test_r3_6_counts_do_not_change():
    tab = _tab([_spec(1, "design", done=True), _spec(2, "dev")])

    assert tab["counts"] == {"active": 1, "todo": 0, "done": 1}


# --- R4 ---
def test_r4_1_first_active_points_into_the_reordered_rows():
    tab = _tab([_spec(1, "design"), _spec(2, "dev", done=True)])

    assert _order(tab) == [2, 1] and tab["first_active"] == 1


def test_r4_2_all_done_is_null():
    assert _tab([_spec(1, "design", done=True), _spec(2, "dev", done=True)])["first_active"] is None


def test_r4_3_first_active_is_a_row_that_is_not_done():
    specs = [_spec(1, "docs"), _spec(2, "design"), _spec(3, "dev", done=True), _spec(4, "research"), _spec(5, "test")]
    tab = _tab(specs)

    assert tab["rows"][tab["first_active"]]["issue"] == 2


# --- R5 ---
def _teams_of(tab: dict) -> list[str]:
    return [g["team"] for g in tab["groups"]]


def test_r5_1_only_teams_with_rows_in_fixed_order():
    assert _teams_of(_tab([_spec(1, "docs"), _spec(2, "design"), _spec(3, "dev")])) == ["dev", "design", "docs"]


def test_r5_2_names_are_filled():
    tab = _tab([_spec(1, "docs"), _spec(2, "design"), _spec(3, "dev")])

    assert [g["name"] for g in tab["groups"]] == ["開発班", "デザイン班", "文書班"]


def test_r5_3_all_dev_has_one_heading():
    [g] = _tab([_spec(1), _spec(2)])["groups"]

    assert (g["team"], g["name"]) == ("dev", "開発班")


def test_r5_4_rows_without_a_number_only_means_no_headings():
    assert _tab([], (_plan_sheet(),))["groups"] == []


def test_r5_5_rows_without_a_number_do_not_count():
    assert _teams_of(_tab([_spec(1, "design")], (_plan_sheet(),))) == ["design"]


def test_r5_6_done_only_team_still_has_a_heading():
    assert _teams_of(_tab([_spec(1, "test", done=True), _spec(2, "dev")])) == ["dev", "test"]


def test_r5_7_one_heading_per_team():
    assert len(_tab([_spec(1, "design"), _spec(2, "design"), _spec(3, "design")])["groups"]) == 1


def test_r2_3_other_team_sub_issue_alone_does_not_make_its_heading():
    assert _teams_of(_tab([_spec(10, "dev"), _spec(11, "design", parent=10)])) == ["dev"]

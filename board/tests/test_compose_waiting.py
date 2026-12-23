"""返事待ち: 何を待っているかを、そのページへのリンクとして行に出す(記録が無くても)。"""
from __future__ import annotations

from samples import find_row, grill_topic, inputs, issue, session, step

import compose

BRIEF_URL = "/grill/20261128-plan-56-sticky-header.html"


def brief(topic: str = "plan-56-sticky-header", answered: bool = False, file: str | None = None) -> dict:
    return {"file": file or f"20261128-{topic}.html", "topic": topic, "round": 1, "answered": answered,
            "title": "#56 こうします", "date": "20261128"}


def child_without_records(**over) -> dict:
    """記録の無い子: board ができる前に始まり、実装前の説明の回答待ちで止まっている。"""
    base = dict(
        gh={"demo": {"issues": [issue(56, "表の見出しを固定する")], "prs": []}},
        grill={"topics": [grill_topic("demo-56-sticky-header", state="done", issue=56)]},
        sessions=[session("demo-56", "/work/demo/.claude/worktrees/56-sticky-header", minutes_ago=960)],
        worktrees={"demo": ["56-sticky-header"]},
        briefs=[brief()],
    )
    return inputs(**{**base, **over})


def just_stopped() -> dict:
    """手を止めたばかりの子(長く止まると、行に「知らせ: 手を止めている」が付く)。"""
    return session("demo-56", "/work/demo/.claude/worktrees/56-sticky-header", minutes_ago=5)


def test_unanswered_brief_without_records_is_shown_as_waiting_with_its_page_url():
    row = find_row(compose.compose(child_without_records()), "demo", "56")

    assert row["waiting"] == [{"what": "実装前の説明", "label": "返事待ち: 実装前の説明", "url": BRIEF_URL,
                               "title": "#56 こうします"}]


def test_unanswered_brief_is_embedded_as_the_thing_to_look_at_now():
    row = find_row(compose.compose(child_without_records()), "demo", "56")

    assert row["focus"] == {"type": "page", "title": "実装前の説明", "url": BRIEF_URL}


def test_brief_page_is_listed_under_its_stage_in_artifacts():
    row = find_row(compose.compose(child_without_records()), "demo", "56")

    by_stage = {g["stage"]: g["items"] for g in row["artifacts"]}
    assert by_stage["briefing"] == [{"label": "#56 こうします", "url": BRIEF_URL}]


def test_stage_without_records_is_estimated_from_the_unanswered_brief():
    row = find_row(compose.compose(child_without_records()), "demo", "56")

    assert (row["stage"], row["stage_estimated"], row["status"]) == ("briefing", True, "active")


def test_row_with_a_running_child_is_not_shown_as_not_started():
    data = child_without_records(grill={"topics": []}, briefs=[], sessions=[just_stopped()])

    row = find_row(compose.compose(data), "demo", "56")

    assert (row["stage"], row["stage_estimated"], row["waiting"]) == ("plan", True, [])


def test_recorded_stage_wins_unless_a_page_shows_the_child_is_further_on():
    ahead = child_without_records(records={("demo", "56"): [step("test_review", issue=56)]})
    level = child_without_records(records={("demo", "56"): [step("briefing", issue=56)]})

    row = find_row(compose.compose(ahead), "demo", "56")

    assert (row["stage"], row["stage_estimated"]) == ("briefing", True)  # 実装前の説明が出ているので、記録より先
    assert find_row(compose.compose(level), "demo", "56")["stage_estimated"] is False
    assert row["waiting"][0]["url"] == BRIEF_URL  # 返事待ちのページは記録の段階と関係なく出す


def test_answered_brief_is_no_longer_waiting_and_moves_the_estimate_to_implement():
    data = child_without_records(briefs=[brief(answered=True)], sessions=[just_stopped()])

    row = find_row(compose.compose(data), "demo", "56")

    assert (row["stage"], row["waiting"], row["focus"]) == ("implement", [], None)


def test_brief_is_tied_to_the_project_that_has_the_same_worktree():
    data = child_without_records(projects={"demo": {"path": "/work/demo"}, "other": {"path": "/work/other"}},
                                 gh={"demo": {"issues": [issue(56)], "prs": []},
                                     "other": {"issues": [issue(56)], "prs": []}})

    board = compose.compose(data)

    assert find_row(board, "demo", "56")["waiting"][0]["url"] == BRIEF_URL
    assert find_row(board, "other", "56")["waiting"] == []


def test_waiting_sheets_name_their_stage():
    data = inputs(gh={"demo": {"issues": [issue(5)], "prs": []}},
                  grill={"topics": [grill_topic("tr-5-export", issue=5, kind="test-review"),
                                    grill_topic("demo-5-export", issue=5, kind="計画")]})

    row = find_row(compose.compose(data), "demo", "5")

    assert [w["label"] for w in row["waiting"]] == ["返事待ち: テストケース", "返事待ち: 計画の質問票"]
    assert row["waiting"][0]["url"] == "/grill/grill-tr-5-export.html"


def test_brief_alone_does_not_bring_back_a_row():
    data = inputs(worktrees={"demo": ["56-sticky-header"]}, briefs=[brief("plan-56-sticky-header")])

    board = compose.compose(data)

    assert board["tabs"][0]["rows"] == []


def test_waiting_sheet_says_how_many_questions_are_open():
    sheet = {**grill_topic("demo-5-export", issue=5, kind="計画"), "question_count": 4}
    data = inputs(gh={"demo": {"issues": [issue(5)], "prs": []}}, grill={"topics": [sheet]})

    row = find_row(compose.compose(data), "demo", "5")

    assert [w["label"] for w in row["waiting"]] == ["返事待ち: 計画の質問票(4 問)"]

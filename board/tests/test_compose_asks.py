"""確認ごと(flow ask): 行の返事待ちに「確認 n 件」、枠で 1 件ずつ答える。答えたものは履歴へ。"""
from __future__ import annotations

from samples import NOW, find_row, grill_topic, inputs, issue, session, step, ts

import compose

ASKED = ts(NOW - 60)  # 古いと返事待ちに「待ち」が付く


def ask(ask_id: str, text: str, options=(), recommend=None, sid="sid-demo-7") -> dict:
    return {"ts": ASKED, "kind": "ask", "ask_id": ask_id, "text": text, "options": list(options),
            "recommend": recommend, "session_id": sid, "cwd": "/work/demo/.claude/worktrees/7-export"}


def test_open_questions_are_waiting_on_their_row_and_listed_for_answering():
    data = inputs(records={("demo", "7"): [step("implement", issue=7), ask("a1", "列の名前は", ["件数", "数"], 1),
                                           ask("a2", "色は")]},
                  gh={"demo": {"issues": [issue(7)], "prs": []}})

    row = find_row(compose.compose(data), "demo", "7")

    assert [w["label"] for w in row["waiting"]] == ["返事待ち: 確認 2 件"]
    assert row["asks"] == [
        {"ask_id": "a1", "kind": "ask", "text": "列の名前は", "options": ["件数", "数"], "recommend": 1, "ts": ASKED},
        {"ask_id": "a2", "kind": "ask", "text": "色は", "options": [], "recommend": None, "ts": ASKED}]


def test_answered_question_leaves_waiting_and_stays_in_history():
    lines = [step("implement", issue=7), ask("a1", "列の名前は", ["件数", "数"], 1),
             {"ts": "2026-09-01T12:00:00", "kind": "answer", "ask_id": "a1", "answer": "件数"}]
    data = inputs(records={("demo", "7"): lines}, gh={"demo": {"issues": [issue(7)], "prs": []}})

    row = find_row(compose.compose(data), "demo", "7")

    assert (row["asks"], row["waiting"]) == ([], [])
    assert [h["text"] for h in row["history"][:2]] == ["答えた: 列の名前は → 件数", "確認: 列の名前は"]


def test_hub_questions_about_the_whole_project_are_on_the_hub_row():
    data = inputs(records={("demo", "_hub"): [ask("h1", "次はどれから", sid="sid-demo_hub"), ask("h2", "版の名前")]},
                  sessions=[session("demo_hub", "/work/demo", minutes_ago=4)])

    hub = compose.compose(data)["tabs"][0]["hub"]

    assert [a["ask_id"] for a in hub["row"]["asks"]] == ["h1", "h2"]
    assert hub["row"]["waiting"][0]["label"] == "返事待ち: 確認 2 件"
    assert hub["label"] == "Waiting 4m"


def test_draft_approval_without_a_running_hub_is_kept_until_the_hub_runs():
    draft = {"ts": "2026-09-01T11:00:00", "kind": "pr_draft", "draft_id": "abc123def456", "title": "feat: x",
             "body": "本文", "issue": 7}
    lines = [step("review", issue=7), draft]
    with_hub = inputs(records={("demo", "7"): lines}, gh={"demo": {"issues": [issue(7)], "prs": []}},
                      sessions=[session("demo_hub", "/work/demo")])
    without = inputs(records={("demo", "7"): lines}, gh={"demo": {"issues": [issue(7)], "prs": []}})

    assert find_row(compose.compose(with_hub), "demo", "7")["approve"] == {"enabled": True, "reason": None}
    assert find_row(compose.compose(without), "demo", "7")["approve"] == {
        "enabled": True, "reason": "hub(demo_hub)が動いていない。承認は記録し、hub が動いたら届ける"}
    nameless = {**without, "projects": {"demo": {"path": "/work/demo"}}}
    assert find_row(compose.compose(nameless), "demo", "7")["approve"]["enabled"] is False


def test_pr_url_recorded_by_the_hub_shows_in_the_row_links():
    lines = [step("review", issue=7),
             {"ts": "2026-09-01T12:00:00", "kind": "report", "text": "PR を作った", "issue": 7,
              "links": {"PR": "https://example.invalid/demo/pull/70"}}]
    data = inputs(records={("demo", "7"): lines}, gh={"demo": {"issues": [issue(7)], "prs": []}})

    links = find_row(compose.compose(data), "demo", "7")["links"]

    assert {"label": "PR", "url": "https://example.invalid/demo/pull/70", "ci": None} in links


def test_closed_issue_with_an_open_question_is_listed_as_active_until_answered():
    lines = [step("done", issue=7), ask("a1", "描き直すか", ["描き直す", "このまま"], 0)]
    gh = {"demo": {"issues": [issue(7, state="CLOSED")], "prs": []}}

    waiting = find_row(compose.compose(inputs(records={("demo", "7"): lines}, gh=gh)), "demo", "7")
    answered = find_row(compose.compose(inputs(records={("demo", "7"): lines + [
        {"ts": "2026-09-01T12:00:00", "kind": "answer", "ask_id": "a1", "answer": "このまま"}]}, gh=gh)), "demo", "7")

    assert (waiting["stage"], waiting["status"]) == ("done", "active")  # 段階は完了のまま、絞り込みは進行中
    assert (answered["stage"], answered["status"]) == ("done", "done")


def test_ask_that_only_points_to_the_open_questionnaire_is_not_shown_twice():
    nudge = ask("a1", "計画の質問票(3 問)に答えてください", ["質問票で答える"])
    nudge2 = ask("a3", "実装前の説明を読んで、末尾の回答欄で答えてください", ["このまま進める", "直す"], 1)
    real = ask("a2", "色は", ["赤", "青"])
    lines = [step("plan", issue=7), nudge, real, nudge2]
    gh = {"demo": {"issues": [issue(7)], "prs": []}}

    open_sheet = find_row(compose.compose(inputs(records={("demo", "7"): lines}, gh=gh,
                                                 grill={"topics": [grill_topic("demo-7-export", issue=7)]})), "demo", "7")
    no_sheet = find_row(compose.compose(inputs(records={("demo", "7"): lines}, gh=gh)), "demo", "7")

    assert [a["ask_id"] for a in open_sheet["asks"]] == ["a2"]  # 質問票はページとして出ているので、促しだけの確認は出さない
    assert [a["ask_id"] for a in no_sheet["asks"]] == ["a1", "a2", "a3"]  # ページが無ければ、促しも答えられるように出す
    answered = find_row(compose.compose(inputs(records={("demo", "7"): lines}, gh=gh, grill={
        "topics": [grill_topic("demo-7-export", issue=7, state="answered")]})), "demo", "7")
    assert [a["ask_id"] for a in answered["asks"]] == ["a2"]  # 質問票に答えたあとも、促しは戻ってこない


def test_open_pr_without_an_issue_is_not_a_row_but_listed_under_the_tab():
    data = inputs()
    data["gh"] = {"demo": {"issues": [], "prs": [{"number": 34, "title": "chore: 記録に移す", "state": "OPEN",
                                                   "url": "https://github.com/o/r/pull/34", "headRefName": "chore/x"}]}}

    board = compose.compose(data)

    tab = next(t for t in board["tabs"] if t["project"] == "demo")
    assert all(not r["topic"].startswith("pr-") for r in tab["rows"])
    assert [(p["number"], p["title"]) for p in tab["loose_prs"]] == [(34, "chore: 記録に移す")]


def test_other_tab_is_hidden_unless_shown():
    data = inputs(grill={"topics": [grill_topic("loose-sheet", project=None)]})

    hidden = next(t for t in compose.compose(data)["tabs"] if t["project"] is None)
    shown = next(t for t in compose.compose({**data, "tab_visibility": {"_other": "show"}})["tabs"] if t["project"] is None)

    assert (hidden["visibility"], hidden["setting_key"]) == ("hide", "_other")
    assert shown["visibility"] == "show"


def test_tabs_follow_the_saved_order_then_names():
    data = inputs(projects={"a": {"hub": "a_hub", "path": "/w/a"}, "b": {"hub": "b_hub", "path": "/w/b"},
                            "c": {"hub": "c_hub", "path": "/w/c"}})
    data["tab_order"] = ["c", "a"]

    assert [t["project"] for t in compose.compose(data)["tabs"] if t["project"]] == ["c", "a", "b"]

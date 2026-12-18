"""完了した題材と、回答欄の無い実装前の説明は、返事待ちにしない(確認・詰まった・案は、完了でも待つ)。"""
from __future__ import annotations

from pathlib import Path

from samples import find_row, grill_topic, inputs, issue, session

import briefs
import compose


def brief(topic: str = "plan-56-sticky-header", form: bool | None = None) -> dict:
    b = {"file": f"20261128-{topic}.html", "topic": topic, "round": 1, "answered": False,
         "title": "#56 こうします", "date": "20261128"}
    return b if form is None else {**b, "form": form}


def row_for(issue_state: str = "OPEN", **over) -> dict:
    base = dict(
        gh={"demo": {"issues": [{**issue(56, "表の見出しを固定する"), "state": issue_state}], "prs": []}},
        sessions=[session("demo-56", "/work/demo/.claude/worktrees/56-sticky-header", minutes_ago=5)],
        worktrees={"demo": ["56-sticky-header"]},
    )
    return find_row(compose.compose(inputs(**{**base, **over})), "demo", "56")


def test_unanswered_brief_on_a_done_topic_is_not_waiting():
    row = row_for("CLOSED", briefs=[brief()])

    assert (row["stage"], row["waiting"], row["status"]) == ("done", [], "done")


def test_unanswered_sheet_on_a_done_topic_is_not_waiting():
    row = row_for("CLOSED", grill={"topics": [grill_topic("demo-56-sticky-header", issue=56)]})

    assert (row["stage"], row["waiting"], row["status"]) == ("done", [], "done")


def test_brief_without_an_answer_form_is_never_waiting():
    row = row_for(briefs=[brief(form=False)])

    assert row["waiting"] == []


def test_brief_with_an_answer_form_on_an_open_topic_still_waits():
    row = row_for(briefs=[brief(form=True)])

    assert [w["what"] for w in row["waiting"]] == ["実装前の説明"]


def test_scan_tells_whether_the_page_has_an_answer_form(tmp_path: Path):
    (tmp_path / "20261128-plan-56-a.html").write_text(
        '<html><body><form data-topic="plan-56-a" data-round="1"></form></body></html>', encoding="utf-8")
    (tmp_path / "20261128-plan-57-b.html").write_text("<html><body>説明だけ</body></html>", encoding="utf-8")

    found = {b["topic"]: b["form"] for b in briefs.scan(tmp_path)}

    assert found == {"plan-56-a": True, "plan-57-b": False}

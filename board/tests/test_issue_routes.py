"""issue 案の承認は 4 択: issue なし + 全自動 / issue + 全自動 / issue + UI 確認 / issue + 質問票。
選んだ進め方が記録に残り、hub への知らせに進め方が書かれる。"""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from samples import find_row, inputs, issue
from test_server import deliver_now, request, sent_to

import actions
import compose
import confirms
import outbox
import records

pytestmark = pytest.mark.integration


def _issue_draft(root: Path) -> None:
    records.append(root, "demo", "memo", {"kind": "issue_draft", "draft_id": "aaa111bbb222", "title": "feat: メモ",
                                          "body": "本文"})


@pytest.mark.parametrize("route, words", [
    ("direct", ["issue は作らない", "マージまで"]),
    ("auto", ["ui:none", "マージまで", "flow withdraw"]),
    ("ui", ["ui:detail", "ui-check"]),
    ("grill", ["計画の質問票"]),
])
def test_each_route_is_recorded_and_told_to_the_hub(app, board_root: Path, route: str, words: list[str]):
    _issue_draft(board_root)

    actions.approve(board_root, "demo", "memo", "aaa111bbb222", route=route)
    deliver_now(app)

    [entry] = [e for e in records.read(board_root, "demo", "memo") if e["kind"] == "approve"]
    assert entry["route"] == route
    [(to, text)] = sent_to(app)
    assert to == "demo_hub" and "feat: メモ" in text
    assert all(w in text for w in words), text


def test_unknown_route_or_route_on_a_pr_draft_is_refused(board_root: Path):
    _issue_draft(board_root)
    records.append(board_root, "demo", "5", {"kind": "pr_draft", "draft_id": "ccc333ddd444", "title": "x", "body": ""})

    with pytest.raises(ValueError):
        actions.approve(board_root, "demo", "memo", "aaa111bbb222", route="yolo")
    with pytest.raises(ValueError):
        actions.approve(board_root, "demo", "5", "ccc333ddd444", route="auto")


def test_route_over_http_is_checked(base: int, board_root: Path):
    _issue_draft(board_root)
    body = {"project": "demo", "topic": "memo", "draft_id": "aaa111bbb222"}

    bad = request(base, "POST", "/api/approve", {**body, "route": 3})
    good = request(base, "POST", "/api/approve", {**body, "route": "ui"})

    assert bad[0] == 400
    assert good[0] == 200 and json.loads(good[2])["ok"] is True


def test_the_answer_shows_the_chosen_route():
    lines = [{"ts": "2026-09-01T10:00:00", "kind": "issue_draft", "draft_id": "aaa111bbb222", "title": "feat: メモ", "body": ""},
             {"ts": "2026-09-01T10:01:00", "kind": "approve", "draft_id": "aaa111bbb222", "draft_kind": "issue_draft",
              "title": "feat: メモ", "merge": False, "route": "ui"}]
    row = find_row(compose.compose(inputs(records={("demo", "memo"): lines})), "demo", "memo")

    assert row["drafts"] == []
    assert any("issue + UI 確認" in h["text"] for h in row["history"])


@pytest.mark.parametrize("route", [[], {}, ["ui"], "", 3, True])
def test_odd_routes_over_http_are_400(base: int, board_root: Path, route):
    _issue_draft(board_root)
    body = {"project": "demo", "topic": "memo", "draft_id": "aaa111bbb222", "route": route}

    assert request(base, "POST", "/api/approve", body)[0] == 400


def test_odd_route_or_route_with_merge_is_refused_directly(board_root: Path):
    _issue_draft(board_root)

    with pytest.raises(ValueError):
        actions.approve(board_root, "demo", "memo", "aaa111bbb222", route=[])  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        actions.approve(board_root, "demo", "memo", "aaa111bbb222", merge=True, route="auto")


def _approved(route) -> dict:
    lines = [{"ts": "2026-09-01T10:00:00", "kind": "issue_draft", "draft_id": "aaa111bbb222", "title": "feat: メモ", "body": ""},
             {"ts": "2026-09-01T10:01:00", "kind": "approve", "draft_id": "aaa111bbb222", "draft_kind": "issue_draft",
              "title": "feat: メモ", "merge": False, **({} if route is None else {"route": route})}]
    return find_row(compose.compose(inputs(records={("demo", "memo"): lines})), "demo", "memo")


@pytest.mark.parametrize("route", [None, "zzz", ["ui"]])
def test_old_or_odd_route_records_fall_back_to_plain_approval(route):
    row = _approved(route)

    assert "承認した: feat: メモ" in [h["text"] for h in row["history"]]


def test_plain_issue_approval_message_is_unchanged():
    draft = {"kind": "issue_draft", "draft_id": "aaa111bbb222", "title": "feat: メモ"}

    for route in (None, "zzz", ["ui"]):
        text = outbox.approval_message("demo", "memo", draft, False, route)
        assert "が承認された" in text and "記録の全文で GitHub に作ってください" in text
    assert confirms.approve_text({"route": ["ui"]}) == "承認"
    assert confirms.approve_text({"route": "grill"}) == "承認(issue + 質問票)"

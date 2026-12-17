"""R9 承認: 画面は記録に書くだけ。hub へは配達係が 1 回届ける(届かなければ間を空けて送り直す)。"""
from __future__ import annotations

from pathlib import Path

import pytest
from fakes import FakeCourier
from samples import NOW
from test_server import deliver_now

import actions
import records

pytestmark = pytest.mark.integration


def _draft(root: Path) -> None:
    records.append(root, "demo", "5", {"kind": "pr_draft", "draft_id": "abc123def456", "title": "feat: 書き出し",
                                       "body": "本文", "issue": 5})


def test_r9_approve_appends_once_and_notifies_hub_once(app, board_root: Path):
    _draft(board_root)

    first = actions.approve(board_root, "demo", "5", "abc123def456")
    second = actions.approve(board_root, "demo", "5", "abc123def456")
    deliver_now(app)
    deliver_now(app)

    assert (first["already"], second["already"]) == (False, True)
    approvals = [e for e in records.read(board_root, "demo", "5") if e["kind"] == "approve"]
    assert len(approvals) == 1 and approvals[0]["draft_kind"] == "pr_draft"
    [(to, text)] = app.courier.sent
    assert to == "demo_hub"
    assert "PR 案" in text and "feat: 書き出し" in text and "承認" in text


def test_r9_a_failed_notice_is_retried_later_without_pressing_again(app, board_root: Path):
    _draft(board_root)
    actions.approve(board_root, "demo", "5", "abc123def456")
    app.courier, app.tmux = FakeCourier(ok=False), None
    deliver_now(app)
    app.courier = FakeCourier(ok=True)

    soon = deliver_now(app)
    app.collector.data["now"] = NOW + 40
    later = deliver_now(app)
    again = deliver_now(app)

    assert (soon, len(later), again) == ([], 1, [])
    assert len(app.courier.sent) == 1
    tries = [e["delivered"] for e in records.read(board_root, "demo", "5") if e["kind"] == "sent"]
    assert tries == [False, True]


def test_approving_with_merge_asks_the_hub_to_merge_and_records_it(app, board_root: Path):
    _draft(board_root)

    actions.approve(board_root, "demo", "5", "abc123def456", merge=True)
    deliver_now(app)

    [entry] = [e for e in records.read(board_root, "demo", "5") if e["kind"] == "approve"]
    assert entry["merge"] is True
    assert "マージまで" in app.courier.sent[0][1]


def test_plain_approval_says_not_to_merge(app, board_root: Path):
    _draft(board_root)

    actions.approve(board_root, "demo", "5", "abc123def456")
    deliver_now(app)

    [entry] = [e for e in records.read(board_root, "demo", "5") if e["kind"] == "approve"]
    assert entry["merge"] is False
    assert "マージはしない" in app.courier.sent[0][1]


def test_fix_request_goes_to_the_rows_session_and_ends_the_wait(app, board_root: Path):
    _draft(board_root)

    actions.revise(board_root, "demo", "5", "abc123def456", "題を短く")
    approve_after = actions.approve(board_root, "demo", "5", "abc123def456")
    deliver_now(app)

    assert approve_after["already"] is True  # 「直して」と承認は、どちらか 1 回分
    want = "board: PR 案「feat: 書き出し」(draft abc123def456)を直して: 題を短く。直したら flow pr-draft で出し直して"
    assert app.courier.sent == [("demo-5", want)]

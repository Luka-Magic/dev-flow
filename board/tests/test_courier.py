"""配達係: 書いた直後に起こされる。自動の送りを切っても、ユーザーの操作は届ける。dry-run は種類ごとに出す。"""
from __future__ import annotations

import outbox
from samples import mask_ids
from deliver import clean_text
import io
import threading
from pathlib import Path

import pytest
from test_server import deliver_now, pane_of

import actions
import courier
import records

pytestmark = pytest.mark.integration


def _child_draft(root: Path) -> None:
    records.append(root, "demo", "5", {"kind": "pr_draft", "draft_id": "d1d1d1d1d1d1", "title": "feat: x", "body": "",
                                       "issue": 5})


def test_switching_automatic_sends_off_still_delivers_what_the_user_did(app, board_root: Path):
    _child_draft(board_root)  # 子の PR 案 → hub への知らせ(自動)
    actions.instruct(board_root, "demo", "5", "CI を見て")
    app.auto_send = False

    deliver_now(app)

    assert mask_ids(app.tmux.sent) == [(pane_of(app, "demo-5"), clean_text(outbox.instruction_message("CI を見て", "i-ID")))]
    assert app.courier.sent == []
    app.auto_send = True
    deliver_now(app)
    assert app.courier.sent[0] == ("demo_hub", "board: demo #5 の PR 案が出た。確かめて。要件と照らした結果も flow report で行に書いて(手順: ~/.claude/skills/dev-flow/parallel/requirements.md)")


def test_the_watcher_runs_right_away_when_woken():
    ran = threading.Event()
    watcher = courier.Watcher(ran.set, interval=60)
    watcher.start()

    watcher.wake()

    assert ran.wait(2)
    watcher.stop()


def test_dry_run_lists_by_kind_and_what_automatic_sends_would_add(app, board_root: Path):
    _child_draft(board_root)
    actions.instruct(board_root, "demo", "5", "CI を見て")
    app.auto_send = False
    out = io.StringIO()

    courier.print_plan(app, wait_for_github=0, out=out)

    text = out.getvalue()
    assert "自動の送り 切" in text and "  指示: 1 件" in text and "  承認: 0 件" in text
    assert "自動の送りを入れたら足されるもの 1 件" in text and "  案が出た知らせ: 1 件" in text
    assert app.courier.sent == []


def test_a_send_whose_record_failed_is_not_sent_again(app, board_root: Path):
    actions.instruct(board_root, "demo", "5", "CI を見て")
    actions.instruct(board_root, "demo", "5", "README も")
    real = records.append
    calls = []

    def flaky(root, project, topic, entry):
        calls.append(entry.get("kind"))
        if entry.get("kind") == "sent" and len(calls) == 1:
            raise OSError("disk full")
        return real(root, project, topic, entry)

    records.append = flaky
    try:
        deliver_now(app)
        deliver_now(app)
    finally:
        records.append = real

    assert [mask_ids(t) for _, t in app.tmux.sent] == [clean_text(outbox.instruction_message("CI を見て", "i-ID")), clean_text(outbox.instruction_message("README も", "i-ID"))]  # 記録に失敗しても二度送らず、残りも送る

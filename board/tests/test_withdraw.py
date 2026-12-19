"""案の取り下げ: 出した側が `flow withdraw` で記録すると、承認と同じく承認待ちから消え、履歴に「取り下げ」と出る。"""
from __future__ import annotations

from pathlib import Path

import actions
import confirms
import detail
import flow
import records
import rows
from rows import Topic

DRAFT = {"kind": "issue_draft", "draft_id": "02bf31e88fe5", "title": "表示を直す", "body": "本文"}


def _withdraw(root: Path, *extra: str) -> int:
    return flow.main(["withdraw", "02bf31e88fe5", "--project", "demo", "--topic", "_hub", *extra],
                     cwd=root, env={"BOARD_ROOT": str(root)})


def test_withdrawn_draft_is_no_longer_pending_and_history_says_so(board_root: Path):
    records.append(board_root, "demo", "_hub", DRAFT)

    assert _withdraw(board_root, "--reason", "起票済み(#14)") == 0

    lines = records.read(board_root, "demo", "_hub")
    assert rows.pending_drafts(lines) == []
    assert confirms.open_drafts(confirms.pending(confirms.items(Topic("demo", "_hub", records=lines)))) == []
    entry = lines[-1]
    assert (entry["kind"], entry["draft_kind"], entry["title"]) == ("withdraw", "issue_draft", "表示を直す")
    assert detail.history_text(entry) == "取り下げ: 表示を直す(起票済み(#14))"


def test_closed_draft_shows_the_withdrawal_as_its_answer(board_root: Path):
    records.append(board_root, "demo", "_hub", DRAFT)
    _withdraw(board_root)

    [c] = [c for c in confirms.items(Topic("demo", "_hub", records=records.read(board_root, "demo", "_hub")))
           if c["kind"] == "issue_draft"]
    assert c["answer"]["text"] == "取り下げ" and c["answer"]["approve"] is False


def test_withdrawing_an_unknown_draft_fails_and_records_nothing(board_root: Path):
    records.append(board_root, "demo", "_hub", DRAFT)

    assert flow.main(["withdraw", "ffffffffffff", "--project", "demo", "--topic", "_hub"],
                     cwd=board_root, env={"BOARD_ROOT": str(board_root)}) == 2
    assert [x["kind"] for x in records.read(board_root, "demo", "_hub")] == ["issue_draft"]


def test_a_withdrawn_draft_cannot_be_approved_afterwards(board_root: Path):
    records.append(board_root, "demo", "_hub", DRAFT)
    _withdraw(board_root)

    res = actions.approve(board_root, "demo", "_hub", "02bf31e88fe5")

    assert (res["already"], res["reply"]) == (True, "withdraw")
    assert not any(x["kind"] == "approve" for x in records.read(board_root, "demo", "_hub"))


def test_other_pending_drafts_stay(board_root: Path):
    records.append(board_root, "demo", "_hub", DRAFT)
    _withdraw(board_root)
    records.append(board_root, "demo", "_hub", {**DRAFT, "draft_id": "aaaaaaaaaaaa", "title": "残す案"})

    assert [d["title"] for d in rows.pending_drafts(records.read(board_root, "demo", "_hub"))] == ["残す案"]

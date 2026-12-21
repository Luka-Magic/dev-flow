"""配達の宛先と届け方(純粋関数): 記録にあるものを、記録の種類から決まる宛先へ、届くまで 1 回ずつ。"""
from __future__ import annotations

import time

from samples import NOW, find_row, inputs, issue, session, step

import compose
import outbox

CHILD = "/work/demo/.claude/worktrees/7-export"


def _ts(epoch: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(epoch))


def _data(lines, child_status="idle", hub_status="idle", hub=True, child=True, hub_lines=()) -> dict:
    ss = []
    if child:
        ss.append(session("demo-7", CHILD, status=child_status, minutes_ago=10))
    if hub:
        ss.append(session("demo_hub", "/work/demo", status=hub_status, minutes_ago=10))
    return inputs(projects={"demo": {"hub": "demo_hub", "path": "/work/demo", "wrapper": "/opt/bin/demo-parallel.sh"}},
                  records={("demo", "7"): [step("implement", issue=7), *lines], ("demo", "_hub"): list(hub_lines)},
                  gh={"demo": {"issues": [issue(7)], "prs": []}}, sessions=ss)


def _due(data, auto=True) -> list[tuple]:
    return [(x["kind"], x["target"]["name"], x["text"]) for x in outbox.due(compose.compose(data), auto)]


def instruct(text="テストを先に直して", key="i-1", at=NOW - 5) -> dict:
    return {"ts": _ts(at), "kind": "instruct", "deliver_id": key, "text": text}


def sent(key, delivered=True, at=NOW - 3, to="session") -> dict:
    return {"ts": _ts(at), "kind": "sent", "for": key, "to": to, "text": "…", "sent_at": at,
            "delivered": delivered, "via": "courier" if delivered else None, "error": None if delivered else "x"}


def test_an_instruction_goes_to_the_rows_session_once_even_while_it_works():
    [(kind, to, text)] = _due(_data([instruct()], child_status="busy"))
    assert (kind, to) == ("instruction", "demo-7")
    assert text.startswith("board: ユーザーからの指示: テストを先に直して") and "flow speech --reply-to i-1" in text
    assert _due(_data([instruct(), sent("i-1")])) == []


def test_a_failed_delivery_is_retried_after_a_while():
    failed = [instruct(at=NOW - 100), sent("i-1", delivered=False, at=NOW - 10)]
    later = [instruct(at=NOW - 100), sent("i-1", delivered=False, at=NOW - 40)]

    assert _due(_data(failed)) == []
    assert [k for k, *_ in _due(_data(later))] == ["instruction"]


def test_without_a_session_the_instruction_waits_and_says_so():
    row = find_row(compose.compose(_data([instruct()], child=False)), "demo", "7")

    [item] = row["outbox"]
    assert (item["state"], item["label"]) == ("no_target", "指示: 宛先のセッションがいない。動いたら届ける")


def test_answers_go_to_the_asker_and_replies_to_stuck_go_to_the_child():
    ask = {"ts": _ts(NOW - 60), "kind": "ask", "ask_id": "a1", "text": "色は", "options": [], "recommend": None,
           "session_id": "sid-demo_hub", "cwd": "/work/demo"}
    stuck = {"ts": _ts(NOW - 60), "kind": "stuck", "text": "DB に入れない", "stuck_id": "s1"}
    lines = [ask, stuck,
             {"ts": _ts(NOW - 5), "kind": "answer", "ask_id": "a1", "answer": "青", "deliver_id": "n-1"},
             {"ts": _ts(NOW - 5), "kind": "answer", "ask_id": "s1", "answer": "docker を起こして", "deliver_id": "n-2"}]

    got = _due(_data(lines), auto=False)

    assert got == [("answer", "demo_hub", "board: 確認 a1 への回答: 青。質問: 色は"),
                   ("stuck_reply", "demo-7", "board: 詰まった「DB に入れない」への返事: docker を起こして")]


def test_approval_and_fix_requests_go_to_their_targets():
    draft = {"ts": _ts(NOW - 60), "kind": "pr_draft", "draft_id": "d1", "title": "feat: x", "body": "本文", "issue": 7}
    approve = {"ts": _ts(NOW - 5), "kind": "approve", "draft_id": "d1", "merge": True, "deliver_id": "p-1",
               "draft_kind": "pr_draft", "title": "feat: x"}
    revise = {"ts": _ts(NOW - 5), "kind": "revise", "draft_id": "d2", "text": "題を短く", "deliver_id": "r-1"}
    draft2 = {**draft, "kind": "issue_draft", "draft_id": "d2", "title": "子の issue"}

    got = _due(_data([draft, approve, draft2, revise], hub_status="busy"), auto=False)

    assert [(k, n) for k, n, _ in got] == [("approve", "demo_hub"), ("revise", "demo-7")]
    assert "マージまで頼まれた" in got[0][2]
    assert got[1][2] == "board: issue 案「子の issue」(draft d2)を直して: 題を短く。直したら flow issue-draft で出し直して"


def test_child_drafts_and_stuck_are_told_to_a_stopped_hub_only_when_automatic_sends_are_on():
    lines = [{"ts": _ts(NOW - 60), "kind": "pr_draft", "draft_id": "d1", "title": "feat: x", "body": "", "issue": 7},
             {"ts": _ts(NOW - 50), "kind": "stuck", "text": "CI が赤い", "stuck_id": "s1"}]

    assert _due(_data(lines)) == [("draft_notice", "demo_hub", "board: demo #7 の PR 案が出た。確かめて。要件と照らした結果も flow report で行に書いて(手順: ~/.claude/skills/dev-flow/parallel/requirements.md)"),
                                  ("stuck_notice", "demo_hub", "board: demo #7 が詰まった: CI が赤い")]
    assert _due(_data(lines), auto=False) == []
    assert _due(_data(lines, hub_status="busy")) == []


def test_stuck_is_still_told_to_the_hub_when_the_child_records_more_right_after():
    """子が詰まったのすぐあとに段階や報告を書いても(hub の手が空く前でも)、答えが付くまでは hub へ知らせる。"""
    lines = [{"ts": _ts(NOW - 50), "kind": "stuck", "text": "テストケースを書き直して", "stuck_id": "s1"},
             {"ts": _ts(NOW - 50), "kind": "step", "stage": "ui_check"},
             {"ts": _ts(NOW - 40), "kind": "report", "text": "UI 確認が終わった"}]

    assert _due(_data(lines)) == [("stuck_notice", "demo_hub", "board: demo #7 が詰まった: テストケースを書き直して")]


def test_an_answered_stuck_is_not_told():
    lines = [{"ts": _ts(NOW - 50), "kind": "stuck", "text": "CI が赤い", "stuck_id": "s1"},
             {"ts": _ts(NOW - 40), "kind": "answer", "ask_id": "s1", "answer": "見る"}]

    assert "stuck_notice" not in [k for k, _, _ in _due(_data(lines))]


def test_only_the_latest_child_count_is_told():
    hub_lines = [{"ts": _ts(NOW - 20), "kind": "slots", "max": 2, "by": "board", "deliver_id": "c-1"},
                 {"ts": _ts(NOW - 10), "kind": "slots", "max": 4, "by": "board", "deliver_id": "c-2"}]

    [(kind, name, text)] = _due(_data([], hub_lines=hub_lines), auto=False)

    assert (kind, name) == ("slots", "demo_hub") and "子の数が 4 になった" in text


def test_old_or_legacy_records_are_never_sent():
    old = instruct(at=NOW - outbox.HORIZON - 10)
    legacy_answer = {"ts": _ts(NOW - 5), "kind": "answer", "ask_id": "a1", "answer": "青"}  # 前の版(deliver_id が無い)

    assert _due(_data([old, legacy_answer])) == []


def test_broken_lines_are_skipped_instead_of_stopping_the_board():
    broken = [{"ts": _ts(NOW - 5), "kind": "approve", "draft_id": ["x"], "deliver_id": "p-1"},
              {"ts": _ts(NOW - 5), "kind": "instruct", "text": "", "deliver_id": "i-2"}, instruct()]

    assert [k for k, *_ in _due(_data(broken))] == ["instruction"]


def test_after_many_failures_it_gives_up_and_says_so():
    tries = [sent("i-1", delivered=False, at=NOW - 4000 + i) for i in range(outbox.MAX_TRIES)]

    row = find_row(compose.compose(_data([instruct(at=NOW - 5000), *tries])), "demo", "7")

    assert [(o["state"], o["label"]) for o in row["outbox"]] == [("gave_up", "指示: 何度送っても届かなかった(x)")]


def test_given_up_item_disappears_once_a_later_delivery_gets_through():
    tries = [sent("i-1", delivered=False, at=NOW - 4000 + i) for i in range(outbox.MAX_TRIES)]
    later_ok = [instruct(key="i-2", at=NOW - 100), sent("i-2", delivered=True, at=NOW - 90)]

    row = find_row(compose.compose(_data([instruct(at=NOW - 5000), *tries, *later_ok])), "demo", "7")

    assert row["outbox"] == []


def test_given_up_item_stays_when_the_later_success_went_to_another_destination():
    tries = [sent("i-1", delivered=False, at=NOW - 4000 + i) for i in range(outbox.MAX_TRIES)]
    hub_ok = sent("notice:x", delivered=True, at=NOW - 90, to="hub")

    row = find_row(compose.compose(_data([instruct(at=NOW - 5000), *tries, hub_ok])), "demo", "7")

    assert [o["state"] for o in row["outbox"]] == ["gave_up"]


def test_given_up_item_stays_when_the_only_success_was_before_it_failed():
    earlier_ok = [instruct(key="i-0", at=NOW - 6000), sent("i-0", delivered=True, at=NOW - 5900)]
    tries = [sent("i-1", delivered=False, at=NOW - 4000 + i) for i in range(outbox.MAX_TRIES)]

    row = find_row(compose.compose(_data([*earlier_ok, instruct(at=NOW - 5000), *tries])), "demo", "7")

    assert [o["state"] for o in row["outbox"]] == ["gave_up"]


def test_compact_waits_until_the_session_is_idle_and_goes_by_tmux_only():
    line = {"ts": _ts(NOW - 5), "kind": "compact", "deliver_id": "c-1"}

    assert _due(_data([line], child_status="busy")) == []  # 作業中は打たない
    [item] = outbox.due(compose.compose(_data([line])))
    assert (item["kind"], item["text"], item["tmux_only"]) == ("compact", "/compact", True)


def test_stop_types_exit_by_tmux_once_the_session_is_idle():
    line = {"ts": _ts(NOW - 5), "kind": "stop", "deliver_id": "x-1"}

    assert _due(_data([line], child_status="busy")) == []
    [item] = outbox.due(compose.compose(_data([line])))
    assert (item["kind"], item["text"], item["tmux_only"]) == ("stop", "/exit", True)


def test_a_draft_settled_by_the_done_step_is_not_told_but_one_after_it_is():
    draft = lambda d, at: {"ts": _ts(at), "kind": "pr_draft", "draft_id": d, "title": "feat: x", "body": "", "issue": 7}
    before = [draft("d1", NOW - 60), step("done", ts=_ts(NOW - 50), issue=7)]
    after = [*before, draft("d2", NOW - 40)]

    assert _due(_data(before)) == []
    assert _due(_data(after)) == [("draft_notice", "demo_hub", "board: demo #7 の PR 案が出た。確かめて。要件と照らした結果も flow report で行に書いて(手順: ~/.claude/skills/dev-flow/parallel/requirements.md)")]

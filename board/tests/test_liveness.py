"""セッションの様子を画面の言葉にする(liveness.py): いましていること・送ったものの行方・子の起動中。"""
from __future__ import annotations

import liveness
from activity import match_key

NOW = 1_800_000_000.0


def view(state: str = "working", **kw: object) -> dict:
    return {"name": "demo-7", "session_id": "s1", "state": state, "label": "Working", "minutes": 0, **kw}


def act(**kw: object) -> dict:
    return {"last_at": NOW, "turn_at": NOW, "doing": None, "doing_tool": None, "received": [], **kw}


def test_working_shows_how_long_and_what_it_is_doing():
    got = liveness.with_activity(view(), act(turn_at=NOW - 12 * 60, doing="コマンド: テストを流す"), NOW)

    assert (got["label"], got["detail"], got["quiet"]) == ("Working 12m", "コマンド: テストを流す", False)


def test_a_long_silence_while_working_is_flagged():
    got = liveness.with_activity(view(), act(turn_at=NOW - 30 * 60, last_at=NOW - 15 * 60), NOW)

    assert got["detail"] == "考えている · 最後の出力 15m 前"
    assert got["quiet"] is True


def test_asking_in_the_terminal_is_waiting_for_the_user():
    got = liveness.with_activity(view(), act(doing="ターミナルで質問への答えを待っている", doing_tool="AskUserQuestion"), NOW)

    assert (got["state"], got["label"]) == ("waiting", "Waiting")


def test_a_question_in_the_terminal_is_not_taken_for_a_permission_prompt():
    got = liveness.with_activity(view(permission=True), act(doing="質問", doing_tool="AskUserQuestion"), NOW)

    assert got["state"] == "waiting"


def test_the_same_text_sent_again_is_not_taken_for_the_earlier_one():
    key = match_key("board: ユーザーからの指示: テストを足して")
    acts = {"s1": act(received=[{"key": key, "at": NOW - 600, "read_at": NOW - 600},
                                {"key": key, "at": NOW - 65, "read_at": None}])}

    assert liveness.receipts(_lines(sent_ago=60), acts, {"s1": view()}, NOW)[0]["state"] == "queued"


def test_a_broken_record_does_not_break_the_list():
    lines = _lines() + [{"kind": "sent", "for": ["x"], "delivered": True, "sent_at": NOW}]

    assert len(liveness.receipts(lines, {}, {}, NOW)) == 1


def test_a_permission_prompt_wins_over_everything():
    got = liveness.with_activity(view(permission=True), act(), NOW)

    assert (got["state"], got["label"]) == ("permission", "許可待ち")


def test_an_idle_session_is_left_as_it_is():
    v = view("idle", label="Idle 3m")

    assert liveness.with_activity(v, act(), NOW) == v
    assert liveness.with_activity(view(), None, NOW) == view()


def _lines(text: str = "board: ユーザーからの指示: テストを足して", sent_ago: float = 60) -> list[dict]:
    return [{"kind": "instruct", "deliver_id": "d1", "text": "テストを足して", "ts": "2026-09-01T10:00:00"},
            {"kind": "sent", "for": "d1", "to": "session", "delivered": True, "sent_at": NOW - sent_ago, "text": text}]


def received(read_ago: float | None, at_ago: float = 60) -> dict:
    return {"s1": act(received=[{"key": match_key("board: ユーザーからの指示: テストを足して"), "at": NOW - at_ago,
                                 "read_at": None if read_ago is None else NOW - read_ago}])}


def test_a_message_waiting_for_the_break_says_so():
    got = liveness.receipts(_lines(sent_ago=180), received(None, at_ago=180), {"s1": view()}, NOW)

    assert got[0]["state"] == "queued"
    assert got[0]["label"] == "指示: 届いた。相手は作業中で、区切りで読む(3m 待ち)"


def test_a_read_message_says_when_and_whether_the_session_is_still_working():
    assert liveness.receipts(_lines(), received(0), {"s1": view()}, NOW)[0]["label"] == "指示: いま読んだ。作業中"
    assert liveness.receipts(_lines(), received(300), {"s1": view("idle")}, NOW)[0]["label"] == "指示: 5m 前に読んだ"


def test_a_message_not_found_in_any_record_is_only_delivered():
    assert liveness.receipts(_lines(), {}, {}, NOW)[0]["label"] == "指示: 届けた"


def test_old_ones_and_automatic_notices_are_not_shown():
    old = _lines(sent_ago=liveness.RECEIPT_WINDOW + 1)
    auto = [{"kind": "sent", "for": "notice:x", "delivered": True, "sent_at": NOW - 10, "text": "board: 案が出た"}]

    assert liveness.receipts(old + auto, {}, {}, NOW) == []


def test_only_the_newest_few_are_shown_and_a_resend_counts_once():
    lines = []
    for i in range(5):
        lines += [{"kind": "instruct", "deliver_id": f"d{i}", "text": f"{i}"},
                  {"kind": "sent", "for": f"d{i}", "delivered": True, "sent_at": NOW - 100 + i, "text": f"board: {i}"}]
    lines.append({"kind": "sent", "for": "d0", "delivered": True, "sent_at": NOW - 1, "text": "board: 0"})

    got = liveness.receipts(lines, {}, {}, NOW)

    assert [r["key"] for r in got] == ["d0", "d4", "d3"]


def test_a_child_window_without_a_session_is_starting_or_waiting_for_a_confirmation():
    assert liveness.launching("Claude Code を起動中")["label"] == "Starting"
    assert liveness.launching("Do you trust this folder?\n❯ 1. Yes, proceed\n  2. No")["label"] == "Waiting for you"

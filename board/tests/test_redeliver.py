"""届いていない回答を見つけて、自動で届け直す(見張りの判定は純粋関数。送るのは偽物)。"""
from __future__ import annotations

import time

from samples import NOW, find_row, inputs, issue, session, step

import compose
import courier
import redeliver

PATH = "/data/diagrams/answers/plan-7-export-round-1.json"


def _ts(epoch: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(epoch))


def _brief(answered_at: float | None) -> dict:
    return {"file": "20260901-plan-7-export.html", "topic": "plan-7-export", "round": 1,
            "answered": answered_at is not None, "answered_at": answered_at, "title": "#7 こうします",
            "date": "20260901"}


def _data(answered_at=NOW - 600, status="idle", minutes_ago=30, extra=(), child=True, hub=True, closed=False) -> dict:
    ss = []
    if child:
        ss.append(session("demo-7", "/work/demo/.claude/worktrees/7-export", status=status, minutes_ago=minutes_ago))
    if hub:
        ss.append(session("demo_hub", "/work/demo", minutes_ago=1))
    done = [step("done", issue=7)] if closed else []
    return inputs(records={("demo", "7"): [step("briefing", issue=7), *extra, *done]},
                  gh={"demo": {"issues": [issue(7, state="CLOSED" if closed else "OPEN")], "prs": []}},
                  sessions=ss, worktrees={"demo": ["7-export"]}, briefs=[_brief(answered_at)],
                  diagrams_dir="/data/diagrams")


def _plan(data: dict) -> list[dict]:
    return redeliver.plan(compose.compose(data), now=NOW, wait=120)


def _sent(to: str, ago: float) -> dict:
    return {"ts": _ts(NOW - ago), "kind": "sent", "redeliver": "brief:plan-7-export:1", "to": to, "delivered": True}


def test_answer_the_stopped_child_has_not_picked_up_is_sent_to_it_once():
    [action] = _plan(_data())

    assert action == {"kind": "page", "project": "demo", "topic": "7", "key": "brief:plan-7-export:1", "to": "session",
                      "target": {"name": "demo-7", "tmux": action["target"]["tmux"]},
                      "text": f"board: 実装前の説明に回答が届いている。{PATH} を読んで続けて"}


def test_nothing_is_sent_too_early_to_a_working_child_after_it_moved_or_twice():
    assert _plan(_data(answered_at=NOW - 60)) == []                 # まだ 2 分たっていない
    assert _plan(_data(status="busy")) == []                        # 動いている最中
    assert _plan(_data(minutes_ago=5)) == []                        # 回答のあとに動いた(止まったのは回答より後)
    assert _plan(_data(answered_at=None)) == []                     # 回答が無い
    assert _plan(_data(extra=[_sent("session", 60)])) == []         # 送ったばかり
    assert _plan(_data(closed=True)) == []                          # 完了した行


def test_child_that_still_does_not_move_after_the_resend_is_handed_to_the_hub_once():
    [action] = _plan(_data(extra=[_sent("session", 300)]))

    assert (action["to"], action["target"]["name"]) == ("hub", "demo_hub")
    assert action["text"] == (f"board: demo #7 の実装前の説明の回答を子へ届け直したが、子が動かない。"
                              f"子を確かめて回答を渡して(回答: {PATH})")
    assert _plan(_data(extra=[_sent("session", 300), _sent("hub", 100)])) == []


def test_answer_for_a_child_that_is_gone_goes_to_the_hub():
    [action] = _plan(_data(child=False))

    assert action["to"] == "hub"
    assert action["text"] == (f"board: demo #7 の実装前の説明に回答が届いたが、子がいない。"
                              f"子を立ち上げ直して回答を渡して(回答: {PATH})")


def test_with_neither_child_nor_hub_the_row_says_the_answer_did_not_reach_the_child():
    data = _data(child=False, hub=False)

    assert _plan(data) == []
    row = find_row(compose.compose(data), "demo", "7")
    assert "返事待ち: 回答が子に届いていない" in [w["label"] for w in row["waiting"]]


def test_old_answers_are_left_alone():
    assert _plan(_data(child=False, answered_at=NOW - 2 * 86400)) == []


def test_watcher_ticks_until_stopped():
    import threading

    ticks = []
    ticked = threading.Event()
    watcher = courier.Watcher(lambda: (ticks.append(1), ticked.set()), interval=0.01)
    watcher.start()
    assert ticked.wait(2)
    watcher.stop()
    watcher._thread.join(2)
    count = len(ticks)
    time.sleep(0.05)

    assert not watcher._thread.is_alive() and len(ticks) == count


def _sheet_data(state="answered", files=None, extra=(), child=True) -> dict:
    from samples import grill_topic

    sheet = {**grill_topic("tr-7-export", state=state, issue=7, kind="test-review"),
             "updated_at": _ts(NOW - 30), "open_round": 2 if state == "answered" else None, "round_count": 2}
    ss = [session("demo_hub", "/work/demo", minutes_ago=1)]
    if child:
        ss.append(session("demo-7", "/work/demo/.claude/worktrees/7-export", minutes_ago=30))
    return inputs(records={("demo", "7"): [step("test_review", ts=_ts(NOW - 3600), issue=7), *extra]},
                  gh={"demo": {"issues": [issue(7)], "prs": []}}, grill={"topics": [sheet]}, sessions=ss,
                  answer_files=files if files is not None else {"tr-7-export-round-2.json": NOW - 600},
                  diagrams_dir="/data/diagrams")


def test_sheet_answer_time_is_the_answer_file_time_and_finished_sheets_are_left_alone():
    [action] = _plan(_sheet_data())

    assert action["key"] == "sheet:tr-7-export:2" and action["to"] == "session"
    assert _plan(_sheet_data(files={})) == []          # 回答ファイルが無い(updated_at だけでは見ない)
    assert _plan(_sheet_data(state="done")) == []      # 終わった質問票


def test_answer_followed_by_any_record_counts_as_picked_up():
    report = {"ts": _ts(NOW - 300), "kind": "report", "text": "回答を受け取った", "issue": 7}

    assert _plan(_sheet_data(extra=[report], child=False)) == []


def test_resend_time_is_taken_before_sending():
    sent = []
    board = compose.compose(_data())

    redeliver.run_once(board, NOW, 120, send=lambda t, x: {"delivered": True, "via": "courier", "error": None},
                       record=lambda p, topic, e: sent.append(e))

    assert sent[0]["sent_at"] == NOW


def test_working_hub_is_not_sent_to_now():
    data = _data(child=False)
    data["sessions"] = [session("demo_hub", "/work/demo", status="busy")]

    assert _plan(data) == []
    assert "返事待ち: 回答が子に届いていない" not in [w["label"] for w in find_row(compose.compose(data), "demo", "7")["waiting"]]


def test_a_failing_send_is_recorded_and_the_rest_still_runs():
    data = _data(child=False)
    data["briefs"] = [_brief(NOW - 600), {**_brief(NOW - 600), "file": "20260901-plan-7-more.html", "topic": "plan-7-more"}]
    data["worktrees"] = {"demo": ["7-export", "7-more"]}
    recorded = []

    def send(target, text):
        if "plan-7-export" in text:
            raise OSError("down")
        return {"delivered": True, "via": "courier", "error": None}

    redeliver.run_once(compose.compose(data), NOW, 120, send=send, record=lambda p, t, e: recorded.append(e))

    assert [(e["redeliver"], e["delivered"]) for e in recorded] == [("brief:plan-7-export:1", False),
                                                                    ("brief:plan-7-more:1", True)]


def test_busy_courier_is_not_recorded_so_the_next_round_retries():
    recorded = []

    redeliver.run_once(compose.compose(_data()), NOW, 120,
                       send=lambda t, x: {"delivered": False, "via": None, "error": redeliver.BUSY_ERROR},
                       record=lambda p, t, e: recorded.append(e))

    assert recorded == []


def test_rows_without_a_project_never_show_the_stranded_note():
    row = {"project": None, "session": None, "status": "active", "waiting": [],
           "answers": [{"at": NOW - 600, "sent_hub": False}]}

    assert redeliver.mark_stranded(row, None, NOW) is row


def test_persona_and_say_records_do_not_count_as_picked_up():
    later = [{"ts": _ts(NOW - 300), "kind": "persona", "tone": "cool", "note": None, "issue": 7},
             {"ts": _ts(NOW - 200), "kind": "say", "text": "まだ読んでいません。", "stage": "briefing", "issue": 7}]

    [action] = _plan(_sheet_data(extra=later))

    assert action["key"] == "sheet:tr-7-export:2"

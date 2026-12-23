"""#55 止まりの知らせ・行の知らせ・待ちすぎた知らせ。例の ID は docs/test-cases/55-idle-child.md の R3〜R5。"""
from __future__ import annotations

from samples import NOW, find_row
from test_idle_nudge import NUDGE, data, delivered_nudge, nudges, planned, rec

import compose
import courier


def report_text(elapsed: str) -> str:
    return (f"board: p #12 の子が手を止めたまま({elapsed})。促したが変わらない。子を確かめて。"
            "終わっているなら閉じて")


def nudged(ago: float = 600, idle_min: float = 50, stopped_min: float | None = None, **over) -> dict:
    """促しが ago 秒前に届き、子は idle_min 分前から手を止めている。
    stopped_min: 促したときの止まりが今と違うなら、その始まり(分前)。"""
    sent = delivered_nudge(ago, idle_min if stopped_min is None else stopped_min)
    return data([sent, *over.pop("row", ())], idle_min=idle_min, **over)


def reports(d: dict, auto: bool = True) -> list[tuple[str, str]]:
    return [(x["target"]["name"], x["text"]) for x in planned(d, auto) if "促したが変わらない" in x["text"]]


def test_r3_1_the_pm_is_told_when_nothing_changes():
    """R3-1。"""
    assert reports(nudged()) == [("p-hub", report_text("50m"))]


def test_r3_2_nine_minutes_is_not_enough():
    """R3-2。"""
    assert reports(nudged(ago=540)) == []


def test_r3_3_stopping_again_after_a_reply_is_still_unchanged():
    """R3-3: 促しのあと 2 分動いて report を書き、促しの 3 分後に idle。"""
    d = nudged(idle_min=7, stopped_min=50, row=[rec("report", 420, text="待つ")])

    assert reports(d) == [("p-hub", report_text("7m"))]


def test_r3_4_a_child_working_at_ten_minutes_has_resumed():
    """R3-4。"""
    d = nudged(child_status="busy", idle_min=7, stopped_min=50)

    assert reports(d) == []
    assert not [x for r in compose.compose(d)["tabs"][0]["rows"] for x in r["outbox"] if x["kind"] == "idle_notice"]


def test_r3_5_after_that_it_is_a_new_stop():
    """R3-5: 続きを始めたあと、また 30 分止まった。"""
    d = nudged(ago=2500, idle_min=30, stopped_min=72)

    assert nudges(d) == [("p-12", NUDGE)]
    assert reports(d) == []


def test_r3_6_one_report_per_stop():
    """R3-6。"""
    since_nudge = int(NOW - 900)
    told = rec("sent", 300, **{"for": f"idle-hub:{since_nudge}"}, to="hub", delivered=True, sent_at=NOW - 300)

    assert reports(nudged(ago=900, row=[told])) == []


def test_r3_7_the_lead_is_told_if_there_is_one():
    """R3-7。"""
    assert reports(nudged(team="design", leads=("design",))) == [("p-design-lead", report_text("50m"))]


def test_r3_8_no_report_once_the_row_is_no_longer_a_target():
    """R3-8。"""
    ask = rec("ask", 120, ask_id="a1", text="色は", options=[])

    assert reports(nudged(row=[ask])) == []


def test_r3_9_the_elapsed_time_is_written_like_duration_text():
    """R3-9: 135 分。"""
    assert reports(nudged(idle_min=135)) == [("p-hub", report_text("2h"))]


# ---- R4 行の知らせ ----

def row_of(d: dict) -> dict:
    return find_row(compose.compose(d), "p", "12")


def idle_alerts(d: dict) -> list[dict]:
    return [w for w in row_of(d)["waiting"] if "手を止めている" in w["what"]]


def test_r4_1_the_row_shows_it_while_unchanged():
    """R4-1。"""
    [alert] = idle_alerts(nudged())

    assert (alert["what"], alert["label"]) == ("手を止めている(50m)", "知らせ: 手を止めている(50m)")


def test_r4_2_not_before_the_report_time():
    """R4-2: 止まり 35 分、促しは届いて 5 分。"""
    assert idle_alerts(nudged(ago=300, idle_min=35)) == []


def test_r4_3_without_a_nudge_it_shows_at_forty_minutes():
    """R4-3: BOARD_REDELIVER=0 なので促しの記録が無い。"""
    d = data(idle_min=40)

    assert nudges(d, auto=False) == []
    assert [a["label"] for a in idle_alerts(d)] == ["知らせ: 手を止めている(40m)"]


def test_r4_4_not_at_thirty_nine_minutes():
    """R4-4。"""
    assert idle_alerts(data(idle_min=39.9)) == []


def test_r4_5_the_session_stays_idle():
    """R4-5。"""
    assert row_of(nudged())["session"]["state"] == "idle"


def test_r4_6_it_goes_away_when_the_child_moves():
    """R4-6。"""
    assert idle_alerts(nudged(child_status="busy", idle_min=1, stopped_min=50)) == []


def test_r4_7_it_starts_like_the_other_alerts():
    """R4-7。"""
    assert idle_alerts(nudged())[0]["label"].startswith("知らせ: ")


# ---- R5 待ちすぎた知らせ(p-hub は作業中のまま) ----

def busy_hub(row: list[dict], child_status: str = "busy", **over) -> dict:
    return data(row, hub_status="busy", child_status=child_status, idle_min=1, **over)


def kinds(d: dict, auto: bool = True) -> list[tuple[str, str]]:
    return [(x["target"]["name"], x["kind"]) for x in planned(d, auto)]


def stuck(ago: float) -> dict:
    return rec("stuck", ago, stuck_id="s1", text="DB に入れない")


def test_r5_1_a_stuck_notice_is_sent_after_five_minutes():
    """R5-1。"""
    assert kinds(busy_hub([stuck(300)])) == [("p-hub", "stuck_notice")]


def test_r5_2_not_before_five_minutes():
    """R5-2: 4 分 59 秒。"""
    assert kinds(busy_hub([stuck(299)])) == []


def test_r5_3_a_test_request_is_sent_after_five_minutes_too():
    """R5-3。"""
    request = rec("test_request", 360, request_id="tr-1", spec="docs/specs/x.md")

    assert kinds(busy_hub([request])) == [("p-hub", "test_request_notice")]


def test_r5_4_the_idle_report_is_sent_five_minutes_after_it_is_due():
    """R5-4: n + 15 分。n + 14 分 59 秒は待つ。"""
    assert kinds(nudged(ago=899, hub_status="busy")) == []
    assert kinds(nudged(ago=900, hub_status="busy")) == [("p-hub", "idle_notice")]


def test_r5_5_a_draft_notice_keeps_waiting():
    """R5-5。"""
    draft = rec("pr_draft", 1200, draft_id="d1", title="feat: x", body="本文")

    assert kinds(busy_hub([draft])) == []


def test_r5_7_a_free_hub_gets_it_at_once():
    """R5-7。"""
    assert kinds(data([stuck(60)], child_status="busy", idle_min=1)) == [("p-hub", "stuck_notice")]


def test_r5_8_no_auto_send_nothing_is_sent():
    """R5-8: BOARD_REDELIVER=0。"""
    assert kinds(busy_hub([stuck(300)]), auto=False) == []


def test_no_report_right_after_the_user_answered():
    """促しのあと flow ask した子に答えた直後は、「変わらない」にしない。"""
    row = [rec("ask", 7000, ask_id="a1", text="色は", options=[]),
           rec("answer", 1, ask_id="a1", answer="青", deliver_id="n-1")]
    d = nudged(ago=7200, idle_min=116, stopped_min=150, row=row)

    assert reports(d) == [] and idle_alerts(d) == []


def test_a_broken_sent_time_does_not_stop_the_board():
    """手で壊れた記録の 1 行で、表の全体を落とさない。"""
    line = {**rec("sent", **{"for": "idle:1"}, to="session", delivered=True, sent_at=float("inf")), "ts": "壊れた"}

    assert nudges(data([line])) == [("p-12", NUDGE)]


def test_ten_minutes_are_counted_from_the_actual_delivery():
    """sent_at は配達の回の始まり。回が長引いたら、記録を書いた時刻(届いた直後)から数える。"""
    sent = {**delivered_nudge(720, 50), "ts": rec("sent", 60)["ts"]}

    assert reports(data([sent], idle_min=50)) == []


def test_a_report_older_than_a_day_is_still_sent():
    """PM が 1 日いなくても、知らせは失効しない。"""
    assert reports(nudged(ago=25 * 3600, idle_min=26 * 60)) == [("p-hub", report_text("1d"))]

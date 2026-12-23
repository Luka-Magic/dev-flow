"""#53 R5・R2-3: 送る条件(compose.compose → redeliver.plan)。"""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from samples import NOW, inputs, session, ts
from test_inbox_fakes import A, B9

import compose
import inbox
import redeliver
import sessions

URL = "http://127.0.0.1:8796"
CONF = {"hub": "pa-hub", "path": "/work/pa"}


def hub_session(status: str = "idle", minutes_ago: float = 10) -> dict:
    return session("pa-hub", "/work/pa", status=status, minutes_ago=minutes_ago)


def material(cards: list | None = (A, B9), hub_lines: tuple = (), sessions: list | None = None,
             conf: dict = CONF, inbox_entry: dict | None = None) -> dict:
    entry = {"url": URL, "minutes": 60, "cards": None if cards is None else list(cards)}
    return inputs(projects={"pa": conf}, records={("pa", "_hub"): list(hub_lines)},
                  sessions=[hub_session()] if sessions is None else sessions,
                  inbox={"pa": entry} if inbox_entry is None else inbox_entry)


def plan(**over) -> list[dict]:
    return redeliver.plan(compose.compose(material(**over)), now=NOW, wait=120)


def sent(ids: str, ago_minutes: float, delivered: bool = True) -> dict:
    """前の知らせの記録。"""
    at = NOW - ago_minutes * 60
    return {"ts": ts(at), "kind": "sent", "redeliver": f"inbox:{ids}", "to": "hub", "sent_at": at,
            "delivered": delivered}


def test_r5_1_the_first_notice_goes_to_the_hub_at_once():
    [action] = plan()

    assert (action["kind"], action["project"], action["topic"], action["to"], action["target"]["name"]) == (
        "inbox", "pa", "_hub", "hub", "pa-hub")
    assert action["target"]["tmux"] == sessions.tmux_target(hub_session()["tmux"])  # 配達係で届かないときの予備の宛先


def test_r5_2_only_linked_cards_no_notice():
    assert plan(cards=[B9]) == []


def test_r5_3_a_null_issue_is_not_linked():
    assert len(plan(cards=[{"id": "C", "issue": None}])) == 1


def test_r5_20_a_settled_card_is_not_counted():
    """issue にしないと決めた付箋(pixel-agents #269 の settled)は数えない。"""
    assert plan(cards=[{"id": "S", "settled": {"at": "2026-12-22T12:06:47", "note": "やらない"}}]) == []


def test_r5_21_a_settled_and_linked_card_is_not_counted():
    assert plan(cards=[{"id": "S", "issue": 9, "settled": {"at": "2026-12-22T12:06:47"}}]) == []


def test_r5_22_a_reopened_card_is_counted():
    """Inbox に戻した付箋は settled が外れ、前の issue が was に残る。まだ決まっていないので数える。"""
    assert len(plan(cards=[{"id": "R", "was": 9}])) == 1


def test_r5_4_seen_is_ignored():
    assert len(plan(cards=[{"id": "D", "seen": True}])) == 1


@pytest.mark.parametrize("card", [
    pytest.param({"id": "a b"}, id="space"), pytest.param({"id": ""}, id="empty"),
    pytest.param({"id": "x" * 81}, id="81"), pytest.param({"body": "id なし"}, id="no-id"),
])
def test_r5_5_a_bad_id_is_not_counted(card: dict):
    assert plan(cards=[card]) == []


def test_r5_6_an_id_of_eighty_characters_is_counted():
    assert len(plan(cards=[{"id": "a-_1" * 20}])) == 1


def test_r5_7_unreadable_cards_no_notice():
    assert plan(cards=None) == []


E = {"id": "E"}


def test_r5_8_waits_for_the_interval():
    assert plan(cards=[A, E], hub_lines=(sent("A", 59),)) == []


def test_r5_9_sends_once_the_interval_has_passed():
    assert len(plan(cards=[A, E], hub_lines=(sent("A", 60),))) == 1


def test_r5_10_told_cards_alone_no_notice():
    assert plan(cards=[A], hub_lines=(sent("A", 180),)) == []


CARD_F = {"id": "F"}


def test_r5_11_a_new_card_is_told():
    assert len(plan(cards=[A, CARD_F], hub_lines=(sent("A", 180),))) == 1


def test_r5_12_told_cards_are_the_union_of_all_notices():
    assert plan(cards=[A, CARD_F], hub_lines=(sent("A", 300), sent("F", 120))) == []


@pytest.mark.parametrize("sessions", [
    pytest.param([hub_session(status="busy")], id="R5-13-working"),
    pytest.param([hub_session(minutes_ago=1)], id="R5-14-just-stopped"),
    pytest.param([], id="R5-15-no-hub"),
])
def test_r5_13_to_15_only_a_waiting_hub_is_told(sessions: list):
    assert plan(sessions=sessions) == []


def test_r5_17_the_hub_is_told_even_with_a_lead():
    lead = session("pa-dev-lead", "/work/pa", minutes_ago=10)

    actions = plan(sessions=[hub_session(), lead])

    assert [a["target"]["name"] for a in actions] == ["pa-hub"]


def test_r5_18_told_without_a_wrapper():
    assert "wrapper" not in CONF

    assert [a["kind"] for a in plan()] == ["inbox"]


def test_r5_19_one_notice_for_many_cards():
    actions = plan(cards=[A, {"id": "C"}, {"id": "D"}])

    assert [a["kind"] for a in actions] == ["inbox"]


def test_r2_3_zero_minutes_stops_the_notice(board_root: Path):
    path = board_root / "settings" / "pa.json"
    path.parent.mkdir(parents=True)
    path.write_text(f'{{"taskboard_url": "{URL}", "inbox_check_minutes": 0}}', encoding="utf-8")
    conf = inbox.settings(board_root, "pa")
    entry = {} if conf is None else {"pa": {**conf, "cards": [A, B9]}}

    assert plan(inbox_entry=entry) == []


def test_r6_1_an_undelivered_card_is_told_again():
    assert len(plan(cards=[A], hub_lines=(sent("A", 61, delivered=False),))) == 1


def test_r6_2_an_undelivered_notice_still_starts_the_interval():
    assert plan(cards=[A], hub_lines=(sent("A", 10, delivered=False),)) == []


def test_r7_1_the_whole_text():
    [action] = plan()

    assert action["text"] == ("board: pa の Inbox に、まだ決まっていない付箋が 1 枚ある。上から見て、issue にする候補があれば "
                              "4 択で聞いて(読み方: GET http://127.0.0.1:8796/api/taskboard?project=pa の cards。"
                              "issue も settled も無いものが対象)")


def test_r7_2_the_count_includes_told_cards():
    [action] = plan(cards=[A, CARD_F], hub_lines=(sent("A", 180),))

    assert "付箋が 2 枚ある" in action["text"]


def test_r7_3_the_body_is_not_included():
    [action] = plan(cards=[A])

    assert A["body"] == "秘密のメモ" and "秘密のメモ" not in action["text"]


def test_the_board_with_a_notice_state_can_be_sent_as_json():
    board = compose.compose(material(hub_lines=(sent("A", 10),)))

    assert json.loads(json.dumps(board))["tabs"][0]["hub"]["inbox"]["told"] == ["A"]


def test_a_trailing_slash_is_not_doubled_in_the_text():
    entry = {"url": URL + "/", "minutes": 60, "cards": [A]}

    [action] = plan(inbox_entry={"pa": entry})

    assert f"GET {URL}/api/taskboard?project=pa" in action["text"]

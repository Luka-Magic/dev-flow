"""行の feeling(いまの調子): 新しい方から見て最初の、state が正しい status 記録。例の ID は docs/test-cases/10-status-feeling.md。"""
from __future__ import annotations

import time

import pytest
from samples import inputs, report, step

import compose


def _row(lines: list[dict]) -> dict:
    board = compose.compose(inputs(records={("demo", "10"): lines}))
    [tab] = [t for t in board["tabs"] if t["project"] == "demo"]
    [row] = tab["rows"]
    return row


def _status(state, mood=None, note=None, ts="2026-09-01T10:00:00", **extra) -> dict:
    return {"ts": ts, "kind": "status", "state": state, "mood": mood, "note": note, **extra}


def test_r3_1_row_without_status_has_null_feeling():
    """R3-1: status 記録が無い題材の feeling は null(キーは在る)。"""
    row = _row([step("implement"), report("テストを足した")])

    assert "feeling" in row and row["feeling"] is None


def test_r3_2_latest_status_wins():
    """R3-2: いちばん新しい status が出る。"""
    row = _row([_status("ok", "good"), _status("stuck", "tired", "CI が赤")])

    assert {k: row["feeling"][k] for k in ("state", "mood", "note")} == {"state": "stuck", "mood": "tired", "note": "CI が赤"}


def test_r3_3_broken_status_is_skipped():
    """R3-3: 壊れた status 記録は飛ばし、その前の正しいものを使う。"""
    row = _row([_status("ok", "unsure"), _status("busy"), {"ts": "2026-09-01T10:00:00", "kind": "status"}])

    assert (row["feeling"]["state"], row["feeling"]["mood"]) == ("ok", "unsure")


def test_r3_4_no_valid_status_means_null():
    """R3-4: 正しい status が 1 件も無ければ null。"""
    assert _row([_status("busy")])["feeling"] is None


def test_r3_5_state_of_other_kinds_is_not_used():
    """R3-5: kind が status でない記録の state は使わない。"""
    assert _row([{"ts": "2026-09-01T10:00:00", "kind": "report", "state": "ok"}])["feeling"] is None


def test_r4_1_unknown_mood_becomes_null():
    """R4-1: 3 語以外の気分は null にして、feeling は出す。"""
    feel = _row([_status("ok", "happy")])["feeling"]

    assert feel["state"] == "ok" and feel["mood"] is None


def test_r4_2_non_string_note_becomes_null():
    """R4-2: 文字列でない一言は null にする。"""
    assert _row([_status("ok", note=123)])["feeling"]["note"] is None


def test_r4_3_long_note_is_folded_and_cut_to_60():
    """R4-3: 長い・改行入りの一言はまとめて 60 字で切る。"""
    note = _row([_status("ok", note="い\n" + "あ" * 70)])["feeling"]["note"]

    assert note == "い " + "あ" * 58 and len(note) == 60


def test_r4_4_ts_is_utc_iso(monkeypatch: pytest.MonkeyPatch):
    """R4-4: 時刻は UTC の ISO 8601(flow say の行の at と同じ直し方)。"""
    monkeypatch.setenv("TZ", "Asia/Tokyo")
    time.tzset()
    try:
        row = _row([_status("ok", ts="2026-12-22T09:00:00"), {"ts": "2026-12-22T09:00:00", "kind": "say", "text": "やる", "stage": None}])
    finally:
        monkeypatch.undo()
        time.tzset()

    assert row["feeling"]["ts"] == "2026-12-22T00:00:00+00:00"
    assert row["feeling"]["ts"] == row["line"]["at"]


def test_r4_5_unreadable_ts_becomes_null():
    """R4-5: 読めない時刻は null にし、feeling は出す。"""
    feel = _row([_status("stuck", ts="きのう")])["feeling"]

    assert feel["state"] == "stuck" and feel["ts"] is None


def test_r5_1_steps_do_not_change_feeling():
    """R5-1: 段階が変わっても feeling は残る。"""
    row = _row([_status("ok", "good"), step("implement"), step("review")])

    assert (row["feeling"]["state"], row["feeling"]["mood"]) == ("ok", "good")


def test_r5_2_feeling_stays_when_done():
    """R5-2: 完了になっても feeling は消えない。"""
    row = _row([_status("ok", "tired"), step("done")])

    assert row["status"] == "done"
    assert (row["feeling"]["state"], row["feeling"]["mood"]) == ("ok", "tired")


def _stuck(text: str = "権限が要る") -> dict:
    return {"ts": "2026-09-01T10:00:00", "kind": "stuck", "stuck_id": "stuck-abc", "text": text, "session_id": ""}


def test_r5_3_flow_stuck_does_not_make_feeling_stuck():
    """R5-3: flow stuck は feeling を stuck にしない。"""
    row = _row([_status("ok", "good"), _stuck()])

    assert (row["feeling"]["state"], row["feeling"]["mood"]) == ("ok", "good")


def test_r5_4_flow_stuck_alone_leaves_feeling_null():
    """R5-4: flow stuck だけの題材の feeling は null。"""
    assert _row([_stuck()])["feeling"] is None

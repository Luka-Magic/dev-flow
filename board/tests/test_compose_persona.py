"""行の persona(子の性格)と line(ひとこと): 最後の記録が勝つ。"""
from __future__ import annotations

from samples import inputs, report, step

import compose
import persona


def _row(lines: list[dict]) -> dict:
    board = compose.compose(inputs(records={("demo", "24"): lines}))
    [tab] = [t for t in board["tabs"] if t["project"] == "demo"]
    [row] = tab["rows"]
    return row


def _persona(tone, note, ts="2026-09-01T10:00:00") -> dict:
    return {"ts": ts, "kind": "persona", "tone": tone, "note": note}


def _say(text, stage, ts="2026-09-01T10:00:00") -> dict:
    return {"ts": ts, "kind": "say", "text": text, "stage": stage}


def test_row_without_records_has_null_persona_and_line():
    row = _row([step("implement"), report("テストを足した")])

    assert row["persona"] is None
    assert row["line"] is None


def test_row_shows_latest_persona_and_line():
    row = _row([
        _persona("cool", "落ち着いて確かめる"),
        step("spec"),
        _say("仕様を書いた。", "spec"),
        _persona("cheerful", "明るく前に進む"),
        step("implement"),
        _say("テストを足したよ!", "implement"),
    ])

    assert row["persona"] == {"tone": "cheerful", "note": "明るく前に進む"}
    assert row["line"] == {"text": "テストを足したよ!", "stage": "implement"}


def test_persona_skips_records_with_unknown_tone():
    lines = [_persona("careful", "慎重"), _persona("angry", "x"), {"kind": "persona"}, _persona("leader", "y")]

    assert persona.persona_of(lines) == {"tone": "careful", "note": "慎重"}


def test_persona_note_that_is_not_text_becomes_null():
    assert persona.persona_of([_persona("cool", 5)]) == {"tone": "cool", "note": None}
    assert persona.persona_of([_persona("cool", "   ")]) == {"tone": "cool", "note": None}


def test_line_skips_broken_records_and_keeps_null_stage():
    lines = [_say("はじめます。", None), _say("", "implement"), _say(42, "implement"), {"kind": "say"}]

    assert persona.line_of(lines) == {"text": "はじめます。", "stage": None}


def test_line_drops_non_string_stage():
    assert persona.line_of([_say("進めます。", 7)]) == {"text": "進めます。", "stage": None}

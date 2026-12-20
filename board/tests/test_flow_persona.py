"""flow persona / flow say(子の性格とひとことを記録する)。"""
from __future__ import annotations

from pathlib import Path

import pytest

import flow
import records

ARGS = ["--project", "demo", "--topic", "24"]


@pytest.mark.parametrize("tone", ["polite", "cheerful", "cool", "careful", "hot", "kansai", "logical", "mellow", "senior", "sleepy"])
def test_persona_records_tone_and_note(board_root: Path, tone: str):
    assert flow.main(["persona", tone, "明るく前に進む。困ったら素直に頼る", *ARGS]) == 0

    [entry] = records.read(board_root, "demo", "24")
    assert entry["kind"] == "persona"
    assert entry["tone"] == tone
    assert entry["note"] == "明るく前に進む。困ったら素直に頼る"
    assert entry["issue"] == 24


def test_persona_without_note_records_null_note(board_root: Path):
    assert flow.main(["persona", "cool", *ARGS]) == 0

    [entry] = records.read(board_root, "demo", "24")
    assert entry["tone"] == "cool"
    assert entry["note"] is None


@pytest.mark.parametrize("tone", ["leader", "angry", "Cool", ""])
def test_persona_rejects_unknown_tone(board_root: Path, tone: str, capsys: pytest.CaptureFixture):
    assert flow.main(["persona", tone, "x", *ARGS]) == 2

    assert records.read(board_root, "demo", "24") == []
    err = capsys.readouterr().err
    assert "口調" in err and "polite / cheerful / cool / careful / hot / kansai / logical / mellow / senior / sleepy" in err


def test_persona_rejects_too_long_note(board_root: Path, capsys: pytest.CaptureFixture):
    assert flow.main(["persona", "cool", "あ" * (flow.MAX_PERSONA_NOTE + 1), *ARGS]) == 2

    assert records.read(board_root, "demo", "24") == []
    assert f"{flow.MAX_PERSONA_NOTE} 字まで" in capsys.readouterr().err


def test_persona_note_is_folded_into_one_line(board_root: Path):
    assert flow.main(["persona", "careful", "  落ち着いて\n確かめる  ", *ARGS]) == 0

    [entry] = records.read(board_root, "demo", "24")
    assert entry["note"] == "落ち着いて 確かめる"


def test_say_records_text_with_latest_step_stage(board_root: Path):
    flow.main(["step", "仕様", *ARGS])
    flow.main(["step", "実装", *ARGS])
    flow.main(["report", "テストを足した", *ARGS])

    assert flow.main(["say", "テストを足したよ、見てね!", *ARGS]) == 0

    entry = records.read(board_root, "demo", "24")[-1]
    assert entry["kind"] == "say"
    assert entry["text"] == "テストを足したよ、見てね!"
    assert entry["stage"] == "implement"


def test_say_without_step_records_null_stage(board_root: Path):
    assert flow.main(["say", "はじめます。", *ARGS]) == 0

    [entry] = records.read(board_root, "demo", "24")
    assert entry["stage"] is None


def test_say_accepts_exactly_sixty_chars(board_root: Path):
    assert flow.main(["say", "あ" * 60, *ARGS]) == 0

    [entry] = records.read(board_root, "demo", "24")
    assert entry["text"] == "あ" * 60


def test_say_rejects_more_than_sixty_chars(board_root: Path, capsys: pytest.CaptureFixture):
    assert flow.main(["say", "あ" * 61, *ARGS]) == 2

    assert records.read(board_root, "demo", "24") == []
    assert "60 字まで" in capsys.readouterr().err


def test_say_rejects_empty_text(board_root: Path):
    assert flow.main(["say", "   ", *ARGS]) == 2
    assert records.read(board_root, "demo", "24") == []


def test_persona_and_say_accept_double_dash_before_text_starting_with_minus(board_root: Path):
    assert flow.main(["persona", *ARGS, "cool", "--", "-落ち着いて確かめる"]) == 0
    assert flow.main(["say", *ARGS, "--", "-まず確かめます。"]) == 0

    persona_entry, say_entry = records.read(board_root, "demo", "24")
    assert persona_entry["note"] == "-落ち着いて確かめる"
    assert say_entry["text"] == "-まず確かめます。"


def test_double_dash_works_without_explicit_project_and_topic(board_root: Path):
    env = {"BOARD_ROOT": str(board_root), "BOARD_PROJECT": "demo", "BOARD_TOPIC": "24"}
    assert flow.main(["say", "--", "-a"], env=env) == 0
    assert records.read(board_root, "demo", "24")[-1]["text"] == "-a"


def test_control_characters_are_dropped(board_root: Path):
    assert flow.main(["persona", "cool", "落ち着いて\x1b[31m確かめる\r", *ARGS]) == 0
    assert flow.main(["say", "テスト\x07を足した\x00", *ARGS]) == 0

    persona_entry, say_entry = records.read(board_root, "demo", "24")
    assert persona_entry["note"] == "落ち着いて [31m確かめる"
    assert say_entry["text"] == "テスト を足した"


def test_say_of_only_control_characters_is_refused(board_root: Path):
    assert flow.main(["say", "\x1b\x07", *ARGS]) == 2
    assert records.read(board_root, "demo", "24") == []


def test_new_tones_show_on_the_row():
    import persona
    for tone in ("hot", "kansai", "logical", "mellow", "senior", "sleepy"):
        assert persona.persona_of([{"kind": "persona", "tone": tone, "note": None}]) == {"tone": tone, "note": None}
    assert persona.persona_of([{"kind": "persona", "tone": "angry", "note": None}]) is None

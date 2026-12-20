"""会話への短い返事(flow speech): 原文とは別に記録し、board の talk の項目に id・speech・reply_to を載せる。"""
from __future__ import annotations

import time
from pathlib import Path

import pytest
from samples import NOW, find_row, inputs, issue, session, step

import compose
import detail
import flow
import outbox
import records

ARGS = ["--project", "demo", "--topic", "7"]
CHILD = "/work/demo/.claude/worktrees/7-export"


def _ts(epoch: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(epoch))


def test_speech_records_the_short_reply_and_what_it_answers(board_root: Path):
    assert flow.main(["speech", "直しました。テストも通っています", "--reply-to", "i-abc123", *ARGS]) == 0

    [entry] = records.read(board_root, "demo", "7")
    assert (entry["kind"], entry["text"], entry["reply_to"]) == ("speech", "直しました。テストも通っています", "i-abc123")


def test_speech_without_reply_to_is_fine(board_root: Path):
    assert flow.main(["speech", "見ています", *ARGS]) == 0

    [entry] = records.read(board_root, "demo", "7")
    assert "reply_to" not in entry


@pytest.mark.parametrize("argv", [["speech", "あ" * 121], ["speech", "  "], ["speech", "はい", "--reply-to", "i 1;rm"]])
def test_bad_speech_is_refused(board_root: Path, argv: list[str]):
    assert flow.main([*argv, *ARGS]) == 2
    assert records.read(board_root, "demo", "7") == []


def _row(lines, said):
    data = inputs(records={("demo", "7"): [step("implement", issue=7), *lines]},
                  gh={"demo": {"issues": [issue(7)], "prs": []}},
                  sessions=[session("demo-7", CHILD, minutes_ago=2)], transcripts={"sid-demo-7": said})
    return find_row(compose.compose(data), "demo", "7")


def test_speech_is_put_on_the_reply_to_the_instruction():
    you = {"ts": _ts(NOW - 300), "kind": "instruct", "deliver_id": "i-1", "text": "テストは通った?"}
    said = [{"id": "m0", "at": NOW - 400, "text": "前の話"}, {"id": "m1", "at": NOW - 200, "text": "長い原文。\n\n- 3 件通過"}]
    speech = {"ts": _ts(NOW - 190), "kind": "speech", "text": "3 件とも通りました", "reply_to": "i-1"}

    talk = _row([you, speech], said)["talk"]

    assert talk == [
        {"who": "session", "at": NOW - 400, "text": "前の話", "id": "m0"},
        {"who": "you", "at": NOW - 300, "text": "テストは通った?", "id": "i-1"},
        {"who": "session", "at": NOW - 200, "text": "長い原文。\n\n- 3 件通過", "id": "m1",
         "speech": "3 件とも通りました", "reply_to": "i-1"}]


def test_the_last_utterance_before_the_next_instruction_gets_the_speech():
    lines = [{"ts": _ts(NOW - 300), "kind": "instruct", "deliver_id": "i-1", "text": "どう?"},
             {"ts": _ts(NOW - 250), "kind": "speech", "text": "見てきます", "reply_to": "i-1"},
             {"ts": _ts(NOW - 100), "kind": "instruct", "deliver_id": "i-2", "text": "次は?"}]
    said = [{"id": "m1", "at": NOW - 260, "text": "調べます"}, {"id": "m2", "at": NOW - 240, "text": "見てきます(原文)"},
            {"id": "m3", "at": NOW - 50, "text": "次の返事"}]

    talk = _row(lines, said)["talk"]

    assert [(t.get("id"), t.get("speech")) for t in talk] == [
        ("i-1", None), ("m1", None), ("m2", "見てきます"), ("i-2", None), ("m3", None)]


def test_speech_does_not_stick_to_later_replies_when_no_instruction_follows():
    lines = [{"ts": _ts(NOW - 7200), "kind": "instruct", "deliver_id": "i-1", "text": "どう?"},
             {"ts": _ts(NOW - 7190), "kind": "speech", "text": "順調です", "reply_to": "i-1"}]
    said = [{"id": "m1", "at": NOW - 7180, "text": "順調です(原文)"},
            {"id": "m2", "at": NOW - 3600, "text": "別の話"}, {"id": "m3", "at": NOW - 60, "text": "新しい返事"}]

    talk = _row(lines, said)["talk"]

    assert [(t.get("id"), t.get("speech")) for t in talk] == [
        ("i-1", None), ("m1", "順調です"), ("m2", None), ("m3", None)]


def test_speech_after_the_reply_goes_on_the_reply_not_a_later_one():
    lines = [{"ts": _ts(NOW - 7200), "kind": "instruct", "deliver_id": "i-1", "text": "どう?"},
             {"ts": _ts(NOW - 7100), "kind": "speech", "text": "順調です", "reply_to": "i-1"}]
    said = [{"id": "m1", "at": NOW - 7150, "text": "順調です(原文)"}, {"id": "m2", "at": NOW - 60, "text": "新しい返事"}]

    talk = _row(lines, said)["talk"]

    assert [(t.get("id"), t.get("speech")) for t in talk] == [("i-1", None), ("m1", "順調です"), ("m2", None)]


def test_speech_without_the_original_text_stands_alone():
    lines = [{"ts": _ts(NOW - 300), "kind": "instruct", "deliver_id": "i-1", "text": "どう?"},
             {"ts": _ts(NOW - 200), "kind": "speech", "text": "順調です", "reply_to": "i-1"}]

    talk = _row(lines, [])["talk"]

    assert talk[-1] == {"who": "session", "at": NOW - 200, "text": "順調です", "speech": "順調です", "reply_to": "i-1"}


def test_speech_shows_in_history_and_is_not_progress():
    assert detail.history_text({"kind": "speech", "text": "順調です"}) == "返事: 順調です"
    assert "speech" in detail.NOT_PROGRESS


def test_instruction_message_names_the_id_and_asks_for_speech():
    text = outbox.instruction_message("テストは?", "i-abc123")

    assert "flow speech --reply-to i-abc123" in text and "60 字" in text

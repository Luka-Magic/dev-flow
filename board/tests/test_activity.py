"""会話記録から、いましていること・届いた文の行方を読む(activity.py)。"""
from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

import activity
import transcripts

WRAP = '<cross-session-message from="uds:/x.sock" from-name="courier">\n{}\n</cross-session-message>\n\nThis came from another Claude session'


def ts(minute: int) -> str:
    return f"2026-09-01T01:{minute:02d}:00.000Z"


def at(minute: int) -> float:
    return datetime.fromisoformat(ts(minute)).timestamp()


def prompt(text: str, m: int) -> dict:
    return {"type": "user", "timestamp": ts(m), "message": {"role": "user", "content": text}}


def enqueue(body: str, m: int) -> dict:
    return {"type": "queue-operation", "operation": "enqueue", "timestamp": ts(m), "content": WRAP.format(body)}


def peer(body: str, m: int) -> dict:
    return {"type": "user", "isMeta": True, "timestamp": ts(m), "origin": {"kind": "peer", "body": body},
            "message": {"role": "user", "content": [{"type": "text", "text": WRAP.format(body)}]}}


def absorbed(body: str, m: int) -> dict:
    return {"type": "attachment", "timestamp": ts(m), "attachment": {"type": "queued_command", "prompt": WRAP.format(body)}}


def use(tid: str, name: str, m: int, **args: object) -> dict:
    return {"type": "assistant", "timestamp": ts(m),
            "message": {"content": [{"type": "tool_use", "id": tid, "name": name, "input": args}]}}


def result(tid: str, m: int) -> dict:
    return {"type": "user", "timestamp": ts(m), "message": {"content": [{"type": "tool_result", "tool_use_id": tid}]}}


def said(text: str, m: int) -> dict:
    return {"type": "assistant", "timestamp": ts(m), "message": {"content": [{"type": "text", "text": text}]}}


def parse(*docs: dict) -> dict:
    return activity.parse([json.dumps(d, ensure_ascii=False) for d in docs])


def test_a_message_to_an_idle_session_is_read_at_once_and_starts_the_work():
    got = parse(said("終わりました", 1), enqueue("board: ユーザーからの指示: テストを足して", 5),
                peer("board: ユーザーからの指示: テストを足して", 5))

    assert got["received"] == [{"key": activity.match_key("board: ユーザーからの指示: テストを足して"), "at": at(5),
                                "read_at": at(5)}]
    assert got["turn_at"] == at(5)


def test_a_message_to_a_working_session_waits_until_the_break_and_does_not_restart_the_work():
    got = parse(prompt("実装して", 1), use("t1", "Bash", 2, command="pytest", description="テストを流す"),
                enqueue("board: 承認された", 3))

    assert got["received"][0]["read_at"] is None
    assert (got["doing"], got["doing_tool"]) == ("コマンド: テストを流す", "Bash")

    later = parse(prompt("実装して", 1), use("t1", "Bash", 2, command="pytest"), enqueue("board: 承認された", 3),
                  result("t1", 6), absorbed("board: 承認された", 6))

    assert later["received"][0]["read_at"] == at(6)
    assert later["turn_at"] == at(1)
    assert later["doing"] is None and later["last_at"] == at(6)


def test_text_typed_into_the_window_counts_as_read():
    got = parse(prompt("board: ユーザーからの指示: 止めて", 4))

    assert got["received"][0]["read_at"] == at(4)


def test_the_tool_still_waiting_is_the_last_one_opened():
    got = parse(prompt("x", 0), use("a", "Agent", 1, description="実装を任せる"), use("b", "Read", 2, file_path="/w/src/app.py"),
                result("b", 3))

    assert got["doing"] == "サブエージェントに任せている: 実装を任せる"


def test_asking_the_user_in_the_terminal_is_told():
    assert parse(use("a", "AskUserQuestion", 1, questions=[]))["doing_tool"] == "AskUserQuestion"


def test_side_chains_and_unrelated_records_are_left_out():
    got = parse({"type": "assistant", "isSidechain": True, "timestamp": ts(9),
                 "message": {"content": [{"type": "tool_use", "id": "z", "name": "Bash", "input": {}}]}},
                {"type": "custom-title", "timestamp": ts(9), "customTitle": "x"}, said("a", 2))

    assert (got["doing"], got["last_at"]) == (None, at(2))


def test_a_running_subagent_keeps_the_session_looking_alive(tmp_path: Path):
    folder = tmp_path / transcripts.folder_name("/w")
    (folder / "s1" / "subagents").mkdir(parents=True)
    (folder / "s1.jsonl").write_text(json.dumps(use("a", "Agent", 1, description="実装")) + "\n")
    sub = folder / "s1" / "subagents" / "agent-1.jsonl"
    sub.write_text("{}\n")
    os.utime(sub, (at(30), at(30)))

    got = activity.Cache(tmp_path).get("/w", "s1")

    assert got["last_at"] == at(30)


def test_missing_files_give_nothing(tmp_path: Path):
    assert activity.Cache(tmp_path).get("/w", "none") is None
    assert activity.Cache(tmp_path).get("/w", "../../etc") is None


def test_keys_tell_apart_messages_that_only_share_the_beginning():
    head = "board: ユーザーからの指示: " + "あ" * 60

    assert activity.match_key(head + "1") != activity.match_key(head + "2")
    assert activity.match_key("a  b\nc") == activity.match_key("a b c")


def test_a_prompt_with_an_image_starts_the_work_and_system_notes_do_not():
    image = {"type": "user", "timestamp": ts(3), "message": {"content": [{"type": "image"}, {"type": "text", "text": "これ見て"}]}}
    note = prompt("<task-notification>終わった</task-notification>", 5)

    got = parse(prompt("始めて", 1), use("t", "Bash", 2, command="ls"), image, note)

    assert (got["turn_at"], got["doing"]) == (at(3), None)


def test_a_subagent_running_beside_another_tool_is_shown_first():
    got = parse(use("a", "Agent", 1, description="実装"), use("b", "Bash", 2, command="sleep 9"))

    assert got["doing_tool"] == "Agent"


def test_the_cache_does_not_hand_out_what_it_keeps(tmp_path: Path):
    folder = tmp_path / transcripts.folder_name("/w")
    folder.mkdir(parents=True)
    (folder / "s1.jsonl").write_text(json.dumps(enqueue("board: x", 1)) + "\n")
    cache = activity.Cache(tmp_path)

    cache.get("/w", "s1")["received"][0]["read_at"] = 1.0

    assert cache.get("/w", "s1")["received"][0]["read_at"] is None

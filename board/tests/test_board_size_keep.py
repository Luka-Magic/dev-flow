"""#57 R4・R5・R8: 短くしない行、保存してある記録、ほかの欄。"""
from __future__ import annotations

import json

import pytest

import compose
import records
from board_app import app_inputs
from board_size_samples import (data, done, get_board, gh, old_lines, report, row_of, serve, short_row, step, tokyo,
                                write)
from samples import issue

pytestmark = pytest.mark.integration


def test_r4_1_done_stage_with_open_ask_is_active_and_whole(serve, board_root):
    ask = {"ts": "2026-12-19T11:00:00", "kind": "ask", "ask_id": "a1", "text": "消してよい?"}
    write(board_root, old_lines()[:3] + [ask] + old_lines()[3:])

    row = short_row(serve())

    assert row["status"] == "active"
    assert len(row["history"]) == 5
    assert "history_short" not in row


def test_r4_2_todo_row_is_whole(serve, board_root):
    lines = [report("12-10", text=f"報告 {i}") for i in range(3)]
    write(board_root, lines)

    row = short_row(serve(data(gh=gh(prs=[], issues=[issue(7)]))))

    assert row["status"] == "todo"
    assert len(row["history"]) == 3
    assert "history_short" not in row


def hub_lines() -> list[dict]:
    """hub の記録 10 件(12-10〜12-20、完了の記録を含む)。"""
    return [report(f"12-{d}") for d in range(10, 19)] + [done("12-20")]


def test_r4_3_hub_row_is_whole(serve, board_root):
    write(board_root, hub_lines(), topic="_hub")

    board = get_board(serve())

    row = next(t for t in board["tabs"] if t["project"] == "pa")["hub"]["row"]
    assert len(row["history"]) == 10
    assert "history_short" not in row


def test_r5_1_record_file_is_unchanged(serve, board_root):
    write(board_root, old_lines())
    path = records.record_path(board_root, "pa", "7")
    before = path.read_bytes()
    port = serve()

    get_board(port)
    get_board(port)

    assert path.read_bytes() == before


def without_history(value):
    """history と history_short を除いた写し。"""
    if isinstance(value, dict):
        return {k: without_history(v) for k, v in value.items() if k not in ("history", "history_short")}
    if isinstance(value, list):
        return [without_history(v) for v in value]
    return value


def before_and_after(serve, material: dict) -> tuple[dict, dict]:
    """同じ材料で、短くする前の一覧(compose の結果)と、返ってきた一覧。"""
    port = serve(material)
    full = json.loads(json.dumps(compose.compose(app_inputs(serve.apps[-1]))))
    return full, get_board(port)


def test_r8_1_other_fields_of_a_shortened_row(serve, board_root):
    write(board_root, old_lines())

    full, short = before_and_after(serve, data())

    assert row_of(short)["history_short"] is True
    assert without_history(row_of(short)) == without_history(row_of(full))


def test_r8_2_other_fields_of_the_board(serve, board_root):
    write(board_root, old_lines())
    write(board_root, [step("12-10", "implement")], topic="8")

    full, short = before_and_after(serve, data(gh=gh(issues=[*gh()["pa"]["issues"], issue(8)])))

    assert {row_of(short)["status"], row_of(short, "8")["status"]} == {"done", "active"}
    assert row_of(short)["artifacts"]
    assert without_history(short) == without_history(full)

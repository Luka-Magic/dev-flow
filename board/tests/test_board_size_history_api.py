"""#57 R6(と R5-2): GET /api/history は、1 行の短くする前の history を返す。"""
from __future__ import annotations

import json

import pytest

from board_size_samples import data, done, get_board, gh, old_lines, report, serve, step, tokyo, write
from samples import issue
from test_server import request

pytestmark = pytest.mark.integration

FULL = [("2026-12-20T10:00:00", "report", "報告 12-20"), ("2026-12-19T10:00:00", "report", "報告 12-19"),
        ("2026-12-18T10:00:00", "step", "段階: 完了"), ("2026-12-15T10:00:00", "step", "段階: 実装")]


def history(port: int, query: str = "project=pa&topic=7") -> list[dict]:
    status, _, body = request(port, "GET", f"/api/history?{query}")
    assert status == 200, body
    return json.loads(body)["history"]


def test_r6_1_whole_history_of_a_shortened_row(serve, board_root):
    write(board_root, old_lines())

    got = history(serve())

    assert [(h["ts"], h["kind"], h["text"]) for h in got] == FULL


def test_r5_2_whole_history_after_the_board_was_shortened(serve, board_root):
    write(board_root, old_lines())
    port = serve()
    get_board(port)
    get_board(port)

    assert [(h["ts"], h["kind"], h["text"]) for h in history(port)] == FULL


def test_r6_2_limit_stays_200(serve, board_root):
    write(board_root, [report("12-10", text=f"報告 {i}") for i in range(250)])

    got = history(serve())

    assert [h["text"] for h in got] == [f"報告 {i}" for i in range(249, 49, -1)]


def test_r6_3_active_row(serve, board_root):
    write(board_root, [step("12-10", "implement")] + [report("12-10", text=f"報告 {i}") for i in range(29)])

    assert len(history(serve(data(gh=gh(prs=[], issues=[issue(7)]))))) == 30


def test_r6_4_hub_row(serve, board_root):
    write(board_root, [report(f"12-{d}") for d in range(10, 19)] + [done("12-20")], topic="_hub")

    assert len(history(serve(), "project=pa&topic=_hub")) == 10


def test_r6_5_without_project(serve, board_root):
    write(board_root, old_lines())

    assert request(serve(), "GET", "/api/history?topic=7")[0] == 400


def test_r6_6_without_topic(serve, board_root):
    write(board_root, old_lines())

    assert request(serve(), "GET", "/api/history?project=pa")[0] == 400


def test_r6_7_bad_key(serve, board_root):
    write(board_root, old_lines())

    assert request(serve(), "GET", "/api/history?project=pa&topic=a%20b")[0] == 400


def test_r6_8_no_such_row(serve, board_root):
    write(board_root, old_lines())

    assert request(serve(), "GET", "/api/history?project=pa&topic=999")[0] == 404


def test_r6_9_unknown_project(serve, board_root):
    write(board_root, old_lines())

    assert request(serve(), "GET", "/api/history?project=zz&topic=7")[0] == 404


def test_r6_10_unknown_host_is_refused(serve, board_root):
    write(board_root, old_lines())

    status = request(serve(), "GET", "/api/history?project=pa&topic=7", headers={"Host": "evil.example"})[0]

    assert status == 403

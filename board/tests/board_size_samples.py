"""#57(一覧を軽くする)の見本: 日本時間の 2026-12-23 12:00 に一覧を読む。"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

import pytest

import records
import server
from samples import closed_port, grill_topic, inputs, issue, pr
from test_server import FakeCollector, request

PROJECT = "pa"
NOW = 1_797_994_800.0  # 2026-12-23T12:00:00+09:00
OLD_MERGED = "2026-12-18T01:00:00Z"
OLD_CLOSED = "2026-12-18T01:05:00Z"


@pytest.fixture
def tokyo(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("TZ", "Asia/Tokyo")
    time.tzset()
    yield
    monkeypatch.undo()
    time.tzset()


def report(day: str, clock: str = "10:00:00", text: str | None = None) -> dict:
    return {"ts": f"2026-{day}T{clock}", "kind": "report", "text": text or f"報告 {day}"}


def step(day: str, stage: str) -> dict:
    return {"ts": f"2026-{day}T10:00:00", "kind": "step", "stage": stage}


def done(day: str) -> dict:
    return step(day, "done")


def old_lines() -> list[dict]:
    """古い完了の行の記録(書いた順 = 古い順)。"""
    return [step("12-15", "implement"), done("12-18"), report("12-19"), report("12-20")]


def merged(number: int = 70, at: object = OLD_MERGED) -> dict:
    return {**pr(number, "7-x", state="MERGED"), "mergedAt": at}


def closed(at: object = OLD_CLOSED) -> dict:
    return {**issue(7, state="CLOSED"), "closedAt": at}


def gh(prs: list[dict] | None = None, issues: list[dict] | None = None) -> dict:
    return {PROJECT: {"prs": [merged()] if prs is None else prs, "issues": [closed()] if issues is None else issues}}


def data(**over) -> dict:
    base = {"now": NOW, "projects": {PROJECT: {"hub": "pa_hub", "path": "/work/pa"}}, "gh": gh()}
    return inputs(**{**base, **over})


def write(root: Path, lines: list[dict], topic: str = "7") -> None:
    for line in lines:
        records.append(root, PROJECT, topic, line)


@pytest.fixture
def serve(tokyo, board_root: Path):
    """serve(材料 or 集め役) → 空きポートで動く board。組んだ App は serve.apps に並ぶ。"""
    running = []

    def start(source: dict | FakeCollector | None = None) -> int:
        collector = source if isinstance(source, FakeCollector) else FakeCollector(data() if source is None else source)
        collector.root = board_root
        app = server.App(root=board_root, collector=collector, grill_url=f"http://127.0.0.1:{closed_port()}")
        httpd = server.make_server(app, 0)
        threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
        running.append(httpd)
        start.apps.append(app)
        return httpd.server_address[1]

    start.apps = []

    yield start
    for httpd in running:
        httpd.shutdown()
        httpd.server_close()


def get_board(port: int) -> dict:
    status, _, body = request(port, "GET", "/api/board")
    assert status == 200, body
    return json.loads(body)


def row_of(board: dict, topic: str = "7") -> dict:
    return next(r for tab in board["tabs"] for r in tab["rows"] if r["topic"] == topic)


def short_row(port: int, topic: str = "7") -> dict:
    return row_of(get_board(port), topic)


def stamps(row: dict) -> list[str]:
    """履歴を「12-20 report」の形にする(完了の記録は「12-18 完了」)。"""
    return [f"{h['ts'][5:10]} {'完了' if h['text'] == '段階: 完了' else h['kind']}" for h in row["history"]]

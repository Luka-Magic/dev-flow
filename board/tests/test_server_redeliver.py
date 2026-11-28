"""見張り(サーバーの中で一定間隔に回る): 届いていない回答を届け直す。送るのは偽物の配達。"""
from __future__ import annotations

from pathlib import Path

import pytest
from fakes import FakeCourier, FakeTmux
from samples import NOW, closed_port, inputs, issue, session
from test_server import FakeCollector

import records
import server

pytestmark = pytest.mark.integration


def _app(board_root: Path) -> server.App:
    data = inputs(gh={"demo": {"issues": [issue(5)], "prs": []}},
                  sessions=[session("demo-5", "/work/demo/.claude/worktrees/5-export", minutes_ago=30),
                            session("demo_hub", "/work/demo", minutes_ago=1)],
                  briefs=[{"file": "20260901-plan-5-export.html", "topic": "plan-5-export", "round": 1,
                           "answered": True, "answered_at": NOW - 600, "title": "", "date": "20260901"}],
                  worktrees={"demo": ["5-export"]}, diagrams_dir="/data/diagrams")
    collector = FakeCollector(data)
    collector.root = board_root
    records.append(board_root, "demo", "5", {"ts": "2026-09-01T00:00:00", "kind": "step", "stage": "briefing", "issue": 5})
    return server.App(root=board_root, collector=collector, courier=FakeCourier(ok=True), tmux=FakeTmux(),
                      grill_url=f"http://127.0.0.1:{closed_port()}")


def test_tick_resends_once_and_records_it(board_root: Path):
    app = _app(board_root)

    first = server.redeliver_tick(app)
    second = server.redeliver_tick(app)

    assert [a["to"] for a in first] == ["session"] and second == []
    assert app.courier.sent == [("demo-5", "board: 実装前の説明に回答が届いている。"
                                           "/data/diagrams/answers/plan-5-export-round-1.json を読んで続けて")]
    last = records.read(board_root, "demo", "5")[-1]
    assert (last["kind"], last["redeliver"], last["to"], last["delivered"]) == ("sent", "brief:plan-5-export:1",
                                                                                 "session", True)


def test_dry_run_lists_without_sending_or_recording(board_root: Path):
    app = _app(board_root)

    planned = server.redeliver_tick(app, dry_run=True)

    assert [a["target"]["name"] for a in planned] == ["demo-5"]
    assert app.courier.sent == []
    assert [x["kind"] for x in records.read(board_root, "demo", "5")] == ["step"]


@pytest.mark.parametrize("env, conf, expected", [
    ({}, {}, (True, 30.0, 120.0)),
    ({"BOARD_REDELIVER": "0"}, {}, (False, 30.0, 120.0)),
    ({}, {"redeliver": False}, (False, 30.0, 120.0)),
    ({"BOARD_REDELIVER_INTERVAL": "10", "BOARD_REDELIVER_WAIT": "300"}, {}, (True, 10.0, 300.0)),
    ({"BOARD_REDELIVER_WAIT": "x"}, {"redeliver_wait": 60}, (True, 30.0, 60.0)),
])
def test_watcher_settings_come_from_env_then_config(env, conf, expected):
    assert server.redeliver_settings(env, conf) == expected


def test_tick_waits_while_the_github_list_is_loading(board_root: Path):
    app = _app(board_root)
    app.collector.data["gh"] = {"demo": {"issues": [], "prs": [], "loading": True}}

    assert server.redeliver_tick(app) == [] and app.courier.sent == []


@pytest.mark.parametrize("env, expected", [({"BOARD_REDELIVER": "false"}, False), ({"BOARD_REDELIVER": "off"}, False),
                                           ({"BOARD_REDELIVER_INTERVAL": "inf"}, True),
                                           ({"BOARD_REDELIVER_INTERVAL": "0.001"}, True)])
def test_watcher_settings_are_kept_sane(env, expected):
    on, interval, _ = server.redeliver_settings(env, {})

    assert on is expected and 5.0 <= interval < float("inf")

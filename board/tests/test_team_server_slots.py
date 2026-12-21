"""R9: POST /api/slots は班を受けて、その班の枠を書き、班の名前入りで知らせる。"""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from test_server import deliver_now, request

import records

pytestmark = pytest.mark.integration


def _with_wrapper(app) -> None:
    app.collector.data["projects"] = {"demo": {"hub": "demo_hub", "path": "/work/demo",
                                               "wrapper": "/opt/bin/demo-parallel.sh"}}


def _settings(root: Path) -> dict:
    return json.loads((root / "settings" / "demo.json").read_text())


def test_r9_1_team_slot_is_written(base, app, board_root: Path):
    _with_wrapper(app)

    status = request(base, "POST", "/api/slots", {"project": "demo", "max": 3, "team": "design"})[0]

    assert 200 <= status < 300
    assert _settings(board_root)["max_children_design"] == 3
    entry = next(x for x in records.read(board_root, "demo", "_hub") if x["kind"] == "slots")
    assert (entry["max"], entry["team"]) == (3, "design")


def test_r9_2_no_team_means_dev(base, app, board_root: Path):
    _with_wrapper(app)

    request(base, "POST", "/api/slots", {"project": "demo", "max": 4})

    assert _settings(board_root)["max_children_dev"] == 4
    entry = next(x for x in records.read(board_root, "demo", "_hub") if x["kind"] == "slots")
    assert entry["team"] == "dev"


def test_r9_3_unknown_team_is_400_and_nothing_changes(base, app, board_root: Path):
    _with_wrapper(app)

    status = request(base, "POST", "/api/slots", {"project": "demo", "max": 3, "team": "sales"})[0]

    assert status == 400
    assert not (board_root / "settings").exists()
    assert [x for x in records.read(board_root, "demo", "_hub") if x["kind"] == "slots"] == []


def test_r9_4_hub_message_has_the_team_name(base, app, board_root: Path):
    _with_wrapper(app)

    request(base, "POST", "/api/slots", {"project": "demo", "max": 3, "team": "design"})
    deliver_now(app)

    [(name, text)] = app.courier.sent
    assert name == "demo_hub" and "デザイン班" in text and "3" in text

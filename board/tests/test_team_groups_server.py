"""#39 R8: POST /api/slots の班の扱いは #35 のまま(凍結: docs/test-cases/39-board-teams-ui.md)。"""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from test_server import request

import slots

pytestmark = pytest.mark.integration


def _with_wrapper(app) -> None:
    app.collector.data["projects"] = {"p": {"hub": "p_hub", "path": "/work/p", "wrapper": "/opt/bin/p-parallel.sh"}}
    app.collector.data["gh"] = {"p": {"prs": [], "issues": [
        {"number": 1, "title": "doc", "state": "OPEN", "url": "https://example.invalid/1",
         "labels": [{"name": "team:docs"}]}]}}


def _settings(root: Path) -> dict:
    return json.loads((root / "settings" / "p.json").read_text())


def test_r8_1_heading_form_writes_the_team_slot(base, app, board_root: Path):
    _with_wrapper(app)

    status = request(base, "POST", "/api/slots", {"project": "p", "max": 1, "team": "docs"})[0]

    assert 200 <= status < 300
    assert _settings(board_root)["max_children_docs"] == 1
    app.collector.data["slots"] = {"p": {"docs": slots.read(board_root, "p", "docs")}}  # collect が設定ファイルから読む値
    board = json.loads(request(base, "GET", "/api/board")[2])
    tab = next(t for t in board["tabs"] if t["project"] == "p")
    assert next(g for g in tab["groups"] if g["team"] == "docs")["slots"]["max"] == 1


def test_r8_2_over_the_limit_is_refused(base, app, board_root: Path):
    _with_wrapper(app)
    request(base, "POST", "/api/slots", {"project": "p", "max": 2, "team": "docs"})
    before = _settings(board_root)
    limit = 6  # slots_limit が無い設定の既定

    status = request(base, "POST", "/api/slots", {"project": "p", "max": limit + 1, "team": "design"})[0]

    assert status == 400 and _settings(board_root) == before

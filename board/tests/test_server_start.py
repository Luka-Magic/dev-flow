"""POST /api/start: hub を始める(起動の部品は偽物)。子を始めるのは hub だけ(board からは始めない)。"""
from __future__ import annotations

import outbox
from deliver import clean_text
import json
import threading
from pathlib import Path

import pytest

import courier
import records
import server
import sessions
from fakes import FakeLauncher
from samples import mask_ids, closed_port, inputs, issue, session
from test_server import FakeCollector, request

pytestmark = pytest.mark.integration
CONF = {"path": "/work/demo", "hub": "demo_hub", "tmux_session": "demo", "hub_script": "/opt/bin/demo-hub.sh",
        "wrapper": "/opt/bin/demo-parallel.sh"}


@pytest.fixture
def make(board_root: Path):
    started = []

    def build(sessions=(), conf=CONF, launcher=None):
        collector = FakeCollector(inputs(projects={"demo": conf}, sessions=list(sessions),
                                         gh={"demo": {"issues": [issue(53, "列幅をそろえる"), issue(7),
                                                                 issue(55, "fix: 保存が落ちる")], "prs": []}}))
        collector.root = board_root
        app = server.App(root=board_root, collector=collector, grill_url=f"http://127.0.0.1:{closed_port()}",
                         launcher=launcher or FakeLauncher())
        httpd = server.make_server(app, 0)
        threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
        started.append(httpd)
        return app, httpd.server_address[1]

    yield build
    for h in started:
        h.shutdown()
        h.server_close()


def test_start_hub_launches_records_and_then_shows_starting(make, board_root: Path):
    app, port = make()

    status, _, body = request(port, "POST", "/api/start", {"project": "demo", "kind": "hub"})

    assert status == 200 and json.loads(body)["ok"] is True
    [plan] = app.launcher.hubs
    assert plan.argv == ("/opt/bin/demo-hub.sh", "--name", "demo_hub")
    [entry] = records.read(board_root, "demo", "_hub")
    assert (entry["kind"], entry["what"], entry["by"], entry["ok"]) == ("start", "hub", "board", True)
    board = json.loads(request(port, "GET", "/api/board")[2])
    assert board["tabs"][0]["hub"]["label"] == "Starting"


def test_hub_is_not_started_twice(make):
    running_app, running = make(sessions=[session("demo_hub", "/work/demo", status="busy")])
    app, port = make()

    already = request(running, "POST", "/api/start", {"project": "demo", "kind": "hub"})
    first = request(port, "POST", "/api/start", {"project": "demo", "kind": "hub"})[0]
    second = request(port, "POST", "/api/start", {"project": "demo", "kind": "hub"})

    assert already[0] == 409 and "動いている" in json.loads(already[2])["error"]
    assert running_app.launcher.hubs == []
    assert (first, second[0]) == (200, 409)
    assert len(app.launcher.hubs) == 1


def test_hub_without_script_is_refused_with_reason(make):
    conf = {k: v for k, v in CONF.items() if k != "hub_script"}
    app, port = make(conf=conf)

    status, _, body = request(port, "POST", "/api/start", {"project": "demo", "kind": "hub"})

    assert (status, json.loads(body)["error"]) == (409, "起動スクリプトが無い")
    assert app.launcher.hubs == []


@pytest.mark.parametrize("body", [
    {"project": "demo", "kind": "child", "issue": 53, "slug": "x; rm -rf ~", "fix": False},
    {"project": "demo", "kind": "child", "issue": "53", "slug": "ok", "fix": False},
    {"project": "demo", "kind": "child", "issue": 53, "slug": "ok", "fix": "no"},
    {"project": "demo", "kind": "shell", "cmd": "ls"},
    {"project": "../x", "kind": "hub"},
])
def test_bad_values_are_refused_before_anything_runs(make, board_root: Path, body):
    app, port = make()

    status = request(port, "POST", "/api/start", body)[0]

    assert status == 400
    assert app.launcher.hubs == []
    assert not (board_root / "records").exists()


def test_board_has_no_way_to_start_a_child(make):
    """子を始めるのは hub だけ: 名前決めの入口は無く、/api/start は子を断る。"""
    app, port = make()

    naming = request(port, "POST", "/api/child-name", {"project": "demo", "issue": 53})[0]
    child = request(port, "POST", "/api/start", {"project": "demo", "kind": "child", "issue": 53})[0]
    board = json.loads(request(port, "GET", "/api/board")[2])

    assert (naming, child) == (404, 400)
    assert all("child_start" not in r for r in board["tabs"][0]["rows"])


def test_send_to_hub_row_goes_to_the_hub(make, board_root: Path):
    from fakes import FakeCourier, FakeTmux

    app, port = make(sessions=[session("demo_hub", "/work/demo")])
    app.courier, app.tmux = FakeCourier(ok=True), FakeTmux()

    status = request(port, "POST", "/api/send", {"project": "demo", "topic": "_hub", "text": "main を取り込んで"})[0]
    courier.tick(app)

    assert status == 200
    pane = sessions.tmux_target(app.collector.data["sessions"][0]["tmux"])
    assert mask_ids(app.tmux.sent) == [(pane, clean_text(outbox.instruction_message("main を取り込んで", "i-ID")))]
    assert records.read(board_root, "demo", "_hub")[-1]["kind"] == "sent"


def test_topic_the_hub_runs_itself_can_be_messaged_and_goes_to_the_hub(base: int, app, board_root: Path):
    import json as _json
    import records as _records
    _records.append(board_root, "demo", "demo-plan", {"kind": "step", "stage": "plan"})

    status, _, body = request(base, "POST", "/api/send", {"project": "demo", "topic": "demo-plan", "text": "方式を比べて"})

    assert status == 200 and _json.loads(body)["to"] == "hub"
    last = _records.read(board_root, "demo", "_hub")[-1]
    assert last["kind"] == "instruct" and "demo-plan" in last["text"] and last["text"].endswith("方式を比べて")

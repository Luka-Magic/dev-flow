"""POST /api/start: 中心と子を始める(起動の部品は偽物)。"""
from __future__ import annotations

import json
import threading
from pathlib import Path

import pytest

import records
import server
from fakes import FakeLauncher, FakeNamer
from samples import closed_port, inputs, issue, session
from test_server import FakeCollector, request

pytestmark = pytest.mark.integration
CONF = {"path": "/work/demo", "hub": "demo_hub", "tmux_session": "demo", "hub_script": "/opt/bin/demo-hub.sh",
        "wrapper": "/opt/bin/demo-parallel.sh"}


@pytest.fixture
def make(board_root: Path):
    started = []

    def build(sessions=(), conf=CONF, launcher=None, namer=None):
        collector = FakeCollector(inputs(projects={"demo": conf}, sessions=list(sessions),
                                         gh={"demo": {"issues": [issue(53, "列幅をそろえる"), issue(7),
                                                                 issue(55, "fix: 保存が落ちる")], "prs": []}}))
        collector.root = board_root
        app = server.App(root=board_root, collector=collector, grill_url=f"http://127.0.0.1:{closed_port()}",
                         launcher=launcher or FakeLauncher(), namer=namer or FakeNamer())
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


def named(port: int, issue: int) -> dict:
    """「子を始める」を押したときの名前決め(確認を出す前)。"""
    status, _, body = request(port, "POST", "/api/child-name", {"project": "demo", "issue": issue})
    assert status == 200, body
    return json.loads(body)


def test_child_start_records_and_returns_wrapper_output(make, board_root: Path):
    app, port = make()
    named(port, 53)

    status, _, body = request(port, "POST", "/api/start",
                              {"project": "demo", "kind": "child", "issue": 53, "slug": "column-width", "fix": False})

    assert status == 200
    assert app.launcher.children[0].arg == "53-column-width"
    [entry] = records.read(board_root, "demo", "53")
    assert (entry["kind"], entry["what"], entry["arg"], entry["ok"]) == ("start", "child", "53-column-width", True)


def test_child_refused_by_the_limit_shows_the_wrappers_reason(make, board_root: Path):
    refusal = "子の上限 3 を超えます（動いている: 3、起動しようとした: 1）。"
    app, port = make(launcher=FakeLauncher(ok=False, code=1, output=refusal), namer=FakeNamer("save-crash"))
    named(port, 55)

    status, _, body = request(port, "POST", "/api/start",
                              {"project": "demo", "kind": "child", "issue": 55, "slug": "save-crash", "fix": True})
    again = request(port, "POST", "/api/start",
                    {"project": "demo", "kind": "child", "issue": 55, "slug": "save-crash", "fix": True})[0]

    assert status == 200
    assert json.loads(body) == {"ok": False, "code": 1, "output": refusal, "settled": True}
    assert again == 200  # 断られたら、もう一度押せる
    entry = records.read(board_root, "demo", "55")[0]
    assert (entry["ok"], entry["arg"], entry["output_tail"]) == (False, "55-save-crash@fix", refusal)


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
    assert (app.launcher.hubs, app.launcher.children) == ([], [])
    assert not (board_root / "records").exists()


def test_child_is_not_started_where_a_session_runs(make):
    app, port = make(sessions=[session("demo-7", "/work/demo/.claude/worktrees/7-export")])

    status = request(port, "POST", "/api/start", {"project": "demo", "kind": "child", "issue": 7, "slug": "e", "fix": False})[0]

    assert status == 409
    assert app.launcher.children == []


def test_send_to_hub_row_goes_to_the_hub(make, board_root: Path):
    from fakes import FakeCourier, FakeTmux

    app, port = make(sessions=[session("demo_hub", "/work/demo")])
    app.courier, app.tmux = FakeCourier(ok=True), FakeTmux()

    status = request(port, "POST", "/api/send", {"project": "demo", "topic": "_hub", "text": "main を取り込んで"})[0]

    assert status == 200
    assert app.courier.sent == [("demo_hub", "main を取り込んで")]
    assert records.read(board_root, "demo", "_hub")[-1]["kind"] == "sent"


def test_child_whose_wrapper_did_not_finish_stays_starting(make):
    from start import Result

    launcher = FakeLauncher()
    launcher.result = Result(False, None, "ラッパーが 180 秒で終わらなかった", settled=False)
    app, port = make(launcher=launcher)
    named(port, 53)
    body = {"project": "demo", "kind": "child", "issue": 53, "slug": "column-width", "fix": False}

    first = request(port, "POST", "/api/start", body)[0]
    again = request(port, "POST", "/api/start", body)[0]

    assert (first, again) == (200, 409)
    assert len(launcher.children) == 1


def test_child_with_an_existing_worktree_must_use_its_slug(make):
    app, port = make()
    app.collector.data["worktrees"] = {"demo": ["53-column-width"]}

    other = request(port, "POST", "/api/start", {"project": "demo", "kind": "child", "issue": 53, "slug": "widths", "fix": False})
    same = request(port, "POST", "/api/start", {"project": "demo", "kind": "child", "issue": 53, "slug": "column-width", "fix": False})

    assert other[0] == 409 and "column-width" in json.loads(other[2])["error"]
    assert same[0] == 200
    assert [c.arg for c in app.launcher.children] == ["53-column-width"]


def test_pressing_child_start_decides_the_name_from_the_issue_title_and_shows_it(make):
    app, port = make()

    doc = named(port, 53)

    assert app.namer.asked == [(53, "列幅をそろえる")]
    assert doc == {"ok": True, "slug": "column-width", "fix": False, "kind_label": "機能", "source": "claude",
                   "arg": "53-column-width",
                   "confirm": "#53 の子を 53-column-width(機能)で始めます。作業ツリーと窓が作られます"}
    assert app.launcher.children == []  # 名前を決めるだけで、まだ始めない


def test_existing_worktree_name_is_used_without_asking(make):
    app, port = make()
    app.collector.data["worktrees"] = {"demo": ["53-column-width"]}

    doc = named(port, 53)

    assert (doc["slug"], doc["source"], app.namer.asked) == ("column-width", "worktree", [])


def test_child_is_not_started_with_a_name_other_than_the_decided_one(make):
    app, port = make()
    unnamed = request(port, "POST", "/api/start",
                      {"project": "demo", "kind": "child", "issue": 53, "slug": "column-width", "fix": False})
    named(port, 53)
    other_slug = request(port, "POST", "/api/start",
                         {"project": "demo", "kind": "child", "issue": 53, "slug": "widths", "fix": False})
    other_kind = request(port, "POST", "/api/start",
                         {"project": "demo", "kind": "child", "issue": 53, "slug": "column-width", "fix": True})

    assert [unnamed[0], other_slug[0], other_kind[0]] == [409, 409, 409]
    assert app.launcher.children == []


def test_name_question_already_running_is_refused_with_a_reason(make):
    app, port = make(namer=FakeNamer(busy=True))

    status, _, body = request(port, "POST", "/api/child-name", {"project": "demo", "issue": 53})

    assert status == 409 and "途中" in json.loads(body)["error"]


@pytest.mark.parametrize("body", [{"project": "demo", "issue": "53"}, {"project": "demo", "issue": True},
                                  {"project": "../x", "issue": 53}])
def test_bad_values_for_naming_are_refused_before_asking(make, body):
    app, port = make()

    status = request(port, "POST", "/api/child-name", body)[0]

    assert status == 400 and app.namer.asked == []


def test_pressing_again_right_away_reuses_the_name_instead_of_asking_again(make):
    app, port = make()

    first, second = named(port, 53), named(port, 53)

    assert first == second and len(app.namer.asked) == 1

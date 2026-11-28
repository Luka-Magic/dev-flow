"""共通の準備: board/ を import できるようにし、記録の置き場所を一時フォルダにする。

app / base: 見本の材料と偽物の配達で組んだ board と、空きポートで動かしたその HTTP サーバー。
"""
from __future__ import annotations

import sys
import threading
from pathlib import Path

import pytest

BOARD = Path(__file__).resolve().parents[1]
if str(BOARD) not in sys.path:
    sys.path.insert(0, str(BOARD))


@pytest.fixture
def board_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "devflow"
    root.mkdir()
    monkeypatch.setenv("BOARD_ROOT", str(root))
    return root


@pytest.fixture
def app(board_root: Path):
    from fakes import FakeCourier, FakeTmux
    from samples import closed_port, inputs, issue, session
    from test_server import FakeCollector

    import records
    import server

    collector = FakeCollector(inputs(
        gh={"demo": {"issues": [issue(5)], "prs": []}},
        sessions=[session("demo-5", "/work/demo/.claude/worktrees/5-export", pane="> \n"),
                  session("demo_hub", "/work/demo")],
    ))
    collector.root = board_root
    records.append(board_root, "demo", "5", {"kind": "step", "stage": "review", "issue": 5})
    app = server.App(root=board_root, collector=collector, courier=FakeCourier(ok=True), tmux=FakeTmux(),
                     grill_url=f"http://127.0.0.1:{closed_port()}", allowed_hosts=frozenset())
    return app


@pytest.fixture
def base(app):
    import server

    httpd = server.make_server(app, 0)
    thread = threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    thread.start()
    yield httpd.server_address[1]
    httpd.shutdown()
    httpd.server_close()

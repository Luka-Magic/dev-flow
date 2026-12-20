"""server.py の結合テスト: 一時フォルダと見本を相手に、空きポートで起動して HTTP で叩く。"""
from __future__ import annotations

import outbox
from samples import mask_ids
from deliver import clean_text
import http.client
import json
from pathlib import Path

import pytest

import courier
import records

pytestmark = pytest.mark.integration


class FakeCollector:
    def __init__(self, data: dict):
        self.data = data

    def inputs(self) -> dict:
        return {**self.data, "records": records.read_all(Path(self.root))}


def request(port: int, method: str, path: str, body: bytes | dict | None = None, headers: dict | None = None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    data = json.dumps(body).encode() if isinstance(body, dict) else body
    hdrs = {"Host": f"127.0.0.1:{port}"}
    if data is not None:
        hdrs.update({"Content-Type": "application/json", "Origin": f"http://127.0.0.1:{port}"})
    hdrs.update(headers or {})
    conn.request(method, path, body=data, headers=hdrs)
    res = conn.getresponse()
    out = res.status, dict(res.getheaders()), res.read()
    conn.close()
    return out


def test_get_board_returns_all_projects_as_json(base: int):
    status, headers, body = request(base, "GET", "/api/board")

    assert status == 200
    assert headers["Content-Type"].startswith("application/json")
    doc = json.loads(body)
    assert [t["label"] for t in doc["tabs"]] == ["demo"]
    assert doc["tabs"][0]["rows"][0]["stage"] == "review"


def test_r11_post_must_be_json(base: int):
    status, _, _ = request(base, "POST", "/api/send", b"project=demo", {"Content-Type": "application/x-www-form-urlencoded"})

    assert status == 415


def test_r11_post_from_another_origin_is_refused(base: int):
    body = {"project": "demo", "topic": "5", "text": "やあ"}

    status, _, _ = request(base, "POST", "/api/send", body, {"Origin": "http://evil.example"})
    no_origin = request(base, "POST", "/api/send", body, {"Origin": ""})[0]

    assert status == 403
    assert no_origin == 403


def test_r11_unknown_host_name_is_refused(base: int):
    status, _, _ = request(base, "GET", "/api/board", headers={"Host": f"rebind.example:{base}"})

    assert status == 403


def test_r11_bad_topic_key_is_refused(base: int, board_root: Path):
    status, _, body = request(base, "POST", "/api/send", {"project": "demo", "topic": "../../x", "text": "a"})

    assert status == 400
    assert "題材" in json.loads(body)["error"]


def deliver_now(app) -> list[dict]:
    """配達係を 1 回まわす(テストのサーバーは見張りを動かさない)。"""
    return courier.tick(app)


def pane_of(app, name: str) -> str:
    """セッション名から、tmux で打つ宛先(%ペイン)。ユーザーの言葉はまず tmux で届く。"""
    import sessions
    return sessions.tmux_target(next(s for s in app.collector.data["sessions"] if s["name"] == name)["tmux"])


def sent_to(app) -> list[tuple[str, str]]:
    """届けたもの (セッション名, 文)。tmux で打ったもの(ユーザーの言葉)を先に、配達係で送ったものをあとに並べる。"""
    import sessions
    names = {sessions.tmux_target(s["tmux"]): s["name"] for s in app.collector.data["sessions"] if s.get("tmux")}
    return [(names.get(p, p), t) for p, t in (app.tmux.sent if app.tmux else [])] + list(app.courier.sent)


def test_send_is_written_to_the_record_and_the_courier_delivers_it(base: int, app, board_root: Path):
    woken = []
    app.wake = lambda: woken.append(1)

    status, _, body = request(base, "POST", "/api/send", {"project": "demo", "topic": "5", "text": "CI を見て"})

    doc = json.loads(body)
    assert status == 200 and doc["ok"] is True and woken == [1]
    assert app.courier.sent == []  # 画面は記録に書くだけ
    entry = records.read(board_root, "demo", "5")[-1]
    assert (entry["kind"], entry["text"], entry["deliver_id"]) == ("instruct", "CI を見て", doc["queued"])
    deliver_now(app)
    deliver_now(app)
    assert mask_ids(app.tmux.sent) == [(pane_of(app, "demo-5"), clean_text(outbox.instruction_message("CI を見て", "i-ID")))]  # 届いたものは二度と送らない
    assert app.courier.sent == []  # ユーザーの言葉は tmux で窓に打つ(本人の入力として届く)
    last = records.read(board_root, "demo", "5")[-1]
    assert (last["kind"], last["for"], last["delivered"]) == ("sent", doc["queued"], True)


def test_send_to_a_row_without_a_session_is_refused(base: int, app, board_root: Path):
    records.append(board_root, "demo", "9", {"kind": "step", "stage": "plan", "issue": 9})

    status = request(base, "POST", "/api/send", {"project": "demo", "topic": "9", "text": "続けて"})[0]

    assert status == 409 and [x["kind"] for x in records.read(board_root, "demo", "9")] == ["step"]


def test_approve_over_http_is_idempotent(base: int, app, board_root: Path):
    records.append(board_root, "demo", "5", {"kind": "pr_draft", "draft_id": "d1d1d1d1d1d1", "title": "t", "body": "b"})
    body = {"project": "demo", "topic": "5", "draft_id": "d1d1d1d1d1d1"}

    first = json.loads(request(base, "POST", "/api/approve", body)[2])
    second = json.loads(request(base, "POST", "/api/approve", body)[2])

    assert (first["already"], second["already"]) == (False, True)
    deliver_now(app)
    assert sent_to(app) == [("demo_hub", first_text(board_root))]


def first_text(root: Path) -> str:
    return next(e["text"] for e in records.read(root, "demo", "5") if e["kind"] == "sent" and e.get("to") == "hub")


def test_about_is_saved_and_bad_links_are_refused(base: int, board_root: Path):
    import about
    status, _, body = request(base, "POST", "/api/about", {"project": "demo", "text": "見本のアプリ",
                                                           "links": [{"name": "開発中", "url": "http://localhost:5390/"}]})
    bad, _, _ = request(base, "POST", "/api/about", {"project": "demo", "text": "x", "links": [{"url": "file:///etc"}]})

    assert status == 200 and json.loads(body)["ok"] is True
    assert about.read(board_root, "demo")["links"] == [{"name": "開発中", "url": "http://localhost:5390/"}]
    assert bad == 400

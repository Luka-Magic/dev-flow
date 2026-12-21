"""POST /api/answer: 確認に答える。答えは記録に残り、配達係が質問した本人のセッションへ 1 通届ける。"""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from samples import NOW
from test_server import deliver_now, pane_of, request, sent_to

import records

pytestmark = pytest.mark.integration


def _ask(root: Path, topic: str, ask_id: str, sid: str, options=("はい", "まだ")) -> None:
    records.append(root, "demo", topic, {"kind": "ask", "ask_id": ask_id, "text": "PR を作ってマージしてよいか",
                                         "options": list(options), "recommend": 1, "session_id": sid,
                                         "cwd": "/work/demo"})


def test_answer_is_recorded_and_delivered_to_the_asker(base, app, board_root: Path):
    _ask(board_root, "5", "a1b2c3d4", "sid-demo_hub")  # hub が子の題材について聞いた

    status, _, body = request(base, "POST", "/api/answer",
                              {"project": "demo", "topic": "5", "ask_id": "a1b2c3d4", "choice": 1, "text": "CI を見てから"})

    assert status == 200 and json.loads(body)["already"] is False
    deliver_now(app)
    assert app.tmux.sent == [(pane_of(app, "demo_hub"), "board: 確認 a1b2c3d4 への回答: はい(CI を見てから)。質問: PR を作ってマージしてよいか")]
    answer = [x for x in records.read(board_root, "demo", "5") if x["kind"] == "answer"]
    assert [(a["ask_id"], a["answer"]) for a in answer] == [("a1b2c3d4", "はい(CI を見てから)")]


def test_answering_twice_counts_once(base, app, board_root: Path):
    _ask(board_root, "5", "a1b2c3d4", "sid-demo-5")
    body = {"project": "demo", "topic": "5", "ask_id": "a1b2c3d4", "text": "はい"}

    first = json.loads(request(base, "POST", "/api/answer", body)[2])
    second = json.loads(request(base, "POST", "/api/answer", {**body, "text": "いいえ"})[2])
    deliver_now(app)
    deliver_now(app)

    assert (first["already"], second["already"]) == (False, True)
    assert len(app.tmux.sent) == 1 and app.tmux.sent[0][0] == pane_of(app, "demo-5")
    assert [x["answer"] for x in records.read(board_root, "demo", "5") if x["kind"] == "answer"] == ["はい"]


@pytest.mark.parametrize("body", [
    {"project": "demo", "topic": "5", "ask_id": "a1b2c3d4"},                       # 答えが空
    {"project": "demo", "topic": "5", "ask_id": "a1b2c3d4", "choice": 3},           # 選択肢に無い
    {"project": "demo", "topic": "5", "ask_id": "../x", "text": "はい"},
    {"project": "demo", "topic": "5", "ask_id": "zzzzzzzz", "text": "はい"},        # その確認が無い
])
def test_bad_answers_are_refused(base, app, board_root: Path, body):
    _ask(board_root, "5", "a1b2c3d4", "sid-demo-5")

    status = request(base, "POST", "/api/answer", body)[0]
    deliver_now(app)

    assert status == 400
    assert app.courier.sent == []


def test_approval_waits_for_the_hub_while_it_is_absent(base, app, board_root: Path):
    records.append(board_root, "demo", "5", {"kind": "pr_draft", "draft_id": "d1d1d1d1d1d1", "title": "t", "body": "b"})
    hub = [s for s in app.collector.data["sessions"] if s["name"] == "demo_hub"]
    app.collector.data["sessions"] = [s for s in app.collector.data["sessions"] if s["name"] != "demo_hub"]

    status = request(base, "POST", "/api/approve",
                     {"project": "demo", "topic": "5", "draft_id": "d1d1d1d1d1d1", "merge": True})[0]
    deliver_now(app)
    board = json.loads(request(base, "GET", "/api/board")[2])
    app.collector.data["sessions"] += hub
    deliver_now(app)

    assert status == 200
    row = next(r for r in board["tabs"][0]["rows"] if r["topic"] == "5")
    assert [o["label"] for o in row["outbox"]] == ["承認: 宛先のセッションがいない。動いたら届ける"]
    assert [to for to, _ in sent_to(app)] == ["demo_hub"]  # hub が動いたら届く


def test_answer_is_not_sent_to_another_session_in_the_same_folder(base, app, board_root: Path):
    _ask(board_root, "5", "a1b2c3d4", "sid-gone")  # 質問した本人はもういない(同じ本体のフォルダに hub がいる)

    request(base, "POST", "/api/answer", {"project": "demo", "topic": "5", "ask_id": "a1b2c3d4", "text": "はい"})
    deliver_now(app)

    assert app.courier.sent == []
    assert not [x for x in records.read(board_root, "demo", "5") if x["kind"] == "sent"]


def test_an_undelivered_answer_is_retried_without_answering_again(base, app, board_root: Path):
    from fakes import FakeCourier

    _ask(board_root, "5", "a1b2c3d4", "sid-demo-5")
    app.courier, app.tmux = FakeCourier(ok=False), None
    request(base, "POST", "/api/answer", {"project": "demo", "topic": "5", "ask_id": "a1b2c3d4", "text": "はい"})
    deliver_now(app)
    app.courier = FakeCourier(ok=True)
    app.collector.data["now"] = NOW + 40

    deliver_now(app)

    assert app.courier.sent[0][1].startswith("board: 確認 a1b2c3d4 への回答: はい")


def test_replying_to_stuck_reaches_the_child(base, app, board_root: Path):
    import confirms

    entry = records.append(board_root, "demo", "5", {"kind": "stuck", "text": "DB に入れない"})
    sid = confirms.stuck_id(entry)

    status = request(base, "POST", "/api/answer", {"project": "demo", "topic": "5", "ask_id": sid,
                                                   "text": "docker を起こして"})[0]
    deliver_now(app)

    assert status == 200
    assert app.tmux.sent == [(pane_of(app, "demo-5"), "board: 詰まった「DB に入れない」への返事: docker を起こして")]


def test_setting_the_child_count_writes_records_and_tells_the_hub(base, app, board_root: Path):
    import slots

    app.collector.data["projects"] = {"demo": {"hub": "demo_hub", "path": "/work/demo",
                                               "wrapper": "/opt/bin/demo-parallel.sh"}}

    status, _, body = request(base, "POST", "/api/slots", {"project": "demo", "max": 4})
    deliver_now(app)

    assert status == 200 and json.loads(body) == {"ok": True, "max": 4}
    assert slots.read(board_root, "demo") == 4
    assert [x["kind"] for x in records.read(board_root, "demo", "_hub")][:1] == ["slots"]
    assert app.courier.sent == [("demo_hub", "board: demo の開発班の同時に動かす子の数が 4 になった。空きがあれば、次の issue を選んで"
                                             "子を始めて(選んだ理由は flow report で 1 行)。減った分は、いまの子が終わるのを待つ")]


@pytest.mark.parametrize("body", [{"project": "demo", "max": 7}, {"project": "demo", "max": -1},
                                  {"project": "demo", "max": "3"}, {"project": "demo", "max": True},
                                  {"project": "../x", "max": 3}])
def test_bad_child_counts_are_refused(base, app, board_root: Path, body):
    app.collector.data["projects"] = {"demo": {"hub": "demo_hub", "path": "/work/demo",
                                               "wrapper": "/opt/bin/demo-parallel.sh"}}

    status = request(base, "POST", "/api/slots", body)[0]
    deliver_now(app)

    assert status == 400 and not (board_root / "settings").exists() and app.courier.sent == []


def test_child_count_needs_a_parallel_setup(base, app, board_root: Path):
    status = request(base, "POST", "/api/slots", {"project": "demo", "max": 2})[0]

    assert status == 409 and not (board_root / "settings").exists()

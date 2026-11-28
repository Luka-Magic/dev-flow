"""POST /api/answer: 確認に答える。答えは記録に残り、質問した本人のセッションへ 1 通届く。"""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from test_server import app, base, request  # noqa: F401  (fixture を使う)

import records

pytestmark = pytest.mark.integration


def _ask(root: Path, topic: str, ask_id: str, sid: str, options=("はい", "まだ")) -> None:
    records.append(root, "demo", topic, {"kind": "ask", "ask_id": ask_id, "text": "PR を作ってマージしてよいか",
                                         "options": list(options), "recommend": 1, "session_id": sid,
                                         "cwd": "/work/demo"})


def test_answer_is_recorded_and_delivered_to_the_asker(base, app, board_root: Path):
    _ask(board_root, "5", "a1b2c3d4", "sid-demo_hub")  # 中心が子の題材について聞いた

    status, _, body = request(base, "POST", "/api/answer",
                              {"project": "demo", "topic": "5", "ask_id": "a1b2c3d4", "choice": 1, "text": "CI を見てから"})

    assert status == 200 and json.loads(body)["notified"]["delivered"] is True
    assert app.courier.sent == [("demo_hub", "board: 確認 a1b2c3d4 への回答: はい(CI を見てから)。質問: PR を作ってマージしてよいか")]
    answer = [x for x in records.read(board_root, "demo", "5") if x["kind"] == "answer"]
    assert [(a["ask_id"], a["answer"]) for a in answer] == [("a1b2c3d4", "はい(CI を見てから)")]


def test_answering_twice_counts_once(base, app, board_root: Path):
    _ask(board_root, "5", "a1b2c3d4", "sid-demo-5")
    body = {"project": "demo", "topic": "5", "ask_id": "a1b2c3d4", "text": "はい"}

    first = json.loads(request(base, "POST", "/api/answer", body)[2])
    second = json.loads(request(base, "POST", "/api/answer", {**body, "text": "いいえ"})[2])

    assert (first["already"], second["already"]) == (False, True)
    assert len(app.courier.sent) == 1 and app.courier.sent[0][0] == "demo-5"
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

    assert status == 400
    assert app.courier.sent == []


def test_approval_is_refused_while_the_hub_is_absent(base, app, board_root: Path):
    records.append(board_root, "demo", "5", {"kind": "pr_draft", "draft_id": "d1d1d1d1d1d1", "title": "t", "body": "b"})
    app.collector.data["sessions"] = [s for s in app.collector.data["sessions"] if s["name"] != "demo_hub"]

    status, _, body = request(base, "POST", "/api/approve",
                              {"project": "demo", "topic": "5", "draft_id": "d1d1d1d1d1d1", "merge": True})

    assert status == 409 and "中心" in json.loads(body)["error"]
    assert not [x for x in records.read(board_root, "demo", "5") if x["kind"] == "approve"]


def test_answer_is_not_sent_to_another_session_in_the_same_folder(base, app, board_root: Path):
    _ask(board_root, "5", "a1b2c3d4", "sid-gone")  # 質問した本人はもういない(同じ本体のフォルダに中心がいる)

    doc = json.loads(request(base, "POST", "/api/answer",
                             {"project": "demo", "topic": "5", "ask_id": "a1b2c3d4", "text": "はい"})[2])

    assert doc["notified"]["delivered"] is False and "flow answers" in doc["notified"]["error"]
    assert app.courier.sent == []


def test_resending_an_answered_question_does_not_need_the_answer_again(base, app, board_root: Path):
    from fakes import FakeCourier

    _ask(board_root, "5", "a1b2c3d4", "sid-demo-5")
    app.courier = FakeCourier(ok=False)
    app.tmux = None
    request(base, "POST", "/api/answer", {"project": "demo", "topic": "5", "ask_id": "a1b2c3d4", "text": "はい"})
    app.courier = FakeCourier(ok=True)

    status, _, body = request(base, "POST", "/api/answer", {"project": "demo", "topic": "5", "ask_id": "a1b2c3d4"})

    assert status == 200 and json.loads(body)["notified"]["delivered"] is True
    assert app.courier.sent[0][1].startswith("board: 確認 a1b2c3d4 への回答: はい")


def test_setting_the_child_count_writes_records_and_tells_the_hub(base, app, board_root: Path):
    import slots

    app.collector.data["projects"] = {"demo": {"hub": "demo_hub", "path": "/work/demo",
                                               "wrapper": "/opt/bin/demo-parallel.sh"}}

    status, _, body = request(base, "POST", "/api/slots", {"project": "demo", "max": 4})

    assert status == 200 and json.loads(body)["notified"]["delivered"] is True
    assert slots.read(board_root, "demo") == 4
    assert [x["kind"] for x in records.read(board_root, "demo", "_hub")][:1] == ["slots"]
    assert app.courier.sent == [("demo_hub", "board: demo の同時に動かす子の数が 4 になった。空きがあれば、次の issue を選んで"
                                             "子を始めて(選んだ理由は flow report で 1 行)。減った分は、いまの子が終わるのを待つ")]


@pytest.mark.parametrize("body", [{"project": "demo", "max": 7}, {"project": "demo", "max": -1},
                                  {"project": "demo", "max": "3"}, {"project": "demo", "max": True},
                                  {"project": "../x", "max": 3}])
def test_bad_child_counts_are_refused(base, app, board_root: Path, body):
    app.collector.data["projects"] = {"demo": {"hub": "demo_hub", "path": "/work/demo",
                                               "wrapper": "/opt/bin/demo-parallel.sh"}}

    status = request(base, "POST", "/api/slots", body)[0]

    assert status == 400 and not (board_root / "settings").exists() and app.courier.sent == []


def test_child_count_needs_a_parallel_setup(base, app, board_root: Path):
    status = request(base, "POST", "/api/slots", {"project": "demo", "max": 2})[0]

    assert status == 409 and not (board_root / "settings").exists()

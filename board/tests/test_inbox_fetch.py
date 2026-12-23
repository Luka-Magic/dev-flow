"""#53 R3: inbox.fetch(手元の偽のサーバーから付箋を読む)。"""
from __future__ import annotations

import socket
import threading
import time

import pytest
from samples import closed_port
from test_inbox_fakes import A, B9, FakeTaskboard

import inbox

pytestmark = pytest.mark.integration


@pytest.fixture
def taskboard():
    with FakeTaskboard() as server:
        yield server


def test_r3_1_reads_the_cards(taskboard: FakeTaskboard):
    taskboard.reply(200, {"ok": True, "cards": [A, B9]})

    assert inbox.fetch(taskboard.url, "pa") == [A, B9]


def test_r3_2_asks_for_the_project(taskboard: FakeTaskboard):
    taskboard.reply(200, {"ok": True, "cards": [A, B9]})

    inbox.fetch(taskboard.url, "pa")

    assert taskboard.hits == [("/api/taskboard", "pa")]


def test_r3_3_a_trailing_slash_is_dropped(taskboard: FakeTaskboard):
    inbox.fetch(taskboard.url + "/", "pa")

    assert taskboard.hits == [("/api/taskboard", "pa")]


def test_r3_4_an_empty_inbox_is_an_empty_list(taskboard: FakeTaskboard):
    taskboard.reply(200, {"ok": True, "cards": []})

    assert inbox.fetch(taskboard.url, "pa") == []


def test_r3_5_a_500_is_unreadable(taskboard: FakeTaskboard):
    taskboard.reply(500, {"ok": False, "error": "store_broken"})

    assert inbox.fetch(taskboard.url, "pa") is None


def test_r3_6_not_json_is_unreadable(taskboard: FakeTaskboard):
    taskboard.reply(200, "hello")

    assert inbox.fetch(taskboard.url, "pa") is None


def test_r3_7_ok_must_be_true(taskboard: FakeTaskboard):
    taskboard.reply(200, {"ok": False, "cards": []})

    assert inbox.fetch(taskboard.url, "pa") is None


def test_r3_8_cards_must_be_a_list(taskboard: FakeTaskboard):
    taskboard.reply(200, {"ok": True, "cards": {}})

    assert inbox.fetch(taskboard.url, "pa") is None


def test_r3_9_nothing_is_listening():
    assert inbox.fetch(f"http://127.0.0.1:{closed_port()}", "pa") is None


def test_r3_10_gives_up_after_two_seconds(taskboard: FakeTaskboard):
    taskboard.delay = 3.0
    started = time.monotonic()

    assert inbox.fetch(taskboard.url, "pa") is None
    assert time.monotonic() - started < 3.0


def test_a_proxy_from_the_environment_is_not_used(taskboard: FakeTaskboard, monkeypatch: pytest.MonkeyPatch):
    for name in ("no_proxy", "NO_PROXY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("http_proxy", f"http://127.0.0.1:{closed_port()}")
    taskboard.reply(200, {"ok": True, "cards": [A]})

    assert inbox.fetch(taskboard.url, "pa") == [A]


def test_a_redirect_is_not_followed(taskboard: FakeTaskboard):
    with FakeTaskboard() as other:
        other.reply(200, {"ok": True, "cards": [A]})
        taskboard.reply(302, "")
        taskboard.location = f"{other.url}/api/taskboard?project=pa"

        assert inbox.fetch(taskboard.url, "pa") is None
        assert other.hits == []


def test_a_broken_http_reply_is_unreadable():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)

        def answer():
            conn, _ = listener.accept()
            with conn:
                conn.recv(4096)
                conn.sendall(b"garbage\r\n\r\n")

        threading.Thread(target=answer, daemon=True).start()

        assert inbox.fetch(f"http://127.0.0.1:{listener.getsockname()[1]}", "pa") is None


def test_a_status_other_than_200_is_unreadable(taskboard: FakeTaskboard):
    taskboard.reply(203, {"ok": True, "cards": [A]})

    assert inbox.fetch(taskboard.url, "pa") is None


def test_a_reply_that_trickles_in_is_given_up():
    stop = threading.Event()
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)

        def answer():
            conn, _ = listener.accept()
            with conn:
                conn.recv(4096)
                try:
                    conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 25\r\n\r\n")
                    while not stop.wait(0.2):
                        conn.sendall(b" ")
                except OSError:  # 相手が待ち切って閉じた
                    pass

        threading.Thread(target=answer, daemon=True).start()
        started = time.monotonic()
        try:
            assert inbox.fetch(f"http://127.0.0.1:{listener.getsockname()[1]}", "pa") is None
        finally:
            stop.set()

    assert inbox.TIMEOUT == 2.0 and time.monotonic() - started < 3.0


def test_a_huge_reply_is_unreadable(taskboard: FakeTaskboard, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(inbox, "MAX_BYTES", 100, raising=False)
    taskboard.reply(200, {"ok": True, "cards": [{"id": "A", "body": "x" * 200}]})

    assert inbox.fetch(taskboard.url, "pa") is None

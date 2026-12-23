"""#57 R7: 同時に来た読み取りは、届いたあとに始まった 1 回の組み立てを分け合う。"""
from __future__ import annotations

import json
import threading
import time

import pytest

from board_size_samples import data, old_lines, row_of, serve, tokyo
from test_server import FakeCollector, request

pytestmark = pytest.mark.integration

WAIT = 4  # 秒。これを超えたら固まったとみなす(request の時間切れより短くする)


class GateCollector(FakeCollector):
    """呼ばれた回数を数え、n 回目の材料の #7 のいちばん新しい記録に「印 n」を入れる。
    hold なら 1 回目は release まで返らない。fail_on の回は例外を出す。"""

    def __init__(self, hold: bool = True, fail_on: tuple[int, ...] = ()):
        super().__init__(data())
        self.hold, self.fail_on, self.calls = hold, fail_on, 0
        self.lock, self.entered, self.release = threading.Lock(), threading.Event(), threading.Event()

    def inputs(self) -> dict:
        with self.lock:
            self.calls += 1
            n = self.calls
        if n == 1 and self.hold:
            self.entered.set()
            assert self.release.wait(WAIT), "止めが外されない"
        if n in self.fail_on:
            raise ValueError("材料を集められない")
        lines = old_lines()
        return {**self.data, "records": {("pa", "7"): [*lines[:-1], {**lines[-1], "text": f"印 {n}"}]}}


class Read:
    """別のスレッドで送る 1 回の読み取り。"""

    def __init__(self, port: int, path: str = "/api/board"):
        self.status, self.body = None, b""
        self.thread = threading.Thread(target=self._run, args=(port, path), daemon=True)
        self.thread.start()

    def _run(self, port: int, path: str) -> None:
        self.status, _, self.body = request(port, "GET", path)

    def done(self) -> "Read":
        self.thread.join(WAIT + 2)
        assert not self.thread.is_alive(), "返事が来ない"
        return self

    def mark(self) -> str:
        assert self.status == 200, self.body
        return row_of(json.loads(self.body))["history"][0]["text"]


def arrived(app, count: int) -> None:
    """count 本の読み取りがサーバーに届いて、組み立てを待っているのを確かめる。"""
    deadline = time.monotonic() + WAIT
    while app.shared_board.waiting != count:
        assert time.monotonic() < deadline, f"待ち手が {app.shared_board.waiting} 本のまま(期待 {count})"
        time.sleep(0.01)


def overlapped(serve, collector: GateCollector, *paths: str, port: int | None = None) -> list[Read]:
    """1 回目の組み立てを止めている間に paths を送り、止めを外す。返すのは [A, ...paths の順]。"""
    port = serve(collector) if port is None else port
    first = Read(port)
    assert collector.entered.wait(WAIT)
    later = [Read(port, p) for p in paths]
    arrived(serve.apps[-1], 1 + len(paths))
    collector.release.set()
    return [r.done() for r in (first, *later)]


def test_r7_1_reads_during_a_build_share_the_next_one(serve):
    collector = GateCollector()

    reads = overlapped(serve, collector, "/api/board", "/api/board", "/api/board")

    assert collector.calls == 2
    assert [r.mark() for r in reads] == ["印 1", "印 2", "印 2", "印 2"]


def test_r7_2_read_during_a_build_does_not_get_the_older_one(serve):
    reads = overlapped(serve, GateCollector(), "/api/board")

    assert reads[1].mark() != "印 1"
    assert reads[1].mark() == "印 2"


def test_r7_3_reads_one_after_another_build_each_time(serve):
    collector = GateCollector(hold=False)
    port = serve(collector)

    marks = [Read(port).done().mark() for _ in range(3)]

    assert collector.calls == 3
    assert marks == ["印 1", "印 2", "印 3"]


def test_r7_4_nothing_is_built_while_nobody_reads(serve):
    collector = GateCollector(hold=False)
    serve(collector)

    time.sleep(1)

    assert collector.calls == 0


def test_r7_5_every_waiter_of_a_failed_build_gets_500(serve):
    collector = GateCollector(fail_on=(2,))

    z, a, b = overlapped(serve, collector, "/api/board", "/api/board")

    assert (z.status, a.status, b.status) == (200, 500, 500)
    assert collector.calls == 2


def test_r7_6_a_failure_is_not_carried_over(serve):
    collector = GateCollector(fail_on=(2,))
    port = serve(collector)
    overlapped(serve, collector, "/api/board", "/api/board", port=port)

    later = Read(port).done()

    assert later.mark() == "印 3"
    assert collector.calls == 3


def test_r7_7_history_shares_the_build(serve):
    collector = GateCollector()

    _, b, h = overlapped(serve, collector, "/api/board", "/api/history?project=pa&topic=7")

    assert collector.calls == 2
    assert b.mark() == "印 2"
    assert h.status == 200, h.body
    history = json.loads(h.body)["history"]
    assert len(history) == 4
    assert history[0]["text"] == "印 2"

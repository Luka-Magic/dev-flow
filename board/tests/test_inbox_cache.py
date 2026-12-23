"""#53 R4: 付箋は 60 秒覚えて裏で読み直す。材料を作る側は読み終わりを待たない。"""
from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable
from pathlib import Path

import pytest
from samples import closed_port
from test_inbox_fakes import A, B9, FakeTaskboard

import collect
import inbox

pytestmark = pytest.mark.integration


@pytest.fixture
def taskboard():
    with FakeTaskboard() as server:
        server.reply(200, {"ok": True, "cards": [A, B9]})
        yield server


def configure(root: Path, project: str, doc: dict) -> None:
    path = root / "settings" / f"{project}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc), encoding="utf-8")


def make_collector(tmp_path: Path, root: Path, *names: str) -> collect.Collector:
    """実物の ~/.claude・~/.agent・tmux・gh を読まない集め役。"""
    collector = collect.Collector(root, f"http://127.0.0.1:{closed_port()}", sessions_dir=tmp_path / "sessions",
                                  diagrams_dir=tmp_path / "diagrams", transcripts_dir=tmp_path / "talk")
    projects = {name: {"hub": f"{name}-hub", "github": False} for name in names}
    collector.projects = lambda: (projects, {})
    return collector


def wait_until(done: Callable[[], bool], timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while not done():
        assert time.monotonic() < deadline, "裏の読みが終わらない"
        time.sleep(0.01)


def test_r4_1_a_slow_taskboard_is_not_waited_for(tmp_path: Path, board_root: Path, taskboard: FakeTaskboard):
    taskboard.delay = 1.5
    configure(board_root, "pa", {"taskboard_url": taskboard.url})
    collector = make_collector(tmp_path, board_root, "pa")
    started = time.monotonic()

    data = collector.inputs()

    assert time.monotonic() - started < 1.0
    assert data["inbox"] == {"pa": {"url": taskboard.url, "minutes": 60, "cards": None}}


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def cards_of(collector: collect.Collector, project: str = "pa") -> list | None:
    return collector.inputs()["inbox"][project]["cards"]


def clocked(tmp_path: Path, root: Path, taskboard: FakeTaskboard) -> tuple[collect.Collector, Clock]:
    """1 回目が読み終わった集め役(時刻は clock で進める)。"""
    configure(root, "pa", {"taskboard_url": taskboard.url})
    collector, clock = make_collector(tmp_path, root, "pa"), Clock()
    collector.inbox_cache = inbox.Cache(clock=clock)
    cards_of(collector)
    wait_until(lambda: cards_of(collector) is not None)
    return collector, clock


def settle(collector: collect.Collector) -> None:
    """裏の読みが全部終わるのを待つ。"""
    wait_until(lambda: not collector.inbox_cache.busy())


def test_r4_2_not_reread_within_sixty_seconds(tmp_path: Path, board_root: Path, taskboard: FakeTaskboard):
    collector, clock = clocked(tmp_path, board_root, taskboard)
    settle(collector)
    taskboard.hits.clear()

    for seconds in (15, 15):
        clock.now += seconds
        assert cards_of(collector) == [A, B9]
        settle(collector)

    assert taskboard.hits == []


def test_r4_3_reread_when_old(tmp_path: Path, board_root: Path, taskboard: FakeTaskboard):
    collector, clock = clocked(tmp_path, board_root, taskboard)
    settle(collector)

    clock.now += 61
    cards_of(collector)
    settle(collector)

    assert len(taskboard.hits) == 2


def test_r4_4_the_old_value_is_not_used_once_unreadable(tmp_path: Path, board_root: Path, taskboard: FakeTaskboard):
    collector, clock = clocked(tmp_path, board_root, taskboard)
    settle(collector)
    taskboard.reply(500, {"ok": False, "error": "store_broken"})

    clock.now += 61
    cards_of(collector)
    settle(collector)

    assert cards_of(collector) is None


def test_r4_5_projects_without_a_url_are_left_out(tmp_path: Path, board_root: Path, taskboard: FakeTaskboard):
    configure(board_root, "pa", {"taskboard_url": taskboard.url})
    configure(board_root, "pb", {"max_children_dev": 5})
    collector = make_collector(tmp_path, board_root, "pa", "pb")

    data = collector.inputs()
    settle(collector)

    assert "pb" not in data["inbox"]
    assert [project for _, project in taskboard.hits] == ["pa"]


def test_a_crashed_read_is_remembered_as_unreadable_and_retried():
    calls: list[str] = []

    def fetch(url: str, project: str) -> list | None:
        calls.append(project)
        raise RuntimeError("boom")

    clock = Clock()
    cache = inbox.Cache(fetch=fetch, clock=clock)
    cache.get("u", "pa")
    wait_until(lambda: not cache.busy(), timeout=1.0)
    clock.now += 61

    assert cache.get("u", "pa") is None
    wait_until(lambda: len(calls) == 2, timeout=1.0)


class SlowRead:
    """1 回目はすぐ返り、2 回目からは release されるまで終わらない読み。"""

    def __init__(self):
        self.calls, self.release = 0, threading.Event()

    def __call__(self, url: str, project: str) -> list | None:
        self.calls += 1
        if self.calls > 1:
            self.release.wait(5)
        return [A]


@pytest.fixture
def slow():
    read = SlowRead()
    clock = Clock()
    cache = inbox.Cache(fetch=read, clock=clock)
    cache.get("u", "pa")
    wait_until(lambda: not cache.busy())
    yield cache, read, clock
    read.release.set()


def test_an_old_value_is_reread_behind_by_one_thread_without_waiting(slow):
    cache, read, clock = slow
    clock.now += 61
    started = time.monotonic()

    got = [cache.get("u", "pa") for _ in range(3)]

    assert time.monotonic() - started < 1.0 and got == [[A]] * 3
    wait_until(lambda: read.calls == 2)
    assert cache.busy() and read.calls == 2


@pytest.mark.parametrize("seconds, calls", [(59, 1), (61, 2), (-3600, 2)])  # 時計が戻ったときも読み直す
def test_the_value_is_kept_for_sixty_seconds(slow, seconds: int, calls: int):
    cache, read, clock = slow
    read.release.set()
    clock.now += seconds

    cache.get("u", "pa")

    wait_until(lambda: not cache.busy())
    assert read.calls == calls


@pytest.mark.parametrize("seconds, expected", [(600, [A]), (601, None)])
def test_a_value_older_than_ten_minutes_is_not_used(slow, seconds: int, expected: list | None):
    cache, _, clock = slow
    clock.now += seconds

    assert cache.get("u", "pa") == expected

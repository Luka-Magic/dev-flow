"""#57: 組み立てを分け合う部品(shared_build.SharedBuild)の、入口からは起こせない終わり方。"""
from __future__ import annotations

import gc
import threading
import time
import weakref


from shared_build import BuildFailed, SharedBuild

WAIT = 4


class Stop(BaseException):
    """Exception でない終わり方(SystemExit などの代わり)。"""


def test_waiters_are_released_when_the_builder_ends_with_a_base_exception():
    entered, release, caught = threading.Event(), threading.Event(), []
    calls = []

    def build():
        calls.append(1)
        if len(calls) == 1:
            entered.set()
            assert release.wait(WAIT)
            return "first"
        raise Stop()

    shared = SharedBuild(build)

    def read():
        try:
            caught.append(shared.get())
        except BaseException as exc:
            caught.append(type(exc))

    threads = [threading.Thread(target=read, daemon=True) for _ in range(3)]
    threads[0].start()
    assert entered.wait(WAIT)
    for t in threads[1:]:
        t.start()
    deadline = time.monotonic() + WAIT
    while shared.waiting != 3:
        assert time.monotonic() < deadline
        time.sleep(0.01)
    release.set()
    for t in threads:
        t.join(WAIT)

    assert not any(t.is_alive() for t in threads)
    assert sorted(map(str, caught)) == sorted(map(str, ["first", Stop, BuildFailed]))


def test_a_result_is_not_kept_after_it_is_handed_over():
    class Result:
        pass

    shared = SharedBuild(Result)
    ref = weakref.ref(shared.get())
    gc.collect()

    assert ref() is None

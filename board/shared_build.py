"""同時に来た読み取りで、組み立てを分け合う部品。

get() は、呼ばれたあとに始まった組み立ての結果を返す。組み立ては同時に 1 つだけで、途中に呼んだ人は
全員が次の 1 回を分け合う。待っている人の 1 人が組み立て役になる(常駐のスレッドは持たない)。
結果は、その回を待っていた人に渡したら持ち続けない(キャッシュしない)。
"""
from __future__ import annotations

import threading
from collections.abc import Callable
from typing import Any


class BuildFailed(RuntimeError):
    """組み立てが失敗した。その回を待っていた人の全員に上がる。"""


class _Round:
    """組み立ての 1 回分。"""

    def __init__(self) -> None:
        self.done = False
        self.result: Any = None
        self.error: BaseException | None = None


class SharedBuild:
    def __init__(self, build: Callable[[], Any]):
        self._build = build
        self._cond = threading.Condition()
        self._next: _Round | None = None  # まだ始まっていない回(いま来た人が乗る)
        self._running = False
        self._waiting = 0

    @property
    def waiting(self) -> int:
        """get() の中で結果を待っている(組み立て役を含む)人の数。"""
        with self._cond:
            return self._waiting

    def get(self) -> Any:
        with self._cond:
            if self._next is None:
                self._next = _Round()
            mine = self._next
            self._waiting += 1
        try:
            if self._take_lead(mine):
                self._run(mine)
        finally:
            with self._cond:
                self._waiting -= 1
        if mine.error is not None:
            raise BuildFailed(f"{type(mine.error).__name__}: {mine.error}") from mine.error
        return mine.result

    def _take_lead(self, mine: _Round) -> bool:
        """mine が終わるか、自分が組み立て役になるまで待つ。組み立て役なら True。"""
        with self._cond:
            while not mine.done and self._running:
                self._cond.wait()
            if mine.done:
                return False
            self._next, self._running = None, True
            return True

    def _run(self, mine: _Round) -> None:
        try:
            mine.result = self._build()
        except BaseException as exc:  # どんな終わり方でも、待っている人を残さない
            mine.error = exc
            if not isinstance(exc, Exception):
                raise
        finally:
            with self._cond:
                mine.done, self._running = True, False
                self._cond.notify_all()

"""compact の合図(行の compact): 子が会話を縮めている間は running、縮め終わったら done。

running … tmux の窓に「Compacting conversation」が出ている間。at は board がそれを初めて見た時刻
done    … 会話記録の最後の compact_boundary(activity.py が読む)。at はその記録の時刻
縮め終わった記録が、走り始めを見た時刻より新しければ done。最後の 1 回だけを出す。
"""
from __future__ import annotations

import re
import threading
from datetime import datetime, timezone

COMPACT_RE = re.compile(r"Compacting conversation", re.IGNORECASE)


def iso(at: float) -> str:
    return datetime.fromtimestamp(at, timezone.utc).isoformat()


def compacting(pane: str | None) -> bool:
    """窓に、会話を縮めている途中の表示が出ている。"""
    return bool(pane) and bool(COMPACT_RE.search(pane))


def _epoch(value: str) -> float | None:
    try:
        return datetime.fromisoformat(value).timestamp()
    except (TypeError, ValueError):
        return None


class Tracker:
    """セッションごとに、縮めている表示を初めて見た時刻を覚える(表示が消えたら忘れる)。"""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._since: dict[str, float] = {}

    def signal(self, sid: str, pane: str | None, done: dict | None, now: float) -> dict | None:
        with self._lock:
            if compacting(pane):
                since = self._since.setdefault(sid, now)
            else:
                self._since.pop(sid, None)
                since = None
        done_at = _epoch(done["at"]) if isinstance(done, dict) and isinstance(done.get("at"), str) else None
        if since is not None and (done_at is None or done_at < since):
            return {"state": "running", "at": iso(since)}
        return {"state": "done", "at": iso(done_at)} if done_at is not None else None

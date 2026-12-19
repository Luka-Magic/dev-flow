"""セッションの発言を読む(読むだけ): ~/.claude/projects/<作業フォルダを変換した名前>/<セッション ID>.jsonl。

読むのはアシスタントの文(text)だけ。道具の中身・考えた途中・サブエージェントは読まない。
大きなファイルは末尾だけを読む。置き場所は BOARD_TRANSCRIPTS_DIR か設定の transcripts_dir で変えられる(見本とテストは偽物)。
"""
from __future__ import annotations

import json
import os
import re
import threading
from collections import OrderedDict
from datetime import datetime
from pathlib import Path

DEFAULT_DIR = Path.home() / ".claude" / "projects"
TAIL_BYTES = 256 * 1024
KEEP = 5             # 1 つのセッションから読む発言の数(新しい順に)
MAX_TEXT = 8000      # 1 つの発言の長さの上限
SID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,80}")


def folder_name(cwd: str) -> str:
    """Claude Code が作業フォルダから決める置き場所の名前(英数字以外は - に)。"""
    return re.sub(r"[^A-Za-z0-9]", "-", cwd)


def path_for(base: Path, cwd: str, session_id: str) -> Path | None:
    if not isinstance(session_id, str) or not SID_RE.fullmatch(session_id) or not isinstance(cwd, str) or not cwd:
        return None
    return base / folder_name(cwd) / f"{session_id}.jsonl"


def _tail_lines(path: Path, limit: int) -> list[str]:
    with path.open("rb") as f:
        size = f.seek(0, os.SEEK_END)
        start = max(0, size - limit)
        f.seek(start)
        data = f.read()
    # 改行(\n)だけで分ける(splitlines は U+2028 などでも分け、JSON の行を壊す)
    lines = [b.decode("utf-8", errors="replace") for b in data.split(b"\n")]
    return lines[1:] if start > 0 else lines  # 途中から読んだ最初の行は切れているので捨てる


def _epoch(value: object) -> float | None:
    try:
        return datetime.fromisoformat(str(value)).timestamp()
    except ValueError:
        return None


def parse(lines: list[str], keep: int = KEEP) -> list[dict]:
    """アシスタントの文を、発言(message.id)ごとにまとめる。古い順に、多くて keep 件。"""
    out: list[dict] = []
    for raw in lines:
        try:
            doc = json.loads(raw)
        except ValueError:
            continue
        if not isinstance(doc, dict) or doc.get("type") != "assistant" or doc.get("isSidechain"):
            continue
        msg = doc.get("message") if isinstance(doc.get("message"), dict) else {}
        blocks = msg.get("content") if isinstance(msg.get("content"), list) else []
        text = "\n\n".join(str(b.get("text", "")) for b in blocks
                           if isinstance(b, dict) and b.get("type") == "text" and str(b.get("text", "")).strip())
        if not text:
            continue
        mid, at = str(msg.get("id") or ""), _epoch(doc.get("timestamp"))
        if out and mid and out[-1]["id"] == mid:
            out[-1]["text"] = (out[-1]["text"] + "\n\n" + text)[:MAX_TEXT]
        else:
            out.append({"id": mid, "at": at, "text": text[:MAX_TEXT]})
    return [{"id": u["id"], "at": u["at"], "text": u["text"]} if u["id"] else {"at": u["at"], "text": u["text"]}
            for u in out[-keep:]]


def read(base: Path, cwd: str, session_id: str, keep: int = KEEP) -> list[dict]:
    path = path_for(base, cwd, session_id)
    if path is None:
        return []
    try:
        return parse(_tail_lines(path, TAIL_BYTES), keep)
    except OSError:
        return []


class Cache:
    """読んだ結果を、ファイルの大きさと更新時刻が変わるまで覚える(取り直しのたびに読み直さない)。
    覚えるのは新しく使った LIMIT 件まで(終わったセッションの分を溜め込まない)。"""

    LIMIT = 256

    def __init__(self, base: Path):
        self.base = base
        self._lock = threading.Lock()
        self._seen: OrderedDict[Path, tuple[tuple[int, int], tuple[dict, ...]]] = OrderedDict()

    def get(self, cwd: str, session_id: str) -> list[dict]:
        path = path_for(self.base, cwd, session_id)
        if path is None:
            return []
        try:
            st = path.stat()
        except OSError:
            return []
        stamp = (st.st_size, st.st_mtime_ns)
        with self._lock:
            hit = self._seen.get(path)
            if hit:
                self._seen.move_to_end(path)
        if hit and hit[0] == stamp:
            return [dict(u) for u in hit[1]]
        got = read(self.base, cwd, session_id)
        with self._lock:
            self._seen[path] = (stamp, tuple(got))
            while len(self._seen) > self.LIMIT:
                self._seen.popitem(last=False)
        return [dict(u) for u in got]

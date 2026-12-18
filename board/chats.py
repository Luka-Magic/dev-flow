"""質問票の各問のチャット(grill-visual の chat/<topic>.jsonl)のうち、返事の無いユーザーの質問(純粋関数と読み込み)。

grill-visual では、質問票を出したセッションが chat.py watch で見張っている間だけ返事が返る。
見張りが終わった・セッションが別の作業中・止まった、のときは質問が置き去りになる。
board の配達係がこれを見つけて、その行のセッション(いなければ hub)へ届ける。
"""
from __future__ import annotations

import json
import time
from pathlib import Path

WAIT = 120.0          # ユーザーの質問からこれだけ返事が無ければ届ける(見張りが生きていれば、その前に返事が付く)
RECENT = 86400.0      # これより古いチャットのファイルは読まない
TEXT_IN_MESSAGE = 300


def _epoch(at: object) -> float | None:
    try:
        return time.mktime(time.strptime(str(at)[:19], "%Y-%m-%dT%H:%M:%S"))
    except (ValueError, OverflowError):
        return None


def unanswered(messages: list[dict], now: float, wait: float = WAIT) -> list[dict]:
    """問いごとに、最後の発言がユーザーで、wait 秒以上たったもの。{"q", "id", "text", "at"}。"""
    last: dict[str, dict] = {}
    for m in messages:
        if isinstance(m, dict) and isinstance(m.get("q"), str) and m.get("from") in ("user", "ai"):
            last[m["q"]] = m
    out = []
    for q, m in last.items():
        at = _epoch(m.get("at"))
        if m["from"] == "user" and at is not None and now - at >= wait:
            out.append({"q": q, "id": m.get("id"), "text": str(m.get("text", "")), "at": at})
    return sorted(out, key=lambda x: x["at"])


def notice_text(topic: str, item: dict) -> str:
    return (f"board: 質問票 {topic} の {item['q']} に、返事の無いユーザーの質問がある: "
            f"「{item['text'][:TEXT_IN_MESSAGE]}」。"
            f"python3 ~/.claude/skills/grill-visual/chat.py reply {topic} {item['q']} \"返事\" で答えて")


def read_all(diagrams_dir: Path, now: float) -> dict[str, list[dict]]:
    """chat/<topic>.jsonl を読む(最近書かれたものだけ)。壊れた行は飛ばす。"""
    base = Path(diagrams_dir) / "chat"
    out: dict[str, list[dict]] = {}
    try:
        files = list(base.glob("*.jsonl"))
    except OSError:
        return out
    for f in files:
        try:
            if now - f.stat().st_mtime > RECENT:
                continue
            lines = f.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        msgs = []
        for line in lines:
            try:
                doc = json.loads(line)
            except ValueError:
                continue
            if isinstance(doc, dict):
                msgs.append(doc)
        out[f.stem] = msgs
    return out

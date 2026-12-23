"""許可待ちに外(pixel-agents)から答える部品(行の permit と POST /api/permit)。

窓の表示から、いま出ている確認の枠(本文・選択肢)を読み、1 回ごとの印 permit_id を付ける。
答えるときは、次の守りを通ったときだけ窓に番号を打つ。
  - 同じ permit_id には 1 回だけ(覚えるのは最後の SENT_KEEP 件・SENT_TTL 秒。起動し直すと忘れる)
  - 設定が変わる選択肢(「今後は聞かない」など)は窓でだけ選ぶ(persist)
  - 打つ直前に窓を読み直し、枠が変わっていたら打たない
"""
from __future__ import annotations

import hashlib
import re
import textwrap
import threading
from collections import OrderedDict

from sessions import NOTICE_RE, RUNNING_RE

MAX_TEXT = 2000
MAX_BLOCK_LINES = 60
MAX_TAIL = 12  # 枠の下に続いてよい行の数(入力欄と状態の行)。確認の枠は窓の下のほうに出る
MAX_OPTIONS = 9  # 1 けたの番号だけ(打つのは 1 文字)
SENT_KEEP = 500
SENT_TTL = 3600.0
OPTION_RE = re.compile(r"^\s*([❯>]\s*)?(\d)\.\s+(\S.*?)\s*$")
# 枠の上の境目になり得る行: 横線(と箱の角)だけでできた行。本文の中の線と見分けるため、窓でいちばん長いこの形の行と
# ほぼ同じ長さ(EDGE_SLACK 字まで短い)のものだけを境目とする。Claude Code の枠と入力欄の線は窓の幅いっぱいに引かれる
BORDER_RE = re.compile(r"^\s*[╭╰┌└]?[─━═]+[╮╯┐┘]?\s*$")
MIN_EDGE = 10
EDGE_SLACK = 1
RULE_ONLY_RE = re.compile(r"^(\s*)[─━═┄┅┈┉╌╍][─━═┄┅┈┉╌╍\s]*$")  # 横線の文字と空白だけの行(表の角や交点・半角の - は含めない)
SHORT_RULE = r"\1───"  # 字下げは残す
BOX_EDGE_RE = re.compile(r"^\s*[│┃]\s?|\s?[│┃]\s*$")
FOOTER_RE = re.compile(r"\besc to cancel\b", re.IGNORECASE)  # 確認の枠の最後の行(選択肢の下)
ENTER_RE = re.compile(r"\benter to confirm\b", re.IGNORECASE)
# 選んでも設定が残らない選択肢(これ以外はすべて persist: 窓でだけ選ぶ)。許すものを並べる側にする
SAFE_LABELS = frozenset({"yes", "no", "not now"})
SAFE_PREFIXES = ("no, and tell claude what to do differently",)
ID_RE = re.compile(r"[0-9a-f]{12}")


def _clean(line: str) -> str:
    return BOX_EDGE_RE.sub("", line).rstrip()


def _shorten_rules(text: str) -> str:
    """罫線だけの行を、1 行ごとに短い線にする(スマホの札で折り返して、選択肢を押し出さないように)。"""
    return "\n".join(RULE_ONLY_RE.sub(SHORT_RULE, line) for line in text.split("\n"))


def _safe(label: str) -> bool:
    norm = " ".join(label.replace("\u2019", "'").lower().split())
    return norm in SAFE_LABELS or norm.startswith(SAFE_PREFIXES)


def _footer(lines: list[str]) -> int | None:
    """窓の下のほうにある、確認の枠の最後の行(esc to cancel)の番号。"""
    last = len(lines) - 1
    while last >= 0 and not lines[last].strip():
        last -= 1
    for i in range(last, max(-1, last - MAX_TAIL - 1), -1):
        if FOOTER_RE.search(lines[i]):
            return i
    return None


def _edges(lines: list[str]) -> frozenset[int]:
    """窓の幅いっぱいの横線の行の番号(枠の境目)。"""
    borders = [i for i, line in enumerate(lines) if BORDER_RE.match(line) and len(line.rstrip()) >= MIN_EDGE]
    if not borders:
        return frozenset()
    width = max(len(lines[i].rstrip()) for i in borders)
    return frozenset(i for i in borders if len(lines[i].rstrip()) >= width - EDGE_SLACK)


def _options(lines: list[str], footer: int, edges: frozenset[int]) -> tuple[int, list[str]] | None:
    """フッターのすぐ上(空行だけをはさむ)の選択肢の並び。(最初の行の番号, 選択肢の文)。
    番号が 1 から続き、カーソル(❯)がちょうど 1 つあるときだけ。折り返した続きの行は前の選択肢に足す。"""
    end = footer - 1
    while end >= 0 and not lines[end].strip():
        end -= 1
    top = end
    while top > 0 and lines[top - 1].strip() and top - 1 not in edges:
        top -= 1
    for first in range(end, top - 1, -1):
        m = OPTION_RE.match(lines[first])
        if not (m and m.group(2) == "1"):
            continue
        labels, cursors = [], 0
        for line in lines[first:end + 1]:
            m = OPTION_RE.match(line)
            if m and int(m.group(2)) == len(labels) + 1:
                labels.append(m.group(3))
                cursors += bool(m.group(1))
            elif m or not labels:
                break
            else:
                labels[-1] = f"{labels[-1]} {line.strip()}"
        else:
            if 2 <= len(labels) <= MAX_OPTIONS and cursors == 1:
                return first, labels
    return None


def read(pane: str | None) -> dict | None:
    """窓に出ている確認の枠 {kind, text, options, persist, enter}。確認が出ていなければ None。
    枠と認めるのは: 窓の下のほうに esc to cancel の行があり、そのすぐ上に、カーソルの付いた 1. 2. … の並びがあるとき。"""
    if not pane or RUNNING_RE.search(pane):
        return None
    lines = [_clean(x) for x in pane.splitlines()]
    footer = _footer(lines)
    edges = _edges(lines)
    found = _options(lines, footer, edges) if footer is not None else None
    if found is None:
        return None
    first, options = found
    top = first
    while top > 0 and first - top < MAX_BLOCK_LINES and top - 1 not in edges:
        top -= 1
    cut_top = top > 0 and top - 1 not in edges  # 境目に当たらずに行の数の上限で止まった: 上が欠けているかもしれない
    block = lines[top:footer + 1]
    while block and not block[0].strip():
        block.pop(0)
    raw = textwrap.dedent("\n".join(block))
    text = _shorten_rules(raw)
    return {
        "kind": "notice" if NOTICE_RE.search(raw) else "permission",
        "text": text if len(text) <= MAX_TEXT else text[:MAX_TEXT - 1] + "…",
        "truncated": len(text) > MAX_TEXT or cut_top,
        "options": options,
        "persist": [n for n, label in enumerate(options, 1) if not _safe(label)],
        "enter": bool(ENTER_RE.search(lines[footer])),  # フッターの行だけを見る(本文はコマンドの中身で、誰でも書ける)
        "block": raw,  # 枠が変わったかを比べる元。罫線を短くする前の文(外には出さない)
        "cut_top": cut_top,
    }


def _digest(*parts: str) -> str:
    return hashlib.sha256("\x1f".join(parts).encode()).hexdigest()[:12]


def public(found: dict | None, permit_id: str | None) -> dict | None:
    """行に載せる形(比べる元と Enter の要否は出さない)。"""
    if not found or not permit_id:
        return None
    return {"permit_id": permit_id, "kind": found["kind"], "text": found["text"],
            "truncated": found["truncated"], "options": found["options"], "persist": found["persist"]}


class Tracker:
    """窓ごとに permit_id を決める。
    道具の許可(permission)は、会話記録のまだ結果の無い道具の呼び出し(calls)を混ぜる。答えて同じ文の確認が
    出直しても、呼び出しが新しいので別の印になる。呼び出しが読めない許可は、行に出さない(答えさせない)。
    案内(notice)は呼び出しが無いので、枠を初めて見た時刻を混ぜる(枠が消えたら忘れる)。"""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._seen: dict[str, tuple[str, float]] = {}

    @staticmethod
    def _key(pane_id: str, sid: str) -> str:
        return f"{pane_id}\x1f{sid}"

    def signal(self, pane_id: str | None, sid: str, pane: str | None, now: float,
               calls: str | None = None) -> dict | None:
        """行の permit。確認が出ていなければ None(覚えていた枠も忘れる)。"""
        if not pane_id:
            return None
        found = read(pane)
        key = self._key(pane_id, sid)
        with self._lock:
            if found is None:
                self._seen.pop(key, None)
                return None
            block = _digest(found["block"])
            old = self._seen.get(key)
            if old is None or old[0] != block:
                old = (block, now)
                self._seen[key] = old
        return public(found, self._id(pane_id, sid, found, old[1], calls))

    def current(self, pane_id: str, sid: str, pane: str | None, calls: str | None = None) -> tuple[str, dict] | None:
        """読み直した表示の枠と、その permit_id(覚えている枠と同じときだけ)。変わっていれば None。"""
        found = read(pane)
        if found is None:
            return None
        with self._lock:
            old = self._seen.get(self._key(pane_id, sid))
        if old is None or old[0] != _digest(found["block"]):
            return None
        permit_id = self._id(pane_id, sid, found, old[1], calls)
        return (permit_id, found) if permit_id else None

    @staticmethod
    def _id(pane_id: str, sid: str, found: dict, since: float, calls: str | None) -> str | None:
        if found["kind"] == "permission":
            return _digest(pane_id, sid, "call", calls, found["block"]) if calls else None
        return _digest(pane_id, sid, "seen", repr(since), found["block"])


class Sent:
    """送った permit_id を覚える(二度打たない)。最後の SENT_KEEP 件を SENT_TTL 秒。"""

    def __init__(self, keep: int = SENT_KEEP, ttl: float = SENT_TTL) -> None:
        self._lock = threading.Lock()
        self._ids: OrderedDict[str, float] = OrderedDict()
        self.keep, self.ttl = keep, ttl

    def has(self, permit_id: str, now: float) -> bool:
        with self._lock:
            at = self._ids.get(permit_id)
            return at is not None and now - at <= self.ttl

    def claim(self, permit_id: str, now: float) -> bool:
        """まだ送っていなければ覚えて True。送っていれば False。"""
        with self._lock:
            for k, at in list(self._ids.items()):
                if now - at > self.ttl:
                    del self._ids[k]
            if permit_id in self._ids:
                return False
            self._ids[permit_id] = now
            while len(self._ids) > self.keep:
                self._ids.popitem(last=False)
            return True

    def release(self, permit_id: str) -> None:
        """打てなかったときに忘れる(もう一度押せるように)。"""
        with self._lock:
            self._ids.pop(permit_id, None)

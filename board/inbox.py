"""Inbox の付箋を、決めた間隔で hub に見るよう知らせる(#53): 設定・読み取り・覚え・知らせの状態と文。"""
from __future__ import annotations

import http.client
import json
import math
import sys
import threading
import time
import urllib.request
from collections.abc import Callable
from pathlib import Path
from urllib.parse import quote, urlsplit

import leads
import records
import slots

DEFAULT_MINUTES = 60
LOCAL_HOSTS = ("127.0.0.1", "localhost")
TIMEOUT = 2.0          # 読むのを待つ上限(秒)
MAX_BYTES = 4_000_000  # これより大きい返事は読めないとみなす
TTL = 60.0             # 覚えておく時間(秒)。過ぎたら裏で読み直す
MAX_AGE = 600.0        # これより古い値は使わない(スリープから戻った直後など。秒)
PREFIX = "inbox:"  # 知らせの記録の redeliver の頭


def _local_http(url: object) -> bool:
    """手元の http の URL か(形の悪い URL・ポートは使わない)。"""
    if not isinstance(url, str):
        return False
    try:
        parts = urlsplit(url)
        parts.port  # 数でないポート・範囲の外は ValueError
    except ValueError:
        return False
    # 名前やパスワード入りの URL は、知らせの文と記録に残るので使わない
    return parts.scheme == "http" and parts.hostname in LOCAL_HOSTS and "@" not in parts.netloc


def settings(root: Path, project: str) -> dict | None:
    """設定ファイルから {"url", "minutes"}。動かさないプロジェクトは None。毎回読む。"""
    url = slots.read_field(root, project, "taskboard_url")
    if not _local_http(url):
        return None
    minutes = slots.read_field(root, project, "inbox_check_minutes")
    number = isinstance(minutes, (int, float)) and not isinstance(minutes, bool)
    if number and minutes == 0:
        return None  # 0 は止める
    positive = number and 0 < minutes < math.inf
    return {"url": url, "minutes": minutes if positive else DEFAULT_MINUTES}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None  # 追わない(HTTPError になる)。設定した手元の相手だけを読む


_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect)


def _read_body(res: http.client.HTTPResponse, deadline: float) -> bytes:
    """本文を読む。少しずつ返す相手も締め切りで打ち切る(timeout は受信 1 回ごとの上限なので)。"""
    body = b""
    while chunk := res.read1(65536):
        body += chunk
        if len(body) > MAX_BYTES or time.monotonic() > deadline:
            raise ValueError("返事が大きすぎるか、遅すぎる")
    return body


def fetch(url: str, project: str) -> list | None:
    """タスクボードの API から付箋の配列を読む。読めなければ None(例外は出さない)。"""
    target = f"{url.rstrip('/')}/api/taskboard?project={quote(project, safe='')}"
    deadline = time.monotonic() + TIMEOUT
    try:
        with _OPENER.open(target, timeout=TIMEOUT) as res:
            if res.status != 200:
                return None
            doc = json.loads(_read_body(res, deadline))
    except (OSError, ValueError, http.client.HTTPException):  # HTTPError は OSError の一種
        return None
    if not isinstance(doc, dict) or doc.get("ok") is not True:
        return None
    cards = doc.get("cards")
    return cards if isinstance(cards, list) else None


class Cache:
    """読んだ付箋を覚える。裏で読み直し、呼んだ側を待たせない(collect.GhCache と同じ考え方)。"""

    def __init__(self, ttl: float = TTL, fetch: Callable[[str, str], list | None] = fetch,
                 clock: Callable[[], float] = time.time):
        self.ttl, self.fetch, self.clock = ttl, fetch, clock
        self._data: dict[tuple[str, str], tuple[float, list | None]] = {}  # (読んだ時刻, 付箋。読めなければ None)
        self._busy: set[tuple[str, str]] = set()
        self._lock = threading.Lock()

    def busy(self) -> bool:
        """裏で読んでいる最中か。"""
        with self._lock:
            return bool(self._busy)

    def _refresh(self, key: tuple[str, str]) -> None:
        cards = None
        try:
            cards = self.fetch(*key)
        except Exception as exc:  # 裏の読みの失敗は「読めない」にする(board は止めない)
            print(f"board: Inbox の付箋を読めない({key[1]}): {type(exc).__name__}", file=sys.stderr, flush=True)
        finally:
            with self._lock:
                self._data[key] = (self.clock(), cards)
                self._busy.discard(key)

    def get(self, url: str, project: str) -> list | None:
        """覚えている値(まだ無いか、古すぎれば None)。読み直しは裏で 1 本だけ。"""
        key = (url, project)
        with self._lock:
            stamp, cards = self._data.get(key, (None, None))
            age = math.inf if stamp is None else self.clock() - stamp
            start = not 0 <= age <= self.ttl and key not in self._busy  # 負は時計が戻ったとき
            if start:
                self._busy.add(key)
        if start:
            threading.Thread(target=self._refresh, args=(key,), daemon=True).start()
        return cards if age <= MAX_AGE else None


def _is_open(card: object) -> bool:
    """数える付箋か: issue に結ばれておらず、決着(settled)もしておらず、id が使える形。
    Inbox に戻した付箋は settled が外れて was が付くので、数える。"""
    if not isinstance(card, dict) or card.get("issue") is not None or card.get("settled") is not None:
        return False
    key = card.get("id")
    return isinstance(key, str) and records.KEY_RE.fullmatch(key) is not None


def state(entry: dict, hub_lines: list[dict]) -> dict:
    """知らせの判定に使う状態。entry は材料の 1 件、hub_lines は hub の記録。
    open: 結ばれていない付箋の id(Inbox の順。読めなければ None)/ told: hub へ届いた知らせに入っていた id /
    last_at: 前の知らせ(届かなかったものも含む)の時刻。"""
    cards = entry["cards"]
    ids = None if cards is None else [card["id"] for card in cards if _is_open(card)]
    mine = [x for x in hub_lines if x.get("kind") == "sent" and str(x.get("redeliver", "")).startswith(PREFIX)]
    arrived = [x for x in mine if x.get("delivered") is True]
    return {"url": entry["url"], "minutes": entry["minutes"], "open": ids,
            "told": sorted({i for x in arrived for i in str(x["redeliver"])[len(PREFIX):].split(",")}),
            "last_at": leads.sent_epoch(mine[-1]) if mine else None}


def text(project: str, state: dict) -> str:
    """hub へ送る文。"""
    return (f"board: {project} の Inbox に、まだ決まっていない付箋が {len(state['open'])} 枚ある。"
            f"上から見て、issue にする候補があれば 4 択で聞いて(読み方: GET {state['url'].rstrip('/')}"
            f"/api/taskboard?project={project} の cards。issue も settled も無いものが対象)")

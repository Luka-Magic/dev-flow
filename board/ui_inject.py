"""ui-comments(画面へのコメント)の差し込み: board の画面にだけ overlay の script を入れ、専用サーバーへ中継する。"""
from __future__ import annotations

import os
import sys

import records

OVERLAY = "/ui-comments/overlay.js"
API = "/api/threads"
DEFAULT_PORT = 4321  # 4319 は RoomLab、4320 は grill-visual のお試し用が使う


def project_name(env: dict) -> str:
    """HTML の属性に入るので、キーの規則に合うものだけ。"""
    name = env.get("BOARD_UI_COMMENTS_PROJECT") or "devflow-board"
    if not records.KEY_RE.fullmatch(name):
        print(f"board: BOARD_UI_COMMENTS_PROJECT が規則に合わないので devflow-board を使う: {name!r}", file=sys.stderr)
        return "devflow-board"
    return name


PROJECT = project_name(dict(os.environ))


def is_path(path: str) -> bool:
    return path in (OVERLAY, API) or path.startswith(API + "/")


def port(raw: str | None, board_port: int) -> int:
    """専用サーバーのポート。数でない・範囲外・board 自身と同じなら起動をやめる(自分へ中継し続けないように)。"""
    try:
        value = int(raw) if raw else DEFAULT_PORT
    except ValueError:
        sys.exit(f"board: BOARD_UI_COMMENTS_PORT が数でない: {raw!r}")
    if not 1 <= value <= 65535 or value == board_port:
        sys.exit(f"board: BOARD_UI_COMMENTS_PORT が使えない値: {value}")
    return value


def tag(project: str) -> str:
    return f'<script src="{OVERLAY}" data-project="{project}" defer></script>\n'


def inject_before_body_end(html: bytes, snippet: str) -> bytes:
    """</body> の直前に snippet を入れる。</body> が無ければ末尾に足す。"""
    data = snippet.encode("utf-8")
    i = html.rfind(b"</body>")
    return html + data if i < 0 else html[:i] + data + html[i:]

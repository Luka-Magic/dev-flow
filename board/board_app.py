"""サーバーが使う部品の束(App)と、合成に渡す材料(app_inputs)。HTTP の入口・配達係・起動係が共有する。"""
from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import idle
import permit
import redeliver

DEFAULT_GRILL_URL = "http://127.0.0.1:8787"


@dataclass
class App:
    """テストでは集め役と配達を偽物に差し替える。"""
    root: Path
    collector: Any                  # .inputs() -> dict
    courier: Any = None             # deliver.Sender(配達係だけが使う)
    tmux: Any = None                # deliver.PaneSender(配達係だけが使う)
    grill_url: str = DEFAULT_GRILL_URL
    allowed_hosts: frozenset[str] = field(default_factory=frozenset)
    ui_comments_port: int | None = None  # ui-comments の専用サーバー。None なら差し込みも中継もしない
    launcher: Any = None            # start.TmuxLauncher(テストと見本では偽物)。None なら hub を始められない
    starting: dict = field(default_factory=dict)  # {(project, "hub"): 押した時刻}。二重に始めない
    start_lock: threading.Lock = field(default_factory=threading.Lock)
    auto_send: bool = True          # 自動の送り(届け直し・空きの知らせ・子 → hub の知らせ)をするか
    redeliver_wait: float = redeliver.WAIT  # 回答のあと、これだけ動かなければ届け直す(秒)
    idle_wait: float = idle.WAIT  # 手を止めた子へ、これだけたったら促す(秒)
    courier_lock: threading.Lock = field(default_factory=threading.Lock)
    unrecorded: set = field(default_factory=set)  # 送ったが記録に書けなかったキー(このプロセスのあいだ送り直さない)
    wake: Callable[[], None] = lambda: None  # 記録に書いた直後に配達係を起こす(サーバーの起動で差し替える)
    sent_permits: Any = field(default_factory=lambda: permit.Sent())  # 答えた permit_id(二度打たない。起動し直すと忘れる)


def app_inputs(app: App) -> dict:
    with app.start_lock:
        starting = dict(app.starting)
    return {**app.collector.inputs(), "starting": starting, "redeliver_wait": app.redeliver_wait,
            "idle_wait": app.idle_wait}

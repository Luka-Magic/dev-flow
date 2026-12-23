"""配達係: サーバーの中の見張り。記録を見て、まだ届いていないものを宛先のセッションへ届ける。

セッションに話しかけるのはここだけ(画面は記録に書くだけ、合成は読むだけ)。判断はしない: 記録にあるものを、
記録の種類から決まる宛先へ届ける(outbox.py)。回答ページの届け直し・空きの知らせ・Inbox の知らせは redeliver.py が決める。
書いた直後に起こされ(wake)、ふだんは一定間隔(既定 30 秒)で送り直しを見る。

自動の送り(届け直し・空きの知らせ・Inbox の知らせ・子 → hub の知らせ)は BOARD_REDELIVER=0 か設定の redeliver: false で止まる。
ユーザーの操作(指示・答え・承認・「直して」・子の数)は、止めていても届ける。
"""
from __future__ import annotations

import math
import sys
import threading
import time
from collections.abc import Callable
from typing import Any

import compose
import idle
import outbox
import records
import redeliver
from board_app import app_inputs
from deliver import deliver

KIND_LABELS = {**outbox.KIND_LABELS, "page": "回答の届け直し", "vacancy": "空きの知らせ",
               "inbox": "Inbox の知らせ"}
AUTO_KINDS = ("draft_notice", "stuck_notice", "report_notice", "tell", "merge_request", "idle_nudge", "idle_notice",
              "page", "vacancy", "inbox")


def _loading(data: dict) -> bool:
    return any(isinstance(d, dict) and d.get("loading") for d in data.get("gh", {}).values())


def plan(board: dict, now: float, wait: float, auto: bool) -> list[dict]:
    """いま送るもの(種類 kind・宛先 target・文 text・記録のキー)。auto=False ならユーザーの操作だけ。"""
    user = [{**x, "record": {"for": x["key"]}} for x in outbox.due(board, auto)]
    pages = [{**x, "auto": True, "record": {"redeliver": x["key"]}} for x in redeliver.plan(board, now, wait)] if auto else []
    return user + pages


def tick(app: Any, dry_run: bool = False, auto: bool | None = None) -> list[dict]:
    """配達 1 回。dry_run なら送らずに、送ることになるものを返す。"""
    with app.courier_lock:  # 遅い配達のあいだに次の回が来ても、二重に送らない
        data = app_inputs(app)
        on = app.auto_send if auto is None else auto
        board, now = compose.compose(data), data["now"]
        planned = plan(board, now, app.redeliver_wait, on and not _loading(data))  # 一覧を読み終えるまで自動は待つ
        if dry_run:
            return planned
        return redeliver.send_all(planned, now, unrecorded=app.unrecorded,
                        send=lambda target, text, tmux_only=False, tmux_first=False: deliver(
                            target, text, None if tmux_only else app.courier, app.tmux, tmux_first).to_dict(),
                        record=lambda project, topic, entry: records.append(app.root, project, topic, entry))


class Watcher:
    """一定間隔か、起こされたら(wake)回る。stop() で止まる。"""

    def __init__(self, tick_fn: Callable[[], object], interval: float = redeliver.INTERVAL,
                 on_error: Callable[[Exception], None] | None = None):
        self.tick, self.interval, self.on_error = tick_fn, interval, on_error
        self._stop, self._wake = threading.Event(), threading.Event()
        self._thread = threading.Thread(target=self._loop, name="courier", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()

    def wake(self) -> None:
        self._wake.set()

    def _loop(self) -> None:
        while True:
            self._wake.wait(self.interval)
            self._wake.clear()
            if self._stop.is_set():
                return
            try:
                self.tick()
            except Exception as exc:  # 配達の失敗で board を止めない(記録の失敗もここに出る)
                if self.on_error:
                    try:
                        self.on_error(exc)
                    except Exception:
                        pass


def _number(value: object, default: float) -> float:
    try:
        n = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default
    return n if math.isfinite(n) and n > 0 else default


def settings(env: dict, conf: dict) -> tuple[bool, float, float]:
    """(自動の送りをするか, 間隔, 待つ時間)。BOARD_REDELIVER=0 か設定の redeliver: false で自動の送りを切る。"""
    on = (str(env.get("BOARD_REDELIVER", "")).strip().lower() not in ("0", "false", "off", "no")
          and conf.get("redeliver", True) is not False)
    interval = max(redeliver.MIN_INTERVAL, _number(env.get("BOARD_REDELIVER_INTERVAL"),
                                                   _number(conf.get("redeliver_interval"), redeliver.INTERVAL)))
    wait = _number(env.get("BOARD_REDELIVER_WAIT"), _number(conf.get("redeliver_wait"), redeliver.WAIT))
    return on, interval, wait


def idle_wait(env: dict, conf: dict) -> float:
    """手を止めた子へ促すまでの時間(秒): BOARD_IDLE_WAIT → 設定の idle_wait → 既定。数でない・0 以下は使わない。"""
    return _number(env.get("BOARD_IDLE_WAIT"), _number(conf.get("idle_wait"), idle.WAIT))


def _by_kind(planned: list[dict], kinds: tuple[str, ...] = tuple(KIND_LABELS)) -> list[str]:
    lines = []
    for kind in kinds:
        label = KIND_LABELS[kind]
        mine = [a for a in planned if a["kind"] == kind]
        lines.append(f"  {label}: {len(mine)} 件")
        lines += [f"    - {a['project']} {a['topic']} → {a['to']}({(a['target'] or {}).get('name')}): {a['text']}"
                  for a in mine]
    return lines


def print_plan(app: Any, wait_for_github: float = 60.0, out=sys.stdout) -> None:
    """dry-run: GitHub の一覧を読み終えるまで待ち、送ることになるものを種類ごとに出す。
    自動の送りを切っているときは、入れたら足されるものも別に出す。"""
    deadline = time.time() + wait_for_github
    while time.time() < deadline and _loading(app_inputs(app)):
        time.sleep(1)
    now_plan = tick(app, dry_run=True)
    print(f"配達係の dry-run: 自動の送り {'入' if app.auto_send else '切'}、待つ時間 {int(app.redeliver_wait)} 秒、"
          f"送ることになるもの {len(now_plan)} 件", file=out)
    print("\n".join(_by_kind(now_plan)), file=out)
    if not app.auto_send:
        extra = [a for a in tick(app, dry_run=True, auto=True) if a["kind"] in AUTO_KINDS]
        print(f"自動の送りを入れたら足されるもの {len(extra)} 件", file=out)
        print("\n".join(_by_kind(extra, AUTO_KINDS)), file=out)

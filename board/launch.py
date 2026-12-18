"""起動係: 「hub を始める」だけ(子を始めるのは hub。board からは始めない)。

判定は /api/board と同じ合成の結果で行い、起動するのは設定と自動検出で決まった起動スクリプトだけ。
押した直後の二重押しを断り、確かに失敗したときだけ押し直せるようにする。
"""
from __future__ import annotations

import sys
import time

import actions
import hub
import start
from board_app import App


class Refused(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status, self.message = status, message


def _claim(app: App, key: tuple) -> None:
    with app.start_lock:
        started = app.starting.get(key)
        if started is not None and time.time() - started < hub.STARTING_SECONDS:
            raise Refused(409, "起動中")
        app.starting[key] = time.time()


def _release(app: App, key: tuple) -> None:
    with app.start_lock:
        app.starting.pop(key, None)


def start_hub(app: App, project: str, conf: dict, board: dict) -> dict:
    """hub を始めて、結果(と tmux の窓を開くコマンド)を返す。断るときは Refused。"""
    if app.launcher is None:
        raise Refused(409, "この board では起動できない")
    tab = next((t for t in board.get("tabs", []) if t.get("project") == project), None)
    view = (tab or {}).get("hub")
    if view is None or view["start"] is None:
        raise Refused(409, "hub は動いている")
    if not view["start"]["enabled"]:
        raise Refused(409, view["start"]["reason"] or "始められない")
    plan = start.hub_plan(project, conf)
    key = (project, "hub")
    _claim(app, key)
    try:
        result = app.launcher.start_hub(plan).to_dict()
    except Exception:
        _release(app, key)
        raise
    if not result["ok"] and result.get("settled", True):  # 途中で待つのをやめたときは、何が作られたか分からないので残す
        _release(app, key)
    try:  # 記録に失敗しても、起動の結果は返す(起動は済んでいるので、押し直させない)
        actions.record_start(app.root, project, hub.HUB_KEY, "hub", result)
    except OSError as exc:
        print(f"board: 開始の記録を書けない: {exc}", file=sys.stderr, flush=True)
        result["record_error"] = "記録を書けなかった"
    return {**result, "attach": view["attach"]}

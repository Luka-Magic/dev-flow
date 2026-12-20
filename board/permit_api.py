"""POST /api/permit: 外(pixel-agents)から、許可待ち・案内の枠に番号で答える。

守りの順: 送った印(already_sent 409)→ 行の枠と印が合うか(permit_changed 409)→ 番号の範囲(400)→
設定が変わる選択肢(persist_not_allowed 403)→ 打つ直前に窓を読み直す(permit_changed 409)→ 番号を打つ。
board 自身の Origin の確認は、ほかの POST と同じくサーバーの入口で済ませている。
"""
from __future__ import annotations

import sys

import permit


def _fail(status: int, code: str, message: str) -> tuple[int, dict]:
    return status, {"ok": False, "code": code, "error": message}


def _choice(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def answer(app, row: dict | None, doc: dict, now: float) -> tuple[int, dict]:
    """答えを打つ。(HTTP の状態, 返す JSON)。row は合成した表の、その題材の行(無ければ None)。"""
    permit_id, choice = doc.get("permit_id"), _choice(doc.get("choice"))
    if not isinstance(permit_id, str) or not permit.ID_RE.fullmatch(permit_id):
        return _fail(400, "bad_request", "permit_id は 16 進 12 桁")
    if choice is None:
        return _fail(400, "bad_request", "choice は番号(1 から)")
    if app.sent_permits.has(permit_id, now):
        return _fail(409, "already_sent", "この確認にはもう答えた")
    shown = (row or {}).get("permit")
    session = (row or {}).get("session") or {}
    pane, sid = session.get("tmux"), session.get("session_id") or ""
    tracker = getattr(app.collector, "permits", None)
    if not shown or shown.get("permit_id") != permit_id or not pane or tracker is None or app.tmux is None:
        return _fail(409, "permit_changed", "この確認はもう出ていない(窓が変わった)")
    if not 1 <= choice <= len(shown["options"]):
        return _fail(400, "bad_choice", f"choice は 1〜{len(shown['options'])}")
    if choice in shown["persist"]:
        return _fail(403, "persist_not_allowed", "設定が変わる選択肢は、窓でだけ選べる")
    open_calls = getattr(app.collector, "open_calls", None)  # 会話記録も読み直す(答えたあと出直した同じ文の確認を分ける)
    calls = open_calls(session.get("cwd") or "", sid) if open_calls else None
    current = tracker.current(pane, sid, app.tmux.pane_text(pane), calls)
    if current is None or current[0] != permit_id or choice in current[1]["persist"]:
        return _fail(409, "permit_changed", "この確認はもう出ていない(窓が変わった)")
    if not app.sent_permits.claim(permit_id, now):
        return _fail(409, "already_sent", "この確認にはもう答えた")
    found = current[1]
    result = app.tmux.send_choice(pane, choice, found["enter"])
    if not result.delivered:
        app.sent_permits.release(permit_id)
        return _fail(502, "send_failed", result.error or "窓に打てなかった")
    label = found["options"][choice - 1]
    print(f"board: 確認に答えた {row.get('project')}/{row.get('topic')} {permit_id} {choice}. {label}",
          file=sys.stderr, flush=True)
    return 200, {"ok": True, "permit_id": permit_id, "choice": choice, "label": label}

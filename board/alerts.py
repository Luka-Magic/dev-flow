"""異常の知らせ(純粋関数): 止まり・CI の赤・手を止めた子。状態から毎回導き、記録は書かず、どこへも送らない。

行の返事待ち(waiting)に足すだけで、答えるものではないので、セッションの状態は変えない。
"""
from __future__ import annotations

from confirms import github_epoch
from detail import CI_FAILED, check_result, ci_state
from sessions import duration_text

ALERT_PREFIX = "知らせ: "
CI_RED_MINUTES = 30  # CI が失敗のまま、これだけたったら出す


def _alert(what: str, url: str | None, title: str = "") -> dict:
    return {"what": what, "label": f"{ALERT_PREFIX}{what}", "url": url, "title": title}


def stuck(session: dict | None) -> dict | None:
    """止まり: 動いているのに出力が無い。"""
    if not session or not session.get("quiet"):  # 画面の quiet と同じ判定(liveness.QUIET_MINUTES)
        return None
    what = f"止まっているかも(出力なし {duration_text(session['quiet_minutes'])})"
    return _alert(what, None, str(session.get("detail") or ""))


def _failed_since(pr: dict) -> float | None:
    """失敗した検査が終わった時刻のうち、いちばん早いもの。どれも読めなければ None。"""
    stamps = [github_epoch(c.get("completedAt")) for c in pr.get("statusCheckRollup") or []
              if isinstance(c, dict) and check_result(c) in CI_FAILED]
    return min((s for s in stamps if s is not None and s > 0), default=None)  # 0001-01-01 は「未記入」


def ci_red(prs: list[dict], now: float) -> dict | None:
    """CI の赤: 開いている PR の CI が失敗のまま CI_RED_MINUTES 以上。行に 1 件(いちばん長く赤いもの)。
    始まりが読めないものは、長く続いているとみなして時間を付けずに出す(黙って隠さない)。"""
    red = [(_failed_since(pr), pr) for pr in prs
           if str(pr.get("state", "")).upper() == "OPEN" and ci_state(pr) == "failed"]
    timed = [(int((now - at) // 60), pr) for at, pr in red if at is not None]
    old = [x for x in timed if x[0] >= CI_RED_MINUTES]
    if old:
        minutes, pr = max(old, key=lambda x: x[0])
        return _ci_alert(f"CI が赤い({duration_text(minutes)})", pr)
    unknown = next((pr for at, pr in red if at is None), None)
    return _ci_alert("CI が赤い", unknown) if unknown else None


def _ci_alert(what: str, pr: dict) -> dict:
    return _alert(what, str(pr.get("url") or "") or None, str(pr.get("title") or ""))


def idle(stop: dict | None) -> dict | None:
    """手を止めた子: 促しても変わらない(促しが届かないまま長い)。"""
    if not stop or not stop["alert"]:
        return None
    return _alert(f"手を止めている({stop['elapsed']})", None)


def alerts_last(waiting: list[dict]) -> list[dict]:
    """答えるものを先に、知らせを後ろに(それぞれの中の順は変えない)。あとから足された返事待ちのための並べ直し。"""
    return sorted(waiting, key=lambda w: str(w.get("label", "")).startswith(ALERT_PREFIX))


def alerts(session: dict | None, prs: list[dict], status: str, now: float, stop: dict | None = None) -> list[dict]:
    """行の返事待ちに足す知らせ。完了した行には出さない。"""
    if status == "done":
        return []
    return [a for a in (stuck(session), ci_red(prs, now), idle(stop)) if a]

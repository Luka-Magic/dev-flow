"""セッションの様子を、画面に出す言葉にする(純粋関数)。材料は activity.py が会話記録から読んだもの。

  with_activity … セッションの欄: Working 12m・いましていること・最後の出力からの時間・許可待ち
  receipts      … 送ったものの行方: 届いた(作業の区切りで読む)→ 読んだ → 読んで作業中
  launching     … 子の窓はあるのにセッションがまだ無い: 起動中 / 確認で止まっている
"""
from __future__ import annotations

import outbox
from activity import match_key
from sessions import CHOICE_RE, duration_text

QUIET_MINUTES = 10      # 動いているのに、これだけ何も書かなければ「止まっているかも」
RECEIPT_WINDOW = 3600.0  # 送ってから、これだけの間は行方を出す
RECEIPT_KEEP = 3         # 1 行に出す行方の数(新しい順)
SENT_BEFORE = 200.0      # 届いた記録が、送った記録よりこれだけ前までなら同じ回(配達係の待ち時間の上限 180 秒より少し長く)
SENT_AFTER = 30.0        # 時計のずれの分


def _minutes(now: float, at: float | None) -> int | None:
    return max(0, int((now - at) // 60)) if isinstance(at, (int, float)) else None


def with_activity(view: dict, act: dict | None, now: float) -> dict:
    """セッションの欄に、いましていることを足す。許可待ち(窓に選択肢が出ている)はそれを先に出す。"""
    if act and act.get("doing_tool") == "AskUserQuestion":  # 質問の選択肢も許可の選択肢と同じ形なので、先に見る
        return {**view, "state": "waiting", "label": "Waiting", "detail": act["doing"]}
    if view.get("permission"):
        return {**view, "state": "permission", "label": "許可待ち",
                "detail": "ターミナルで許可を求めている。窓で答えると続く"}
    if view.get("notice"):  # 状態はそのまま。窓で選ぶまで、届ける文も待つ
        return {**view, "detail": "Claude Code の案内が窓に出ている。窓で選ぶと消える(その間は届ける文も待つ)"}
    if not act:
        return view
    if view["state"] != "working":
        return view
    busy = _minutes(now, act.get("turn_at"))
    quiet = _minutes(now, act.get("last_at"))
    doing = act.get("doing") or "考えている"
    detail = doing if quiet is None or quiet < 1 else f"{doing} · 最後の出力 {duration_text(quiet)} 前"
    return {**view, "label": f"Working {duration_text(busy)}" if busy is not None else view["label"],
            "detail": detail, "quiet": bool(quiet is not None and quiet >= QUIET_MINUTES), "quiet_minutes": quiet}


def _find(text: str, sent_at: float, acts: dict[str, dict]) -> tuple[str, dict] | None:
    """送った文が届いたセッションと、その記録。届いた時刻が送った記録の時刻にいちばん近いもの
    (sent の記録は届けたあとに書くので、届いたのはその少し前。同じ文を前にも送っていても取り違えない)。"""
    key = match_key(text)
    hits = [(sid, r) for sid, a in acts.items() for r in (a or {}).get("received", [])
            if r.get("key") == key and isinstance(r.get("at"), (int, float))
            and sent_at - SENT_BEFORE <= r["at"] <= sent_at + SENT_AFTER]
    return max(hits, key=lambda h: h[1]["at"], default=None)


def receipt(sent: dict, acts: dict[str, dict], states: dict[str, dict], now: float) -> dict:
    """1 つの送ったものの行方。states はセッション ID → セッションの欄(working かどうか)。"""
    label = outbox.KIND_LABELS.get(sent.get("kind_of", ""), "送ったもの")
    hit = _find(str(sent.get("text") or ""), float(sent.get("sent_at") or 0), acts)
    if hit is None:
        return {"state": "delivered", "label": f"{label}: 届けた"}
    sid, r = hit
    if r.get("read_at") is None:
        waited = _minutes(now, r.get("at"))
        return {"state": "queued", "label": f"{label}: 届いた。相手は作業中で、区切りで読む"
                + (f"({duration_text(waited)} 待ち)" if waited else "")}
    ses = states.get(sid) or {}
    ago = _minutes(now, r["read_at"])
    when = "いま" if not ago else f"{duration_text(ago)} 前に"
    if ses.get("state") == "working":
        return {"state": "read", "label": f"{label}: {when}読んだ。作業中"}
    return {"state": "read", "label": f"{label}: {when}読んだ"}


def receipts(lines: list[dict], acts: dict[str, dict], states: dict[str, dict], now: float) -> list[dict]:
    """この題材でユーザーが送り、届いたものの行方(新しい RECEIPT_KEEP 件、RECEIPT_WINDOW 以内)。"""
    users = {x["deliver_id"]: x for x in lines if isinstance(x.get("deliver_id"), str) and x["deliver_id"]}
    kinds = {k: outbox_kind(x) for k, x in users.items()}
    sent = [x for x in lines if x.get("kind") == "sent" and x.get("delivered") and isinstance(x.get("for"), str)
            and x["for"] in users
            and isinstance(x.get("sent_at"), (int, float)) and now - x["sent_at"] <= RECEIPT_WINDOW]
    latest = {x["for"]: x for x in sorted(sent, key=lambda x: x["sent_at"])}  # 送り直しは最後の 1 回だけ
    picked = sorted(latest.values(), key=lambda x: -x["sent_at"])[:RECEIPT_KEEP]
    return [{**receipt({**x, "kind_of": kinds.get(x["for"], "")}, acts, states, now), "key": x["for"],
             "at": x["sent_at"]} for x in picked]


def outbox_kind(line: dict) -> str:
    """記録の種類(instruct など)を、配達の種類(instruction など)に。"""
    return {"instruct": "instruction", "answer": "answer", "approve": "approve", "revise": "revise",
            "slots": "slots", "compact": "compact", "stop": "stop"}.get(str(line.get("kind")), "")


def launching(pane: str | None) -> dict:
    """子の窓があってセッションがまだ無いときの欄。"""
    if pane and (CHOICE_RE.search(pane) or "trust this folder" in pane):
        return {"state": "starting", "label": "Waiting for you",
                "detail": "子の窓で確認が出ている。窓で答えると始まる"}
    return {"state": "starting", "label": "Starting", "detail": "子を起動している"}

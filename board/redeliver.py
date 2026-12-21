"""届いていない回答を見つけて、自動で届け直す(見張り)。

感知: 回答ファイル(質問票・テストレビュー・UI 確認・実装前の説明の answers/<topic>-round-N.json)が届いたのに、
      その題材のセッションが回答のあとに動いていない(今の状態になった時刻が回答より前で、手を止めている)まま
      一定時間(既定 2 分)たったら「届いていない」とみなす。動いている最中のセッションには送らない。
手当て(1 つの回答につき、それぞれ 1 回だけ。記録に残す):
  1. 子がいる → 決まった文を子へ送る
  2. 子がいない → hub へ「子を立ち上げ直して回答を渡して」。hub もいなければ、行の返事待ちに出す
  3. 子へ送ったあとも動かないまま一定時間 → hub へ 1 回
判定(plan)は純粋関数。送る(run_once)のは配達の部品(テストと見本では偽物)。
"""
from __future__ import annotations

import sys
from collections.abc import Callable

import teams
from deliver import BUSY_ERROR_TEXT

WAIT = 120.0          # 回答のあと、これだけ動かなければ届いていないとみなす(秒)
HORIZON = 86400.0     # これより古い回答は見ない(片付いた題材へ送らない)
INTERVAL = 30.0       # 見張りの間隔(秒)
MIN_INTERVAL = 5.0
BUSY_ERROR = BUSY_ERROR_TEXT  # deliver.Courier が同時実行の上限で断ったとき(記録せず、次の回にやり直す)
STRANDED = "回答が子に届いていない"


def _hub_session(tab_hub: dict | None) -> dict | None:
    return ((tab_hub or {}).get("row") or {}).get("session")


def _hub_target(tab_hub: dict | None) -> dict | None:
    """hub へ送る宛先。hub が動いている最中なら None(この回は見送り、次の回に判定し直す)。"""
    session = _hub_session(tab_hub)
    if not session or session.get("state") == "working":
        return None
    return {"name": session.get("name"), "tmux": session.get("tmux")}


def _where(row: dict) -> str:
    return f"#{row['issue']}" if row.get("issue") is not None else str(row["topic"])


def _action(row: dict, answer: dict, to: str, target: dict, text: str) -> dict:
    return {"kind": "page", "project": row["project"], "topic": row["topic"], "key": answer["key"], "to": to,
            "target": target, "text": text}


def _for_answer(row: dict, a: dict, hub: dict | None, now: float, wait: float) -> dict | None:
    if a.get("at") is None or now - a["at"] < wait:
        return None
    s = row.get("session")
    if s is None:
        if a["sent_hub"] or hub is None:
            return None
        return _action(row, a, "hub", hub, f"board: {row['project']} {_where(row)} の{a['what']}に回答が届いたが、子がいない。"
                                          f"子を立ち上げ直して回答を渡して(回答: {a['path']})")
    if s["state"] == "working" or s.get("since") is None or s["since"] > a["at"]:
        return None  # 動いている最中か、回答のあとに動いた(届いている)
    if a["sent_session_at"] is None:
        return _action(row, a, "session", {"name": s.get("name"), "tmux": s.get("tmux")},
                       f"board: {a['what']}に回答が届いている。{a['path']} を読んで続けて")
    if a["sent_hub"] or hub is None or now - a["sent_session_at"] < wait or s["since"] > a["sent_session_at"]:
        return None
    return _action(row, a, "hub", hub, f"board: {row['project']} {_where(row)} の{a['what']}の回答を子へ届け直したが、"
                                      f"子が動かない。子を確かめて回答を渡して(回答: {a['path']})")


def _slot_actions(tab: dict, now: float, wait: float) -> list[dict]:
    """空きの知らせ(班ごとに多くて 1 通): その班の決めた数があり、動いている子が数より少なく、その班の着手できる
    issue(開いていて子がいない)があり、hub が手を止めて待つ時間たったら、hub へ 1 回。同じ空きの状態(数と、
    その班の動いている子の題材)が続くあいだは 1 回だけ(状態が変わってまた同じ空きに戻れば、もう一度知らせる。
    着手できる issue が増えただけでは知らせ直さない)。"""
    h = tab.get("hub") or {}
    s = h.get("slots")
    session = (h.get("row") or {}).get("session")
    if not s or not session or session.get("state") == "working" or session.get("since") is None:
        return []
    since = session["since"]
    out = []
    for team, view in (s.get("teams") or {}).items():
        state = (h.get("slot_state") or {}).get(team) or {}
        count = view.get("max")
        ready = [r for r in tab.get("rows", []) if r.get("issue") is not None and r.get("status") != "done"
                 and not r.get("session") and r.get("team") == team]
        key = (f"slots:{count}:{','.join(state.get('busy_topics', []))}" if team == "dev"
               else f"slots:{team}:{count}:{','.join(state.get('busy_topics', []))}")
        if not count or view["free"] <= 0 or not ready or now - since < wait or key == state.get("last_told"):
            continue
        if state.get("changed_at") is not None and since <= state["changed_at"]:
            continue  # 数を変えたときの知らせのあと、hub がまだ動いていない(同じことを 2 度言わない)
        out.append({"kind": "vacancy", "project": tab["project"], "topic": "_hub", "key": key, "to": "hub",
                    "target": {"name": session.get("name"), "tmux": session.get("tmux")},
                    "text": f"board: {tab['project']} の{teams.NAMES[team]}の子の空きが {view['free']} ある"
                            f"(子 {view['running']} / {count})。次の issue を選んで子を始めて(選んだ理由は flow report で 1 行)"})
    return out


def plan(board: dict, now: float, wait: float = WAIT) -> list[dict]:
    """今送るもの(1 回の見張りで、1 つの回答につき多くて 1 通。空きの知らせは班ごとに多くて 1 通)。"""
    out = []
    for tab in board.get("tabs", []):
        if tab.get("project"):
            out.extend(_slot_actions(tab, now, wait))
        hub = _hub_target(tab.get("hub"))
        for row in tab.get("rows", []):
            if row.get("status") == "done" or not row.get("project"):
                continue
            for a in row.get("answers", []):
                act = _for_answer(row, a, hub, now, wait)
                if act:
                    out.append(act)
    return out


def mark_stranded(row: dict, tab_hub: dict | None, now: float, wait: float = WAIT) -> dict:
    """子も hub もいなくて回答を渡せないときだけ、行の返事待ちに出す(ユーザーに見える唯一の場合)。"""
    if not row.get("project") or row.get("session") or row.get("status") == "done" or _hub_session(tab_hub):
        return row
    if not any(a.get("at") is not None and now - a["at"] >= wait and not a["sent_hub"] for a in row.get("answers", [])):
        return row
    item = {"what": STRANDED, "label": f"返事待ち: {STRANDED}", "url": None, "title": ""}
    return {**row, "waiting": [*row.get("waiting", []), item]}


def send_all(planned: list[dict], now: float, send: Callable[[dict, str], dict],
             record: Callable[[str, str, dict], None], unrecorded: set | None = None) -> list[dict]:
    """送って、結果を記録する(届かなくても 1 回分として残し、二重に送らない。配達係が埋まっていただけなら残さず、
    次の回に送る)。記録に足す欄は、それぞれの act["record"](届け直しは redeliver、配達するものは for)。
    送ったあとの記録に失敗したら、そのキーを unrecorded に覚えて(このプロセスのあいだ)二度と送らず、残りを続ける。
    配達は「少なくとも 1 回」: 配達係が時間切れで止められたときは、届いていても失敗として残り、送り直すことがある。"""
    done = []
    skip = unrecorded if unrecorded is not None else set()
    for act in planned:
        if act["key"] in skip:
            continue
        try:
            result = send(act["target"], act["text"], **{k: True for k in ("tmux_only", "tmux_first") if act.get(k)})
        except Exception as exc:  # 送れなかったことも 1 回分として残す
            result = {"delivered": False, "via": None, "error": f"送れなかった: {type(exc).__name__}"}
        if result.get("error") == BUSY_ERROR:
            continue
        try:
            record(act["project"], act["topic"], {"kind": "sent", **act.get("record", {"redeliver": act["key"]}),
                                                  "to": act["to"], "sent_at": now, "text": act["text"], **result})
        except OSError as exc:
            skip.add(act["key"])
            print(f"board: 送った記録を書けない({act['key']}): {exc}", file=sys.stderr, flush=True)
        done.append({**act, **result})
    return done


def run_once(board: dict, now: float, wait: float, send: Callable[[dict, str], dict],
             record: Callable[[str, str, dict], None]) -> list[dict]:
    """届け直し 1 回: 送るものを送り、結果を記録する。"""
    return send_all(plan(board, now, wait), now, send, record)

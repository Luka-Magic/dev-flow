"""画面からの操作を記録に書く(書くだけ。届けるのは配達係 courier.py)。

指示・確認への答え・案の承認と「直して」・子の数は、deliver_id を付けて記録に足す。配達係はこの記録を見て、
まだ届いていないものを宛先へ届ける。同じ確認に 2 回答えても、同じ案を 2 回承認しても 1 回分。
"""
from __future__ import annotations

import secrets
import threading
from pathlib import Path

import confirms
import records
import routes
import slots
from deliver import clean_text
from rows import DRAFT_KINDS, Topic

_LOCK = threading.Lock()  # 読んでから書くあいだに、同じ答え・承認が重ならないように
MAX_ANSWER = 1500  # 定型の前置きと質問を足しても、配達の上限(2000 字)で答えが切れないように


def new_id(prefix: str) -> str:
    return f"{prefix}-{secrets.token_hex(6)}"


def _check(project: str, topic: str) -> None:
    records.check_key(project, "プロジェクト名")
    records.check_key(topic, "題材")


def instruct(root: Path, project: str, topic: str, text: str) -> dict:
    """指示を 1 件、記録に足す。"""
    _check(project, topic)
    line = clean_text(text)
    if not line:
        raise ValueError("送る文が空")
    return records.append(root, project, topic, {"kind": "instruct", "deliver_id": new_id("i"), "text": line})


def compact(root: Path, project: str, topic: str) -> dict:
    """セッションの会話を縮める(/compact)頼みを 1 件、記録に足す。届けるのは配達で、手が空いたときに tmux で打つ。"""
    _check(project, topic)
    return records.append(root, project, topic, {"kind": "compact", "deliver_id": new_id("c")})


def stop(root: Path, project: str, topic: str) -> dict:
    """セッションを終える(/exit)頼みを 1 件、記録に足す。届けるのは配達で、手が空いたときに tmux で打つ。"""
    _check(project, topic)
    return records.append(root, project, topic, {"kind": "stop", "deliver_id": new_id("x")})


def _draft(lines: list[dict], draft_id: str) -> dict:
    draft = next((x for x in reversed(lines) if x.get("kind") in DRAFT_KINDS and x.get("draft_id") == draft_id), None)
    if draft is None:
        raise ValueError(f"その案が記録に無い: {draft_id!r}")
    return draft


def _replied(lines: list[dict], draft_id: str) -> dict | None:
    return next((x for x in lines if x.get("kind") in ("approve", "revise", "withdraw")
                 and x.get("draft_id") == draft_id), None)


def approve(root: Path, project: str, topic: str, draft_id: str, merge: bool = False,
            route: str | None = None) -> dict:
    """案を承認する(hub へ届ける)。2 回押しても 1 回分。route は issue 案の進め方(routes.ROUTES のキー)。"""
    _check(project, topic)
    if route is not None and not routes.is_route(route):
        raise ValueError(f"進め方が正しくない: {route!r}")
    if route is not None and merge:
        raise ValueError("進め方(route)とマージまで(merge)は同時に選べない")
    with _LOCK:
        lines = records.read(root, project, topic)
        draft = _draft(lines, draft_id)
        if route is not None and draft["kind"] != "issue_draft":
            raise ValueError("進め方を選べるのは issue 案だけ")
        done = _replied(lines, draft_id)
        if done is not None:
            return {"ok": True, "already": True, "reply": done["kind"]}
        records.append(root, project, topic, {"kind": "approve", "draft_id": draft_id, "draft_kind": draft["kind"],
                                              "title": str(draft.get("title", "")), "merge": merge,
                                              **({"route": route} if route else {}),
                                              "deliver_id": new_id("p")})
    return {"ok": True, "already": False}


def revise(root: Path, project: str, topic: str, draft_id: str, text: str) -> dict:
    """案を「直して」と返す(その行のセッションへ届ける)。承認か「直して」のどちらか 1 回分。"""
    _check(project, topic)
    why = clean_text(text)
    if not why:
        raise ValueError("直してほしい点が空")
    with _LOCK:
        lines = records.read(root, project, topic)
        _draft(lines, draft_id)
        done = _replied(lines, draft_id)
        if done is not None:
            return {"ok": True, "already": True, "reply": done["kind"]}
        records.append(root, project, topic, {"kind": "revise", "draft_id": draft_id, "text": why[:MAX_ANSWER],
                                              "deliver_id": new_id("r")})
    return {"ok": True, "already": False}


def answer_text(ask: dict, choice: object, text: object) -> str:
    """答えの文: 選択肢(1 から数える)と自由記入。どちらも無ければ ValueError。"""
    options = ask.get("options") if isinstance(ask.get("options"), list) else []
    picked = None
    if choice is not None:
        if isinstance(choice, bool) or not isinstance(choice, int) or not 1 <= choice <= len(options):
            raise ValueError("選択肢の番号が正しくない")
        picked = str(options[choice - 1])
    if text is not None and not isinstance(text, str):
        raise ValueError("自由記入は文字列")
    free = " ".join(text.split())[:MAX_ANSWER] if isinstance(text, str) else ""
    if picked and free:
        return f"{picked}({free})"
    if picked or free:
        return picked or free
    raise ValueError("答えが空")


def find_ask(lines: list[dict], ask_id: str) -> dict:
    """答えられるもの: 確認(flow ask)か、詰まった(flow stuck)。確認ごとの形で返す。"""
    found = next((c for c in confirms.items(Topic("", "", records=lines))
                  if c["kind"] in ("ask", "stuck") and c["id"] == ask_id), None)
    if found is None:
        raise ValueError(f"その確認が記録に無い: {ask_id!r}")
    return found


def answer(root: Path, project: str, topic: str, ask_id: str, choice: object, text: object) -> dict:
    """確認・詰まったに答える(質問した本人へ届ける)。2 回答えても 1 回分。"""
    _check(project, topic)
    records.check_key(ask_id, "確認の id")
    with _LOCK:
        lines = records.read(root, project, topic)
        ask = find_ask(lines, ask_id)
        done = next((x for x in lines if x.get("kind") == "answer" and x.get("ask_id") == ask_id), None)
        if done is not None:
            return {"ok": True, "already": True, "answer": done.get("answer")}
        entry = records.append(root, project, topic, {"kind": "answer", "ask_id": ask_id,
                                                      "answer": answer_text(ask, choice, text),
                                                      "deliver_id": new_id("n")})
    return {"ok": True, "already": False, "answer": entry["answer"]}


def set_slots(root: Path, project: str, count: int, hub_key: str, team: str = "dev") -> dict:
    """その班の同時に動かす子の数: 設定ファイルに書き(parallel.sh が読む)、記録に残す(hub へは配達係が届ける)。"""
    slots.write(root, project, count, team)
    records.append(root, project, hub_key, {"kind": "slots", "max": count, "team": team, "by": "board",
                                            "deliver_id": new_id("c")})
    return {"ok": True, "max": count}


def record_start(root: Path, project: str, topic: str, what: str, result: dict, arg: str | None = None) -> None:
    """始めたことを記録に 1 件残す(誰が・いつ・結果)。失敗も残す。"""
    entry = {"kind": "start", "what": what, "by": "board", "ok": bool(result.get("ok")), "code": result.get("code")}
    if arg:
        entry["arg"] = arg
    if result.get("output"):
        entry["output_tail"] = str(result["output"])[-500:]
    records.append(root, project, topic, entry)

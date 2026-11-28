"""画面からの操作: 指示を送る(R8)・案を承認する(R9)。結果は題材の記録に残す。"""
from __future__ import annotations

import threading
from pathlib import Path

import records
from deliver import PaneSender, Sender, clean_text, deliver
from rows import DRAFT_KINDS

_APPROVE_LOCK = threading.Lock()


def send_instruction(root: Path, project: str, topic: str, target: dict | None, text: str,
                     courier: Sender | None, tmux: PaneSender | None, extra: dict | None = None) -> dict:
    """指示を 1 件送り、送った文と結果を記録に足す。宛先が無くても記録は残す。"""
    records.check_key(project, "プロジェクト名")
    records.check_key(topic, "題材")
    line = clean_text(text)
    if target:
        result = deliver(target, line, courier, tmux).to_dict()
    else:
        result = {"delivered": False, "via": None, "error": "この題材のセッションが見つからない"}
    records.append(root, project, topic, {"kind": "sent", "text": line, **(extra or {}), **result})
    return result


def approval_message(project: str, topic: str, draft: dict, merge: bool = False) -> str:
    label = DRAFT_KINDS.get(str(draft.get("kind")), "案")
    where = f"#{draft['issue']}" if isinstance(draft.get("issue"), int) else topic
    tail = ""
    if draft.get("kind") == "pr_draft":
        tail = ("。マージまで頼まれた: CI が通ったらマージし、flow report で PR の URL を記録してください" if merge
                else "。マージはしない(PR を作るまで)。作ったら flow report で PR の URL を記録してください")
    return (f"board: {project} {where} の{label}「{draft.get('title', '')}」が承認された"
            f"(draft {draft['draft_id']})。記録の全文で GitHub に作ってください{tail}")


def approve(root: Path, project: str, topic: str, draft_id: str, hub: dict | None,
            courier: Sender | None, tmux: PaneSender | None, merge: bool = False) -> dict:
    """R9: 記録に承認を足し、中心へ知らせる。同じ案を 2 回承認しても 1 回分(2 回目は何もしない)。"""
    records.check_key(project, "プロジェクト名")
    records.check_key(topic, "題材")
    with _APPROVE_LOCK:
        lines = records.read(root, project, topic)
        draft = next((x for x in reversed(lines) if x.get("kind") in DRAFT_KINDS and x.get("draft_id") == draft_id), None)
        if draft is None:
            raise ValueError(f"その案が記録に無い: {draft_id!r}")
        approved = next((x for x in lines if x.get("kind") == "approve" and x.get("draft_id") == draft_id), None)
        already = approved is not None
        if already and notice_delivered(lines, draft_id):
            return {"ok": True, "already": True, "notified": None}
        if already:
            merge = bool(approved.get("merge"))  # 送り直しは、最初に押したときの頼み方で
        else:
            records.append(root, project, topic, {"kind": "approve", "draft_id": draft_id, "draft_kind": draft["kind"],
                                                  "title": str(draft.get("title", "")), "merge": merge})
    # 承認は 1 回分だけ。中心への知らせが届いていなければ、もう一度押したときに送り直す
    text = approval_message(project, topic, draft, merge)
    if hub:
        notified = deliver(hub, text, courier, tmux).to_dict()
    else:
        notified = {"delivered": False, "via": None, "error": "中心のセッションが分からない"}
    records.append(root, project, topic, {"kind": "sent", "to": "hub", "draft_id": draft_id, "text": text, **notified})
    return {"ok": True, "already": already, "notified": notified}


MAX_ANSWER = 1500     # 定型の前置きと質問を足しても、配達の上限(2000 字)で答えが切れないように
QUESTION_IN_MESSAGE = 200


def answer_text(ask: dict, choice: object, text: object) -> str:
    """答えの文: 選択肢(1 から数える)と自由記入。どちらも無ければ ValueError。"""
    options = ask.get("options") if isinstance(ask.get("options"), list) else []
    picked = None
    if choice is not None:
        if isinstance(choice, bool) or not isinstance(choice, int) or not 1 <= choice <= len(options):
            raise ValueError("選択肢の番号が正しくない")
        picked = str(options[choice - 1])
    free = " ".join(text.split())[:MAX_ANSWER] if isinstance(text, str) else ""
    if text is not None and not isinstance(text, str):
        raise ValueError("自由記入は文字列")
    if picked and free:
        return f"{picked}({free})"
    if picked or free:
        return picked or free
    raise ValueError("答えが空")


def find_ask(lines: list[dict], ask_id: str) -> dict:
    ask = next((x for x in lines if x.get("kind") == "ask" and x.get("ask_id") == ask_id), None)
    if ask is None:
        raise ValueError(f"その確認が記録に無い: {ask_id!r}")
    return ask


def answer(root: Path, project: str, topic: str, ask_id: str, choice: object, text: object, asker: dict | None,
           courier: Sender | None, tmux: PaneSender | None) -> dict:
    """確認に答える: 記録に答えを足し、質問した本人のセッションへ 1 通届ける。2 回答えても 1 回分
    (届いていなければ、もう一度押したときに送り直す)。"""
    records.check_key(project, "プロジェクト名")
    records.check_key(topic, "題材")
    records.check_key(ask_id, "確認の id")
    with _APPROVE_LOCK:
        lines = records.read(root, project, topic)
        ask = find_ask(lines, ask_id)
        done = next((x for x in lines if x.get("kind") == "answer" and x.get("ask_id") == ask_id), None)
        existed = done is not None
        if done is None:
            done = records.append(root, project, topic, {"kind": "answer", "ask_id": ask_id,
                                                         "answer": answer_text(ask, choice, text)})
        elif any(x.get("kind") == "sent" and x.get("ask_id") == ask_id and x.get("delivered") for x in lines):
            return {"ok": True, "already": True, "answer": done.get("answer"), "notified": None}
    message = f"board: 確認 {ask_id} への回答: {done.get('answer')}。質問: {str(ask.get('text', ''))[:QUESTION_IN_MESSAGE]}"
    if asker:
        notified = deliver(asker, message, courier, tmux).to_dict()
    else:
        notified = {"delivered": False, "via": None, "error": "質問したセッションが見つからない(flow answers で読める)"}
    records.append(root, project, topic, {"kind": "sent", "to": "asker", "ask_id": ask_id, "text": message, **notified})
    return {"ok": True, "already": existed, "answer": done.get("answer"), "notified": notified}


def notice_delivered(lines: list[dict], draft_id: str) -> bool:
    return any(x.get("kind") == "sent" and x.get("to") == "hub" and x.get("draft_id") == draft_id
               and x.get("delivered") for x in lines)


def record_start(root: Path, project: str, topic: str, what: str, result: dict, arg: str | None = None) -> None:
    """始めたことを記録に 1 件残す(誰が・いつ・結果)。失敗も残す。"""
    entry = {"kind": "start", "what": what, "by": "board", "ok": bool(result.get("ok")), "code": result.get("code")}
    if arg:
        entry["arg"] = arg
    if result.get("output"):
        entry["output_tail"] = str(result["output"])[-500:]
    records.append(root, project, topic, entry)

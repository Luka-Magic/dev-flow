"""配達するもの(純粋関数): 記録にあって、まだ届いていないもの。宛先と文は記録の種類から機械的に決まる。

  画面のユーザーの操作(user)            … 届けるのは記録に deliver_id のあるものだけ(前の版の記録は送らない)
    instruct  指示            → その行のセッション
    answer    確認への回答    → 確認を出したセッション(記録のセッション ID)。詰まったへの返事はその行のセッション
    approve   承認            → hub
    revise    「直して」      → その行のセッション
    slots     子の数          → hub(最後の 1 件だけ)
  自動の知らせ(auto。BOARD_REDELIVER=0 で止まる。手を止めているセッションにだけ送る)
    PR 案・issue 案が出た / 詰まった(子の題材) → hub
    テストケースを頼んだ(flow test-request)       → hub

届いたか・送った回数は、記録の sent(for がそのキー)から読む。届かなければ間を空けて送り直す。
ユーザーの操作は、動いている最中のセッションにも送る(指示と答えは待たせない)。
"""
from __future__ import annotations

import chats
import confirms
import routes
import teams
from deliver import clean_text
from rows import DRAFT_KINDS

HORIZON = 86400.0     # これより古い記録は送らない(片付いた題材へ送らない)
RETRY_BASE = 30.0     # 届かなかったら、これだけ空けて送り直す(回ごとに倍、RETRY_MAX まで)
RETRY_MAX = 600.0
MAX_TRIES = 8         # これだけ送って届かなければ諦める(画面に出す)
QUESTION_IN_MESSAGE = 200
KIND_LABELS = {"instruction": "指示", "answer": "確認への回答", "stuck_reply": "詰まったへの返事", "approve": "承認",
               "revise": "直して", "slots": "子の数", "draft_notice": "案が出た知らせ", "stuck_notice": "詰まったの知らせ", "test_request_notice": "テストケースの依頼",
               "chat_notice": "質問票のチャットの知らせ", "compact": "会話を縮める", "stop": "セッションを終える"}
REQUIREMENTS_CHECK = ("要件と照らした結果も flow report で行に書いて"
                      "(手順: ~/.claude/skills/dev-flow/parallel/requirements.md)")
STOP_TEXT = "/exit"  # セッションを終える命令(会話は残るので、あとで続きから始められる)
COMPACT_TEXT = "/compact"  # セッションの窓に打つ命令(SendMessage では命令にならないので tmux で打つ)
STATE_NOTES = {"no_target": "宛先のセッションがいない。動いたら届ける", "retry": "届かなかった。少し待って送り直す",
               "due": "届けている", "busy": "相手が動いている。手を止めたら届ける", "expired": "古くなったので送らない",
               "gave_up": "何度送っても届かなかった"}


def where(project: str, topic: str, issue: object) -> str:
    return f"#{issue}" if isinstance(issue, int) and not isinstance(issue, bool) else topic


def approval_message(project: str, topic: str, draft: dict, merge: bool = False, route: object = None) -> str:
    label = DRAFT_KINDS.get(str(draft.get("kind")), "案")
    w = where(project, topic, draft.get("issue"))
    if draft.get("kind") == "issue_draft" and routes.label(route):
        return (f"board: {project} {w} の{label}「{draft.get('title', '')}」が「{routes.label(route)}」で承認された"
                f"(draft {draft['draft_id']})。{routes.instruction(route)}")
    tail = ""
    if draft.get("kind") == "pr_draft":
        tail = ("。マージまで頼まれた: CI が通ったらマージし、flow report で PR の URL を記録してください" if merge
                else "。マージはしない(PR を作るまで)。作ったら flow report で PR の URL を記録してください")
    return (f"board: {project} {w} の{label}「{draft.get('title', '')}」が承認された"
            f"(draft {draft['draft_id']})。記録の全文で GitHub に作ってください{tail}")


def instruction_message(text: str, key: str | None = None) -> str:
    """画面から送った指示。board から来たことと、返事の要点を記録に残すことを添える(画面の会話と報告の履歴に出すため)。
    指示の ID(key)があれば、会話への短い返事(flow speech --reply-to)で頼む。"""
    if key:
        return (f"board: ユーザーからの指示: {text}\n"
                f"(返事はいつもどおり書いたうえで、会話用の短い返事を flow speech --reply-to {key} \"<返事>\" で記録してください。"
                "1〜2 文・60 字以内、口調は flow persona があればそれに沿う。答え・今の状況・次に要ることを先に、"
                "確かめていないことを済んだと言わない。board の会話と報告の履歴に出ます)")
    return (f"board: ユーザーからの指示: {text}\n"
            f"(返事はいつもどおり書いたうえで、要点を flow report \"<1 行>\" で記録してください。board の報告の履歴に出ます)")


def slots_message(project: str, count: int, team: str = "dev") -> str:
    return (f"board: {project} の{teams.NAMES[team]}の同時に動かす子の数が {count} になった。空きがあれば、次の issue を選んで"
            f"子を始めて(選んだ理由は flow report で 1 行)。減った分は、いまの子が終わるのを待つ")


def _item(key: str, kind: str, to: str, text: str, at: float | None, auto: bool = False, **extra: object) -> dict:
    """送るもの 1 件。tmux_first: ユーザー本人の言葉・操作(窓に打って、本人の入力として届ける)。"""
    return {"key": key, "kind": kind, "to": to, "text": clean_text(text), "at": at, "auto": auto, **extra}


def _slots_team(x: dict) -> str:
    return x["team"] if x.get("team") in teams.TEAMS else "dev"


def _user_items(lines: list[dict], found: dict[str, dict], project: str, topic: str) -> list[dict]:
    drafts = {x["draft_id"]: x for x in lines if x.get("kind") in DRAFT_KINDS and isinstance(x.get("draft_id"), str)}
    last_slots = {_slots_team(x): x for x in lines if x.get("kind") == "slots" and x.get("deliver_id")}  # 班ごとの最後の 1 件
    out = []
    for x in lines:
        if not isinstance(x.get("deliver_id"), str) or not x["deliver_id"]:
            continue
        try:  # 壊れた 1 行(型の違う値・空の文)で、表と配達の全体を止めない
            item = _user_item(x, drafts, x is last_slots.get(_slots_team(x)), found, project, topic)
        except (ValueError, TypeError):
            continue
        if item is not None:
            out.append(item)
    return out


def _user_item(x: dict, drafts: dict, last_slots: bool, found: dict[str, dict], project: str,
               topic: str) -> dict | None:
    key, kind, at = x["deliver_id"], x.get("kind"), confirms.record_epoch(x)
    draft = drafts.get(x["draft_id"]) if isinstance(x.get("draft_id"), str) else None
    if kind == "instruct":
        body = str(x.get("text", ""))
        if not body.strip():
            return None  # 空の指示は送らない
        return _item(key, "instruction", "session", instruction_message(body, key), at, tmux_first=True)
    if kind == "answer" and str(x.get("ask_id")) in found:
        c = found[str(x["ask_id"])]
        if c["kind"] == "stuck":
            text = f"board: 詰まった「{c['text'][:QUESTION_IN_MESSAGE]}」への返事: {x.get('answer', '')}"
            return _item(key, "stuck_reply", "session", text, at, tmux_first=True)
        text = f"board: 確認 {c['id']} への回答: {x.get('answer', '')}。質問: {c['text'][:QUESTION_IN_MESSAGE]}"
        return _item(key, "answer", "asker", text, at, asker=c["who"], cwd=c.get("cwd"), tmux_first=True)
    if kind == "compact":
        return _item(key, "compact", "session", COMPACT_TEXT, at, tmux_only=True)
    if kind == "stop":
        return _item(key, "stop", "session", STOP_TEXT, at, tmux_only=True)
    if kind == "approve" and draft is not None:
        return _item(key, "approve", "hub", approval_message(project, topic, draft, bool(x.get("merge")), x.get("route")), at,
                     tmux_first=True)
    if kind == "revise" and draft is not None:
        cmd = "flow pr-draft" if draft["kind"] == "pr_draft" else "flow issue-draft"
        text = (f"board: {DRAFT_KINDS[draft['kind']]}「{draft.get('title', '')}」(draft {draft['draft_id']})を直して: "
                f"{x.get('text', '')}。直したら {cmd} で出し直して")
        return _item(key, "revise", "session", text, at, tmux_first=True)
    if kind == "slots" and last_slots and isinstance(x.get("max"), int) and not isinstance(x["max"], bool):
        return _item(key, "slots", "hub", slots_message(project, x["max"], _slots_team(x)), at)
    return None


def _notices(found: list[dict], project: str, topic: str, issue: object) -> list[dict]:
    """子の題材の PR 案・issue 案・詰まったを、hub へ 1 回知らせる(答えを待っているあいだだけ)。"""
    w = where(project, topic, issue)
    out = []
    # 詰まったは、子が先へ進んだ(段階・報告を書いた)ことで閉じても、答えが付くまでは知らせる。
    # 知らせは hub の手が空くのを待つので、そのあいだに子が書き足すと、届かないまま閉じてしまうため
    stucks = [c for c in found if c["kind"] == "stuck" and c["answer"] is None]
    for c in [*confirms.pending(found), *(c for c in stucks if c["closed"])]:
        if c["kind"] in DRAFT_KINDS:
            out.append(_item(f"notice:{c['id']}", "draft_notice", "hub", f"board: {project} {w} の {c['what']}が出た。確かめて。{REQUIREMENTS_CHECK}",
                             c["at"], auto=True))
        elif c["kind"] == "stuck":
            out.append(_item(f"notice:{c['id']}", "stuck_notice", "hub",
                             f"board: {project} {w} が詰まった: {c['text'][:QUESTION_IN_MESSAGE]}", c["at"], auto=True))
    return out


def test_request_message(project: str, topic: str, x: dict) -> str:
    w = where(project, topic, x.get("issue"))
    return (f"board: {project} {w} の仕様ができた。ルールと例を書いて凍結して(test-review スキル)。"
            f"作業ツリー: {x.get('worktree', '')} / spec: {x.get('spec', '')}。"
            f"凍結は ~/.claude/skills/dev-flow/parallel/freeze-cases.sh で行い、終わったら子へ SendMessage で知らせる")


def _test_requests(lines: list[dict], project: str, topic: str) -> list[dict]:
    """子の仕様ができたので、hub へテストケース(ルールと例)を頼む。1 件ごとに 1 回。
    同じ仕様の頼みが重なったら、いちばん新しいものだけを送る(届く前に頼み直しても、hub へ何度も届かない)。"""
    asked = [x for x in lines if x.get("kind") == "test_request" and isinstance(x.get("request_id"), str)]
    newest = {str(x.get("spec")): x for x in asked}  # 仕様ごとに、記録の後ろ(新しい)のもの
    return [_item(f"notice:{x['request_id']}", "test_request_notice", "hub", test_request_message(project, topic, x),
                  confirms.record_epoch(x), auto=True)
            for x in asked if newest[str(x.get("spec"))] is x]


def _chat_notices(chat_logs: dict[str, list[dict]] | None, now: float | None) -> list[dict]:
    """質問票のチャットで、返事の無いユーザーの質問(自動の知らせ)。その行のセッション、いなければ hub へ。"""
    if not chat_logs or now is None:
        return []
    out = []
    for sheet_topic, msgs in sorted(chat_logs.items()):
        for q in chats.unanswered(msgs, now):
            out.append(_item(f"chat:{sheet_topic}:{q['q']}:{q['id']}", "chat_notice", "session_or_hub",
                             chats.notice_text(sheet_topic, q), q["at"], auto=True))
    return out


def items(lines: list[dict], found: list[dict], project: str | None, topic: str, issue: object,
          is_hub: bool = False, chat_logs: dict[str, list[dict]] | None = None, now: float | None = None) -> list[dict]:
    """その題材の配達するもの(宛先はまだ決めない)。送った記録(sent)の結果を添える。"""
    if not project:
        return []
    by_id = {c["id"]: c for c in found}
    out = (_user_items(lines, by_id, project, topic)
           + ([] if is_hub else _notices(found, project, topic, issue) + _test_requests(lines, project, topic))
           + _chat_notices(chat_logs, now))
    for it in out:
        tries = [x for x in lines if x.get("kind") == "sent" and x.get("for") == it["key"]]
        it["delivered"] = any(x.get("delivered") for x in tries)
        it["tries"] = len(tries)
        last = tries[-1] if tries else None
        it["last_try"] = (last.get("sent_at") if isinstance((last or {}).get("sent_at"), (int, float))
                          else confirms.record_epoch(last) if last else None)
        it["error"] = last.get("error") if last and not last.get("delivered") else None
    return [it for it in out if not it["delivered"] and not _superseded(it, _last_success(lines, it["to"]))]


def _sent_epoch(x: dict) -> float | None:
    return x["sent_at"] if isinstance(x.get("sent_at"), (int, float)) else confirms.record_epoch(x)


def _last_success(lines: list[dict], to: str) -> float | None:
    """この題材で、同じ宛先(session / hub)へ最後に届いた時刻。asker は相手が確認ごとに違うので数えない。"""
    if to == "asker":
        return None
    times = [t for t in (_sent_epoch(x) for x in lines
                         if x.get("kind") == "sent" and x.get("delivered") and x.get("to") == to) if t is not None]
    return max(times, default=None)


def _superseded(it: dict, last_ok: float | None) -> bool:
    """諦めたものでも、そのあとこの題材で同じ宛先へ別のものが届いていれば、もう画面に出さない(届く道は戻っている)。"""
    return (it["tries"] >= MAX_TRIES and last_ok is not None and it["last_try"] is not None
            and last_ok > it["last_try"])


def _target(s: dict | None) -> dict | None:
    return {"name": s.get("name"), "tmux": s.get("tmux"), "state": s.get("state")} if s else None


def _asker(it: dict, live: list[dict]) -> dict | None:
    """確認を出したセッション: 記録のセッション ID と同じもの。ID が無い記録だけ、作業フォルダが 1 つに決まれば。"""
    if it.get("asker") and it["asker"] != "child":
        return next((s for s in live if s.get("session_id") == it["asker"]), None)
    same = [s for s in live if it.get("cwd") and s.get("cwd") == it["cwd"]]
    return same[0] if len(same) == 1 else None


def resolve(pending: list[dict], session: dict | None, hub: dict | None, live: list[dict], now: float) -> list[dict]:
    """宛先と、いまの状態(due: 送る / no_target / retry / busy / expired)を決める。"""
    out = []
    for it in pending:
        s = ({"session": session, "hub": hub, "session_or_hub": session or hub}.get(it["to"]) if it["to"] != "asker"
             else _asker(it, live))
        target = _target(s)
        wait = min(RETRY_BASE * 2 ** max(it["tries"] - 1, 0), RETRY_MAX)
        if it["at"] is None or now - it["at"] > HORIZON:
            state = "expired"
        elif it["tries"] >= MAX_TRIES:
            state = "gave_up"
        elif target is None:
            state = "no_target"
        elif it["tries"] and it["last_try"] is not None and now - it["last_try"] < wait:
            state = "retry"
        elif (it["auto"] or it.get("tmux_only")) and target["state"] == "working":  # 縮めるのは手が空いてから
            state = "busy"
        else:
            state = "due"
        failed = state in ("retry", "gave_up") and it["error"]
        note = f"{STATE_NOTES[state]}({it['error']})" if failed else STATE_NOTES[state]
        out.append({**it, "target": target, "state": state, "label": f"{KIND_LABELS[it['kind']]}: {note}"})
    return out


def _rows(board: dict):
    for tab in board.get("tabs", []):
        hub_row = (tab.get("hub") or {}).get("row")
        yield from ([hub_row] if hub_row else []) + list(tab.get("rows", []))


def due(board: dict, auto: bool = True) -> list[dict]:
    """いま送るもの。auto=False なら、ユーザーの操作だけ(自動の知らせは送らない)。"""
    return [{**x, "project": r["project"], "topic": r["topic"]} for r in _rows(board) for x in r.get("outbox", [])
            if x["state"] == "due" and (auto or not x["auto"])]

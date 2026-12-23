"""手を止めた子(純粋関数): 促しと、止まりの知らせを出すかどうか。会話の状態は持たず、毎回 記録とセッションから導く。"""
from __future__ import annotations

import confirms
import hub
import leads
import stages
from rows import Topic
from sessions import duration_text

NUDGE_TEXT = ("board: 手を止めたままになっている。続けられるなら続けて。ユーザーの判断が要るなら flow ask で聞いて。"
              "PM やリーダーの作業が要るなら flow stuck で記録して")
WAIT = 1800.0  # 促すまでの止まりの長さ(秒)の既定
USER_OPERATIONS = ("answer", "instruct", "revise")  # 子へ届くもの(案の承認は PM かリーダーへ届く)
AFTER_NUDGE = 600.0  # 促しが届いてから、変わらないとみなすまで(秒)


def waits_for_test_cases(lines: list[dict]) -> bool:
    """テストケースを頼んだあと、テストケース以外の段階へ進んでいない。"""
    asked = [i for i, x in enumerate(lines) if x.get("kind") == "test_request"]
    return bool(asked) and not any(x.get("kind") == "step" and x.get("stage") in stages.ORDER
                                   and x.get("stage") != "test_review" for x in lines[asked[-1] + 1:])


def waits_for_pr(found: list[dict], prs: list[dict]) -> bool:
    """PR の作業を待っている: 最後の PR 案が承認済みか、開いている PR がある。"""
    last = next((c for c in reversed(found) if c["kind"] == "pr_draft"), None)
    if any(str(p.get("state", "")).upper() == "OPEN" for p in prs):
        return True
    return bool(last and last["answer"] and last["answer"].get("approve"))


def has_new_answer(answers: list[dict], session: dict) -> bool:
    """止まりより後に届いた回答がある(今の回答の届け直しに任せる)。"""
    since = session.get("since")
    return since is not None and any(a["at"] > since for a in answers)


def has_new_operation(lines: list[dict], session: dict) -> bool:
    """止まりより後のユーザーの操作(答え・指示・直して)がある。子へ届けている最中なので、促しを重ねない。"""
    since = session.get("since")
    if since is None:
        return False
    times = (confirms.record_epoch(x) for x in lines if x.get("kind") in USER_OPERATIONS and x.get("deliver_id"))
    return any(t is not None and t >= int(since) for t in times)  # 記録の時刻は秒で切り捨て


def is_child_row(t: Topic) -> bool:
    """子の行か。hub・リーダーと、issue も記録も無い行(隣のフォルダで開いたユーザー自身のセッションなど)は違う。"""
    return t.key != hub.HUB_KEY and not leads.team_of_key(t.key) and (t.issue is not None or bool(t.records))


def is_target(t: Topic, stage: str, session: dict | None, found: list[dict], answers: list[dict]) -> bool:
    """促しと知らせを考える行か。"""
    lines = t.records
    if not is_child_row(t) or any(s.get("state") == "working" for s in t.sessions):  # 同じ作業ツリーの別のセッションも見る
        return False
    if stage == stages.DONE or not session or confirms.pending(found) or waits_for_test_cases(lines):
        return False
    if waits_for_pr(found, t.prs) or has_new_answer(answers, session) or has_new_operation(lines, session):
        return False
    return session.get("state") == "idle" and not session.get("permission") and not session.get("notice") \
        and not session.get("background")


def nudged_at(lines: list[dict]) -> float | None:
    """最後に促しが届いた時刻。sent_at は配達の回の始まりなので、届いた直後に書いた記録の時刻(ts)を使う。"""
    sent = (confirms.record_epoch(x) for x in reversed(lines)
            if x.get("kind") == "sent" and x.get("delivered") and str(x.get("for", "")).startswith("idle:"))
    return next((t for t in sent if t is not None), None)


def report_text(project: str, issue: object, topic: str, elapsed: str) -> str:
    where = f"#{issue}" if isinstance(issue, int) else topic
    return (f"board: {project} {where} の子が手を止めたまま({elapsed})。促したが変わらない。子を確かめて。"
            "終わっているなら閉じて")


def look(session: dict | None, lines: list[dict], now: float, wait: float = WAIT) -> dict | None:
    """この止まりに出すもの。
    nudge_at: 促しの時刻、report_at: 止まりの知らせの時刻(nudged: 促しが届いた時刻)。出さないものは None。
    alert: 行に知らせを出すか。elapsed: 止まってからの経過。"""
    if not session or session.get("since") is None:
        return None
    since = session["since"]
    elapsed = duration_text(int((now - since) // 60))
    n = nudged_at(lines)
    if n is not None and since <= n + AFTER_NUDGE:  # 同じ止まり(10 分の時点で作業中だったなら、新しい止まり)
        due = n + AFTER_NUDGE
        return {"since": since, "elapsed": elapsed, "nudge_at": None, "nudged": int(n),
                "report_at": due if now >= due else None, "alert": now >= due}
    return {"since": since, "elapsed": elapsed, "nudge_at": since + wait if now - since >= wait else None,
            "report_at": None, "alert": now - since >= wait + AFTER_NUDGE}

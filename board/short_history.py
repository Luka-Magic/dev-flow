"""一覧(GET /api/board)の返事で、完了した行の history を短くする(純粋関数)。

今日完了していない完了した行は、いちばん新しい 1 件と、いちばん新しい完了の記録だけを残す。
"""
from __future__ import annotations

from datetime import datetime

import compose
import rows

DONE_TEXT = "段階: 完了"


def _latest(items: list[dict]) -> dict | None:
    return max(items, key=lambda h: h["ts"], default=None)


def _local_date(stamp: object) -> str | None:
    """GitHub の時刻(UTC)のローカルの日付。無い・読めない値は None。"""
    if not isinstance(stamp, str):
        return None
    try:
        return datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone().date().isoformat()
    except (ValueError, OverflowError):
        return None


def _prs_by_issue(doc: dict) -> dict[int | None, list[dict]]:
    """PR を issue の番号ごとに分ける(番号の無いものは None)。行ごとに全部の PR を調べ直さないため。"""
    out: dict[int | None, list[dict]] = {}
    for p in doc.get("prs", []):
        out.setdefault(rows.pr_issue(p), []).append(p)
    return out


def _prs(row: dict, by_issue: dict[int | None, list[dict]], topics: set[tuple]) -> list[dict]:
    """この行の PR(compose._gather の結び付けに合わせる): issue 番号、番号が無ければブランチ名の題材か pr-<n>。"""
    if row["issue"] is not None:
        return by_issue.get(row["issue"], [])
    return [p for p in by_issue.get(None, []) if (
        compose.branch_topic(row["project"], p, topics) == row["topic"] or row["topic"] == f"pr-{p.get('number')}")]


def _done_today(row: dict, doc: dict, by_issue: dict, topics: set[tuple], today: str) -> bool:
    newest = _latest(row["history"])
    if newest is not None and newest["ts"][:10] == today:
        return True
    stamps = [p.get("mergedAt") for p in _prs(row, by_issue, topics)]
    if row["issue"] is not None:
        stamps += [i.get("closedAt") for i in doc.get("issues", []) if i.get("number") == row["issue"]]
    return any(_local_date(s) == today for s in stamps)


def _row(row: dict, doc: dict, by_issue: dict, topics: set[tuple], today: str) -> dict:
    if row["status"] != "done":
        return row
    if _done_today(row, doc, by_issue, topics, today):
        return row
    history = row["history"]
    newest = _latest(history)
    done = _latest([h for h in history if h["kind"] == "step" and h["text"] == DONE_TEXT])
    kept = [h for h in history if h is newest or h is done]
    if len(kept) == len(history):
        return row
    return {**row, "history": kept, "history_short": True}


def shorten(board: dict, data: dict) -> dict:
    """短くした新しい一覧を返す(board は書き換えない)。"""
    today = board["generated_at"][:10]
    topics = {(r["project"], r["topic"]) for tab in board["tabs"] for r in tab["rows"]}
    docs = {name: doc for name, doc in data.get("gh", {}).items() if isinstance(doc, dict)}
    prs = {name: _prs_by_issue(doc) for name, doc in docs.items()}
    tabs = [{**tab, "rows": [_row(r, docs.get(r["project"], {}), prs.get(r["project"], {}), topics, today)
                             for r in tab["rows"]]} for tab in board["tabs"]]
    return {**board, "tabs": tabs}

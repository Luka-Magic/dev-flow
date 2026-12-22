"""班のリーダー: 題材のキー・名前・題・動いているセッション(純粋関数)。

リーダーは PM(設定の hub)の下の、班ごとの hub。名前は PM の名前の末尾の -hub を 1 つ取り -<班>-lead を付けたもの。
記録のキーは _lead-<班>。PM の名前が分からないプロジェクトに、リーダーはいない。
"""
from __future__ import annotations

import re

import confirms
import hub
import teams

KEY_PREFIX = "_lead-"
HUB_SUFFIX = "-hub"
NUMBER_RE = re.compile(r"[0-9]{1,9}")
# リーダーの題材に入る記録のうち、リーダー本人が書いたものではないもの(PM の tell とユーザーの操作)
NOT_BY_LEAD = ("tell", "instruct", "answer", "approve", "revise", "compact", "stop", "slots")


def topic_of(team: str) -> str:
    return f"{KEY_PREFIX}{team}"


def team_of_key(key: object) -> str | None:
    """題材のキーがリーダーのものなら、その班。知らない班なら None。"""
    if not isinstance(key, str) or not key.startswith(KEY_PREFIX):
        return None
    team = key[len(KEY_PREFIX):]
    return team if team in teams.TEAMS else None


def name_of(hub_name: str | None, team: str) -> str | None:
    """PM の名前から決まるリーダーの名前。PM の名前が無ければ None。"""
    if not hub_name:
        return None
    return f"{hub_name.removesuffix(HUB_SUFFIX)}-{team}-lead"


def title_of(team: str) -> str:
    return f"{teams.NAMES[team]}のリーダー"


def names(hub_name: str | None) -> set[str]:
    """そのプロジェクトのリーダーになり得る名前の全部。"""
    return {n for team in teams.TEAMS if (n := name_of(hub_name, team))}


def sessions_of(hub_name: str | None, alive: list[dict]) -> dict[str, dict]:
    """{班: 動いているリーダーのセッション}。同じ名前が複数なら、hub と同じ選び方。"""
    return {team: found for team in teams.TEAMS
            if (found := hub.find_hub_session(name_of(hub_name, team), alive)) is not None}


def sent_epoch(line: dict) -> float | None:
    """送った記録の時刻。"""
    return line["sent_at"] if isinstance(line.get("sent_at"), (int, float)) else confirms.record_epoch(line)


def _shows_lead_ran(line: dict) -> bool:
    """リーダーが動いた跡: 本人が書いた記録か、本人へ届いた配達。"""
    if line.get("kind") == "sent":
        return bool(line.get("delivered")) and line.get("to") in ("lead", "session")
    return line.get("kind") not in NOT_BY_LEAD


def ran_at(lines: list[dict]) -> float | None:
    """リーダーが最後に動いた跡の時刻。跡が無ければ None。"""
    found = (sent_epoch(x) if x.get("kind") == "sent" else confirms.record_epoch(x)
             for x in lines if _shows_lead_ran(x))
    return max((t for t in found if t is not None), default=None)


def _prompted(team: str, hub_lines: list[dict], since: float | None) -> list[int]:
    """起動の促しで PM へ知らせ済みの issue。since(リーダーが動いた時刻)より前の知らせは数えない。"""
    prefix = f"lead:{team}:"
    out: set[int] = set()
    for x in hub_lines:
        key = str(x.get("redeliver", ""))
        at = sent_epoch(x)
        if x.get("kind") != "sent" or not key.startswith(prefix) or (since and at is not None and at < since):
            continue
        out.update(int(n) for n in key[len(prefix):].split(",") if NUMBER_RE.fullmatch(n))
    return sorted(out)


def told_state(team: str, hub_lines: list[dict], lead_lines: list[dict]) -> dict:
    """空きの知らせの済み具合: 起動の促しで知らせた issue と、リーダーへ最後に知らせた状態。"""
    prefix = f"slots:lead:{team}:"
    mine = [str(x["redeliver"]) for x in lead_lines
            if x.get("kind") == "sent" and str(x.get("redeliver", "")).startswith(prefix)]
    return {"lead_told": _prompted(team, hub_lines, ran_at(lead_lines)),
            "lead_last_told": mine[-1] if mine else None}

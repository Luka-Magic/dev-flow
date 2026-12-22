"""合成のテストに渡す見本(外への問い合わせの結果の形)。"""
from __future__ import annotations

NOW = 1_790_000_000.0  # 固定の現在時刻(エポック秒)


def inputs(**over) -> dict:
    base = {
        "now": NOW,
        "projects": {"demo": {"hub": "demo_hub", "path": "/work/demo"}},
        "records": {},
        "grill": {"topics": []},
        "gh": {},
        "sessions": [],
        "usage": [],
    }
    return {**base, **over}


def issue(number: int, title: str = "", state: str = "OPEN") -> dict:
    return {"number": number, "title": title or f"issue {number}", "state": state,
            "url": f"https://example.invalid/demo/issues/{number}"}


def pr(number: int, head: str, state: str = "OPEN", body: str = "") -> dict:
    return {"number": number, "title": f"PR {number}", "state": state, "headRefName": head, "body": body,
            "url": f"https://example.invalid/demo/pull/{number}", "statusCheckRollup": []}


def grill_topic(topic: str, state: str = "waiting", project: str | None = "demo", issue: int | None = None,
                kind: str | None = "計画", archived: bool = False) -> dict:
    return {"topic": topic, "title": f"title of {topic}", "kind": kind, "project": project, "issue": issue,
            "state": state, "open_round": 1 if state != "done" else None, "updated_at": ts(NOW - 60),  # 古いと返事待ちに「待ち」が付く
            "version": "1", "html_exists": True, "archived": archived, "error": None}


def step(stage: str, ts: str = "2026-09-01T10:00:00", **extra) -> dict:
    return {"ts": ts, "kind": "step", "stage": stage, **extra}


def report(text: str, ts: str = "2026-09-01T10:00:00", **extra) -> dict:
    return {"ts": ts, "kind": "report", "text": text, **extra}


def session(name: str, cwd: str, status: str = "idle", alive: bool = True, minutes_ago: float = 5,
            pane: str | None = None, waiting_for: str | None = None, sid: str | None = None) -> dict:
    doc = {"pid": 4242, "sessionId": sid or f"sid-{name}", "cwd": cwd, "name": name, "kind": "interactive",
           "status": status, "statusUpdatedAt": int((NOW - minutes_ago * 60) * 1000), "alive": alive,
           "tmux": f"demo:@1.%{abs(hash(name)) % 90 + 1}", "pane": pane}
    if waiting_for:
        doc["waitingFor"] = waiting_for
    return doc


def find_row(board: dict, project: str, topic: str) -> dict:
    for tab in board["tabs"]:
        for row in tab["rows"]:
            if row["project"] == project and row["topic"] == topic:
                return row
    raise AssertionError(f"row {project}/{topic} が無い: {[r['id'] for t in board['tabs'] for r in t['rows']]}")


def closed_port() -> int:
    """いま誰も待ち受けていないポート(つながらない相手の見本)。"""
    import socket

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def mask_ids(value):
    """配達の文に入る指示の ID(i-<12 桁>)を i-ID に替える(毎回変わるので、比べる前にそろえる)。"""
    import re
    if isinstance(value, str):
        return re.sub(r"\bi-[0-9a-f]{12}\b", "i-ID", value)
    if isinstance(value, (list, tuple)):
        return type(value)(mask_ids(v) for v in value)
    return value


def ts(epoch: float) -> str:
    """記録と質問票の時刻の書き方(ローカル時刻)。"""
    import time

    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(epoch))


CHILD_5 = "/work/demo/.claude/worktrees/5-export"


def child(status: str = "busy", minutes_ago: float = 60) -> dict:
    """#5 の子のセッション(busy = working)。"""
    return session("demo-5", CHILD_5, status=status, minutes_ago=minutes_ago)


def silent(seconds: float, sid: str = "sid-demo-5") -> dict:
    """会話記録の材料: 最後の出力から seconds 秒。"""
    return {sid: {"last_at": NOW - seconds, "turn_at": NOW - 3600, "doing": None, "doing_tool": None, "received": []}}


def five(**over) -> dict:
    """開いた #5 が 1 件ある demo の入力。"""
    base = {"records": {("demo", "5"): [step("implement", issue=5)]},
            "gh": {"demo": {"issues": [issue(5)], "prs": []}}}
    return inputs(**{**base, **over})


def iso(epoch: float) -> str:
    """GitHub の時刻の書き方(UTC)。"""
    import time

    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(epoch))


PR_9 = "https://github.com/o/r/pull/9"


def check(conclusion: str, seconds_ago: float | None = None, status: str = "COMPLETED") -> dict:
    """PR の検査 1 件。seconds_ago があれば completedAt を付ける。"""
    done = {} if seconds_ago is None else {"completedAt": iso(NOW - seconds_ago)}
    return {"status": status, "conclusion": conclusion, **done}


def with_pr(*checks: dict, state: str = "OPEN", **over) -> dict:
    """開いた #5 に PR #9 が付いた demo の入力。"""
    one = {**pr(9, "5-export", state=state), "url": PR_9, "statusCheckRollup": list(checks)}
    return five(**{"gh": {"demo": {"issues": [issue(5)], "prs": [one]}}, **over})

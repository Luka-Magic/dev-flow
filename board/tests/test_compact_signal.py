"""compact の合図(row["compact"]): 窓の「Compacting conversation」で running、会話記録の compact_boundary で done。"""
from __future__ import annotations

import json
from datetime import datetime

import activity
import compact
from test_activity import prompt, ts

PANE = "✻ Compacting conversation… (esc to interrupt)\n"


def boundary(m: int) -> dict:
    return {"type": "system", "subtype": "compact_boundary", "content": "Conversation compacted", "timestamp": ts(m),
            "compactMetadata": {"trigger": "auto", "durationMs": 50000}}


def at(m: int) -> float:
    return datetime.fromisoformat(ts(m)).timestamp()


def test_the_transcript_gives_the_last_done():
    lines = [json.dumps(d) for d in (prompt("a", 1), boundary(3), prompt("b", 4), boundary(9))]
    assert activity.parse(lines)["compact"] == {"state": "done", "at": compact.iso(at(9))}
    assert activity.parse([json.dumps(prompt("a", 1))])["compact"] is None


def test_running_while_the_window_shows_it_and_keeps_the_first_seen_time():
    tr = compact.Tracker()
    assert tr.signal("s1", PANE, None, at(5)) == {"state": "running", "at": compact.iso(at(5))}
    assert tr.signal("s1", PANE, None, at(6)) == {"state": "running", "at": compact.iso(at(5))}


def test_done_after_the_boundary_and_running_again_on_the_next_compact():
    tr = compact.Tracker()
    tr.signal("s1", PANE, None, at(5))
    done = {"state": "done", "at": compact.iso(at(6))}
    assert tr.signal("s1", "❯ ", done, at(7)) == done
    assert tr.signal("s1", PANE, done, at(20)) == {"state": "running", "at": compact.iso(at(20))}


def test_a_boundary_newer_than_the_start_wins_even_if_the_window_still_shows_it():
    tr = compact.Tracker()
    tr.signal("s1", PANE, None, at(5))
    done = {"state": "done", "at": compact.iso(at(6))}
    assert tr.signal("s1", PANE, done, at(6)) == done


def test_no_signal_without_either():
    assert compact.Tracker().signal("s1", "❯ ", None, at(1)) is None


def test_the_row_carries_it_but_not_the_hub_row():
    from samples import NOW, find_row, inputs, issue, session, step

    import compose

    sig = {"state": "running", "at": "2026-09-01T01:04:00+00:00"}
    act = {"last_at": NOW, "turn_at": NOW, "doing": None, "doing_tool": None, "received": [], "compact": sig}
    data = inputs(records={("demo", "7"): [step("implement", issue=7)]},
                  gh={"demo": {"issues": [issue(7)], "prs": []}},
                  sessions=[session("demo-7", "/work/demo/.claude/worktrees/7-export", status="busy")],
                  activity={"sid-demo-7": act})
    assert find_row(compose.compose(data), "demo", "7")["compact"] == sig

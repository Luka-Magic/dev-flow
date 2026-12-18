"""セッションの状態は英語の 1 単語: Working / Waiting 11m / Idle 11m(hub は Absent / Starting も)。時間は丸める。"""
from __future__ import annotations

import pytest
from samples import find_row, grill_topic, inputs, issue, session, step

import compose
import sessions


@pytest.mark.parametrize("minutes, text", [(0, "0m"), (45, "45m"), (59, "59m"), (60, "1h"), (986, "16h"),
                                           (1439, "23h"), (1440, "1d"), (4400, "3d")])
def test_long_waits_are_rounded_to_hours_and_days(minutes, text):
    assert sessions.duration_text(minutes) == text


def _row(**session_kw) -> dict:
    data = inputs(records={("demo", "7"): [step("implement", issue=7)]},
                  gh={"demo": {"issues": [issue(7)], "prs": []}},
                  sessions=[session("demo-7", "/work/demo/.claude/worktrees/7-export", **session_kw)])
    return find_row(compose.compose(data), "demo", "7")


def test_session_states_are_working_or_idle():
    assert (_row(status="busy")["session"]["state"], _row(status="busy")["session"]["label"]) == ("working", "Working")
    assert _row(status="idle", minutes_ago=986)["session"]["label"] == "Idle 16h"


def test_a_permission_prompt_is_shown_as_its_own_state():
    pane = "Bash command\n  rm -rf build\nDo you want to proceed?\n❯ 1. Yes\n  2. No\n"
    row = _row(status="waiting", minutes_ago=3, pane=pane, waiting_for="permission prompt")

    assert (row["session"]["state"], row["session"]["label"], row["waiting"]) == ("permission", "許可待ち", [])
    assert "窓で答える" in row["session"]["detail"]
    assert row["focus"] is None


def test_the_session_file_alone_tells_a_permission_prompt():
    row = _row(status="waiting", minutes_ago=3, waiting_for="permission prompt")

    assert row["session"]["state"] == "permission"


def test_a_running_pane_with_choices_on_screen_is_not_a_permission_prompt():
    pane = "❯ 1. Yes\n  2. No\n· Thinking… (esc to interrupt)\n"

    assert _row(status="busy", pane=pane)["session"]["state"] == "working"


def test_idle_session_with_something_waiting_for_the_user_says_waiting():
    data = inputs(records={("demo", "7"): [step("plan", issue=7)]},
                  gh={"demo": {"issues": [issue(7)], "prs": []}},
                  grill={"topics": [grill_topic("demo-7-export", issue=7)]},
                  sessions=[session("demo-7", "/work/demo/.claude/worktrees/7-export", minutes_ago=11)])

    row = find_row(compose.compose(data), "demo", "7")

    assert (row["session"]["state"], row["session"]["label"]) == ("waiting", "Waiting 11m")


def test_hub_line_uses_the_same_words():
    board = compose.compose(inputs(sessions=[session("demo_hub", "/work/demo", minutes_ago=120)]))

    assert board["tabs"][0]["hub"]["label"] == "Idle 2h"

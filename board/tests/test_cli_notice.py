"""Claude Code 自身の案内(Teach auto mode … / Don't show again)を、道具の許可待ちと取り違えない。"""
from __future__ import annotations

import liveness
import sessions

NOTICE = """  Teach auto mode about your environment?
  Auto mode works better when it knows your environment. Takes about a minute.

  ❯ 1. Yes
    2. Not now
    3. Don't show again

  enter to confirm · esc to cancel
"""
PERMISSION = """ Bash command
   rm -rf build
 Do you want to proceed?
 ❯ 1. Yes
   2. No, and tell Claude what to do differently (esc)
"""


def test_a_cli_notice_is_not_a_permission_prompt():
    assert sessions.cli_notice(NOTICE)
    assert not sessions.permission_prompt(NOTICE)


def test_a_real_permission_prompt_still_counts():
    assert not sessions.cli_notice(PERMISSION)
    assert sessions.permission_prompt(PERMISSION)


def test_the_view_keeps_its_state_and_says_a_notice_is_up():
    s = {"name": "x", "sessionId": "s1", "status": "idle", "pane": NOTICE}
    view = sessions.session_view(s, 0)
    assert view["permission"] is False and view["notice"] is True
    got = liveness.with_activity(view, None, 0)
    assert got["state"] == view["state"] != "permission"
    assert "案内" in got["detail"]


def test_a_notice_still_blocks_typing_into_the_window():
    assert sessions.pane_state(NOTICE) == "confirm"

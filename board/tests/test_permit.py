"""許可待ち・案内に外から答える(行の permit と POST /api/permit)。"""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from samples import NOW
from test_server import request

import permit
import sessions

RULE = "─" * 60
INPUT_BOX = f"{RULE}\n❯ \n{RULE}\n  ⏵⏵ auto mode on (shift+tab to cycle)\n"
PERMISSION = f"""  作業の途中の発言
{RULE}
 Bash command

   git push origin feat/x
   Push the branch

 Do you want to proceed?
 ❯ 1. Yes
   2. Yes, and don't ask again for git push commands in /work/demo
   3. No, and tell Claude what to do differently (esc)

 Esc to cancel · Tab to amend
{INPUT_BOX}"""
NOTICE = f"""  前の発言
{RULE}
  Teach auto mode about your environment?

  Auto mode works better when it knows your environment. Takes about a minute.

  ❯ 1. Yes
    2. Not now
    3. Don't show again

  enter to confirm · esc to cancel
{RULE}
❯ 書きかけ
{RULE}
"""


def test_reads_a_permission_prompt_block_options_and_persist():
    got = permit.read(PERMISSION)

    assert got["kind"] == "permission"
    assert got["options"] == ["Yes", "Yes, and don't ask again for git push commands in /work/demo",
                              "No, and tell Claude what to do differently (esc)"]
    assert got["persist"] == [2]
    assert got["text"].startswith("Bash command") and "git push origin feat/x" in got["text"]
    assert got["text"].endswith("Esc to cancel · Tab to amend")
    assert "作業の途中の発言" not in got["text"] and "auto mode" not in got["text"]
    assert got["enter"] is False


def test_reads_a_cli_notice_and_marks_dont_show_again_as_persist():
    got = permit.read(NOTICE)

    assert got["kind"] == "notice"
    assert got["options"] == ["Yes", "Not now", "Don't show again"]
    assert got["persist"] == [3]
    assert got["enter"] is True
    assert "書きかけ" not in got["text"]


@pytest.mark.parametrize("pane", [None, "", "> \n", "作業中 · esc to interrupt\n ❯ 1. Yes\n   2. No\n",
                                  f"{RULE}\n❯ 1. だけ\n{RULE}\n"])
def test_nothing_when_no_choices_are_waiting(pane):
    assert permit.read(pane) is None


def test_a_numbered_list_in_an_answer_is_not_a_dialog():
    """発言の中の 1. 2. の並びや、ユーザーの「❯ No …」の行は、確認の枠ではない(入力欄に数字を打たない)。"""
    pane = f"❯ No, use the other approach\n● Plan:\n  1. Fix parser\n  2. Add tests\n{INPUT_BOX}"
    assert permit.read(pane) is None
    no_cursor = f"{RULE}\n Do you want?\n  1. Yes\n  2. No\n\n Esc to cancel\n{INPUT_BOX}"
    assert permit.read(no_cursor) is None


def test_enter_is_decided_by_the_footer_only():
    pane = PERMISSION.replace("git push origin feat/x", 'echo "Enter to confirm"')
    assert permit.read(pane)["enter"] is False


@pytest.mark.parametrize("label", ["No, and\n      don't ask again", "Yes, and don\u2019t ask again", "Yes, trust this folder",
                                   "Yes, allow all edits", "Yes, add to allowlist"])
def test_anything_but_plain_yes_no_counts_as_persist(label):
    pane = PERMISSION.replace("2. Yes, and don't ask again for git push commands in /work/demo", f"2. {label}")
    got = permit.read(pane)
    assert got["persist"] == [2], got["options"]


def test_wrapped_option_lines_are_joined():
    pane = PERMISSION.replace("in /work/demo", "in\n      /work/demo")
    assert permit.read(pane)["options"][1] == "Yes, and don't ask again for git push commands in /work/demo"


def test_a_boxed_dialog_is_read():
    boxed = f"╭{'─' * 40}╮\n│ Bash command                 │\n│   ls                         │\n│ Do you want to proceed?      │\n" \
            f"│ ❯ 1. Yes                     │\n│   2. No                      │\n│ Esc to cancel                │\n╰{'─' * 40}╯\n"
    got = permit.read(boxed)
    assert got["options"] == ["Yes", "No"] and got["persist"] == []


def test_long_text_is_cut():
    body = "\n".join(f"   line {i} " + "x" * 80 for i in range(50))
    pane = f"{RULE}\n Bash command\n{body}\n Do you want to proceed?\n ❯ 1. Yes\n   2. No\n\n Esc to cancel\n{INPUT_BOX}"

    got = permit.read(pane)

    assert len(got["text"]) == permit.MAX_TEXT and got["text"].endswith("…")
    assert permit.public(got, "0" * 12)["truncated"] is True


def test_permission_id_follows_the_pending_tool_call():
    """答えたあと同じ文の確認が出直しても(board が間で窓を読まなくても)、呼び出しが新しいので別の印。"""
    t = permit.Tracker()
    first = t.signal("%5", "s1", PERMISSION, 100.0, "toolu_A")
    again = t.signal("%5", "s1", PERMISSION, 130.0, "toolu_A")
    assert first["permit_id"] == again["permit_id"] and permit.ID_RE.fullmatch(first["permit_id"])
    assert set(first) == {"permit_id", "kind", "text", "truncated", "options", "persist"}
    assert first["truncated"] is False

    assert t.signal("%5", "s1", PERMISSION, 131.0, "toolu_B")["permit_id"] != first["permit_id"]
    assert t.signal("%6", "s1", PERMISSION, 131.0, "toolu_A")["permit_id"] != first["permit_id"]
    assert t.current("%5", "s1", PERMISSION, "toolu_B")[0] != first["permit_id"]


def test_permission_without_a_known_tool_call_is_not_offered():
    t = permit.Tracker()
    assert t.signal("%5", "s1", PERMISSION, 100.0, None) is None
    assert t.current("%5", "s1", PERMISSION, None) is None


def test_notice_id_is_stable_while_shown_and_new_after_it_goes_away():
    t = permit.Tracker()
    first = t.signal("%5", "s1", NOTICE, 100.0)
    assert t.signal("%5", "s1", NOTICE, 130.0)["permit_id"] == first["permit_id"]
    assert t.signal("%5", "s1", "> \n", 140.0) is None
    assert t.signal("%5", "s1", NOTICE, 150.0)["permit_id"] != first["permit_id"]


def test_current_is_none_when_the_window_changed():
    t = permit.Tracker()
    shown = t.signal("%5", "s1", PERMISSION, 100.0, "toolu_A")

    assert t.current("%5", "s1", PERMISSION, "toolu_A")[0] == shown["permit_id"]
    assert t.current("%5", "s1", PERMISSION.replace("feat/x", "main"), "toolu_A") is None
    assert t.current("%5", "s1", "> \n", "toolu_A") is None


def test_sent_remembers_ids_for_a_while_and_a_limited_number():
    s = permit.Sent(keep=2, ttl=10)
    assert s.claim("a" * 12, 0) and not s.claim("a" * 12, 5) and s.has("a" * 12, 5)
    assert s.claim("a" * 12, 11)  # 時間が過ぎたら忘れる
    s.claim("b" * 12, 12)
    s.claim("c" * 12, 12)
    assert not s.has("a" * 12, 12)  # 古いものから押し出す
    s.release("c" * 12)
    assert s.claim("c" * 12, 12)


def test_session_view_and_row_carry_the_permit():
    t = permit.Tracker()
    shown = t.signal("%5", "s1", PERMISSION, 100.0, "toolu_A")
    view = sessions.session_view({"name": "x", "sessionId": "s1", "pane": PERMISSION, "permit": shown}, NOW)
    assert view["permit"] == shown


def test_tmux_sender_types_the_number_and_enter_only_when_asked():
    from deliver import TmuxSender
    calls = []
    sender = TmuxSender(runner=lambda cmd, **kw: calls.append(cmd) or SimpleNamespace(returncode=0, stderr=""))

    assert sender.send_choice("%5", 2, False).delivered
    assert sender.send_choice("%5", 1, True).delivered
    assert not sender.send_choice("%5", True, False).delivered and not sender.send_choice("x;y", 1, False).delivered
    assert calls == [["tmux", "send-keys", "-t", "%5", "2"], ["tmux", "send-keys", "-t", "%5", "1", "Enter"]]


# ---------------------------------------------------------------- POST /api/permit

def _show(app, pane_text: str) -> dict:
    """demo-5 の窓に確認を出す(集め役が読んだのと同じ形で、行に permit を載せる)。"""
    tracker = permit.Tracker()
    app.collector.permits = tracker
    app.collector.open_calls = lambda cwd, sid: app.calls
    s = next(x for x in app.collector.data["sessions"] if x["name"] == "demo-5")
    pane_id = sessions.tmux_target(s["tmux"])
    s["pane"] = pane_text
    app.calls = "toolu_A"
    s["permit"] = tracker.signal(pane_id, s["sessionId"], pane_text, NOW, app.calls)
    app.tmux.pane = pane_text
    return {"pane": pane_id, **s["permit"]}


def _post(base, **body):
    status, _, raw = request(base, "POST", "/api/permit", {"project": "demo", "topic": "5", **body})
    return status, json.loads(raw)


@pytest.mark.integration
def test_the_board_row_shows_the_permit(base, app):
    shown = _show(app, PERMISSION)
    board = json.loads(request(base, "GET", "/api/board")[2])
    row = next(r for t in board["tabs"] for r in t["rows"] if r["topic"] == "5")
    assert row["permit"]["permit_id"] == shown["permit_id"] and row["permit"]["persist"] == [2]


@pytest.mark.integration
def test_answer_types_the_number_once(base, app):
    shown = _show(app, PERMISSION)

    status, doc = _post(base, permit_id=shown["permit_id"], choice=1)
    again = _post(base, permit_id=shown["permit_id"], choice=1)

    assert (status, doc["ok"], doc["label"]) == (200, True, "Yes")
    assert app.tmux.sent == [(shown["pane"], ("choice", 1, False))]
    assert again[0] == 409 and again[1]["code"] == "already_sent"


@pytest.mark.integration
def test_a_new_tool_call_with_the_same_text_is_not_answered_by_an_old_id(base, app):
    shown = _show(app, PERMISSION)
    app.calls = "toolu_B"  # 答えられて、同じ文の確認が出直した(行はまだ前の読み)

    status, doc = _post(base, permit_id=shown["permit_id"], choice=1)

    assert (status, doc["code"]) == (409, "permit_changed") and app.tmux.sent == []


@pytest.mark.integration
def test_notice_answer_also_presses_enter(base, app):
    shown = _show(app, NOTICE)

    status, _ = _post(base, permit_id=shown["permit_id"], choice=2)

    assert status == 200 and app.tmux.sent == [(shown["pane"], ("choice", 2, True))]


@pytest.mark.integration
@pytest.mark.parametrize("pane, choice", [(PERMISSION, 2), (NOTICE, 3)])
def test_choices_that_change_settings_are_refused(base, app, pane, choice):
    shown = _show(app, pane)

    status, doc = _post(base, permit_id=shown["permit_id"], choice=choice)

    assert (status, doc["code"]) == (403, "persist_not_allowed") and app.tmux.sent == []


@pytest.mark.integration
def test_window_that_changed_before_typing_is_not_typed_into(base, app):
    shown = _show(app, PERMISSION)
    app.tmux.pane = PERMISSION.replace("feat/x", "main")

    status, doc = _post(base, permit_id=shown["permit_id"], choice=1)

    assert (status, doc["code"]) == (409, "permit_changed") and app.tmux.sent == []
    app.tmux.pane = PERMISSION
    assert _post(base, permit_id=shown["permit_id"], choice=1)[0] == 200  # 打っていないので、まだ答えられる


@pytest.mark.integration
@pytest.mark.parametrize("body, status, code", [
    ({"permit_id": "abc", "choice": 1}, 400, "bad_request"),
    ({"permit_id": "0" * 12, "choice": True}, 400, "bad_request"),
    ({"permit_id": "0" * 12, "choice": 1}, 409, "permit_changed"),
    ({"choice": 9}, 400, "bad_choice"),
])
def test_bad_requests_are_refused(base, app, body, status, code):
    shown = _show(app, PERMISSION)

    got = _post(base, **{"permit_id": shown["permit_id"], **body})

    assert (got[0], got[1]["code"]) == (status, code) and app.tmux.sent == []


@pytest.mark.integration
def test_other_origins_cannot_answer(base, app):
    import http.client
    shown = _show(app, PERMISSION)
    conn = http.client.HTTPConnection("127.0.0.1", base, timeout=5)
    body = json.dumps({"project": "demo", "topic": "5", "permit_id": shown["permit_id"], "choice": 1})
    conn.request("POST", "/api/permit", body, {"Content-Type": "application/json", "Origin": "http://evil.example"})

    assert conn.getresponse().status == 403 and app.tmux.sent == []

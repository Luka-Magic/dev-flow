"""hub の状態と「hub を始める」ボタン(判定は /api/board 側)。"""
from __future__ import annotations

import compose
from samples import inputs, session

PROJECT = {"path": "/work/demo", "hub": "demo_hub", "tmux_session": "demo", "hub_script": "/opt/bin/demo-hub.sh"}


def _hub(board: dict, project: str = "demo") -> dict:
    return next(t for t in board["tabs"] if t["project"] == project)["hub"]


def test_running_hub_is_shown_without_start_button():
    data = inputs(projects={"demo": PROJECT},
                  sessions=[session("demo_hub", "/work/demo", status="busy", sid="sid-hub")])

    hub = _hub(compose.compose(data))

    assert (hub["state"], hub["label"], hub["start"]) == ("working", "Working", None)
    assert hub["row"]["session"]["name"] == "demo_hub"
    assert hub["attach"] == {"command": "tmux attach -t demo", "window": "hub"}


def test_absent_hub_with_start_script_can_be_started():
    hub = _hub(compose.compose(inputs(projects={"demo": PROJECT})))

    assert (hub["state"], hub["label"]) == ("absent", "Absent")
    assert hub["start"] == {"label": "hub を始める", "enabled": True, "reason": None}


def test_absent_hub_without_script_or_command_shows_disabled_button_with_reason():
    conf = {k: v for k, v in PROJECT.items() if k != "hub_script"}

    hub = _hub(compose.compose(inputs(projects={"demo": conf})))

    assert hub["start"] == {"label": "hub を始める", "enabled": False, "reason": "起動スクリプトが無い"}


def test_hub_just_started_is_starting_and_cannot_be_pressed_again():
    from samples import NOW

    hub = _hub(compose.compose(inputs(projects={"demo": PROJECT}, starting={("demo", "hub"): NOW - 5})))

    assert (hub["state"], hub["label"]) == ("starting", "Starting")
    assert hub["start"] == {"label": "hub を始める", "enabled": False, "reason": "起動中"}


def test_hub_record_goes_to_hub_row_not_to_table():
    records = {("demo", "_hub"): [{"ts": "2026-09-01T10:00:00", "kind": "start", "what": "hub", "by": "board"}]}

    board = compose.compose(inputs(projects={"demo": PROJECT}, records=records))

    tab = board["tabs"][0]
    assert tab["rows"] == []
    assert tab["hub"]["row"]["history"][0]["text"] == "hub を始めた(board から)"


def test_refused_child_start_shows_the_first_line_of_the_reason_in_history():
    from samples import find_row, issue

    line = {"ts": "2026-09-01T10:00:00", "kind": "start", "what": "child", "by": "board", "ok": False, "code": 1,
            "arg": "53-column-width", "output_tail": "子の上限 3 を超えます。\nPR が出て…", "issue": 53}
    data = inputs(projects={"demo": PROJECT}, records={("demo", "53"): [line]},
                  gh={"demo": {"issues": [issue(53)], "prs": []}})

    text = find_row(compose.compose(data), "demo", "53")["history"][0]["text"]

    assert text == "子を始められなかった: 53-column-width(board から、子の上限 3 を超えます。)"


def test_other_sessions_in_the_project_root_are_noted_next_to_the_start_button():
    data = inputs(projects={"demo": PROJECT}, sessions=[session("demo-0d", "/work/demo"),
                                                       session("child", "/work/demo/.claude/worktrees/5-x")])

    hub = _hub(compose.compose(data))

    assert hub["start"]["enabled"] is True
    assert hub["note"] == "本体のフォルダで別の名前のセッションが動いている: demo-0d"


def test_hub_window_without_a_session_is_starting_and_says_when_a_confirm_waits():
    trust = " Yes, I trust this folder\n ❯ No, exit\n Enter to confirm · Esc to cancel\n"
    data = inputs(projects={"demo": PROJECT})

    waiting = _hub(compose.compose({**data, "hub_panes": {"demo": trust}}))
    booting = _hub(compose.compose({**data, "hub_panes": {"demo": "loading\n"}}))

    assert (waiting["label"], waiting["start"]["enabled"]) == ("Waiting for you", False)
    assert "tmux attach -t demo" in waiting["note"]
    assert (booting["label"], booting["start"]["enabled"]) == ("Starting", False)


def test_two_hubs_with_the_same_name_pick_the_one_in_tmux_and_say_so():
    outside = {**session("demo_hub", "/work/demo", sid="sid-a"), "tmux": None, "pid": 5001}
    in_tmux = {**session("demo_hub", "/work/demo", sid="sid-a"), "tmux": "demo:@5.%5", "pid": 5002}
    data = inputs(projects={"demo": PROJECT}, sessions=[outside, in_tmux])

    hub = _hub(compose.compose(data))

    assert hub["row"]["session"]["tmux"] == "%5"
    assert "2 つ動いて" in hub["note"]


# ---- #34 R8: tmux の外で動く hub に開き直し方を出す ----

OUTSIDE_NOTE = ("hub が tmux の外で動いています(縮める・言葉を打つが使えません)。その端末で /exit し、"
                "`{script}` で開き直すと tmux の窓 hub で開きます")


def _outside_hub(conf: dict) -> dict:
    outside = {**session("demo_hub", "/work/demo", sid="sid-a"), "tmux": None}
    return _hub(compose.compose(inputs(projects={"demo": conf}, sessions=[outside])))


def test_R8_1_a_hub_outside_tmux_shows_how_to_reopen_it():
    conf = {"path": "/work/demo", "hub": "demo_hub", "tmux_session": "demo",
            "hub_command": ["~/bin/dev-flow-board-hub.sh", "--model", "opus"]}

    assert _outside_hub(conf)["note"] == OUTSIDE_NOTE.format(script="~/bin/dev-flow-board-hub.sh --model opus")


def test_R8_2_without_a_script_in_the_config_the_repo_name_is_used():
    conf = {"path": "/work/demo", "hub": "demo_hub", "tmux_session": "demo", "repo": "Luka-Magic/dev-flow"}

    assert "~/bin/dev-flow-hub.sh" in _outside_hub(conf)["note"]


def test_R8_3_a_hub_inside_tmux_has_no_such_note():
    data = inputs(projects={"demo": PROJECT}, sessions=[session("demo_hub", "/work/demo", sid="sid-a")])

    assert "tmux の外" not in (_hub(compose.compose(data))["note"] or "")


def test_R8_4_two_hubs_keep_the_duplicate_note_even_if_one_is_outside_tmux():
    outside = {**session("demo_hub", "/work/demo", sid="sid-a"), "tmux": None, "pid": 5001}
    in_tmux = {**session("demo_hub", "/work/demo", sid="sid-a"), "tmux": "demo:@5.%5", "pid": 5002}
    both_outside = {**outside, "pid": 5003}

    for pair in ([outside, in_tmux], [outside, both_outside]):
        note = _hub(compose.compose(inputs(projects={"demo": PROJECT}, sessions=pair)))["note"]
        assert "2 つ動いて" in note and "tmux の外" not in note

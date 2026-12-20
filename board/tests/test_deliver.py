"""R8 指示の配達: 画面は記録に書き、配達係が配達係(claude -p)→ tmux の順で届けて、結果を記録に残す。"""
from __future__ import annotations

from pathlib import Path

import outbox
from samples import mask_ids
from deliver import clean_text
import pytest
from fakes import FakeCourier, FakeTmux
from test_server import deliver_now

import actions
import records
import sessions

CONFIRM_PANE = "Do you want to proceed?\n❯ 1. Yes\n  2. No\n"


def _send(app, root: Path, text: str, courier, tmux) -> dict:
    """指示を記録に書き、配達係を 1 回まわして、その結果を返す。"""
    app.courier, app.tmux = courier, tmux
    actions.instruct(root, "demo", "5", text)
    deliver_now(app)
    last = records.read(root, "demo", "5")[-1]
    assert last["kind"] == "sent"
    return {k: last[k] for k in ("delivered", "via", "error")}


def _pane(app) -> str:
    return sessions.tmux_target(next(s for s in app.collector.data["sessions"] if s["name"] == "demo-5")["tmux"])


@pytest.mark.integration
def test_user_words_are_typed_into_the_window_first(app, board_root: Path):
    """ユーザーの言葉は tmux で窓に打つ(SendMessage で届くと、受け手は別のセッションの依頼として扱い、承認にならない)。"""
    courier, tmux = FakeCourier(ok=True), FakeTmux()

    result = _send(app, board_root, "テストを先に直して", courier, tmux)

    assert result == {"delivered": True, "via": "tmux", "error": None}
    assert mask_ids(tmux.sent) == [(_pane(app), clean_text(outbox.instruction_message("テストを先に直して", "i-ID")))]
    assert courier.sent == []
    entry = records.read(board_root, "demo", "5")[-1]
    assert (entry["kind"], mask_ids(entry["text"]), entry["via"]) == ("sent", clean_text(outbox.instruction_message("テストを先に直して", "i-ID")), "tmux")


@pytest.mark.integration
def test_window_with_confirmation_choices_gets_user_words_by_courier(app, board_root: Path):
    """確認の選択肢が出ている窓には打たない(選択肢を選んでしまう)。そのときは配達係で届ける。"""
    courier, tmux = FakeCourier(ok=True), FakeTmux(pane=CONFIRM_PANE)

    result = _send(app, board_root, "続けて", courier, tmux)

    assert result == {"delivered": True, "via": "courier", "error": None}
    assert mask_ids(tmux.sent) == []
    assert mask_ids(courier.sent) == [("demo-5", clean_text(outbox.instruction_message("続けて", "i-ID")))]


@pytest.mark.integration
def test_confirm_window_and_courier_failure_is_recorded_as_not_delivered(app, board_root: Path):
    courier, tmux = FakeCourier(ok=False, error="配達係: 宛先が見つからない"), FakeTmux(pane=CONFIRM_PANE)

    result = _send(app, board_root, "続けて", courier, tmux)

    assert result["delivered"] is False and result["via"] is None
    assert "確認の選択肢が出ているので tmux では送らない" in result["error"]
    assert "配達係: 宛先が見つからない" in result["error"]
    assert mask_ids(tmux.sent) == []
    entry = records.read(board_root, "demo", "5")[-1]
    assert entry["kind"] == "sent" and entry["delivered"] is False


def test_tmux_first_falls_back_to_courier_without_a_pane():
    from deliver import deliver
    courier, tmux = FakeCourier(ok=True), FakeTmux()

    result = deliver({"name": "demo-5", "tmux": None}, "続けて", courier, tmux, tmux_first=True)

    assert (result.delivered, result.via) == (True, "courier")
    assert tmux.sent == [] and courier.sent == [("demo-5", "続けて")]


def test_board_notices_still_go_by_courier_first():
    from deliver import deliver
    courier, tmux = FakeCourier(ok=True), FakeTmux()

    result = deliver({"name": "demo_hub", "tmux": "%59"}, "board: demo #5 の PR 案が出た", courier, tmux)

    assert result.via == "courier" and tmux.sent == []


def test_user_items_are_marked_tmux_first_and_notices_are_not():
    import redeliver
    calls = []
    acts = [{"key": k, "kind": kind, "to": "session", "text": "x", "target": {"name": "demo-5", "tmux": "%59"},
             "project": "demo", "topic": "5", "record": {"for": k}, **extra}
            for k, kind, extra in [("i-1", "instruction", {"tmux_first": True}), ("n-1", "page", {})]]

    redeliver.send_all(acts, 0.0, send=lambda target, text, **kw: calls.append(kw) or {"delivered": True, "via": "x", "error": None},
                       record=lambda *a: None)

    assert calls == [{"tmux_first": True}, {}]


def test_courier_reads_delivered_line_from_claude_output():
    import subprocess

    import deliver

    calls = []

    def runner(cmd, **kw):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout="探しました\nDELIVERED\n", stderr="")

    def failing(cmd, **kw):
        return subprocess.CompletedProcess(cmd, 0, stdout="FAILED: 宛先が無い\n", stderr="")

    assert deliver.Courier(runner=runner, claude="claude-fake").send("demo-5", "a\nb") == deliver.Result(True, "courier", None)
    assert calls[0][:2] == ["claude-fake", "-p"] and "a b" in calls[0][2] and "「demo-5」" in calls[0][2]
    assert deliver.Courier(runner=failing).send("x", "y").error == "配達係: 宛先が無い"


def test_tmux_text_starting_with_dash_is_not_an_option():
    import subprocess

    import deliver

    calls = []

    def runner(cmd, **kw):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    deliver.TmuxSender(runner=runner).send("%7", "-X cancel")

    assert calls[0] == ["tmux", "send-keys", "-t", "%7", "-l", "--", "-X cancel"]
    assert deliver.TmuxSender(runner=runner).send("%7:evil", "a").delivered is False


def test_courier_uses_sonnet_by_default_and_can_be_changed(monkeypatch):
    import deliver

    monkeypatch.delenv("BOARD_COURIER_MODEL", raising=False)
    default = deliver.Courier(claude="claude-fake").command("demo-5", "a")
    chosen = deliver.Courier(claude="claude-fake", model="haiku").command("demo-5", "a")
    monkeypatch.setenv("BOARD_COURIER_MODEL", "opus")
    by_env = deliver.Courier(claude="claude-fake").command("demo-5", "a")

    assert "--model=sonnet" in default
    assert "--model=haiku" in chosen
    assert "--model=opus" in by_env
    assert default[:2] == ["claude-fake", "-p"] and "--allowedTools" in default
    # 使える道具そのものを 2 つに絞り、MCP も読ませない
    assert default[default.index("--tools") + 1] == "ListAgents,SendMessage" and "--strict-mcp-config" in default


def test_courier_model_order_and_bad_values_fall_back(monkeypatch):
    import deliver

    monkeypatch.delenv("BOARD_COURIER_MODEL", raising=False)
    assert deliver.resolve_model(None, {"courier_model": "haiku"}) == "haiku"
    monkeypatch.setenv("BOARD_COURIER_MODEL", "opus")
    assert deliver.resolve_model(None, {"courier_model": "haiku"}) == "opus"
    monkeypatch.setenv("BOARD_COURIER_MODEL", "   ")
    assert deliver.resolve_model(None, {"courier_model": "--dangerous"}) == "sonnet"
    assert deliver.resolve_model("-x") == "sonnet"


def test_control_characters_are_not_typed_into_a_window():
    from deliver import clean_text

    assert clean_text("止めて\x1b[2J\x03 続けて\x00") == "止めて[2J 続けて"



def test_tmux_only_items_are_sent_without_the_courier():
    import redeliver
    calls = []
    act = {"key": "c-1", "kind": "compact", "to": "session", "text": "/compact", "tmux_only": True,
           "target": {"name": "demo-5", "tmux": "%59"}, "project": "demo", "topic": "5", "record": {"for": "c-1"}}

    redeliver.send_all([act], 0.0, send=lambda target, text, **kw: calls.append(kw) or {"delivered": True, "via": "tmux", "error": None},
                       record=lambda *a: None)

    assert calls == [{"tmux_only": True}]


def test_tmux_first_does_not_type_into_a_window_that_is_not_claude():
    """素のシェルや使い回された番号の窓に打つと、文がコマンドとして動く。そのときは配達係で送る。"""
    from deliver import deliver
    courier, tmux = FakeCourier(ok=True), FakeTmux(pane="$ \n", command="bash")

    result = deliver({"name": "demo-5", "tmux": "%59"}, "続けて; rm -rf x", courier, tmux, tmux_first=True)

    assert (result.delivered, result.via) == (True, "courier") and tmux.sent == []


def test_tmux_first_does_not_type_when_the_window_cannot_be_read():
    from deliver import deliver
    courier, tmux = FakeCourier(ok=False, error="配達係: 宛先が見つからない"), FakeTmux(pane="")

    result = deliver({"name": "demo-5", "tmux": "%59"}, "続けて", courier, tmux, tmux_first=True)

    assert result.delivered is False and tmux.sent == []
    assert "窓の表示が読めない" in result.error


def test_typed_text_whose_enter_failed_is_not_sent_again_by_courier():
    """文字だけ打てて Enter が通らなかったら、文は窓に残っている。配達係で重ねて送らない。"""
    from deliver import Result, deliver

    class HalfTmux(FakeTmux):
        def send(self, target, text):
            self.sent.append((target, text))
            return Result(False, "tmux", "tmux: 文字は打ったが Enter が通らない: x")

    courier, tmux = FakeCourier(ok=True), HalfTmux()

    result = deliver({"name": "demo-5", "tmux": "%59"}, "続けて", courier, tmux, tmux_first=True)

    assert result.delivered is False and "Enter が通らない" in result.error
    assert courier.sent == []


def test_pane_command_reads_tmux_current_command():
    from types import SimpleNamespace
    from deliver import CLAUDE_COMMAND_RE, TmuxSender
    calls = []
    sender = TmuxSender(runner=lambda cmd, **kw: calls.append(cmd) or SimpleNamespace(returncode=0, stdout="claude\n"))

    assert sender.pane_command("%59") == "claude"
    assert calls == [["tmux", "display-message", "-p", "-t", "%59", "#{pane_current_command}"]]
    assert sender.pane_command("bad;target") == ""
    assert CLAUDE_COMMAND_RE.fullmatch("2.1.30") and not CLAUDE_COMMAND_RE.fullmatch("bash")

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
def test_r8_courier_failure_falls_back_to_tmux_and_send_is_recorded(app, board_root: Path):
    courier, tmux = FakeCourier(ok=False), FakeTmux()

    result = _send(app, board_root, "テストを先に直して", courier, tmux)

    assert result == {"delivered": True, "via": "tmux", "error": None}
    assert mask_ids(tmux.sent) == [(_pane(app), clean_text(outbox.instruction_message("テストを先に直して", "i-ID")))]
    entry = records.read(board_root, "demo", "5")[-1]
    assert (entry["kind"], mask_ids(entry["text"]), entry["via"]) == ("sent", clean_text(outbox.instruction_message("テストを先に直して", "i-ID")), "tmux")


@pytest.mark.integration
def test_r8_window_with_confirmation_choices_is_not_typed_into(app, board_root: Path):
    courier, tmux = FakeCourier(ok=False, error="配達係: 宛先が見つからない"), FakeTmux(pane=CONFIRM_PANE)

    result = _send(app, board_root, "続けて", courier, tmux)

    assert result["delivered"] is False
    assert result["via"] is None
    assert "確認の選択肢が出ているので tmux では送らない" in result["error"]
    assert mask_ids(tmux.sent) == []
    entry = records.read(board_root, "demo", "5")[-1]
    assert entry["kind"] == "sent" and entry["delivered"] is False


@pytest.mark.integration
def test_r8_courier_success_is_used_first(app, board_root: Path):
    courier, tmux = FakeCourier(ok=True), FakeTmux()

    result = _send(app, board_root, "README も直して", courier, tmux)

    assert result == {"delivered": True, "via": "courier", "error": None}
    assert mask_ids(courier.sent) == [("demo-5", clean_text(outbox.instruction_message("README も直して", "i-ID")))]
    assert mask_ids(tmux.sent) == []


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

"""hub-session.py を tmux の決まった窓で起動する(#34)。凍結した例 R1-1〜R9-3 を 1 例 1 テスト以上で確かめる。"""
from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path

_PATH = Path(__file__).resolve().parents[2] / "dev-flow" / "parallel" / "hub-session.py"
_spec = importlib.util.spec_from_file_location("hub_session_tmux", _PATH)
hs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(hs)

NAME = "dev-flow-board-hub"
SESSION = "dev-flow-board"
CWD = Path("/w/dev-flow")


def _bin(tmp_path: Path, **scripts: str) -> Path:
    d = tmp_path / "bin"
    d.mkdir(exist_ok=True)
    for fname, body in scripts.items():
        (d / f"{fname}-parallel.sh").write_text(body, encoding="utf-8")
    return d


# ---- R6 セッション名 ----

def test_R6_1_env_var_wins_over_a_matching_script(tmp_path: Path):
    bin_dir = _bin(tmp_path, a="export PARALLEL_ROOT=/w/dev-flow\nexport PARALLEL_SESSION=y\n")

    assert hs.session_name(CWD, {"PARALLEL_SESSION": "x"}, bin_dir) == "x"


def test_R6_2_script_whose_root_matches_the_cwd_gives_its_session(tmp_path: Path):
    bin_dir = _bin(tmp_path, a="export PARALLEL_ROOT=$HOME/w/dev-flow\nexport PARALLEL_SESSION=dev-flow-board\n")
    env = {"HOME": str(tmp_path)}

    assert hs.session_name(tmp_path / "w" / "dev-flow", env, bin_dir) == "dev-flow-board"


def test_R6_3_script_for_another_folder_is_not_used(tmp_path: Path):
    bin_dir = _bin(tmp_path, b="export PARALLEL_ROOT=$HOME/other\nexport PARALLEL_SESSION=other-session\n")

    assert hs.session_name(CWD, {"HOME": str(tmp_path)}, bin_dir) == "dev-flow"


def test_R6_4_without_anything_the_folder_name_is_used(tmp_path: Path):
    assert hs.session_name(CWD, {"HOME": str(tmp_path)}, tmp_path / "no-bin") == "dev-flow"


# ---- 共通の部品 ----

def _live(home: Path, name: str, pid: int, tmux: str | None = None) -> None:
    d = home / "sessions"
    d.mkdir(parents=True, exist_ok=True)
    data = {"pid": pid, "sessionId": "live", "name": name, **({"tmux": tmux} if tmux else {})}
    (d / f"{pid}.json").write_text(json.dumps(data), encoding="utf-8")


def _transcript(home: Path, sid: str, mtime: float, title: str = NAME) -> None:
    d = hs.project_dir(home, CWD)
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"{sid}.jsonl"
    p.write_text(json.dumps({"type": "custom-title", "customTitle": title, "sessionId": sid}) + "\n", encoding="utf-8")
    os.utime(p, (mtime, mtime))


def _plan(home: Path, args: list[str] | None = None, *, others: tuple[Path, ...] = (), tmux=None,
          interactive: bool = False, env: dict | None = None, window_of=None):
    return hs.plan(NAME, args or [], home, CWD, others=others, session=SESSION,
                   tmux=tmux or hs.TmuxState(), interactive=interactive, env=env or {},
                   **({"window_of": window_of} if window_of else {}))


def _starts_claude(p) -> bool:
    return any(c[0] == "claude" for c in p.commands)


def _verbs(p) -> list[str]:
    return [c[1] for c in p.commands if c[0] == "tmux"]


IN_HUB = hs.TmuxState(here=(SESSION, "hub"), session_exists=True, hub_panes=("zsh",))
CREATORS = {"new-session", "new-window", "respawn-window"}


# ---- R1 すでに動いている hub は新しく起動しない ----

def test_R1_1_a_terminal_is_moved_to_the_running_hub_window(tmp_path: Path):
    _live(tmp_path, NAME, os.getpid(), tmux=f"{SESSION}:@5.%5")

    p = _plan(tmp_path, interactive=True)

    assert not _starts_claude(p)
    assert p.commands[-1][-3:] in (("attach-session", "-t", f"={SESSION}"), ("switch-client", "-t", f"={SESSION}"))


def test_R1_2_without_a_terminal_it_says_where_and_stops(tmp_path: Path):
    _live(tmp_path, NAME, os.getpid(), tmux=f"{SESSION}:@5.%5")

    p = _plan(tmp_path, interactive=False, window_of=lambda where: f"{SESSION}:hub" if where == f"{SESSION}:@5.%5" else None)

    assert p.code == 3
    assert f"{SESSION}:hub" in p.note
    assert not _starts_claude(p)


def test_R1_3_a_hub_in_another_config_dir_names_that_dir(tmp_path: Path):
    mine, other = tmp_path / ".claude-pixel-agents", tmp_path / ".claude"
    _live(other, NAME, os.getpid(), tmux=f"{SESSION}:@5.%5")

    p = _plan(mine, others=(other,), interactive=False)

    assert p.code == 3
    assert str(other) in p.note
    assert not _starts_claude(p)


def test_R1_4_new_does_not_start_when_one_is_running(tmp_path: Path):
    _live(tmp_path, NAME, os.getpid(), tmux=f"{SESSION}:@5.%5")

    p = _plan(tmp_path, ["--new"], interactive=False)

    assert p.code == 3
    assert not _starts_claude(p)


# ---- R2 会話が別の設定フォルダにだけあるときは止める ----

def test_R2_1_a_conversation_only_elsewhere_stops_and_shows_the_config_dir(tmp_path: Path):
    mine, other = tmp_path / ".claude-pixel-agents", tmp_path / ".claude"
    _transcript(other, "bbb", 100)

    p = _plan(mine, others=(other,))

    assert p.code == 5
    assert f"CLAUDE_CONFIG_DIR={other} " in p.note
    assert p.commands == ()


def test_R2_2_with_several_other_dirs_the_one_with_the_newest_conversation_is_shown(tmp_path: Path):
    mine, old, newer = tmp_path / ".claude-x", tmp_path / ".claude", tmp_path / ".claude-b"
    _transcript(old, "old", 100)
    _transcript(newer, "new", 200)

    p = _plan(mine, others=(old, newer))

    assert p.code == 5
    assert f"CLAUDE_CONFIG_DIR={newer} " in p.note
    assert f"CLAUDE_CONFIG_DIR={old} " not in p.note  # .claude は .claude-b の接頭辞なので、区切りまで含めて見る


def test_R2_3_new_starts_fresh_even_if_only_elsewhere(tmp_path: Path):
    mine, other = tmp_path / ".claude-x", tmp_path / ".claude"
    _transcript(other, "bbb", 100)

    p = _plan(mine, ["--new"], others=(other,), tmux=IN_HUB)

    assert p.code != 5
    assert ("claude", "--name", NAME) in p.commands


def test_R2_4_a_conversation_in_the_current_dir_is_continued(tmp_path: Path):
    mine, other = tmp_path / ".claude-x", tmp_path / ".claude"
    _transcript(mine, "aaa", 100)
    _transcript(other, "bbb", 500)

    p = _plan(mine, others=(other,), tmux=IN_HUB)

    assert p.code != 5
    assert ("claude", "--resume", "aaa") in p.commands


def test_R2_5_without_any_conversation_a_new_one_starts(tmp_path: Path):
    p = _plan(tmp_path / ".claude-x", others=(tmp_path / ".claude",), tmux=IN_HUB)

    assert ("claude", "--name", NAME) in p.commands


# ---- R3 窓 hub の中ではその場で起動する ----

def test_R3_1_inside_the_hub_window_it_starts_in_place(tmp_path: Path):
    _transcript(tmp_path, "aaa", 100)

    p = _plan(tmp_path, tmux=IN_HUB)

    assert not CREATORS & set(_verbs(p))
    assert p.commands == (("claude", "--resume", "aaa"),)
    assert p.exec_last is True


def test_R3_2_another_window_of_the_same_session_does_not_start_in_place(tmp_path: Path):
    tmux = hs.TmuxState(here=(SESSION, "10"), session_exists=True, hub_panes=("bash",))

    p = _plan(tmp_path, tmux=tmux)

    assert p.commands[0] != ("claude", "--name", NAME)
    assert "respawn-window" in _verbs(p)


def test_R3_3_a_window_named_hub_of_another_session_does_not_count(tmp_path: Path):
    tmux = hs.TmuxState(here=("pixel-agents", "hub"), session_exists=True, hub_panes=None)

    p = _plan(tmp_path, tmux=tmux)

    assert p.commands[0][:5] == ("tmux", "new-window", "-d", "-t", f"={SESSION}:")


# ---- R4 窓 hub の外では、窓 hub を用意してそこで起動する ----

def test_R4_1_a_missing_session_is_created_with_the_hub_window(tmp_path: Path):
    p = _plan(tmp_path, tmux=hs.TmuxState(here=None, session_exists=False))

    create = p.commands[0]
    assert create[:7] == ("tmux", "new-session", "-d", "-s", SESSION, "-n", "hub")
    assert create[-3:] == ("claude", "--name", NAME)


def test_R4_2_a_missing_hub_window_is_created_in_the_existing_session(tmp_path: Path):
    p = _plan(tmp_path, tmux=hs.TmuxState(here=None, session_exists=True, hub_panes=None))

    assert p.commands[0][:7] == ("tmux", "new-window", "-d", "-t", f"={SESSION}:", "-n", "hub")


def test_R4_3_a_hub_window_with_only_shells_is_respawned(tmp_path: Path):
    p = _plan(tmp_path, tmux=hs.TmuxState(here=None, session_exists=True, hub_panes=("bash", "zsh")))

    assert p.commands[0][:4] == ("tmux", "respawn-window", "-k", "-t")
    assert p.commands[0][4] == f"={SESSION}:=hub"


def test_R4_4_a_busy_hub_window_is_left_alone(tmp_path: Path):
    p = _plan(tmp_path, tmux=hs.TmuxState(here=None, session_exists=True, hub_panes=("node", "bash")))

    assert p.code == 4
    assert f"{SESSION}:hub" in p.note and "node" in p.note
    assert p.commands == ()


def _flag_values(cmd: tuple[str, ...], flag: str) -> list[str]:
    return [cmd[i + 1] for i, a in enumerate(cmd[:-1]) if a == flag]


OUT_NEW = hs.TmuxState(here=None, session_exists=False)


def test_R4_5_cwd_and_the_relevant_environment_are_passed_explicitly(tmp_path: Path):
    env = {"CLAUDE_CONFIG_DIR": "/c", "PARALLEL_ROOT": "/w/dev-flow", "PARALLEL_SESSION": SESSION, "FOO": "1"}

    cmd = _plan(tmp_path, tmux=OUT_NEW, env=env).commands[0]

    assert _flag_values(cmd, "-c") == ["/w/dev-flow"]
    assert sorted(_flag_values(cmd, "-e")) == ["CLAUDE_CONFIG_DIR=/c", f"PARALLEL_ROOT=/w/dev-flow",
                                               f"PARALLEL_SESSION={SESSION}"]
    assert not any("FOO" in a for a in cmd)


def test_R4_6_variables_that_are_not_set_are_not_passed(tmp_path: Path):
    cmd = _plan(tmp_path, tmux=OUT_NEW, env={"CLAUDE_CONFIG_DIR": "/c"}).commands[0]

    assert not any("CLAUDE_HOME=" in a for a in cmd)


def test_R4_7_arguments_for_claude_are_passed_through(tmp_path: Path):
    cmd = _plan(tmp_path, ["--model", "opus"], tmux=OUT_NEW).commands[0]

    assert cmd[-5:] == ("claude", "--name", NAME, "--model", "opus")


# ---- R5 起動したあとの画面の移動 ----

MOVES = {"switch-client", "attach-session"}


def test_R5_1_from_inside_tmux_the_client_is_switched_to_the_hub_window(tmp_path: Path):
    tmux = hs.TmuxState(here=(SESSION, "10"), session_exists=True, hub_panes=None)

    p = _plan(tmp_path, tmux=tmux, interactive=True)

    assert p.commands[-1] == ("tmux", "switch-client", "-t", f"={SESSION}:=hub")
    assert p.exec_last is True


def test_R5_2_from_outside_tmux_the_session_is_attached_after_selecting_the_hub_window(tmp_path: Path):
    p = _plan(tmp_path, tmux=OUT_NEW, interactive=True)

    assert p.commands[-1] == ("tmux", "attach-session", "-t", f"={SESSION}")
    assert ("tmux", "select-window", "-t", f"={SESSION}:=hub") in p.commands
    assert p.commands.index(("tmux", "select-window", "-t", f"={SESSION}:=hub")) < len(p.commands) - 1
    assert p.exec_last is True


def test_R5_3_without_a_terminal_it_only_says_where_and_ends_with_0(tmp_path: Path):
    p = _plan(tmp_path, tmux=OUT_NEW, interactive=False)

    assert p.code == 0
    assert f"{SESSION}:hub" in p.note
    assert not MOVES & set(_verbs(p))
    assert p.exec_last is False


def test_R5_4_no_attach_does_not_move(tmp_path: Path):
    p = _plan(tmp_path, ["--no-attach"], tmux=OUT_NEW, interactive=True)

    assert p.code == 0
    assert not MOVES & set(_verbs(p))


def test_R5_5_the_no_attach_env_does_not_move(tmp_path: Path):
    p = _plan(tmp_path, tmux=OUT_NEW, interactive=True, env={"HUB_SESSION_NO_ATTACH": "1"})

    assert p.code == 0
    assert not MOVES & set(_verbs(p))


# ---- main(): tmux への問い合わせと実行だけ ----

class FakeTmux:
    """tmux / claude を動かさない偽物。問い合わせ(display-message / has-session / list-panes)には決めた答えを返す。"""

    def __init__(self, *, here: tuple[str, str] | None = None, session_exists: bool = False,
                 hub_panes: list[str] | None = None, fail_on: str | None = None):
        self.here, self.session_exists, self.hub_panes, self.fail_on = here, session_exists, hub_panes, fail_on
        self.ran: list[list[str]] = []
        self.execd: list[list[str]] = []

    def run(self, cmd, **kw):
        import subprocess
        verb = cmd[1]
        if verb == "display-message":
            out = f"{self.here[0]}\t{self.here[1]}\n" if self.here else ""
            return subprocess.CompletedProcess(cmd, 0 if self.here else 1, out, "")
        if verb == "has-session":
            return subprocess.CompletedProcess(cmd, 0 if self.session_exists else 1, "", "")
        if verb == "list-panes":
            if self.hub_panes is None:
                return subprocess.CompletedProcess(cmd, 1, "", "can't find window: hub")
            return subprocess.CompletedProcess(cmd, 0, "".join(f"{c}\n" for c in self.hub_panes), "")
        self.ran.append(list(cmd))
        return subprocess.CompletedProcess(cmd, 1 if verb == self.fail_on else 0, "", "boom" if verb == self.fail_on else "")

    def execvp(self, file, argv):
        self.execd.append(list(argv))
        raise SystemExit(0)


def _main(tmp_path: Path, fake: FakeTmux, args: list[str], *, interactive: bool = False, env: dict | None = None) -> int:
    home = tmp_path / "home"
    (home / ".claude-x").mkdir(parents=True, exist_ok=True)
    base = {"HOME": str(home), "CLAUDE_CONFIG_DIR": str(home / ".claude-x"), "PARALLEL_SESSION": SESSION}
    if fake.here:
        base.update({"TMUX": "/tmp/tmux-1/default,1,0", "TMUX_PANE": "%1"})
    try:
        return hs.main([NAME, *args], env={**base, **(env or {})}, cwd=CWD, bin_dir=home / "bin", run=fake.run,
                       execvp=fake.execvp, interactive=interactive)
    except SystemExit as e:
        return int(e.code or 0)


def test_R7_1_dry_run_prints_the_commands_and_runs_nothing(tmp_path: Path, capsys):
    fake = FakeTmux(here=None, session_exists=False)

    code = _main(tmp_path, fake, ["--dry-run"])

    out = capsys.readouterr().out
    assert code == 0
    assert "tmux new-session" in out and "claude --name dev-flow-board-hub" in out
    assert fake.ran == [] and fake.execd == []


# ---- R9-3 board が渡す環境と窓名なら、その場で起動する ----

def test_R9_3_the_session_name_board_passes_makes_hub_session_start_in_place(tmp_path: Path):
    import start  # board の「hub を始める」が組む tmux のコマンド

    calls: list[list[str]] = []

    def runner(cmd, **kw):
        import subprocess
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, "", "")

    conf = {"path": str(CWD), "hub": NAME, "tmux_session": SESSION, "hub_script": "/opt/bin/dev-flow-hub.sh"}
    start.TmuxLauncher(runner, which=lambda p: p).start_hub(start.hub_plan("dev-flow", conf))
    cmd = calls[-1]
    passed = dict(cmd[k + 1].split("=", 1) for k in range(len(cmd) - 1) if cmd[k] == "-e")  # 窓に渡る環境変数
    _transcript(tmp_path, "aaa", 100)

    session = hs.session_name(CWD, passed, tmp_path / "bin")  # board が渡した PARALLEL_SESSION
    p = _plan(tmp_path, tmux=hs.TmuxState(here=(session, "hub"), session_exists=True, hub_panes=("zsh",)), env=passed)

    assert session == SESSION
    assert not CREATORS & set(_verbs(p))
    assert p.commands == (("claude", "--resume", "aaa"),)


# ---- main() の実行(例の外の補足) ----

def test_main_creates_the_window_with_subprocess_and_execs_the_move_last(tmp_path: Path):
    fake = FakeTmux(here=None, session_exists=False)

    code = _main(tmp_path, fake, [], interactive=True)

    assert code == 0
    assert [c[1] for c in fake.ran] == ["new-session", "select-window"]
    assert fake.execd == [["tmux", "attach-session", "-t", f"={SESSION}"]]


def test_main_asks_tmux_where_it_is_and_starts_in_place_in_the_hub_window(tmp_path: Path):
    fake = FakeTmux(here=(SESSION, "hub"), session_exists=True, hub_panes=["claude"])

    _main(tmp_path, fake, [])

    assert fake.ran == []
    assert fake.execd == [["claude", "--name", NAME]]


def test_main_stops_with_4_without_touching_a_busy_hub_window(tmp_path: Path):
    fake = FakeTmux(here=None, session_exists=True, hub_panes=["node"])

    assert _main(tmp_path, fake, []) == 4
    assert fake.ran == [] and fake.execd == []


def test_main_stops_with_tmux_failed_when_a_tmux_command_fails_and_does_not_move(tmp_path: Path):
    fake = FakeTmux(here=None, session_exists=False, fail_on="new-session")

    assert _main(tmp_path, fake, [], interactive=True) == hs.TMUX_FAILED
    assert fake.execd == []


def test_main_sees_other_config_dirs_under_home(tmp_path: Path):
    fake = FakeTmux(here=(SESSION, "hub"), session_exists=True, hub_panes=["zsh"])
    other = tmp_path / "home" / ".claude"
    _live(other, NAME, os.getpid(), tmux=f"{SESSION}:@5.%5")
    (tmp_path / "home").mkdir(exist_ok=True)

    assert _main(tmp_path, fake, []) == 3
    assert fake.execd == []


def test_R1_2_window_name_is_asked_from_tmux_in_main(tmp_path: Path):
    calls = []

    def run(cmd, **kw):
        calls.append(cmd)
        out = "dev-flow-board:hub\n" if cmd[1:3] == ["display-message", "-p"] and cmd[4] == "%5" else ""
        return __import__("subprocess").CompletedProcess(cmd, 0, out, "")

    # 記録のセッション名は古いことがある(窓を別のセッションへ移したとき)ので、セッション名も tmux に聞く
    assert hs.window_name_of("pixel-agents:@5.%5", run) == "dev-flow-board:hub"
    assert calls[-1] == ["tmux", "display-message", "-p", "-t", "%5", "#{session_name}:#{window_name}"]
    assert hs.window_name_of("odd;kill-server", run) is None


# ---- レビューの指摘(窓名の前方一致・セッション名の . と :・tmux が無い)----

import subprocess  # noqa: E402


def _fake_run(outputs: dict[tuple[str, ...], tuple[int, str]], calls: list):
    def run(cmd, **kw):
        calls.append(cmd)
        for key, (code, out) in outputs.items():
            if tuple(cmd[1:1 + len(key)]) == key:
                return subprocess.CompletedProcess(cmd, code, out, "")
        return subprocess.CompletedProcess(cmd, 1, "", "")
    return run


def test_hub_window_is_matched_exactly_not_by_prefix():
    calls: list = []
    run = _fake_run({("has-session",): (0, ""), ("list-panes",): (0, "zsh\n")}, calls)

    hs.query_tmux({}, SESSION, run)

    assert ["tmux", "list-panes", "-t", f"={SESSION}:=hub", "-F", "#{pane_current_command}"] in calls


def test_respawn_targets_the_exact_hub_window(tmp_path: Path):
    tmux = hs.TmuxState(here=None, session_exists=True, hub_panes=("bash",))

    p = _plan(tmp_path, tmux=tmux)

    assert p.commands[0][:5] == ("tmux", "respawn-window", "-k", "-t", f"={SESSION}:=hub")


def test_session_name_uses_the_same_characters_as_tmux(tmp_path: Path):
    assert hs.session_name(Path("/w/my.app"), {"HOME": str(tmp_path)}, tmp_path / "no-bin") == "my_app"
    assert hs.session_name(CWD, {"PARALLEL_SESSION": "a:b.c"}, tmp_path / "no-bin") == "a_b_c"


def test_without_a_pane_id_the_current_window_is_still_asked(tmp_path: Path):
    calls: list = []
    run = _fake_run({("display-message",): (0, f"{SESSION}\thub\n")}, calls)

    state = hs.query_tmux({"TMUX": "/tmp/x,1,0"}, SESSION, run)

    assert state.here == (SESSION, "hub")
    assert calls[0] == ["tmux", "display-message", "-p", "#{session_name}\t#{window_name}"]


def test_missing_tmux_stops_with_a_message_not_a_traceback(tmp_path: Path, capsys):
    def run(cmd, **kw):
        raise FileNotFoundError("tmux")

    code = hs.main([NAME], env={"HOME": str(tmp_path)}, cwd=CWD, bin_dir=tmp_path / "no-bin", run=run,
                   execvp=lambda *a: None, interactive=False)

    assert code == hs.TMUX_FAILED
    assert "tmux" in capsys.readouterr().err


def test_missing_claude_at_exec_stops_with_a_message(tmp_path: Path, capsys):
    calls: list = []
    run = _fake_run({("display-message",): (0, f"{SESSION}\thub\n"), ("has-session",): (0, ""),
                     ("list-panes",): (0, "zsh\n")}, calls)

    def execvp(*a):
        raise FileNotFoundError("claude")

    code = hs.main([NAME], env={"HOME": str(tmp_path), "TMUX": "x", "TMUX_PANE": "%1", "PARALLEL_SESSION": SESSION},
                   cwd=CWD, bin_dir=tmp_path / "no-bin", run=run, execvp=execvp, interactive=False)

    assert code == 127
    assert "claude" in capsys.readouterr().err

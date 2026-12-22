"""#37 班のリーダーの起動(起動側)。例の ID は docs/test-cases/37-team-leaders.md の R1〜R5(R5-4 は board 側)。

tmux と gh は偽物。偽の tmux は受けた argv を NUL 区切りで残すので、リーダーに渡る引数をそのまま確かめられる。
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from test_team_members import Env

REPO = Path(__file__).resolve().parents[2]
PARALLEL_DIR = REPO / "dev-flow" / "parallel"
HUB_SESSION = PARALLEL_DIR / "hub-session.py"
INSTRUCTIONS = PARALLEL_DIR / "teams" / "instructions.sh"

# 窓の一覧($FAKE_DIR/windows)・窓のペインで動いているもの($FAKE_DIR/panes/<窓>)・受けた argv を持つ偽の tmux
LEAD_TMUX = r"""#!/bin/bash
D="$FAKE_DIR"; W="$D/windows"
echo "$*" >> "$D/tmux.log"
cmd="$1"; shift
case "$cmd" in
  has-session) [[ -f "$W" ]] ;;
  display-message) exit 1 ;;
  list-windows)
    fmt=""
    while [[ $# -gt 0 ]]; do [[ "$1" == -F ]] && { fmt="$2"; shift; }; shift; done
    [[ -f "$W" ]] || exit 1
    while IFS=: read -r idx name path; do
      out="$fmt"
      out="${out//'#{window_index}'/$idx}"; out="${out//'#{window_name}'/$name}"
      out="${out//'#{pane_current_path}'/$path}"
      echo "$out"
    done < "$W" ;;
  list-panes) win="${2##*:=}"; [[ -f "$D/panes/$win" ]] && cat "$D/panes/$win" || exit 1 ;;
  new-session|new-window|respawn-window)
    printf '%s\0' "$cmd" "$@" > "$D/create.argv"
    name=""; while [[ $# -gt 0 ]]; do [[ "$1" == -n ]] && name="$2"; shift; done
    [[ -z "$name" ]] || echo "9:$name:${PARALLEL_ROOT:-$PWD}" >> "$W" ;;
esac
"""


class LeadEnv(Env):
    def __init__(self, tmp_path: Path):
        super().__init__(tmp_path)
        (self.bin / "tmux").write_text(LEAD_TMUX)
        (self.fake / "panes").mkdir()

    def pane(self, window: str, command: str) -> None:
        (self.fake / "panes" / window).write_text(f"{command}\n")

    def created(self) -> list[str]:
        """窓を作る(起動し直す)コマンドの argv。届いていなければ空。"""
        f = self.fake / "create.argv"
        return f.read_bytes().decode().split("\0")[:-1] if f.exists() else []

    def hub_session(self, *args: str, **env: str) -> subprocess.CompletedProcess:
        e = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.tmp), "FAKE_DIR": str(self.fake),
             "PARALLEL_SESSION": "s", **env}
        return subprocess.run(["python3", str(HUB_SESSION), *args], capture_output=True, text=True, env=e,
                              cwd=self.root, timeout=30)


@pytest.fixture
def env(tmp_path: Path) -> LeadEnv:
    return LeadEnv(tmp_path)


def _after(argv: list[str], flag: str) -> str:
    return argv[argv.index(flag) + 1]


def _window_env(argv: list[str]) -> dict[str, str]:
    return dict(argv[i + 1].split("=", 1) for i, a in enumerate(argv) if a == "-e")


# ---- R4 hub-session.py --window ----

def test_r4_1_window_name_can_be_changed(env: LeadEnv):
    env.windows("other")
    res = env.hub_session("p-design-lead", "--window", "design-lead", "--dry-run")

    assert res.returncode == 0, res.stderr
    (line,) = [x for x in res.stdout.splitlines() if x.startswith("tmux new-window")]
    assert "-n design-lead " in line
    assert "--window" not in line


def test_r4_2_without_window_it_is_hub(env: LeadEnv):
    env.windows("other")
    res = env.hub_session("p-hub", "--dry-run")

    assert res.returncode == 0, res.stderr
    assert "tmux new-window -d -t =s: -n hub " in res.stdout


def test_r4_3_a_running_lead_is_not_started_again(env: LeadEnv):
    sessions = env.tmp / ".claude" / "sessions"
    sessions.mkdir(parents=True)
    pid = os.getpid()
    (sessions / f"{pid}.json").write_text(json.dumps({"pid": pid, "sessionId": "x", "name": "p-design-lead"}))

    res = env.hub_session("p-design-lead", "--window", "design-lead")

    assert res.returncode == 3
    assert "p-design-lead" in res.stderr and "hub「" not in res.stderr
    assert env.created() == []


def test_r4_4_a_busy_window_is_refused(env: LeadEnv):
    env.windows("design-lead")
    env.pane("design-lead", "vim")

    res = env.hub_session("p-design-lead", "--window", "design-lead")

    assert res.returncode == 4
    assert "s:design-lead" in res.stderr
    assert env.created() == []


def test_r4_5_a_window_with_only_a_shell_is_respawned(env: LeadEnv):
    env.windows("design-lead")
    env.pane("design-lead", "bash")

    res = env.hub_session("p-design-lead", "--window", "design-lead")

    assert res.returncode == 0, res.stderr
    assert env.created()[:4] == ["respawn-window", "-k", "-t", "=s:=design-lead"]


def test_r4_6_the_conversation_with_the_same_name_is_resumed(env: LeadEnv):
    import re
    project = env.tmp / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(env.root.resolve()))
    project.mkdir(parents=True)
    (project / "abc.jsonl").write_text(json.dumps({"type": "custom-title", "customTitle": "p-design-lead"}) + "\n")

    res = env.hub_session("p-design-lead", "--window", "design-lead", "--model", "m")

    assert res.returncode == 0, res.stderr
    assert env.created()[-5:] == ["claude", "--resume", "abc", "--model", "m"]


def test_r4_7_board_project_is_passed_to_the_window(env: LeadEnv):
    env.windows("other")
    res = env.hub_session("p-design-lead", "--window", "design-lead", BOARD_PROJECT="p")

    assert res.returncode == 0, res.stderr
    assert _window_env(env.created())["BOARD_PROJECT"] == "p"


@pytest.mark.parametrize("args", [["--window"], ["--window", "--new"]])
def test_r4_window_without_a_value_is_a_usage_error(env: LeadEnv, args: list[str]):
    res = env.hub_session("p-design-lead", *args)

    assert res.returncode != 0
    assert "--window" in res.stdout + res.stderr
    assert env.created() == []


# ---- R1 リーダーの名前と窓の名前 ----

def _command_line(res: subprocess.CompletedProcess) -> str:
    """--dry-run --lead が最初に出す、hub-session.py のコマンドの 1 行。"""
    assert res.returncode == 0, res.stderr
    (line,) = [x for x in res.stdout.splitlines() if "hub-session.py" in x]
    return line


@pytest.mark.parametrize("hub, team, name", [
    ("p-hub", "design", "p-design-lead"),
    ("pm-a", "test", "pm-a-test-lead"),
    ("my-hub-x", "docs", "my-hub-x-docs-lead"),
    ("p-hub", "dev", "p-dev-lead"),
], ids=["r1_1", "r1_2", "r1_3", "r1_4"])
def test_r1_lead_name_and_window(env: LeadEnv, hub: str, team: str, name: str):
    line = _command_line(env.dry("--lead", team, PARALLEL_HUB=hub))

    assert f"hub-session.py {name} --window {team}-lead " in line


# ---- R2 本体で hub-session.py を、リーダーの環境と引数で実行する ----

def _lead(env: LeadEnv, *args: str, **kv: str) -> list[str]:
    """本当に起動して(偽の tmux)、窓を作るコマンドの argv を返す。"""
    res = env.run("--lead", "design", *args, **kv)
    assert res.returncode == 0, res.stderr
    return env.created()


def _instructions(env: LeadEnv, team: str, **kv: str) -> str:
    e = {"PATH": "/usr/bin:/bin", "HOME": str(env.tmp), "PARALLEL_HUB": "p-hub", "PARALLEL_ROOT": str(env.root),
         "PARALLEL_PROJECT": "p", "BOARD_ROOT": str(env.board), **kv}
    res = subprocess.run(["bash", str(INSTRUCTIONS), team, "lead"], capture_output=True, text=True, env=e, timeout=10)
    assert res.returncode == 0, res.stderr
    return res.stdout


def test_r2_1_dry_run_shows_the_command_in_parallel_root(env: LeadEnv):
    res = env.dry("--lead", "design")
    line = _command_line(res)

    assert "p-design-lead" in line and "--window design-lead" in line
    assert f"cd {env.root} " in line
    (tmux,) = [x for x in res.stdout.splitlines() if x.startswith("tmux new-session")]
    assert f"-c {env.root} " in tmux


def test_r2_2_environment_of_the_lead(env: LeadEnv):
    argv = _lead(env, PARALLEL_GRILL_URL="http://g/")
    passed = _window_env(argv)

    assert argv[argv.index("-c") + 1] == str(env.root)
    assert argv[argv.index("-n") + 1] == "design-lead"
    assert passed["PARALLEL_ROLE"] == "lead" and passed["PARALLEL_TEAM"] == "design"
    assert passed["PARALLEL_HUB"] == "p-hub" and passed["BOARD_PROJECT"] == "p"
    assert passed["PARALLEL_SESSION"] == "s" and passed["PARALLEL_GRILL_URL"] == "http://g/"
    line = _command_line(env.dry("--lead", "design"))
    for needle in ("PARALLEL_ROLE=lead", "PARALLEL_TEAM=design", "PARALLEL_HUB=p-hub", "BOARD_PROJECT=p"):
        assert needle in line


def test_r2_3_the_lead_text_is_the_system_prompt(env: LeadEnv):
    extra = {"PARALLEL_EXTRA": "追加の決まり X; `y` \"z\" $HOME"}
    argv = _lead(env, **extra)

    assert _after(argv, "--append-system-prompt") == _instructions(env, "design", **extra).rstrip("\n")


@pytest.mark.parametrize("vars, model", [
    ({"PARALLEL_LEAD_MODEL": "m-lead", "PARALLEL_MODEL": "m-child"}, "m-lead"),
    ({"PARALLEL_MODEL": "m-child"}, "m-child"),
    ({}, "opus[1m]"),
], ids=["r2_4", "r2_5", "r2_6"])
def test_r2_model(env: LeadEnv, vars: dict[str, str], model: str):
    argv = _lead(env, **vars)

    assert argv.count("--model") == 1 and _after(argv, "--model") == model


def test_r2_7_the_same_lean_flags_as_a_child(env: LeadEnv, tmp_path: Path):
    settings = tmp_path / "child settings.json"  # 空白を含むパスでも 1 つの引数
    settings.write_text("{}")
    lean = {"PARALLEL_LEAN": "1", "PARALLEL_CHILD_SETTINGS": str(settings)}
    argv = _lead(env, **lean)

    assert "--strict-mcp-config" in argv
    assert _after(argv, "--settings") == str(settings)
    i = argv.index("--disallowedTools")
    assert argv[i + 1] == "Artifact,ArtifactComments,ArtifactData,ArtifactCheck,Workflow"
    assert argv[i + 2].startswith("--")  # 後ろの引数を飲み込まない


def test_r2_8_no_first_instruction_is_typed(env: LeadEnv):
    argv = _lead(env)

    assert not [x for x in env.log("tmux.log") if x.startswith("send-keys")]
    assert argv[-2] == "--append-system-prompt"  # claude の最後の引数は system prompt(位置引数の指示が無い)
    assert env.worktrees() == [] and env.records() == []


def test_r2_9_dry_run_starts_nothing(env: LeadEnv):
    res = env.dry("--lead", "design")

    assert res.returncode == 0, res.stderr
    assert env.created() == []
    assert not [x for x in env.log("tmux.log") if x.split()[0] in ("new-session", "new-window", "respawn-window", "send-keys")]


@pytest.mark.parametrize("order", [
    ["--dry-run", "--lead", "design", "--new", "--no-attach"],
    ["--new", "--no-attach", "--lead", "design", "--dry-run"],
])
def test_r2_10_new_and_no_attach_are_handed_over(env: LeadEnv, order: list[str]):
    line = _command_line(env.run(*order))

    assert " --new " in line and " --no-attach " in line


def test_r2_10_new_skips_the_old_conversation(env: LeadEnv):
    argv = _lead(env, "--new", "--no-attach")

    assert argv[argv.index("claude"):][:3] == ["claude", "--name", "p-design-lead"]
    assert "--new" not in argv and "--no-attach" not in argv


def test_r2_the_exit_code_of_hub_session_is_returned(env: LeadEnv):
    env.windows("design-lead")
    env.pane("design-lead", "vim")

    assert env.run("--lead", "design").returncode == 4


def test_r2_nothing_starts_when_the_text_cannot_be_made(env: LeadEnv, tmp_path: Path):
    copy = tmp_path / "copy"
    shutil.copytree(PARALLEL_DIR, copy)
    (copy / "teams" / "design.md").unlink()
    e = {"PATH": f"{env.bin}:/usr/bin:/bin", "HOME": str(env.tmp), "FAKE_DIR": str(env.fake),
         "PARALLEL_ROOT": str(env.root), "PARALLEL_HUB": "p-hub", "PARALLEL_SESSION": "s", "PARALLEL_LEAN": "0"}

    res = subprocess.run(["bash", str(copy / "parallel.sh"), "--lead", "design"], capture_output=True, text=True,
                         env=e, timeout=30)

    assert res.returncode != 0
    assert env.created() == []


# ---- R3 形が正しくなければ何も起動せず 1 ----

@pytest.mark.parametrize("args, vars, needle", [
    (["--lead", "sales"], {}, "知らない班: 'sales'"),
    (["--lead"], {}, "--lead には班が要る"),
    (["--lead", "design"], {"PARALLEL_HUB": ""}, "PARALLEL_HUB"),
    (["--lead", "design", "12-logo"], {}, "一緒に使えません"),
    (["12-logo", "--lead", "design"], {}, "一緒に使えません"),
    (["--lead", "design", "--team", "design"], {}, "一緒に使えません"),
    (["--team", "design", "--lead", "design"], {}, "一緒に使えません"),
    (["--lead", "design", "--status"], {}, "一緒に使えません"),
    (["--new", "12-logo"], {}, "--lead"),
    (["--no-attach", "12-logo"], {}, "--lead"),
], ids=["r3_1", "r3_2", "r3_3", "r3_4", "r3_4-after-name", "r3_5", "r3_5-before", "status", "new-alone", "no-attach-alone"])
def test_r3_refused(env: LeadEnv, args: list[str], vars: dict[str, str], needle: str):
    res = env.run(*args, **vars)

    assert res.returncode == 1
    assert needle in res.stderr
    assert env.log("tmux.log") == []
    assert env.worktrees() == [] and env.records() == []


# ---- R5 リーダーは班員の枠にも数にも入らない(R5-4 は board 側のテスト) ----

def test_r5_1_the_lead_window_does_not_use_a_slot(env: LeadEnv):
    env.labels(12, "team:design")
    env.windows("design-lead", "design-3")

    res = env.run("12-logo")

    assert res.returncode == 0, res.stderr


def test_r5_2_status_does_not_count_the_lead(env: LeadEnv):
    env.windows("design-lead")
    out = env.run("--status").stdout

    assert "デザイン班" not in out and "design-lead" not in out
    assert "動いている子: 0 / 上限 5（開発班 dev）" in out


def test_r5_3_the_dev_lead_window_is_not_a_dev_child(env: LeadEnv):
    env.windows("dev-lead", "1", "2", "3", "4")
    out = env.run("--status").stdout

    assert "動いている子: 4 / 上限 5（開発班 dev）" in out


@pytest.mark.parametrize("args, windows", [
    (["--team", "design", "lead"], []),
    (["--team", "test", "lead-check"], []),
    (["dev-lead"], ["dev"]),           # 窓 dev があるので名前全体(dev-lead)になる
    (["design-lead"], ["design"]),
    (["dev-x", "dev-lead"], []),       # 同じ起動の 1 本目が窓 dev を使う
])
def test_r5_a_child_whose_window_would_look_like_a_lead_is_refused(env: LeadEnv, args: list[str], windows: list[str]):
    env.windows(*windows)

    res = env.run(*args)

    assert res.returncode == 1
    assert "-lead" in res.stderr and "リーダー" in res.stderr
    assert env.worktrees() == [] and env.created() == []


def test_r5_a_dev_chore_that_keeps_a_short_window_is_fine(env: LeadEnv):
    res = env.run("dev-lead")  # 窓は dev

    assert res.returncode == 0, res.stderr


# ---- リーダーの環境は、リーダーの窓だけに渡る(レビューの指摘) ----

LEAK_TMUX = LEAD_TMUX.replace('cmd="$1"; shift', '''cmd="$1"; shift
[[ "$cmd" == new-session ]] && env > "$D/server.env"
[[ "$cmd" == set-environment ]] && echo "$*" >> "$D/unset.log"''')


def test_new_session_does_not_leave_the_lead_environment_for_later_windows(env: LeadEnv):
    """tmux のセッションが無いとき: new-session の -e はセッションに、呼んだ側の環境はサーバーに残り、
    あとで開く PM の窓(とほかのプロジェクト)がリーダーとして動いてしまう。"""
    (env.bin / "tmux").write_text(LEAK_TMUX)

    res = env.run("--lead", "design")

    assert res.returncode == 0, res.stderr
    assert env.created()[0] == "new-session"
    assert _window_env(env.created())["PARALLEL_ROLE"] == "lead"  # リーダーの窓には渡る
    server = [x.split("=", 1)[0] for x in env.log("server.env")]
    assert not [k for k in server if k.startswith(("PARALLEL_", "BOARD_PROJECT"))]
    words = " ".join(env.log("unset.log")).split()
    assert words[:3] == ["-u", "-t", "=s"]
    assert {"PARALLEL_ROLE", "PARALLEL_TEAM", "PARALLEL_HUB", "BOARD_PROJECT"} <= set(words)


def test_existing_session_environment_is_left_alone(env: LeadEnv):
    env.windows("hub")
    (env.bin / "tmux").write_text(LEAK_TMUX)

    assert env.run("--lead", "design").returncode == 0

    assert env.created()[0] == "new-window"
    assert env.log("unset.log") == []

"""#36 parallel.sh で班員を起動する。例の ID は docs/test-cases/36-team-members.md(R1〜R9)。

tmux と gh は tmp_path に置いた偽物を PATH の先頭に足して差し替える。
"""
from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
PARALLEL = REPO / "dev-flow" / "parallel" / "parallel.sh"

FAKE_GH = r"""#!/bin/bash
echo "$PWD|$*" >> "$FAKE_DIR/gh.log"
[[ -f "$FAKE_DIR/gh_fail" ]] && exit 1
if [[ "$1 $2" == "issue view" ]]; then
  [[ -f "$FAKE_DIR/labels/$3" ]] && cat "$FAKE_DIR/labels/$3"
  exit 0
fi
[[ "$1 $2" == "project item-list" ]] && exit 0
exit 1
"""

FAKE_TMUX = r"""#!/bin/bash
D="$FAKE_DIR"; W="$D/windows"
echo "$*" >> "$D/tmux.log"
cmd="$1"; shift
case "$cmd" in
  has-session) [[ -f "$W" ]] ;;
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
  new-session|new-window)
    name=""; dir=""
    while [[ $# -gt 0 ]]; do
      case "$1" in -n) name="$2"; shift ;; -c) dir="$2"; shift ;; esac
      shift
    done
    find "$BOARD_ROOT/records" -name '*.jsonl' -exec cat {} + > "$D/records_at_open" 2>/dev/null
    [[ -f "$D/records_at_open" ]] || : > "$D/records_at_open"
    n=0; [[ -f "$W" ]] && n="$(grep -c . "$W")"
    echo "$n:$name:$dir" >> "$W"
    echo "OPEN $name" >> "$D/opens.log" ;;
  send-keys) echo "$*" >> "$D/sends.log" ;;
  capture-pane) ;;
esac
exit 0
"""


class Env:
    """偽の gh・tmux と、起動用のリポジトリを持つ 1 例ぶんの環境。"""

    def __init__(self, tmp_path: Path, project: str = "p"):
        self.tmp = tmp_path
        self.project = project
        self.fake = tmp_path / "fake"
        self.bin = self.fake / "bin"
        self.bin.mkdir(parents=True)
        (self.fake / "labels").mkdir()
        for name, body in (("gh", FAKE_GH), ("tmux", FAKE_TMUX)):
            (self.bin / name).write_text(body)
            (self.bin / name).chmod(0o755)
        self.root = tmp_path / "repo"
        self.root.mkdir()
        self.wt = tmp_path / "wt"
        self.board = tmp_path / "devflow"
        self.env_extra: dict[str, str] = {}
        git = ["git", "-c", "user.name=t", "-c", "user.email=t@t"]
        subprocess.run(["git", "init", "-q", "-b", "main", str(self.root)], check=True)
        subprocess.run([*git, "-C", str(self.root), "commit", "-q", "--allow-empty", "-m", "i"], check=True)

    # ---- 偽物の中身 ----
    def labels(self, num: int, *names: str) -> None:
        (self.fake / "labels" / str(num)).write_text("".join(f"{n}\n" for n in names))

    def gh_fails(self) -> None:
        (self.fake / "gh_fail").write_text("")

    def windows(self, *names: str) -> None:
        """動いている窓(作業ツリーの配下にいる)。"""
        lines = [f"{i}:{n}:{self.wt}/{n}\n" for i, n in enumerate(names)]
        (self.fake / "windows").write_text("".join(lines))

    def setting(self, **kv: int) -> None:
        (self.board / "settings").mkdir(parents=True, exist_ok=True)
        (self.board / "settings" / f"{self.project}.json").write_text(json.dumps(kv))

    def log(self, name: str) -> list[str]:
        f = self.fake / name
        return f.read_text().splitlines() if f.exists() else []

    def opens(self) -> list[str]:
        return [x.split(" ", 1)[1] for x in self.log("opens.log")]

    def worktrees(self) -> list[str]:
        return sorted(p.name for p in self.wt.iterdir()) if self.wt.exists() else []

    def records(self, project: str | None = None, topic: str | None = None) -> list[dict]:
        base = self.board / "records" / (project or self.project)
        files = [base / f"{topic}.jsonl"] if topic else sorted(base.glob("*.jsonl")) if base.exists() else []
        return [json.loads(x) for f in files if f.exists() for x in f.read_text().splitlines() if x]

    # ---- 実行 ----
    def run(self, *args: str, **env: str) -> subprocess.CompletedProcess:
        e = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.tmp), "FAKE_DIR": str(self.fake),
             "PARALLEL_ROOT": str(self.root), "PARALLEL_PROJECT": self.project, "PARALLEL_SESSION": "s",
             "PARALLEL_WORKTREE_DIR": str(self.wt), "BOARD_ROOT": str(self.board), "PARALLEL_LEAN": "0",
             "PARALLEL_HUB": "p-hub", "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
             "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
        e.update(self.env_extra)
        e.update(env)
        return subprocess.run(["bash", str(PARALLEL), *args], capture_output=True, text=True, env=e, timeout=30)

    def dry(self, *args: str, **env: str) -> subprocess.CompletedProcess:
        return self.run("--dry-run", *args, **env)


def launch_lines(out: str) -> list[str]:
    return [x for x in out.splitlines() if "PARALLEL_ROLE=child" in x]


def teams_of_launches(out: str) -> list[str]:
    return [m.group(1) for x in launch_lines(out) if (m := re.search(r'PARALLEL_TEAM="([^"]*)"', x))]


@pytest.fixture
def env(tmp_path: Path) -> Env:
    return Env(tmp_path)


# ---- R1 班は --team → ラベル → dev の順で決まる ----

def test_r1_1_team_from_label(env: Env):
    env.labels(12, "team:design")
    res = env.dry("12-logo")

    assert res.returncode == 0, res.stderr
    assert teams_of_launches(res.stdout) == ["design"]


def test_r1_2_team_option_beats_label(env: Env):
    env.labels(12, "team:design")
    res = env.dry("--team", "research", "12-logo")

    assert teams_of_launches(res.stdout) == ["research"]


def test_r1_3_no_label_is_dev(env: Env):
    env.labels(12)
    assert teams_of_launches(env.dry("12-logo").stdout) == ["dev"]


def test_r1_4_unknown_team_label_is_ignored(env: Env):
    env.labels(12, "team:sales", "team:test")
    assert teams_of_launches(env.dry("12-logo").stdout) == ["test"]


def test_r1_5_first_label_wins(env: Env):
    env.labels(12, "bug", "team:docs", "team:design")
    assert teams_of_launches(env.dry("12-logo").stdout) == ["docs"]


def test_r1_6_team_option_applies_to_every_name(env: Env):
    env.labels(12, "team:design")
    env.labels(13)
    res = env.dry("--team", "test", "12-a", "13-b")

    assert teams_of_launches(res.stdout) == ["test", "test"]


def test_r1_7_chore_does_not_call_gh(env: Env):
    res = env.dry("chore-cleanup")

    assert teams_of_launches(res.stdout) == ["dev"]
    assert env.log("gh.log") == []


@pytest.mark.parametrize("order", [["--max", "--team", "design"], ["--team", "design", "--max"]])
def test_r1_8_team_before_or_after_max(env: Env, order: list[str]):
    res = env.run(*order)

    assert res.returncode == 0, res.stderr
    assert res.stdout.strip() == "2（既定）"


def test_r1_9_unknown_team_option_is_refused(env: Env):
    res = env.dry("--team", "sales", "12-logo")

    assert res.returncode == 1
    assert "sales" in res.stderr
    assert env.worktrees() == []


def test_r1_10_labels_are_read_in_parallel_root(env: Env):
    env.labels(12, "team:design")
    env.dry("12-logo")

    (call,) = env.log("gh.log")
    cwd, args = call.split("|", 1)
    assert Path(cwd).resolve() == env.root.resolve()
    assert "issue view 12 --json labels" in args


# ---- R2 ラベルが読めないとき ----

def test_r2_1_unreadable_label_stops_everything(env: Env):
    env.gh_fails()
    res = env.run("12-logo")

    assert res.returncode == 1
    assert "12" in res.stderr and "--team" in res.stderr
    assert env.worktrees() == [] and env.opens() == [] and env.records() == []


def test_r2_2_one_unreadable_label_stops_all_names(env: Env):
    env.labels(11)  # #11 は読める。gh を失敗させる代わりに #12 だけ失敗させる
    (env.bin / "gh").write_text(FAKE_GH.replace('[[ -f "$FAKE_DIR/gh_fail" ]]', '[[ "$3" == 12 ]]'))
    res = env.run("11-a", "12-b")

    assert res.returncode == 1
    assert "12" in res.stderr
    assert env.worktrees() == [] and env.opens() == []


def test_r2_3_team_option_starts_even_when_gh_fails(env: Env):
    env.gh_fails()
    res = env.run("--team", "design", "12-logo")

    assert res.returncode == 0, res.stderr
    assert env.opens() == ["design-12"]


def test_r2_4_dry_run_goes_on_as_dev(env: Env):
    env.gh_fails()
    res = env.dry("12-logo")

    assert res.returncode == 0, res.stderr
    assert "読めない" in res.stdout and "本番では止まる" in res.stdout
    assert teams_of_launches(res.stdout) == ["dev"]
    assert "窓 '12' で" in res.stdout


def test_r2_5_chore_ignores_gh_failure(env: Env):
    env.gh_fails()
    res = env.run("chore-x")

    assert res.returncode == 0, res.stderr
    assert env.opens() == ["chore"]
    assert env.log("gh.log") == []


# ---- R3 起動の直前に flow team で記録する ----

def _team_records(rs: list[dict]) -> list[dict]:
    return [r for r in rs if r.get("kind") == "team"]


def test_r3_1_team_is_recorded(env: Env):
    env.labels(12, "team:design")
    res = env.run("12-logo")

    assert res.returncode == 0, res.stderr
    (rec,) = _team_records(env.records(topic="12"))
    assert rec["team"] == "design"


def test_r3_2_dev_is_recorded_too(env: Env):
    env.labels(13)
    env.run("13-api")

    (rec,) = _team_records(env.records(topic="13"))
    assert rec["team"] == "dev"


def test_r3_3_project_is_the_parallel_project(tmp_path: Path):
    e = Env(tmp_path, project="q")
    e.labels(12, "team:design")
    e.run("12-logo")

    assert len(_team_records(e.records("q", "12"))) == 1
    assert not (e.board / "records" / "p").exists()


def test_r3_4_recorded_before_the_window_opens(env: Env):
    env.labels(12, "team:design")
    env.run("12-logo")

    seen = [json.loads(x) for x in env.log("records_at_open") if x]
    assert [r["team"] for r in seen if r.get("kind") == "team"] == ["design"]


def test_r3_5_flow_team_failure_warns_and_goes_on(env: Env):
    env.labels(12, "team:design")
    blocker = env.tmp / "not-a-dir"
    blocker.write_text("")
    res = env.run("12-logo", BOARD_ROOT=str(blocker))

    assert res.returncode == 0, res.stderr
    assert env.opens() == ["design-12"]
    assert "警告" in res.stderr


def test_r3_6_dry_run_prints_the_command_and_does_not_record(env: Env):
    env.labels(12, "team:design")
    res = env.dry("12-logo")

    lines = [x for x in res.stdout.splitlines() if x.startswith("  + ") and "flow team design" in x]
    assert len(lines) == 1
    assert env.records() == []


# ---- R4 起動行に PARALLEL_TEAM ----

def test_r4_1_launch_line_has_team_and_role(env: Env):
    env.labels(12, "team:design")
    (line,) = launch_lines(env.dry("12-logo").stdout)

    assert 'PARALLEL_TEAM="design"' in line and "PARALLEL_ROLE=child" in line


def test_r4_2_dev_has_team_too(env: Env):
    (line,) = launch_lines(env.dry("13-api").stdout)

    assert 'PARALLEL_TEAM="dev"' in line


def test_r4_3_real_launch_has_team(env: Env):
    env.labels(12, "team:design")
    env.run("12-logo")

    (sent,) = env.log("sends.log")
    assert 'PARALLEL_TEAM="design"' in sent


# ---- R5 窓の名前 ----

def _dry_window(out: str) -> str:
    m = re.search(r"の窓 '([^']*)' で", out)
    assert m, out
    return m.group(1)


@pytest.mark.parametrize("args, label, want", [
    (["13-api"], None, "13"),
    (["12-logo"], "team:design", "design-12"),
    (["chore-cleanup"], None, "chore"),
    (["--team", "docs", "chore-cleanup"], None, "docs-chore"),
])
def test_r5_names(env: Env, args: list[str], label: str | None, want: str):
    if label:
        env.labels(12, label)
    env.run(*args)

    assert env.opens() == [want]


def test_r5_5_same_name_uses_whole_name_for_other_team(env: Env):
    env.labels(12, "team:design")
    env.windows("design-12")
    env.run("12-logo")

    assert env.opens() == ["design-12-logo"]


def test_r5_6_same_name_uses_whole_name_for_dev(env: Env):
    env.windows("13")
    env.run("13-api")

    assert env.opens() == ["13-api"]


def test_r5_7_same_number_of_another_team_does_not_clash(env: Env):
    env.labels(12, "team:design")
    env.windows("12")
    env.run("12-logo")

    assert env.opens() == ["design-12"]


def test_r5_8_dry_run_uses_the_same_rule(env: Env):
    env.labels(12, "team:design")

    assert _dry_window(env.dry("12-logo").stdout) == "design-12"


def test_r5_8_dry_run_uses_the_whole_name_on_a_clash(env: Env):
    env.labels(12, "team:design")
    env.windows("design-12", "13")

    assert _dry_window(env.dry("12-logo").stdout) == "design-12-logo"
    assert _dry_window(env.dry("13-api").stdout) == "13-api"


# ---- R6 班ごとの枠 ----

def test_r6_1_other_team_limit_is_two(env: Env):
    env.labels(12, "team:design")
    env.windows("design-3", "design-4")
    res = env.run("12-logo")

    assert res.returncode == 1
    assert "design" in res.stderr and "上限 2" in res.stderr
    assert "動いている: 2" in res.stderr and "起動しようとした: 1" in res.stderr
    assert env.worktrees() == [] and env.opens() == []


def test_r6_2_up_to_the_limit_is_fine(env: Env):
    env.labels(12, "team:design")
    env.windows("design-3")
    res = env.run("12-logo")

    assert res.returncode == 0, res.stderr
    assert env.opens() == ["design-12"]


def test_r6_3_dev_limit_ignores_other_teams(env: Env):
    env.windows("1", "2", "3", "4", "design-5", "design-6")

    assert env.run("13-api").returncode == 0


def test_r6_4_dev_limit_exceeded(env: Env):
    env.windows("1", "2", "3", "4", "5")

    assert env.run("13-api").returncode == 1


def test_r6_5_team_is_read_from_the_window_prefix(env: Env):
    env.labels(14, "team:research")
    env.windows("research-7", "research-8")

    assert env.run("14-survey").returncode == 1


def test_r6_7_mixed_teams_are_fine(env: Env):
    env.labels(11, "team:design")
    env.labels(12)
    res = env.run("11-a", "12-b")

    assert res.returncode == 0, res.stderr
    assert env.opens() == ["design-11", "12"]


def test_r6_8_one_team_over_means_nothing_starts(env: Env):
    env.labels(11, "team:design")
    env.labels(12)
    env.windows("design-3", "design-4")
    res = env.run("11-a", "12-b")

    assert res.returncode == 1
    assert env.worktrees() == [] and env.opens() == []


def test_r6_9_adding_two_to_one_team_exceeds(env: Env):
    env.labels(11, "team:docs")
    env.labels(12, "team:docs")
    env.windows("docs-3")
    res = env.run("11-a", "12-b")

    assert res.returncode == 1
    assert "起動しようとした: 2" in res.stderr
    assert env.worktrees() == []


def test_r6_10_board_setting_for_the_team(env: Env):
    env.labels(12, "team:design")
    env.setting(max_children_design=3)
    env.windows("design-3", "design-4")
    res = env.run("12-logo")

    assert res.returncode == 0, res.stderr
    assert env.opens() == ["design-12"]


def test_r6_11_zero_means_no_start(env: Env):
    env.setting(max_children_test=0)
    res = env.run("--team", "test", "12-x")

    assert res.returncode == 1
    assert env.worktrees() == []


def test_r6_12_force_ignores_the_limit(env: Env):
    env.labels(12, "team:design")
    env.windows("design-3", "design-4")

    res = env.run("--force", "12-logo")

    assert res.returncode == 0, res.stderr
    assert env.opens() == ["design-12"]


def test_r6_13_dry_run_is_not_stopped(env: Env):
    env.labels(12, "team:design")
    env.windows("design-3", "design-4")

    res = env.dry("12-logo")

    assert res.returncode == 0, res.stderr
    assert teams_of_launches(res.stdout) == ["design"]


def test_r6_14_parallel_max_is_for_dev_only(env: Env):
    env.labels(12, "team:design")
    env.windows("design-3")

    res = env.run("12-logo", PARALLEL_MAX="1")

    assert res.returncode == 0, res.stderr
    assert env.opens() == ["design-12"]


# ---- R7 --status は班ごとに数と空き枠 ----

def _status(env: Env) -> str:
    res = env.run("--status")
    assert res.returncode == 0, res.stderr
    return res.stdout


def _team_line(out: str, prefix: str, team: str) -> str | None:
    """prefix で始まる行のうち、その班(コードか名前)が入っているもの。"""
    names = {"dev": "開発班", "design": "デザイン班", "research": "調査班", "test": "テスト班", "docs": "文書班"}
    for line in out.splitlines():
        if line.startswith(prefix) and (team in line or names[team] in line):
            return line
    return None


def test_r7_1_no_children_shows_only_dev(env: Env):
    out = _status(env)

    assert "動いている子: 0 / 上限 5" in _team_line(out, "動いている子", "dev")
    assert "空き枠: 5" in _team_line(out, "空き枠", "dev")
    assert _team_line(out, "動いている子", "design") is None


def test_r7_2_teams_with_children_are_shown(env: Env):
    env.windows("1", "design-12")
    out = _status(env)

    assert "動いている子: 1 / 上限 5" in _team_line(out, "動いている子", "dev")
    assert "空き枠: 4" in _team_line(out, "空き枠", "dev")
    assert "動いている子: 1 / 上限 2" in _team_line(out, "動いている子", "design")
    assert "空き枠: 1" in _team_line(out, "空き枠", "design")
    for t in ("research", "test", "docs"):
        assert _team_line(out, "動いている子", t) is None


def test_r6_6_windows_without_prefix_count_as_dev(env: Env):
    env.windows("chore", "design-9-x")
    out = _status(env)

    assert "動いている子: 1 / 上限 5" in _team_line(out, "動いている子", "dev")
    assert "動いている子: 1 / 上限 2" in _team_line(out, "動いている子", "design")


def test_r7_4_vacancy_is_not_negative(env: Env):
    env.windows("design-1", "design-2", "design-3")
    out = _status(env)

    assert "動いている子: 3 / 上限 2" in _team_line(out, "動いている子", "design")
    assert "空き枠: 0" in _team_line(out, "空き枠", "design")


def test_r7_5_child_list_and_todo_candidates_stay(env: Env):
    env.windows("1", "design-12")
    env.env_extra["PARALLEL_BOARD"] = "o/1"
    out = _status(env)

    assert re.search(r"^\s+1\s+design-12\s", out, re.M)
    assert "Todo の候補" in out


# ---- R8 指示の「班: <班>」 ----

def _prompt(out: str) -> str:
    return out.split("---- 渡す指示 ----\n", 1)[1].split("------------------", 1)[0]


def _with_agent(env: Env) -> None:
    (env.root / ".claude" / "agents").mkdir(parents=True)
    (env.root / ".claude" / "agents" / "issue-worker.md").write_text("x")


@pytest.mark.parametrize("agent", [False, True], ids=["prompt", "kickoff(agent)"])
def test_r8_1_2_team_line_follows_the_branch_line(env: Env, agent: bool):
    env.labels(12, "team:design")
    if agent:
        _with_agent(env)
    lines = _prompt(env.dry("12-logo").stdout).splitlines()

    assert lines.count("班: design") == 1
    i = lines.index("班: design")
    assert "ブランチ" in lines[i - 1]


@pytest.mark.parametrize("agent", [False, True], ids=["prompt", "kickoff(agent)"])
def test_r8_3_dev_has_no_team_line(env: Env, agent: bool):
    if agent:
        _with_agent(env)
    prompt = _prompt(env.dry("13-api").stdout)

    assert not [x for x in prompt.splitlines() if x.startswith("班:")]


@pytest.mark.parametrize("agent", [False, True], ids=["prompt", "kickoff(agent)"])
@pytest.mark.parametrize("name", ["13-api", "chore-tidy"])
def test_r8_4_dev_prompt_is_the_same_as_before(env: Env, tmp_path: Path, agent: bool, name: str):
    """9feddb2 の parallel.sh の同じ入力の出力と 1 字も違わない。"""
    if agent:
        _with_agent(env)
    old = tmp_path / "old"
    old.mkdir()
    for f in ("parallel.sh", "state.sh"):
        src = subprocess.run(["git", "show", f"9feddb2:dev-flow/parallel/{f}"], cwd=REPO, check=True,
                             capture_output=True, text=True).stdout
        (old / f).write_text(src)
    extra = {"PARALLEL_TEST_CMD": "uvx pytest -q", "PARALLEL_EXTRA": "追加の決まり X"}
    want = subprocess.run(["bash", str(old / "parallel.sh"), "--dry-run", name], capture_output=True, text=True,
                          env={"PATH": "/usr/bin:/bin", "HOME": str(env.tmp), "PARALLEL_ROOT": str(env.root),
                               "PARALLEL_PROJECT": "p", "PARALLEL_SESSION": "s", "PARALLEL_WORKTREE_DIR": str(env.wt),
                               "BOARD_ROOT": str(env.board), "PARALLEL_LEAN": "0", "PARALLEL_HUB": "p-hub", **extra},
                          timeout=30)
    assert want.returncode == 0, want.stderr

    got = env.dry(name, **extra)

    assert _prompt(got.stdout) == _prompt(want.stdout)


def test_r8_5_matches_instructions_sh(env: Env):
    got = _prompt(env.dry("13-api", PARALLEL_TEST_CMD="uvx pytest -q").stdout)
    res = subprocess.run(["bash", str(REPO / "dev-flow/parallel/teams/instructions.sh"), "dev", "member", "13-api",
                          f"{env.wt}/13-api", "(dry-run)"], capture_output=True, text=True, timeout=10,
                         env={"PATH": "/usr/bin:/bin", "HOME": str(env.tmp), "PARALLEL_HUB": "p-hub",
                              "PARALLEL_ROOT": str(env.root), "PARALLEL_PROJECT": "p", "PARALLEL_SESSION": "s",
                              "BOARD_ROOT": str(env.board), "PARALLEL_TEST_CMD": "uvx pytest -q"})

    assert res.returncode == 0, res.stderr
    assert res.stdout == got


# ---- R9 README と使い方の文 ----

README = REPO / "dev-flow" / "parallel" / "README.md"


def _label_lines() -> dict[str, str]:
    out: dict[str, str] = {}
    for line in README.read_text(encoding="utf-8").splitlines():
        m = re.search(r"gh label create team:(\w+)", line)
        if m:
            out[m.group(1)] = line
    return out


def test_r9_1_label_commands_for_five_teams():
    lines = _label_lines()

    assert sorted(lines) == ["design", "dev", "docs", "research", "test"]
    assert all("--force" in line for line in lines.values())


def test_r9_2_description_is_the_team_name():
    import teams

    lines = _label_lines()
    assert len(lines) == 5
    for t, line in lines.items():
        assert f'--description "{teams.NAMES[t]}"' in line


def test_r9_3_label_decides_the_team_in_order():
    text = README.read_text(encoding="utf-8")
    paragraph = next(p for p in text.split("\n\n") if "team:" in p and "--team" in p and "dev" in p
                     and "gh label create" not in p)

    assert paragraph.index("--team") < paragraph.index("team:") < paragraph.rindex("dev")


def test_r9_4_usage_text(env: Env):
    res = env.run()

    assert res.returncode == 0
    for needle in ("--team", "PARALLEL_TEAM", "design-", "班ごとの枠"):
        assert needle in res.stdout, needle

"""#37 班員の指示と報告先、班の文面。例の ID は docs/test-cases/37-team-leaders.md の R6 と R18。"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

from test_team_members import Env

REPO = Path(__file__).resolve().parents[2]
INSTRUCTIONS = REPO / "dev-flow" / "parallel" / "teams" / "instructions.sh"
TEAMS = ["dev", "design", "research", "test", "docs"]


@pytest.fixture
def env(tmp_path: Path) -> Env:
    return Env(tmp_path)


def _with_agent(env: Env) -> None:
    (env.root / ".claude" / "agents").mkdir(parents=True)
    (env.root / ".claude" / "agents" / "issue-worker.md").write_text("x")


def _prompt(res: subprocess.CompletedProcess) -> str:
    assert res.returncode == 0, res.stderr
    return res.stdout.split("---- 渡す指示 ----\n", 1)[1].split("------------------", 1)[0]


def _launch_line(res: subprocess.CompletedProcess) -> str:
    assert res.returncode == 0, res.stderr
    (line,) = [x for x in res.stdout.splitlines() if "PARALLEL_ROLE=child" in x]
    return line


def _member(env: Env, team: str, name: str, hub: str = "p-hub") -> str:
    """parallel.sh と同じ名前・作業ツリー・ブランチ(dry-run)で instructions.sh が出す班員の文面。"""
    res = subprocess.run(["bash", str(INSTRUCTIONS), team, "member", name, f"{env.wt}/{name}", "(dry-run)"],
                         capture_output=True, text=True, timeout=10,
                         env={"PATH": "/usr/bin:/bin", "HOME": str(env.tmp), "PARALLEL_ROOT": str(env.root),
                              "PARALLEL_PROJECT": "p", "PARALLEL_HUB": hub, "BOARD_ROOT": str(env.board)})
    assert res.returncode == 0, res.stderr
    return res.stdout


def _design(env: Env, **kv: str) -> subprocess.CompletedProcess:
    env.labels(12, "team:design")
    return env.dry("12-logo", **kv)


def _without_team_line(prompt: str) -> str:
    return prompt.replace("班: design\n", "", 1)


# ---- R6 班員の指示と報告先 ----

def test_r6_1_another_team_gets_its_own_text(env: Env):
    prompt = _prompt(_design(env))

    assert prompt.splitlines()[1] == "班: design"
    assert _without_team_line(prompt) == _member(env, "design", "12-logo")


def test_r6_2_no_agent_flag_for_another_team_even_with_a_definition(env: Env):
    _with_agent(env)
    res = _design(env)

    assert "--agent" not in _launch_line(res)
    assert _without_team_line(_prompt(res)) == _member(env, "design", "12-logo")


def test_r6_3_dev_with_a_definition_gets_the_short_text(env: Env):
    _with_agent(env)
    res = env.dry("13-api")

    assert "--agent issue-worker " in _launch_line(res)
    assert "agent 定義 (issue-worker) の手順どおり" in _prompt(res)


def test_r6_4_dev_without_a_definition_gets_the_team_text(env: Env):
    res = env.dry("13-api")

    assert "--agent" not in _launch_line(res)
    assert _prompt(res) == _member(env, "dev", "13-api")


def test_r6_5_reports_to_the_lead_when_its_window_exists(env: Env):
    env.windows("design-lead")
    res = _design(env)

    assert 'PARALLEL_HUB="p-design-lead"' in _launch_line(res)
    assert _without_team_line(_prompt(res)) == _member(env, "design", "12-logo", hub="p-design-lead")
    assert "p-hub" not in _prompt(res)


def test_r6_5_real_launch_and_short_text_use_the_lead_too(env: Env):
    _with_agent(env)
    env.windows("dev-lead")
    res = env.dry("13-api")

    assert 'PARALLEL_HUB="p-dev-lead"' in _launch_line(res)
    assert "「p-dev-lead」" in _prompt(res) and "p-hub" not in _prompt(res)
    assert env.run("13-api").returncode == 0
    assert 'PARALLEL_HUB="p-dev-lead"' in env.log("sends.log")[0]


def test_r6_6_without_the_window_reports_to_the_pm(env: Env):
    res = _design(env)

    assert 'PARALLEL_HUB="p-hub"' in _launch_line(res)
    assert "「p-hub」" in _prompt(res) and "design-lead" not in _prompt(res)


@pytest.mark.parametrize("window", ["test-lead", "design-lead-old", "x-design-lead"])
def test_r6_7_other_windows_do_not_matter(env: Env, window: str):
    env.windows(window)

    assert 'PARALLEL_HUB="p-hub"' in _launch_line(_design(env))


def test_r6_without_a_pm_name_nothing_is_made_up(env: Env):
    env.windows("design-lead")

    assert 'PARALLEL_HUB=""' in _launch_line(_design(env, PARALLEL_HUB=""))


def test_r6_8_team_line_and_persona_stay(env: Env):
    prompt = _prompt(_design(env, PARALLEL_PERSONA="cool:落ち着いて"))

    assert prompt.splitlines().count("班: design") == 1
    assert "flow persona cool -- \"落ち着いて\"" in prompt


# ---- R18 文面 ----

def _text(env: Env, team: str, *args: str) -> str:
    res = subprocess.run(["bash", str(INSTRUCTIONS), team, *args], capture_output=True, text=True, timeout=10,
                         env={"PATH": "/usr/bin:/bin", "HOME": str(env.tmp), "PARALLEL_ROOT": str(env.root),
                              "PARALLEL_HUB": "p-hub"})
    assert res.returncode == 0, res.stderr
    return res.stdout


def _lead_text(env: Env, team: str) -> str:
    return _text(env, team, "lead")


def _line_starting(text: str, head: str) -> str:
    (line,) = [x for x in text.splitlines() if x.startswith(head)]
    return line


@pytest.mark.parametrize("team", TEAMS)
def test_r18_1_member_is_told_about_kind(env: Env, team: str):
    out = _text(env, team, "member", "12-foo", "/w/12-foo", "feat/12-foo")

    assert "flow stuck \"<理由>\" --kind user|team|cross" in out
    for needle in ("user=ユーザーにしか決められない", "team=班の中で解ける", "cross=班をまたぐ", "付け忘れはリーダーが仕分ける"):
        assert needle in out


@pytest.mark.parametrize("team", TEAMS)
def test_r18_2_lead_checks_the_pr_draft(env: Env, team: str):
    out = _lead_text(env, team)

    assert f"{REPO}/dev-flow/parallel/check-pr.sh {env.root} <ブランチ> <番号>" in out
    assert 'flow report --check "<結果を 1 行>" --topic <番号>' in out


@pytest.mark.parametrize("team", TEAMS)
def test_r18_3_lead_asks_the_pm_to_merge(env: Env, team: str):
    out = _lead_text(env, team)

    assert "flow merge-request <PR の URL> --topic <番号>" in out
    assert "自分ではマージしません" in out


@pytest.mark.parametrize("team", TEAMS)
def test_r18_4_lead_knows_tell_and_send_message(env: Env, team: str):
    out = _lead_text(env, team)

    assert "flow tell" in out
    assert "班員への返事は SendMessage" in out
    assert f"parallel.sh --team {team} <番号>-<slug>" in out


@pytest.mark.parametrize("team", TEAMS)
def test_r18_5_lead_asks_the_user_directly(env: Env, team: str):
    out = _lead_text(env, team)

    assert "flow ask" in out and "--topic" in out


@pytest.mark.parametrize("team", TEAMS)
def test_r18_6_lead_handles_each_kind(env: Env, team: str):
    out = _lead_text(env, team)

    assert "班員へ返します" in _line_starting(out, "- team …")
    assert "flow report" in _line_starting(out, "- cross …")
    assert "手は要りません" in _line_starting(out, "- user …")
    assert "仕分け" in _line_starting(out, "- 種類なし …")


@pytest.mark.parametrize("team", TEAMS)
def test_r18_lead_text_fits_in_a_tmux_command(env: Env, team: str):
    """tmux に引数で渡すので、8KB 未満(上限は 16KB ほど)。"""
    assert len(_lead_text(env, team).encode()) < 8000


def test_r18_7_short_text_has_kind(env: Env):
    _with_agent(env)
    prompt = _prompt(env.dry("13-api"))

    assert "flow stuck \"<理由>\" --kind user|team|cross" in prompt
    assert "hub へ" not in prompt

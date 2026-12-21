"""instructions.sh: 班ごとの指示文(班員・リーダー)を、差し込み口を埋めて出す。"""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
TEAMS_DIR = REPO / "dev-flow" / "parallel" / "teams"
INSTRUCTIONS = TEAMS_DIR / "instructions.sh"
PARALLEL = REPO / "dev-flow" / "parallel" / "parallel.sh"
TEAMS = ["dev", "design", "research", "test", "docs"]


def _env(tmp_path: Path, **extra: str) -> dict[str, str]:
    root = tmp_path / "root"
    root.mkdir(exist_ok=True)
    env = {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "PARALLEL_HUB": "lead-x",
           "PARALLEL_ROOT": str(root), "BOARD_ROOT": str(tmp_path / "devflow"),
           "PARALLEL_SESSION": "no-such-session-x"}
    env.update(extra)
    return env


def _run(tmp_path: Path, *args: str, env: dict[str, str] | None = None, cwd: Path | None = None):
    return subprocess.run(["bash", str(INSTRUCTIONS), *args], capture_output=True, text=True,
                          env=_env(tmp_path) if env is None else env, cwd=cwd, timeout=10)


# ---- R7 使い方の違い ----

def _assert_usage_error(res: subprocess.CompletedProcess):
    assert res.returncode == 1
    assert res.stdout == ""


def test_r7_1_unknown_team(tmp_path: Path):
    res = _run(tmp_path, "sales", "member", "12-foo", "/w/12-foo", "feat/12-foo")
    _assert_usage_error(res)
    assert res.stderr.strip() != ""


def test_r7_2_unknown_role(tmp_path: Path):
    _assert_usage_error(_run(tmp_path, "dev", "boss"))


def test_r7_3_member_with_too_few_args(tmp_path: Path):
    _assert_usage_error(_run(tmp_path, "dev", "member", "12-foo", "/w/12-foo"))


def test_r7_4_lead_with_extra_arg(tmp_path: Path):
    _assert_usage_error(_run(tmp_path, "dev", "lead", "extra"))


def test_r7_5_no_args(tmp_path: Path):
    _assert_usage_error(_run(tmp_path))


# ---- R1 dev の班員の文面は parallel.sh の渡す指示と 1 字も違わない ----

def _parallel_prompt(tmp_path: Path, name: str, **extra: str) -> str:
    """同じ環境で parallel.sh --dry-run が出す「渡す指示」(agent 定義なし)。作業ツリーは /w/<名前>。"""
    env = _env(tmp_path, PARALLEL_WORKTREE_DIR="/w", **extra)
    res = subprocess.run(["bash", str(PARALLEL), "--dry-run", name], capture_output=True, text=True,
                         env=env, timeout=10)
    assert res.returncode == 0, res.stderr
    return res.stdout.split("---- 渡す指示 ----\n", 1)[1].split("------------------", 1)[0]


# parallel.sh --dry-run のブランチは、作る前なので "(dry-run)" と出る。同じ値を渡して比べる
DRY_BRANCH = "(dry-run)"


def test_r1_1_dev_member_matches_parallel_sh(tmp_path: Path):
    extra = {"PARALLEL_TEST_CMD": "uvx pytest -q"}
    want = _parallel_prompt(tmp_path, "12-foo", **extra)
    res = _run(tmp_path, "dev", "member", "12-foo", "/w/12-foo", DRY_BRANCH, env=_env(tmp_path, **extra))
    assert res.returncode == 0, res.stderr
    assert res.stdout == want


def test_r1_2_dev_member_without_issue_matches_parallel_sh(tmp_path: Path):
    extra = {"PARALLEL_TEST_CMD": "uvx pytest -q"}
    want = _parallel_prompt(tmp_path, "chore-tidy", **extra)
    assert "gh issue view" not in want
    res = _run(tmp_path, "dev", "member", "chore-tidy", "/w/chore-tidy", DRY_BRANCH, env=_env(tmp_path, **extra))
    assert res.returncode == 0, res.stderr
    assert res.stdout == want


def test_r1_3_dev_member_with_extra_matches_parallel_sh(tmp_path: Path):
    extra = {"PARALLEL_TEST_CMD": "uvx pytest -q", "PARALLEL_EXTRA": "追加の決まり X"}
    want = _parallel_prompt(tmp_path, "12-foo", **extra)
    res = _run(tmp_path, "dev", "member", "12-foo", "/w/12-foo", DRY_BRANCH, env=_env(tmp_path, **extra))
    assert res.stdout == want
    assert "追加の決まり X" in res.stdout


def test_r1_4_hub_name_is_filled_in(tmp_path: Path):
    res = _run(tmp_path, "dev", "member", "12-foo", "/w/12-foo", "feat/12-foo",
               env=_env(tmp_path, PARALLEL_HUB="lead-y"))
    assert "lead-y" in res.stdout
    assert "lead-x" not in res.stdout


def test_r1_extra_cases_without_hub_or_test_cmd_also_match(tmp_path: Path):
    # 報告先が空・テストの実行方法が無い・値に & \ / が入る、の組み合わせでも parallel.sh と一致する
    for extra in ({"PARALLEL_HUB": ""},
                  {"PARALLEL_HUB": "", "PARALLEL_EXTRA": "a & b \\1 / c\n2 行目"},
                  {"PARALLEL_EXTRA": "x & y \\n / z", "PARALLEL_TEST_CMD": "make a&b"}):
        want = _parallel_prompt(tmp_path, "12-foo", **extra)
        res = _run(tmp_path, "dev", "member", "12-foo", "/w/12-foo", DRY_BRANCH, env=_env(tmp_path, **extra))
        assert res.stdout == want

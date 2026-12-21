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

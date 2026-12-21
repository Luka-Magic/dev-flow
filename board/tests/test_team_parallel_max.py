"""R6: parallel.sh --max [--team <班>] は班の枠と出所を 1 行で出す。"""
from __future__ import annotations

import subprocess
from pathlib import Path

PARALLEL = Path(__file__).resolve().parents[2] / "dev-flow" / "parallel" / "parallel.sh"


def _run(tmp_path: Path, args: list[str], env_max: str | None = None, setting: str | None = None):
    root = tmp_path / "sample_app"
    root.mkdir(exist_ok=True)
    board = tmp_path / "devflow"
    if setting is not None:
        (board / "settings").mkdir(parents=True, exist_ok=True)
        (board / "settings" / "sample_app.json").write_text(setting)
    env = {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "PARALLEL_ROOT": str(root), "BOARD_ROOT": str(board)}
    if env_max is not None:
        env["PARALLEL_MAX"] = env_max
    return subprocess.run(["bash", str(PARALLEL), *args], capture_output=True, text=True, env=env, timeout=10)


def _ok(tmp_path: Path, args: list[str], env_max: str | None = None, setting: str | None = None) -> str:
    res = _run(tmp_path, args, env_max, setting)
    assert res.returncode == 0, res.stderr
    return res.stdout.strip()


def test_r6_1_other_team_defaults_to_two_ignoring_parallel_max(tmp_path: Path):
    assert _ok(tmp_path, ["--max", "--team", "design"], env_max="9") == "2（既定）"


def test_r6_2_board_setting_for_the_team(tmp_path: Path):
    assert _ok(tmp_path, ["--max", "--team", "design"], setting='{"max_children_design":3}') == "3（board の設定）"


def test_r6_3_without_team_it_is_dev_and_parallel_max_applies(tmp_path: Path):
    assert _ok(tmp_path, ["--max"], env_max="4") == "4（PARALLEL_MAX）"


def test_r6_4_dev_defaults_to_five(tmp_path: Path):
    assert _ok(tmp_path, ["--max"]) == "5（既定）"


def test_r6_5_old_key_is_a_board_setting_for_dev(tmp_path: Path):
    assert _ok(tmp_path, ["--max"], setting='{"max_children":6}') == "6（board の設定）"


def test_r6_6_team_may_come_before_max(tmp_path: Path):
    assert _ok(tmp_path, ["--team", "test", "--max"], setting='{"max_children_test":1}') == "1（board の設定）"


def test_r6_7_unknown_team_is_refused(tmp_path: Path):
    res = _run(tmp_path, ["--max", "--team", "sales"])

    assert res.returncode == 1
    assert "sales" in res.stderr
    assert res.stdout == ""

"""parallel.sh は、board の設定の数を PARALLEL_MAX より優先して読む(--max で確かめられる)。"""
from __future__ import annotations

import subprocess
from pathlib import Path

PARALLEL = Path(__file__).resolve().parents[2] / "dev-flow" / "parallel" / "parallel.sh"


def _max(tmp_path: Path, env_max: str | None, setting: str | None) -> str:
    root = tmp_path / "sample_app"
    root.mkdir(exist_ok=True)
    board = tmp_path / "devflow"
    if setting is not None:
        (board / "settings").mkdir(parents=True, exist_ok=True)
        (board / "settings" / "sample_app.json").write_text(setting)
    env = {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "PARALLEL_ROOT": str(root), "BOARD_ROOT": str(board)}
    if env_max is not None:
        env["PARALLEL_MAX"] = env_max
    res = subprocess.run(["bash", str(PARALLEL), "--max"], capture_output=True, text=True, env=env, timeout=10)
    assert res.returncode == 0, res.stderr
    return res.stdout.strip()


def test_board_setting_wins_over_the_wrapper_default(tmp_path: Path):
    assert _max(tmp_path, "3", '{"max_children_dev": 5}') == "5（board の設定）"


def test_without_a_setting_the_wrapper_default_is_used(tmp_path: Path):
    assert _max(tmp_path, "3", None) == "3（PARALLEL_MAX）"
    assert _max(tmp_path, None, '{"note": 1}') == "5（既定）"
    assert _max(tmp_path, "2", "{broken") == "2（PARALLEL_MAX）"


def test_wrapper_default_without_parallel_max_is_five(tmp_path: Path):
    assert _max(tmp_path, None, None) == "5（既定）"


def test_team_option_without_a_value_is_refused_with_a_message(tmp_path: Path):
    root = tmp_path / "sample_app"
    root.mkdir()
    env = {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "PARALLEL_ROOT": str(root), "BOARD_ROOT": str(tmp_path / "b")}
    res = subprocess.run(["bash", str(PARALLEL), "--max", "--team"], capture_output=True, text=True, env=env, timeout=10)
    assert res.returncode == 1
    assert "--team" in res.stderr

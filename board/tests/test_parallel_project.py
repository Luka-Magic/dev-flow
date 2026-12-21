"""parallel.sh: プロジェクト名(PARALLEL_PROJECT)で board の設定・BOARD_PROJECT・質問票の project を揃える(#40)。

例の ID は docs/test-cases/40-slots-name.md の R1〜R5。
"""
from __future__ import annotations

import subprocess
from pathlib import Path

PARALLEL = Path(__file__).resolve().parents[2] / "dev-flow" / "parallel" / "parallel.sh"


def _run(tmp_path: Path, args: list[str], project: str | None = None, folder: str = "dev-flow",
         setting: dict[str, str] | None = None, agent: bool = False,
         extra_env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    root = tmp_path / folder
    root.mkdir(exist_ok=True)
    if agent:
        (root / ".claude" / "agents").mkdir(parents=True, exist_ok=True)
        (root / ".claude" / "agents" / "issue-worker.md").write_text("x")
    board = tmp_path / "board"
    for name, body in (setting or {}).items():
        (board / "settings").mkdir(parents=True, exist_ok=True)
        (board / "settings" / f"{name}.json").write_text(body)
    env = {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "PARALLEL_ROOT": str(root), "BOARD_ROOT": str(board),
           "PARALLEL_HUB": "h", **(extra_env or {})}
    if project is not None:
        env["PARALLEL_PROJECT"] = project
    return subprocess.run(["bash", str(PARALLEL), *args], capture_output=True, text=True, env=env, timeout=10)


def test_R1_1_reads_the_setting_named_by_parallel_project(tmp_path: Path):
    res = _run(tmp_path, ["--max"], project="dev-flow-board", setting={"dev-flow-board": '{"max_children":5}'},
               extra_env={"PARALLEL_MAX": "2"})
    assert res.stdout.strip() == "5（board の設定）"


def test_R1_2_folder_name_setting_is_not_read_when_project_is_set(tmp_path: Path):
    res = _run(tmp_path, ["--max"], project="dev-flow-board", setting={"dev-flow": '{"max_children":4}'},
               extra_env={"PARALLEL_MAX": "2"})
    assert res.stdout.strip() == "2（PARALLEL_MAX）"


def test_R1_3_without_project_the_folder_name_is_used(tmp_path: Path):
    res = _run(tmp_path, ["--max"], setting={"dev-flow": '{"max_children":4}'}, extra_env={"PARALLEL_MAX": "2"})
    assert res.stdout.strip() == "4（board の設定）"


def test_R1_4_empty_project_is_the_same_as_unset(tmp_path: Path):
    res = _run(tmp_path, ["--max"], project="", setting={"dev-flow": '{"max_children":4}'},
               extra_env={"PARALLEL_MAX": "2"})
    assert res.stdout.strip() == "4（board の設定）"


def test_R2_1_unusable_character_is_refused_for_max(tmp_path: Path):
    res = _run(tmp_path, ["--max"], project="dev flow", setting={"dev-flow": '{"max_children":4}'},
               extra_env={"PARALLEL_MAX": "2"})
    assert res.returncode == 1
    assert res.stderr.strip()
    assert "（board の設定）" not in res.stdout and "（PARALLEL_MAX）" not in res.stdout


def test_R2_2_path_separator_is_refused_for_dry_run_and_nothing_is_made(tmp_path: Path):
    res = _run(tmp_path, ["--dry-run", "7-foo"], project="../x")
    assert res.returncode == 1
    assert "起動" not in res.stdout and "渡す指示" not in res.stdout and "作ります" not in res.stdout
    assert not (tmp_path / "dev-flow" / ".claude" / "worktrees").exists()


def test_R2_3_status_is_refused_too(tmp_path: Path):
    assert _run(tmp_path, ["--status"], project="a/b").returncode == 1


def test_R2_4_eighty_characters_pass(tmp_path: Path):
    assert _run(tmp_path, ["--max"], project="a" * 80).returncode == 0


def test_R2_5_eighty_one_characters_are_refused(tmp_path: Path):
    assert _run(tmp_path, ["--max"], project="a" * 81).returncode == 1


def test_R2_6_folder_name_is_not_checked(tmp_path: Path):
    res = _run(tmp_path, ["--max"], folder="my.repo")
    assert res.returncode == 0, res.stderr


def _launch_line(res: subprocess.CompletedProcess) -> str:
    assert res.returncode == 0, res.stderr
    return next(ln for ln in res.stdout.splitlines() if "で " in ln and "claude" in ln and "tmux セッション" in ln)


def test_R3_1_launch_line_passes_the_project_name(tmp_path: Path):
    line = _launch_line(_run(tmp_path, ["--dry-run", "7-foo"], project="dev-flow-board"))
    assert 'BOARD_PROJECT="dev-flow-board"' in line


def test_R3_2_without_project_the_folder_name_is_passed(tmp_path: Path):
    line = _launch_line(_run(tmp_path, ["--dry-run", "7-foo"]))
    assert 'BOARD_PROJECT="dev-flow"' in line


def test_R3_3_callers_board_project_is_not_used(tmp_path: Path):
    line = _launch_line(_run(tmp_path, ["--dry-run", "7-foo"], project="dev-flow-board",
                             extra_env={"BOARD_PROJECT": "other"}))
    assert 'BOARD_PROJECT="dev-flow-board"' in line
    assert "other" not in line


def _prompt(res: subprocess.CompletedProcess) -> str:
    assert res.returncode == 0, res.stderr
    return res.stdout.split("---- 渡す指示 ----\n", 1)[1].split("------------------", 1)[0]


def test_R4_1_prompt_tells_the_child_to_write_project_in_the_grill_json(tmp_path: Path):
    assert '"project": "dev-flow-board"' in _prompt(_run(tmp_path, ["--dry-run", "7-foo"], project="dev-flow-board"))


def test_R4_2_kickoff_with_an_agent_definition_has_it_too(tmp_path: Path):
    res = _run(tmp_path, ["--dry-run", "7-foo"], project="dev-flow-board", agent=True)
    assert "agent 定義 (issue-worker)" in _prompt(res)  # kickoff_for の形
    assert '"project": "dev-flow-board"' in _prompt(res)


def test_R4_3_without_project_the_folder_name_is_written(tmp_path: Path):
    for agent in (False, True):
        assert '"project": "dev-flow"' in _prompt(_run(tmp_path, ["--dry-run", "7-foo"], agent=agent))


def test_R5_1_project_name_is_not_the_tmux_session(tmp_path: Path):
    line = _launch_line(_run(tmp_path, ["--dry-run", "7-foo"], project="dev-flow-board"))
    assert "セッション 'dev-flow'" in line


def test_R5_2_explicit_session_is_kept(tmp_path: Path):
    line = _launch_line(_run(tmp_path, ["--dry-run", "7-foo"], project="x", extra_env={"PARALLEL_SESSION": "s1"}))
    assert "セッション 's1'" in line

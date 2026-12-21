"""parallel.sh: 子への指示に、性格の有無によらず flow status の決まりが入る。例の ID は docs/test-cases/10-status-feeling.md。"""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PARALLEL = ROOT / "dev-flow" / "parallel" / "parallel.sh"
NEEDLES = ("flow status", "ok", "stuck", "--mood")


def _dry(tmp_path: Path, persona: str | None, agent: bool) -> subprocess.CompletedProcess:
    root = tmp_path / "sample_app"
    root.mkdir(exist_ok=True)
    if agent:
        (root / ".claude" / "agents").mkdir(parents=True, exist_ok=True)
        (root / ".claude" / "agents" / "issue-worker.md").write_text("x")
    env = {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "PARALLEL_ROOT": str(root),
           "BOARD_ROOT": str(tmp_path / "devflow"), "PARALLEL_HUB": "sample_app-hub", "PARALLEL_SESSION": "no-such-session-x"}
    if persona is not None:
        env["PARALLEL_PERSONA"] = persona
    return subprocess.run(["bash", str(PARALLEL), "--dry-run", "10-status"], capture_output=True, text=True,
                          env=env, timeout=10)


def _prompt(out: str) -> str:
    return out.split("---- 渡す指示 ----\n", 1)[1].split("------------------", 1)[0]


@pytest.mark.parametrize("agent", [False, True], ids=["prompt", "kickoff(agent)"])
def test_r6_1_prompt_without_persona_has_flow_status(tmp_path: Path, agent: bool):
    """R6-1: 性格なしの子への指示に flow status の決まりが入る。"""
    res = _dry(tmp_path, None, agent)
    assert res.returncode == 0, res.stderr
    prompt = _prompt(res.stdout)

    assert all(n in prompt for n in NEEDLES)


@pytest.mark.parametrize("agent", [False, True], ids=["prompt", "kickoff(agent)"])
def test_r6_2_prompt_with_persona_has_flow_status(tmp_path: Path, agent: bool):
    """R6-2: 性格ありの子への指示にも同じ決まりが入る。"""
    res = _dry(tmp_path, "cheerful:明るく前に進む", agent)
    assert res.returncode == 0, res.stderr
    prompt = _prompt(res.stdout)

    assert all(n in prompt for n in NEEDLES)


@pytest.mark.parametrize("path", ["dev-flow/SKILL.md", "board/README.md"])
def test_r6_3_skill_and_readme_mention_flow_status(path: str):
    """R6-3: dev-flow のスキルと board の README にも flow status が載る。"""
    assert "flow status" in (ROOT / path).read_text(encoding="utf-8")

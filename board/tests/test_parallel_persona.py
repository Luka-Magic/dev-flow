"""parallel.sh: PARALLEL_PERSONA があるときだけ、子への指示の末尾に性格とひとことの決まりを足す。"""
from __future__ import annotations

import subprocess

import pytest
from pathlib import Path

PARALLEL = Path(__file__).resolve().parents[2] / "dev-flow" / "parallel" / "parallel.sh"


def _dry(tmp_path: Path, persona: str | None, agent: bool = False) -> subprocess.CompletedProcess:
    root = tmp_path / "sample_app"
    root.mkdir(exist_ok=True)
    if agent:
        (root / ".claude" / "agents").mkdir(parents=True, exist_ok=True)
        (root / ".claude" / "agents" / "issue-worker.md").write_text("x")
    env = {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "PARALLEL_ROOT": str(root),
           "BOARD_ROOT": str(tmp_path / "devflow"), "PARALLEL_HUB": "sample_app-hub", "PARALLEL_SESSION": "no-such-session-x"}
    if persona is not None:
        env["PARALLEL_PERSONA"] = persona
    return subprocess.run(["bash", str(PARALLEL), "--dry-run", "24-persona"], capture_output=True, text=True,
                          env=env, timeout=10)


def _prompt(out: str) -> str:
    return out.split("---- 渡す指示 ----\n", 1)[1].split("------------------", 1)[0]


def test_without_persona_the_prompt_has_no_persona_lines(tmp_path: Path):
    for agent in (False, True):
        res = _dry(tmp_path, None, agent)
        assert res.returncode == 0, res.stderr
        assert "flow persona" not in res.stdout
        assert "flow say" not in res.stdout


def test_empty_persona_is_the_same_as_unset(tmp_path: Path):
    for agent in (False, True):
        assert _dry(tmp_path, "", agent).stdout == _dry(tmp_path, None, agent).stdout


def test_persona_is_appended_after_the_unchanged_prompt(tmp_path: Path):
    for agent in (False, True):
        plain = _prompt(_dry(tmp_path, None, agent).stdout)
        res = _dry(tmp_path, "cheerful:明るく前に進む。困ったら素直に頼る", agent)
        assert res.returncode == 0, res.stderr
        with_persona = _prompt(res.stdout)
        assert with_persona.startswith(plain)
        tail = with_persona[len(plain):]
        assert 'flow persona cheerful -- "明るく前に進む。困ったら素直に頼る"' in tail
        assert 'flow say --scene work -- "' in tail and "60 字" in tail
        assert "作業の指示ではない" in tail


def test_persona_without_note_tells_tone_only(tmp_path: Path):
    res = _dry(tmp_path, "cool")
    assert res.returncode == 0, res.stderr
    assert "flow persona cool\n" in res.stdout or "flow persona cool を" in res.stdout


def test_unknown_tone_is_refused(tmp_path: Path):
    res = _dry(tmp_path, "angry:怒りっぽい")
    assert res.returncode == 1
    assert "PARALLEL_PERSONA" in res.stderr and "polite / cheerful / cool / careful / hot / kansai / logical / mellow / senior / sleepy" in res.stderr


def test_note_with_quotes_is_refused(tmp_path: Path):
    res = _dry(tmp_path, 'cool:"落ち着いて"')
    assert res.returncode == 1
    assert "PARALLEL_PERSONA" in res.stderr


def test_note_whitespace_is_collapsed_and_length_is_counted_after_it(tmp_path: Path):
    ok = _dry(tmp_path, "cool:" + "あ" * 118 + "      い")
    assert ok.returncode == 0, ok.stderr
    assert 'flow persona cool -- "' + "あ" * 118 + ' い"' in ok.stdout


def test_too_long_note_is_refused(tmp_path: Path):
    res = _dry(tmp_path, "cool:" + "あ" * 121)
    assert res.returncode == 1
    assert "120 字まで" in res.stderr


def test_exactly_120_chars_is_accepted(tmp_path: Path):
    assert _dry(tmp_path, "cool:" + "あ" * 120).returncode == 0


def test_control_characters_in_note_are_refused(tmp_path: Path):
    for bad in ("cool:落ち着いて\r確かめる", "cool:\x1b[31m赤", "cool:タブ\tあり", "cool:改行\nあり"):
        res = _dry(tmp_path, bad.encode().decode("unicode_escape").encode("latin-1").decode("utf-8"))
        assert res.returncode == 1, bad
        assert "PARALLEL_PERSONA" in res.stderr


@pytest.mark.parametrize("tone", ["hot", "kansai", "logical", "mellow", "senior", "sleepy"])
def test_new_tones_are_accepted(tmp_path: Path, tone: str):
    res = _dry(tmp_path, f"{tone}:まっすぐ進む")

    assert res.returncode == 0, res.stderr
    assert f'flow persona {tone} -- "まっすぐ進む"' in _prompt(res.stdout)

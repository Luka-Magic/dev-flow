"""子の slug を issue の題から決める(claude -p の 1 回の問い合わせ。テストでは偽物)。"""
from __future__ import annotations

import subprocess

import naming


class FakeRunner:
    def __init__(self, stdout: str = "", code: int = 0, exc: Exception | None = None):
        self.stdout, self.code, self.exc, self.calls = stdout, code, exc, []

    def __call__(self, argv, **kw):
        self.calls.append((argv, kw))
        if self.exc:
            raise self.exc
        return subprocess.CompletedProcess(argv, self.code, self.stdout, "")


def test_slug_comes_from_one_tool_less_question_with_the_courier_model():
    runner = FakeRunner("sticky-header\n")
    namer = naming.SlugNamer(runner=runner, claude="claude", model="sonnet")

    assert namer.name(56, "表の見出しを固定する") == ("sticky-header", "claude")
    [(argv, kw)] = runner.calls
    assert argv[0] == "claude" and argv[1] == "-p"
    assert "表の見出しを固定する" in argv[2]
    assert argv[3:] == ["--model=sonnet", "--tools", "", "--strict-mcp-config", "--no-session-persistence"]
    assert kw["timeout"] == naming.NAME_TIMEOUT


def test_output_out_of_shape_or_failure_falls_back_to_the_fixed_form():
    cases = [FakeRunner("Here is a slug: Sticky_Header"), FakeRunner("one"), FakeRunner("a-b-c-d-e"),
             FakeRunner("sticky-header", code=1), FakeRunner(exc=subprocess.TimeoutExpired("claude", 60)),
             FakeRunner(exc=FileNotFoundError("claude"))]

    got = [naming.SlugNamer(runner=r, claude="claude", model="sonnet").name(16, "題") for r in cases]

    assert got == [("issue-16", "fallback")] * len(cases)


def test_slug_on_the_last_line_is_taken_without_quotes():
    namer = naming.SlugNamer(runner=FakeRunner("考えました\n`column-width`\n"), claude="claude", model="sonnet")

    assert namer.name(53, "列幅をそろえる") == ("column-width", "claude")


def test_too_many_questions_at_once_are_refused_instead_of_falling_back():
    import pytest

    namer = naming.SlugNamer(runner=FakeRunner("x-y"), claude="claude", model="sonnet")
    for _ in range(naming.NAME_PARALLEL):
        namer._slots.acquire()

    with pytest.raises(naming.Busy):
        namer.name(56, "題")

"""#55 子の指示文。例の ID は docs/test-cases/55-idle-child.md の R6。"""
from __future__ import annotations

import pytest
from test_lead_member_prompt import TEAMS, _member, _prompt, _text, _with_agent
from test_team_members import Env


@pytest.fixture
def env(tmp_path) -> Env:
    return Env(tmp_path)


def assert_told_to_ask(text: str) -> None:
    """止まるときは flow ask で記録することと、flow report だけでは届かないことが 1 行にある。"""
    [line] = [x for x in text.splitlines() if "止まるとき" in x]
    for needle in ("ユーザーの指示や判断を待って", "必ず flow ask で記録", "flow report", "だれにも届"):
        assert needle in line


@pytest.mark.parametrize("team", TEAMS)
def test_r6_1_members_are_told_to_record_with_flow_ask(env: Env, team: str):
    assert_told_to_ask(_text(env, team, "member", "12-foo", "/w/12-foo", "feat/12-foo"))


def test_r6_2_the_short_instruction_has_it_too(env: Env):
    _with_agent(env)

    assert_told_to_ask(_prompt(env.dry("13-api")))


def test_r6_3_the_team_text_and_the_dry_run_still_match(env: Env):
    res = env.dry("13-api")

    assert _prompt(res) == _member(env, "dev", "13-api")
    assert_told_to_ask(_prompt(res))

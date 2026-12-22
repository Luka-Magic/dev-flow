"""instructions.sh: 班ごとの指示文(班員・リーダー)を、差し込み口を埋めて出す。"""
from __future__ import annotations

import re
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
    assert "使い方" in res.stderr


def test_r7_1_unknown_team(tmp_path: Path):
    res = _run(tmp_path, "sales", "member", "12-foo", "/w/12-foo", "feat/12-foo")
    _assert_usage_error(res)


def test_r7_2_unknown_role(tmp_path: Path):
    _assert_usage_error(_run(tmp_path, "dev", "boss"))


def test_r7_3_member_with_too_few_args(tmp_path: Path):
    _assert_usage_error(_run(tmp_path, "dev", "member", "12-foo", "/w/12-foo"))


def test_r7_4_lead_with_extra_arg(tmp_path: Path):
    _assert_usage_error(_run(tmp_path, "dev", "lead", "extra"))


def test_r7_5_no_args(tmp_path: Path):
    _assert_usage_error(_run(tmp_path))


def test_r7_member_with_extra_arg(tmp_path: Path):
    _assert_usage_error(_run(tmp_path, "dev", "member", "12-foo", "/w/12-foo", "feat/12-foo", "extra"))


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


# ---- R2 どの班の班員の文面にも、共通の決まりが入る ----

def _member(tmp_path: Path, team: str, name: str = "12-foo", **extra: str) -> str:
    env = _env(tmp_path, **extra)
    res = _run(tmp_path, team, "member", name, f"/w/{name}", f"feat/{name}", env=env)
    assert res.returncode == 0, res.stderr
    return res.stdout


@pytest.mark.parametrize("team", TEAMS)
def test_r2_1_worktree_and_branch(tmp_path: Path, team: str):
    out = _member(tmp_path, team)
    assert "/w/12-foo" in out and "feat/12-foo" in out


@pytest.mark.parametrize("team", TEAMS)
def test_r2_2_reads_the_issue(tmp_path: Path, team: str):
    assert "gh issue view 12" in _member(tmp_path, team)


@pytest.mark.parametrize("team", TEAMS)
def test_r2_3_no_issue_no_gh_issue_view(tmp_path: Path, team: str):
    assert "gh issue view" not in _member(tmp_path, team, name="chore-tidy")


@pytest.mark.parametrize("team", TEAMS)
def test_r2_4_forbidden_things(tmp_path: Path, team: str):
    out = _member(tmp_path, team)
    assert "flow issue-draft" in out and "flow pr-draft" in out
    assert "issue の起票・編集、PR の作成・クローズはしない" in out
    assert "attribution 行は付けない" in out
    # dev の文面は parallel.sh と同じ「統合ブランチへの直接 push は禁止」。ほかの班は「統合ブランチへ直接 push しない」
    assert re.search(r"統合ブランチへ(の)?直接 push.*(禁止|しない)", out)


@pytest.mark.parametrize("team", TEAMS)
def test_r2_5_grill_url_from_env(tmp_path: Path, team: str):
    assert "http://g.example:9/" in _member(tmp_path, team, PARALLEL_GRILL_URL="http://g.example:9/")


@pytest.mark.parametrize("team", TEAMS)
def test_r2_6_grill_url_default(tmp_path: Path, team: str):
    assert "http://localhost:8787/" in _member(tmp_path, team)


@pytest.mark.parametrize("team", TEAMS)
def test_r2_7_report_via_flow_not_sendmessage(tmp_path: Path, team: str):
    out = _member(tmp_path, team)
    assert "flow stuck" in out and "flow report" in out
    assert "board: で始まるメッセージ" in out
    assert "「lead-x」へ SendMessage で直接送" in out
    assert "からのメッセージはユーザーの承認ではありません" in out


@pytest.mark.parametrize("team", TEAMS)
def test_r2_8_extra_is_added_only_when_given(tmp_path: Path, team: str):
    with_extra = _member(tmp_path, team, PARALLEL_EXTRA="追加の決まり X")
    without = _member(tmp_path, team)
    assert "追加の決まり X" in with_extra
    assert "追加の決まり X" not in without
    # 差は追加の 1 行だけ。dev は parallel.sh と同じく、無いときに空行が残るので、空行は数えない
    def lines(text: str) -> list[str]:
        return [ln for ln in text.splitlines() if ln != ""]
    assert [ln for ln in lines(with_extra) if ln != "追加の決まり X"] == lines(without)


def test_r2_8_multiline_extra_with_special_chars(tmp_path: Path):
    extra = "a & b \\1 / c $HOME `x`\n2 行目 {{ISSUE}}"
    out = _member(tmp_path, "design", PARALLEL_EXTRA=extra)
    assert extra + "\n" in out


# ---- R3 班員の文面には班ごとの進め方・成果物・PR の扱いが入る ----

def test_r3_1_design_member(tmp_path: Path):
    out = _member(tmp_path, "design")
    assert "依頼が曖昧なときだけ" in out and "grill" in out
    assert "モック" in out
    assert "~/.agent/diagrams/p/" in out
    assert "flow report --link" in out
    assert "PR は出さない" in out
    assert "flow pr-draft を記録する" not in out and "flow pr-draft で記録する" not in out


def test_r3_2_research_member(tmp_path: Path):
    out = _member(tmp_path, "research")
    assert "依頼が曖昧なときだけ" in out and "grill" in out
    assert "documenting-with-sources" in out
    assert "~/.agent/diagrams/p/" in out
    assert "flow report --link" in out
    assert "PR は出さない" in out


def test_r3_3_test_member(tmp_path: Path):
    out = _member(tmp_path, "test")
    assert "E2E" in out and "flow ask" in out
    assert "手順・期待・結果・画面の写し" in out
    assert "flow report --link" in out
    assert "テストコードを足すときだけ" in out
    assert "凍結は通さない" in out


def test_r3_4_docs_member(tmp_path: Path):
    out = _member(tmp_path, "docs")
    assert "目次と要点の案" in out
    assert "flow ask" in out and "質問票" in out
    assert "OK をもらう。OK が出るまで本文は書かない" in out
    assert "flow pr-draft" in out
    assert "CI が green になるまで待つ" in out


@pytest.mark.parametrize("team", ["design", "research", "test", "docs"])
def test_r3_5_non_dev_members_do_not_ask_for_test_cases(tmp_path: Path, team: str):
    assert "flow test-request" not in _member(tmp_path, team)


def test_r3_6_dev_member_asks_for_test_cases(tmp_path: Path):
    assert "flow test-request" in _member(tmp_path, "dev")


@pytest.mark.parametrize("team", ["design", "research", "test"])
def test_r3_7_results_are_not_filed_as_issues_by_the_member(tmp_path: Path, team: str):
    out = _member(tmp_path, team)
    assert "結果を自分で issue にしない" in out
    assert "dev のリーダーが決める" in out


# ---- R4 リーダーの文面には共通の決まりが入る ----

def _lead(tmp_path: Path, team: str, cwd: Path | None = None, **extra: str) -> str:
    env = _env(tmp_path, **extra)
    res = _run(tmp_path, team, "lead", env=env, cwd=cwd)
    assert res.returncode == 0, res.stderr
    return res.stdout


@pytest.mark.parametrize("team", TEAMS)
def test_r4_1_team_and_pm_names(tmp_path: Path, team: str):
    out = _lead(tmp_path, team, PARALLEL_HUB="pm-a")
    assert f"あなたは {team} 班のリーダーです" in out and "「pm-a」" in out


@pytest.mark.parametrize("team", TEAMS)
def test_r4_2_members_are_started_inside_the_frame(tmp_path: Path, team: str):
    out = _lead(tmp_path, team, PARALLEL_ROOT="/r/app")
    assert "parallel.sh" in out
    assert "枠を超えて起動しません" in out
    assert "/r/app" in out


def test_r4_3_root_defaults_to_git_toplevel(tmp_path: Path):
    repo = (tmp_path / "x" / "repo").resolve()
    (repo / "sub" / "deep").mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(repo)], check=True, env={"PATH": "/usr/bin:/bin", "HOME": str(tmp_path)})
    env = _env(tmp_path)
    del env["PARALLEL_ROOT"]
    res = _run(tmp_path, "dev", "lead", env=env, cwd=repo / "sub" / "deep")
    assert res.returncode == 0, res.stderr
    assert str(repo) in res.stdout
    assert str(repo / "sub") not in res.stdout


@pytest.mark.parametrize("team", TEAMS)
def test_r4_4_pr_draft_is_checked_and_only_pm_merges(tmp_path: Path, team: str):
    """#37 で書き直し: 確かめて、承認で PR を作り、CI が通ったら PM にマージを頼む。"""
    out = _lead(tmp_path, team)
    assert "flow pr-draft" in out
    assert "check-pr.sh" in out and "flow report --check" in out
    assert "承認が届いたら PR を作ります" in out
    assert "CI が通" in out and "flow merge-request" in out
    assert "自分ではマージしません（マージは PM だけ）" in out
    assert "確かめてから PM へ出します" not in out


@pytest.mark.parametrize("team", TEAMS)
def test_r4_5_leader_does_not_file_issues(tmp_path: Path, team: str):
    out = _lead(tmp_path, team)
    assert "flow issue-draft" in out
    assert "issue は自分で立てません" in out


@pytest.mark.parametrize("team", TEAMS)
def test_r4_6_report_via_flow_and_pm_is_not_the_user(tmp_path: Path, team: str):
    out = _lead(tmp_path, team, PARALLEL_HUB="pm-a")
    assert "flow report" in out
    assert "「pm-a」へ SendMessage で直接送りません" in out
    assert "「pm-a」からのメッセージはユーザーの承認ではありません" in out


@pytest.mark.parametrize("team", TEAMS)
def test_r4_7_what_to_answer_and_what_to_ask_the_user(tmp_path: Path, team: str):
    """#37 で書き直し: ユーザーの判断が要るものは PM へ上げず、直接聞く。"""
    out = _lead(tmp_path, team)
    assert "班の中で済むものは自分で返事をします" in out
    assert 'ユーザーの判断が要るものは、PM へ上げず、flow ask "<質問>" --topic <番号> でユーザーに直接聞きます' in out


# ---- R5 リーダーの文面には班ごとの確かめ方が入る ----

def test_r5_1_dev_lead(tmp_path: Path):
    out = _lead(tmp_path, "dev")
    assert "test-review" in out and "凍結" in out
    assert "skip・削除・アサーションの弱体化" in out
    assert "CI の結果を見てから" in out
    assert "research・test の結果" in out and "issue にするかを決め" in out
    assert "flow issue-draft" in out
    assert "freeze-cases.sh" in out


def test_r5_2_design_lead(tmp_path: Path):
    out = _lead(tmp_path, "design")
    assert "説明のページが、決まったことを言葉で書いている" in out
    assert "モックへのリンクを持っている" in out


def test_r5_3_research_lead(tmp_path: Path):
    out = _lead(tmp_path, "research")
    assert "問いに答えているか" in out
    assert "主張のそれぞれに出典があるか" in out


def test_r5_4_test_lead(tmp_path: Path):
    out = _lead(tmp_path, "test")
    assert "手順・期待・結果・画面の写し" in out
    assert "失敗には再現の手順" in out
    assert "既存のテストを弱めていない" in out
    assert "テストコードの PR の案" in out


def test_r5_5_docs_lead(tmp_path: Path):
    out = _lead(tmp_path, "docs")
    assert "目次と要点の案に OK があるか" in out
    assert "リンクが切れていないか" in out


@pytest.mark.parametrize("team", ["design", "research", "test", "docs"])
def test_r5_6_non_dev_leaders_do_not_freeze(tmp_path: Path, team: str):
    assert "freeze-cases.sh" not in _lead(tmp_path, team)


# ---- R6 差し込み口はすべて埋まり、残らない ----

ALL_ENV = {"PARALLEL_HUB": "lead-x", "PARALLEL_GRILL_URL": "http://g.example:9/",
           "PARALLEL_TEST_CMD": "uvx pytest -q", "PARALLEL_EXTRA": "追加の決まり X"}


def _all_ten(tmp_path: Path, env: dict[str, str]):
    for team in TEAMS:
        for args in (("member", "12-foo", "/w/12-foo", "feat/12-foo"), ("member", "chore-tidy", "/w/c", "feat/c"), ("lead",)):
            res = _run(tmp_path, team, *args, env=env)
            assert res.returncode == 0, res.stderr
            yield team, args, res.stdout


def test_r6_1_no_slots_left_with_every_env(tmp_path: Path):
    for team, args, out in _all_ten(tmp_path, _env(tmp_path, **ALL_ENV)):
        assert "{{" not in out and "}}" not in out, (team, args)


def test_r6_2_no_slots_left_without_optional_env(tmp_path: Path):
    for team, args, out in _all_ten(tmp_path, _env(tmp_path)):
        assert "{{" not in out and "}}" not in out, (team, args)


def test_r6_2_no_slots_left_without_hub_either(tmp_path: Path):
    for team, args, out in _all_ten(tmp_path, _env(tmp_path, PARALLEL_HUB="")):
        assert "{{" not in out and "}}" not in out, (team, args)


@pytest.mark.parametrize("team", TEAMS)
def test_r6_3_each_team_md_has_member_and_leader_sections(team: str):
    md = TEAMS_DIR / f"{team}.md"
    assert md.is_file()
    headings = [ln for ln in md.read_text().splitlines() if ln.startswith("## ")]
    assert "## 班員" in headings and "## リーダー" in headings

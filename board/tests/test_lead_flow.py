"""#37 R7・R8: flow stuck --kind / merge-request / tell と、リーダーの既定の題材。"""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

import flow
import records

PR_URL = "https://github.com/o/r/pull/9"


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    path = tmp_path / "p"
    path.mkdir()
    for args in (["init", "-q", "-b", "main"],
                 ["-c", "user.email=t@example.invalid", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "i"]):
        subprocess.run(["git", "-C", str(path), *args], check=True, capture_output=True)
    return path


def _run(root: Path, repo: Path, *argv: str, **env: str) -> int:
    return flow.main(list(argv), cwd=repo, env={"BOARD_ROOT": str(root), **env})


def _all(root: Path) -> dict:
    return records.read_all(root)


def _lead(team: str = "design") -> dict:
    return {"PARALLEL_ROLE": "lead", "PARALLEL_TEAM": team}


def test_r7_1_stuck_with_kind(board_root: Path, repo: Path):
    assert _run(board_root, repo, "stuck", "DB に入れない", "--kind", "team", "--topic", "12") == 0

    last = records.read(board_root, "p", "12")[-1]
    assert (last["kind"], last["scope"]) == ("stuck", "team")


def test_r7_2_stuck_without_kind_has_no_scope(board_root: Path, repo: Path):
    assert _run(board_root, repo, "stuck", "DB に入れない", "--topic", "12") == 0

    assert "scope" not in records.read(board_root, "p", "12")[-1]


def test_r7_3_unknown_kind_is_refused(board_root: Path, repo: Path):
    assert _run(board_root, repo, "stuck", "x", "--kind", "boss") != 0

    assert _all(board_root) == {}


def test_r7_4_merge_request_with_url(board_root: Path, repo: Path):
    assert _run(board_root, repo, "merge-request", PR_URL, "--topic", "12", **_lead()) == 0

    last = records.read(board_root, "p", "12")[-1]
    assert (last["kind"], last["pr"]) == ("merge_request", PR_URL) and last["request_id"]


def test_r7_5_merge_request_with_number(board_root: Path, repo: Path):
    assert _run(board_root, repo, "merge-request", "9", "--topic", "12", **_lead()) == 0

    assert records.read(board_root, "p", "12")[-1]["kind"] == "merge_request"


@pytest.mark.parametrize("value", ["abc", "0", "-1", "", "http://github.com/o/r/pull/9",
                                   "https://github.com/o/r/issues/9"])
def test_r7_6_not_a_pr_is_refused(board_root: Path, repo: Path, value: str):
    try:
        code = _run(board_root, repo, "merge-request", value, "--topic", "12", **_lead())
    except SystemExit as exc:  # "-1" は argparse がオプションとして断る
        code = exc.code

    assert code != 0 and _all(board_root) == {}


def test_r7_7_merge_request_from_member_is_refused(board_root: Path, repo: Path):
    assert _run(board_root, repo, "merge-request", PR_URL, "--topic", "12", PARALLEL_ROLE="child") != 0

    assert _all(board_root) == {}


def test_r7_8_tell_goes_to_the_leads_topic(board_root: Path, repo: Path):
    assert _run(board_root, repo, "tell", "design", "#12 を先に") == 0

    last = records.read(board_root, "p", "_lead-design")[-1]
    assert (last["kind"], last["text"]) == ("tell", "#12 を先に") and last["tell_id"]
    assert "issue" not in last


def test_r7_9_tell_to_unknown_team_is_refused(board_root: Path, repo: Path):
    assert _run(board_root, repo, "tell", "sales", "x") != 0

    assert _all(board_root) == {}


def test_r7_10_tell_with_empty_text_is_refused(board_root: Path, repo: Path):
    assert _run(board_root, repo, "tell", "design", "") != 0

    assert _all(board_root) == {}


def test_r7_11_tell_from_member_is_refused(board_root: Path, repo: Path):
    assert _run(board_root, repo, "tell", "design", "#12 を先に", PARALLEL_ROLE="child") != 0

    assert records.read(board_root, "p", "_lead-design") == []


def test_r8_1_lead_writes_into_the_lead_topic(board_root: Path, repo: Path):
    assert _run(board_root, repo, "report", "班員を 2 人起動した", **_lead()) == 0

    [entry] = records.read(board_root, "p", "_lead-design")
    assert entry["kind"] == "report" and "issue" not in entry
    assert records.read(board_root, "p", "_hub") == []


def test_r8_2_explicit_topic_wins(board_root: Path, repo: Path):
    assert _run(board_root, repo, "report", "班員を 2 人起動した", "--topic", "12", **_lead()) == 0

    assert [x["kind"] for x in records.read(board_root, "p", "12")] == ["report"]
    assert records.read(board_root, "p", "_lead-design") == []


def test_r8_3_lead_without_team_is_as_before(board_root: Path, repo: Path):
    assert _run(board_root, repo, "report", "x", PARALLEL_ROLE="lead") == 0

    assert list(_all(board_root)) == [("p", "_hub")]


def test_r8_4_unknown_team_is_as_before(board_root: Path, repo: Path):
    assert _run(board_root, repo, "report", "x", **_lead("sales")) == 0

    assert list(_all(board_root)) == [("p", "_hub")]


def test_r8_5_pm_is_as_before(board_root: Path, repo: Path):
    assert _run(board_root, repo, "report", "x") == 0

    assert list(_all(board_root)) == [("p", "_hub")]

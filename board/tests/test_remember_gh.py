"""#64 覚え書きを先に作るコマンド。例の ID は docs/test-cases/64-restart-done-rows.md の R6。"""
from __future__ import annotations

import json
import os
import subprocess
import sys

from samples import issue, pr
from test_gh_memory import CONF, L, PROJECTS, collector, held, no_fixture, row7
from test_gh_memory_file import stored

import remember_gh

__all__ = ["held", "no_fixture"]  # fixture を借りる

Q = {"issues": [], "prs": [pr(1, "a"), pr(2, "b")]}
BOTH = {"p": CONF, "q": {"repo": "o/q"}}


def reader(**lists):
    """repo の名前ごとに答える読み手。例外はそのまま投げる。"""
    def fetch(conf):
        doc = lists[conf["repo"].split("/")[1]]
        if isinstance(doc, Exception):
            raise doc
        return doc

    return fetch


def test_r6_1_every_project_is_written(tmp_path, capsys):
    """R6-1。"""
    one = {"issues": [issue(7, state="CLOSED")], "prs": [pr(8, "release", state="MERGED")]}

    code = remember_gh.main(tmp_path, BOTH, reader(p=one, q=Q))

    assert code == 0
    assert capsys.readouterr().out.splitlines() == ["p: issue 1 件、PR 1 件", "q: issue 0 件、PR 2 件"]
    assert stored(tmp_path, "p") == {"source": "o/p", **one}
    assert stored(tmp_path, "q") == {"source": "o/q", **Q}


def test_r6_2_an_unreadable_project_does_not_stop_the_others(tmp_path, capsys):
    """R6-2。"""
    code = remember_gh.main(tmp_path, BOTH, reader(p=RuntimeError("gh 401"), q=Q))

    lines = capsys.readouterr().out.splitlines()
    assert code == 1
    assert len(lines) == 2 and lines[0].startswith("p: 読めない: ") and lines[1] == "q: issue 0 件、PR 2 件"
    assert stored(tmp_path, "q") == {"source": "o/q", **Q}
    assert not (tmp_path / "gh" / "p.json").exists()


def test_r6_2_an_error_answer_is_also_unreadable(tmp_path, capsys):
    """R6-2。gh_lists は失敗を {"error": ...} で返す。"""
    code = remember_gh.main(tmp_path, PROJECTS, reader(p={"error": "HTTP 401"}))

    assert (code, capsys.readouterr().out.splitlines()) == (1, ["p: 読めない: HTTP 401"])
    assert not (tmp_path / "gh" / "p.json").exists()


def test_r6_3_a_memory_that_cannot_be_written_fails(tmp_path, capsys):
    """R6-3。"""
    (tmp_path / "gh").write_text("x", encoding="utf-8")

    code = remember_gh.main(tmp_path, PROJECTS, reader(p=L))

    assert (code, capsys.readouterr().out.splitlines()) == (1, ["p: 書けない"])


def test_r6_4_a_project_without_github_is_skipped(tmp_path, capsys):
    """R6-4。"""
    projects = {**PROJECTS, "r": {"github": False, "repo": "o/r"}}

    code = remember_gh.main(tmp_path, projects, reader(p=L, r=L))

    assert code == 0
    assert capsys.readouterr().out.splitlines() == ["p: issue 1 件、PR 1 件"]
    assert not (tmp_path / "gh" / "r.json").exists()


def test_r6_5_the_board_uses_the_memory_the_command_made(tmp_path, held):
    """R6-5。"""
    remember_gh.main(tmp_path, BOTH, reader(p=L, q=Q))

    got = collector(tmp_path, held).github(PROJECTS)

    assert got == {"p": {**L, "loading": True}}
    assert row7(got)["status"] == "done"


def run_script(tmp_path, text):
    """設定ファイルに text を置いて、スクリプトとして動かす。"""
    settings = tmp_path / "config.json"
    settings.write_text(text, encoding="utf-8")
    env = {**os.environ, "HOME": str(tmp_path), "BOARD_ROOT": str(tmp_path / "root"), "BOARD_CONFIG": str(settings)}
    return subprocess.run([sys.executable, remember_gh.__file__], env=env, capture_output=True, text=True,
                          timeout=30, check=False)


def test_r6_2_the_script_exits_with_the_code(tmp_path):
    """R6-2。スクリプトとして動かす(場所の無いプロジェクトだけなので gh は動かない)。"""
    res = run_script(tmp_path, json.dumps({"projects": {"z": {"path": str(tmp_path / "gone")}}}))

    assert (res.returncode, res.stdout) == (1, "z: 読めない: リポジトリの場所が分からない\n")


def test_r6_2_a_broken_settings_file_is_not_a_success(tmp_path):
    """R6-2。設定ファイルを読めないと抜けるプロジェクトがあるので、成功にしない。"""
    res = run_script(tmp_path, "{")

    assert res.returncode == 1
    assert "設定ファイルを読めない" in res.stderr

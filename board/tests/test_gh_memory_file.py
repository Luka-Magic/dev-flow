"""#64 覚え書きのファイル(書く・使わない)。例の ID は docs/test-cases/64-restart-done-rows.md の R3・R4。"""
from __future__ import annotations

import json
import os
import stat

import pytest

from test_gh_memory import CONF, L, L2, PROJECTS, answers, broken, clock, collector, held, no_fixture, settle

__all__ = ["clock", "held", "no_fixture"]  # fixture を借りる


def stored(root, name="p"):
    return json.loads((root / "gh" / f"{name}.json").read_text(encoding="utf-8"))


def mode(path):
    return stat.S_IMODE(path.stat().st_mode)


def test_r3_1_a_read_list_is_written(tmp_path):
    """R3-1。"""
    settle(collector(tmp_path, lambda conf: L))

    assert stored(tmp_path) == {"source": "o/p", **L}


@pytest.mark.parametrize("umask", [0o000, 0o022, 0o277])
def test_r3_2_the_folder_and_the_file_are_private(tmp_path, umask):
    """R3-2。umask に依らない。"""
    old = os.umask(umask)
    try:
        settle(collector(tmp_path, lambda conf: L))
    finally:
        os.umask(old)

    assert (mode(tmp_path / "gh"), mode(tmp_path / "gh" / "p.json")) == (0o700, 0o600)


def later(tmp_path, clock, second):
    """L を書いたあと、60 秒たって second を読む。書いたファイルの更新時刻は古くしておく。"""
    col = collector(tmp_path, answers(L, second))
    settle(col)
    path = tmp_path / "gh" / "p.json"
    os.utime(path, (1_000_000, 1_000_000))
    clock.now += 61
    settle(col)
    return path


def test_r3_3_the_same_list_is_not_written_again(tmp_path, clock):
    """R3-3。"""
    path = later(tmp_path, clock, L)

    assert path.stat().st_mtime == 1_000_000


def test_r3_4_a_different_list_is_written(tmp_path, clock):
    """R3-4。"""
    later(tmp_path, clock, L2)

    assert stored(tmp_path) == {"source": "o/p", **L2}


def test_r3_5_a_failed_read_keeps_the_file(tmp_path, clock):
    """R3-5。"""
    path = later(tmp_path, clock, RuntimeError("gh 401"))

    assert stored(tmp_path) == {"source": "o/p", **L}
    assert path.stat().st_mtime == 1_000_000


def test_r3_6_the_source_is_the_path_without_a_repo(tmp_path):
    """R3-6。"""
    settle(collector(tmp_path, lambda conf: L), {"p": {"path": "/work/p"}})

    assert stored(tmp_path)["source"] == "/work/p"


def test_r3_7_no_temporary_file_is_left(tmp_path):
    """R3-7。"""
    settle(collector(tmp_path, lambda conf: L))

    assert [p.name for p in (tmp_path / "gh").iterdir()] == ["p.json"]


def test_r3_7_no_temporary_file_is_left_when_replacing_fails(tmp_path, monkeypatch):
    """R3-7。置き換えに失敗したときも残さない。"""
    def refuse(src, dst):
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", refuse)

    settle(collector(tmp_path, lambda conf: L))

    assert list((tmp_path / "gh").iterdir()) == []


def test_r3_8_a_folder_that_cannot_be_written_does_not_stop_the_board(tmp_path, capsys):
    """R3-8。"""
    (tmp_path / "gh").write_text("x", encoding="utf-8")
    col = collector(tmp_path, lambda conf: L)

    settle(col)

    assert col.github(PROJECTS) == {"p": L}
    assert "覚え書きを書けない" in capsys.readouterr().err


# R4: 使えない覚え書きは、無いものとみなす
NOTHING = {"issues": [], "prs": [], "loading": True}


def first_answer(root, held, text, projects=PROJECTS):
    """p.json に text を置いて起動し直し、読み終わる前の一覧を返す。"""
    (root / "gh").mkdir(exist_ok=True)
    (root / "gh" / "p.json").write_text(text, encoding="utf-8")
    return collector(root, held).github(projects)


def test_r4_1_broken_json_is_ignored_and_reported(tmp_path, held, capsys):
    """R4-1。"""
    assert first_answer(tmp_path, held, "{") == {"p": NOTHING}
    assert "覚え書きを読めない" in capsys.readouterr().err


def test_r4_2_issues_that_are_not_a_list_are_ignored(tmp_path, held):
    """R4-2。"""
    assert first_answer(tmp_path, held, '{"source": "o/p", "issues": {}, "prs": []}') == {"p": NOTHING}


def test_r4_3_items_that_are_not_objects_are_ignored(tmp_path, held):
    """R4-3。"""
    assert first_answer(tmp_path, held, '{"source": "o/p", "issues": [1], "prs": []}') == {"p": NOTHING}


def test_r4_4_a_memory_without_prs_is_ignored(tmp_path, held):
    """R4-4。"""
    assert first_answer(tmp_path, held, '{"source": "o/p", "issues": []}') == {"p": NOTHING}


def test_r4_5_a_memory_of_another_source_is_ignored(tmp_path, held):
    """R4-5。"""
    assert first_answer(tmp_path, held, json.dumps({"source": "o/other", **L})) == {"p": NOTHING}


def test_r4_6_a_memory_that_is_not_an_object_is_ignored(tmp_path, held):
    """R4-6。"""
    assert first_answer(tmp_path, held, "[]") == {"p": NOTHING}


def test_r4_7_a_name_that_cannot_be_a_file_name_is_neither_read_nor_written(tmp_path):
    """R4-7。名前をそのまま繋ぐと <root>/x.json を指す。"""
    root = tmp_path / "root"
    (root / "gh" / "p").mkdir(parents=True)
    (root / "x.json").write_text(json.dumps({"source": "o/p", **L}), encoding="utf-8")
    name = "p/../../x"
    before = sorted(tmp_path.rglob("*"))
    col = collector(root, lambda conf: L2)

    first = settle(col, {name: CONF})

    assert first == {name: NOTHING}
    assert sorted(tmp_path.rglob("*")) == before
    assert stored_text(root / "x.json") == {"source": "o/p", **L}


def stored_text(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_r4_8_empty_lists_are_a_usable_memory(tmp_path):
    """R4-8。空の一覧も覚え書き: 読み込み中も、読めなかったあとも、その一覧で返す。"""
    (tmp_path / "gh").mkdir()
    (tmp_path / "gh" / "p.json").write_text('{"source": "o/p", "issues": [], "prs": []}', encoding="utf-8")
    col = collector(tmp_path, broken)

    first = settle(col)

    assert first == {"p": NOTHING}
    assert col.github(PROJECTS) == {"p": {"issues": [], "prs": [], "error": "RuntimeError"}}


def test_r4_1_json_too_deep_to_read_is_ignored(tmp_path, held):
    """R4-1。読み手が ValueError 以外を投げる壊れ方でも止まらない。"""
    assert first_answer(tmp_path, held, "[" * 200_000) == {"p": NOTHING}


def test_r3_4_a_memory_too_deep_to_read_is_written_again(tmp_path):
    """R3-4。読めない覚え書きも、次に読めた一覧で書き直す。"""
    (tmp_path / "gh").mkdir()
    (tmp_path / "gh" / "p.json").write_text("[" * 200_000, encoding="utf-8")

    settle(collector(tmp_path, lambda conf: L))

    assert stored(tmp_path) == {"source": "o/p", **L}

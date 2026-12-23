"""#64 起動し直した直後も、終わった行を完了のまま返す。例の ID は docs/test-cases/64-restart-done-rows.md の R1・R2・R5。"""
from __future__ import annotations

import json
import threading

import pytest

from samples import NOW, inputs, issue, pr, session, step, ts

import collect
import compose
import courier

CONF = {"repo": "o/p"}
PROJECTS = {"p": CONF}
# #8 はどの issue にも結び付かない PR(#7 は issue のクローズだけで完了と分かる)
L = {"issues": [issue(7, state="CLOSED")], "prs": [pr(8, "release", state="MERGED")]}


@pytest.fixture(autouse=True)
def no_fixture(monkeypatch):
    monkeypatch.delenv("BOARD_GH_FIXTURE", raising=False)


@pytest.fixture
def held():
    """呼ばれても、テストが終わるまで返らない読み手。"""
    gate = threading.Event()

    def fetch(conf):
        gate.wait(5)
        return L

    yield fetch
    gate.set()


def remembered(root, doc=L, source="o/p", name="p"):
    folder = root / "gh"
    folder.mkdir(exist_ok=True)
    (folder / f"{name}.json").write_text(json.dumps({"source": source, **doc}), encoding="utf-8")


def collector(root, fetch, ttl=collect.GH_TTL):
    """作り直すたびに起動し直しになる。"""
    return collect.Collector(root, "http://127.0.0.1:1", gh=collect.GhCache(ttl=ttl, fetch=fetch, root=root))


def material(gh, **over):
    records = {("p", "7"): [step("implement", issue=7)]}
    return inputs(**{"projects": PROJECTS, "records": records, "gh": gh, **over})


def row7(gh):
    board = compose.compose(material(gh))
    return next(r for t in board["tabs"] for r in t["rows"] if r["project"] == "p" and r["issue"] == 7)


def test_r1_1_a_remembered_list_keeps_the_row_done_while_loading(tmp_path, held):
    """R1-1。"""
    remembered(tmp_path)

    got = collector(tmp_path, held).github(PROJECTS)

    assert got == {"p": {**L, "loading": True}}
    assert (row7(got)["stage"], row7(got)["status"]) == ("done", "done")


def test_r1_2_the_loading_note_is_shown(tmp_path, held):
    """R1-2。"""
    remembered(tmp_path)

    board = compose.compose(material(collector(tmp_path, held).github(PROJECTS)))

    assert "GitHub の一覧を読み込んでいる" in next(t for t in board["tabs"] if t["project"] == "p")["notes"]


def test_r1_3_without_a_memory_it_is_as_before(tmp_path, held):
    """R1-3。"""
    got = collector(tmp_path, held).github(PROJECTS)

    assert got == {"p": {"issues": [], "prs": [], "loading": True}}
    assert row7(got)["status"] != "done"


def settle(col, projects=PROJECTS):
    """1 回聞いて、始まった裏の読み直しが終わるまで待つ。返すのは読み直し前の一覧。"""
    before = set(threading.enumerate())
    got = col.github(projects)
    for thread in set(threading.enumerate()) - before:
        thread.join(5)
        assert not thread.is_alive()
    return got


L2 = {"issues": [issue(7)], "prs": L["prs"]}


def test_r1_4_after_reading_only_the_new_list_is_returned(tmp_path):
    """R1-4。"""
    remembered(tmp_path)
    col = collector(tmp_path, lambda conf: L2)

    settle(col)
    got = col.github(PROJECTS)

    assert got == {"p": L2}
    assert row7(got)["status"] != "done"


def idle_children(gh):
    """#7 と #12 の子がどちらも手を止めている材料。完了でない行の子には、自動の促しを送る。"""
    sessions = [session("p-hub", "/work/p", minutes_ago=10)]
    sessions += [session(f"p-{n}", f"/work/p/.claude/worktrees/{n}-a", minutes_ago=40, pane="❯ \n") for n in (7, 12)]
    records = {("p", str(n)): [step("implement", ts=ts(NOW - 3600), issue=n)] for n in (7, 12)}
    return material(gh, projects={"p": {**CONF, "path": "/work/p", "hub": "p-hub"}}, records=records, sessions=sessions)


def test_r1_5_no_auto_notice_while_loading(tmp_path, held):
    """R1-5。配達係(tick)と同じく、読み込み中なら auto を切って計画する。送るものがある材料で確かめる。"""
    remembered(tmp_path)
    data = idle_children(collector(tmp_path, held).github(PROJECTS))
    board = compose.compose(data)

    assert [x["target"]["name"] for x in courier.plan(board, NOW, 120, True) if x["auto"]] == ["p-12"]
    assert [x for x in courier.plan(board, NOW, 120, not courier._loading(data)) if x["auto"]] == []


def broken(conf):
    raise RuntimeError("gh 401")


def failed(root):
    """L を覚えた状態で起動し直し、読めなかったあとの一覧。"""
    remembered(root)
    col = collector(root, broken)
    settle(col)
    return col.github(PROJECTS)


def test_r2_1_a_failed_read_after_restart_uses_the_memory(tmp_path):
    """R2-1。"""
    got = failed(tmp_path)

    assert got == {"p": {**L, "error": got["p"]["error"]}}
    assert "RuntimeError" in got["p"]["error"]
    assert row7(got)["status"] == "done"


class Clock:
    """collect の見る時刻(60 秒たったことを差し替えで表す)。"""

    def __init__(self):
        self.now = NOW

    def time(self):
        return self.now


@pytest.fixture
def clock(monkeypatch):
    fake = Clock()
    monkeypatch.setattr(collect, "time", fake)
    return fake


def answers(*docs):
    """呼ばれるたびに順に答える読み手。例外はそのまま投げる。"""
    queue = list(docs)

    def fetch(conf):
        doc = queue.pop(0)
        if isinstance(doc, Exception):
            raise doc
        return doc

    return fetch


def test_r2_2_a_later_failure_keeps_the_list_read_before(tmp_path, clock):
    """R2-2。覚え書きを書けない(gh がファイル)ので、前の一覧はメモリのもの。"""
    (tmp_path / "gh").write_text("x", encoding="utf-8")
    col = collector(tmp_path, answers(L, RuntimeError("gh 401")))
    settle(col)
    clock.now += 61

    settle(col)
    got = col.github(PROJECTS)

    assert got == {"p": {**L, "error": "RuntimeError"}}
    assert row7(got)["status"] == "done"


def test_r2_2_the_list_of_another_repository_is_not_kept(tmp_path):
    """R2-2。動いているあいだに設定の repo を変えたら、前の repo の一覧は使わない。"""
    col = collector(tmp_path, answers(L, RuntimeError("gh 401")))
    settle(col)
    moved = {"p": {"repo": "o/other"}}

    assert settle(col, moved) == {"p": {"issues": [], "prs": [], "loading": True}}
    assert col.github(moved) == {"p": {"error": "RuntimeError"}}


def test_r2_3_with_neither_it_is_as_before(tmp_path):
    """R2-3。"""
    col = collector(tmp_path, broken)

    settle(col)

    assert col.github(PROJECTS) == {"p": {"error": "RuntimeError"}}


def test_r2_4_the_error_note_is_shown(tmp_path):
    """R2-4。"""
    board = compose.compose(material(failed(tmp_path)))

    notes = next(t for t in board["tabs"] if t["project"] == "p")["notes"]
    assert [n for n in notes if n.startswith("GitHub の一覧を取れない: ")] == notes and len(notes) == 1


def test_r2_5_notices_are_still_sent_judging_by_the_kept_list(tmp_path):
    """R2-5。#7 と #12 の子はどちらも手を止めているが、前の一覧で完了の #7 は促さない。"""
    data = idle_children(failed(tmp_path))

    planned = courier.plan(compose.compose(data), NOW, 120, True)

    assert [x["target"]["name"] for x in planned if x["kind"] == "idle_nudge"] == ["p-12"]


SAMPLE = {"p": {"issues": [issue(1)], "prs": []}}


@pytest.fixture
def sample_list(tmp_path, monkeypatch):
    path = tmp_path / "sample.json"
    path.write_text(json.dumps(SAMPLE), encoding="utf-8")
    monkeypatch.setenv("BOARD_GH_FIXTURE", str(path))


def test_r5_1_the_sample_list_does_not_read_the_memory(tmp_path, sample_list):
    """R5-1。"""
    remembered(tmp_path)

    assert collector(tmp_path, broken).github(PROJECTS) == SAMPLE


def test_r5_2_the_sample_list_does_not_write_the_memory(tmp_path, sample_list):
    """R5-2。"""
    col = collector(tmp_path, lambda conf: L)

    settle(col)

    assert not (tmp_path / "gh" / "p.json").exists()

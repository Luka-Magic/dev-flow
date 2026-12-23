"""#65 の変えないこと(R7: --topic・BOARD_TOPIC・本体の行、R8: すでにある記録)。"""
from __future__ import annotations

from samples import find_row
from test_topic_split import World, _git, _rows, _session_of, world  # noqa: F401  world は fixture

import records
import stages


def test_r7_1_the_topic_option_comes_first(world: World):
    wt = world.inner("heic", "feat/#15-heic")

    world.flow(wt, "report", "x", "--topic", "other")

    assert list(world.topics()) == ["other"]


def test_r7_2_board_topic_comes_first(world: World):
    wt = world.inner("heic", "feat/#15-heic")

    world.flow(wt, BOARD_TOPIC="other2")

    assert list(world.topics()) == ["other2"]


def test_r7_3_a_child_passing_the_topic_stays_in_the_same_row(world: World):
    wt = world.inner("requirements-common", "chore/requirements-common")
    world.flow(wt, "report", "付けた", "--topic", "requirements-common")
    world.flow(wt, "report", "付けない")
    sid = world.session(wt)

    board = world.board()

    assert list(world.topics()) == ["requirements-common"]
    assert [x["text"] for x in world.topics()["requirements-common"]] == ["付けた", "付けない"]
    assert [k for k in _rows(board) if "requirements" in k] == ["requirements-common"]
    assert _session_of(board, "requirements-common") == sid


def _main_on_a_numbered_branch(world: World) -> None:
    _git(world.app, "switch", "-q", "-c", "feat/#40-x")


def test_r7_4_the_main_folder_records_to_the_hub(world: World):
    _main_on_a_numbered_branch(world)

    world.flow(world.app)

    assert list(world.topics()) == ["_hub"]


def test_r7_5_a_session_in_the_main_folder_is_not_a_child(world: World):
    _main_on_a_numbered_branch(world)
    sid = world.session(world.app)

    board = world.board()

    [tab] = board["tabs"]
    assert "40" not in _rows(board)
    assert all(not r["session"] for r in tab["rows"])
    assert sid in tab["hub"]["note"]  # 本体のフォルダのセッション(hub の名前を付け忘れたもの)として扱う


def test_r7_6_a_lead_in_the_main_folder_has_its_own_row(world: World):
    _main_on_a_numbered_branch(world)

    world.flow(world.app, PARALLEL_ROLE="lead", PARALLEL_TEAM="docs")

    assert list(world.topics()) == ["_lead-docs"]


# ---- R8 すでにある記録は書き換えない

OLD = "chore-requirements-common"
NEW = "requirements-common"


def _old_and_new(world: World) -> tuple[bytes, str]:
    """古い題材の記録を直接書いたあと、R1-1 のとおり記録してセッションを置く。(古いファイルの中身, セッション ID)。"""
    records.append(world.root, "app", OLD, {"kind": "report", "text": "old"})
    before = records.record_path(world.root, "app", OLD).read_bytes()
    wt = world.inner(NEW, "chore/requirements-common")
    world.flow(wt)
    return before, world.session(wt)


def test_r8_1_an_old_record_stays_in_its_own_row(world: World):
    before, sid = _old_and_new(world)

    board = world.board()

    assert records.record_path(world.root, "app", OLD).read_bytes() == before
    assert (find_row(board, "app", OLD)["latest"], find_row(board, "app", OLD)["session"]) == ("old", None)
    assert find_row(board, "app", NEW)["latest"] == "x"
    assert _session_of(board, NEW) == sid


def test_r8_2_the_old_row_can_be_closed_with_step_done(world: World):
    _old_and_new(world)
    before = find_row(world.board(), "app", NEW)

    world.flow(world.app, "step", "完了", "--project", "app", "--topic", OLD)
    board = world.board()

    assert find_row(board, "app", OLD)["stage"] == stages.DONE
    after = find_row(board, "app", NEW)
    keys = ("stage", "status", "latest", "history", "issue")
    assert {k: after[k] for k in keys} == {k: before[k] for k in keys}
    assert after["session"]["session_id"] == before["session"]["session_id"]

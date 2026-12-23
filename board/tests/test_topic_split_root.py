"""#65 仕様 1「作業ツリーの根のフォルダで決める」: 根が置き場所の直下の 1 段目でないときも、flow と board がそろう。"""
from __future__ import annotations

import pytest

from test_topic_split import World, _git, _rows, _session_of, world  # noqa: F401  world は fixture


@pytest.mark.parametrize("detached", [False, True])
def test_a_worktree_two_levels_down_is_named_by_its_root(world: World, detached: bool):
    wt = world.inner("feat/heic", "chore/x")
    if detached:
        _git(wt, "checkout", "-q", "--detach")
    world.flow(wt)
    sid = world.session(wt)

    board = world.board()

    assert list(world.topics()) == ["heic"]
    assert _session_of(board, "heic") == sid
    assert "feat" not in _rows(board)


def test_a_worktree_inside_a_worktree_is_named_by_its_own_root(world: World):
    outer = world.inner("outer", "chore/outer")
    inner = outer / ".claude" / "worktrees" / "inner"
    _git(world.app, "worktree", "add", "-q", str(inner), "-b", "chore/inner")
    world.flow(inner)
    sid = world.session(inner)

    board = world.board()

    assert list(world.topics()) == ["inner"]
    assert _session_of(board, "inner") == sid

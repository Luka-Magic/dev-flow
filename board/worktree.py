"""作業フォルダの git の作業ツリーを、git のファイルから読む。

表を作るたびに読むので、git のコマンドは動かさない。見るのは、作業フォルダから上へたどって
最初に見つかる .git ファイル(gitdir: …)と、それが指す HEAD だけ。
"""
from __future__ import annotations

import os
from pathlib import Path

GITDIR_PREFIX = "gitdir: "
BRANCH_PREFIX = "ref: refs/heads/"


def read(cwd: str) -> dict[str, str] | None:
    """作業ツリーの {"root": 根のフォルダ, "main": 本体のパス, "branch": ブランチ名}。

    作業ツリーと分からないときは None: 本体・別のリポジトリ・submodule、.git が読めない・壊れている。
    作業ツリーでもブランチが分からない(HEAD が読めない、detached。rebase の途中など)ときは、branch が空。
    """
    path = Path(cwd)
    if not path.is_absolute():
        return None
    try:
        root = next((p for p in (path, *path.parents) if (p / ".git").exists()), None)
        return None if root is None else _linked(root)
    except (OSError, ValueError):  # ValueError は UTF-8 でない中身(UnicodeDecodeError)や、使えないパス
        return None


def _linked(root: Path) -> dict[str, str] | None:
    """root の .git が作業ツリーを指すファイルなら、その根・本体・ブランチ。"""
    line = _first_line(root / ".git")
    if not line.startswith(GITDIR_PREFIX):
        return None
    git_dir = Path(os.path.normpath(root / line.removeprefix(GITDIR_PREFIX)))  # 相対パスは root から
    common = git_dir.parent.parent
    if git_dir.parent.name != "worktrees" or common.name != ".git":  # submodule などは作業ツリーではない
        return None
    return {"root": str(root), "main": str(common.parent), "branch": _branch(git_dir)}


def _branch(git_dir: Path) -> str:
    """HEAD が指すブランチ名。読めない・ブランチの上にいないときは空。"""
    try:
        head = _first_line(git_dir / "HEAD")
    except (OSError, ValueError):
        return ""
    return head.removeprefix(BRANCH_PREFIX) if head.startswith(BRANCH_PREFIX) else ""


def _first_line(file: Path) -> str:
    """普通のファイルの 1 行目。フォルダや、読むと待たされる特殊なファイルは開かない。"""
    if not file.is_file():
        return ""
    with file.open(encoding="utf-8") as f:
        return f.readline().rstrip("\r\n")

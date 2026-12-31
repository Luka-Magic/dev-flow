"""#65: 番号の無い子の作業を、board の 1 行にまとめる(docs/test-cases/65-topic-split.md)。

本物の git の作業ツリーを一時フォルダに作り、flow.main で記録して、Collector.inputs() の材料を compose に渡す。
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

import collect
import compose
import flow
import records
from samples import closed_port, find_row


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(cwd), "-c", "user.email=t@example.invalid", "-c", "user.name=t", *args],
                   check=True, capture_output=True)


def _init(repo: Path) -> Path:
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "commit", "-q", "--allow-empty", "-m", "init")
    return repo


class _NoGitHub:
    def get(self, projects: dict) -> dict:
        return {}


class World:
    """一時フォルダの本体 app と、その記録・セッション・子の窓。"""

    def __init__(self, tmp: Path, root: Path, monkeypatch: pytest.MonkeyPatch):
        self.tmp, self.root, self.monkeypatch = tmp, root, monkeypatch
        self.app = _init(tmp / "app")
        self.sessions_dir = tmp / "sessions"
        self.sessions_dir.mkdir()
        self.windows: list[Path] = []
        config = tmp / "config.json"
        config.write_text(json.dumps({"projects": {"app": {"path": str(self.app)}},
                                      "wrapper_glob": str(tmp / "none-*"),
                                      "hub_script_glob": str(tmp / "none-*")}), encoding="utf-8")
        monkeypatch.setenv("BOARD_CONFIG", str(config))
        monkeypatch.delenv("BOARD_GH_FIXTURE", raising=False)

    def inner(self, name: str, branch: str) -> Path:
        """中の作業ツリー。"""
        path = self.app / ".claude" / "worktrees" / name
        _git(self.app, "worktree", "add", "-q", str(path), "-b", branch)
        return path

    def sibling(self, name: str, branch: str) -> Path:
        """隣の作業ツリー。"""
        path = self.tmp / name
        _git(self.app, "worktree", "add", "-q", str(path), "-b", branch)
        return path

    def flow(self, cwd: Path, *argv: str, **env: str) -> None:
        argv = argv or ("report", "x")
        assert flow.main(list(argv), cwd=cwd, env={"BOARD_ROOT": str(self.root), **env}) == 0

    def topics(self) -> dict[str, list[dict]]:
        return {topic: lines for (project, topic), lines in records.read_all(self.root).items() if project == "app"}

    def session(self, cwd: Path) -> str:
        sid = f"sid-{len(list(self.sessions_dir.iterdir()))}"
        doc = {"pid": os.getpid(), "sessionId": sid, "cwd": str(cwd), "name": sid, "kind": "interactive",
               "status": "idle"}
        (self.sessions_dir / f"{sid}.json").write_text(json.dumps(doc), encoding="utf-8")
        return sid

    def data(self) -> dict:
        """Collector.inputs() の材料。tmux だけは偽物(子の窓の一覧)。"""
        listing = "".join(f"app\t{i}\t%{i}\tclaude\t{cwd}\n" for i, cwd in enumerate(self.windows, 1))

        def run(args: list[str], **kw):
            found = args[:3] == ["tmux", "list-panes", "-a"]
            return subprocess.CompletedProcess(args, 0 if found else 1, stdout=listing if found else "", stderr="")

        collector = collect.Collector(self.root, f"http://127.0.0.1:{closed_port()}", sessions_dir=self.sessions_dir,
                                      pane_reader=lambda pane: "", gh=_NoGitHub(), diagrams_dir=self.tmp / "diagrams",
                                      transcripts_dir=self.tmp / "transcripts")
        with self.monkeypatch.context() as m:
            m.setattr(collect, "subprocess",
                      SimpleNamespace(run=run, TimeoutExpired=subprocess.TimeoutExpired))
            return collector.inputs()

    def board(self) -> dict:
        return compose.compose(self.data())


@pytest.fixture
def world(tmp_path: Path, board_root: Path, monkeypatch: pytest.MonkeyPatch) -> World:
    return World(tmp_path, board_root, monkeypatch)


def _rows(board: dict) -> dict[str, dict]:
    return {r["topic"]: r for tab in board["tabs"] for r in tab["rows"] if r["project"] == "app"}


def _session_of(board: dict, topic: str) -> str | None:
    session = find_row(board, "app", topic)["session"]
    return session and session["session_id"]


# ---- R1 番号の無い子は、flow の記録とセッションが同じ 1 行に入る


def test_r1_1_a_worktree_without_a_number_takes_the_folder_key(world: World):
    wt = world.inner("requirements-common", "chore/requirements-common")

    world.flow(wt)

    assert list(world.topics()) == ["requirements-common"]
    assert world.topics()["requirements-common"][0].get("issue") is None
    assert not (world.root / "records" / "app" / "chore-requirements-common.jsonl").exists()


def test_r1_2_the_record_and_the_session_share_one_row(world: World):
    wt = world.inner("requirements-common", "chore/requirements-common")
    world.flow(wt)
    sid = world.session(wt)

    board = world.board()

    assert [k for k in _rows(board) if "requirements" in k] == ["requirements-common"]
    assert find_row(board, "app", "requirements-common")["latest"] == "x"
    assert _session_of(board, "requirements-common") == sid


def test_r1_3_a_sibling_worktree_drops_the_main_folder_name(world: World):
    wt = world.sibling("app-ui-comments-latest", "chore/ui-comments-latest")
    world.flow(wt)
    sid = world.session(wt)

    board = world.board()

    assert list(world.topics()) == ["ui-comments-latest"]
    assert [k for k in _rows(board) if "ui-comments" in k] == ["ui-comments-latest"]
    assert find_row(board, "app", "ui-comments-latest")["latest"] == "x"
    assert _session_of(board, "ui-comments-latest") == sid


def test_r1_4_a_subfolder_is_decided_by_the_worktree_root(world: World):
    wt = world.inner("requirements-common", "chore/requirements-common")
    sub = wt / "docs" / "specs"
    sub.mkdir(parents=True)
    world.flow(sub)
    sid = world.session(sub)

    board = world.board()

    assert list(world.topics()) == ["requirements-common"]
    assert _session_of(board, "requirements-common") == sid
    assert not {"docs", "specs"} & set(_rows(board))


def test_r1_5_unusable_characters_are_replaced_as_before(world: World):
    wt = world.inner("fix.ui notes", "chore/fix-ui")
    world.flow(wt)
    sid = world.session(wt)

    board = world.board()

    assert list(world.topics()) == ["fix-ui-notes"]
    assert list(_rows(board)) == ["fix-ui-notes"]
    assert _session_of(board, "fix-ui-notes") == sid


def test_r1_6_flow_uses_the_branch_when_the_folder_key_is_empty(world: World):
    wt = world.inner("日本語", "chore/jp-work")

    world.flow(wt)

    assert list(world.topics()) == ["chore-jp-work"]


# ---- R2 ブランチに番号があれば、flow も board もその番号の行


def _assert_numbered(world: World, board: dict, topic: str, sid: str) -> None:
    assert list(world.topics()) == [topic]
    assert world.topics()[topic][0]["issue"] == int(topic)
    row = find_row(board, "app", topic)
    assert row["issue"] == int(topic)
    assert row["latest"] == "x"
    assert _session_of(board, topic) == sid


def test_r2_1_a_numbered_child_is_unchanged(world: World):
    wt = world.inner("65-topic-split", "feat/#65-topic-split")
    world.flow(wt)
    sid = world.session(wt)

    board = world.board()

    assert list(_rows(board)) == ["65"]
    _assert_numbered(world, board, "65", sid)


def test_r2_2_a_number_only_in_the_branch(world: World):
    wt = world.inner("heic", "feat/#15-heic")
    world.flow(wt)
    sid = world.session(wt)

    board = world.board()

    _assert_numbered(world, board, "15", sid)
    assert "heic" not in _rows(board)


def test_r2_3_a_number_only_in_the_folder(world: World):
    wt = world.inner("7-add-export", "feat/add-export")
    world.flow(wt)
    sid = world.session(wt)

    _assert_numbered(world, world.board(), "7", sid)


def test_r2_4_the_branch_number_comes_before_the_folder_number(world: World):
    wt = world.inner("7-old", "feat/#12-new")
    world.flow(wt)
    sid = world.session(wt)

    board = world.board()

    _assert_numbered(world, board, "12", sid)
    assert "7" not in _rows(board)


def test_r2_5_a_sibling_worktree_takes_the_folder_number(world: World):
    wt = world.sibling("app-9-fix", "chore/fix")
    world.flow(wt)
    sid = world.session(wt)

    _assert_numbered(world, world.board(), "9", sid)


def test_r2_6_digits_that_are_not_a_number_prefix_stay_a_name(world: World):
    wt = world.inner("65x-plan", "chore/plan")
    world.flow(wt)
    sid = world.session(wt)

    board = world.board()

    assert list(world.topics()) == ["65x-plan"]
    assert world.topics()["65x-plan"][0].get("issue") is None
    assert find_row(board, "app", "65x-plan")["latest"] == "x"
    assert _session_of(board, "65x-plan") == sid
    assert "65" not in _rows(board)


# ---- R3 子の窓だけのとき(セッションがまだ無い)も同じ行


def test_r3_1_a_child_window_of_a_nameless_worktree(world: World):
    wt = world.inner("requirements-common", "chore/requirements-common")
    world.flow(wt)
    world.windows.append(wt)

    board = world.board()

    assert [k for k in _rows(board) if "requirements" in k] == ["requirements-common"]
    assert find_row(board, "app", "requirements-common")["launch"]["state"] == "starting"


def test_r3_2_a_child_window_with_the_number_only_in_the_branch(world: World):
    world.windows.append(world.inner("heic", "feat/#15-heic"))

    board = world.board()

    assert find_row(board, "app", "15")["launch"]["state"] == "starting"
    assert "heic" not in _rows(board)


# ---- R4 別のリポジトリのブランチの番号は使わない


def test_r4_1_a_neighbouring_repository_keeps_the_folder(world: World):
    other = _init(world.tmp / "app-playground")
    _git(other, "switch", "-q", "-c", "feat/#30-x")
    sid = world.session(other)

    board = world.board()

    assert "30" not in _rows(board)
    assert find_row(board, "app", "playground")["issue"] is None
    assert _session_of(board, "playground") == sid


def test_r4_2_a_worktree_of_another_repository_keeps_the_folder(world: World):
    other = _init(world.tmp / "other")
    side = world.tmp / "app-side"
    _git(other, "worktree", "add", "-q", str(side), "-b", "feat/#31-y")
    sid = world.session(side)

    board = world.board()

    assert "31" not in _rows(board)
    assert _session_of(board, "side") == sid


# ---- R5 git のファイルが読めないときは、ブランチが無いものとして決める


def test_r5_1_a_detached_worktree_is_decided_by_the_folder(world: World):
    wt = world.inner("heic", "feat/#15-heic")
    _git(wt, "checkout", "-q", "--detach")
    sid = world.session(wt)

    board = world.board()

    assert _session_of(board, "heic") == sid


def test_r5_2_flow_moves_the_same_way_when_detached(world: World):
    wt = world.inner("heic", "feat/#15-heic")
    _git(wt, "checkout", "-q", "--detach")

    world.flow(wt)

    assert list(world.topics()) == ["heic"]


def test_r5_3_a_broken_git_file_does_not_stop_the_board(world: World):
    broken = world.inner("heic", "feat/#15-heic")
    (broken / ".git").write_text("garbage", encoding="utf-8")
    sid = world.session(broken)
    fine = world.session(world.inner("65-topic-split", "feat/#65-topic-split"))

    board = world.board()

    assert _session_of(board, "heic") == sid
    assert _session_of(board, "65") == fine


def test_r5_4_a_plain_folder_without_git_is_unchanged(world: World):
    loose = world.app / ".claude" / "worktrees" / "loose"
    loose.mkdir(parents=True)
    sid = world.session(loose)

    board = world.board()

    assert _session_of(board, "loose") == sid


def test_r5_5_a_missing_git_folder_does_not_stop_the_board(world: World):
    wt = world.inner("heic", "feat/#15-heic")
    shutil.rmtree(world.app / ".git" / "worktrees" / "heic")
    sid = world.session(wt)

    board = world.board()

    assert _session_of(board, "heic") == sid


# ---- R6 表を作るとき、git のコマンドを動かさない


def test_r6_1_composing_runs_no_command(world: World, monkeypatch: pytest.MonkeyPatch):
    wt = world.inner("heic", "feat/#15-heic")
    world.flow(wt)
    sid = world.session(wt)
    data = world.data()

    def forbidden(*args, **kw):
        raise AssertionError(f"コマンドを動かした: {args}")

    with monkeypatch.context() as m:
        m.setattr(subprocess, "run", forbidden)
        m.setattr(subprocess, "Popen", forbidden)
        board = compose.compose(data)

    _assert_numbered(world, board, "15", sid)

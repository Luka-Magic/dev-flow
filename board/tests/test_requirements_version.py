"""requirements-version.sh: 要件の文書の版の写し(R7 写す、R8 断るときは何も変えない)。"""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "dev-flow" / "parallel" / "requirements-version.sh"
PAGES = {"README.md": "# 入口\n", "common/speed.md": "速さ\n", "board/rows.md": "行\n"}


def _repo(tmp_path: Path, pages: dict[str, str] = PAGES) -> Path:
    repo = tmp_path / "repo"
    for name, body in pages.items():
        page = repo / "docs" / "requirements" / name
        page.parent.mkdir(parents=True, exist_ok=True)
        page.write_text(body, encoding="utf-8")
    return repo


def _run(*args: object) -> subprocess.CompletedProcess:
    return subprocess.run([str(SCRIPT), *map(str, args)], capture_output=True, text=True, timeout=30)


def _files(folder: Path) -> dict[str, str]:
    return {str(f.relative_to(folder)): f.read_text(encoding="utf-8") for f in folder.rglob("*") if f.is_file()}


def test_r7_1_copies_every_page_and_prints_where(tmp_path: Path):
    repo = _repo(tmp_path)

    res = _run(repo, "0.1.0")

    assert res.returncode == 0, res.stderr
    assert _files(repo / "docs" / "requirements" / "versions" / "0.1.0") == PAGES
    [line] = res.stdout.splitlines()
    assert "versions/0.1.0" in line


def _with_first_version(tmp_path: Path) -> tuple[Path, Path, dict[str, str]]:
    """0.1.0 を切ったあと、入口を書き換えたリポジトリ。(リポジトリ, 要件の置き場所, 0.1.0 の中身)"""
    repo = _repo(tmp_path)
    req = repo / "docs" / "requirements"
    assert _run(repo, "0.1.0").returncode == 0
    (req / "README.md").write_text("# 新しい入口\n", encoding="utf-8")
    return repo, req, _files(req / "versions" / "0.1.0")


def test_r7_2_earlier_versions_are_not_copied_into_the_new_one(tmp_path: Path):
    repo, req, _ = _with_first_version(tmp_path)

    res = _run(repo, "0.2.0")

    assert res.returncode == 0, res.stderr
    assert not (req / "versions" / "0.2.0" / "versions").exists()
    assert _files(req / "versions" / "0.2.0") == {**PAGES, "README.md": "# 新しい入口\n"}


def test_r7_3_earlier_versions_are_not_rewritten(tmp_path: Path):
    repo, req, first = _with_first_version(tmp_path)

    assert _run(repo, "0.2.0").returncode == 0
    assert _files(req / "versions" / "0.1.0") == first == PAGES


def _git(repo: Path, *args: str) -> str:
    cmd = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args]
    return subprocess.run(cmd, capture_output=True, text=True, check=True, timeout=30).stdout


def test_r7_4_does_not_commit(tmp_path: Path):
    repo = _repo(tmp_path)
    _git(repo, "init", "-q")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "init")
    head = _git(repo, "rev-parse", "HEAD")

    assert _run(repo, "0.1.0").returncode == 0
    assert _git(repo, "rev-parse", "HEAD") == head
    untracked = _git(repo, "status", "--porcelain", "--untracked-files=all").splitlines()
    assert sorted(untracked) == sorted(f"?? docs/requirements/versions/0.1.0/{name}" for name in PAGES)


def test_r7_5_numbers_with_several_digits_are_a_version(tmp_path: Path):
    repo = _repo(tmp_path)

    res = _run(repo, "10.20.300")

    assert res.returncode == 0, res.stderr
    assert (repo / "docs" / "requirements" / "versions" / "10.20.300" / "README.md").is_file()


def _tree(folder: Path) -> dict[str, str | None]:
    """フォルダの中身すべて(空のフォルダも)。"""
    return {str(f.relative_to(folder)): f.read_text(encoding="utf-8") if f.is_file() else None
            for f in folder.rglob("*")}


def _refused(tmp_path: Path, repo: Path, *args: object) -> None:
    """終了コード 1 で、理由を標準エラーに出し、何も変えない。"""
    before = _tree(tmp_path)

    res = _run(*args)

    assert res.returncode == 1, (res.returncode, res.stderr)
    assert res.stderr.strip() and not res.stdout
    assert _tree(tmp_path) == before


def test_r8_1_a_leading_v_is_refused(tmp_path: Path):
    repo = _repo(tmp_path)

    _refused(tmp_path, repo, repo, "v0.1.0")


def test_r8_2_two_numbers_are_refused(tmp_path: Path):
    repo = _repo(tmp_path)

    _refused(tmp_path, repo, repo, "0.1")


def test_r8_3_four_numbers_are_refused(tmp_path: Path):
    repo = _repo(tmp_path)

    _refused(tmp_path, repo, repo, "0.1.0.1")


@pytest.mark.parametrize("version", ["0.1.0-rc1", "0.1.0\n", "0.1.0\n0.2.0", ""])
def test_r8_4_anything_after_the_numbers_is_refused(tmp_path: Path, version: str):
    repo = _repo(tmp_path)

    _refused(tmp_path, repo, repo, version)


def test_r8_5_path_characters_are_refused(tmp_path: Path):
    repo = _repo(tmp_path)

    _refused(tmp_path, repo, repo, "../0.1.0")


def test_r8_6_an_existing_version_is_not_rewritten(tmp_path: Path):
    repo, _, _ = _with_first_version(tmp_path)

    _refused(tmp_path, repo, repo, "0.1.0")


def test_r8_7_without_the_entry_page_it_is_refused(tmp_path: Path):
    repo = _repo(tmp_path, {"common/speed.md": "速さ\n"})

    _refused(tmp_path, repo, repo, "0.1.0")


def test_r8_8_one_argument_is_refused(tmp_path: Path):
    repo = _repo(tmp_path)

    _refused(tmp_path, repo, repo)
    assert "使い方" in _run(repo).stderr


def test_r8_9_three_arguments_are_refused(tmp_path: Path):
    repo = _repo(tmp_path)

    _refused(tmp_path, repo, repo, "0.1.0", "extra")


@pytest.mark.parametrize("had_versions", [False, True])
def test_r8_10_a_failure_on_the_way_leaves_no_partial_copy(tmp_path: Path, had_versions: bool):
    repo = _repo(tmp_path)
    req = repo / "docs" / "requirements"
    if had_versions:
        (req / "versions").mkdir()
    locked = req / "common" / "speed.md"
    locked.chmod(0o000)
    try:
        res = _run(repo, "0.1.0")
    finally:
        locked.chmod(0o644)

    assert res.returncode == 1 and res.stderr.strip()
    assert (req / "versions").exists() is had_versions  # 自分が作った空の versions/ は消し、あったものは残す
    assert not had_versions or list((req / "versions").iterdir()) == []


def test_r7_1_hidden_files_are_copied_too(tmp_path: Path):
    pages = {**PAGES, ".order": "1\n", "board/.keep": ""}
    repo = _repo(tmp_path, pages)

    assert _run(repo, "0.1.0").returncode == 0
    assert _files(repo / "docs" / "requirements" / "versions" / "0.1.0") == pages

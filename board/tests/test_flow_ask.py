"""flow ask: ユーザーへの確認を記録する(子も hub も)。flow answers: 答えを取り直す。"""
from __future__ import annotations

import subprocess
from pathlib import Path

import flow
import records

SID = "11111111-2222-3333-4444-555555555555"


def test_ask_records_question_options_recommendation_and_who_asked(board_root: Path, tmp_path: Path):
    env = {"BOARD_ROOT": str(board_root), "CLAUDE_CODE_SESSION_ID": SID}

    code = flow.main(["ask", "PR を作ってマージしてよいか", "--option", "はい", "--option", "まだ", "--recommend", "1",
                      "--project", "demo", "--topic", "16"], cwd=tmp_path, env=env)

    assert code == 0
    [entry] = records.read(board_root, "demo", "16")
    assert {k: entry[k] for k in ("kind", "text", "options", "recommend", "session_id", "cwd", "issue")} == {
        "kind": "ask", "text": "PR を作ってマージしてよいか", "options": ["はい", "まだ"], "recommend": 1,
        "session_id": SID, "cwd": str(tmp_path), "issue": 16}
    assert len(entry["ask_id"]) == 8


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True)


def test_ask_from_the_main_folder_without_topic_goes_to_the_hub_row(board_root: Path, tmp_path: Path):
    repo = tmp_path / "sample_app"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "-c", "user.email=t@example.invalid", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "init")

    code = flow.main(["ask", "次はどの issue から始めるか"], cwd=repo, env={"BOARD_ROOT": str(board_root)})

    assert code == 0
    [entry] = records.read(board_root, "sample_app", "_hub")
    assert entry["kind"] == "ask"


def test_recommendation_must_point_at_an_option(board_root: Path, tmp_path: Path):
    env = {"BOARD_ROOT": str(board_root)}

    code = flow.main(["ask", "どちら", "--option", "a", "--recommend", "2", "--project", "demo", "--topic", "1"],
                     cwd=tmp_path, env=env)

    assert code == 2
    assert not (board_root / "records").exists()


def test_answers_prints_the_answers_to_my_questions(board_root: Path, tmp_path: Path, capsys):
    env = {"BOARD_ROOT": str(board_root), "CLAUDE_CODE_SESSION_ID": SID}
    flow.main(["ask", "マージしてよいか", "--project", "demo", "--topic", "16"], cwd=tmp_path, env=env)
    flow.main(["ask", "名前は", "--project", "demo", "--topic", "16"], cwd=tmp_path, env=env)
    first = records.read(board_root, "demo", "16")[0]
    records.append(board_root, "demo", "16", {"kind": "answer", "ask_id": first["ask_id"], "answer": "はい"})
    capsys.readouterr()

    code = flow.main(["answers", "--project", "demo"], cwd=tmp_path, env=env)

    out = capsys.readouterr().out
    assert code == 0
    assert f"{first['ask_id']} マージしてよいか → はい" in out
    assert "名前は → (まだ答えが無い)" in out


def test_stuck_gets_an_id_and_its_reply_is_read_with_answers(board_root: Path, tmp_path: Path, capsys):
    env = {"BOARD_ROOT": str(board_root), "CLAUDE_CODE_SESSION_ID": SID}
    flow.main(["stuck", "DB に入れない", "--project", "demo", "--topic", "16"], cwd=tmp_path, env=env)
    [entry] = records.read(board_root, "demo", "16")
    records.append(board_root, "demo", "16", {"kind": "answer", "ask_id": entry["stuck_id"], "answer": "docker を起こして"})
    capsys.readouterr()

    flow.main(["answers", "--project", "demo"], cwd=tmp_path, env=env)

    assert entry["stuck_id"].startswith("stuck-") and entry["session_id"] == SID
    assert f"{entry['stuck_id']} 詰まった: DB に入れない → docker を起こして" in capsys.readouterr().out


def test_report_from_the_main_folder_without_topic_goes_to_the_hub_row_not_a_main_row(board_root: Path, tmp_path: Path):
    repo = tmp_path / "sample_app"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "-c", "user.email=t@example.invalid", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "init")

    code = flow.main(["report", "#8 完了"], cwd=repo, env={"BOARD_ROOT": str(board_root)})

    assert code == 0
    assert [e["kind"] for e in records.read(board_root, "sample_app", "_hub")] == ["report"]
    assert records.read(board_root, "sample_app", "main") == []

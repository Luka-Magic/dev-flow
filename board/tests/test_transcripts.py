"""セッションの発言(transcript)を読む: アシスタントの文だけ、末尾から、読むだけ。"""
from __future__ import annotations

import json
from pathlib import Path

import transcripts


def _write(base: Path, cwd: str, sid: str, entries: list[dict], pad: int = 0) -> Path:
    folder = base / transcripts.folder_name(cwd)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{sid}.jsonl"
    lines = [json.dumps({"type": "user", "message": {"content": "x" * pad}})] if pad else []
    path.write_text("\n".join(lines + [json.dumps(e, ensure_ascii=False) for e in entries]) + "\n")
    return path


def said(text: str, mid: str, ts: str = "2026-09-01T01:00:00.000Z", side: bool = False) -> dict:
    return {"type": "assistant", "isSidechain": side, "timestamp": ts,
            "message": {"id": mid, "content": [{"type": "text", "text": text}]}}


def tool(mid: str) -> dict:
    return {"type": "assistant", "timestamp": "2026-09-01T01:00:01.000Z",
            "message": {"id": mid, "content": [{"type": "tool_use", "name": "Bash", "input": {"command": "rm"}}]}}


def test_folder_name_is_the_cwd_with_every_other_character_made_a_dash():
    assert transcripts.folder_name("/work/demo_x/.claude/worktrees/7-a") == "-work-demo-x--claude-worktrees-7-a"


def test_only_assistant_text_is_read_and_tools_and_side_chains_are_left_out(tmp_path: Path):
    _write(tmp_path, "/w", "s1", [said("先に計画を立てます", "m1"), tool("m1"), said("サブ", "m2", side=True),
                                  {"type": "user", "message": {"content": "ユーザーの文"}},
                                  said("できました。**3 件**直した", "m3", "2026-09-01T02:00:00.000Z")])

    got = transcripts.read(tmp_path, "/w", "s1")

    assert [u["text"] for u in got] == ["先に計画を立てます", "できました。**3 件**直した"]
    assert got[-1]["at"] > got[0]["at"]


def test_large_files_are_read_from_the_end(tmp_path: Path):
    _write(tmp_path, "/w", "s1", [said("古い", "m0")] + [said(f"文 {i}", f"m{i + 1}") for i in range(3)],
           pad=transcripts.TAIL_BYTES * 2)

    got = transcripts.read(tmp_path, "/w", "s1", keep=2)

    assert [u["text"] for u in got] == ["文 1", "文 2"]


def test_missing_files_and_bad_ids_give_nothing(tmp_path: Path):
    assert transcripts.read(tmp_path, "/w", "none") == []
    assert transcripts.read(tmp_path, "/w", "../../etc/passwd") == []


def test_line_separators_inside_text_do_not_break_lines(tmp_path: Path):
    _write(tmp_path, "/w", "s1", [said("前 後\x85終わり", "m1")], pad=transcripts.TAIL_BYTES * 2)

    assert [u["text"] for u in transcripts.read(tmp_path, "/w", "s1")] == ["前 後\x85終わり"]

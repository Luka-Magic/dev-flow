"""実装前の説明のページ(<日付>-plan-<番号>-<slug>.html)を、記録が無くても見つける。"""
from __future__ import annotations

from pathlib import Path

import briefs


def _page(folder: Path, name: str, topic: str, round_: int = 1, title: str = "#56 こうします") -> Path:
    path = folder / name
    path.write_text(f'<!DOCTYPE html><html><head><title>{title}</title></head><body>'
                    f'<form data-topic="{topic}" data-round="{round_}"></form></body></html>', encoding="utf-8")
    return path


def test_unanswered_brief_page_is_found_with_its_topic_round_and_title(tmp_path: Path):
    _page(tmp_path, "20261128-plan-56-sticky-header.html", "plan-56-sticky-header")
    (tmp_path / "grill-demo-56-sticky-header.html").write_text("<html></html>", encoding="utf-8")

    found = briefs.scan(tmp_path)

    assert found == [{"file": "20261128-plan-56-sticky-header.html", "topic": "plan-56-sticky-header", "round": 1,
                      "project": None, "answered": False, "answered_at": None, "title": "#56 こうします",
                      "modified_at": (tmp_path / "20261128-plan-56-sticky-header.html").stat().st_mtime,
                      "date": "20261128", "form": True}]


def test_brief_is_answered_only_when_the_answer_for_its_current_round_arrived(tmp_path: Path):
    _page(tmp_path, "20261124-plan-6-dir-rules.html", "plan-6-dir-rules", round_=2)
    _page(tmp_path, "20261125-plan-11-trial-videos.html", "plan-11-trial-videos")
    answers = tmp_path / "answers"
    answers.mkdir()
    (answers / "plan-6-dir-rules-round-1.json").write_text("{}", encoding="utf-8")       # 古いラウンドだけ
    (answers / "plan-11-trial-videos-round-1.json").write_text("{}", encoding="utf-8")

    found = {b["topic"]: b["answered"] for b in briefs.scan(tmp_path)}

    assert found == {"plan-6-dir-rules": False, "plan-11-trial-videos": True}


def test_collector_reads_brief_pages_from_the_diagrams_folder(tmp_path: Path, monkeypatch):
    import collect

    _page(tmp_path, "20261128-plan-56-sticky-header.html", "plan-56-sticky-header")
    monkeypatch.setenv("BOARD_DIAGRAMS_DIR", str(tmp_path))

    collector = collect.Collector(tmp_path / "devflow", "http://127.0.0.1:9", sessions_dir=tmp_path / "none")

    assert [b["topic"] for b in collector.briefs()] == ["plan-56-sticky-header"]


def test_unchanged_pages_are_not_read_again(tmp_path: Path, monkeypatch):
    _page(tmp_path, "20261128-plan-56-sticky-header.html", "plan-56-sticky-header")
    briefs.scan(tmp_path)
    reads = []
    monkeypatch.setattr(briefs, "_read", lambda path: reads.append(path.name) or "")

    again = briefs.scan(tmp_path)

    assert reads == [] and again[0]["topic"] == "plan-56-sticky-header"


def test_brief_pages_in_a_project_folder_are_found_with_the_project(tmp_path: Path):
    folder = tmp_path / "p" / "demo"
    folder.mkdir(parents=True)
    _page(folder, "20261219-plan-56-sticky-header.html", "plan-56-sticky-header")
    (tmp_path / "p" / "bad name").mkdir()

    found = briefs.scan(tmp_path)

    assert [(b["file"], b["project"]) for b in found] == [("p/demo/20261219-plan-56-sticky-header.html", "demo")]


def test_a_brief_in_a_project_folder_belongs_to_that_project_by_the_folder_name():
    brief = {"topic": "plan-56-sticky-header", "project": "dev-flow"}
    paths = {"dev-flow-board": "/home/u/ai_agent/dev-flow", "demo": "/work/demo"}

    assert briefs.owner(brief, {}, [], paths) == ("dev-flow-board", 56)
    assert briefs.owner({**brief, "project": "demo"}, {}, [], paths) == ("demo", 56)
    assert briefs.owner({**brief, "project": "unknown"}, {}, [], paths) is None

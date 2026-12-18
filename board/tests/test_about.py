"""プロジェクトの概要: 設定ファイルに書き、表のタブに出す。リンクは http/https だけ。"""
from __future__ import annotations

from pathlib import Path

import pytest

import about
import slots


def test_about_is_saved_next_to_the_slot_count_and_read_back(tmp_path: Path):
    slots.write(tmp_path, "demo", 3)
    about.write(tmp_path, "demo", {"text": " 動画を AI と編集するツール \n", "links": [
        {"name": "開発中", "url": "http://localhost:5390/"}, {"name": "", "url": "https://github.com/o/r"}, {"url": ""}]})

    assert about.read(tmp_path, "demo") == {"text": "動画を AI と編集するツール", "links": [
        {"name": "開発中", "url": "http://localhost:5390/"}, {"name": "github.com", "url": "https://github.com/o/r"}]}
    assert slots.read(tmp_path, "demo") == 3  # 子の数は消えない


def test_links_must_be_web_urls(tmp_path: Path):
    with pytest.raises(ValueError):
        about.write(tmp_path, "demo", {"text": "x", "links": [{"name": "a", "url": "javascript:alert(1)"}]})


def test_missing_about_is_none(tmp_path: Path):
    assert about.read(tmp_path, "demo") is None


def test_tab_visibility_defaults_to_show_and_only_takes_show_or_hide(tmp_path: Path):
    assert about.read_visibility(tmp_path, "demo") == "show"
    about.write_visibility(tmp_path, "demo", "hide")
    assert about.read_visibility(tmp_path, "demo") == "hide"
    with pytest.raises(ValueError):
        about.write_visibility(tmp_path, "demo", "auto")  # 動いているかで出し分けるのはやめた


def test_projects_lists_every_settings_file_even_without_a_project_definition(tmp_path: Path):
    about.write_visibility(tmp_path, "billing", "hide")
    slots.write(tmp_path, "demo", 2)

    assert about.projects(tmp_path) == ["billing", "demo"]


def test_tab_order_is_saved_apart_from_projects_and_rejects_bad_names(tmp_path: Path):
    about.write_order(tmp_path, ["birdlog", "ai_movie"])
    assert about.read_order(tmp_path) == ["birdlog", "ai_movie"]
    assert "_board" not in about.projects(tmp_path)
    with pytest.raises(ValueError):
        about.write_order(tmp_path, ["a", "a"])
    with pytest.raises(ValueError):
        about.write_order(tmp_path, ["../x"])

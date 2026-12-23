"""check-pr.sh の「5 UI 確認」: この issue の UI 確認の質問票を check-mock.py にかける(#41)。

例の ID は docs/test-cases/41-ui-check-mock.md の R6。CLI だけを叩く。World は check_pr_world.py。
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from check_pr_world import CHECK_PR, GOOD_SHEET, NO_LINK_SHEET, World

FILE = "ui-app-37-mock-round-1.json"
SEND_BACK = "モックのページを確かめられない。子へ差し戻す"


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(tmp_path)


def test_R6_1_an_answer_with_a_mock_is_ok(world: World):
    world.answer("ui-app-37-mock")
    res = world.run()
    line = res.ok()
    assert "ui-app-37-mock" in line and "モックのリンクあり" in line


def test_R6_2_a_missing_questionnaire_is_ng(world: World):
    world.answer("ui-app-37-mock", mock=False)
    line = world.run().ng()
    assert FILE in line and "モックの有無を確かめられない" in line


def test_R6_3_a_questionnaire_without_links_is_sent_back(world: World):
    world.answer("ui-app-37-mock")
    world.data("ui-app-37-mock", NO_LINK_SHEET)
    line = world.run().ng()
    assert FILE in line and "ラウンド 1 Q1: モックのページへのハッシュ付きリンクが無い" in line
    assert SEND_BACK in line


def test_R6_4_a_broken_questionnaire_is_sent_back_with_the_reason(world: World):
    world.answer("ui-app-37-mock")
    world.data("ui-app-37-mock", "{")
    line = world.run().ng()
    assert FILE in line and "子へ差し戻す" in line


def test_R6_5_two_answers_of_one_topic_are_one(world: World):
    world.answer("ui-app-37-mock")
    (world.answers / "ui-app-37-mock-round-2.json").write_text(json.dumps({"answers": {}}), encoding="utf-8")
    world.run().ok()


def test_R6_6_two_topics_both_good_is_ok(world: World):
    world.answer("ui-app-37-a")
    world.answer("ui-app-37-b")
    world.run().ok()


def test_R6_7_one_bad_topic_of_two_is_ng(world: World):
    world.answer("ui-app-37-a")
    world.answer("ui-app-37-b")
    world.data("ui-app-37-b", NO_LINK_SHEET)
    assert "ui-app-37-b" in world.run().ng()


def test_R6_8_depth_none_is_not_checked(world: World):
    world.answer("ui-app-37-mock", mock=False)
    assert "不要" in world.run(labels=("ui:none",)).ok()


def test_R6_9_an_answer_of_another_project_is_not_checked(world: World):
    world.answer("ui-ai-video-editor-37-chat", mock=False)
    world.answer("ui-app-37-mock")
    world.run().ok()


def test_R6_10_an_answer_of_unknown_owner_is_not_checked(world: World):
    world.answer("ui-37-foo", mock=False)
    world.answer("ui-app-37-mock")
    world.run().ok()


def test_R6_11_the_ng_without_any_answer_is_unchanged(world: World):
    line = world.run().ng()
    assert "ui-check を飛ばしている" in line
    assert "モックの有無を確かめられない" not in line and "モックのページを確かめられない" not in line


def test_R6_12_grill_data_dir_is_read(world: World):
    elsewhere = world.tmp / "e"
    world.answer("ui-app-37-mock", mock=False)
    world.data("ui-app-37-mock", GOOD_SHEET, directory=elsewhere)
    world.run(data_env=str(elsewhere)).ok()


def test_R6_13_diagrams_dir_reaches_check_mock(world: World):
    diagrams = world.tmp / "diagrams"
    (diagrams / "assets" / "ui-37").mkdir(parents=True)
    (diagrams / "assets" / "ui-37" / "index.html").write_text("<html></html>", encoding="utf-8")
    sheet = {"kind": "ui-check", "rounds": [{"status": "answered", "questions": [
        {"id": "Q1", "title": "見た目", "body": '<a href="assets/ui-37/index.html#a">モック</a>'}]}]}
    world.answer("ui-app-37-mock")
    world.data("ui-app-37-mock", sheet)
    world.run(env={"DIAGRAMS_DIR": str(diagrams)}).ok()


def test_R6_14_a_symlink_to_check_pr_finds_the_tool(world: World):
    link = world.tmp / "elsewhere" / "check-pr.sh"
    link.parent.mkdir()
    link.symlink_to(CHECK_PR)
    world.answer("ui-app-37-mock")
    world.run(script=link).ok()

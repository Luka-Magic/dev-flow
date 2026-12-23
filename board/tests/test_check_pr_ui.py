"""check-pr.sh の「5 UI 確認」: 回答をこのプロジェクトとこの issue のものだけに絞る(#54)。

例の ID は docs/test-cases/54-checkpr-ui-project.md の R1〜R6。CLI だけを叩く。
World は check_pr_world.py。ui- の回答には、既定でモックのある質問票のデータが付く(#41 のあとの前提)。
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from check_pr_world import World


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(tmp_path)


def test_R1_1_topic_shows_it_is_ours(world: World):
    world.answer("ui-app-37-mock")
    assert "ui-app-37-mock" in world.run().ok()


def test_R1_2_same_number_of_another_project_is_not_counted(world: World):
    world.answer("ui-ai-video-editor-37-chat")
    world.run().ng()


def test_R1_3_a_number_that_only_starts_the_same_is_not_counted(world: World):
    world.answer("ui-app-370-x")
    world.run().ng()


def test_R1_4_a_number_with_a_leading_digit_is_not_counted(world: World):
    world.answer("ui-app-137-x")
    world.run().ng()


def test_R1_5_digits_followed_by_letters_are_not_counted(world: World):
    world.answer("ui-app-37a-x")
    world.run().ng()


def test_R1_6_data_identifies_a_topic_with_only_a_number(world: World):
    world.answer("ui-37-mock")
    world.data("ui-37-mock", {"project": "app", "issue": 37})
    world.run().ok()


def test_R1_7_the_project_in_the_data_wins(world: World):
    world.answer("ui-app-37-mock")
    world.data("ui-app-37-mock", {"project": "other", "issue": 37})
    world.run().ng()


def test_R1_8_the_issue_in_the_data_wins(world: World):
    world.answer("ui-app-37-mock")
    world.data("ui-app-37-mock", {"project": "app", "issue": 12})
    world.run().ng()


def test_R1_9_the_issue_may_be_a_string_of_digits(world: World):
    world.answer("ui-x-mock")
    world.data("ui-x-mock", {"project": "app", "issue": "37"})
    world.run().ok()


def test_R1_10_without_project_in_the_data_the_topic_fills_it(world: World):
    world.answer("ui-app-37-mock")
    world.data("ui-app-37-mock", {"issue": 37})
    world.run().ok()


def test_R1_11_an_empty_project_is_filled_by_the_topic(world: World):
    world.answer("ui-app-37-mock")
    world.data("ui-app-37-mock", {"project": "", "issue": 37})
    world.run().ok()


def test_R1_12_broken_data_is_counted_by_the_topic_but_the_mock_cannot_be_checked(world: World):
    world.answer("ui-app-37-mock")
    world.data("ui-app-37-mock", "{")
    line = world.run().ng()
    assert "ui-app-37-mock" in line and "モックのページを確かめられない" in line
    assert "回答が" not in line


def test_R1_14_data_less_answer_is_counted_but_the_mock_cannot_be_checked(world: World):
    world.answer("ui-app-37-mock", mock=False)
    line = world.run().ng()
    assert "ui-app-37-mock" in line and "モックの有無を確かめられない" in line
    assert "回答が" not in line


def test_R1_15_data_of_an_uncounted_answer_is_not_checked(world: World):
    world.answer("ui-ai-video-editor-37-chat", mock=False)
    world.answer("ui-app-37-mock")
    world.run().ok()


def test_R1_13_upper_and_lower_case_differ(world: World):
    world.answer("ui-App-37-mock")
    world.run().ng()


def test_R2_1_a_folder_inside_a_worktree_uses_the_main_folder_name(world: World):
    worktree = world.tmp / "wt"
    world.git("worktree", "add", "-q", "--detach", str(worktree))
    inner = worktree / "inner"
    inner.mkdir()
    world.answer("ui-app-37-mock")
    world.run(root=inner).ok()


def test_R2_2_parallel_project_is_a_name(world: World):
    world.answer("ui-app-board-37-mock")
    world.run(env={"PARALLEL_PROJECT": "app-board"}).ok()


def test_R2_3_an_empty_parallel_project_is_the_same_as_unset(world: World):
    world.answer("ui--37-mock")
    world.run(env={"PARALLEL_PROJECT": ""}).ng()


def test_R2_4_the_wrapper_name(world: World):
    world.wrapper("app-parallel.sh", str(world.repo), "app-board")
    world.answer("ui-app-board-37-mock")
    world.run().ok()


def test_spec_name_must_be_followed_by_the_number(world: World):
    world.answer("ui-app-other-37-mock")
    world.run().ng()


def test_R2_5_a_wrapper_of_another_folder_is_not_used(world: World):
    world.wrapper("other-parallel.sh", "/elsewhere", "other")
    world.answer("ui-other-37-mock")
    world.run().ng()


def test_R2_6_the_name_in_the_board_config(world: World):
    world.config.write_text(json.dumps({"projects": {"app-x": {"path": str(world.repo)}}}), encoding="utf-8")
    world.answer("ui-app-x-37-mock")
    world.run().ok()


def test_R2_7_no_wrapper_and_no_config_do_not_stop_the_check(world: World):
    assert not (world.home / "bin").exists() and not world.config.exists()
    world.answer("ui-app-37-mock")
    world.run().ok()


def test_R2_8_a_broken_config_does_not_stop_the_check(world: World):
    world.config.write_text("{", encoding="utf-8")
    world.answer("ui-app-37-mock")
    world.run().ok()


@pytest.fixture
def comments(tmp_path: Path) -> World:
    """名前が ui- で始まるプロジェクト。"""
    return World(tmp_path, folder="ui-comments")


def test_R3_1_a_plan_questionnaire_is_not_a_ui_check(comments: World):
    comments.answer("ui-comments-8-plan")
    comments.run(issue=8).ng()


def test_R3_2_a_doubled_ui_prefix_is_a_ui_check(comments: World):
    comments.answer("ui-ui-comments-8-mock")
    comments.run(issue=8).ok()


def test_R3_3_ui_number_with_data_is_a_ui_check(comments: World):
    comments.answer("ui-8-mock")
    comments.data("ui-8-mock", {"project": "ui-comments", "issue": 8})
    comments.run(issue=8).ok()


def test_R3_4_the_depth_in_a_plan_questionnaire_is_read(comments: World):
    comments.answer("ui-comments-8-plan", depth="full")
    line = comments.run(issue=8, labels=()).ng()
    assert "「full」" in line and "ui-comments-8-plan" in line


def test_R4_1_the_depth_of_another_project_is_not_read(world: World):
    world.answer("ai-video-editor-37-chat", depth="full")
    assert "「なし」（ラベル ui:none）" in world.run(labels=("ui:none",)).ok()


def test_R4_2_our_depth_is_read(world: World):
    world.answer("app-37-plan", depth="detail")
    line = world.run(labels=("ui:none",)).ng()
    assert "「detail」" in line and "app-37-plan" in line


def test_R4_3_the_depth_of_a_longer_number_is_not_read(world: World):
    world.answer("app-370-plan", depth="full")
    assert "「なし」" in world.run(labels=("ui:none",)).ok()


def test_R4_4_data_decides_the_owner_of_the_depth(world: World):
    world.answer("plan-x", depth="detail")
    world.data("plan-x", {"project": "app", "issue": 37})
    assert "「detail」" in world.run(labels=("ui:none",)).ng()


def test_R4_5_the_newest_of_ours_is_used(world: World):
    world.answer("app-37-a", depth="full", mtime=1_000_000)
    world.answer("app-37-b", depth="none", mtime=2_000_000)
    line = world.run(labels=()).ok()
    assert "「なし」" in line and "app-37-b" in line


def test_R4_6_tr_answers_are_not_read(world: World):
    world.answer("tr-app-37-x", depth="full")
    assert "「なし」" in world.run(labels=("ui:none",)).ok()


def test_R4_7_the_deeper_of_label_and_answer_is_used(world: World):
    world.answer("app-37-plan", depth="detail")
    world.answer("ui-app-37-mock")
    assert "「full」（ラベル ui:full）" in world.run(labels=("ui:full",)).ok()


def test_R5_1_an_answer_of_unknown_owner_is_not_counted(world: World):
    world.answer("ui-37-foo", mock=False)
    world.run().ng()


def test_R5_2_the_unknown_answer_is_named_in_the_ng_line(world: World):
    world.answer("ui-37-foo", mock=False)
    assert "ui-37-foo" in world.run().ng()


def test_R5_3_an_answer_known_to_be_another_project_is_not_named(world: World):
    world.answer("ui-37-bar")
    world.data("ui-37-bar", {"project": "other", "issue": 37})
    assert "ui-37-bar" not in world.run().ng()


def test_R5_4_unknown_answers_are_not_named_when_ok(world: World):
    world.answer("ui-app-37-mock")
    world.answer("ui-37-foo", mock=False)
    assert "ui-37-foo" not in world.run().ok()


def test_R5_5_unknown_answers_of_another_number_are_not_named(world: World):
    world.answer("ui-38-foo", mock=False)
    assert "ui-38-foo" not in world.run().ng()


def test_R6_1_the_shape_of_the_ok_line(world: World):
    world.answer("ui-app-37-mock")
    res = world.run()
    assert res.line.startswith("5 UI 確認") and "OK — " in res.line and res.code == 0, res.output


def test_R6_2_the_shape_of_the_ng_line_and_exit_code(world: World):
    world.answer("ui-ai-video-editor-37-chat")
    res = world.run()
    assert res.line.startswith("5 UI 確認") and "NG — " in res.line and res.code != 0, res.output


def test_R6_3_data_is_read_next_to_the_answers_by_default(world: World):
    world.data("ui-37-mock", {"project": "app", "issue": 37}, directory=world.answers.parent / "grill-data")
    world.answer("ui-37-mock")
    world.run(data_env=None).ok()


def test_R6_4_grill_data_dir_is_used(world: World):
    elsewhere = world.tmp / "e"
    world.data("ui-37-mock", {"project": "app", "issue": 37}, directory=elsewhere)
    world.answer("ui-37-mock")
    world.run(data_env=str(elsewhere)).ok()


def test_R6_5_depth_none_needs_no_ui_check(world: World):
    assert "不要" in world.run(labels=("ui:none",)).ok()


def test_spec_helper_failure_is_ng_with_a_reason(world: World):
    world.fake("python3", "echo 'boom-reason' >&2; exit 1")
    line = world.run(labels=("ui:none",)).ng()
    assert "boom-reason" in line


def test_spec_unexpected_board_failure_is_reported_and_the_check_goes_on(world: World):
    # NUL を含むパスは realpath が ValueError を投げる(想定外の失敗の代わり)
    world.config.write_text(json.dumps({"projects": {"x": {"path": "a\u0000b"}}}), encoding="utf-8")
    world.answer("ui-app-37-mock")
    res = world.run()
    res.ok()
    assert "注意" in res.stdout and "board の名前を調べられなかった" in res.stdout


def test_spec_broken_config_is_noted_beside_the_result(world: World):
    world.config.write_text("{", encoding="utf-8")
    world.answer("ui-app-37-mock")
    res = world.run()
    res.ok()
    assert "注意" in res.stdout and "設定ファイルを読めない" in res.stdout


def test_spec_no_note_when_the_board_names_are_read(world: World):
    world.answer("ui-app-37-mock")
    assert "注意" not in world.run().stdout


@pytest.mark.parametrize("value", ["", "#37", None, True])
def test_spec_an_unusable_issue_in_the_data_is_filled_by_the_topic(world: World, value: object):
    world.answer("ui-app-37-mock")
    world.data("ui-app-37-mock", {"project": "app", "issue": value})
    world.run().ok()


def test_spec_old_issue_with_only_the_frontend_label_uses_the_same_owner_rule(world: World):
    world.answer("ui-other-37-mock")
    assert "frontend" in world.run(labels=("frontend",)).ng()
    world.answer("ui-app-37-mock")
    assert "ui-app-37-mock" in world.run(labels=("frontend",)).ok()

"""確認の枠の上の境目を、本文の中の線と取り違えない(issue 案 198d2c2a2e24)。"""
from __future__ import annotations

import permit

RULE = "─" * 60
INPUT_BOX = f"{RULE}\n❯ \n{RULE}\n  ⏵⏵ auto mode on (shift+tab to cycle)\n"


def pane(body: str) -> str:
    return f"""  作業の途中の発言
{RULE}
 Bash command

{body}

 Do you want to proceed?
 ❯ 1. Yes
   2. No

 Esc to cancel · Tab to amend
{INPUT_BOX}"""


def test_a_long_ascii_line_in_the_command_is_not_the_top_edge():
    got = permit.read(pane("   echo start\n   -----------\n   tail"))

    assert got["text"].startswith("Bash command")
    assert "echo start" in got["text"] and "-----------" in got["text"]
    assert got["cut_top"] is False


def test_a_short_unicode_rule_in_the_command_is_not_the_top_edge():
    got = permit.read(pane("   echo start\n   " + "─" * 20 + "\n   tail"))

    assert got["text"].startswith("Bash command") and "echo start" in got["text"]


def test_a_rule_with_words_is_not_the_top_edge():
    got = permit.read(pane("   echo start\n   " + "─" * 70 + " end\n   tail"))

    assert got["text"].startswith("Bash command")


def test_the_full_width_rule_above_the_dialog_is_still_the_top_edge():
    got = permit.read(pane("   git push"))

    assert got["text"].startswith("Bash command")
    assert "作業の途中の発言" not in got["text"]
    assert got["cut_top"] is False


def test_a_rounded_box_top_is_the_top_edge():
    box = "╭" + "─" * 58 + "╮"
    text = f"  前の発言\n{box}\n Bash command\n   ls\n ❯ 1. Yes\n   2. No\n Esc to cancel\n{INPUT_BOX}"

    got = permit.read(text)

    assert got["text"].startswith("Bash command") and "前の発言" not in got["text"]


def test_when_no_top_edge_is_found_the_card_says_it_may_be_cut():
    long_body = "\n".join(f"   line {i}" for i in range(80))
    got = permit.read(f"{long_body}\n ❯ 1. Yes\n   2. No\n Esc to cancel\n{INPUT_BOX}")

    assert got["cut_top"] is True
    assert permit.public(got, "abcdef012345")["truncated"] is True


def test_a_short_pane_without_any_rule_is_whole():
    got = permit.read(" Bash command\n   ls\n ❯ 1. Yes\n   2. No\n Esc to cancel\n")

    assert got["text"].startswith("Bash command")
    assert got["cut_top"] is False
    assert permit.public(got, "abcdef012345")["truncated"] is False

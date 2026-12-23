"""許可待ちの札の文の、罫線だけの行を短くする(docs/test-cases/56-permit-rule-lines.md)。"""
from __future__ import annotations

import pytest

import permit

EDGE = "─" * 60
SHORT = "───"
DOTS = "╌" * 260


def pane_of(*body: str, above: str = "  作業の途中の発言") -> str:
    """本文に body の行が入った許可の枠が出ている窓。"""
    lines = "\n".join(f" {x}" for x in body)
    return (f"{above}\n{EDGE}\n{lines}\n\n Do you want to proceed?\n ❯ 1. Yes\n   2. No\n\n Esc to cancel\n"
            f"{EDGE}\n❯ \n{EDGE}\n  ⏵⏵ auto mode on (shift+tab to cycle)\n")


def signal(pane: str, tracker: permit.Tracker | None = None) -> dict:
    return (tracker or permit.Tracker()).signal("%5", "s1", pane, 100.0, "toolu_A")


def shown(*body: str) -> list[str]:
    """札の文のうち、本文に入れた行のところ。"""
    return signal(pane_of(*body))["text"].split("\n")[:len(body)]


# ---------------------------------------------------------------- R1 罫線だけの行は ─── に置き換わる

def test_r1_1_a_long_dotted_line_becomes_a_short_one():
    pane = pane_of("Bash command", DOTS, "  rm -rf build")
    text = signal(pane)["text"]
    assert text.split("\n")[1] == SHORT
    assert "╌" not in text


@pytest.mark.parametrize("line", [*(c * 50 for c in "┄┅┈┉╌╍"), *(c * 5 for c in "─━═")])
def test_r1_2_every_kind_of_horizontal_line(line):
    assert shown("Bash command", line)[1] == SHORT


def test_a_long_solid_line_in_the_body_is_also_shortened():
    """窓の幅より短い ─ の線は、枠の境目ではなく本文(PR #58)。"""
    assert shown("Bash command", "─" * 40, "  ls") == ["Bash command", SHORT, "  ls"]


def test_r1_2_all_kinds_in_one_prompt():
    lines = [*(c * 50 for c in "┄┅┈┉╌╍"), *(c * 5 for c in "─━═")]
    assert shown(*lines) == [SHORT] * 9


def test_r1_3_kinds_may_be_mixed():
    assert shown("Bash command", "─━═╌")[1] == SHORT


def test_r1_4_blanks_between_are_allowed():
    assert shown("Bash command", "╌ ╌ ╌ ╌")[1] == SHORT


def test_r1_5_a_single_character_is_also_a_line():
    assert shown("Bash command", "─")[1] == SHORT


def test_r1_6_the_indent_is_kept():
    assert shown("Bash command", "    " + "╌" * 100)[1] == "    " + SHORT


def test_r1_7_no_trailing_blanks():
    assert shown("Bash command", "╌" * 30 + "   ")[1] == SHORT


def test_r1_8_lines_in_a_row_are_not_merged():
    body = ["╌" * 100] * 3
    assert shown(*body) == [SHORT] * 3
    plain = signal(pane_of("a", "b", "c"))["text"]
    assert len(signal(pane_of(*body))["text"].split("\n")) == len(plain.split("\n"))


# ---------------------------------------------------------------- R2 ほかの行は変わらない

@pytest.mark.parametrize("line", ["── 見出し ──", 'echo "───"', "├──┼──┤", "└──┴──┘", "---", "-" * 9, "====="])
def test_r2_1_to_5_other_lines_are_kept(line):
    assert shown("Bash command", line)[1] == line


@pytest.mark.parametrize("line", ["", "    "])
def test_r2_6_7_blank_lines_do_not_become_a_line(line):
    assert shown("Bash command", line, "  ls") == ["Bash command", "", "  ls"]


def test_r2_8_lines_around_the_rule_are_kept():
    assert shown("Bash command", DOTS, "  rm -rf build") == ["Bash command", SHORT, "  rm -rf build"]


# ---------------------------------------------------------------- R3 切るのは短くしたあと

def test_r3_1_not_cut_when_it_fits_after_shortening():
    body = ["Bash command", *[DOTS] * 10]
    assert len("\n".join(body)) > permit.MAX_TEXT
    got = signal(pane_of(*body))
    assert got["truncated"] is False
    assert not got["text"].endswith("…")
    assert got["text"].split("\n").count(SHORT) == 10


def test_r3_2_cut_when_still_too_long():
    got = signal(pane_of("Bash command", *["x" * 100] * 30))
    assert got["truncated"] is True
    assert len(got["text"]) == permit.MAX_TEXT and got["text"].endswith("…")


@pytest.mark.parametrize("extra, truncated", [(0, False), (1, True)])
def test_r3_3_exactly_the_limit_is_not_cut(extra, truncated):
    rest = len(signal(pane_of(DOTS, "x"))["text"]) - 1
    got = signal(pane_of(DOTS, "x" * (permit.MAX_TEXT - rest + extra)))
    assert len(got["text"]) == permit.MAX_TEXT
    assert got["truncated"] is truncated and got["text"].endswith("…") is truncated


# ---------------------------------------------------------------- R4 印と比べる元は、短くする前の文

PANE_260 = pane_of("Bash command", DOTS, "  rm -rf build")
PANE_200 = pane_of("Bash command", "╌" * 200, "  rm -rf build")


def test_r4_1_the_same_window_keeps_its_id():
    t = permit.Tracker()
    assert signal(PANE_260, t)["permit_id"] == signal(PANE_260, t)["permit_id"]


def test_r4_2_only_the_length_differs_but_it_is_another_prompt():
    t = permit.Tracker()
    signal(PANE_260, t)
    assert t.current("%5", "s1", PANE_200, "toolu_A") is None


def test_r4_3_4_ids_differ_while_the_text_is_the_same():
    a, b = signal(PANE_260), signal(PANE_200)
    assert a["permit_id"] != b["permit_id"]
    assert a["text"] == b["text"]


def test_r4_5_the_same_window_passes_the_check_before_typing():
    t = permit.Tracker()
    first = signal(PANE_260, t)
    assert t.current("%5", "s1", PANE_260, "toolu_A")[0] == first["permit_id"]


# ---------------------------------------------------------------- R5 ほかの決め方は変わらない

def test_r5_1_choices_are_the_same():
    plain = pane_of("Bash command", "  rm -rf build")
    got, base = permit.read(PANE_260), permit.read(plain)
    assert got["options"] == ["Yes", "No"]
    assert all(got[k] == base[k] for k in ("kind", "options", "persist", "enter"))


def test_r5_2_the_block_starts_at_the_same_line():
    plain = pane_of("Bash command", "  rm -rf build")
    assert signal(PANE_260)["text"].split("\n")[0] == signal(plain)["text"].split("\n")[0] == "Bash command"
    assert "作業の途中の発言" not in signal(PANE_260)["text"]

"""ui-check/scripts/check-mock.py: モックのページを作らずに質問票を出せないようにする検査(#41)。

例の ID は docs/test-cases/41-ui-check-mock.md の R1〜R5。CLI だけを叩く。
HOME と DIAGRAMS_DIR は一時フォルダに閉じ、実際の ~/.agent は読ませない。
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

CHECK_MOCK = Path(__file__).resolve().parents[2] / "ui-check" / "scripts" / "check-mock.py"
M = '<a href="/dev/mock/x#a">モック</a>'


def question(qid: str = "Q1", body: str = M, **extra: object) -> dict:
    return {"id": qid, "title": "見た目", "body": body, **extra}


def rnd(*questions: dict, status: str = "answered") -> dict:
    return {"status": status, "questions": list(questions)}


def sheet(*rounds: dict, **extra: object) -> dict:
    return {"kind": "ui-check", "rounds": list(rounds), **extra}


class Run:
    def __init__(self, res: subprocess.CompletedProcess) -> None:
        self.code, self.out, self.err = res.returncode, res.stdout, res.stderr
        self.lines = [ln for ln in res.stdout.splitlines() if ln.strip()]

    def rows(self, qid: str) -> list[str]:
        return [ln for ln in self.lines[:-1] if f" {qid}" in ln or ln.endswith(qid)]


@pytest.fixture
def diagrams(tmp_path: Path) -> Path:
    path = tmp_path / "diagrams"
    path.mkdir()
    return path


@pytest.fixture
def check(tmp_path: Path, diagrams: Path):
    def run(doc: object, diagrams_dir: Path | None = None) -> Run:
        path = tmp_path / "sheet.json"
        path.write_text(doc if isinstance(doc, str) else json.dumps(doc), encoding="utf-8")
        return run_args([str(path)], tmp_path, diagrams_dir or diagrams)
    return run


def run_args(args: list[str], tmp_path: Path, diagrams: Path) -> Run:
    env = {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path / "home"), "DIAGRAMS_DIR": str(diagrams), "LANG": "C.UTF-8"}
    res = subprocess.run(["python3", str(CHECK_MOCK), *args], capture_output=True, text=True, env=env,
                         cwd=tmp_path, timeout=20)
    return Run(res)


def test_R1_1_a_sheet_with_mock_links_passes(check):
    res = check(sheet(rnd(question())))
    assert res.code == 0 and res.lines[-1].startswith("OK"), res.out + res.err


def test_R1_2_a_different_kind_is_ng(check):
    assert check(sheet(rnd(question())) | {"kind": "plan"}).code == 1


def test_R1_3_no_kind_is_ng(check):
    doc = sheet(rnd(question()))
    del doc["kind"]
    assert check(doc).code == 1


def test_R1_4_no_rounds_is_ng(check):
    assert check({"kind": "ui-check", "rounds": []}).code == 1


def test_R1_5_only_info_rounds_is_ng(check):
    assert check(sheet(rnd(question(), status="info"))).code == 1


def test_R1_6_only_rounds_without_questions_is_ng(check):
    assert check(sheet(rnd())).code == 1


def test_R1_7_an_open_round_counts(check):
    assert check(sheet(rnd(question(), status="open"))).code == 0


def test_R1_8_rounds_without_questions_and_info_are_skipped(check):
    doc = sheet(rnd(), rnd(question(body="まとめ"), status="info"), rnd(question("Q2")))
    assert check(doc).code == 0


def test_R1_9_a_json_that_is_not_an_object_is_ng(check):
    assert check("[]").code == 1


def test_R2_1_a_question_without_a_link_is_ng(check):
    res = check(sheet(rnd(question("Q1"), question("Q2", body="画像だけ"))))
    assert res.code == 1
    assert len(res.rows("Q2")) == 1 and res.rows("Q1") == [], res.out


def test_R2_2_a_link_in_an_option_label_counts(check):
    q = question(body="どれ", options=[{"id": "a", "label": M}])
    assert check(sheet(rnd(q))).code == 0


def test_R2_3_a_link_in_why_counts(check):
    assert check(sheet(rnd(question(body="どれ", why=M)))).code == 0


def test_R2_4_a_link_in_answer_note_counts(check):
    assert check(sheet(rnd(question(body="どれ", answer_note=M)))).code == 0


def test_R2_5_a_link_in_title_counts(check):
    q = {"id": "Q1", "title": M, "body": "どれ"}
    assert check(sheet(rnd(q))).code == 0


def test_R2_6_a_url_without_href_is_not_counted(check):
    assert check(sheet(rnd(question(body="/dev/mock/x#a を見て")))).code == 1


def test_R2_7_an_img_src_is_not_counted(check):
    assert check(sheet(rnd(question(body='<img src="/dev/mock/x#a">')))).code == 1


def test_R2_8_a_question_about_the_whole_is_not_an_exception(check):
    q = {"id": "Q1", "title": "全体の決めごと", "body": "どちらで進めるか"}
    assert check(sheet(rnd(q))).code == 1


def test_R2_9_questions_of_a_later_round_are_checked(check):
    res = check(sheet(rnd(question()), rnd(question(body="なし"))))
    assert res.code == 1
    assert any("ラウンド 2" in ln and "Q1" in ln for ln in res.lines), res.out


def link(href: str) -> str:
    return f'<a href="{href}">モック</a>'


def standalone(diagrams: Path, name: str = "ui-37", page: str = "index.html") -> None:
    (diagrams / "assets" / name).mkdir(parents=True)
    (diagrams / "assets" / name / page).write_text("<html></html>", encoding="utf-8")


def with_body(body: str) -> dict:
    return sheet(rnd(question(body=body)))


def test_R3_1_a_temporary_route(check):
    assert check(with_body(link("/dev/mock/x#a"))).code == 0


def test_R3_2_single_quotes_are_accepted(check):
    assert check(with_body("<a href='/dev/mock/x#a'>モック</a>")).code == 0


def test_R3_3_a_dev_server_url_with_a_query(check):
    assert check(with_body(link("http://localhost:5173/dev/mock/x?v=5#a"))).code == 0


def test_R3_4_a_trailing_slash(check):
    assert check(with_body(link("/dev/mock/x/#a"))).code == 0


def test_R3_5_an_empty_name(check):
    assert check(with_body(link("/dev/mock/#a"))).code == 1


def test_R3_6_no_hash(check):
    assert check(with_body(link("/dev/mock/x"))).code == 1


def test_R3_7_an_empty_hash(check):
    assert check(with_body(link("/dev/mock/x#"))).code == 1


def test_R3_8_another_path(check):
    assert check(with_body(link("/other/x#a"))).code == 1


def test_R3_9_a_relative_standalone_html(check, diagrams):
    standalone(diagrams)
    assert check(with_body(link("assets/ui-37/index.html#a"))).code == 0


def test_R3_10_a_standalone_html_url(check, diagrams):
    standalone(diagrams)
    assert check(with_body(link("http://localhost:8787/assets/ui-37/index.html#a"))).code == 0


def test_R3_11_a_missing_standalone_html_is_not_counted_and_the_path_is_shown(check):
    res = check(with_body(link("assets/ui-99/index.html#a")))
    assert res.code == 1 and any("assets/ui-99/index.html" in ln for ln in res.lines[:-1]), res.out


def test_R3_12_percent_encoding_is_decoded(check, diagrams):
    standalone(diagrams, name="ui-画")
    assert check(with_body(link("assets/ui-%E7%94%BB/index.html#a"))).code == 0


def test_R3_13_a_standalone_html_needs_a_hash_too(check, diagrams):
    standalone(diagrams)
    assert check(with_body(link("assets/ui-37/index.html"))).code == 1


def test_R3_14_a_page_that_is_not_index_html_is_not_counted(check, diagrams):
    standalone(diagrams, page="page.html")
    assert check(with_body(link("assets/ui-37/page.html#a"))).code == 1


def test_R3_15_diagrams_dir_decides_where_to_look(check, diagrams, tmp_path):
    standalone(diagrams)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    assert check(with_body(link("assets/ui-37/index.html#a")), elsewhere).code == 1


def table(title: str = "対応表") -> dict:
    return {"id": "Q1", "title": title, "body": "表"}


def test_R4_1_a_round_of_only_a_table_is_excluded(check):
    assert check(sheet(rnd(question()), rnd(table()))).code == 0


def test_R4_2_a_title_that_contains_the_word_is_enough(check):
    assert check(sheet(rnd(question()), rnd(table("要件との対応表")))).code == 0


def test_R4_3_a_round_of_two_questions_is_not_excluded(check):
    res = check(sheet(rnd(table(), question("Q2"))))
    assert res.code == 1 and res.rows("Q1"), res.out


def test_R4_4_the_word_only_in_the_body_is_not_excluded(check):
    assert check(sheet(rnd(question(body="対応表")))).code == 1


def test_R5_1_the_shape_of_an_ng_line(check):
    res = check(sheet(rnd(question("Q1"), question("Q2", body="なし"))))
    rows = res.rows("Q2")
    assert len(rows) == 1 and "ラウンド 1" in rows[0] and len(rows[0].split("Q2")[1].strip(" :：")) > 0, res.out
    assert res.lines[-1] == "NG"


def test_R5_2_two_ng_questions_make_two_lines(check):
    res = check(sheet(rnd(question(body="なし"), question("Q2", body="なし"))))
    assert len(res.rows("Q1")) == 1 and len(res.rows("Q2")) == 1, res.out


def test_R5_3_no_argument_is_exit_2(tmp_path, diagrams):
    res = run_args([], tmp_path, diagrams)
    assert res.code == 2 and res.err.strip(), res.out


def test_R5_4_a_missing_file_is_exit_2(tmp_path, diagrams):
    res = run_args([str(tmp_path / "none.json")], tmp_path, diagrams)
    assert res.code == 2 and res.err.strip(), res.out


def test_R5_5_a_broken_json_is_exit_2(check):
    res = check("{")
    assert res.code == 2 and res.err.strip(), res.out


@pytest.mark.parametrize("doc", [
    {"kind": "ui-check", "rounds": "x"},
    {"kind": "ui-check", "rounds": {"a": 1}},
    {"kind": "ui-check", "rounds": [None, 5, "x"]},
    {"kind": "ui-check", "rounds": [{"status": "answered", "questions": {"id": "Q1"}}]},
    {"kind": "ui-check", "rounds": [{"status": "answered", "questions": ["x", 5, None]}]},
    {"kind": ["ui-check"], "rounds": []},
    "null",
])
def test_spec_unexpected_types_are_ng_without_a_traceback(check, doc):
    res = check(doc)
    assert res.code == 1 and "Traceback" not in res.err and res.lines[-1] == "NG", res.out + res.err


@pytest.mark.parametrize("href", ["http://[x/dev/mock/a#b", "assets/ui-%00/index.html#a"])
def test_spec_a_malformed_link_is_not_counted_and_the_reason_is_shown(check, href):
    res = check(with_body(link(href)))
    assert res.code == 1 and res.rows("Q1") and "Traceback" not in res.err, res.out + res.err


def test_spec_a_malformed_link_does_not_hide_a_good_one(check):
    assert check(with_body(link("http://[x#b") + M)).code == 0


def test_spec_too_deep_json_is_exit_2_with_a_reason(check):
    res = check('{"kind": "ui-check", "rounds": ' + "[" * 100000 + "]" * 100000 + "}")
    assert res.code == 2 and res.err.strip() and "Traceback" not in res.err, res.err[-300:]


def test_spec_an_unprintable_id_does_not_crash(check):
    res = check(sheet(rnd(question("\ud800", body="なし"))))
    assert res.code == 1 and res.lines[-1] == "NG" and "Traceback" not in res.err, res.err


def test_spec_a_link_split_over_two_fields_is_not_counted(check):
    q = {"id": "Q1", "title": '<a href="/dev/mock/x#a', "body": '">モック</a>'}
    assert check(sheet(rnd(q))).code == 1


def test_spec_a_standalone_html_behind_a_symlink_exists(check, diagrams, tmp_path):
    real = tmp_path / "real"
    real.mkdir()
    (real / "index.html").write_text("x", encoding="utf-8")
    (diagrams / "assets").mkdir()
    (diagrams / "assets" / "ui-37").symlink_to(real)
    assert check(with_body(link("assets/ui-37/index.html#a"))).code == 0

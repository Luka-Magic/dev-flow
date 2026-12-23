"""#53 R1・R2: inbox.settings(設定ファイル → {"url", "minutes"} か None)。"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import inbox

LOCAL = "http://127.0.0.1:8796"


def write(root: Path, doc: object) -> None:
    """settings/pa.json を書く(文字列はそのまま中身にする)。"""
    path = root / "settings" / "pa.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(doc if isinstance(doc, str) else json.dumps(doc), encoding="utf-8")


def test_r1_1_a_local_url_works(board_root: Path):
    write(board_root, {"taskboard_url": LOCAL})

    assert inbox.settings(board_root, "pa") == {"url": LOCAL, "minutes": 60}


def test_r1_2_localhost_is_accepted(board_root: Path):
    write(board_root, {"taskboard_url": "http://localhost:8796"})

    assert inbox.settings(board_root, "pa")["url"] == "http://localhost:8796"


def test_r1_3_a_trailing_slash_is_accepted(board_root: Path):
    write(board_root, {"taskboard_url": LOCAL + "/"})

    assert inbox.settings(board_root, "pa") is not None


def test_r1_4_no_key_no_notice(board_root: Path):
    write(board_root, {"max_children_dev": 5})

    assert inbox.settings(board_root, "pa") is None


def test_r1_5_no_file(board_root: Path):
    assert inbox.settings(board_root, "pa") is None


def test_r1_6_https_is_not_used(board_root: Path):
    write(board_root, {"taskboard_url": "https://127.0.0.1:8796"})

    assert inbox.settings(board_root, "pa") is None


def test_r1_7_an_outside_host_is_not_used(board_root: Path):
    write(board_root, {"taskboard_url": "http://example.com:8796"})

    assert inbox.settings(board_root, "pa") is None


@pytest.mark.parametrize("url", [
    pytest.param("http://127.0.0.1.example.com:8796", id="R1-8-suffix"),
    pytest.param("http://127.0.0.1@example.com/", id="R1-8-userinfo"),
])
def test_r1_8_a_disguised_host_is_not_used(board_root: Path, url: str):
    write(board_root, {"taskboard_url": url})

    assert inbox.settings(board_root, "pa") is None


def test_a_url_with_a_password_is_not_used(board_root: Path):  # 知らせの文と記録に残さない
    write(board_root, {"taskboard_url": "http://user:pass@127.0.0.1:8796"})

    assert inbox.settings(board_root, "pa") is None


def test_r1_9_a_non_string_value(board_root: Path):
    write(board_root, {"taskboard_url": 8796})

    assert inbox.settings(board_root, "pa") is None


def test_r1_10_broken_json(board_root: Path):
    write(board_root, "{")

    assert inbox.settings(board_root, "pa") is None


def minutes_of(root: Path, value: object) -> object:
    write(root, {"taskboard_url": LOCAL, "inbox_check_minutes": value})
    return inbox.settings(root, "pa")["minutes"]


def test_r2_1_the_value_is_used(board_root: Path):
    assert minutes_of(board_root, 30) == 30


def test_r2_2_sixty_when_omitted(board_root: Path):
    write(board_root, {"taskboard_url": LOCAL})

    assert inbox.settings(board_root, "pa")["minutes"] == 60


def test_r2_4_a_negative_number_is_sixty(board_root: Path):
    assert minutes_of(board_root, -5) == 60


def test_r2_5_a_string_is_sixty(board_root: Path):
    assert minutes_of(board_root, "30") == 60


def test_r2_6_a_boolean_is_sixty(board_root: Path):
    minutes = minutes_of(board_root, True)

    assert minutes == 60 and minutes is not True


def test_r2_7_read_every_time(board_root: Path):
    assert minutes_of(board_root, 30) == 30
    assert minutes_of(board_root, 10) == 10

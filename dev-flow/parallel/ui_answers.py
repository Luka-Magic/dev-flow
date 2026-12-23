#!/usr/bin/env python3
"""check-pr.sh の「5 UI 確認」のために、回答の持ち主(プロジェクトと番号)を見分ける。

  ui_answers.py <answers> <grill-data> <リポジトリ> <issue番号>

出力はタブ区切りの行: depth <ファイル名> <値> / ui <ファイル名> / unknown <ファイル名>(持ち主不明)
/ warning <board の名前を引けなかった理由>
"""
from __future__ import annotations

import glob
import json
import os
import re
import subprocess
import sys
from pathlib import Path

# このファイルは <本体>/dev-flow/parallel/ にある。resolve でリンクを辿ってから board を探す
BOARD = Path(__file__).resolve().parents[2] / "board"


def repo_dir(root: str) -> Path:
    """本体のフォルダ。worktree やその中を渡されても同じになるように、git の共通ディレクトリから取る。"""
    out = subprocess.run(["git", "-C", root, "rev-parse", "--git-common-dir"],
                         capture_output=True, text=True, check=True).stdout.strip()
    return (Path(root) / out).resolve().parent


def topic_of(path: str) -> str:
    return os.path.basename(path).rsplit("-round-", 1)[0]


def read_object(path: Path) -> dict:
    """JSON のオブジェクト。無い・壊れている・オブジェクトでないものは空(題材名で補えるように)。"""
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return doc if isinstance(doc, dict) else {}


def board_names(repo: Path) -> tuple[set[str], str]:
    """board がこのフォルダに付けている名前(並列運用のラッパーと board の設定から)と、設定を読めなかった理由。"""
    sys.path.insert(0, str(BOARD))
    import config

    settings = config.load_config()
    found = config.discover_projects(settings)
    target = os.path.realpath(repo)
    # path が空だと realpath がいまのフォルダになるので、先に除く
    names = {name for name, conf in found.items()
             if conf.get("path") and os.path.realpath(os.path.expanduser(str(conf["path"]))) == target}
    return names, str(settings.get("error") or "")


def project_names(repo: Path) -> tuple[list[str], str]:
    """このプロジェクトを指す名前と、board の名前を引けなかった理由(引けたら空)。

    片方が他方の先頭になる名前があるので、長いものから並べる。
    """
    env = os.environ.get("PARALLEL_PROJECT")
    try:
        from_board, warning = board_names(repo)
    except Exception as exc:  # board の側が壊れていても、残りの名前で点検を続ける
        from_board, warning = set(), f"{type(exc).__name__}: {exc}"
    names = {repo.name} | ({env} if env else set()) | from_board
    return sorted(names, key=len, reverse=True), " ".join(warning.split())


def has_name_and_number(text: str, name: str) -> bool:
    return re.match(re.escape(name) + r"-[0-9]+(-|$)", text) is not None


def is_ui_check(topic: str, names: list[str]) -> bool:
    """UI 確認の回答か。ui- で始まるプロジェクトの「<名前>-<番号>-…」は計画の質問票。"""
    plan = any(n.startswith("ui-") and has_name_and_number(topic, n) for n in names)
    return topic.startswith("ui-") and not plan


def issue_number(value: object) -> str | None:
    """データの issue の欄。数か数字だけの文字列でなければ、欄が無いのと同じ(題材名で補う)。"""
    text = "" if isinstance(value, bool) else str(value)
    return text if re.fullmatch(r"[0-9]+", text) else None


def owner(topic: str, data_dir: str, names: list[str]) -> tuple[str | None, str | None]:
    """(プロジェクト, 番号)。別々に決め、データの欄が無いものだけを題材名で補う。分からなければ None。"""
    data = read_object(Path(data_dir) / f"{topic}.json")
    rest = topic.removeprefix("ui-") if is_ui_check(topic, names) else topic
    named = next((n for n in names if rest.startswith(n + "-")), None)
    # 題材名で持ち主と言えるのは「<名前>-<番号>」の形だけ(app が app-board-37 を拾わないように)
    of_us = named is not None and has_name_and_number(rest, named)
    project = data.get("project") or (named if of_us else None)
    number = issue_number(data.get("issue"))
    if number is None:
        tail = rest.removeprefix(f"{named}-") if named is not None else rest
        number = next((part for part in tail.split("-") if re.fullmatch(r"[0-9]+", part)), None)
    return project, number


def is_ours(topic: str, data_dir: str, names: list[str], issue: str) -> bool:
    project, number = owner(topic, data_dir, names)
    return project in names and number == issue


def depth_value(path: str) -> str | None:
    answers = read_object(Path(path)).get("answers")
    value = answers.get("depth-ui") if isinstance(answers, dict) else None
    if not isinstance(value, list) or not value:
        return None
    return str(value[0])


def depth_answer(answers_dir: str, data_dir: str, names: list[str], issue: str) -> tuple[str, str] | None:
    """このプロジェクトとこの番号で depth-ui に答えた、最新の回答の (ファイル名, 値)。"""
    found: list[tuple[float, str, str]] = []
    for path in glob.glob(os.path.join(answers_dir, "*-round-*.json")):
        topic = topic_of(path)
        if topic.startswith("tr-") or is_ui_check(topic, names) or not is_ours(topic, data_dir, names, issue):
            continue
        value = depth_value(path)
        if value is not None:
            found.append((os.path.getmtime(path), os.path.basename(path), value))
    return max(found, key=lambda item: item[0])[1:] if found else None


def ui_answers(answers_dir: str, data_dir: str, names: list[str], issue: str) -> list[tuple[str, str]]:
    """番号が合う UI 確認の回答の (種類, ファイル名)。ui はこのプロジェクトのもの、unknown は持ち主不明。"""
    found: list[tuple[str, str]] = []
    for path in sorted(glob.glob(os.path.join(answers_dir, "ui-*-round-*.json"))):
        topic = topic_of(path)
        if not is_ui_check(topic, names):
            continue
        project, number = owner(topic, data_dir, names)
        if number == issue and (project is None or project in names):
            found.append(("unknown" if project is None else "ui", os.path.basename(path)))
    return found


def main(argv: list[str]) -> None:
    answers_dir, data_dir, root, issue = argv
    names, warning = project_names(repo_dir(root))
    if warning:
        print("warning", warning, sep="\t")
    depth = depth_answer(answers_dir, data_dir, names, issue)
    if depth:
        print("depth", *depth, sep="\t")
    for found in ui_answers(answers_dir, data_dir, names, issue):
        print(*found, sep="\t")


if __name__ == "__main__":
    main(sys.argv[1:])

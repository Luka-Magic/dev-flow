#!/usr/bin/env python3
"""ui-check の質問票に、モックのページへのリンクがあるかを検査する。

  check-mock.py <質問票の JSON のパス>

NG の問いごとに 1 行、最後に全体の OK / NG を 1 行出す。
終了コード: 0 = OK、1 = NG、2 = 引数・ファイル・JSON の不備。
"""
from __future__ import annotations

import json
import os
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

MOCK_ROUTE = re.compile(r"/dev/mock/[^/]+/?")
STANDALONE = re.compile(r"(?:^|/)(assets/ui-[^/]+/index\.html)$")


class UsageError(Exception):
    """検査に入れない不備(終了コード 2)。"""


def load(argv: list[str]) -> object:
    if len(argv) != 2:
        raise UsageError("使い方: check-mock.py <質問票の JSON のパス>")
    try:
        return json.loads(Path(argv[1]).read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError) as exc:
        raise UsageError(f"質問票を読めない: {argv[1]}: {exc}") from exc


def active_rounds(doc: dict) -> list[tuple[int, list[dict]]]:
    """問いのあるラウンド(番号は 1 始まり)。info と問いの無いものは除く。"""
    rounds = doc.get("rounds")
    if not isinstance(rounds, list):
        return []
    found = []
    for number, rnd in enumerate(rounds, start=1):
        if not isinstance(rnd, dict) or rnd.get("status") == "info":
            continue
        questions = rnd.get("questions")
        if isinstance(questions, list) and questions:
            found.append((number, questions))
    return found


class HrefCollector(HTMLParser):
    """a タグの href だけを集める(img の src や地の文の URL は数えない)。"""

    def __init__(self) -> None:
        super().__init__()
        self.hrefs: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "a":
            self.hrefs.extend(value for name, value in attrs if name == "href" and value)


def strings_of(value: object) -> list[str]:
    """問いの中の文字列を、入れ子の中まで全部集める。"""
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for v in value.values() for s in strings_of(v)]
    if isinstance(value, list):
        return [s for v in value for s in strings_of(v)]
    return []


def hrefs_of(question: object) -> list[str]:
    """欄ごとに読む(欄をまたいで 1 つのタグにつながらないように)。"""
    found = []
    for text in strings_of(question):
        parser = HrefCollector()
        parser.feed(text)
        parser.close()
        found.extend(parser.hrefs)
    return found


def split_link(href: str) -> tuple[str, str]:
    """(パス, ハッシュ)。URL として読めないものは空にして、リンクとして数えない。"""
    try:
        parts = urlsplit(href)
    except ValueError:
        return "", ""
    return parts.path, parts.fragment


def standalone_path(href: str) -> str | None:
    """単体 HTML へのハッシュ付きリンクなら、assets/ui-…/index.html の部分。"""
    path, fragment = split_link(href)
    match = STANDALONE.search(unquote(path))
    return match.group(1) if match and fragment else None


def is_temp_route(href: str) -> bool:
    path, fragment = split_link(href)
    return bool(fragment) and MOCK_ROUTE.fullmatch(path) is not None


def question_problem(question: object, root: Path) -> str | None:
    missing = []
    for href in hrefs_of(question):
        relative = standalone_path(href)
        if is_temp_route(href) or (relative and os.path.isfile(root / relative)):
            return None
        if relative:
            missing.append(str(root / relative))
    if missing:
        return "単体 HTML が実在しない: " + ", ".join(missing)
    return "モックのページへのハッシュ付きリンクが無い"


def is_table_round(questions: list) -> bool:
    """問いが 1 問だけで、その title が「対応表」を含むラウンド(リンクを求めない)。"""
    if len(questions) != 1 or not isinstance(questions[0], dict):
        return False
    title = questions[0].get("title")
    return isinstance(title, str) and "対応表" in title


def round_problems(number: int, questions: list, root: Path) -> list[str]:
    if is_table_round(questions):
        return []
    found = []
    for index, question in enumerate(questions, start=1):
        reason = question_problem(question, root)
        if reason:
            qid = question.get("id") if isinstance(question, dict) else None
            found.append(f"ラウンド {number} {qid or f'問い{index}'}: {reason}")
    return found


def check(doc: object, root: Path) -> list[str]:
    if not isinstance(doc, dict):
        return ["質問票がオブジェクトではない"]
    if doc.get("kind") != "ui-check":
        return ["kind が ui-check ではない"]
    rounds = active_rounds(doc)
    if not rounds:
        return ["問いのあるラウンドが無い"]
    return [line for number, questions in rounds for line in round_problems(number, questions, root)]


def diagrams_dir() -> Path:
    return Path(os.environ.get("DIAGRAMS_DIR") or "~/.agent/diagrams").expanduser()


def main(argv: list[str]) -> int:
    # 質問票の文字をそのまま出すので、表示できない文字で落ちないようにする
    sys.stdout.reconfigure(errors="replace")
    try:
        problems = check(load(argv), diagrams_dir())
    except UsageError as exc:
        print(exc, file=sys.stderr)
        return 2
    except RecursionError:
        print("質問票の入れ子が深すぎて読めない", file=sys.stderr)
        return 2
    for line in problems:
        print(line)
    print("NG" if problems else "OK")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

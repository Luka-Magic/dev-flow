"""GitHub の一覧の覚え書きを先に作るコマンド: python3 board/remember_gh.py

直した版の board を初めて動かす前に 1 回使う。置き場所と設定は board と同じ環境変数で決まる。動いている board には触らない。
"""
from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path

import collect
import config
import gh_memory
import records


def _read(conf: dict, fetch: Callable[[dict], dict]) -> dict:
    """一覧を読む。失敗は例外でも {"error": ...} にする。"""
    try:
        return fetch(conf)
    except Exception as exc:  # 1 つ読めなくても残りを続ける
        return {"error": type(exc).__name__}


def main(root: Path, projects: dict[str, dict], fetch: Callable[[dict], dict]) -> int:
    """GitHub を使うプロジェクトすべての覚え書きを書き、終了コードを返す。"""
    code = 0
    for name, conf in projects.items():
        if not gh_memory.uses_github(conf):
            continue
        lists = _read(conf, fetch)
        if "error" in lists:
            print(f"{name}: 読めない: {lists['error']}")
            code = 1
            continue
        if not gh_memory.save(root, name, conf, lists):
            print(f"{name}: 書けない")
            code = 1
            continue
        print(f"{name}: issue {len(lists['issues'])} 件、PR {len(lists['prs'])} 件")
    return code


def run() -> int:
    """board と同じ設定で動かす。設定ファイルを読めなければ、見つかった分を書いたうえで 1。"""
    conf = config.load_config()
    code = main(records.resolve_root(), config.discover_projects(conf), collect.gh_lists)
    if conf.get("error"):
        print(f"board: {conf['error']}", file=sys.stderr)
        return 1
    return code


if __name__ == "__main__":
    sys.exit(run())

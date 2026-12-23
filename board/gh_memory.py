"""GitHub の一覧の覚え書き(最後に読めた issue と PR)。

起動し直した直後や GitHub を読めないあいだも、終わった行を完了のまま返すために使う。
置き場所: <記録の root>/gh/<プロジェクト>.json  {"source": <repo。無ければ path>, "issues": [...], "prs": [...]}
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

import records

DIR = "gh"


def _path(root: Path, name: str) -> Path:
    """覚え書きのファイル。ファイル名に使えない名前は ValueError。"""
    return root / DIR / f"{records.check_key(name, 'プロジェクト名')}.json"


def _read(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def load(root: Path, name: str, conf: dict) -> dict | None:
    """覚えている一覧 {"issues", "prs"}。無ければ None。"""
    try:
        doc = _read(_path(root, name))
    except FileNotFoundError:
        return None
    except Exception as e:  # noqa: BLE001  覚え書きのために board を止めない(深すぎる JSON なども)
        print(f"board: GitHub の覚え書きを読めない({name}): {e!r}", file=sys.stderr)
        return None
    if not isinstance(doc, dict) or doc.get("source") != source_of(conf):
        return None
    lists = {key: doc.get(key) for key in ("issues", "prs")}
    if not all(isinstance(v, list) and all(isinstance(x, dict) for x in v) for v in lists.values()):
        return None
    return lists


def uses_github(conf: dict) -> bool:
    """GitHub の一覧を読むプロジェクトか。"""
    return conf.get("github") is not False and bool(conf.get("repo") or conf.get("path"))


def source_of(conf: dict) -> str:
    """一覧の出どころ(repo の設定。無ければ path)。"""
    return conf.get("repo") or conf.get("path")


def save(root: Path, name: str, conf: dict, lists: dict) -> bool:
    """読めた一覧を書く。中身が前と同じなら書かない。覚え書きがその中身にならなければ False(例外は出さない)。"""
    try:
        path = _path(root, name)
        doc = {"source": source_of(conf), "issues": lists["issues"], "prs": lists["prs"]}
        if not _same(path, doc):
            path.parent.mkdir(parents=True, exist_ok=True)
            os.chmod(path.parent, 0o700)  # umask に依らない
            _replace(path, json.dumps(doc, ensure_ascii=False))
    except Exception as e:  # noqa: BLE001  覚え書きのために board を止めない
        print(f"board: GitHub の覚え書きを書けない({name}): {e!r}", file=sys.stderr)
        return False
    return True


def _same(path: Path, doc: dict) -> bool:
    try:
        return _read(path) == doc
    except Exception:  # noqa: BLE001  深すぎる JSON なども
        return False  # 無い・壊れているときは書き直す


def _replace(path: Path, text: str) -> None:
    """600 の一時ファイル(名前は毎回別)に書いてから置き換える。失敗したら一時ファイルは残さない。"""
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.stem}.", suffix=".tmp")  # 作るときから 600
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            os.fchmod(f.fileno(), 0o600)  # umask が持ち主の権限を削っていても 600
            f.write(text)
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)  # 置き換えたあとは無いので何もしない

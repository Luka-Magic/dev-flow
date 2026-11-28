"""同時に動かす子の数(プロジェクトごと)。board が書き、dev-flow の parallel.sh が読む。

置き場所: <BOARD_ROOT>/settings/<プロジェクト>.json の "max_children"(整数)。
ファイルに数があれば、parallel.sh は PARALLEL_MAX より優先する(無ければ今までどおり)。
"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

import records

LIMIT = 6  # 画面で選べる上限の既定(設定の slots_limit で変えられる)
FIELD = "max_children"


def settings_path(root: Path, project: str) -> Path:
    return root / "settings" / f"{records.check_key(project, 'プロジェクト名')}.json"


def _load(path: Path) -> dict:
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return doc if isinstance(doc, dict) else {}


def read(root: Path, project: str) -> int | None:
    value = _load(settings_path(root, project)).get(FIELD)
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def check(value: object, limit: int = LIMIT) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= limit:
        raise ValueError(f"同時に動かす子の数は 0〜{limit} の整数")
    return value


def write(root: Path, project: str, value: int) -> None:
    """ほかの設定は残して数だけ書き換える。途中で読まれても壊れないように、別名で書いてから置き換える。"""
    path = settings_path(root, project)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    doc = {**_load(path), FIELD: value}
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.stem}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise

"""同時に動かす子の数(プロジェクトごと)。board が書き、dev-flow の parallel.sh が読む。

置き場所: <BOARD_ROOT>/settings/<プロジェクト>.json の "max_children"(整数)。
ファイルに数があれば、parallel.sh は PARALLEL_MAX より優先する(無ければ今までどおり)。
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Callable

import records

LIMIT = 6  # 画面で選べる上限の既定(設定の slots_limit で変えられる)
DEFAULT = 3  # 数が決まっておらず、ラッパーからも読めないときに効く数(parallel.sh の PARALLEL_MAX の既定と同じ)
FIELD = "max_children"
WRAPPER_TIMEOUT = 5.0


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
    """ほかの設定は残して数だけ書き換える。"""
    write_field(root, project, FIELD, value)


def read_field(root: Path, project: str, field: str) -> object:
    return _load(settings_path(root, project)).get(field)


def write_field(root: Path, project: str, field: str, value: object) -> None:
    """設定ファイルの 1 項目だけ書き換える。途中で読まれても壊れないように、別名で書いてから置き換える。"""
    path = settings_path(root, project)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    doc = {**_load(path), field: value}
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.stem}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


class WrapperDefaults:
    """数が決まっていないときにラッパーで効く数(`<ラッパー> --max` の先頭の整数)。
    --max は読むだけで何も起動しない。結果はラッパーのファイル(パスと更新時刻)ごとに覚え、毎回は呼ばない。"""

    def __init__(self, root: Path, run: Callable[..., subprocess.CompletedProcess] = subprocess.run):
        self.root, self.run = root, run
        self.cache: dict[tuple[str, float], int | None] = {}

    def get(self, wrapper: str) -> int | None:
        try:
            key = (wrapper, os.stat(wrapper).st_mtime)
        except OSError:
            return None
        if key not in self.cache:
            self.cache[key] = self._ask(wrapper)
        return self.cache[key]

    def _ask(self, wrapper: str) -> int | None:
        try:
            res = self.run([wrapper, "--max"], capture_output=True, text=True, timeout=WRAPPER_TIMEOUT,
                           env={**os.environ, "BOARD_ROOT": str(self.root)}, stdin=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError):
            return None
        m = re.match(r"\s*(\d+)", res.stdout or "") if res.returncode == 0 else None
        return int(m.group(1)) if m else None

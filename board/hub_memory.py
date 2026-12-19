"""hub のセッションを覚えておく(ID と作業フォルダ、プロジェクトごとに新しい順で KEEP 件)。

hub を起動し直すと(--new)セッション ID が変わり、hub が見つからないあいだは動いているセッションが無い。
それでも前のセッションの返事を会話に出せるよう、動いていた hub を覚え、その会話記録を読む。
置き場所: <記録の root>/hub_sessions.json  {"<プロジェクト>": [{"sid": ..., "cwd": ...}, ...]}
"""
from __future__ import annotations

import json
import os
import sys
import threading
from pathlib import Path

FILE = "hub_sessions.json"
KEEP = 3  # 動いている hub を含めて覚える数(前の 2 つまで読む)

_LOCK = threading.Lock()


def load(root: Path) -> dict[str, list[dict]]:
    """覚えている hub。壊れていれば空(表は止めない)。"""
    try:
        doc = json.loads((root / FILE).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as e:
        print(f"board: hub の覚え書きを読めない: {e!r}", file=sys.stderr)
        return {}
    if not isinstance(doc, dict):
        return {}
    return {p: [x for x in v if isinstance(x, dict) and isinstance(x.get("sid"), str) and isinstance(x.get("cwd"), str)]
            for p, v in doc.items() if isinstance(p, str) and isinstance(v, list)}


def merged(known: dict[str, list[dict]], projects: dict[str, dict], live: list[dict]) -> dict[str, list[dict]]:
    """動いている hub を先頭に足した、新しい覚え書き(元は変えない)。"""
    out = dict(known)
    for project, conf in projects.items():
        name = (conf or {}).get("hub")
        if not name:
            continue
        for s in live:
            sid, cwd = s.get("sessionId"), s.get("cwd")
            if s.get("alive") and s.get("name") == name and isinstance(sid, str) and isinstance(cwd, str) and cwd:
                rest = [x for x in out.get(project, []) if x["sid"] != sid]
                out[project] = [{"sid": sid, "cwd": cwd}, *rest][:KEEP]
    return out


def remember(root: Path, projects: dict[str, dict], live: list[dict]) -> dict[str, list[dict]]:
    """動いている hub を覚え書きに足して書き、覚え書きを返す。書けなくても返す。"""
    with _LOCK:
        known = load(root)
        new = merged(known, projects, live)
        if new != known:
            try:
                root.mkdir(parents=True, exist_ok=True)
                tmp = root / (FILE + ".tmp")
                tmp.write_text(json.dumps(new, ensure_ascii=False), encoding="utf-8")
                os.replace(tmp, root / FILE)
            except OSError as e:
                print(f"board: hub の覚え書きを書けない: {e!r}", file=sys.stderr)
        return new

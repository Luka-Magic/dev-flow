"""プロジェクトの概要(2 行ほどの説明と、開発で使うリンク)。画面から書き、タブの上に出す。

置き場所: <BOARD_ROOT>/settings/<プロジェクト>.json の "about"({"text": str, "links": [{"name", "url"}]})。
"""
from __future__ import annotations

from pathlib import Path
from urllib.parse import urlsplit

import records
import slots

FIELD = "about"
MAX_TEXT = 1000  # URL を文の中に書くので、少し長めに
MAX_LINKS = 8
MAX_NAME = 40


def _url_ok(url: str) -> bool:
    parts = urlsplit(url)
    return parts.scheme in ("http", "https") and bool(parts.netloc)


def check(doc: object) -> dict:
    """画面から来た概要を確かめて、きれいにしたものを返す。合わなければ ValueError(理由つき)。"""
    if not isinstance(doc, dict):
        raise ValueError("概要の形が違う")
    text = doc.get("text", "")
    if not isinstance(text, str):
        raise ValueError("説明は文字列")
    text = "\n".join(line.rstrip() for line in text.strip().splitlines())
    if len(text) > MAX_TEXT:
        raise ValueError(f"説明は {MAX_TEXT} 字まで")
    links = doc.get("links", [])
    if not isinstance(links, list) or len(links) > MAX_LINKS:
        raise ValueError(f"リンクは {MAX_LINKS} 個まで")
    clean = []
    for x in links:
        name = str((x or {}).get("name", "")).strip() if isinstance(x, dict) else ""
        url = str((x or {}).get("url", "")).strip() if isinstance(x, dict) else ""
        if not url:
            continue
        if not _url_ok(url):
            raise ValueError(f"リンクは http:// か https:// で始まる URL: {url[:60]}")
        clean.append({"name": (name or urlsplit(url).netloc)[:MAX_NAME], "url": url[:500]})
    return {"text": text, "links": clean}


def projects(root: Path) -> list[str]:
    """設定ファイルのあるプロジェクトの名前(プロジェクトの設定に無いものも含む)。"""
    folder = root / "settings"
    names = sorted(p.stem for p in folder.glob("*.json")) if folder.is_dir() else []
    return [n for n in names if records.KEY_RE.fullmatch(n) and n != BOARD_KEY]


BOARD_KEY = "_board"  # board 全体の設定(タブの並び)。プロジェクトの名前とは別
ORDER_FIELD = "tab_order"
MAX_ORDER = 200


def read_order(root: Path) -> list[str]:
    value = slots.read_field(root, BOARD_KEY, ORDER_FIELD)
    return [x for x in value if isinstance(x, str)] if isinstance(value, list) else []


def write_order(root: Path, order: object) -> list[str]:
    """タブの並び(プロジェクトの名前の列)を書く。名前の形が違うもの・重複は受けない。"""
    if not isinstance(order, list) or len(order) > MAX_ORDER:
        raise ValueError(f"並びは {MAX_ORDER} 個までの名前の列")
    names = [x for x in order if isinstance(x, str) and records.KEY_RE.fullmatch(x)]
    if len(names) != len(order) or len(set(names)) != len(names):
        raise ValueError("並びに、名前の形が違うものか重複がある")
    slots.write_field(root, BOARD_KEY, ORDER_FIELD, names)
    return names


def read(root: Path, project: str) -> dict | None:
    """書いてあれば概要、無ければ None。壊れた中身は None として扱う(画面は止めない)。"""
    try:
        doc = check(slots.read_field(root, project, FIELD))
    except ValueError:
        return None
    return doc if doc["text"] or doc["links"] else None


VISIBILITY_FIELD = "tab"
VISIBILITY = ("show", "hide")  # show: タブに出す(既定) / hide: 「ほか」に入れる


def read_visibility(root: Path, project: str) -> str:
    value = slots.read_field(root, project, VISIBILITY_FIELD)
    return value if value in VISIBILITY else "show"  # 前の版の auto も show として扱う


def write_visibility(root: Path, project: str, value: object) -> str:
    if value not in VISIBILITY:
        raise ValueError("表示は show か hide")
    slots.write_field(root, project, VISIBILITY_FIELD, value)
    return str(value)


def write(root: Path, project: str, doc: dict) -> dict:
    clean = check(doc)
    slots.write_field(root, project, FIELD, clean)
    return clean

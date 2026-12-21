"""班(team)。子がどの種類の仕事をしているか。flow team で記録し、行と班ごとの枠に使う(純粋関数)。

記録の形: {"kind": "team", "team": <班>}
行の班は、最後の(形の正しい)team の記録 → issue のラベル team:<班> の最初のもの → "dev"。
"""
from __future__ import annotations

TEAMS: tuple[str, ...] = ("dev", "design", "research", "test", "docs")
NAMES: dict[str, str] = {"dev": "開発班", "design": "デザイン班", "research": "調査班", "test": "テスト班", "docs": "文書班"}
DEFAULTS: dict[str, int] = {"dev": 5, "design": 2, "research": 2, "test": 2, "docs": 2}  # 決めていない班の効く数の既定
LABEL_PREFIX = "team:"
FALLBACK = "dev"


def check_team(value: object) -> str:
    """5 班のどれか(大文字小文字は区別する)。違えば ValueError。"""
    if not isinstance(value, str) or value not in TEAMS:
        raise ValueError(f"知らない班: {value!r}(使えるもの: {' / '.join(TEAMS)})")
    return value


def _label_names(gh_issue: dict | None) -> list[str]:
    labels = (gh_issue or {}).get("labels")
    if not isinstance(labels, list):
        return []
    return [x["name"] if isinstance(x, dict) and isinstance(x.get("name"), str) else x
            for x in labels if isinstance(x, (dict, str))]


def team_of(records: list[dict], gh_issue: dict | None = None) -> str:
    """行の班: 最後の正しい team の記録 → 最初の正しい team:<班> ラベル → dev。"""
    for line in reversed(records):
        if line.get("kind") == "team" and isinstance(line.get("team"), str) and line["team"] in TEAMS:
            return line["team"]
    for name in _label_names(gh_issue):
        if isinstance(name, str) and name.startswith(LABEL_PREFIX) and name[len(LABEL_PREFIX):] in TEAMS:
            return name[len(LABEL_PREFIX):]
    return FALLBACK

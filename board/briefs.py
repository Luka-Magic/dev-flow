"""実装前の説明のページ(dev-flow のステップ 6)を、置き場所のファイルから見つける。

名前の決まり(dev-flow/references/pre-implementation-brief.md):
  ページ … <置き場所>/<yyyymmdd>-plan-<チケットslug>.html。回答欄に data-topic="plan-<slug>" と data-round="<N>"
  回答 … <置き場所>/answers/plan-<slug>-round-<N>.json(まだ無ければ未回答)
grill-visual の /api/state には出ないので、ファイルと回答ファイルの有無から判定する。
"""
from __future__ import annotations

import html
import re
from pathlib import Path

BRIEF_FILE_RE = re.compile(r"(\d{8})-(plan-[A-Za-z0-9][A-Za-z0-9._-]{0,120})\.html")
TOPIC_ATTR_RE = re.compile(r'data-topic="([A-Za-z0-9][A-Za-z0-9._-]{0,120})"')
ROUND_ATTR_RE = re.compile(r'data-round="(\d{1,3})"')
TITLE_RE = re.compile(r"<title>([^<]{0,300})</title>", re.IGNORECASE)
PAGES_DIR = "p"  # grill-visual の固定のページ /p/<プロジェクト>/ の置き場所(<置き場所>/p/<プロジェクト>/)
PROJECT_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,80}")
ANSWER_RE = re.compile(r"(.+)-round-(\d{1,3})\.json")
HEAD_BYTES = 512_000  # 回答欄は文書の末尾にあるので、大きすぎるページだけ途中で切る
_PARSED: dict[tuple[str, int, int], tuple[str, int, str]] = {}  # (パス, 更新時刻, 大きさ) → (題材, ラウンド, 題)


def _read(path: Path) -> str:
    try:
        with path.open("rb") as f:
            return f.read(HEAD_BYTES).decode("utf-8", errors="replace")
    except OSError:
        return ""


def answer_files(folder: Path) -> dict[str, float]:
    """回答ファイル(answers/*-round-N.json)の名前と更新時刻。見張りが回答の時刻に使う。"""
    out: dict[str, float] = {}
    answers = folder / "answers"
    for f in answers.glob("*-round-*.json") if answers.is_dir() else []:
        try:
            out[f.name] = f.stat().st_mtime
        except OSError:
            continue
    return out


def answered_rounds(folder: Path) -> dict[str, tuple[int, float]]:
    """回答の届いた最後のラウンドと、そのファイルの時刻(題材ごと)。"""
    out: dict[str, tuple[int, float]] = {}
    answers = folder / "answers"
    for f in answers.glob("plan-*-round-*.json") if answers.is_dir() else []:
        m = ANSWER_RE.fullmatch(f.name)
        if m and int(m.group(2)) >= out.get(m.group(1), (0, 0.0))[0]:
            try:
                out[m.group(1)] = (int(m.group(2)), f.stat().st_mtime)
            except OSError:
                continue
    return out


def _parse(path: Path, default_topic: str) -> tuple[str, int, str, bool]:
    """ページの回答欄の題材・ラウンドと題、回答欄があるか。変わっていないページは読み直さない。"""
    try:
        st = path.stat()
    except OSError:
        return default_topic, 1, "", False
    key = (str(path), st.st_mtime_ns, st.st_size)
    if key not in _PARSED:
        text = _read(path)
        topic_m, round_m, title_m = TOPIC_ATTR_RE.search(text), ROUND_ATTR_RE.search(text), TITLE_RE.search(text)
        _PARSED[key] = (topic_m.group(1) if topic_m else default_topic,
                        int(round_m.group(1)) if round_m else 1,
                        " ".join(html.unescape(title_m.group(1)).split()) if title_m else "",
                        topic_m is not None)
    return _PARSED[key]


def _modified_at(path: Path) -> float | None:
    """ページのファイルの更新時刻(返事待ちの起点)。読めなければ None。"""
    try:
        return path.stat().st_mtime
    except OSError:
        return None


def scan(folder: Path) -> list[dict]:
    """置き場所の実装前の説明のページ。ファイル名の順。"""
    if not folder.is_dir():
        return []
    rounds = answered_rounds(folder)
    out = []
    found = [(path, path.name, None) for path in sorted(folder.glob("*-plan-*.html"))]
    for sub in sorted((folder / PAGES_DIR).glob("*")) if (folder / PAGES_DIR).is_dir() else []:  # プロジェクトの固定のページの置き場所
        if sub.is_dir() and PROJECT_RE.fullmatch(sub.name):
            found += [(path, f"{PAGES_DIR}/{sub.name}/{path.name}", sub.name) for path in sorted(sub.glob("*-plan-*.html"))]
    for path, rel, project in found:
        m = BRIEF_FILE_RE.fullmatch(path.name)
        if not m or not path.is_file():
            continue
        topic, round_, title, form = _parse(path, m.group(2))
        out.append({
            "file": rel,
            "project": project,
            "topic": topic,
            "round": round_,
            "answered": rounds.get(topic, (0, 0.0))[0] >= round_,
            "answered_at": rounds[topic][1] if rounds.get(topic, (0, 0.0))[0] >= round_ else None,
            "title": title,
            "modified_at": _modified_at(path),
            "date": m.group(1),
            "form": form,  # 回答欄(data-topic)があるか。無いページは読むだけで、答えを待たない
        })
    return out


SLUG_TOPIC_RE = re.compile(r"plan-(?:[A-Za-z]+-)?0*(\d{1,6})-([A-Za-z0-9][A-Za-z0-9-]*)")


def issue_slug(topic: str) -> tuple[int, str] | None:
    """plan-56-sticky-header → (56, "sticky-header")。plan-06-… や plan-fix-9-… の形も読む。"""
    m = SLUG_TOPIC_RE.fullmatch(topic)
    return (int(m.group(1)), m.group(2)) if m else None


def _ends_with(name: str, issue: int, slug: str) -> bool:
    return re.search(rf"(?:^|-)0*{issue}-{re.escape(slug)}$", name) is not None


def brief_project(folder_name: str, project_paths: dict[str, str]) -> str | None:
    """フォルダの名前(リポジトリ本体のフォルダ名)→ board のプロジェクト名。名前が同じものがあればそれ。"""
    if folder_name in project_paths:
        return folder_name
    hits = [p for p, path in project_paths.items() if Path(str(path)).name == folder_name]
    return hits[0] if len(hits) == 1 else None


def owner(brief: dict, worktrees: dict[str, list[str]], sheets: list[dict],
          project_paths: dict[str, str] | None = None) -> tuple[str, int] | None:
    """ページの名前にはプロジェクトが無いので、同じ <番号>-<slug> の作業フォルダか質問票を持つプロジェクトに結び付ける。
    当てはまるプロジェクトが 1 つに決まらなければ None(よその題材に出さない)。"""
    found = issue_slug(str(brief.get("topic", "")))
    if found is None:
        return None
    n, slug = found
    if brief.get("project"):  # プロジェクトのフォルダに置いたページは、その名前(リポジトリのフォルダ名)から決まる
        named = brief_project(str(brief["project"]), project_paths or {})
        if named:
            return named, n
    projects = {p for p, folders in worktrees.items() if any(_ends_with(f, n, slug) for f in folders)}
    projects |= {s["project"] for s in sheets
                 if s.get("project") and s.get("issue") == n and _ends_with(str(s.get("topic", "")), n, slug)}
    return (projects.pop(), n) if len(projects) == 1 else None

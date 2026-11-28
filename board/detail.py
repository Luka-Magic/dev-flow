"""1 行の詳しい中身: 最新の報告・報告の履歴・リンク・成果物・今見るもの(純粋関数)。"""
from __future__ import annotations

import re
import time
from urllib.parse import urlsplit

import stages
from rows import (
    DRAFT_KINDS,
    Topic,
    briefing_link,
    pending_asks,
    pending_drafts,
    record_links,
    waiting_sheets,
)

HISTORY_MAX = 200
PREVIEW_WORDS = ("プレビュー", "preview")
PAGE_PATH_RE = re.compile(r"^/([A-Za-z0-9][A-Za-z0-9._-]*\.html)$")


def sheet_url(sheet: dict, grill_base: str) -> str:
    return f"{grill_base}grill-{sheet.get('topic')}.html"


def embed_url(url: str, grill_base: str) -> str:
    """質問票と同じ置き場所のページ(/<名前>.html)は、board の中継(grill_base)ごしの URL にする。"""
    path = urlsplit(url).path
    m = PAGE_PATH_RE.match(path)
    return f"{grill_base}{m.group(1)}" if m else url


def latest_report(lines: list[dict]) -> str | None:
    for line in reversed(lines):
        if line.get("kind") in ("report", "stuck") and line.get("text"):
            prefix = "詰まった: " if line["kind"] == "stuck" else ""
            return prefix + str(line["text"])
    return None


def history_text(line: dict, questions: dict | None = None) -> str | None:
    kind = line.get("kind")
    if kind == "step":
        return f"段階: {stages.LABELS.get(str(line.get('stage')), line.get('stage'))}"
    if kind == "report":
        return str(line.get("text", ""))
    if kind == "stuck":
        return f"詰まった: {line.get('text', '')}"
    if kind in DRAFT_KINDS:
        return f"{DRAFT_KINDS[kind]}: {line.get('title', '')}"
    if kind == "approve":
        return f"承認した: {line.get('title') or line.get('draft_id', '')}"
    if kind == "start":
        return start_text(line)
    if kind == "slots":
        return f"同時に動かす子の数: {line.get('max')}" + (f"({line['by']} から)" if line.get("by") else "")
    if kind == "ask":
        return f"確認: {line.get('text', '')}"
    if kind == "answer":
        question = (questions or {}).get(line.get("ask_id")) or line.get("ask_id", "")
        return f"答えた: {question} → {line.get('answer', '')}"
    if kind == "sent":
        how = {"courier": "配達係で届いた", "tmux": "tmux で届いた"}.get(str(line.get("via")))
        tail = how or f"届かなかった: {line.get('error', '')}"
        return f"送った: {line.get('text', '')}({tail})"
    return None


def start_text(line: dict) -> str:
    """開始の記録: 中心を始めた / 子を始めた(どこから)。断られたときは理由の 1 行目を添える。"""
    who = f"{line['by']} から" if line.get("by") else ""
    what = "子" if line.get("what") == "child" else "中心"
    arg = f": {line['arg']}" if line.get("arg") else ""
    if line.get("ok") is False:
        reason = (str(line.get("error") or line.get("output_tail") or "").strip().splitlines() or [""])[0]
        detail = "、".join(x for x in (who, reason) if x)
        return f"{what}を始められなかった{arg}" + (f"({detail})" if detail else "")
    return f"{what}を始めた{arg}" + (f"({who})" if who else "")


def history(lines: list[dict]) -> list[dict]:
    """報告の履歴。新しい順、1 行ずつ。"""
    out = []
    questions = {x.get("ask_id"): x.get("text") for x in lines if x.get("kind") == "ask"}
    for line in reversed(lines[-HISTORY_MAX:]):
        text = history_text(line, questions)
        if text:
            out.append({"ts": str(line.get("ts", "")), "kind": str(line.get("kind")), "text": " ".join(text.split())})
    return out


def _main_pr(t: Topic) -> dict | None:
    open_prs = [p for p in t.prs if str(p.get("state", "")).upper() == "OPEN"]
    pool = open_prs or t.prs
    return max(pool, key=lambda p: p.get("number") or 0) if pool else None


def links(t: Topic, grill_base: str) -> list[dict]:
    """リンクの欄: 質問票(回答待ちを優先し、無ければ最新)・issue・PR・プレビュー のうち、あるもの。"""
    out = []
    sheets = waiting_sheets(t) or sorted(t.sheets, key=lambda s: str(s.get("updated_at", "")))[-1:]
    if sheets and sheets[0].get("html_exists", True):
        out.append({"label": "質問票", "url": sheet_url(sheets[0], grill_base)})
    if t.gh_issue and t.gh_issue.get("url"):
        out.append({"label": "issue", "url": str(t.gh_issue["url"])})
    pr = _main_pr(t)
    recorded_pr = [url for name, url, _ in record_links(t.records) if name.strip().upper() == "PR"]
    if pr and pr.get("url"):
        out.append({"label": "PR", "url": str(pr["url"])})
    elif recorded_pr:  # 中心が作って flow report --link PR=<URL> で記録したもの(GitHub の一覧が取れないときも出る)
        out.append({"label": "PR", "url": recorded_pr[-1]})
    previews = [url for name, url, _ in record_links(t.records) if any(w in name.lower() for w in PREVIEW_WORDS)]
    if previews:
        out.append({"label": "プレビュー", "url": previews[-1]})
    return out


def artifacts(t: Topic, grill_base: str) -> list[dict]:
    """成果物の一覧(段階ごと): 質問票・記録に添えた URL・PR。"""
    by_stage: dict[str, list[dict]] = {}
    for sheet in sorted(t.sheets, key=lambda s: str(s.get("updated_at", ""))):
        stage = stages.from_grill_kind(sheet.get("kind")) or "plan"
        by_stage.setdefault(stage, []).append({"label": str(sheet.get("title") or sheet.get("topic")),
                                               "url": sheet_url(sheet, grill_base)})
    for b in t.briefs:
        by_stage.setdefault("briefing", []).append({"label": str(b.get("title") or b["file"]), "url": b["url"]})
    seen = {b["url"] for b in t.briefs}
    for name, url, stage in record_links(t.records):
        if any(w in name.lower() for w in PREVIEW_WORDS) or embed_url(url, grill_base) in seen:
            continue
        by_stage.setdefault(stage if stage in stages.ORDER else "plan", []).append(
            {"label": name, "url": embed_url(url, grill_base)})
    for pr in sorted(t.prs, key=lambda p: p.get("number") or 0):
        if pr.get("url"):
            by_stage.setdefault("review", []).append({"label": f"PR #{pr.get('number')}", "url": str(pr["url"])})
    return [{"stage": k, "stage_label": stages.LABELS[k], "items": by_stage[k]}
            for k in stages.ORDER if k in by_stage]


SHEET_WHAT = {"plan": "計画の質問票", "spec": "仕様の質問票", "review": "レビューの質問票"}


def _sheet_what(sheet: dict) -> str:
    stage = stages.from_grill_kind(sheet.get("kind"))
    return SHEET_WHAT.get(stage, stages.LABELS[stage]) if stage else "質問票"


def _wait(what: str, url: str | None, title: str = "") -> dict:
    return {"what": what, "label": f"返事待ち: {what}", "url": url, "title": title}


def waiting(t: Topic, grill_base: str) -> list[dict]:
    """返事待ちのもの(人が答える・承認するもの)。ページがあればその URL。記録が無くても、質問票とページから集める。"""
    out = []
    for sheet in waiting_sheets(t):
        out.append(_wait(_sheet_what(sheet), sheet_url(sheet, grill_base), str(sheet.get("title") or "")))
    for b in t.briefs:
        if not b.get("answered"):
            out.append(_wait("実装前の説明", b["url"], str(b.get("title") or "")))
    brief = briefing_link(t)
    if brief and embed_url(brief, grill_base) not in {w["url"] for w in out}:
        out.append(_wait("実装前の説明", embed_url(brief, grill_base)))
    for d in pending_drafts(t.records):
        out.append(_wait(DRAFT_KINDS[d["kind"]], None, str(d.get("title", ""))))
    asks = pending_asks(t.records)
    if asks:
        out.append(_wait(f"確認 {len(asks)} 件", None, asks[0]["text"]))
    return out


def _answered_pages(t: Topic, answer_files: dict) -> list[tuple[str, str, str, int, float | None]]:
    """回答の届いたページ: (種類, 何, 題材, ラウンド, 回答の時刻)。回答の時刻は回答ファイルの更新時刻。
    質問票は「回答済み(answered)」のものだけ(終わった質問票や、updated_at だけが動いたものは見ない)。"""
    out = [("brief", "実装前の説明", str(b["topic"]), int(b.get("round") or 1), b.get("answered_at"))
           for b in t.briefs if b.get("answered")]
    for s in t.sheets:
        rnd = s.get("open_round") or s.get("round_count")
        if s.get("state") == "answered" and isinstance(rnd, int) and not isinstance(rnd, bool) and rnd > 0:
            at = answer_files.get(f"{s.get('topic')}-round-{rnd}.json")
            out.append(("sheet", _sheet_what(s), str(s.get("topic")), rnd, at if isinstance(at, (int, float)) else None))
    return out


SAFE_TOPIC_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,120}")  # 知らせる文に入れる名前は、この形だけ
SAFE_PATH_RE = re.compile(r"[A-Za-z0-9~/._-]{1,300}")


def record_epoch(line: dict) -> float | None:
    """記録の ts(ローカル時刻)をエポック秒に。"""
    return _record_epoch(line)


def _record_epoch(line: dict) -> float | None:
    try:
        return time.mktime(time.strptime(str(line.get("ts")), "%Y-%m-%dT%H:%M:%S"))
    except (ValueError, OverflowError):
        return None


def answers(t: Topic, diagrams_dir: str, since: float, answer_files: dict | None = None) -> list[dict]:
    """回答の届いたページ(since より新しく、まだ処理されていないもの)と、届け直した記録。見張り(redeliver.py)が使う。
    回答のあとに題材の記録が 1 件でもあれば(届け直しの記録を除く)、受け取って進んだとみなして入れない。
    名前が決まった形でないページと、置き場所が安全な文字でないときは入れない(届け直す文に入るため)。"""
    if not SAFE_PATH_RE.fullmatch(diagrams_dir):
        return []
    sent = [x for x in t.records if x.get("kind") == "sent" and x.get("redeliver")]
    own = [e for e in (_record_epoch(x) for x in t.records if not (x.get("kind") == "sent" and x.get("redeliver")))
           if e is not None]
    out = []
    for kind, what, topic, rnd, at in _answered_pages(t, answer_files or {}):
        key = f"{kind}:{topic}:{rnd}"
        if not SAFE_TOPIC_RE.fullmatch(topic) or at is None or at < since or any(e >= at for e in own):
            continue
        mine = [x for x in sent if x["redeliver"] == key]
        to_session = [x.get("sent_at") if isinstance(x.get("sent_at"), (int, float)) else _record_epoch(x)
                      for x in mine if x.get("to") == "session"]
        out.append({"key": key, "what": what, "at": at,
                    "path": f"{diagrams_dir.rstrip('/')}/answers/{topic}-round-{rnd}.json",
                    "sent_session_at": next((e for e in to_session if e is not None), None),
                    "sent_hub": any(x.get("to") == "hub" for x in mine)})
    return out


def focus(t: Topic, grill_base: str) -> dict | None:
    """今見るもの: 回答待ちの質問票 → 実装前の説明 → 承認待ちの案。"""
    sheets = waiting_sheets(t)
    if sheets:
        return {"type": "page", "title": str(sheets[0].get("title") or ""), "url": sheet_url(sheets[0], grill_base)}
    open_brief = next((b for b in t.briefs if not b.get("answered")), None)
    if open_brief:
        return {"type": "page", "title": "実装前の説明", "url": open_brief["url"]}
    brief = briefing_link(t)
    if brief:
        return {"type": "page", "title": "実装前の説明", "url": embed_url(brief, grill_base)}
    drafts = pending_drafts(t.records)
    if drafts:
        d = drafts[0]
        return {"type": "draft", "draft_kind": d["kind"], "label": DRAFT_KINDS[d["kind"]], "draft_id": d["draft_id"],
                "title": str(d.get("title", "")), "body": str(d.get("body", ""))}
    return None

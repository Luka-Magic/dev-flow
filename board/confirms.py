"""確認ごと(だれが・どの題材で・何を・いつ)とその答え(純粋関数)。

人に答えてもらうものを 1 つの形にまとめる: 質問票・実装前の説明・確認(flow ask)・PR 案・issue 案・詰まった(flow stuck)。
行の返事待ち・枠の「今見るもの」・確認の箱・セッションの Waiting・配達(答えを届ける)は、ここから決める。

  id      … 種類ごとに決まる名前(ask の ask_id、案の draft_id、詰まったの stuck_id など)
  who     … 確認を出した相手: 確認はセッション ID(無ければ "child")、案と詰まったは "child"、ページは "child"
  answer  … 答え {"text", "at"}。まだなら None
  since   … 返事待ちの起点(エポック秒。読めなければ None)。記録のものは at と同じ。ページは at を持たず、別に持つ
  closed  … 答えは無いが、もう待たない(新しい案に置き換わった・詰まったのあとに子が進んだ・案のあとに完了した)
"""
from __future__ import annotations

import calendar
import hashlib
import re
import time
from urllib.parse import urlsplit

import routes
import stages
from rows import DRAFT_KINDS, Topic, briefing_link

PAGE_PATH_RE = re.compile(r"^/([A-Za-z0-9][A-Za-z0-9._-]*\.html)$")
SHEET_WHAT = {"plan": "計画の質問票", "spec": "仕様の質問票", "review": "レビューの質問票"}
STUCK_WHAT = "詰まった"
PAGE_WORDS = ("質問票", "実装前の説明")
STUCK_SCOPES = ("user", "team", "cross")  # flow stuck --kind
INTERNAL_SCOPES = ("team", "cross")       # 班と PM が解く詰まり。ユーザーの答える一覧には出さない
MOVED_ON = ("step", "report", "pr_draft", "issue_draft")  # 詰まったのあとにこれがあれば、子は先へ進んだ


def is_check(line: dict) -> bool:
    """PM が要件と照らした報告(flow report --check)か。子が書いたものではないので、子が進んだ印にしない。"""
    return line.get("kind") == "report" and line.get("check") is True


def sheet_url(sheet: dict, grill_base: str) -> str:
    return f"{grill_base}grill-{sheet.get('topic')}.html"


def embed_url(url: str, grill_base: str) -> str:
    """質問票と同じ置き場所のページ(/<名前>.html)は、board の中継(grill_base)ごしの URL にする。"""
    m = PAGE_PATH_RE.match(urlsplit(url).path)
    return f"{grill_base}{m.group(1)}" if m else url


def sheet_what(sheet: dict) -> str:
    stage = stages.from_grill_kind(sheet.get("kind"))
    return SHEET_WHAT.get(stage, stages.LABELS[stage]) if stage else "質問票"


def record_epoch(line: dict) -> float | None:
    """記録の ts(ローカル時刻)をエポック秒に。"""
    try:
        return time.mktime(time.strptime(str(line.get("ts")), "%Y-%m-%dT%H:%M:%S"))
    except (ValueError, OverflowError):
        return None


def scope_of(line: dict) -> str | None:
    """詰まりの種類。無い・知らない値・文字列でないものは、種類なし。"""
    value = line.get("scope")
    return value if isinstance(value, str) and value in STUCK_SCOPES else None


def stuck_text(line: dict) -> str:
    """詰まりの言い方(履歴・最新の文): 種類があれば添える。"""
    scope = scope_of(line)
    return f"詰まった{f'({scope})' if scope else ''}: {line.get('text', '')}"


def stuck_id(line: dict) -> str:
    """詰まったの名前: 記録にあればそれ、無ければ時刻と文から決める(古い記録にも答えられるように)。"""
    given = line.get("stuck_id")
    if isinstance(given, str) and given:
        return given
    digest = hashlib.sha1(f"{line.get('ts')}|{line.get('text')}".encode()).hexdigest()[:10]
    return f"stuck-{digest}"


def _item(kind: str, id_: str, topic: str, what: str, text: str, at: float | None, url: str | None = None,
          who: str = "child", answer: dict | None = None, closed: bool = False, **extra: object) -> dict:
    return {"id": id_, "kind": kind, "who": who, "topic": topic, "what": what, "text": text, "at": at, "url": url,
            "answer": answer, "closed": closed, "since": at, **extra}


def _count(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else None


def _pages(t: Topic, grill_base: str, answer_files: dict) -> list[dict]:
    out = []
    for s in t.sheets:
        rnd = s.get("open_round") or s.get("round_count")
        answer = None
        if s.get("state") == "answered" and isinstance(rnd, int) and not isinstance(rnd, bool) and rnd > 0:
            at = answer_files.get(f"{s.get('topic')}-round-{rnd}.json")
            answer = {"text": None, "at": at if isinstance(at, (int, float)) else None}
        elif s.get("state") != "waiting":
            continue
        out.append(_item("sheet", f"sheet:{s.get('topic')}:{rnd or 1}", str(s.get("topic")), sheet_what(s),
                         str(s.get("title") or ""), None,
                         sheet_url(s, grill_base), answer=answer,
                         round=rnd if isinstance(rnd, int) and not isinstance(rnd, bool) else 1,
                         questions=_count(s.get("question_count")),
                         since=record_epoch({"ts": s.get("updated_at")})))  # 待ち始め(at は配達と回答の判定に使うので別の欄)
    for b in t.briefs:
        answer = {"text": None, "at": b.get("answered_at")} if b.get("answered") else None
        out.append(_item("brief", f"brief:{b['topic']}:{int(b.get('round') or 1)}", str(b["topic"]), "実装前の説明",
                         str(b.get("title") or ""), None, b.get("url"), answer=answer, round=int(b.get("round") or 1),
                         closed=b.get("form") is False, since=b.get("modified_at")))
    link = briefing_link(t)
    if link and embed_url(link, grill_base) not in {x["url"] for x in out}:
        out.append(_item("brief", f"brief-link:{t.key}", t.key, "実装前の説明", "", None, embed_url(link, grill_base)))
    return out


def _answers(lines: list[dict]) -> dict[str, dict]:
    return {str(x["ask_id"]): {"text": str(x.get("answer", "")), "at": record_epoch(x)}
            for x in lines if x.get("kind") == "answer" and isinstance(x.get("ask_id"), str)}


def _from_records(t: Topic) -> list[dict]:
    lines = t.records
    answers = _answers(lines)
    latest_draft = {}
    for x in lines:
        if x.get("kind") in DRAFT_KINDS and isinstance(x.get("draft_id"), str):
            latest_draft[x["kind"]] = x["draft_id"]
    out = []
    for i, x in enumerate(lines):
        kind = x.get("kind")
        if kind == "ask" and isinstance(x.get("ask_id"), str):
            opts, rec = x.get("options"), x.get("recommend")
            out.append(_item("ask", x["ask_id"], t.key, "確認", str(x.get("text", "")), record_epoch(x),
                             who=str(x.get("session_id") or "child"), answer=answers.get(x["ask_id"]),
                             options=[str(o) for o in opts] if isinstance(opts, list) else [],
                             recommend=rec if isinstance(rec, int) and not isinstance(rec, bool) else None,
                             cwd=x.get("cwd"), ts=str(x.get("ts", ""))))
        elif kind == "stuck":
            sid = stuck_id(x)
            moved = any(y.get("kind") in MOVED_ON and not is_check(y) for y in lines[i + 1:])
            out.append(_item("stuck", sid, t.key, STUCK_WHAT, str(x.get("text", "")), record_epoch(x),
                             answer=answers.get(sid), closed=moved, options=[], recommend=None, ts=str(x.get("ts", "")),
                             scope=scope_of(x)))
        elif kind in DRAFT_KINDS and isinstance(x.get("draft_id"), str):
            out.append(_draft(x, lines, latest_draft.get(kind) != x["draft_id"], t.key))
    return out


def _draft(x: dict, lines: list[dict], replaced: bool, topic: str) -> dict:
    """案の答え: 承認(approve)か「直して」(revise)。新しい案があれば、古い案はもう待たない。"""
    reply = next((y for y in lines if y.get("kind") in ("approve", "revise", "withdraw")
                  and y.get("draft_id") == x["draft_id"]), None)
    answer = None
    if reply is not None:
        text = approve_text(reply) if reply["kind"] == "approve" \
            else withdraw_text(reply) if reply["kind"] == "withdraw" else f"直して: {reply.get('text', '')}"
        answer = {"text": text, "at": record_epoch(reply), "approve": reply["kind"] == "approve"}
    return _item(x["kind"], x["draft_id"], topic, DRAFT_KINDS[x["kind"]], str(x.get("title", "")), record_epoch(x),
                 answer=answer, closed=replaced, title=str(x.get("title", "")), body=str(x.get("body", "")),
                 issue=x.get("issue"))


def approve_text(line: dict) -> str:
    """承認の言い方: 「承認」「承認(マージまで)」「承認(issue + UI 確認)」。"""
    how = routes.label(line.get("route")) or ("マージまで" if line.get("merge") else None)
    return f"承認({how})" if how else "承認"


def withdraw_text(line: dict) -> str:
    """取り下げの言い方: 「取り下げ(理由)」。"""
    return "取り下げ" + (f"({line['reason']})" if line.get("reason") else "")


def points_to_page(c: dict) -> bool:
    """「質問票に答えて」と言うだけの確認(質問票か説明のページを指す。選択肢がページの回答欄と同じでも当てはまる)。"""
    return c["kind"] == "ask" and any(w in c["text"] for w in PAGE_WORDS)


def items(t: Topic, grill_base: str = "/grill/", answer_files: dict | None = None, done: bool = False) -> list[dict]:
    """確認ごとの一覧: ページ(質問票 → 実装前の説明)→ 記録の順(古い順)。

    行にページがあれば、そのページに答えるよう促すだけの確認は出さない(答える前は二重、答えたあとは残り続けるので)。
    完了した題材(done)の、答えの無いページと、完了より前に出た案はもう待たない(確認・詰まった・完了のあとの案は待つ。完了の行を進行中へ戻す)。
    """
    pages = [{**c, "closed": True} if done and c["answer"] is None else c
             for c in _pages(t, grill_base, answer_files or {})]
    done_at = done_epoch(t) if done else None
    recs = [{**c, "closed": True} if c["answer"] is None and (
                (pages and points_to_page(c)) or (done and _settled_by_done(c, done_at))) else c
            for c in _from_records(t)]
    return [*pages, *recs]


def done_epoch(t: Topic) -> float | None:
    """完了した時刻。記録の最後の step が完了ならその時刻。でなければ GitHub の、閉じた issue とマージした PR の遅いほう。
    どれも分からなければ None(完了より前の案かどうか決められないので、案はすべてもう待たない)。"""
    last = next((x for x in reversed(t.records) if x.get("kind") == "step" and x.get("stage") in stages.ORDER), None)
    if last is not None and last["stage"] == stages.DONE and record_epoch(last) is not None:
        return record_epoch(last)
    issue = t.gh_issue or {}
    stamps = [issue.get("closedAt")] if str(issue.get("state", "")).upper() == "CLOSED" else []
    stamps += [p.get("mergedAt") for p in t.prs if str(p.get("state", "")).upper() == "MERGED"]
    epochs = [e for e in map(github_epoch, stamps) if e is not None]
    return max(epochs) if epochs else None


def github_epoch(stamp: object) -> float | None:
    """GitHub の時刻(UTC の 2026-09-01T12:00:00Z)をエポック秒に。"""
    try:
        return float(calendar.timegm(time.strptime(str(stamp), "%Y-%m-%dT%H:%M:%SZ")))
    except (ValueError, OverflowError):
        return None


def _settled_by_done(c: dict, done_at: float | None) -> bool:
    """完了より前に出た案は、承認を通さずにマージされたものとしてもう待たない。完了のあとに出た案は待つ。
    案の時刻が読めなければ待つ(黙って消さない)。"""
    if c["kind"] not in DRAFT_KINDS or c["at"] is None:
        return False
    return done_at is None or c["at"] <= done_at


def pending(found: list[dict]) -> list[dict]:
    """答えを待っているもの。"""
    return [c for c in found if c["answer"] is None and not c["closed"]]


def answerable(found: list[dict]) -> list[dict]:
    """ユーザーが答えるもの(答えを待っているもののうち、班や PM が解く詰まりを除く)。"""
    return [c for c in pending(found) if not (c["kind"] == "stuck" and c.get("scope") in INTERNAL_SCOPES)]


def ask_view(c: dict) -> dict:
    """枠の「確認に答える」の 1 件(確認と詰まった)。"""
    text = f"{STUCK_WHAT}: {c['text']}" if c["kind"] == "stuck" else c["text"]
    return {"ask_id": c["id"], "kind": c["kind"], "text": text, "options": c["options"], "recommend": c["recommend"],
            "ts": c["ts"]}


def open_drafts(found: list[dict]) -> list[dict]:
    """承認待ちの案(種類ごとに最新の 1 件)。PR 案 → issue 案の順。"""
    return sorted((c for c in pending(found) if c["kind"] in DRAFT_KINDS), key=lambda c: c["kind"], reverse=True)

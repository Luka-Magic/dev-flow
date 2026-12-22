"""1 行の詳しい中身: 最新の報告・報告の履歴・リンク・成果物・今見るもの(純粋関数)。"""
from __future__ import annotations

import re
import time

import confirms
import persona
import routes
import stages
from confirms import embed_url, is_check, record_epoch, sheet_url
from rows import DRAFT_KINDS, Topic, record_links, waiting_sheets
from sessions import duration_text

HISTORY_MAX = 200
LONG_WAIT_SECONDS = 3 * 3600  # これ以上待たせている返事待ちに、時間を添える
PREVIEW_WORDS = ("プレビュー", "preview")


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
    if kind == "speech":
        return f"返事: {persona.shown(line.get('text'), persona.MAX_SPEECH) or ''}"
    if kind == "stuck":
        return f"詰まった: {line.get('text', '')}"
    if kind == "test_request":
        return f"テストケースを頼んだ: {line.get('spec', '')}"
    if kind in DRAFT_KINDS:
        return f"{DRAFT_KINDS[kind]}: {line.get('title', '')}"
    if kind == "revise":
        return f"直してと返した: {line.get('text', '')}"
    if kind == "withdraw":
        return f"取り下げ: {line.get('title') or line.get('draft_id', '')}" + (f"({line['reason']})" if line.get("reason") else "")
    if kind == "approve":
        how = routes.label(line.get("route"))
        return f"承認した{f'({how})' if how else ''}: {line.get('title') or line.get('draft_id', '')}"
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
        how = {"courier": "届いた", "tmux": "届いた"}.get(str(line.get("via")))
        tail = how or f"届かなかった: {line.get('error', '')}"
        return f"送った: {line.get('text', '')}({tail})"
    return None


def start_text(line: dict) -> str:
    """開始の記録: hub を始めた / 子を始めた(どこから)。断られたときは理由の 1 行目を添える。"""
    who = f"{line['by']} から" if line.get("by") else ""
    what = "子" if line.get("what") == "child" else "hub "
    arg = f": {line['arg']}" if line.get("arg") else ""
    if line.get("ok") is False:
        reason = (str(line.get("error") or line.get("output_tail") or "").strip().splitlines() or [""])[0]
        detail = "、".join(x for x in (who, reason) if x)
        return f"{what}を始められなかった{arg}" + (f"({detail})" if detail else "")
    return f"{what}を始めた{arg}" + (f"({who})" if who else "")


NOT_PROGRESS = ("persona", "say", "speech")  # 回答を受け取って進んだ印にしない記録(性格・ひとこと・会話への短い返事)
REPLY_WINDOW = 1800.0  # 指示への返事として拾う範囲(秒)


def replies(lines: list[dict], said: list[dict] | None) -> list[dict]:
    """画面から送った指示ごとに、そのあとのセッションの最初の発言(返事)を、履歴の 1 行にする。"""
    sent = sorted(t for t in (record_epoch(x) for x in lines if x.get("kind") == "instruct") if t is not None)
    spoken = sorted((u for u in said or [] if isinstance(u.get("at"), (int, float))), key=lambda u: u["at"])
    out = []
    for i, at in enumerate(sent):
        until = min(sent[i + 1] if i + 1 < len(sent) else float("inf"), at + REPLY_WINDOW)
        # 返事は、次の指示か 30 分までのうち最後の発言(途中の短い独り言ではなく、ひと区切りの答え)
        window = [u for u in spoken if at <= u["at"] < until]
        first = window[-1] if window else None
        text = first_line([first]) if first else None
        if text:
            out.append({"ts": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(first["at"])), "kind": "reply",
                        "text": f"返事: {text}"})
    return out


def history(lines: list[dict], said: list[dict] | None = None) -> list[dict]:
    """報告の履歴。新しい順、1 行ずつ。画面から送った指示への返事(セッションの発言の 1 行目)も入れる。"""
    out = []
    questions = {x.get("ask_id"): x.get("text") for x in lines if x.get("kind") == "ask"}
    questions.update({confirms.stuck_id(x): f"詰まった: {x.get('text', '')}" for x in lines if x.get("kind") == "stuck"})
    for line in reversed(lines[-HISTORY_MAX:]):
        text = history_text(line, questions)
        if text:
            out.append({"ts": str(line.get("ts", "")), "kind": str(line.get("kind")), "text": " ".join(text.split())})
    if said:
        out = sorted(out + replies(lines, said), key=lambda x: x["ts"], reverse=True)
    return out


def _main_pr(t: Topic) -> dict | None:
    open_prs = [p for p in t.prs if str(p.get("state", "")).upper() == "OPEN"]
    pool = open_prs or t.prs
    return max(pool, key=lambda p: p.get("number") or 0) if pool else None


CI_FAILED = frozenset({"FAILURE", "ERROR", "CANCELLED", "TIMED_OUT", "ACTION_REQUIRED", "STARTUP_FAILURE"})
CI_DONE_OK = frozenset({"SUCCESS", "NEUTRAL", "SKIPPED"})


def check_result(check: dict) -> str:
    """検査 1 件の結果(CheckRun は conclusion、StatusContext は state)。"""
    return str(check.get("conclusion") or check.get("state") or "").upper()


def ci_state(pr: dict) -> str | None:
    """PR の CI: passed / failed / running。検査が 1 つも無ければ None。"""
    checks = [c for c in pr.get("statusCheckRollup") or [] if isinstance(c, dict)]
    if not checks:
        return None
    results = [check_result(c) for c in checks]
    if any(r in CI_FAILED for r in results):
        return "failed"
    if all(r in CI_DONE_OK and str(c.get("status") or "COMPLETED").upper() == "COMPLETED"
           for r, c in zip(results, checks)):
        return "passed"
    return "running"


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
        out.append({"label": "PR", "url": str(pr["url"]), "ci": ci_state(pr)})
    elif recorded_pr:  # hub が作って flow report --link PR=<URL> で記録したもの(GitHub の一覧が取れないときも出る)
        out.append({"label": "PR", "url": recorded_pr[-1], "ci": None})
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


def _wait(what: str, url: str | None, title: str = "") -> dict:
    return {"what": what, "label": f"返事待ち: {what}", "url": url, "title": title}


def _aged(what: str, since: float | None, now: float | None) -> str:
    """長居した返事待ちには、待っている時間を添える。"""
    if since is None or now is None or now - since < LONG_WAIT_SECONDS:
        return what
    return f"{what}・{duration_text(int((now - since) // 60))} 待ち"


def waiting(t: Topic, grill_base: str, found: list[dict] | None = None, now: float | None = None) -> list[dict]:
    """返事待ちのもの(人が答える・承認するもの)。確認ごと(confirms)の答えの無いものから。
    ページと案は 1 件ずつ、確認はまとめて「確認 n 件」、詰まったは 1 件ずつ。"""
    open_ = confirms.pending(found if found is not None else confirms.items(t, grill_base))
    out = [_wait(_aged(c["what"] + (f"({c['questions']} 問)" if c.get("questions") else ""), c["since"], now),
                 c["url"], c["text"])
           for c in open_ if c["kind"] in ("sheet", "brief")]
    out += [_wait(_aged(c["what"], c["since"], now), None, c["text"]) for c in confirms.open_drafts(open_)]
    asks = [c for c in open_ if c["kind"] == "ask"]
    if asks:
        oldest = min((c["since"] for c in asks if c["since"] is not None), default=None)
        out.append(_wait(_aged(f"確認 {len(asks)} 件", oldest, now), None, asks[0]["text"]))
    out += [_wait(_aged(c["what"], c["since"], now), None, c["text"]) for c in open_ if c["kind"] == "stuck"]
    return out


SAFE_TOPIC_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,120}")  # 知らせる文に入れる名前は、この形だけ
SAFE_PATH_RE = re.compile(r"[A-Za-z0-9~/._-]{1,300}")


def answers(t: Topic, diagrams_dir: str, since: float, answer_files: dict | None = None,
            found: list[dict] | None = None) -> list[dict]:
    """回答の届いたページ(since より新しく、まだ処理されていないもの)と、届け直した記録。見張り(redeliver.py)が使う。
    回答のあとに題材の記録が 1 件でもあれば(届け直しの記録と、性格・ひとことを除く)、受け取って進んだとみなして入れない。
    名前が決まった形でないページと、置き場所が安全な文字でないときは入れない(届け直す文に入るため)。"""
    if not SAFE_PATH_RE.fullmatch(diagrams_dir):
        return []
    sent = [x for x in t.records if x.get("kind") == "sent" and x.get("redeliver")]
    own = [e for e in (record_epoch(x) for x in t.records if not (x.get("kind") == "sent" and x.get("redeliver"))
                       and x.get("kind") not in NOT_PROGRESS and not is_check(x)) if e is not None]
    out = []
    pages = found if found is not None else confirms.items(t, answer_files=answer_files)
    for c in pages:
        if c["kind"] not in ("sheet", "brief") or c["answer"] is None or c["id"].startswith("brief-link:"):
            continue
        key, what, topic, rnd, at = c["id"], c["what"], c["topic"], c["round"], c["answer"]["at"]
        if not SAFE_TOPIC_RE.fullmatch(topic) or at is None or at < since or any(e >= at for e in own):
            continue
        mine = [x for x in sent if x["redeliver"] == key]
        to_session = [x.get("sent_at") if isinstance(x.get("sent_at"), (int, float)) else record_epoch(x)
                      for x in mine if x.get("to") == "session"]
        out.append({"key": key, "what": what, "at": at,
                    "path": f"{diagrams_dir.rstrip('/')}/answers/{topic}-round-{rnd}.json",
                    "sent_session_at": next((e for e in to_session if e is not None), None),
                    "sent_hub": any(x.get("to") == "hub" for x in mine)})
    return out


def focus(t: Topic, grill_base: str, found: list[dict] | None = None) -> dict | None:
    """今見るもの: 回答待ちのページ(質問票 → 実装前の説明)→ 承認待ちの案。"""
    open_ = confirms.pending(found if found is not None else confirms.items(t, grill_base))
    page = next((c for c in open_ if c["kind"] == "sheet"), None) or next((c for c in open_ if c["kind"] == "brief"), None)
    if page:
        title = page["text"] if page["kind"] == "sheet" else "実装前の説明"
        return {"type": "page", "title": title, "url": page["url"]}
    draft = next(iter(confirms.open_drafts(open_)), None)
    if draft:
        return {"type": "draft", "draft_kind": draft["kind"], "label": draft["what"], "draft_id": draft["id"],
                "title": draft["title"], "body": draft["body"]}
    return None


TALK_MAX = 8      # 枠に並べる数(発言と、画面から送った指示)
SAID_CHARS = 140
SPEECH_AFTER = 600  # 短い返事を記録してから、その返事の本文が出るまでの猶予(秒)


def talk(lines: list[dict], said: list[dict]) -> list[dict]:
    """セッションの発言(who=session)と、画面から送った指示(who=you)を時刻の順に。新しいほうから TALK_MAX 件。
    項目の id は、指示なら deliver_id、発言なら会話記録の message.id(あれば)。
    flow speech の短い返事は、返事の相手(reply_to の指示、無ければその前の指示)から次の指示までのうち、
    記録の直後の発言(無ければ記録より前の最後の発言)に speech・reply_to として載せる。載せる発言が無ければ(会話記録が読めない)、短い返事だけの項目にする。"""
    mine = [{"who": "you", "at": record_epoch(x), "text": str(x.get("text", "")),
             **({"id": x["deliver_id"]} if isinstance(x.get("deliver_id"), str) else {})}
            for x in lines if x.get("kind") == "instruct"]
    theirs = [{"who": "session", "at": u.get("at"), "text": str(u.get("text", "")),
               **({"id": u["id"]} if isinstance(u.get("id"), str) and u["id"] else {})} for u in said]
    merged = sorted((x for x in mine + theirs if isinstance(x["at"], (int, float))), key=lambda x: x["at"])
    return _with_speech(merged, [x for x in lines if x.get("kind") == "speech"])[-TALK_MAX:]


def _with_speech(items: list[dict], speeches: list[dict]) -> list[dict]:
    out = list(items)
    for sp in speeches:
        text, at = persona.shown(sp.get("text"), persona.MAX_SPEECH), record_epoch(sp)
        if not text or at is None:
            continue
        reply_to = sp.get("reply_to") if isinstance(sp.get("reply_to"), str) else None
        extra = {"speech": text, **({"reply_to": reply_to} if reply_to else {})}
        yous = [i for i, x in enumerate(out) if x["who"] == "you"]
        start = next((i for i in yous if out[i].get("id") == reply_to), None) if reply_to else None
        if start is None:
            start = max((i for i in yous if out[i]["at"] <= at), default=-1)
        end = next((i for i in yous if i > start), len(out))
        target = _speech_target(out, range(start + 1, end), at)
        if target is not None:
            out[target] = {**out[target], **extra}
        else:
            alone = {"who": "session", "at": at, "text": text, **extra}
            out = sorted([*out, alone], key=lambda x: x["at"])
    return out


def _speech_target(out: list[dict], span: range, at: float) -> int | None:
    """短い返事を載せる発言。記録した直後(SPEECH_AFTER 秒以内)の最初の発言、無ければ記録より前の最後の発言。
    次の指示が無いとき、あとの別の返事にまで古い短い返事が付き続けないよう、記録の時刻で絞る。"""
    mine = [i for i in span if out[i]["who"] == "session" and "speech" not in out[i]]
    after = [i for i in mine if at <= out[i]["at"] <= at + SPEECH_AFTER]
    before = [i for i in mine if out[i]["at"] < at]
    return after[0] if after else (before[-1] if before else None)


def first_line(said: list[dict]) -> str | None:
    """最新の発言の、中身のある最初の 1 行(Markdown の見出しや箇条の記号は外す)。"""
    if not said:
        return None
    for line in str(said[-1].get("text", "")).splitlines():
        text = re.sub(r"^\s*(?:#{1,6}\s+|[-*+]\s+|\d+\.\s+|>\s*)", "", line).strip()
        if text:
            return text[:SAID_CHARS]
    return None

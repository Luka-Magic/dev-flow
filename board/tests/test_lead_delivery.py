"""#37 R9〜R14: 班のリーダーがいるときの配達の行き先と文。"""
from __future__ import annotations

from samples import NOW, find_row, grill_topic, inputs, issue, session, step, ts

import actions
import compose
import courier
import outbox
import records
import redeliver
import server

CONF = {"path": "/work/p", "hub": "p-hub", "wrapper": "/opt/bin/p-parallel.sh"}
CHILD = "/work/p/.claude/worktrees/12-a"
DIGEST = "要件と照らした結果も flow report で行に書いて(手順: ~/.claude/skills/dev-flow/parallel/requirements.md)"
PR_NOTICE = f"board: p #12 の PR 案が出た。確かめて。{DIGEST}"  # 今の文(#42 の R1-1)


def rec(kind: str, ago: float = 60, **extra) -> dict:
    return {"ts": ts(NOW - ago), "kind": kind, **extra}


def test_request(ago: float = 60) -> dict:
    return rec("test_request", ago, request_id="tr-1", spec="docs/specs/x.md", worktree=CHILD)


test_request.__test__ = False


def pr_draft(draft_id: str = "d1", ago: float = 60) -> dict:
    return rec("pr_draft", ago, draft_id=draft_id, title="feat: x", body="本文")


def approve(draft_id: str = "d1", merge: bool = True, ago: float = 5, kind: str = "pr_draft") -> dict:
    return rec("approve", ago, draft_id=draft_id, draft_kind=kind, merge=merge, deliver_id=f"p-{draft_id}")


def stuck(scope: str | None = None, ago: float = 60) -> dict:
    return rec("stuck", ago, stuck_id="s1", text="DB に入れない", **({"scope": scope} if scope else {}))


def merge_request(pr: str = "https://github.com/o/r/pull/9", rid: str = "mr-1", ago: float = 60) -> dict:
    return rec("merge_request", ago, request_id=rid, pr=pr)


def tell(ago: float = 60) -> dict:
    return rec("tell", ago, tell_id="tell-1", text="#12 を先に")


def data(row=(), lead_topic=(), hub_lines=(), leads=("design",), child=False, lead_status="idle",
         hub_status="idle", **over) -> dict:
    ss = [session("p-hub", "/work/p", status=hub_status, minutes_ago=10)]
    ss += [session(f"p-{t}-lead", "/work/p", status=lead_status, minutes_ago=10) for t in leads]
    if child:
        ss.append(session("p-12", CHILD, minutes_ago=10, sid="sid-child"))
    recs = {("p", "12"): [step("implement", issue=12), rec("team", 3000, team="design"), *row],
            ("p", "_hub"): list(hub_lines)}
    if lead_topic:
        recs[("p", "_lead-design")] = list(lead_topic)
    return inputs(projects={"p": CONF}, gh={"p": {"issues": [issue(12)], "prs": []}}, records=recs,
                  sessions=ss, **over)


def due(d: dict, auto: bool = True) -> list[dict]:
    return outbox.due(compose.compose(d), auto)


def names(d: dict) -> list[str]:
    return [x["target"]["name"] for x in due(d)]


def only(d: dict) -> dict:
    [item] = due(d)
    return item


def test_r9_1_test_request_goes_to_the_lead():
    assert names(data([test_request()])) == ["p-design-lead"]


def test_r9_2_without_a_lead_it_goes_to_the_pm():
    assert names(data([test_request()], leads=())) == ["p-hub"]


def test_r9_3_pr_draft_notice_goes_to_the_lead():
    item = only(data([pr_draft()]))

    assert (item["target"]["name"], item["to"]) == ("p-design-lead", "lead")


def test_r9_4_stuck_notice_goes_to_the_lead():
    assert names(data([stuck()])) == ["p-design-lead"]


def test_r9_5_pr_approval_goes_to_the_lead():
    approvals = [x for x in due(data([pr_draft(), approve()])) if x["kind"] == "approve"]

    assert [x["target"]["name"] for x in approvals] == ["p-design-lead"]


def _post_slots(board_root, team: str, count: int, lead_sessions: tuple) -> list[str]:
    actions.set_slots(board_root, "p", count, "_hub", team)
    hub_lines = records.read(board_root, "p", "_hub")
    d = data(hub_lines=hub_lines, leads=lead_sessions)
    d["now"] = server.time.time()
    return [x["target"]["name"] for x in due(d) if x["kind"] == "slots"]


def test_r9_6_team_count_change_goes_to_the_lead(board_root):
    assert _post_slots(board_root, "design", 3, ("design",)) == ["p-design-lead"]


def test_r9_7_dev_count_change_without_a_dev_lead_goes_to_the_pm(board_root):
    assert _post_slots(board_root, "dev", 4, ("design",)) == ["p-hub"]


def test_r9_8_another_teams_lead_does_not_receive_it():
    assert names(data([test_request()], leads=("test",))) == ["p-hub"]


def _answered(d: dict) -> list[dict]:
    return redeliver.plan(compose.compose(d), now=NOW, wait=120)


def test_r9_9_answer_for_a_missing_child_goes_to_the_lead():
    d = data(diagrams_dir="/data/diagrams", answer_files={"p-12-round-1.json": NOW - 600},
             grill={"topics": [grill_topic("p-12", "answered", project="p", issue=12)]})

    pages = [a for a in _answered(d) if a["kind"] == "page"]

    assert [(a["to"], a["target"]["name"]) for a in pages] == [("lead", "p-design-lead")]


def _chat(child: bool) -> dict:
    msgs = [{"id": 3, "q": "Q2", "from": "user", "text": "呼び名は?", "at": ts(NOW - 300)}]
    return data(child=child, grill={"topics": [grill_topic("p-12", project="p", issue=12)]},
                chats={"p-12": msgs})


def test_r9_10_chat_without_a_child_goes_to_the_lead():
    assert names(_chat(child=False)) == ["p-design-lead"]


def test_r9_11_chat_with_a_child_goes_to_the_child():
    assert names(_chat(child=True)) == ["p-12"]


def test_r9_12_the_target_is_decided_when_sending():
    lines = [test_request()]
    assert names(data(lines, leads=())) == ["p-hub"]
    assert names(data(lines)) == ["p-design-lead"]


def issue_draft(ago: float = 60) -> dict:
    return rec("issue_draft", ago, draft_id="i1", title="子の issue", body="本文")


def test_r10_1_issue_draft_notice_goes_to_the_pm():
    assert names(data([issue_draft()])) == ["p-hub"]


def test_r10_2_issue_approval_goes_to_the_pm():
    items = [x for x in due(data([issue_draft(), approve("i1", False, kind="issue_draft")])) if x["kind"] == "approve"]

    assert [x["target"]["name"] for x in items] == ["p-hub"]


def test_r10_3_merge_request_goes_to_the_pm():
    assert names(data([merge_request()])) == ["p-hub"]
    assert names(data(lead_topic=[merge_request()])) == ["p-hub"]


def test_r10_4_tell_goes_to_the_lead():
    item = only(data(lead_topic=[tell()]))

    assert item["target"]["name"] == "p-design-lead"
    assert item["text"] == "board: PM からの連絡: #12 を先に(これはユーザーの承認ではない)"


def test_r10_5_tell_waits_for_the_lead():
    d = data(lead_topic=[tell()], leads=())

    [item] = find_row(compose.compose(d), "p", "_lead-design")["outbox"]
    assert item["state"] == "no_target" and due(d) == []


def test_r10_6_tell_is_delivered_once_when_the_lead_is_up():
    assert names(data(lead_topic=[tell()])) == ["p-design-lead"]
    done = rec("sent", 1, **{"for": "tell-1"}, to="lead", delivered=True, sent_at=NOW - 1)

    assert due(data(lead_topic=[tell(), done])) == []


def test_r10_7_revise_goes_to_the_child():
    revise = rec("revise", 5, draft_id="d1", text="題を短く", deliver_id="r-1")

    assert [(x["kind"], x["target"]["name"]) for x in due(data([pr_draft(), revise], child=True))] == [("revise", "p-12")]


def test_r10_8_an_answer_goes_to_the_asker():
    ask = rec("ask", 60, ask_id="a1", text="色は", options=[], recommend=None, session_id="sid-child", cwd=CHILD)
    answer = rec("answer", 5, ask_id="a1", answer="青", deliver_id="n-1")

    assert names(data([ask, answer], child=True)) == ["p-12"]


def report(text: str = "#12 を cross で上げる", ago: float = 60, **extra) -> dict:
    return rec("report", ago, text=text, **extra)


def test_r11_1_the_leads_report_goes_to_the_pm():
    item = only(data(lead_topic=[report()]))

    assert item["target"]["name"] == "p-hub"
    assert "#12 を cross で上げる" in item["text"] and "デザイン班のリーダー" in item["text"]


def test_r11_1_report_links_are_added():
    item = only(data(lead_topic=[report(links={"案": "https://example.invalid/a"})]))

    assert "https://example.invalid/a" in item["text"]


def test_r11_2_check_report_is_not_sent():
    assert due(data(lead_topic=[report(check=True)])) == []


def test_r11_3_the_leads_stuck_goes_to_the_pm():
    item = only(data(lead_topic=[stuck()]))

    assert item["target"]["name"] == "p-hub" and "デザイン班のリーダー" in item["text"]


def test_r11_4_the_leads_issue_draft_goes_to_the_pm():
    assert names(data(lead_topic=[issue_draft()])) == ["p-hub"]


def test_r11_5_the_leads_pr_draft_notice_goes_to_the_pm():
    assert names(data(lead_topic=[pr_draft()])) == ["p-hub"]


def test_r11_6_approval_of_it_goes_back_to_the_lead():
    items = [x for x in due(data(lead_topic=[pr_draft(), approve()])) if x["kind"] == "approve"]

    assert [x["target"]["name"] for x in items] == ["p-design-lead"]
    assert "flow merge-request <PR の URL> --topic _lead-design" in items[0]["text"]


def test_r11_7_reports_on_a_members_row_are_not_sent():
    assert due(data([report()], child=True)) == []
    assert due(data([report()])) == []


def _approval(merge: bool) -> str:
    [item] = [x for x in due(data([pr_draft(), approve(merge=merge)])) if x["kind"] == "approve"]
    return item["text"]


def test_r12_1_pr_draft_notice_text():
    text = only(data([pr_draft()]))["text"]

    assert "#12" in text and "PR 案" in text


def test_r12_2_approval_to_merge():
    text = _approval(True)

    assert "flow merge-request" in text and "--topic 12" in text and "自分ではマージしない" in text


def test_r12_3_approval_up_to_the_pr():
    text = _approval(False)

    assert "PR を作り" in text and "flow merge-request" not in text


def _stuck_text(scope: str | None, leads=("design",)) -> str:
    return only(data([stuck(scope)], leads=leads))["text"]


def test_r12_4_stuck_team():
    assert "班の中で解いて班員へ返して" in _stuck_text("team")


def test_r12_5_stuck_cross():
    text = _stuck_text("cross")

    assert "flow report" in text and "PM へ上げて" in text


def test_r12_6_stuck_user():
    text = _stuck_text("user")

    assert "写し" in text and "手は要らない" in text


def test_r12_7_stuck_without_kind():
    assert "仕分けて" in _stuck_text(None)


def test_r12_8_without_a_lead_the_pm_gets_the_same_text():
    item = only(data([pr_draft()], leads=()))

    assert (item["target"]["name"], item["text"]) == ("p-hub", PR_NOTICE)


def test_r12_9_stuck_kind_is_added_for_the_pm():
    assert _stuck_text("cross", leads=()) == "board: p #12 が詰まった: DB に入れない(種類: cross)"


def test_r12_10_stuck_without_kind_is_the_current_text_for_the_pm():
    assert _stuck_text(None, leads=()) == "board: p #12 が詰まった: DB に入れない"


def _merge_texts(*row) -> list[str]:
    return [x["text"] for x in due(data(list(row))) if x["kind"] == "merge_request"]


def _answered_draft(draft_id: str, merge: bool | None, ago: float = 300) -> list[dict]:
    lines = [pr_draft(draft_id, ago)]
    if merge is not None:  # 承認は届け終えた扱い(送るのはマージの依頼だけにする)
        lines += [approve(draft_id, merge, ago - 10),
                  rec("sent", ago - 20, **{"for": f"p-{draft_id}"}, to="lead", delivered=True, sent_at=NOW - ago + 20)]
    return lines


def test_r13_1_merge_approval():
    [text] = _merge_texts(*_answered_draft("d1", True), merge_request())

    assert "pull/9" in text and "承認(マージまで)" in text


def test_r13_2_approval_up_to_the_pr():
    [text] = _merge_texts(*_answered_draft("d1", False), merge_request())

    assert "承認(PR を作るまで。マージはユーザーに確かめる)" in text


def test_r13_3_no_approval():
    texts = _merge_texts(pr_draft(), merge_request())

    assert len(texts) == 1 and "承認の記録なし(「issue + 全自動」の issue でなければ、マージしない)" in texts[0]


def test_r13_4_only_the_last_pr_draft_counts():
    [text] = _merge_texts(*_answered_draft("d1", True), pr_draft("d2", 100), merge_request())

    assert "承認の記録なし" in text


def test_r13_5_the_same_pr_is_sent_once():
    items = [x for x in due(data([merge_request("9", "mr-1", 90), merge_request(rid="mr-2", ago=30)]))
             if x["kind"] == "merge_request"]

    assert [x["key"] for x in items] == ["merge:mr-2"]


def test_r13_6_different_prs_are_separate():
    other = merge_request("https://github.com/o/r/pull/10", "mr-2")

    assert len(_merge_texts(merge_request(), other)) == 2


def test_r14_1_delivered_to_the_lead_is_not_resent_to_the_pm():
    done = rec("sent", 1, **{"for": "notice:tr-1"}, to="lead", delivered=True, sent_at=NOW - 1)

    assert due(data([test_request(), done], leads=())) == []


def test_r14_2_tell_waits_while_the_lead_works():
    d = data(lead_topic=[tell()], lead_status="busy")

    [item] = find_row(compose.compose(d), "p", "_lead-design")["outbox"]
    assert item["state"] == "busy" and due(d) == []


def test_r14_3_merge_request_waits_while_the_pm_works():
    assert due(data([merge_request()], hub_status="busy")) == []


def test_r14_4_redeliver_off_stops_them():
    d = data([merge_request()], lead_topic=[tell()])

    assert due(d, auto=False) == [] and courier.plan(compose.compose(d), NOW, 120, auto=False) == []
    assert len(due(d)) == 2


def test_r14_5_approval_is_sent_while_the_lead_works():
    items = due(data([pr_draft(), approve()], lead_status="busy"))

    assert [(x["kind"], x["target"]["name"]) for x in items] == [("approve", "p-design-lead")]


def _pm_topic(**over) -> dict:
    """PM 自身の題材(issue でなく、班の記録も無い行)。"""
    ss = [session(n, "/work/p", minutes_ago=10) for n in ("p-hub", "p-dev-lead")]
    return inputs(projects={"p": CONF}, sessions=ss, **over)


def test_r9_the_pms_own_topic_is_not_routed_to_the_dev_lead():
    d = _pm_topic(records={("p", "chore-x"): [pr_draft(), approve()]})

    assert sorted((x["kind"], x["target"]["name"]) for x in due(d)) == [("approve", "p-hub")]
    assert names(_pm_topic(records={("p", "chore-x"): [pr_draft()]})) == ["p-hub"]


def test_r9_9_an_answer_on_the_pms_own_topic_goes_to_the_pm():
    d = _pm_topic(diagrams_dir="/data/diagrams", answer_files={"my-plan-round-1.json": NOW - 600},
                  grill={"topics": [grill_topic("my-plan", "answered", project="p")]})

    assert [a["target"]["name"] for a in _answered(d) if a["kind"] == "page"] == ["p-hub"]


def test_r9_a_numberless_topic_with_a_team_record_goes_to_that_lead():
    d = _pm_topic(records={("p", "chore-x"): [rec("team", 100, team="dev"), test_request()]})

    assert names(d) == ["p-dev-lead"]


def test_r10_5_tell_keeps_waiting_beyond_a_day():
    old = [tell(ago=90000)]

    [item] = find_row(compose.compose(data(lead_topic=old, leads=())), "p", "_lead-design")["outbox"]

    assert item["state"] == "no_target"
    assert names(data(lead_topic=old)) == ["p-design-lead"]


def test_a_broken_character_in_a_report_does_not_stop_the_board():
    """手で編集した記録などの孤立サロゲート 1 行で、合成の全体を落とさない(レビューの指摘)。"""
    import outbox

    lines = [{"ts": "2026-09-01T10:00:00", "kind": "report", "text": "a\ud800"}]

    [item] = outbox.items(lines, [], "p", "_lead-design", None)

    assert item["kind"] == "report_notice"

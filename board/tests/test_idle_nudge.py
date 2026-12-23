"""#55 手を止めた子への促し。例の ID は docs/test-cases/55-idle-child.md の R1 と R2。"""
from __future__ import annotations

import pytest

from samples import NOW, grill_topic, inputs, issue, pr, session, step, ts

import compose
import courier
from board_app import app_inputs

CONF = {"path": "/work/p", "hub": "p-hub"}
CHILD = "/work/p/.claude/worktrees/12-a"
NUDGE = ("board: 手を止めたままになっている。続けられるなら続けて。ユーザーの判断が要るなら flow ask で聞いて。"
         "PM やリーダーの作業が要るなら flow stuck で記録して")


def rec(kind: str, ago: float = 3600, **extra) -> dict:
    return {"ts": ts(NOW - ago), "kind": kind, **extra}


def data(row=(), idle_min: float = 40, child_status: str = "idle", pane: str | None = "❯ \n", leads=(),
         hub_status: str = "idle", team: str | None = None, waiting_for: str | None = None, prs=(),
         closed: bool = False, **over) -> dict:
    """共通の前提: 開発班の未完了の #12 の子 p-12 が idle(止まり 40 分)。答えを待つものも依頼もない。"""
    ss = [session("p-hub", "/work/p", status=hub_status, minutes_ago=10),
          session("p-12", CHILD, status=child_status, minutes_ago=idle_min, pane=pane, sid="sid-child",
                  waiting_for=waiting_for)]
    ss += [session(f"p-{t}-lead", "/work/p", minutes_ago=10) for t in leads]
    first = [step("implement", issue=12)] + ([rec("team", team=team)] if team else [])
    doc = issue(12, state="CLOSED" if closed else "OPEN")
    base = {"projects": {"p": CONF}, "gh": {"p": {"issues": [doc], "prs": list(prs)}},
            "records": {("p", "12"): [*first, *row]}, "sessions": ss}
    return inputs(**{**base, **over})


def planned(d: dict, auto: bool = True, now: float = NOW) -> list[dict]:
    return courier.plan(compose.compose(d), now, 120, auto)


def nudges(d: dict, auto: bool = True) -> list[tuple[str, str]]:
    return [(x["target"]["name"], x["text"]) for x in planned(d, auto) if x["text"] == NUDGE]


def queued(d: dict) -> list[str]:
    """送るかどうかに関わらず、促しの項目がある行。"""
    board = compose.compose(d)
    return [r["topic"] for t in board["tabs"] for r in t["rows"]
            if any(x["kind"] == "idle_nudge" for x in r["outbox"])]


def test_r1_1_and_r2_1_an_idle_child_is_nudged():
    """R1-1 / R2-1: 宛先は子、文は全文一致。"""
    assert nudges(data()) == [("p-12", NUDGE)]


def test_r1_21_the_hub_and_the_lead_rows_are_not_nudged():
    """R1-21。"""
    ss = [session("p-hub", "/work/p", minutes_ago=40), session("p-design-lead", "/work/p", minutes_ago=40)]
    d = inputs(projects={"p": CONF}, sessions=ss,
               records={("p", "_lead-design"): [rec("report", text="待つ")], ("p", "_hub"): [rec("report", text="待つ")]})

    assert nudges(d) == []


def test_r1_2_a_done_row_is_not_looked_at():
    """R1-2。"""
    d = data(closed=True, records={("p", "12"): [step("implement", issue=12), step("done", issue=12)]})

    assert nudges(d) == []


def test_r1_4_a_permission_prompt_is_not_nudged():
    """R1-4。"""
    assert nudges(data(pane=" Do you want to proceed?\n ❯ 1. Yes\n   2. No\n")) == []


def test_r1_5_a_claude_code_notice_is_not_nudged():
    """R1-5。"""
    notice = "  Teach auto mode about your environment?\n  ❯ 1. Yes\n    2. No\n    3. Don't show again\n"

    assert nudges(data(pane=notice)) == []


def test_r1_3_a_working_child_is_not_nudged():
    """R1-3。"""
    d = data(child_status="busy")

    assert nudges(d) == [] and queued(d) == []


def test_r1_6_a_waiting_sheet_is_not_nudged():
    """R1-6。"""
    sheets = {"topics": [grill_topic("p-12", project="p", issue=12)]}

    assert nudges(data(grill=sheets)) == []


def test_r1_7_an_unanswered_ask_is_not_nudged():
    """R1-7。"""
    assert nudges(data([rec("ask", ask_id="a1", text="色は", options=[])])) == []


def test_r1_8_a_pr_draft_waiting_for_approval_is_not_nudged():
    """R1-8。"""
    assert nudges(data([rec("pr_draft", draft_id="d1", title="feat: x", body="本文")])) == []


def test_r1_9_a_team_stuck_is_also_waiting():
    """R1-9。"""
    assert nudges(data([rec("stuck", stuck_id="s1", text="DB に入れない", scope="team")])) == []


def test_r1_10_waiting_for_test_cases_is_not_nudged():
    """R1-10。"""
    assert nudges(data([rec("test_request", request_id="tr-1", spec="docs/specs/x.md")])) == []


def test_r1_11_a_later_stage_means_it_is_not_waiting():
    """R1-11。"""
    d = data([rec("test_request", request_id="tr-1", spec="docs/specs/x.md"), rec("step", stage="implement")])
    sent = rec("sent", **{"for": "notice:tr-1"}, to="hub", delivered=True, sent_at=NOW - 3000)
    d["records"][("p", "12")].append(sent)

    assert nudges(d) == [("p-12", NUDGE)]


def draft_and(reply: str, **extra) -> list[dict]:
    """PR 案と、ユーザーの返事(届け終えた扱い)。"""
    return [rec("pr_draft", 3600, draft_id="d1", title="feat: x", body="本文"),
            rec(reply, 3500, draft_id="d1", deliver_id="p-1", **extra),
            rec("sent", 3400, **{"for": "p-1"}, to="session", delivered=True, sent_at=NOW - 3400)]


def test_r1_12_an_approved_pr_draft_is_not_nudged():
    """R1-12。"""
    assert nudges(data(draft_and("approve", draft_kind="pr_draft", merge=False))) == []


def test_r1_13_an_open_pr_is_not_nudged():
    """R1-13。"""
    assert nudges(data(prs=[pr(9, "12-a")])) == []


def test_r1_14_a_draft_sent_back_is_the_childs_turn():
    """R1-14。"""
    assert nudges(data(draft_and("revise", text="題を短く"))) == [("p-12", NUDGE)]


def test_r1_15_an_answer_newer_than_the_stop_is_left_to_the_resend():
    """R1-15。"""
    d = data(grill={"topics": [grill_topic("p-12", "answered", project="p", issue=12)]},
             answer_files={"p-12-round-1.json": NOW - 600}, diagrams_dir="/data/diagrams")

    assert nudges(d) == []


def tail(*lines: str) -> str:
    return "\n".join([*lines, "❯ "]) + "\n"


def test_r1_16_background_work_is_not_nudged():
    """R1-16。"""
    assert nudges(data(pane=tail("● 待つ", "  1 shell still running"))) == []


@pytest.mark.parametrize("shown", ["2 agents still running", "1 monitor", "3 tasks"])
def test_r1_17_other_background_work_is_the_same(shown: str):
    """R1-17。"""
    assert nudges(data(pane=tail(f"  {shown}"))) == []


def test_r1_18_a_finished_command_does_not_count():
    """R1-18。"""
    assert nudges(data(pane=tail("● Ran 1 shell command"))) == [("p-12", NUDGE)]


def test_r1_19_lines_above_the_last_eight_are_not_read():
    """R1-19: 空行を除いた末尾から 9 行目。"""
    below = [f"  行 {i}" for i in range(7)]

    assert nudges(data(pane=tail("  1 shell still running", "", *below, ""))) == [("p-12", NUDGE)]


def test_r1_20_an_unreadable_pane_means_no_background_work():
    """R1-20。"""
    assert nudges(data(pane=None)) == [("p-12", NUDGE)]


@pytest.mark.parametrize("shown", ["  ⏵⏵ auto mode on · 2 background tasks · ↓ to manage", "  1 background task"])
def test_background_tasks_as_really_shown(shown: str):
    """凍結の外: 実物の表示(数と名詞の間に background が入る)。"""
    assert nudges(data(pane=f"❯ \n{shown}\n")) == []


def test_a_todo_list_heading_is_not_background_work():
    """凍結の外: やることの一覧の見出しは、裏の仕事ではない。"""
    assert nudges(data(pane=tail("  5 tasks (2 done, 3 open)"))) == [("p-12", NUDGE)]


def test_r2_2_exactly_thirty_minutes_is_enough():
    """R2-2。"""
    assert nudges(data(idle_min=30)) == [("p-12", NUDGE)]


def test_r2_3_under_thirty_minutes_is_not():
    """R2-3: 29 分 59 秒。"""
    assert nudges(data(idle_min=30 - 1 / 60)) == []


def delivered_nudge(ago: float, idle_min: float, ok: bool = True) -> dict:
    """ago 秒前に送った促しの記録(止まりは idle_min 分前から)。"""
    since = int(NOW - idle_min * 60)
    return rec("sent", ago, **{"for": f"idle:{since}"}, to="session", delivered=ok, sent_at=NOW - ago)


def test_r2_4_one_nudge_per_stop():
    """R2-4。"""
    d = data([delivered_nudge(300, 40)])

    assert nudges(d) == [] and queued(d) == []


def with_settings(env: dict, conf: dict, idle_min: float = 11) -> dict:
    return data(idle_min=idle_min, idle_wait=courier.idle_wait(env, conf))


def test_r2_5_the_environment_variable_comes_first():
    """R2-5。"""
    assert nudges(with_settings({"BOARD_IDLE_WAIT": "600"}, {"idle_wait": 3600})) == [("p-12", NUDGE)]


def test_r2_6_the_setting_is_used():
    """R2-6。"""
    assert nudges(with_settings({}, {"idle_wait": 600})) == [("p-12", NUDGE)]


def test_r2_7_a_non_number_falls_back_to_the_default():
    """R2-7。"""
    assert nudges(with_settings({"BOARD_IDLE_WAIT": "abc"}, {})) == []


@pytest.mark.parametrize("value", [0, -5])
def test_r2_8_zero_or_less_falls_back_to_the_default(value: int):
    """R2-8。"""
    assert nudges(with_settings({}, {"idle_wait": value})) == []


def test_r2_9_no_auto_send_no_nudge():
    """R2-9: BOARD_REDELIVER=0。"""
    on, _, _ = courier.settings({"BOARD_REDELIVER": "0"}, {})

    assert nudges(data(), auto=on) == []


def test_r2_10_an_undelivered_nudge_is_sent_again_after_a_while():
    """R2-10: 今の送り直しの間隔(最初は 30 秒)。"""
    assert nudges(data([delivered_nudge(10, 40, ok=False)])) == []
    assert nudges(data([delivered_nudge(60, 40, ok=False)])) == [("p-12", NUDGE)]


def test_the_apps_setting_reaches_compose(app):
    """R2-5 / R2-6 の配線: 起動時に読んだ時間が、合成の材料に入る。"""
    app.idle_wait = 600.0

    assert app_inputs(app)["idle_wait"] == 600.0


@pytest.mark.parametrize("row", [
    [rec("ask", 7000, ask_id="a1", text="色は", options=[]), rec("answer", 1, ask_id="a1", answer="青", deliver_id="n-1")],
    [rec("instruct", 1, text="続けて", deliver_id="n-2")],
    [rec("pr_draft", 7000, draft_id="d1", title="x", body="本文"),
     rec("revise", 1, draft_id="d1", text="題を短く", deliver_id="n-3")],
], ids=["answer", "instruct", "revise"])
def test_no_nudge_right_after_the_user_acted(row: list[dict]):
    """仕様 1「届いたばかりの回答が無い」: 止まりより後のユーザーの操作は、その配達に任せる。"""
    d = data(row, idle_min=120)

    assert nudges(d) == [] and queued(d) == []


# ---- 凍結の外: コードレビューで見つかったもの ----

def test_a_child_stopped_for_more_than_a_day_is_still_nudged():
    """1 日より長く止まった子ほど見つけたい。古い記録の期限(24 時間)で落とさない。"""
    assert nudges(data(idle_min=26 * 60)) == [("p-12", NUDGE)]


def test_an_approved_issue_draft_does_not_hide_the_child():
    """issue 案の承認は PM へ届き、子へは何も届かないので、子を対象に戻す。"""
    row = [rec("issue_draft", 2300, draft_id="d1", title="x", body="本文"),
           rec("approve", 2000, draft_id="d1", draft_kind="issue_draft", deliver_id="p-1")]

    assert nudges(data(row)) == [("p-12", NUDGE)]


@pytest.mark.parametrize("shown", ["● 2 agents finished", "● Completed 3 tasks", "  残りは 3 tasks です"])
def test_words_about_finished_work_are_not_background_work(shown: str):
    assert nudges(data(pane=tail(shown))) == [("p-12", NUDGE)]


def test_no_nudge_while_another_session_works_in_the_same_worktree():
    d = data()
    other = session("p-12b", CHILD, status="busy", minutes_ago=60, sid="sid-other")

    assert nudges({**d, "sessions": [*d["sessions"], other]}) == []


def test_a_session_without_an_issue_or_records_is_not_a_child():
    """隣のフォルダで開いた、ユーザー自身のセッション。"""
    d = data(records={}, gh={}, sessions=[session("p-hub", "/work/p", minutes_ago=10),
                                         session("mine", "/work/p-docs", minutes_ago=40)])

    assert nudges(d) == [] and queued(d) == []

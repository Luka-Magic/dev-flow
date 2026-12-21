"""PM への知らせ(R1)と、異常の知らせはどこへも送らないこと(R6)。"""
from __future__ import annotations

from samples import NOW, check, child, find_row, five, grill_topic, inputs, issue, session, silent, step, ts, with_pr

import compose
import outbox

CHILD = "/work/demo/.claude/worktrees/7-export"
TAIL = "。要件と照らした結果も flow report で行に書いて(手順: ~/.claude/skills/dev-flow/parallel/requirements.md)"


def _notices(*lines: dict) -> list[dict]:
    data = inputs(records={("demo", "7"): [step("implement", issue=7), *lines]},
                  gh={"demo": {"issues": [issue(7)], "prs": []}},
                  sessions=[session("demo-7", CHILD, minutes_ago=10),
                            session("demo_hub", "/work/demo", minutes_ago=10)])
    return outbox.due(compose.compose(data))


def _draft(kind: str) -> dict:
    return {"ts": ts(NOW - 60), "kind": kind, "draft_id": "d1", "title": "feat: x", "body": "", "issue": 7}


def test_r1_1_pr_draft_notice_asks_to_check_against_the_requirements():
    [got] = _notices(_draft("pr_draft"))

    assert (got["kind"], got["text"]) == ("draft_notice", f"board: demo #7 の PR 案が出た。確かめて{TAIL}")


def test_r1_2_issue_draft_notice_has_the_same_request():
    [got] = _notices(_draft("issue_draft"))

    assert got["text"] == f"board: demo #7 の issue 案が出た。確かめて{TAIL}"


def test_r1_3_the_notice_goes_to_the_hub_once():
    got = _notices(_draft("pr_draft"))

    assert [(x["kind"], x["target"]["name"]) for x in got] == [("draft_notice", "demo_hub")]


def test_r1_5_other_notices_keep_their_text():
    stuck = {"ts": ts(NOW - 60), "kind": "stuck", "text": "DB に入れない", "stuck_id": "s1"}
    asked = {"ts": ts(NOW - 60), "kind": "test_request", "request_id": "t1", "spec": "docs/specs/x.md",
             "worktree": CHILD, "issue": 7}

    got = {x["kind"]: x["text"] for x in _notices(stuck, asked)}

    assert got == {
        "stuck_notice": "board: demo #7 が詰まった: DB に入れない",
        "test_request_notice": (
            "board: demo #7 の仕様ができた。ルールと例を書いて凍結して(test-review スキル)。"
            f"作業ツリー: {CHILD} / spec: docs/specs/x.md。"
            "凍結は ~/.claude/skills/dev-flow/parallel/freeze-cases.sh で行い、終わったら子へ SendMessage で知らせる"),
    }


def _outboxes(data: dict) -> tuple[list, list]:
    """#5 の行と hub の行の配達するもの。"""
    board = compose.compose(data)
    return find_row(board, "demo", "5")["outbox"], board["tabs"][0]["hub"]["row"]["outbox"]


def _hub() -> dict:
    return session("demo_hub", "/work/demo", minutes_ago=10)


def test_r6_1_a_stall_is_not_sent():
    ss = [child(), _hub()]
    before = _outboxes(five(sessions=ss, activity=silent(60)))
    after = _outboxes(five(sessions=ss, activity=silent(12 * 60)))

    assert after == before == ([], [])


def test_r6_2_red_ci_is_not_sent():
    ss = [child(status="idle"), _hub()]
    before = _outboxes(with_pr(check("SUCCESS", 45 * 60), sessions=ss))
    after = _outboxes(with_pr(check("FAILURE", 45 * 60), sessions=ss))

    assert after == before == ([], [])


def test_r6_3_a_long_wait_is_not_sent():
    def data(age: float) -> dict:
        sheet = {**grill_topic("demo-5-export", issue=5), "updated_at": ts(NOW - age)}
        return five(grill={"topics": [sheet]}, sessions=[child(status="idle"), _hub()])

    assert _outboxes(data(4 * 3600)) == _outboxes(data(60)) == ([], [])

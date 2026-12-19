"""完了より前に出た案(PR 案・issue 案)は、承認を通さずにマージされたものとして、もう待たない。
完了のあとに出た案は待つ(行を進行中へ戻す)。"""
from __future__ import annotations

from samples import find_row, inputs, issue, pr, step

import compose


def pr_draft(draft_id: str, ts: str) -> dict:
    return {"ts": ts, "kind": "pr_draft", "draft_id": draft_id, "title": "fix: 直す", "body": "本文"}


def row_of(lines: list[dict], issue_state: str = "OPEN", prs: list | None = None) -> dict:
    data = inputs(records={("demo", "69"): lines},
                  gh={"demo": {"issues": [issue(69, "直す", state=issue_state)], "prs": prs or []}})
    return find_row(compose.compose(data), "demo", "69")


def test_draft_before_the_done_step_is_not_waiting():
    row = row_of([step("implement", issue=69), pr_draft("d1", "2026-09-01T11:00:00"),
                  step("done", ts="2026-09-01T12:00:00", issue=69)], issue_state="CLOSED")

    assert (row["stage"], row["status"], row["waiting"], row["drafts"]) == ("done", "done", [], [])


def test_draft_on_an_issue_closed_on_github_is_not_waiting():
    row = row_of([step("implement", issue=69), pr_draft("d1", "2026-09-01T11:00:00")], issue_state="CLOSED",
                 prs=[pr(78, "69-fix", state="MERGED", body="closes #69")])

    assert (row["stage"], row["status"], row["drafts"]) == ("done", "done", [])


def test_draft_after_the_done_step_still_waits():
    row = row_of([step("done", ts="2026-09-01T10:00:00", issue=69), pr_draft("d2", "2026-09-01T11:00:00")],
                 issue_state="CLOSED")

    assert (row["stage"], row["status"]) == ("done", "active")
    assert [d["draft_id"] for d in row["drafts"]] == ["d2"]


def test_draft_on_an_open_topic_still_waits():
    row = row_of([step("implement", issue=69), pr_draft("d1", "2026-09-01T11:00:00")])

    assert [d["draft_id"] for d in row["drafts"]] == ["d1"]


def issue_draft(draft_id: str, ts: str) -> dict:
    return {**pr_draft(draft_id, ts), "kind": "issue_draft"}


def test_issue_draft_before_the_done_step_is_not_waiting_too():
    row = row_of([issue_draft("d1", "2026-09-01T11:00:00"), step("done", ts="2026-09-01T12:00:00", issue=69)])

    assert (row["status"], row["drafts"]) == ("done", [])


def test_draft_in_the_same_second_as_the_done_step_counts_as_before():
    row = row_of([pr_draft("d1", "2026-09-01T12:00:00"), step("done", ts="2026-09-01T12:00:00", issue=69)])

    assert row["drafts"] == []


def test_draft_with_an_unreadable_time_keeps_waiting():
    row = row_of([pr_draft("d1", "きのう"), step("done", ts="2026-09-01T12:00:00", issue=69)])

    assert (row["status"], [d["draft_id"] for d in row["drafts"]]) == ("active", ["d1"])


def test_on_github_only_drafts_before_the_merge_are_settled():
    merged = {**pr(78, "69-fix", state="MERGED", body="closes #69"), "mergedAt": "2026-09-05T12:00:00Z"}
    row = row_of([step("implement", issue=69), pr_draft("d1", "2026-09-01T11:00:00"),
                  pr_draft("d2", "2026-09-09T11:00:00")], issue_state="CLOSED", prs=[merged])

    assert (row["stage"], row["status"], [d["draft_id"] for d in row["drafts"]]) == ("done", "active", ["d2"])


def test_on_github_the_issue_close_time_counts_too():
    data = inputs(records={("demo", "69"): [step("implement", issue=69), pr_draft("d1", "2026-09-01T11:00:00")]},
                  gh={"demo": {"issues": [{**issue(69, "直す", state="CLOSED"), "closedAt": "2026-09-05T12:00:00Z"}],
                               "prs": []}})

    assert find_row(compose.compose(data), "demo", "69")["drafts"] == []

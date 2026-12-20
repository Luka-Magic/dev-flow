"""flow test-request: 子が仕様を書き終えたら記録し、board の配達係が hub へ「ルールと例を書いて」と 1 回知らせる。"""
from __future__ import annotations

import time
from pathlib import Path

from samples import NOW, inputs, issue, session, step

import compose
import detail
import flow
import outbox
import records

CHILD = "/work/demo/.claude/worktrees/7-export"


def _ts(epoch: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(epoch))


def _request(rid="tr-aaaa1111", at=NOW - 60) -> dict:
    return {"ts": _ts(at), "kind": "test_request", "request_id": rid, "spec": "docs/specs/7-export.md",
            "worktree": CHILD, "issue": 7}


def _data(lines, hub_status="idle", hub_lines=()) -> dict:
    ss = [session("demo-7", CHILD, status="idle", minutes_ago=10),
          session("demo_hub", "/work/demo", status=hub_status, minutes_ago=10)]
    return inputs(projects={"demo": {"hub": "demo_hub", "path": "/work/demo", "wrapper": "/opt/bin/demo-parallel.sh"}},
                  records={("demo", "7"): [step("test_review", issue=7), *lines], ("demo", "_hub"): list(hub_lines)},
                  gh={"demo": {"issues": [issue(7)], "prs": []}}, sessions=ss)


def _due(data) -> list[tuple]:
    return [(x["kind"], x["target"]["name"], x["text"]) for x in outbox.due(compose.compose(data), True)]


def test_flow_records_the_spec_and_the_worktree(board_root: Path):
    code = flow.main(["test-request", "docs/specs/7-export.md", "--project", "demo", "--topic", "7"],
                     cwd=Path(CHILD))

    assert code == 0
    [entry] = records.read(board_root, "demo", "7")
    assert entry["kind"] == "test_request"
    assert entry["spec"] == "docs/specs/7-export.md"
    assert entry["worktree"] == CHILD
    assert entry["request_id"].startswith("tr-")


def test_the_hub_is_told_once_to_write_rules_and_examples():
    [(kind, to, text)] = _due(_data([_request()]))

    assert (kind, to) == ("test_request_notice", "demo_hub")
    assert text.startswith("board: demo #7 の仕様ができた。ルールと例を書いて")
    assert CHILD in text and "docs/specs/7-export.md" in text and "freeze-cases.sh" in text
    delivered = {"ts": _ts(NOW - 5), "kind": "sent", "for": "notice:tr-aaaa1111", "to": "hub", "text": "…",
                 "sent_at": NOW - 5, "delivered": True, "via": "courier", "error": None}
    assert _due(_data([_request(), delivered])) == []


def test_the_notice_waits_while_the_hub_works():
    assert _due(_data([_request()], hub_status="busy")) == []


def test_the_history_shows_the_request():
    assert detail.history_text(_request()) == "テストケースを頼んだ: docs/specs/7-export.md"


def test_only_the_newest_request_for_the_same_spec_is_sent():
    lines = [_request("tr-old1", NOW - 300), _request("tr-old2", NOW - 290), _request("tr-new", NOW - 60)]

    got = outbox.items(lines, [], "demo", "7", 7)
    assert [x["key"] for x in got if x["kind"] == "test_request_notice"] == ["notice:tr-new"]
    assert len(_due(_data(lines))) == 1


def test_requests_for_different_specs_are_each_sent():
    other = {**_request("tr-b", NOW - 30), "spec": "docs/specs/7-import.md"}

    got = outbox.items([_request("tr-a", NOW - 60), other], [], "demo", "7", 7)
    assert sorted(x["key"] for x in got if x["kind"] == "test_request_notice") == ["notice:tr-a", "notice:tr-b"]

"""GitHub の親子(sub-issue): issue の一覧に親の番号を足す。問い合わせが失敗しても一覧は返す。"""
from __future__ import annotations

import collect


def fake_runner(args, cwd):
    return [{"number": 1, "title": "仕様"}, {"number": 2, "title": "子"}] if args[0] == "issue" else []


def test_issues_get_their_parent_number_without_changing_the_rest(tmp_path):
    doc = collect.gh_lists({"path": str(tmp_path)}, runner=fake_runner, parents=lambda conf: {2: 1})

    assert doc["issues"] == [{"number": 1, "title": "仕様"}, {"number": 2, "title": "子", "parent": 1}]


def test_parent_query_failure_leaves_no_parents():
    def broken(args, cwd):
        raise RuntimeError("gh が失敗した")

    assert collect.gh_parents({"repo": "o/r"}, runner=broken) == {}


def test_parent_query_reads_sub_issue_links():
    doc = {"data": {"repository": {"issues": {"nodes": [{"number": 2, "parent": {"number": 1}},
                                                         {"number": 1, "parent": None}]}}}}
    seen = []

    def runner(args, cwd):
        seen.append(args)
        return doc

    assert collect.gh_parents({"repo": "o/r"}, runner=runner) == {2: 1}
    assert seen[0][:2] == ["api", "graphql"] and "o=o" in seen[0] and "n=r" in seen[0]

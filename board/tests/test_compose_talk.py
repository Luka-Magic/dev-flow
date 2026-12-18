"""行のセッションの発言: 最新を枠で読み、画面から送った指示と時刻の順に並べる。報告が無い行は発言の 1 行目を淡く。
CI の状態を PR のリンクに添える。"""
from __future__ import annotations

import time

from samples import NOW, find_row, inputs, issue, pr, report, session, step

import compose

CHILD = "/work/demo/.claude/worktrees/7-export"


def _ts(epoch: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(epoch))


def _data(lines=(), said=None, hub_said=None, prs=()) -> dict:
    return inputs(records={("demo", "7"): [step("implement", issue=7), *lines]},
                  gh={"demo": {"issues": [issue(7)], "prs": list(prs)}},
                  sessions=[session("demo-7", CHILD, minutes_ago=2), session("demo_hub", "/work/demo")],
                  transcripts={"sid-demo-7": said or [], "sid-demo_hub": hub_said or []})


def test_utterances_and_instructions_are_in_time_order():
    said = [{"at": NOW - 300, "text": "計画を読みます"}, {"at": NOW - 60, "text": "直しました。\n\n- テスト 3 件"}]
    sent = {"ts": _ts(NOW - 120), "kind": "instruct", "deliver_id": "i-1", "text": "テストを先に"}

    row = find_row(compose.compose(_data([sent], said)), "demo", "7")

    assert [(t["who"], t["text"]) for t in row["talk"]] == [
        ("session", "計画を読みます"), ("you", "テストを先に"), ("session", "直しました。\n\n- テスト 3 件")]


def test_without_a_report_the_first_line_of_the_latest_utterance_is_shown():
    said = [{"at": NOW - 60, "text": "\n## どちらにしますか\n\n案は 2 つ"}]

    quiet = find_row(compose.compose(_data((), said)), "demo", "7")
    reported = find_row(compose.compose(_data([report("計画を出した")], said)), "demo", "7")

    assert (quiet["latest"], quiet["said"]) == (None, "どちらにしますか")
    assert reported["said"] is None


def test_the_hub_row_reads_the_hubs_own_utterances():
    board = compose.compose(_data(hub_said=[{"at": NOW - 30, "text": "次は #8 にしますか?"}]))

    hub_row = board["tabs"][0]["hub"]["row"]
    assert [t["text"] for t in hub_row["talk"]] == ["次は #8 にしますか?"]


def test_pr_link_shows_the_ci_state():
    checks = {"passed": [{"status": "COMPLETED", "conclusion": "SUCCESS"}],
              "failed": [{"status": "COMPLETED", "conclusion": "SUCCESS"}, {"status": "COMPLETED", "conclusion": "FAILURE"}],
              "running": [{"status": "IN_PROGRESS", "conclusion": ""}, {"state": "SUCCESS"}]}
    for want, rollup in checks.items():
        p = {**pr(70, "7-export", body="Closes #7"), "statusCheckRollup": rollup}

        row = find_row(compose.compose(_data(prs=[p])), "demo", "7")

        assert next(lk for lk in row["links"] if lk["label"] == "PR")["ci"] == want
    plain = find_row(compose.compose(_data(prs=[pr(70, "7-export", body="Closes #7")])), "demo", "7")
    assert next(lk for lk in plain["links"] if lk["label"] == "PR")["ci"] is None


def test_reply_to_a_sent_instruction_is_in_the_report_history():
    import detail
    import time as _t
    sent_at = _t.mktime(_t.strptime("2026-09-01T11:00:00", "%Y-%m-%dT%H:%M:%S"))
    lines = [{"ts": "2026-09-01T11:00:00", "kind": "instruct", "deliver_id": "i-1", "text": "素材の場所は?"}]
    said = [{"at": sent_at - 60, "text": "前の話"}, {"at": sent_at + 60, "text": "## 場所\n- out/ の下です"},
            {"at": sent_at + 3600, "text": "30 分より後の話"}]

    history = detail.history(lines, said)

    assert [h["text"] for h in history if h["kind"] == "reply"] == ["返事: 場所"]
    assert history[0]["kind"] == "reply"  # 新しい順(返事は指示より後)

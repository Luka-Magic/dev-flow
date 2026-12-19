"""テストの合図(row["test"]): 会話記録の Bash からテストのコマンドを見つけ、最後の結果を出す(activity.py)。"""
from __future__ import annotations

import json
from datetime import datetime, timezone

import activity
from test_activity import prompt, ts, use


def lines(*docs: dict) -> list[str]:
    return [json.dumps(d, ensure_ascii=False) for d in docs]


def iso(m: int) -> str:
    return datetime.fromisoformat(ts(m)).astimezone(timezone.utc).isoformat()


def done(tid: str, m: int, error: bool = False) -> dict:
    block = {"type": "tool_result", "tool_use_id": tid, "content": "Exit code 1" if error else "ok"}
    if error:
        block["is_error"] = True
    return {"type": "user", "timestamp": ts(m), "message": {"content": [block]}}


def test_of(*docs: dict) -> dict | None:
    return activity.parse(lines(*docs))["test"]


def test_running_while_the_result_is_not_back():
    assert test_of(use("t1", "Bash", 1, command="uvx pytest -q board/tests")) == {"state": "running", "at": iso(1)}


def test_passed_and_failed_take_the_result_time():
    assert test_of(use("t1", "Bash", 1, command="npm test"), done("t1", 3)) == {"state": "passed", "at": iso(3)}
    assert test_of(use("t1", "Bash", 1, command="node --test web/test/*.test.mjs"),
                   done("t1", 4, error=True)) == {"state": "failed", "at": iso(4)}


def test_only_the_last_test_counts():
    got = test_of(use("t1", "Bash", 1, command="pytest"), done("t1", 2, error=True),
                  use("t2", "Bash", 5, command="cd x && python -m pytest tests/"), done("t2", 6))
    assert got == {"state": "passed", "at": iso(6)}


def test_other_commands_do_not_touch_the_signal():
    got = test_of(use("t1", "Bash", 1, command="pytest -q"), done("t1", 2),
                  use("t2", "Bash", 3, command="git status"), done("t2", 4, error=True),
                  use("t3", "Read", 5, file_path="/x/test_a.py"), done("t3", 6))
    assert got == {"state": "passed", "at": iso(2)}


def test_no_test_gives_none():
    assert test_of(use("t1", "Bash", 1, command="ls tests/"), done("t1", 2)) is None
    assert test_of(prompt("pytest を走らせて", 1)) is None


def test_command_detection():
    yes = ["pytest", "uvx pytest -q", "python3 -m pytest x", "uv run pytest", "npm test", "npm run test:unit",
           "pnpm test", "yarn test", "npx vitest run", "npx jest", "node --test a.mjs", "go test ./...",
           "cargo test", "bun test", "npx playwright test", "make test", "deno test"]
    no = ["ls tests", "cat test_a.py", "git commit -m 'add pytest'", "echo npm", "grep -r test .", "vim pytest.ini"]
    assert [c for c in yes if not activity.is_test_command(c)] == []
    assert [c for c in no if activity.is_test_command(c)] == []


def test_background_run_stays_running():
    got = test_of(use("t1", "Bash", 1, command="pytest", run_in_background=True), done("t1", 1))
    assert got == {"state": "running", "at": iso(1)}


def test_interrupted_run_is_dropped():
    assert test_of(use("t1", "Bash", 1, command="pytest"), prompt("やめて", 2)) is None


def test_cache_copies_the_signal(tmp_path):
    folder = tmp_path / activity.transcripts.folder_name("/w")
    folder.mkdir()
    (folder / "s1.jsonl").write_text("\n".join(lines(use("t1", "Bash", 1, command="pytest"), done("t1", 2))) + "\n")
    cache = activity.Cache(tmp_path)
    first = cache.get("/w", "s1")
    first["test"]["state"] = "x"
    assert cache.get("/w", "s1")["test"] == {"state": "passed", "at": iso(2)}


def test_the_row_carries_the_signal_of_its_session():
    from samples import NOW, find_row, inputs, issue, session, step

    import compose

    cwd = "/work/demo/.claude/worktrees/7-export"
    signal = {"state": "failed", "at": "2026-09-01T01:04:00+00:00"}
    base = dict(records={("demo", "7"): [step("implement", issue=7)]},
                gh={"demo": {"issues": [issue(7)], "prs": []}})
    data = inputs(sessions=[session("demo-7", cwd, status="busy")],
                  activity={"sid-demo-7": {"last_at": NOW, "turn_at": NOW - 60, "doing": None, "doing_tool": None,
                                           "received": [], "test": signal}}, **base)
    assert find_row(compose.compose(data), "demo", "7")["test"] == signal

    assert find_row(compose.compose(inputs(**base)), "demo", "7")["test"] is None

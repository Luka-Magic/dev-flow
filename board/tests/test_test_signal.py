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


def test_more_commands_are_found_and_non_runs_are_not():
    yes = ["uv run python -m pytest", ".venv/bin/pytest -q", "./node_modules/.bin/jest", "cd x\npytest -q",
           "make test-unit", "python -m unittest discover", "tox -e py312", "timeout 600 uvx pytest"]
    no = ["pytest --version", "pytest --collect-only -q", "pytest -h", "uv run --with pytest python x.py",
          "npx jest --listTests"]
    assert [c for c in yes if not activity.is_test_command(c)] == []
    assert [c for c in no if activity.is_test_command(c)] == []


def test_a_later_background_test_keeps_running_and_an_earlier_result_does_not_override_it():
    got = test_of(use("a", "Bash", 1, command="pytest"), use("b", "Bash", 2, command="npm test", run_in_background=True),
                  done("a", 3))
    assert got == {"state": "running", "at": iso(2)}


def test_parallel_tests_take_the_last_one():
    got = test_of(use("a", "Bash", 1, command="pytest"), use("b", "Bash", 1, command="node --test"),
                  done("a", 2, error=True), done("b", 3))
    assert got == {"state": "passed", "at": iso(3)}


def test_stopped_by_the_user_is_dropped_not_failed():
    stop = done("t1", 2, error=True)
    stop["message"]["content"][0]["content"] = "The user doesn't want to proceed with this tool use."
    assert test_of(use("t1", "Bash", 1, command="pytest"), stop, prompt("やめて", 3)) is None


def test_failure_in_the_output_counts_even_with_exit_zero():
    piped = done("t1", 2)
    piped["message"]["content"][0]["content"] = [{"type": "text", "text": "....F\n1 failed, 4 passed in 0.3s"}]
    assert test_of(use("t1", "Bash", 1, command="pytest -q | tail -3"), piped)["state"] == "failed"


def notice(tid: str, status: str, m: int, how: str = "enqueue") -> dict:
    text = (f"<task-notification>\n<task-id>b1</task-id>\n<tool-use-id>{tid}</tool-use-id>\n"
            f"<status>{status}</status>\n<summary>Background command done</summary>\n</task-notification>")
    if how == "enqueue":
        return {"type": "queue-operation", "operation": "enqueue", "timestamp": ts(m), "content": text}
    return {"type": "user", "timestamp": ts(m), "message": {"role": "user", "content": text}}


def test_background_run_ends_with_its_notification():
    bg = use("t1", "Bash", 1, command="uvx pytest -q", run_in_background=True)
    assert test_of(bg, done("t1", 1), notice("t1", "completed", 4)) == {"state": "passed", "at": iso(4)}
    assert test_of(bg, done("t1", 1), notice("t1", "failed", 5, how="user")) == {"state": "failed", "at": iso(5)}
    assert test_of(bg, done("t1", 1), notice("t1", "killed", 5)) is None


def test_a_notification_for_another_command_does_not_touch_the_signal():
    bg = use("t1", "Bash", 1, command="uvx pytest -q", run_in_background=True)
    assert test_of(bg, done("t1", 1), notice("other", "failed", 3)) == {"state": "running", "at": iso(1)}
    later = use("t2", "Bash", 2, command="npm test")
    assert test_of(bg, later, done("t2", 3), notice("t1", "failed", 4)) == {"state": "passed", "at": iso(3)}

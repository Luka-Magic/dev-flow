"""check-pr.sh の「5 UI 確認」のテストが共有する World(一時フォルダに組んだ環境)。

HOME・回答・質問票のデータ・board の設定・gh はすべて一時フォルダに閉じる。
"""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

CHECK_PR = Path(__file__).resolve().parents[2] / "dev-flow" / "parallel" / "check-pr.sh"
MOCK_LINK = '<a href="/dev/mock/x#a">モック</a>'
GOOD_SHEET = {"kind": "ui-check", "rounds": [{"status": "answered", "questions": [
    {"id": "Q1", "title": "見た目", "body": MOCK_LINK}]}]}
NO_LINK_SHEET = {"kind": "ui-check", "rounds": [{"status": "answered", "questions": [
    {"id": "Q1", "title": "見た目", "body": "画像だけ"}]}]}
SYSTEM_PATH = "/usr/bin:/bin"


class World:
    def __init__(self, tmp: Path, folder: str = "app") -> None:
        self.tmp = tmp
        self.home = tmp / "home"
        self.answers = tmp / "d" / "answers"
        self.data_dir = tmp / "d" / "grill-data"
        self.fake_bin = tmp / "fake-bin"
        self.repo = tmp / folder
        self.config = tmp / "board-config.json"
        for d in (self.home, self.answers, self.data_dir, self.fake_bin, self.repo):
            d.mkdir(parents=True)
        self.git_env = {"PATH": SYSTEM_PATH, "HOME": str(self.home), "GIT_CONFIG_GLOBAL": "/dev/null",
                        "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
                        "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"}
        self.git("init", "-q", "-b", "main")
        self.git("commit", "-q", "--allow-empty", "-m", "base")
        self.git("branch", "feat")

    def git(self, *args: str) -> None:
        subprocess.run(["git", "-C", str(self.repo), *args], check=True, env=self.git_env, timeout=10)

    def answer(self, topic: str, depth: str | None = None, mtime: int | None = None,
               mock: bool = True) -> None:
        """回答を置く。題材名が ui- で始まるものには、既定でモックのある質問票のデータも置く(mock=False でなし)。"""
        path = self.answers / f"{topic}-round-1.json"
        answers = {"depth-ui": [depth]} if depth else {}
        path.write_text(json.dumps({"answers": answers}), encoding="utf-8")
        if mtime is not None:
            os.utime(path, (mtime, mtime))
        if mock and topic.startswith("ui-") and not (self.data_dir / f"{topic}.json").exists():
            self.data(topic, GOOD_SHEET)

    def data(self, topic: str, doc: dict | str, directory: Path | None = None) -> None:
        directory = directory or self.data_dir
        directory.mkdir(parents=True, exist_ok=True)
        if isinstance(doc, dict) and topic.startswith("ui-"):
            doc = {**GOOD_SHEET, **doc}  # ui- の回答のデータには、モックのある質問票の欄を足す
        text = doc if isinstance(doc, str) else json.dumps(doc)
        (directory / f"{topic}.json").write_text(text, encoding="utf-8")

    def wrapper(self, filename: str, root: str, project: str) -> None:
        (self.home / "bin").mkdir(exist_ok=True)
        (self.home / "bin" / filename).write_text(
            f'export PARALLEL_ROOT="{root}"\nexport PARALLEL_PROJECT="{project}"\n', encoding="utf-8")

    def fake(self, name: str, body: str) -> None:
        path = self.fake_bin / name
        path.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
        path.chmod(0o755)

    def run(self, issue: int = 37, labels: tuple[str, ...] = ("ui:detail",), root: Path | None = None,
            env: dict[str, str] | None = None, data_env: str | None = "default",
            script: Path | None = None) -> Result:
        self.fake("gh", "".join(f"echo '{label}'\n" for label in labels) or ":")
        # 呼び出し元の環境は引き継がない(PARALLEL_PROJECT などが混ざると結果が変わる)
        full = {**self.git_env, "PATH": f"{self.fake_bin}:{SYSTEM_PATH}", "CHECK_PR_BASE": "main",
                "ANSWERS_DIR": str(self.answers), "BOARD_CONFIG": str(self.config),
                "TEST_CASES_RECORD_DIR": str(self.tmp / "records"), "LANG": "C.UTF-8", **(env or {})}
        if data_env is not None:
            full["GRILL_DATA_DIR"] = str(self.data_dir) if data_env == "default" else data_env
        res = subprocess.run(["bash", str(script or CHECK_PR), str(root or self.repo), "feat", str(issue)],
                             capture_output=True, text=True, env=full, cwd=self.tmp, timeout=30)
        line = next((ln for ln in res.stdout.splitlines() if ln.startswith("5 UI 確認")), "")
        return Result(line, res.returncode, res.stdout, res.stderr)


class Result:
    def __init__(self, line: str, code: int, stdout: str, stderr: str) -> None:
        self.line, self.code, self.stdout, self.output = line, code, stdout, stdout + stderr

    def ok(self) -> str:
        assert "OK — " in self.line and self.code == 0, self.output
        return self.line

    def ng(self) -> str:
        assert "NG — " in self.line and self.code != 0, self.output
        return self.line

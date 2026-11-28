"""子を始めるときの slug を、issue の題から決める部品(差し替え可能)。

`claude -p` を道具なし(--tools "")で 1 回だけ動かし、英小文字とハイフンの 2〜4 語を 1 行で出させる。
セッションには送らない(保存もしない)。出てきた値は形を検査し、落ちたら決まった形(issue-<番号>)にする。
テストと見本では偽物を渡す。
"""
from __future__ import annotations

import os
import re
import subprocess
import tempfile
import threading
from collections.abc import Callable

from deliver import resolve_model

NAME_TIMEOUT = 60
NAME_PARALLEL = 2      # 同時に動かす問い合わせの上限(連打で claude -p が増えないように)
TITLE_MAX = 200
WORDS_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+){1,3}")
SLUG_MAX = 40
PROMPT = """次の GitHub issue の題から、git のブランチ名に使う短い英語の名前を作ってください。
決まり: 英小文字と数字の単語を 2〜4 個、ハイフンでつなぐ(例: column-width、sticky-header)。
答えは 1 行で、名前だけを書く。説明や引用符は書かない。道具は使わない。
題: {title}"""

Runner = Callable[..., subprocess.CompletedProcess]


def fallback_slug(issue: int) -> str:
    return f"issue-{issue}"


def check_slug(text: str) -> str | None:
    """出力の最後の行が決まった形なら、その名前。"""
    lines = [ln.strip().strip("`'\"").strip() for ln in (text or "").splitlines() if ln.strip()]
    last = lines[-1] if lines else ""
    return last if len(last) <= SLUG_MAX and WORDS_RE.fullmatch(last) else None


class Busy(Exception):
    """ほかの問い合わせの途中(押し直してもらう)。"""


class SlugNamer:
    def __init__(self, runner: Runner = subprocess.run, claude: str | None = None, model: str | None = None,
                 timeout: int = NAME_TIMEOUT):
        self.runner = runner
        self.claude = claude or os.environ.get("BOARD_CLAUDE", "claude")
        self.model = resolve_model(model)
        self.timeout = timeout
        self._slots = threading.BoundedSemaphore(NAME_PARALLEL)

    def command(self, title: str) -> list[str]:
        line = " ".join(str(title).split())[:TITLE_MAX]
        return [self.claude, "-p", PROMPT.format(title=line), f"--model={self.model}",
                "--tools", "", "--strict-mcp-config", "--no-session-persistence"]

    def name(self, issue: int, title: str) -> tuple[str, str]:
        """(slug, 出所)。出所は claude(問い合わせで決めた)か fallback(決まった形)。"""
        if not self._slots.acquire(blocking=False):
            raise Busy("ほかの名前を決めている途中。少し待って押し直す")
        try:
            res = self.runner(self.command(title), capture_output=True, text=True, timeout=self.timeout,
                              cwd=tempfile.gettempdir(), stdin=subprocess.DEVNULL)
        except (OSError, subprocess.TimeoutExpired):
            return fallback_slug(issue), "fallback"
        finally:
            self._slots.release()
        slug = check_slug(res.stdout) if res.returncode == 0 else None
        return (slug, "claude") if slug else (fallback_slug(issue), "fallback")

"""見本(demo.sh)用の起動の偽物。tmux もラッパーも動かさず、見本のセッション一覧にファイルを足すだけ。

  hub … 見本のセッション一覧に、その名前の生きているセッション(pid 1)を足す。表は「動いている」になる
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from start import HubPlan, Result


class DemoLauncher:
    def __init__(self, sessions_dir: Path, projects: dict[str, dict]):
        self.sessions_dir, self.projects = sessions_dir, projects

    def _proc_start(self) -> str:
        return Path("/proc/1/stat").read_text().rsplit(")", 1)[-1].split()[19]

    def _add_session(self, name: str, cwd: str) -> None:
        ms = int(time.time() * 1000)
        doc = {"pid": 1, "procStart": self._proc_start(), "sessionId": f"demo-started-{name}", "cwd": cwd,
               "name": name, "kind": "interactive", "status": "busy", "updatedAt": ms, "statusUpdatedAt": ms}
        self.sessions_dir.mkdir(parents=True, exist_ok=True)
        (self.sessions_dir / f"demo-started-{abs(hash(name))}.json").write_text(json.dumps(doc, ensure_ascii=False))

    def start_hub(self, plan: HubPlan) -> Result:
        name = plan.argv[plan.argv.index("--name") + 1]
        self._add_session(name, plan.cwd)
        return Result(True, 0, f"見本: tmux の {plan.session} に窓 {plan.window} を作ったことにした")


class DemoCourier:
    """見本(demo.sh)用の配達の偽物。実物のセッションへは送らず、見本の置き場所のファイルに書いて「届いた」と返す。"""

    def __init__(self, root: Path):
        self.log = root / "demo-delivered.jsonl"

    def send(self, target: str, text: str):
        from deliver import Result

        with self.log.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": time.time(), "to": target, "text": text}, ensure_ascii=False) + "\n")
        return Result(True, "courier", None)

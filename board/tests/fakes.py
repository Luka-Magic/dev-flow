"""配達の偽物(実物のセッションや tmux には触らない)。"""
from __future__ import annotations

from deliver import Result


class FakeCourier:
    def __init__(self, ok: bool, error: str = "宛先が見つからない"):
        self.ok, self.error, self.sent = ok, error, []

    def send(self, name: str, text: str) -> Result:
        self.sent.append((name, text))
        return Result(True, "courier", None) if self.ok else Result(False, None, self.error)


class FakeTmux:
    def __init__(self, pane: str = "> \n"):
        self.pane, self.sent = pane, []

    def pane_text(self, target: str) -> str:
        return self.pane

    def send(self, target: str, text: str) -> Result:
        self.sent.append((target, text))
        return Result(True, "tmux", None)


class FakeLauncher:
    """起動の偽物。呼ばれた段取りを貯め、決めた結果を返す(tmux もラッパーも動かさない)。"""

    def __init__(self, ok: bool = True, code: int = 0, output: str = ""):
        from start import Result

        self.result = Result(ok, code, output)
        self.hubs, self.children = [], []

    def start_hub(self, plan):
        self.hubs.append(plan)
        return self.result

    def start_child(self, plan):
        self.children.append(plan)
        return self.result


class FakeNamer:
    """名前決めの偽物(claude -p を動かさない)。呼ばれた (番号, 題) を貯める。"""

    def __init__(self, slug: str = "column-width", source: str = "claude", busy: bool = False):
        self.slug, self.source, self.busy, self.asked = slug, source, busy, []

    def name(self, issue: int, title: str) -> tuple[str, str]:
        import naming

        self.asked.append((issue, title))
        if self.busy:
            raise naming.Busy("ほかの名前を決めている途中。少し待って押し直す")
        return self.slug, self.source

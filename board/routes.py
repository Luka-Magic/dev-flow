"""issue 案の進め方(承認の 4 択)。画面のボタン・記録の route・hub への知らせの文を、ここで 1 つに決める。"""
from __future__ import annotations

# key → (画面と履歴の名前, hub への頼み方)
ROUTES: dict[str, tuple[str, str]] = {
    "direct": ("issue なし + 全自動",
               "issue は作らない。hub がその場で直して PR を作り、CI が通ったらマージまで進める"
               "(dev-flow の「その場で進める」)。マージしたら flow report で PR の URL を記録してください"),
    "auto": ("issue + 全自動",
             "記録の全文で issue を作り、ラベル ui:none を付けて子に任せる。子の PR 案は承認を待たずに PR を作り、"
             "CI が通ったらマージまで進める(PR 案は flow withdraw <draft_id> --reason 全自動 で閉じる)。"
             "flow report で issue と PR の URL を記録してください"),
    "ui": ("issue + UI 確認",
           "記録の全文で issue を作り、ラベル ui:detail を付ける。dev-flow どおり UI 確認(ui-check)を通して進め、"
           "PR 案はいつもどおり board の承認を待つ。flow report で issue の URL を記録してください"),
    "grill": ("issue + 質問票",
              "記録の全文で issue を作り、dev-flow どおり計画の質問票(grill)から進める。"
              "flow report で issue の URL を記録してください"),
}


def is_route(route: object) -> bool:
    """進め方のキーか(文字列以外は、辞書の in で TypeError にならないよう先に断る)。"""
    return isinstance(route, str) and route in ROUTES


def label(route: object) -> str | None:
    found = ROUTES.get(route) if isinstance(route, str) else None
    return found[0] if found else None


def instruction(route: object) -> str | None:
    found = ROUTES.get(route) if isinstance(route, str) else None
    return found[1] if found else None

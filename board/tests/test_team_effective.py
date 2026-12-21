"""R5: 効く数。開発は board → ラッパーの --max → slots_default → 5、ほかの班は board → 2。"""
from __future__ import annotations

from samples import inputs, issue, session

import compose

CONF = {"path": "/work/demo", "hub": "demo_hub", "wrapper": "/opt/bin/demo-parallel.sh"}


def _effective(conf_extra: dict | None = None, **over) -> dict:
    data = inputs(projects={"demo": {**CONF, **(conf_extra or {})}},
                  gh={"demo": {"issues": [issue(5)], "prs": []}},
                  sessions=[session("demo_hub", "/work/demo")], **over)
    teams_view = compose.compose(data)["tabs"][0]["hub"]["slots"]["teams"]
    return {t: v["effective"] for t, v in teams_view.items()}


def test_r5_1_dev_defaults_to_five():
    assert _effective()["dev"] == 5


def test_r5_2_other_teams_default_to_two():
    got = _effective()

    assert [got[t] for t in ("design", "research", "test", "docs")] == [2, 2, 2, 2]


def test_r5_3_wrapper_value_only_affects_dev():
    got = _effective(slots_default={"demo": 7})

    assert (got["dev"], got["design"]) == (7, 2)


def test_r5_4_board_value_is_strongest():
    got = _effective({"slots_default": 6}, slots={"demo": {"dev": 3, "design": 4}}, slots_default={"demo": 7})

    assert (got["dev"], got["design"]) == (3, 4)


def test_r5_5_slots_default_works_when_wrapper_unreadable():
    got = _effective({"slots_default": 6})

    assert (got["dev"], got["design"]) == (6, 2)

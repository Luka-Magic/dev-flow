"""#53 R5-16・R6-3・R6-4・R7-4: 配達係(courier)を通した Inbox の知らせ。配達は偽物。"""
from __future__ import annotations

import io
from pathlib import Path

import pytest
from fakes import FakeCourier, FakeTmux
from samples import closed_port
from test_inbox_notice import A, B9, material
from test_server import FakeCollector

import courier
import records
import server

pytestmark = pytest.mark.integration


def make_app(root: Path, **over) -> server.App:
    collector = FakeCollector(material(**over))
    collector.root = root
    return server.App(root=root, collector=collector, courier=FakeCourier(ok=True), tmux=FakeTmux(),
                      grill_url=f"http://127.0.0.1:{closed_port()}")


def test_r5_16_nothing_is_sent_when_auto_sending_is_off(board_root: Path):
    app = make_app(board_root)
    app.auto_send = courier.settings({"BOARD_REDELIVER": "0"}, {})[0]

    assert courier.tick(app) == []
    assert app.courier.sent == [] and records.read(board_root, "pa", "_hub") == []


def test_r6_3_the_delivered_notice_is_recorded(board_root: Path):
    app = make_app(board_root)

    courier.tick(app)

    [line] = records.read(board_root, "pa", "_hub")
    assert (line["kind"], line["redeliver"], line["delivered"], line["to"]) == ("sent", "inbox:A", True, "hub")
    assert courier.tick(app) == []


def test_r6_4_ids_are_joined_in_inbox_order(board_root: Path):
    app = make_app(board_root, cards=[{"id": "C"}, B9, A])

    courier.tick(app)

    [line] = records.read(board_root, "pa", "_hub")
    assert line["redeliver"] == "inbox:C,A"


def test_r7_4_the_dry_run_names_the_notice(board_root: Path):
    out = io.StringIO()

    courier.print_plan(make_app(board_root), wait_for_github=0, out=out)

    assert "Inbox の知らせ: 1 件" in out.getvalue()


def test_the_dry_run_tells_what_turning_auto_sending_on_would_add(board_root: Path):
    app, out = make_app(board_root), io.StringIO()
    app.auto_send = False

    courier.print_plan(app, wait_for_github=0, out=out)

    added = out.getvalue().split("自動の送りを入れたら足されるもの")[1]
    assert "Inbox の知らせ: 1 件" in added

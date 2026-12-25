"""An invented source of option trades that answers from a rule and remembers what it was asked."""

from __future__ import annotations

import shutil
import sys
from collections.abc import Callable, Mapping
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from types import MappingProxyType, SimpleNamespace

import pandas as pd

from crypto_quant.cli import data_cmds
from crypto_quant.licence import Licence
from crypto_quant.models import Batch, Download, Gap, GapReason, empty_frame
from crypto_quant.providers import registry
from tests.table_samples import filled_row

GB = 10**9
# What a user writes to allow Deribit, in the shipped profile.
ALLOWED = {"enabled = false": "enabled = true", 'accept_terms = ""': 'accept_terms = "2026-01-01"'}
DAY, HOUR = timedelta(days=1), timedelta(hours=1)
D0 = datetime(2026, 1, 5, tzinfo=UTC)
NOW = D0 + 400 * DAY

type Window = tuple[datetime, datetime]


def download(rows: int, start: datetime, scope: str = "BTC") -> Download:
    url = f"https://example.invalid/{scope}/{start:%Y%m%dT%H%M%S%f}"
    return Download(url, NOW, 1000 + rows, "0" * 64, "2026-01-01", rows)


def trade(scope: str, stamp: datetime) -> pd.DataFrame:
    """One trade whose id and price follow from its stamp."""
    return filled_row("trades").assign(
        venue="deribit",
        source="deribit:rest",
        instrument_id=f"deribit:option:{scope}-5JAN27-100000-C",
        venue_trade_id=f"{scope}-{stamp:%Y%m%d%H}",
        ts_raw=stamp,
        period_end=stamp,
        available_at=stamp,
        first_seen_at=NOW,
        retrieved_at=NOW,
        price=1.0 + stamp.day,
    )


class Tape:
    """Two trades a day, at 05:00 and 17:00, in each scope from its first day on.

    ``answer`` replaces what comes: it gets the scope and the window and gives a batch, None for the usual one, or
    raises.
    """

    name: str = "deribit"
    licences: Mapping[str, Licence] = {}

    def __init__(self, born: Mapping[str, datetime] | None = None) -> None:
        self.born = dict(born or {})
        self.now = NOW
        self.asked: list[tuple[str, datetime, datetime]] = []
        self.answer: Callable[[str, datetime, datetime], Batch | None] = lambda scope, start, end: None

    def trades(self, scope, start: datetime, end: datetime) -> Batch:
        self.asked.append((scope, start, end))
        batch = self.answer(scope, start, end) or self.usual(scope, start, end)
        return replace(batch, downloads=tuple(replace(one, retrieved_at=self.now) for one in batch.downloads))

    def usual(self, scope: str, start: datetime, end: datetime) -> Batch:
        first = start.replace(hour=0, minute=0, second=0, microsecond=0)
        stamps = [first + n * DAY + hour * HOUR for n in range((end - first) // DAY + 1) for hour in (5, 17)]
        rows = [trade(scope, stamp) for stamp in stamps if start <= stamp < end and stamp >= self.born.get(scope, D0)]
        if not rows:
            return Batch(empty_frame("trades"), (Gap(start, end, "empty", "no trade"),), (download(0, start, scope),))
        return Batch(pd.concat(rows), (), (download(len(rows), start, scope),))

    def windows(self, scope: str = "BTC") -> list[Window]:
        return [(start, end) for asked, start, end in self.asked if asked == scope]


def serve(monkeypatch, source: Tape, now: datetime, free: list[int]) -> list[object]:
    """Let the command line get this source for Deribit, at a clock that stands still, on a disk with this space.

    ``free`` is what the disk says it has, one after the other, the last one for ever. The list that is returned
    grows by one each time the source is built.
    """
    built: list[object] = []
    source.now = now

    def factory(table, env, limits):
        built.append(table)
        sys.stdout.write("code that prints\n")
        return source

    entry = replace(registry._BUILT_IN["deribit"], factory=factory)
    monkeypatch.setattr(registry, "_BUILT_IN", MappingProxyType({**registry._BUILT_IN, "deribit": entry}))
    monkeypatch.setattr(data_cmds, "SystemClock", lambda: SimpleNamespace(now=lambda: now))
    monkeypatch.setattr(shutil, "disk_usage", lambda path: SimpleNamespace(free=free.pop(0) if free[1:] else free[0]))
    return built


def failure(start: datetime, end: datetime, reason: GapReason = "error") -> Batch:
    """An answer without a row and with a gap for all of it."""
    return Batch(empty_frame("trades"), (Gap(start, end, reason, "status 500"),), (download(0, start),))

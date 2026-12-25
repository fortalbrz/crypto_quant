"""What a data provider is: one small protocol for each kind of data (design 7.1).

A method returns a ``Batch``. A recoverable failure is a ``Gap`` in it and a line of the log, not an exception.
``isinstance`` says which protocols an object follows; it looks at the names only, not at the signatures.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Protocol, Self, runtime_checkable

from crypto_quant.instruments import InstrumentSpec
from crypto_quant.licence import Licence
from crypto_quant.models import Batch

__all__ = [
    "AssetSource",
    "BarSource",
    "BookHistorySource",
    "BookSource",
    "FundingSource",
    "HttpLimits",
    "InstrumentSource",
    "OpenInterestSource",
    "OptionChainSource",
    "OptionHistorySource",
    "Probe",
    "SeriesSource",
    "Source",
    "StatusSource",
    "TradeSource",
]


@runtime_checkable
class Source(Protocol):
    """What every provider has."""

    name: str
    licences: Mapping[str, Licence]  # one for each family of endpoints, such as "archive" and "rest"


@runtime_checkable
class BarSource(Source, Protocol):
    """Bars: the table ``bars``."""

    def bars(self, spec: InstrumentSpec, price_type: str, interval: str, start: datetime, end: datetime) -> Batch: ...


@runtime_checkable
class FundingSource(Source, Protocol):
    """Funding of perpetuals: the table ``funding``."""

    def funding(self, spec: InstrumentSpec, start: datetime, end: datetime) -> Batch: ...


@runtime_checkable
class OpenInterestSource(Source, Protocol):
    """Open interest: the table ``open_interest``."""

    def open_interest(self, spec: InstrumentSpec, start: datetime, end: datetime) -> Batch: ...


@runtime_checkable
class OptionChainSource(Source, Protocol):
    """A live snapshot of the options of an asset: the table ``option_quotes``."""

    def option_chain(self, asset_id: str) -> Batch: ...


@runtime_checkable
class SeriesSource(Source, Protocol):
    """A series that belongs to no instrument: the table ``series``."""

    def series(self, series_id: str, start: datetime, end: datetime) -> Batch: ...


@runtime_checkable
class InstrumentSource(Source, Protocol):
    """Specifications of instruments: the table ``instruments``."""

    def instruments(self) -> Batch: ...


@runtime_checkable
class AssetSource(Source, Protocol):
    """Daily values of an asset: the table ``asset_daily``."""

    def asset_daily(self, asset_id: str, start: datetime, end: datetime) -> Batch: ...


@runtime_checkable
class BookSource(Source, Protocol):
    """A live snapshot of an order book: the table ``book_snapshots``."""

    def book(self, spec: InstrumentSpec, depth: int) -> Batch: ...


@runtime_checkable
class TradeSource(Source, Protocol):
    """Trades: the table ``trades``; the scope is an instrument, or an asset id for all its options."""

    def trades(self, scope: InstrumentSpec | str, start: datetime, end: datetime) -> Batch: ...


@runtime_checkable
class BookHistorySource(Source, Protocol):
    """Past order books: the table ``book_snapshots``."""

    def book_history(self, spec: InstrumentSpec, depth: int, start: datetime, end: datetime) -> Batch: ...


@runtime_checkable
class OptionHistorySource(Source, Protocol):
    """Past quotes of the options of an asset: the table ``option_quotes``."""

    def option_history(self, asset_id: str, start: datetime, end: datetime) -> Batch: ...


@runtime_checkable
class StatusSource(Source, Protocol):
    """The state of a venue: the table ``venue_status``."""

    def status(self) -> Batch: ...


@dataclass(frozen=True)
class Probe:
    """What the contract suite asks a provider for: a window and one thing of each kind; None: it has none."""

    start: datetime
    end: datetime
    interval: str  # of the bars
    spec: InstrumentSpec | None
    asset_id: str | None
    series_id: str | None
    open_interest_interval: timedelta | None


@dataclass(frozen=True)
class HttpLimits:
    """The table ``[http]`` of the file: how a provider asks. No field has a default; the file holds them.

    The pace is that to one provider: one with two hosts asks them one after the other, or shares the pace between them.
    """

    requests_per_second: float
    connect_timeout_s: float
    read_timeout_s: float
    request_max_s: float
    max_body_mb: int
    retries: int
    backoff_s: float
    rate_limit_wait_s: float
    rate_limit_tries: int
    max_wait_s: float
    max_hold_s: float
    clock_warn_s: float

    @classmethod
    def of(cls, table: Mapping[str, Any]) -> Self:
        """Take the values of the checked table ``[http]``, such as ``settings.table("http")``."""
        return cls(**table)

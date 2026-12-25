"""Deribit: the chain of options and their trades (design 7.2 and 7.3). No key; off until the user accepts the terms.

The options of a coin settled in the coin and those settled in USDC are two halves, each asked for by itself: a half
that fails is a gap that names it (``BTC`` or ``BTC_USDC``), and the other one is kept. Rows of other coins are left out
in silence, a name that is no option with a warning, and a row that cannot be read is also a gap. ``oi_base`` and
``qty_base`` are the venue's ``open_interest`` and ``amount``, which are coins for options; no contract size is assumed.
The premium is in the coin, or in USDC for the other half.

``www.deribit.com`` keeps the trades of about the last day. A window that starts earlier goes to
``history.deribit.com``, which the venue has said it will switch off: then what is older than a day is a gap "retired".
Whatever the history does not give, the last day still comes from the main host, unless the venue refused the request
(a region or a rate limit): a day later the main host has it no more.
"""

from __future__ import annotations

import logging
import math
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from types import MappingProxyType
from typing import Any, Literal, NamedTuple, cast

import pandas as pd

from crypto_quant._redact import clean
from crypto_quant.coverage import subtract
from crypto_quant.errors import DataNotFoundError, SchemaError
from crypto_quant.instruments import InstrumentSpec, make_id
from crypto_quant.licence import Licence
from crypto_quant.models import Batch, Download, Gap, GapReason, conform, empty_frame, utc
from crypto_quant.providers._http import Fetched, Http
from crypto_quant.providers._rows import download, is_text, listed

__all__ = [
    "BLOCK_DELAY",
    "PER_SECOND",
    "DeribitProvider",
    "OptionName",
    "option_scopes",
    "parse_option",
]

logger = logging.getLogger(__name__)

# What the venue allows by default for the methods used here (docs/research/2026-12-24-market-data.md, table of
# limits). The pace itself is ``[http] requests_per_second``.
PER_SECOND = 20
BLOCK_DELAY = timedelta(hours=8)  # a block trade may be published this late, with its own stamp (2.6)

_SOURCE = "deribit:rest"
_WWW = "https://www.deribit.com/api/v2/public/"
_HISTORY = "https://history.deribit.com/api/v2/public/"
_CHAIN = "get_book_summary_by_currency"
_INDEX = "get_index_price"
_TRADES = "get_last_trades_by_currency_and_time"
_COINS = ("BTC", "ETH")  # the coins with options and an index
_SETTLEMENTS = ("coin", "usdc")
_ROWS = 1000  # the most that one answer holds
# www keeps the trades of about 25 hours, and history has the newest ones too (addendum of the note): so a window that
# starts before the line is read from history as a whole, also beyond the line.
_WWW_KEEPS = timedelta(hours=24)
_OI_AGE = timedelta(hours=8)  # public open interest is that of this long ago (2.3)
_EXPIRY_HOUR = 8  # options expire at 08:00 UTC (2.5)
_REFUSED = ("geo", "rate_limit")  # after one of these, nobody else is asked for the venue
_SWITCHED_OFF = "method_switched_off_by_admin"  # what the venue answers for a method that it took away (2.6)
_GONE = (404, 410)
_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
_MILLISECOND = timedelta(milliseconds=1)
_MICROSECOND = timedelta(microseconds=1)
_MONTHS = ("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC")
_NAME = re.compile(
    r"([A-Z0-9]+)(_USDC)?-([1-9]|[12][0-9]|3[01])(" + "|".join(_MONTHS) + r")([0-9]{2})-([1-9][0-9]{0,11})-([CP])",
    re.ASCII,
)


class OptionName(NamedTuple):
    """What the name of an option says."""

    coin: str
    expiry: datetime
    strike: Decimal
    option_type: Literal["C", "P"]
    settlement: Literal["coin", "usdc"]


def parse_option(name: str) -> OptionName:
    """Read a name such as ``BTC-5JAN27-100000-C``, or ``BTC_USDC-5JAN27-100000-C`` for one settled in USDC.

    Args:
        name: As the venue writes it.

    Returns:
        The coin, the expiry at 08:00 UTC, the strike, "C" or "P", and the settlement.

    Raises:
        SchemaError: Not the name of an option.
    """
    parts = _NAME.fullmatch(name) if isinstance(name, str) else None
    if parts:
        coin, usdc, day, month, year, strike, kind = parts.groups()
        try:
            expiry = datetime(2000 + int(year), _MONTHS.index(month) + 1, int(day), _EXPIRY_HOUR, tzinfo=UTC)
        except ValueError:  # such as the 31st of February
            pass
        else:
            return OptionName(coin, expiry, Decimal(strike), cast("Any", kind), "usdc" if usdc else "coin")
    raise SchemaError(f"not the name of an option: {clean(repr(name))}")


@dataclass(frozen=True)
class _Half:
    """The options of one coin with one settlement."""

    coin: str
    settlement: str

    @property
    def name(self) -> str:
        return self.coin if self.settlement == "coin" else f"{self.coin}_USDC"

    @property
    def currency(self) -> str:
        return self.coin if self.settlement == "coin" else "USDC"

    @property
    def price_unit(self) -> str:
        return self.coin if self.settlement == "coin" else "USDC"

    def holds(self, name: str, unknown: dict[str, None]) -> bool:
        """Whether a name is an option of this half; one that is no option goes to ``unknown``."""
        try:
            found = parse_option(name)
        except SchemaError:
            prefix = name.partition("-")[0]
            # The answer for USDC holds every coin: how another one writes its names is not our matter.
            if not (self.settlement == "usdc" and prefix.endswith("_USDC") and prefix != self.name):
                unknown[name] = None
            return False
        return (found.coin, found.settlement) == (self.coin, self.settlement)


def option_scopes(assets: Iterable[str], settlements: Iterable[str]) -> tuple[str, ...]:
    """The scopes of ``trades`` for some coins and settlements; the table ``coverage`` has them too.

    Args:
        assets: "BTC", "ETH" or both, as in ``[recorder] option_assets``.
        settlements: "coin", "usdc" or both, as in ``[recorder] option_settlements``.

    Returns:
        One for each coin and settlement, such as "BTC" and "BTC_USDC", in the order of the arguments.

    Raises:
        ValueError: A coin or settlement that is not known.
    """
    coins, ways = tuple(assets), tuple(settlements)
    if unknown := [name for name in coins if name not in _COINS] + [name for name in ways if name not in _SETTLEMENTS]:
        raise ValueError(
            f"known are the coins {', '.join(_COINS)} and the settlements {', '.join(_SETTLEMENTS)}: {unknown}"
        )
    return tuple(_Half(coin, way).name for coin in coins for way in ways)


@dataclass
class _Call:
    """What one call of the provider gathers, over its requests."""

    limit_s: float
    gaps: list[Gap] = field(default_factory=list)
    downloads: list[Download] = field(default_factory=list)
    unknown: dict[str, None] = field(default_factory=dict)  # names that are no options, in their order
    skewed: bool = False
    last: tuple[datetime, datetime] | None = None  # of the last answer with a time: that of the venue, and ours

    def clocks(self, fetched: Fetched) -> None:
        """Note an answer whose own time is far from ours."""
        sent = fetched.payload.get("usOut") if isinstance(fetched.payload, dict) else None
        if type(sent) is int:
            ours = (fetched.received_at - _EPOCH) // _MICROSECOND
            self.skewed |= abs(sent - ours) > self.limit_s * 1_000_000
            self.last = _EPOCH + min(max(sent, 0), ours) * _MICROSECOND, fetched.received_at  # a sound stamp

    def end(self, scope: str, low: datetime, high: datetime) -> None:
        """Call missing what can still change at the venue, when its time is far behind ours; the rows are kept.

        Whoever counts back from our clock would take these hours for settled: those that have not happened there, and
        the last ones, for which block trades can still come. ``high`` was taken from our clock too, which can have been
        set back since.
        """
        if self.last is None:
            return
        venue, ours = self.last
        settled = venue - BLOCK_DELAY
        if settled >= high or max(ours, high) - venue <= timedelta(seconds=self.limit_s):
            return
        detail = f"{scope}: our clock is ahead of that of the venue; later trades can still come"
        logger.warning("gap: %s", detail)
        # A failure in the last hours stays one; that nothing traded in them is not known yet.
        ends = [(gap, settled if gap.reason == "empty" else venue) for gap in self.gaps]
        kept = [replace(gap, end=min(gap.end, end)) for gap, end in ends if gap.start < end]
        rest = subtract(
            (max(low, settled), high), ((gap.start, gap.end) for gap in kept)
        )  # one reason for each stretch
        self.gaps = [*kept, *(Gap(start, end, "empty", detail) for start, end in rest)]

    def warn(self) -> None:
        """One line for each cause, whatever the number of rows and requests."""
        if self.unknown:
            logger.warning("no option has such a name; left out: %s", listed(list(self.unknown)))
        if self.skewed:
            logger.warning("the clock of the venue differs from ours by more than %s s", self.limit_s)


class DeribitProvider:
    """The public data of Deribit: the tables ``option_quotes`` and ``trades``."""

    name: str = "deribit"
    licences: Mapping[str, Licence] = MappingProxyType(
        {
            # Membership terms of Deribit FZE, 2.10: market data is for personal use only.
            "rest": Licence(
                storage="local",
                automated=True,
                retention="unknown",
                terms_url="https://support.deribit.com/hc/en-us/articles/"
                "25944532191645-Deribit-Exchange-Membership-Terms-Deribit-FZE",
                read_on=date(2026, 12, 24),
            )
        }
    )

    def __init__(self, http: Http, history: Http) -> None:
        """Take one client for each host; both settlements are asked for.

        Args:
            http: For ``www.deribit.com``.
            history: For ``history.deribit.com``.
        """
        self._http = http
        self._history = history
        self._settlements: tuple[str, ...] = _SETTLEMENTS

    def settling_in(self, settlements: Iterable[str]) -> DeribitProvider:
        """One with the same clients whose chain holds the options of some settlements only.

        Args:
            settlements: "coin", "usdc" or both.

        Returns:
            A new provider; this one stays as it is.

        Raises:
            ValueError: None is named, or one that is not known.
        """
        chosen = list(settlements)
        if not chosen or any(one not in _SETTLEMENTS for one in chosen):
            raise ValueError(f"settlements are some of {', '.join(_SETTLEMENTS)}: {chosen}")
        made = DeribitProvider(self._http, self._history)
        made._settlements = tuple(one for one in _SETTLEMENTS if one in chosen)
        return made

    def option_chain(self, asset_id: str) -> Batch:
        """The options of a coin as quoted now.

        Args:
            asset_id: "BTC" or "ETH".

        Returns:
            The rows of the table ``option_quotes``, seen when their answer came, and the gaps. Another asset is a
            ``DataNotFoundError``.
        """
        if asset_id not in _COINS:
            raise DataNotFoundError(f"deribit has the options of {', '.join(_COINS)}, not of {asset_id!r}")
        call = _Call(self._http.limits.clock_warn_s)
        index = self._index(asset_id, call)  # first: a row is not to be older than the index that it holds
        rows: list[dict[str, Any]] = []
        for settlement in self._settlements:
            rows += self._quotes(_Half(asset_id, settlement), call)
        call.warn()
        frame = empty_frame("option_quotes")
        if rows:
            frame = conform("option_quotes", pd.DataFrame(rows).assign(index_price=index))
        return Batch(frame, tuple(call.gaps), tuple(call.downloads))

    def _quotes(self, half: _Half, call: _Call) -> list[dict[str, Any]]:
        """The rows of one half of a chain."""
        fetched = self._http.get_json(_WWW + _CHAIN, {"currency": half.currency, "kind": "option"})
        call.clocks(fetched)
        now = fetched.received_at
        entries = _result(fetched)
        if not (isinstance(entries, list) and entries):
            call.downloads += download(fetched, 0)
            reason: GapReason = "empty" if entries == [] else fetched.reason or "error"
            call.gaps.append(_failed(half.name, fetched, now, now, reason))
            return []
        found: dict[str, dict[str, Any]] = {}
        broken: list[str] = []
        twice: dict[str, None] = {}
        for entry in entries:
            name = entry.get("instrument_name") if isinstance(entry, dict) else None
            if not isinstance(name, str):
                broken.append("?")
                continue
            if not half.holds(name, call.unknown):
                continue
            try:
                row = _quote(name, entry, half, now)
            except (TypeError, ValueError, ArithmeticError, SchemaError):
                broken.append(name)
            else:
                if name in found:
                    twice[name] = None
                found[name] = row
        if twice:
            logger.warning("listed more than once; the last one wins: %s", listed(list(twice)))
        if broken:
            call.gaps.append(_unread(half.name, broken, now, now))
        elif not found:  # a snapshot without a row says why
            call.gaps.append(_failed(half.name, fetched, now, now, "empty"))
        call.downloads += download(fetched, len(found))
        return list(found.values())

    def _index(self, coin: str, call: _Call) -> float:
        """The price of the index of a coin; NaN, with a gap, when the venue does not give it."""
        fetched = self._http.get_json(_WWW + _INDEX, {"index_name": f"{coin.lower()}_usd"})
        call.clocks(fetched)
        result = _result(fetched)
        try:
            price = _positive(result["index_price"])
        except (KeyError, TypeError, ValueError, ArithmeticError):
            now = fetched.received_at
            # Not the name of the coin alone: that names the half of the coin.
            call.gaps.append(_failed(f"index {coin.lower()}_usd", fetched, now, now, fetched.reason or "error"))
            call.downloads += download(fetched, 0)
            return math.nan
        call.downloads += download(fetched, 1)
        return price

    def trades(self, scope: InstrumentSpec | str, start: datetime, end: datetime) -> Batch:
        """The trades of all options of one coin and settlement; a block trade is known 8 hours later.

        A window that was read less than 8 hours after its end can gain block trades later; read it again before you
        call it final.

        Args:
            scope: "BTC" or "ETH" for the options settled in the coin, "BTC_USDC" or "ETH_USDC" for those in USDC.
            start: The first ``period_end``.
            end: The first ``period_end`` that is not wanted.

        Returns:
            The rows of the table ``trades``, and the gaps: one from the last stamp that was read to the end when the
            pages stop, "empty" for a stretch for which the venue has no trade at all, "error" for each stretch with
            rows that cannot be read, "empty" for what lies after the clock. When the time of the venue is more than
            ``clock_warn_s`` behind the clock, "empty" from 8 hours before it on: later trades can still come. Another
            scope is a ``DataNotFoundError``.
        """
        halves = {half.name: half for coin in _COINS for half in (_Half(coin, one) for one in _SETTLEMENTS)}
        if not (isinstance(scope, str) and scope in halves):
            raise DataNotFoundError(f"deribit has the trades of the options of {', '.join(halves)}, not of {scope!r}")
        low, high = utc(start), utc(end)
        if high < low:
            raise SchemaError(f"a window ends ({high.isoformat()}) before it starts ({low.isoformat()})")
        now = self._http.clock.now()
        until = max(low, min(high, now))  # nothing has traded after the clock
        tape = _Tape(halves[scope], _millis(low), _millis(until), _Call(self._http.limits.clock_warn_s))
        if tape.first < tape.stop:
            self._read(tape, low, until, now)
            tape.call.end(scope, low, until)
        if until < high:
            detail = f"{scope}: after the clock"
            logger.warning("gap: %s", detail)
            tape.call.gaps.append(Gap(until, high, "empty", detail))
        return tape.batch()

    def _read(self, tape: _Tape, low: datetime, high: datetime, now: datetime) -> None:
        """Ask the host that holds the window, and the main one for what the history does not give."""
        line = _millis(now - _WWW_KEEPS)  # stamps are whole milliseconds, so the two parts of a window meet at one
        cut = _EPOCH + line * _MILLISECOND
        if tape.first >= line:
            self._recent(tape, tape.first, low, high)
            return
        history = self._pages(self._history, _HISTORY, tape, tape.first)
        failed = history.failed
        if failed is None and (history.answered or high <= cut):
            if not history.answered:
                tape.empty(low, high)
            return
        if failed is not None and failed.reason in _REFUSED:
            tape.lost(failed, low, high)
            return
        retired = failed is not None and (
            failed.fetched.status in _GONE
            or failed.fetched.unknown_host
            or _error(failed.fetched).get("message") == _SWITCHED_OFF
        )
        cursor = tape.first if failed is None else failed.cursor
        # What the main host still has is read now, whatever the history did: a day later it is gone there too.
        split = max(cursor, min(line, tape.stop))
        if failed is None:
            tape.bound(split)  # what could not be read there is asked again, or is before it
        later = self._pages(self._http, _WWW, tape, split) if split < tape.stop else None
        if failed is not None and failed.fetched.unknown_host:
            # A machine without a network sees an unknown host too: only the main host can tell the two apart.
            reached = self._reaches(tape) if later is None else later.reached
            if not reached:
                tape.lost(failed, low, high)
                return
        since = tape.stamp(cursor, low)
        until = max(since, min(cut, high))
        if since < until:
            if failed is None:
                tape.empty(since, until)
            else:
                tape.lost(replace(failed, reason="retired") if retired else failed, low, until)
        if later is not None:
            tape.close(later, until, high)

    def _recent(self, tape: _Tape, first: int, low: datetime, high: datetime) -> None:
        """Read a window that the main host holds as a whole."""
        tape.close(self._pages(self._http, _WWW, tape, first), low, high)

    def _reaches(self, tape: _Tape) -> bool:
        """Whether the main host answers at all."""
        probe = self._http.get_json(_WWW + _INDEX, {"index_name": f"{tape.half.coin.lower()}_usd"})
        tape.call.downloads += download(probe, 0)
        return probe.status is not None

    def _pages(self, client: Http, base: str, tape: _Tape, first: int) -> _Read:
        """Read the trades from ``first`` in milliseconds to the end of the window, a page after the other.

        The next page starts at the last stamp of the page before, because several trades share a millisecond: the
        rows that come again are told by their id.
        """
        cursor, stop = first, tape.stop
        answered = reached = False
        while True:
            params = {
                "currency": tape.half.currency,
                "kind": "option",
                "start_timestamp": cursor,
                "end_timestamp": stop,  # the venue may or may not include it: a trade at it is left out here
                "count": _ROWS,
                "sorting": "asc",
            }
            fetched = client.get_json(base + _TRADES, params)
            reached |= fetched.status is not None
            tape.call.clocks(fetched)
            result = _result(fetched)
            rows = result.get("trades") if isinstance(result, dict) else None
            more = result.get("has_more") if isinstance(result, dict) else None
            if not (isinstance(rows, list) and isinstance(more, bool)):
                tape.call.downloads += download(fetched, 0)
                tape.bound(cursor + 1)
                return _Read(_Failed(fetched, cursor, fetched.reason or "error"), answered, reached)
            stamps = [row["timestamp"] for row in rows if isinstance(row, dict) and type(row.get("timestamp")) is int]
            inside = [stamp for stamp in stamps if cursor <= stamp < stop]
            later = next((stamp for stamp in inside if stamp > cursor), None)
            if later is not None:
                tape.bound(later + 1)  # a row without a stamp that ended the page before lies before it
            new, seen = tape.take(rows, cursor, fetched.received_at)
            answered |= seen
            tape.call.downloads += download(fetched, new)
            # Nothing comes after the last page, whatever its order: then nothing is missing.
            if not more:
                return _Read(None, answered, reached)
            ordered = stamps == sorted(stamps)
            # A trade at the end of the window is the last one, as they come in order.
            if ordered and stop in stamps:
                return _Read(None, answered, reached)
            if not (ordered and inside and inside[-1] > cursor):
                tape.bound(cursor + 1)
                wrong = "the pages do not advance"
                return _Read(_Failed(fetched, cursor, "error", wrong), answered, reached)
            cursor = inside[-1]


@dataclass(frozen=True)
class _Failed:
    """Where the pages stopped, and why."""

    fetched: Fetched
    cursor: int  # milliseconds: from here on, trades are missing
    reason: GapReason
    wrong: str = ""


class _Read(NamedTuple):
    """What the pages of one host gave."""

    failed: _Failed | None  # None when every trade from the first stamp on came
    answered: bool  # the venue gave a trade with a stamp of the window, of whatever coin
    reached: bool  # a request got an answer


@dataclass
class _Tape:
    """The trades of one call."""

    half: _Half
    first: int  # milliseconds: the window is [first, stop)
    stop: int
    call: _Call
    rows: dict[str, dict[str, Any]] = field(default_factory=dict)  # by the id of the trade
    broken: dict[str, tuple[int, int]] = field(default_factory=dict)  # where each unreadable row may lie
    nameless: set[str] = field(default_factory=set)  # those of them without an id: labels that we gave

    def take(self, rows: list[Any], cursor: int, now: datetime) -> tuple[int, bool]:
        """Keep the trades of one page; how many are new, and whether it held a stamp of the window."""
        before, answered = len(self.rows), False
        spans = _spans(rows, cursor, self.stop)
        before_it = {label for label in self.nameless if self.broken[label][0] >= cursor}
        again: set[str] = set()
        for number, row in enumerate(rows):
            entry = row if isinstance(row, dict) else {}
            trade_id, name = entry.get("trade_id"), entry.get("instrument_name")
            stamp = entry.get("timestamp")
            if type(stamp) is int and (stamp == self.stop or 0 <= stamp < self.first):
                continue  # not of this window
            inside = type(stamp) is int and self.first <= stamp < self.stop
            answered |= inside
            if isinstance(trade_id, str) and trade_id in self.rows:
                continue
            if isinstance(name, str) and not self.half.holds(name, self.call.unknown):
                continue
            try:
                if is_text(trade_id) and isinstance(name, str) and inside:
                    self.rows[cast("str", trade_id)] = _trade(cast("str", trade_id), name, entry, self.half, now)
                    self.broken.pop(cast("str", trade_id), None)  # it could not be read the first time
                    continue
            except (TypeError, ValueError, ArithmeticError, SchemaError):
                pass
            span = (stamp, stamp + 1) if inside else spans[number]
            if is_text(trade_id):
                self.broken[cast("str", trade_id)] = span
                continue
            label = f"{cursor}/{number}"
            self.broken[label] = span
            self.nameless.add(label)
            if span[0] <= cursor:
                again.add(label)
        # A page begins at the last stamp of the page before, so a row without an id that stood there comes again and
        # is not a second one. One that does not come again keeps its gap: of several, the widest.
        for label in sorted(before_it - again, key=lambda one: (self.broken[one][1], one))[: len(again)]:
            del self.broken[label]
            self.nameless.remove(label)
        return len(self.rows) - before, answered

    def bound(self, high: int) -> None:
        """No unreadable row of the pages so far lies at or after ``high``: that stretch is read, or has its gap."""
        for label, (low, end) in self.broken.items():
            if end > high:
                self.broken[label] = (min(low, high - 1), high)

    def stamp(self, cursor: int, low: datetime) -> datetime:
        """The instant of a cursor; the start of the window as it was asked, before the first page."""
        return low if cursor <= self.first else _EPOCH + cursor * _MILLISECOND

    def lost(self, failed: _Failed, low: datetime, high: datetime) -> None:
        detail = _detail(self.half.name, failed.fetched, failed.wrong)
        logger.warning("gap: %s", detail)
        start = max(low, self.stamp(failed.cursor, low))
        self.call.gaps.append(Gap(start, max(start, high), failed.reason, detail))

    def close(self, read: _Read, low: datetime, high: datetime) -> None:
        """The gap of a last read, which nothing else can make good."""
        if read.failed is not None:
            self.lost(read.failed, low, high)
        elif not read.answered:
            self.empty(low, high)

    def empty(self, low: datetime, high: datetime) -> None:
        """The gap of a stretch without a trade, unless a row that cannot be read may lie in it: that one has a gap."""
        if any(first < _millis(high) and end > _millis(low) for first, end in self.broken.values()):
            return
        detail = f"{self.half.name}: the venue has no trade in this window"
        logger.warning("gap: %s", detail)
        self.call.gaps.append(Gap(low, high, "empty", detail))

    def batch(self) -> Batch:
        if self.broken:
            joined: list[tuple[int, int]] = []
            for low, high in sorted(self.broken.values()):
                if joined and low <= joined[-1][1]:
                    joined[-1] = (joined[-1][0], max(joined[-1][1], high))
                else:
                    joined.append((low, high))
            detail = _unreadable(self.half.name, list(self.broken))
            logger.warning("gap: %s", detail)  # once, however many stretches
            self.call.gaps += [
                Gap(_EPOCH + low * _MILLISECOND, _EPOCH + high * _MILLISECOND, "error", detail) for low, high in joined
            ]
        self.call.warn()
        frame = conform("trades", pd.DataFrame(list(self.rows.values()))) if self.rows else empty_frame("trades")
        return Batch(frame, tuple(self.call.gaps), tuple(self.call.downloads))


def _spans(rows: list[Any], first: int, stop: int) -> list[tuple[int, int]]:
    """Where each row of a page may lie, in milliseconds: from the stamp read before it to the one read after it."""
    read = [row.get("timestamp") if isinstance(row, dict) else None for row in rows]
    stamps = [stamp if type(stamp) is int and first <= stamp < stop else None for stamp in read]
    known = [stamp for stamp in stamps if stamp is not None]
    if known != sorted(known):  # then a neighbour says nothing
        return [(first, stop)] * len(rows)
    lows, highs, low, high = [], [], first, stop
    for stamp in stamps:
        lows.append(low)
        low = low if stamp is None else stamp
    for stamp in reversed(stamps):
        highs.append(high)
        high = high if stamp is None else stamp + 1
    return list(zip(lows, reversed(highs), strict=True))


def _millis(stamp: datetime) -> int:
    """The first whole millisecond since 1970 that is not before a stamp."""
    return -((_EPOCH - stamp) // _MILLISECOND)


def _error(fetched: Fetched) -> dict[str, Any]:
    """The error that the venue wrote, in an answer of any status; empty when it wrote none."""
    body = fetched.error_body if fetched.payload is None else fetched.payload
    error = body.get("error") if isinstance(body, dict) else None
    return error if isinstance(error, dict) else {}


def _result(fetched: Fetched) -> Any:
    """What the venue answered with; None for a failed request, an error or another shape."""
    payload = fetched.payload
    return payload.get("result") if isinstance(payload, dict) and "error" not in payload else None


def _detail(half: str, fetched: Fetched, wrong: str = "") -> str:
    """Method, host, path, status and the code of the error: never the parameters or a text of the venue."""
    said = fetched.detail
    if not said:
        address = fetched.download.url if fetched.download else "the answer"
        said = f"{address.removeprefix('https://')}: status {fetched.status}"
    code = _error(fetched).get("code")
    if type(code) is int and -(10**9) < code < 10**9:
        said = f"{said}, error {code}"
    return f"{half}: GET {said}" + (f", {wrong}" if wrong else "")


def _failed(half: str, fetched: Fetched, start: datetime, end: datetime, reason: GapReason) -> Gap:
    detail = _detail(half, fetched)
    logger.warning("gap: %s", detail)
    return Gap(start, end, reason, detail)


def _unreadable(half: str, names: list[str]) -> str:
    return f"{half}: {len(names)} rows cannot be read and are left out: {listed(names)}"


def _unread(half: str, names: list[str], start: datetime, end: datetime) -> Gap:
    detail = _unreadable(half, names)
    logger.warning("gap: %s", detail)
    return Gap(start, end, "error", detail)


def _number(value: object) -> float:
    """A finite number of JSON."""
    if type(value) not in {int, float}:
        raise TypeError("not a number")
    number = float(cast("float", value))  # a huge integer raises OverflowError
    if not math.isfinite(number):
        raise ValueError("not a finite number")
    return number


def _or_missing(value: object) -> float:
    """A number that is not below zero; NaN when there is none."""
    if value is None:
        return math.nan
    number = _number(value)
    if number < 0:
        raise ValueError("below zero")
    return number


def _quoted(value: object) -> float:
    """A price or a volatility: the venue has none when it is missing or zero."""
    return _or_missing(value) or math.nan


def _positive(value: object) -> float:
    number = _number(value)
    if number <= 0:
        raise ValueError("not above zero")
    return number


def _common(name: str, now: datetime) -> dict[str, Any]:
    return {
        "venue": "deribit",
        "instrument_id": make_id("deribit", "option", name),
        "source": _SOURCE,
        "first_seen_at": now,
        "retrieved_at": now,
    }


def _quote(name: str, entry: dict[str, Any], half: _Half, now: datetime) -> dict[str, Any]:
    """One row of a chain. It has no bid or ask volatility and no greeks."""
    return {
        **_common(name, now),
        "period_end": now,
        "available_at": now,
        "pit": "seen",
        "bid": _quoted(entry.get("bid_price")),
        "ask": _quoted(entry.get("ask_price")),
        "mark": _or_missing(entry.get("mark_price")),
        "price_unit": half.price_unit,
        "bid_iv": math.nan,
        "ask_iv": math.nan,
        "mark_iv": _quoted(entry.get("mark_iv")) / 100,  # the venue writes percent
        "forward": _quoted(entry.get("underlying_price")),
        "index_price": math.nan,  # the same for all rows, set for all at once
        "oi_base": _or_missing(entry.get("open_interest")),
        "oi_period_end": now - _OI_AGE,
        "delta": math.nan,
        "gamma": math.nan,
        "vega": math.nan,
        "theta": math.nan,
        "greeks_source": "none",
    }


def _trade(trade_id: str, name: str, entry: dict[str, Any], half: _Half, now: datetime) -> dict[str, Any]:
    stamp = _EPOCH + entry["timestamp"] * _MILLISECOND
    side = entry.get("direction")
    if side not in {"buy", "sell"}:
        raise ValueError("no side")
    amount = _positive(entry.get("amount"))
    block = entry.get("block_trade_id") is not None or entry.get("block_rfq_id") is not None
    return {
        **_common(name, now),
        "venue_trade_id": trade_id,
        "ts_raw": stamp,
        "period_end": stamp,
        "available_at": stamp + BLOCK_DELAY if block else stamp,
        "pit": "rule",
        "price": _positive(entry.get("price")),
        "price_unit": half.price_unit,
        "qty_base": amount,
        "raw_qty": amount,
        "raw_unit": half.coin,
        "side": side,
        "iv": _quoted(entry.get("iv")) / 100,
        "mark": _quoted(entry.get("mark_price")),
        "index_price": _quoted(entry.get("index_price")),
        "is_block": block,
        "is_liquidation": entry.get("liquidation") is not None,
    }

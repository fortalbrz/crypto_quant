"""Long downloads: the trades of options day by day, the oldest first, that can stop anywhere and go on (design 7.3).

What a window gave is written in one order: the rows, then its gaps, then what of it is done. So a stop at any point
loses nothing, and nothing is called done that was not read. ``store_window`` does this for one window, under the item
``option_trades`` of the table ``coverage``.
"""

from __future__ import annotations

import logging
from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from fractions import Fraction
from math import ceil
from typing import Literal

import pandas as pd

from crypto_quant.coverage import Coverage, Interval, subtract
from crypto_quant.errors import StorageError
from crypto_quant.models import Batch, Gap, utc
from crypto_quant.providers.base import TradeSource
from crypto_quant.storage import Store

__all__ = [
    "OPTION_TRADES",
    "Estimate",
    "FetchReport",
    "Stored",
    "estimate",
    "fetch_trades",
    "store_window",
]

logger = logging.getLogger(__name__)

OPTION_TRADES = "option_trades"  # the item of ``coverage``: the rows are in the table ``trades``
_DAY = timedelta(days=1)
_SHORT = timedelta(hours=1)  # as much as [http] clock_warn_s may say that a clock is wrong

type _Day = dict[str, list[Interval]]  # by scope, what is missing of one UTC day


@dataclass(frozen=True)
class Estimate:
    """How much of the disk a download needs, measured on the first days that it loaded whole."""

    bytes_expected: int  # of the whole, what is stored already included
    bytes_free_after: int
    allowed: bool


@dataclass(frozen=True)
class FetchReport:
    """What one run did. A day is one UTC day of one scope."""

    rows: int
    bytes: int  # on the disk: the files of the rows and of the downloads
    gaps: tuple[Gap, ...]
    days_done: int  # that were asked and recorded, as done or as a gap
    days_left: int  # that were not asked in this run and are still missing
    stopped: Literal["", "estimate", "disk", "failures"]
    first_rows: Mapping[str, datetime]  # by scope, the earliest ``period_end`` that this run got; none, no entry
    failed_days: Mapping[str, tuple[datetime, datetime]]  # after "failures": the scope, its first and last failed day


@dataclass(frozen=True)
class Stored:
    """What ``store_window`` wrote."""

    rows: int
    bytes: int  # on the disk
    gaps: tuple[Gap, ...]


def estimate(parts: Iterable[tuple[int, int, timedelta]], stored: int, free: int, min_free: int) -> Estimate:
    """Say how much a download needs, from the days that it has loaded whole.

    Each scope has its own rate: the bytes of its whole days for each of them. One without a whole day takes the
    largest rate of the others.

    Args:
        parts: For each scope, the bytes of its whole days, how many these are, and the time that is still missing.
        stored: What the download took so far, parts of days included; it is on the disk already.
        free: The bytes that are free now.
        min_free: The bytes that have to stay free.

    Returns:
        The estimate, rounded up; allowed when ``min_free`` stays free.

    Raises:
        ValueError: No scope has a whole day, so there is no rate.
    """
    tick = timedelta(microseconds=1)  # exact: a float of so many bytes is not
    scopes = [
        (Fraction(size, days) if days else None, Fraction(left // tick, _DAY // tick)) for size, days, left in parts
    ]
    rates = [rate for rate, _ in scopes if rate is not None]
    if not rates:
        raise ValueError("no whole day was loaded, so there is no rate to estimate with")
    more = ceil(sum(left * (max(rates) if rate is None else rate) for rate, left in scopes))
    after = free - more
    return Estimate(stored + more, after, after >= min_free)


def store_window(
    store: Store, venue: str, scope: str, window: Interval, batch: Batch, *, settled: datetime, now: datetime
) -> Stored:
    """Store the trades of one window and record in ``coverage`` what of it is done and what is a gap.

    Written are the rows with the downloads, then the gaps, then what is done: the window without its gaps, up to
    ``settled``. What lies after that is stored and recorded neither as done nor as a gap, so it is asked again.

    A gap is cut to the window. One that has no length there does not say what is missing: then nothing of the window
    counts as read.

    Args:
        store: Where the rows go.
        venue: Who was asked.
        scope: Which part of the venue, such as ``"BTC_USDC"``.
        window: What was asked, ``(start, end)``.
        batch: What came.
        settled: Up to where the venue adds nothing any more.
        now: When it was asked; one value for all windows of a run, so that gaps that touch are read as one.

    Returns:
        The rows, the bytes on the disk, and the gaps. After ``settled`` only failures are among them: a stretch there
        that is empty can still fill. So can one that begins less than an hour before ``settled`` and goes on to the end
        of the window, as when our clock is a little fast: it is recorded, and it is not among them. It raises what
        ``Store.append_batch`` and ``Coverage.mark`` raise.
    """
    start, end = map(utc, window)
    edge = min(end, utc(settled))
    paths = store.append_batch("trades", batch)
    try:
        size = sum(path.stat().st_size for path in paths)
    except OSError as error:
        raise StorageError(f"cannot read the size of what was stored: {error}") from error
    gaps = tuple(_placed(batch.gaps, start, end))
    coverage = Coverage(store)
    coverage.mark_gaps(OPTION_TRADES, venue, scope, _cut(gaps, start, edge), now=now)
    rows, came = len(batch.frame), sum(download.bytes for download in batch.downloads)
    for stretch in subtract((start, edge), ((gap.start, gap.end) for gap in gaps)) if start < edge else ():
        coverage.mark(OPTION_TRADES, venue, scope, stretch, rows=rows, bytes=came, now=now)
        rows = came = 0  # which of them came from which stretch is not known: all stand on the first
    said: list[Gap] = []
    for gap in gaps:
        if gap.reason != "empty":
            said.append(gap)
        elif gap.end < end or gap.start <= utc(settled) - _SHORT:
            said += _cut((gap,), start, edge)
    return Stored(len(batch.frame), size, tuple(said))


def fetch_trades(
    source: TradeSource,
    store: Store,
    *,
    scopes: Sequence[str],
    start: datetime,
    end: datetime,
    now: datetime,
    settle: timedelta,
    estimate_days: int,
    max_failed_days: int,
    min_free_gb: float,
    confirm: Callable[[Estimate], bool],
    free_bytes: Callable[[], int],
    progress: Callable[[int, int], None],
) -> FetchReport:
    """Load the trades of a period that are not stored yet, one UTC day after the other, all scopes of a day together.

    What ``coverage`` calls done is not asked again; a gap is. Each day is stored and recorded before the next one is
    asked. An exception of the source passes, and what came before it is kept: call again to go on.

    The estimate is made once, after the first ``estimate_days`` days on which a scope that was asked for all of the
    day gave a row, when days are left. A run without that many days makes none. A part of a day never measures: a file
    of a few rows is mostly no row.

    Args:
        source: Who is asked. Its ``name`` is the venue.
        store: Where the rows go.
        scopes: What is asked for, such as ``option_scopes`` of the Deribit provider gives.
        start: The start of the period.
        end: Its end; what lies after ``now`` is not asked for.
        now: The time of the run, also of its records.
        settle: How long after a trade the venue may still publish it. The last ``settle`` before ``now`` is stored and
            never recorded as done.
        estimate_days: How many whole days with a row the estimate is measured on; at least 1.
        max_failed_days: After so many failed days in a row of one scope, the run ends; at least 1. A failed day was
            asked whole, gave no row and has a gap other than "empty"; a day of which only a part is missing never
            is one. Days are in a row when they are neighbours in the calendar.
        min_free_gb: Below this free space, in 10**9 bytes, nothing is asked for.
        confirm: Gets the estimate and says whether to go on.
        free_bytes: The free space of the disk of the store, such as ``store.free_bytes``; asked before every day.
        progress: Gets the days that are done and the days in all, after each.

    Returns:
        What was done, and why it stopped: "estimate" (``confirm`` said no), "disk", "failures", or "" for the end of
        the period.

    Raises:
        ValueError: ``estimate_days`` or ``max_failed_days`` is below 1.
    """
    if min(estimate_days, max_failed_days) < 1:
        raise ValueError(f"estimate_days {estimate_days} and max_failed_days {max_failed_days} are at least 1")
    now = utc(now)
    settled, min_free = now - settle, round(min_free_gb * 10**9)
    days = _missing_days(Coverage(store), source.name, scopes, start, min(utc(end), now))
    total = sum(map(len, days.values()))
    rows = size = done = 0
    sample = _Sample()
    asked = False
    gaps: list[Gap] = []
    failed: dict[str, tuple[datetime, datetime]] = {}  # by scope, the first and the last of its failed days in a row
    first_rows: dict[str, datetime] = {}
    failed_days: dict[str, tuple[datetime, datetime]] = {}
    stopped: Literal["", "estimate", "disk", "failures"] = ""
    for number, (day, parts) in enumerate(days.items()):
        free = free_bytes()
        if free < min_free:
            stopped = "disk"
            left = list(days.values())[number:]
            gaps += _no_room(store, source.name, left, settled, now, f"less than {min_free_gb:g} GB free")
            break
        if sample.days == estimate_days and not asked:
            asked = True
            if not confirm(estimate(sample.with_rest(list(days.values())[number:]), size, free, min_free)):
                stopped = "estimate"
                break
        whole: dict[str, int] = {}  # by scope that was asked for all of this day, the bytes
        has_rows = False
        for scope, windows in parts.items():
            silent = True
            is_whole = windows == [(day, day + _DAY)]
            for window in windows:
                batch = source.trades(scope, *window)
                stored = store_window(store, source.name, scope, window, batch, settled=settled, now=now)
                rows += stored.rows
                size += stored.bytes
                if is_whole:
                    whole[scope], has_rows = stored.bytes, has_rows or stored.rows > 0
                gaps += stored.gaps
                silent &= not stored.rows and any(gap.reason != "empty" for gap in batch.gaps)
                if stored.rows:
                    first = utc(pd.Timestamp(batch.frame["period_end"].min()).to_pydatetime())
                    first_rows[scope] = min(first, first_rows.get(scope, first))
            done += 1
            progress(done, total)
            if silent and is_whole:
                last = failed.get(scope)  # an answer since then leaves a day between
                first = last[0] if last is not None and last[1] == day - _DAY else day
                failed[scope] = first, day
                if (day - first) // _DAY + 1 == max_failed_days:
                    stopped, failed_days = "failures", {scope: (first, day)}
                    logger.warning("no answer for %s on each day from %s to %s", scope, first.date(), day.date())
                    break
        sample.add(whole, has_rows)
        if stopped:
            break
    return FetchReport(rows, size, tuple(gaps), done, total - done, stopped, first_rows, failed_days)


class _Sample:
    """The first days that have data, on which the estimate is measured; only what was asked for a whole day counts."""

    def __init__(self) -> None:
        self.days = 0  # on which a scope gave a row
        self._sizes: defaultdict[str, int] = defaultdict(int)
        self._counts: defaultdict[str, int] = defaultdict(int)

    def add(self, sizes: Mapping[str, int], has_rows: bool) -> None:
        """Count a day of the scopes that were asked whole; those before the first with a row say nothing."""
        if not (self.days or has_rows):
            return
        self.days += has_rows
        for scope, size in sizes.items():
            self._sizes[scope] += size
            self._counts[scope] += 1

    def with_rest(self, days: Iterable[_Day]) -> list[tuple[int, int, timedelta]]:
        """What ``estimate`` asks for, when these days are left."""
        left: defaultdict[str, timedelta] = defaultdict(timedelta)
        for parts in days:
            for scope, windows in parts.items():
                left[scope] += sum((high - low for low, high in windows), timedelta())
        return [(self._sizes[scope], self._counts[scope], left[scope]) for scope in {**self._sizes, **left}]


def _missing_days(
    coverage: Coverage, venue: str, scopes: Iterable[str], start: datetime, end: datetime
) -> dict[datetime, _Day]:
    """What is not done of a period: by UTC day, the oldest first, and by scope, the stretches of that day."""
    days: dict[datetime, _Day] = {}
    for scope in dict.fromkeys(scopes):
        for low, high in coverage.missing(OPTION_TRADES, venue, scope, (start, end)):
            day = _midnight(low)
            while day < high:
                days.setdefault(day, {}).setdefault(scope, []).append((max(low, day), min(high, day + _DAY)))
                day += _DAY
    return dict(sorted(days.items()))


def _is_begun(coverage: Coverage, venue: str, scopes: Iterable[str], start: datetime, end: datetime) -> bool:
    """Whether the first UTC day of a period holds a done stretch or a gap of a scope; no other day is looked at."""
    edge = min(end, _midnight(start) + _DAY)
    wanted = tuple(scopes)
    if any(coverage.missing(OPTION_TRADES, venue, scope, (start, edge)) != ((start, edge),) for scope in wanted):
        return True
    gaps = coverage.gaps(OPTION_TRADES, since=start)
    here = gaps[(gaps["venue"] == venue) & gaps["scope"].isin(wanted)]
    return bool(((here["start"] < edge) & ((here["end"] > start) | (here["start"] >= start))).any())


def _midnight(stamp: datetime) -> datetime:
    return stamp.replace(hour=0, minute=0, second=0, microsecond=0)


def _placed(gaps: Iterable[Gap], start: datetime, end: datetime) -> Iterator[Gap]:
    """The gaps cut to a window; one without a length there counts for all of it."""
    for gap in gaps:
        yield next(_cut((gap,), start, end), replace(gap, start=start, end=end))


def _cut(gaps: Iterable[Gap], start: datetime, end: datetime) -> Iterator[Gap]:
    """What of the gaps lies in ``[start, end)`` and has a length."""
    for gap in gaps:
        low, high = max(gap.start, start), min(gap.end, end)
        if low < high:
            yield replace(gap, start=low, end=high)


def _no_room(store: Store, venue: str, days: Iterable[_Day], settled: datetime, now: datetime, why: str) -> list[Gap]:
    """Record what is left of each scope as a gap "disk", days that touch as one."""
    logger.warning("nothing more is asked for: %s", why)
    left: dict[str, list[Gap]] = {}
    for parts in days:
        for scope, windows in parts.items():
            found = left.setdefault(scope, [])
            for low, high in windows:
                if found and found[-1].end == low:
                    found[-1] = replace(found[-1], end=high)
                else:
                    found.append(Gap(low, high, "disk", why))
    recorded: list[Gap] = []
    for scope, found in left.items():
        gaps = list(_cut(found, found[0].start, settled))
        Coverage(store).mark_gaps(OPTION_TRADES, venue, scope, gaps, now=now)
        recorded += gaps
    return recorded

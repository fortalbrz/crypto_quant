"""What was asked for and what came back, so that a hole in the data is known and never looks like a zero (design 6.3).

The rows are the table ``coverage`` of the store: a stretch that is ``done``, or a ``gap`` with its reason. A stretch is
the half-open interval ``[start, end)``. ``rows`` of a done stretch can be zero: the source answered that nothing
happened. Done wins over a gap, whatever was written first.

A row lies wholly in the UTC month of its start: a longer stretch is split at the edges of the months when it is
written, so that a question about some days reads only their months. The key of a row is item, venue, scope, start, end
and ``retrieved_at``, and one of two rows with the same key is read: a done one before a gap, then the first ``reason``
and ``detail`` in the order of text. So mark the gaps of one stretch in one call: of two calls with one ``now``, the
reason that comes first in the order of text is read, whichever call came first.
"""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections import defaultdict
from collections.abc import Iterable, Iterator
from datetime import UTC, datetime, timedelta
from heapq import heappop, heappush
from itertools import pairwise
from typing import cast

import numpy as np
import pandas as pd

from crypto_quant.errors import SchemaError
from crypto_quant.models import TABLES, Gap, empty_frame, utc
from crypto_quant.storage import Store

__all__ = ["Coverage", "Interval", "subtract"]

Interval = tuple[datetime, datetime]
_Why = tuple[str, str, datetime]  # reason, detail, retrieved_at

_GAP_COLUMNS = ["item", "venue", "scope", "start", "end", "reason", "detail", "retrieved_at"]
_TICK = timedelta(microseconds=1)
_LAST = datetime.max.replace(tzinfo=UTC)


def subtract[T: (int, datetime)](whole: tuple[T, T], parts: Iterable[tuple[T, T]]) -> tuple[tuple[T, T], ...]:
    """What of a half-open interval no part covers.

    Args:
        whole: ``(start, end)``, of integers or of stamps with a time zone.
        parts: Intervals in any order; they may overlap, be empty or lie outside.

    Returns:
        Sorted, disjoint stretches with a length, stamps in UTC. A ``whole`` without length is returned as it is,
        unless a part holds it: ``start <= whole[0] < end``. A stamp without a time zone and an interval that ends
        before it starts are a ``SchemaError``.
    """
    start, end = _checked(whole)
    cuts = sorted(map(_checked, parts))
    if start == end:
        return () if any(low <= start < high for low, high in cuts) else ((start, end),)
    left = []
    for low, high in cuts:
        if low >= end:
            break
        if high <= start or low == high:
            continue
        if low > start:
            left.append((start, low))
        start = high
    if start < end:
        left.append((start, end))
    return tuple(left)


class Coverage:
    """The table ``coverage`` of a store: what is done, what is missing and why.

    It reads no clock: ``now`` of a call is the ``retrieved_at`` of its rows.
    """

    def __init__(self, store: Store) -> None:
        """Keep the store; nothing is read or written yet.

        Args:
            store: Where the rows are added. Rows of its extra stores count like its own.
        """
        self._store = store

    def mark(
        self,
        item: str,
        venue: str,
        scope: str,
        interval: Interval,
        *,
        rows: int,
        bytes: int,  # ruff: ignore[builtin-parameter-shadowing]
        now: datetime,
    ) -> None:
        """Record a stretch as done: it was asked and answered.

        Done wins over a gap, also over one with the same stretch and ``now``.

        Args:
            item: What was asked, such as ``"option_trades"``.
            venue: Who was asked.
            scope: For which instrument, asset or other part of the venue.
            interval: ``(start, end)`` with a length.
            rows: How many rows came, an integer; zero is an answer.
            bytes: How many bytes came, an integer.
            now: When it was asked.

        Raises:
            SchemaError: A stamp without a time zone, an interval without length or reversed, a count that is no
                integer or below zero, an item or scope that is blank or no text, a venue that cannot be one. A refusal
                of the disk is a ``StorageError``.
        """
        _check_names(item, scope)
        start, end = _checked(interval)
        if start == end:
            raise SchemaError(f"nothing is done in an interval without length, at {start.isoformat()}")
        for count in (rows, bytes):  # NumPy counts a timedelta64 among its integers
            if not isinstance(count, (int, np.integer)) or isinstance(count, (bool, np.timedelta64)):
                raise SchemaError(f"a count is an integer, not {count!r}")
        if rows < 0 or bytes < 0:
            raise SchemaError(f"a count below zero: rows {rows}, bytes {bytes}")
        pieces: list[tuple] = [(low, high, "done", None, None, None, None) for low, high in _by_month(start, end)]
        pieces[0] = (*pieces[0][:5], rows, bytes)
        self._append(item, venue, scope, utc(now), pieces)

    def mark_gaps(self, item: str, venue: str, scope: str, gaps: Iterable[Gap], *, now: datetime) -> None:
        """Record what was asked and did not come; no gap, no write.

        Gaps of the same interval become one row: the reason of the first, and a ``detail`` that lists each as
        ``"reason: detail"``, or ``"reason"`` without a detail.

        The gaps of one stretch belong in one call: of two calls with one ``now``, one row is read, that with the first
        reason and detail in the order of text, whichever call came first. A done stretch with the same ``now`` is read
        before a gap.

        Args:
            item: What was asked.
            venue: Who was asked.
            scope: For which instrument, asset or other part of the venue.
            gaps: As a ``Batch`` returns them; one may be an instant.
            now: When it was asked. A ``now`` without a time zone, an item or scope that is blank or no text and a
                venue that cannot be one are a ``SchemaError``, a refusal of the disk is a ``StorageError``.
        """
        _check_names(item, scope)
        retrieved = utc(now)
        asked: defaultdict[Interval, list[Gap]] = defaultdict(list)
        for gap in gaps:  # after the split, so that two gaps never give two rows with one key
            for piece in _by_month(gap.start, gap.end):
                asked[piece].append(gap)
        pieces = [
            (low, high, "gap", held[0].reason, "; ".join(map(_described, held)), None, None)
            for (low, high), held in asked.items()
        ]
        if pieces:
            self._append(item, venue, scope, retrieved, pieces)

    def missing(self, item: str, venue: str, scope: str, interval: Interval) -> tuple[Interval, ...]:
        """The stretches of an interval that are not done; a gap is missing too.

        Only the months that the interval touches are read.

        Args:
            item: What was asked.
            venue: Who was asked.
            scope: For which instrument, asset or other part of the venue.
            interval: ``(start, end)``.

        Returns:
            As ``subtract`` gives them, in UTC. An item or scope that is blank or no text is a ``SchemaError``; it
            raises what ``subtract`` and ``Store.read`` raise.
        """
        _check_names(item, scope)
        start, end = _checked(interval)
        # An instant is held by a row that starts at it, which a read up to `end` would leave out.
        reach = end
        if start == end:
            reach = end + _TICK if end < _LAST else None  # nothing is later than the last stamp
        done = self._done(item, venue, scope, start=_month(start), end=reach)
        return subtract((start, end), zip(_stamps(done["start"]), _stamps(done["end"]), strict=True))

    def gaps(self, item: str | None = None, *, since: datetime | None = None) -> pd.DataFrame:
        """What was asked, did not come and is not done since.

        Args:
            item: Only this item.
            since: Read only from the month of this stamp on: a row that starts before that month does not count, so a
                joined gap is cut at the edge of that month.

        Returns:
            The columns item, venue, scope, start, end, reason, detail and retrieved_at, sorted by item, venue, scope
            and start. The stretches of one item, venue and scope do not overlap; where several gaps lie over one, the
            latest ``now`` gives reason and detail, then the first of reason and detail in the order of text. An
            instant has a row of its own, also inside a longer gap, unless a done stretch holds it. Neighbouring gaps
            with the same reason, detail and ``now`` are shown as one stretch, also when they were given as several. A
            ``since`` without a time zone is a ``SchemaError``; it raises what ``Store.read`` raises.
        """
        first = None if since is None else _month(utc(since))
        rows = self._store.read("coverage", start=first)
        if item is not None:
            rows = rows[rows["item"] == item]
        done: defaultdict[tuple[str, str, str], list[Interval]] = defaultdict(list)
        asked: defaultdict[tuple[str, str, str], list[tuple[datetime, datetime, _Why]]] = defaultdict(list)
        texts = (rows[name].tolist() for name in ("item", "venue", "scope", "state", "reason", "detail"))
        stamps = (_stamps(rows[name]) for name in ("start", "end", "retrieved_at"))
        for name, venue, scope, state, reason, detail, start, end, retrieved in zip(*texts, *stamps, strict=True):
            if state == "done":
                done[name, venue, scope].append((start, end))
            else:
                asked[name, venue, scope].append((start, end, (reason, detail, retrieved)))
        found = [
            (*key, start, end, *why)
            for key in sorted(asked)
            for start, end, why in _still_open(asked[key], done.get(key, []))
        ]
        kinds = empty_frame("coverage").dtypes
        return pd.DataFrame(
            {name: pd.Series([row[at] for row in found], dtype=kinds[name]) for at, name in enumerate(_GAP_COLUMNS)}
        )

    def last_end(self, item: str, venue: str, scope: str, *, since: datetime | None = None) -> datetime | None:
        """The greatest end of what is done; holes before it do not matter here, ``missing`` finds them.

        Args:
            item: What was asked.
            venue: Who was asked.
            scope: For which instrument, asset or other part of the venue.
            since: Read only from the month of this stamp on: a row that starts before that month does not count.

        Returns:
            The end in UTC, or None if nothing is done there. With ``since``, None means nothing done since that month,
            which can also be "done, but earlier": ask again without ``since`` to tell the two apart. An item or scope
            that is blank or no text and a ``since`` without a time zone are a ``SchemaError``; it raises what
            ``Store.read`` raises.
        """
        _check_names(item, scope)
        first = None if since is None else _month(utc(since))
        ends = _stamps(self._done(item, venue, scope, start=first)["end"])
        return max(ends, default=None)

    def _done(
        self, item: str, venue: str, scope: str, *, start: datetime | None, end: datetime | None = None
    ) -> pd.DataFrame:
        rows = self._store.read("coverage", venue=venue, start=start, end=end)
        return rows[(rows["item"] == item) & (rows["scope"] == scope) & (rows["state"] == "done")]

    def _append(self, item: str, venue: str, scope: str, retrieved: datetime, pieces: list[tuple]) -> None:
        """Add ``(start, end, state, reason, detail, rows, bytes)`` pieces with one append."""
        names = ["start", "end", "state", "reason", "detail", "rows", "bytes"]
        frame = pd.DataFrame(pieces, columns=names, dtype=object)  # object: no count passes through a float
        frame = frame.assign(item=item, venue=venue, scope=scope, retrieved_at=retrieved)
        self._store.append("coverage", frame[list(TABLES["coverage"].columns)])


def _checked[T: (int, datetime)](interval: tuple[T, T]) -> tuple[T, T]:
    """The interval with stamps in UTC; a reversed one is refused."""
    start, end = map(_in_utc, interval)
    if end < start:
        raise SchemaError(f"an interval ends ({end}) before it starts ({start})")
    return start, end


def _check_names(item: str, scope: str) -> None:
    for what, name in (("item", item), ("scope", scope)):
        if not isinstance(name, str) or not name.strip():
            raise SchemaError(f"{what} is a text that is not blank, not {name!r}")


def _in_utc[T](value: T) -> T:
    return cast("T", utc(value)) if isinstance(value, datetime) else value


def _month(stamp: datetime) -> datetime:
    """The first instant of the month of a stamp."""
    return stamp.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def _by_month(start: datetime, end: datetime) -> list[Interval]:
    """The interval, split where a month ends inside it."""
    pieces = []
    while (start.year, start.month) != (end.year, end.month):
        edge = _month(_month(start) + timedelta(days=32))
        if edge == end:
            break
        pieces.append((start, edge))
        start = edge
    pieces.append((start, end))
    return pieces


def _described(gap: Gap) -> str:
    return f"{gap.reason}: {gap.detail}" if gap.detail else gap.reason


def _stamps(column: pd.Series) -> list[datetime]:
    return column.dt.to_pydatetime().tolist()


def _union(parts: list[Interval]) -> list[Interval]:
    """Sorted stretches that neither overlap nor touch and cover what the parts cover."""
    found: list[Interval] = []
    for start, end in sorted(parts):
        if found and start <= found[-1][1]:
            found[-1] = (found[-1][0], max(found[-1][1], end))
        else:
            found.append((start, end))
    return found


def _latest(ranked: list[tuple[datetime, datetime, _Why]]) -> Iterator[tuple[datetime, datetime, _Why]]:
    """Disjoint stretches of rows with a length, the best first: each with what the best row over it says."""
    by_start = sorted(range(len(ranked)), key=lambda rank: ranked[rank][0])
    open_ranks: list[int] = []  # a heap; a row that has ended leaves it when it gets to the top
    taken = 0
    for low, high in pairwise(sorted({stamp for start, end, _ in ranked for stamp in (start, end)})):
        while taken < len(by_start) and ranked[by_start[taken]][0] <= low:
            heappush(open_ranks, by_start[taken])
            taken += 1
        while open_ranks and ranked[open_ranks[0]][1] <= low:
            heappop(open_ranks)
        if open_ranks:
            yield low, high, ranked[open_ranks[0]][2]


def _still_open(
    asked: list[tuple[datetime, datetime, _Why]], done: list[Interval]
) -> list[tuple[datetime, datetime, _Why]]:
    """The gap rows of one item, venue and scope as disjoint stretches without what is done."""
    covered = _union(done)
    starts, ends = [start for start, _ in covered], [end for _, end in covered]
    ranked = sorted(asked, key=lambda row: row[2][:2])
    ranked.sort(key=lambda row: row[2][2], reverse=True)  # stable: at one time, the order of reason and detail stays
    found: list[tuple[datetime, datetime, _Why]] = []
    for low, high, why in _latest([row for row in ranked if row[0] < row[1]]):
        # Only the done stretches that reach into this one, so that the cost does not grow with all of them.
        near = covered[bisect_right(ends, low) : bisect_left(starts, high)]
        for start, end in subtract((low, high), near):
            if found and found[-1][1] == start and found[-1][2] == why:  # pieces of one row
                found[-1] = (found[-1][0], end, why)
            else:
                found.append((start, end, why))
    instants: dict[datetime, _Why] = {}
    for start, end, why in ranked:
        if start == end:
            instants.setdefault(start, why)
    for stamp, why in instants.items():
        first = bisect_right(ends, stamp)
        if subtract((stamp, stamp), covered[first : first + 1]):
            found.append((stamp, stamp, why))
    return sorted(found, key=lambda row: row[:2])

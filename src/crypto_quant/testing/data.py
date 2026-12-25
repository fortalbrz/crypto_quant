"""The contract suite of data providers (design 7.1 and 14): schema, times, windows, gaps, sources and licences.

``data_checks`` lists the checks of the protocols that a source follows, and ``run_checks`` runs them. A check asks the
source when it runs; the answer for the whole window of the probe is asked once and shared, because a real venue limits
requests. None of this needs pytest, but each check can be a case of it.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta, timezone
from functools import partial
from typing import Any, NoReturn, cast
from urllib.parse import urlsplit

import pandas as pd

from crypto_quant._redact import clean
from crypto_quant.config.secrets import Env
from crypto_quant.errors import CryptoQuantError
from crypto_quant.instruments import InstrumentSpec
from crypto_quant.licence import Licence
from crypto_quant.models import TABLES, Batch, Gap, conform, utc
from crypto_quant.providers import base

__all__ = [
    "Check",
    "CheckResult",
    "ContractFailure",
    "data_checks",
    "run_checks",
]

_CLEANED = "_cleaned"
_DEPTH = 10  # the levels of a book that are asked for
_EAST = timezone(timedelta(hours=14))  # nowhere is a later date
_LONG_AGO = datetime(1900, 1, 1, tzinfo=UTC)  # no crypto market existed
_DAY = timedelta(days=1)
_UNITS = {"m": "minutes", "h": "hours", "d": "days", "w": "weeks"}
_HOUR = timedelta(hours=1)
_STRETCHES = ("bars", "funding", "open_interest")  # tables with a row for each interval
_SNAPSHOTS = ("instruments", "option_quotes", "venue_status", "book_snapshots")


class ContractFailure(CryptoQuantError, AssertionError):  # ruff: ignore[exception-class-without-error-suffix]
    """A source does not do what every provider has to do."""


@dataclass(frozen=True)
class Check:
    """One check: ``run`` returns when the source passes it and raises ``ContractFailure`` when not."""

    name: str  # "<table>.<check>", or "source.licence_record"
    run: Callable[[], None]


@dataclass(frozen=True)
class CheckResult:
    """What came out of one check."""

    name: str
    passed: bool
    detail: str  # empty when it passed


def _fail(asked: str, found: str, expected: str, rows: pd.DataFrame | None = None) -> NoReturn:
    examples = "" if rows is None or rows.empty else "\n" + rows.head(3).to_string(index=False)
    raise ContractFailure(f"asked {asked}; found {found}; expected {expected}{examples}")


def _count(rows: pd.DataFrame) -> str:
    return f"{len(rows)} row" if len(rows) == 1 else f"{len(rows)} rows"


class _Ask:
    """One method of the source with its arguments, but for the window."""

    def __init__(
        self,
        table: str,
        head: str,
        call: Callable[..., Any],
        *,
        windowed: bool = True,
        spec: InstrumentSpec | None = None,
        asked: Mapping[str, str] | None = None,
    ) -> None:
        self.table, self.head, self.call, self.windowed, self.spec = table, head, call, windowed, spec
        self.asked = asked or {}  # the columns that the question names, with what it asked
        self._whole: Batch | None = None

    def text(self, *window: datetime) -> str:
        return f"{self.head}{', '.join(stamp.isoformat() for stamp in window)})"

    def answer(self, *window: datetime) -> Batch:
        """What the source returns, when it has the shape of a ``Batch``."""
        asked = self.text(*window)
        try:
            batch = self.call(*window)
        except Exception as error:  # whatever the code of a provider raises
            raise ContractFailure(f"asked {asked}; found {type(error).__name__}: {error}; expected a Batch") from error
        if not isinstance(batch, Batch):
            _fail(asked, f"a {type(batch).__name__}", "a Batch")
        if not isinstance(batch.frame, pd.DataFrame):
            _fail(asked, f"a {type(batch.frame).__name__} as frame", "a DataFrame")
        if not (isinstance(batch.gaps, tuple) and all(isinstance(gap, Gap) for gap in batch.gaps)):
            # The types only: the content is foreign, and a text cut short can leave the first part of a key.
            found = f"a {type(batch.gaps).__name__} as gaps"
            if isinstance(batch.gaps, tuple):
                found = f"gaps of the types {sorted({type(gap).__name__ for gap in batch.gaps})}"
            _fail(asked, found, "a tuple of Gap")
        return batch

    def rows(self, batch: Batch, *window: datetime) -> pd.DataFrame:
        """The rows of an answer with the types of their table."""
        try:
            return conform(self.table, batch.frame)
        except Exception as error:  # a frame of any shape
            expected = f"rows that fit the table {self.table}"
            _fail(self.text(*window), f"{type(error).__name__}: {error}", expected)

    def whole(self, probe: base.Probe) -> tuple[str, Batch, pd.DataFrame]:
        """The answer for the whole window of the probe, or the snapshot: what was asked, the answer, its rows."""
        window = (probe.start, probe.end) if self.windowed else ()
        if self._whole is None:
            self._whole = self.answer(*window)
        return self.text(*window), self._whole, self.rows(self._whole, *window)


def _asks(source: base.Source, probe: base.Probe) -> list[_Ask]:
    """What the source is asked for: the methods of its protocols that the probe has a thing for."""
    found: list[_Ask] = []
    if isinstance(source, base.InstrumentSource):
        found.append(_Ask("instruments", "instruments(", source.instruments, windowed=False))
    if probe.spec is not None:
        found += _of_instrument(source, probe.spec, probe.interval)
    if probe.asset_id is not None:
        found += _of_asset(source, probe.asset_id)
    series = probe.series_id
    if series is not None and isinstance(source, base.SeriesSource):
        values = partial(source.series, series)
        found.append(_Ask("series", f"series({series!r}, ", values, asked={"series_id": series}))
    if isinstance(source, base.StatusSource):
        found.append(_Ask("venue_status", "status(", source.status, windowed=False))
    return found


def _of_instrument(source: base.Source, spec: InstrumentSpec, interval: str) -> list[_Ask]:
    one, found = spec.instrument_id, []

    def add(table: str, head: str, call: Callable[..., Any], *, windowed: bool = True, **asked: str) -> None:
        named = {"instrument_id": one, **asked}
        found.append(_Ask(table, head, call, windowed=windowed, spec=spec, asked=named))

    if isinstance(source, base.BarSource):
        bars = partial(source.bars, spec, "trade", interval)
        add("bars", f"bars({one}, 'trade', {interval!r}, ", bars, price_type="trade", interval=interval)
    if isinstance(source, base.FundingSource) and spec.kind == "perp":
        add("funding", f"funding({one}, ", partial(source.funding, spec))
    if isinstance(source, base.OpenInterestSource) and spec.kind != "spot":  # a spot has none
        add("open_interest", f"open_interest({one}, ", partial(source.open_interest, spec))
    if isinstance(source, base.TradeSource):
        add("trades", f"trades({one}, ", partial(source.trades, spec))
    if isinstance(source, base.BookSource):
        add("book_snapshots", f"book({one}, {_DEPTH}", partial(source.book, spec, _DEPTH), windowed=False)
    if isinstance(source, base.BookHistorySource):
        history = partial(source.book_history, spec, _DEPTH)
        add("book_snapshots", f"book_history({one}, {_DEPTH}, ", history)
    return found


def _of_asset(source: base.Source, asset: str) -> list[_Ask]:
    found = []
    if isinstance(source, base.OptionChainSource):
        chain = partial(source.option_chain, asset)
        found.append(_Ask("option_quotes", f"option_chain({asset!r}", chain, windowed=False))
    if isinstance(source, base.OptionHistorySource):
        past = partial(source.option_history, asset)
        found.append(_Ask("option_quotes", f"option_history({asset!r}, ", past))
    if isinstance(source, base.TradeSource):
        found.append(_Ask("trades", f"trades({asset!r}, ", partial(source.trades, asset)))
    if isinstance(source, base.AssetSource):
        daily = partial(source.asset_daily, asset)
        found.append(_Ask("asset_daily", f"asset_daily({asset!r}, ", daily, asked={"asset_id": asset}))
    return found


def _schema(asks: list[_Ask], probe: base.Probe) -> None:
    for ask in asks:
        ask.whole(probe)  # its rows are conformed


def _has_rows(asks: list[_Ask], probe: base.Probe) -> None:
    for ask in asks:
        asked, batch, rows = ask.whole(probe)
        if rows.empty:
            why = "; ".join(f"{gap.reason}: {gap.detail}" for gap in batch.gaps[:3]) or "no gap"
            _fail(asked, f"no row ({why})", "at least one row, or nothing was tested")


def _interval(asked: str, probe: base.Probe) -> timedelta:
    parts = re.fullmatch(r"([1-9]\d*)([mhdw])", probe.interval)
    if not parts:
        _fail(asked, f"the interval {probe.interval!r} of the probe", "a number and m, h, d or w")
    return timedelta(**{_UNITS[parts[2]]: int(parts[1])})


def _as_asked(asks: list[_Ask], probe: base.Probe) -> None:
    for ask in asks:
        asked, _, rows = ask.whole(probe)
        for column, value in ask.asked.items():
            bad = rows[rows[column] != value]
            if len(bad):
                found = f"the {column} {bad[column].iloc[0]!r} in {_count(bad)}"
                _fail(asked, found, f"{column} {value!r}, as asked", bad[list(TABLES[ask.table].key)])
        if ask.table == "bars":
            bad = rows[rows["period_end"] != rows["period_start"] + _interval(asked, probe)]
            if len(bad):
                found = f"another length than {probe.interval} in {_count(bad)}"
                _fail(asked, found, "period_end = period_start + interval", bad[["period_start", "period_end"]])


def _order_of_times(asks: list[_Ask], probe: base.Probe) -> None:
    for ask in asks:
        asked, _, rows = ask.whole(probe)
        if "period_end" in rows:
            # A bar is never known before it is closed; of other rows that holds when the source says "rule".
            bad = rows[((ask.table == "bars") | (rows["pit"] == "rule")) & (rows["available_at"] < rows["period_end"])]
            if len(bad):
                shown = bad[["period_end", "available_at", "pit"]]
                found = f"available_at before period_end in {_count(bad)}"
                _fail(asked, found, "period_end <= available_at", shown)
        bad = rows[(rows["pit"] == "seen") & (rows["retrieved_at"] < rows["available_at"])]
        if len(bad):
            found = f"retrieved_at before available_at in {_count(bad)}"
            shown = bad[["available_at", "retrieved_at"]]
            _fail(asked, found, 'available_at <= retrieved_at where pit is "seen"', shown)


def _inside_window(asks: list[_Ask], probe: base.Probe) -> None:
    for ask in asks:
        if not ask.windowed:
            continue
        asked, _, rows = ask.whole(probe)
        column = TABLES[ask.table].time_column
        bad = rows[(rows[column] < probe.start) | (rows[column] >= probe.end)]
        if len(bad):
            found = f"{_count(bad)} outside the window"
            _fail(asked, found, f"start <= {column} < end", bad[list(TABLES[ask.table].key)])


def _joined(gaps: Iterable[tuple[datetime, datetime, str]]) -> list[tuple[datetime, datetime, str]]:
    """Gaps of one reason that touch or overlap are one."""
    found: list[tuple[datetime, datetime, str]] = []
    for start, end, reason in sorted(gaps, key=lambda gap: (gap[2], gap[0], gap[1])):
        if found and found[-1][2] == reason and start <= found[-1][1]:
            found[-1] = (found[-1][0], max(found[-1][1], end), reason)
        else:
            found.append((start, end, reason))
    return found


def _clipped(batch: Batch, start: datetime, end: datetime) -> list[tuple[datetime, datetime, str]]:
    """The gaps of an answer inside the window that was asked, those with a length."""
    cut = ((max(gap.start, start), min(gap.end, end), gap.reason) for gap in batch.gaps)
    return [gap for gap in cut if gap[0] < gap[1]]


def _comparable(table: str, rows: pd.DataFrame) -> pd.DataFrame:
    """The rows without what belongs to the call, in one order."""
    rows = rows.drop(columns=["retrieved_at", "first_seen_at"])
    rows.loc[rows["pit"] == "seen", "available_at"] = pd.NaT
    columns = dict.fromkeys([*(name for name in TABLES[table].key if name in rows), *map(str, rows.columns)])
    return rows.sort_values(list(columns), ignore_index=True)


def _split_equals_whole(asks: list[_Ask], probe: base.Probe) -> None:
    for ask in asks:
        if not ask.windowed:
            continue
        _, batch, rows = ask.whole(probe)
        column = TABLES[ask.table].time_column
        cuts = [probe.start + (probe.end - probe.start) / 2]
        standing = rows.loc[(rows[column] > probe.start) & (rows[column] < probe.end), column].sort_values()
        if len(standing):  # also a cut on which a row stands
            cuts.append(standing.iloc[len(standing) // 2].to_pydatetime())
        shortest = _one_interval(ask, rows, probe)
        whole = _comparable(ask.table, rows)
        whole_gaps = _joined(_clipped(batch, probe.start, probe.end))
        for cut in dict.fromkeys(cuts):
            parts, gaps = [], []
            for window in ((probe.start, cut), (cut, probe.end)):
                half = ask.answer(*window)
                parts.append(ask.rows(half, *window))
                gaps += _clipped(half, *window)
            halves = _comparable(ask.table, pd.concat(parts, ignore_index=True))
            asked = f"{ask.text(probe.start, probe.end)} whole and cut at {cut.isoformat()}"
            if not whole.equals(halves):
                both = pd.concat([whole.assign(only_in="whole"), halves.assign(only_in="halves")])
                odd = both.drop_duplicates(subset=list(whole.columns), keep=False)
                shown = odd[["only_in", *(name for name in TABLES[ask.table].key if name in odd)]]
                found = f"{_count(whole)} in the whole and {_count(halves)} in the two halves, not the same"
                _fail(asked, found, "the same rows", shown)
            # A part may name more, and less only a stretch in which no row can be.
            lost = [gap for gap in _unnamed(whole_gaps, gaps) if gap[1] - gap[0] >= shortest]
            if lost:
                found = f"{_spans(lost)} missing in the whole and not in the parts"
                _fail(asked, found, "the parts to name what the whole names, with its reason")


def _unnamed(
    whole: list[tuple[datetime, datetime, str]], parts: list[tuple[datetime, datetime, str]]
) -> list[tuple[datetime, datetime, str]]:
    """The stretches of ``whole`` that no gap of ``parts`` with the same reason covers."""
    named, found = _joined(parts), []
    for start, end, reason in _joined(whole):
        reached = start  # up to here the parts have said it
        for first, last, other in named:
            if other == reason and first < end and last > reached:
                if first > reached:
                    found.append((reached, first, reason))
                reached = last
        if reached < end:
            found.append((reached, end, reason))
    return found


def _one_interval(ask: _Ask, rows: pd.DataFrame, probe: base.Probe) -> timedelta:
    """The interval of a table with a row for each interval; one hour for the others."""
    if ask.table == "bars":
        return _interval(ask.head, probe)
    if ask.table == "funding" and rows["interval_h"].notna().any():
        return timedelta(hours=int(rows["interval_h"].max()))
    if ask.table == "open_interest" and probe.open_interest_interval is not None:
        return probe.open_interest_interval
    return _HOUR


def _spans(gaps: list[tuple[datetime, datetime, str]]) -> str:
    shown = ", ".join(f"{start.isoformat()} to {end.isoformat()} ({reason})" for start, end, reason in gaps[:3])
    return f"[{shown}{', ...' if len(gaps) > 3 else ''}]"


def _widths(ask: _Ask, asked: str, rows: pd.DataFrame, probe: base.Probe) -> tuple[list[datetime], list[timedelta]]:
    """The instants of the rows, in order, and the interval of each; without rows, one interval."""
    column = TABLES[ask.table].time_column
    if ask.table == "funding":
        if rows["interval_h"].isna().any():
            _fail(asked, "rows without interval_h", "the interval of every funding row")
        hours = rows.groupby(column)["interval_h"].max()
        schedule = ask.spec.funding_schedule if ask.spec else None
        widths = [timedelta(hours=int(value)) for value in hours] or [
            timedelta(hours=schedule.interval_h if schedule else 8)
        ]
        if min(widths) <= timedelta(0):
            _fail(asked, f"an interval_h of {hours.min()}", "an interval of at least 1 hour")
        return [stamp.to_pydatetime() for stamp in hours.index], widths
    if ask.table == "open_interest":
        width = cast("timedelta", probe.open_interest_interval)  # without it there is no such check
    else:
        width = _interval(asked, probe)
    times = [stamp.to_pydatetime() for stamp in rows[column].drop_duplicates().sort_values()]
    return times, [width] * max(len(times), 1)


def _missing(ask: _Ask, asked: str, rows: pd.DataFrame, probe: base.Probe) -> list[tuple[datetime, datetime]]:
    """The first and the last instant of each stretch at which a row is missing."""
    times, widths = _widths(ask, asked, rows, probe)
    start, end, tick = probe.start, probe.end, timedelta(microseconds=1)
    if not times:
        return [(start, end - widths[0])] if end - start > widths[0] else []
    found = []
    before = (times[0] - start) // widths[0]  # whole intervals before the first row
    if before > 0:
        found.append((times[0] - before * widths[0], times[0] - widths[0]))
    for number in range(len(times) - 1):
        one, other = times[number], times[number + 1]
        width = widths[number + 1]  # the interval that ends at the later row
        if other - one > width:
            # Where the interval changes, the first missing row may still follow the earlier one.
            found.append((min(one + widths[number], other - width), other - width))
    last, width = times[-1], widths[-1]
    after = (end - last - tick) // width
    first = last + width
    # The funding interval that runs at the clock of the source has no row yet.
    if ask.table == "funding" and first > rows["retrieved_at"].max():
        first, after = first + width, after - 1
    if after > 0:
        found.append((first, first + (after - 1) * width))
    return found


def _gap_is_reported(asks: list[_Ask], probe: base.Probe) -> None:
    for ask in asks:
        if ask.table in _SNAPSHOTS:
            if not ask.windowed:
                asked, batch, rows = ask.whole(probe)
                if rows.empty and not batch.gaps:
                    _fail(asked, "no row and no gap", "rows, or a gap that says why there are none")
            continue
        asked, batch, rows = ask.whole(probe)
        covered = _joined((gap.start, gap.end, "") for gap in batch.gaps if gap.start < gap.end)
        for first, last in _missing(ask, asked, rows, probe):
            # A missing bar leaves its whole interval open; a row of another table is missing at an instant.
            until = min(last + _interval(asked, probe), probe.end) if ask.table == "bars" else last
            if not any(start <= first and until <= end for start, end, _ in covered):
                found = f"no row from {first.isoformat()} to {last.isoformat()} and no gap for all of it"
                if ask.table == "funding":
                    found += " (period_end of funding is the nominal stamp; a late one belongs in ts_raw)"
                _fail(asked, found, "every stretch without rows to lie in a Gap")


def _source_named(asks: list[_Ask], probe: base.Probe, source: base.Source) -> None:
    licences = source.licences if isinstance(source.licences, Mapping) else {}
    known = [f"{source.name}:{family}" for family in licences]
    for ask in asks:
        asked, _, rows = ask.whole(probe)
        bad = rows[~rows["source"].isin(known)]
        if len(bad):
            found = f"the source {bad['source'].iloc[0]!r} in {_count(bad)}"
            _fail(asked, found, f"a source that has a licence: {', '.join(known) or 'none has one'}")


def _listing(ask: _Ask, instruments: _Ask | None, probe: base.Probe) -> tuple[datetime, datetime]:
    """A window before anything was listed: the day before the listing date, or a day long ago."""
    if ask.spec is not None and instruments is not None:
        rows = instruments.whole(probe)[2]
        mine = rows[rows["instrument_id"] == ask.spec.instrument_id].sort_values(["valid_from", "retrieved_at"])
        if len(mine) and mine["valid_from_basis"].iloc[0] == "venue":  # "first seen" is no listing date
            listed = mine["valid_from"].iloc[0].to_pydatetime()
            return listed - _DAY, listed
    return _LONG_AGO, _LONG_AGO + _DAY


def _empty_is_not_an_error(asks: list[_Ask], probe: base.Probe, instruments: _Ask | None) -> None:
    for ask in asks:
        if not ask.windowed:
            continue
        window = _listing(ask, instruments, probe)
        batch = ask.answer(*window)
        rows = ask.rows(batch, *window)
        if len(rows):
            _fail(ask.text(*window), _count(rows), "no row before the listing")
        if not batch.gaps:
            _fail(ask.text(*window), "no row and no gap", "a gap that says why there are none")


def _naive_time_refused(asks: list[_Ask], probe: base.Probe) -> None:
    for ask in asks:
        if not ask.windowed:
            continue
        start, end = utc(probe.start), utc(probe.end)
        for window in ((start.replace(tzinfo=None), end), (start, end.replace(tzinfo=None))):
            expected = "a CryptoQuantError or ValueError for a time without a zone"
            try:
                ask.call(*window)
            except (CryptoQuantError, ValueError):
                continue
            except Exception as error:  # whatever the code of a provider raises
                _fail(ask.text(*window), f"{type(error).__name__}: {error}", expected)
            _fail(ask.text(*window), "an answer", expected)


def _licence_record(source: base.Source, today: date) -> None:
    asked = f"the licences of {source.name!r}"
    licences = source.licences
    if not (isinstance(licences, Mapping) and licences):
        _fail(asked, repr(licences), "a Licence for each family of endpoints")
    for family, licence in licences.items():
        if not isinstance(licence, Licence):
            _fail(asked, f"{family}: {licence!r}", "a Licence")
        address = urlsplit(licence.terms_url)
        if address.scheme not in {"http", "https"} or not address.netloc:
            _fail(asked, f"{family}: terms_url {licence.terms_url!r}", "the URL of the terms")
        if licence.read_on > today:
            _fail(asked, f"{family}: read_on {licence.read_on}", f"a date that is not after {today}")


def _named(source: base.Source, entry: str) -> None:
    if source.name != entry:
        _fail("the source", f"the name {source.name!r}", f"{entry!r}, the name of its entry, which stands in the store")


def data_checks(
    source: base.Source, probe: base.Probe, *, now: datetime, entry: str | None = None
) -> tuple[Check, ...]:
    """The checks of a source, by the protocols that it follows. Nothing is asked until a check runs.

    Args:
        source: The provider.
        probe: The window and the things to ask for; a None in it leaves out the checks that need it.
        now: The time of the check, aware; it decides only whether a licence is dated in the future. It is not the clock
            of the source.
        entry: The name under which the source is or will be registered; None leaves out the check "source.name".

    Returns:
        The checks, named "<table>.<check>", and last those of the source: "source.name" and "source.licence_record". A
        ``now`` without a time zone is a ``SchemaError``.
    """
    return _data_checks(source, probe, now, None, entry)


def _data_checks(
    source: base.Source, probe: base.Probe, now: datetime, env: Env | None, entry: str | None = None
) -> tuple[Check, ...]:
    """``data_checks``, for a caller that knows the values that no text may show."""
    today = utc(now).astimezone(_EAST).date()
    tables: dict[str, list[_Ask]] = {}
    for ask in _asks(source, probe):
        tables.setdefault(ask.table, []).append(ask)
    instruments = tables["instruments"][0] if "instruments" in tables else None
    checks: list[Check] = []
    for table, asks in tables.items():
        windowed = any(ask.windowed for ask in asks)
        stretches = table in _STRETCHES and (table != "open_interest" or probe.open_interest_interval is not None)
        snapshot = table in _SNAPSHOTS and not all(ask.windowed for ask in asks)
        found: list[tuple[str, bool, Callable[[], None]]] = [
            ("schema", True, partial(_schema, asks, probe)),
            ("has_rows", True, partial(_has_rows, asks, probe)),
            ("as_asked", any(ask.asked for ask in asks), partial(_as_asked, asks, probe)),
            ("order_of_times", True, partial(_order_of_times, asks, probe)),
            ("inside_window", windowed, partial(_inside_window, asks, probe)),
            ("split_equals_whole", windowed, partial(_split_equals_whole, asks, probe)),
            ("gap_is_reported", stretches or snapshot, partial(_gap_is_reported, asks, probe)),
            ("source_named", True, partial(_source_named, asks, probe, source)),
            ("empty_is_not_an_error", windowed, partial(_empty_is_not_an_error, asks, probe, instruments)),
            ("naive_time_refused", windowed, partial(_naive_time_refused, asks, probe)),
        ]
        checks += [Check(f"{table}.{name}", run) for name, applies, run in found if applies]
    if entry is not None:
        checks.append(Check("source.name", partial(_named, source, entry)))
    checks.append(Check("source.licence_record", partial(_licence_record, source, today)))
    return tuple(Check(check.name, _guarded(check.run, env)) for check in checks)


def _guarded(check: Callable[[], None], env: Env | None) -> Callable[[], None]:
    """Let only a cleaned ``ContractFailure`` leave a check.

    The text of a source is foreign. pytest prints the chain of an error and the arguments of each frame, so the failure
    is raised anew, here, outside the ``except`` and in a function without arguments.
    """

    def run() -> None:
        try:
            check()
        except Exception as error:
            # Cleaned at once: `pytest -l` prints the variables of this frame.
            said = clean(str(error) if isinstance(error, ContractFailure) else f"{type(error).__name__}: {error}", env)
        else:
            return
        raise ContractFailure(said)

    setattr(run, _CLEANED, True)  # so that its text is not cleaned a second time
    return run


def run_checks(checks: Iterable[Check]) -> tuple[CheckResult, ...]:
    """Run every check; a failure of one does not stop the others.

    Args:
        checks: Such as those of ``data_checks``.

    Returns:
        One result for each check, in their order. It never raises for what a check raises.
    """
    return _run_checks(checks, None)


def _run_checks(checks: Iterable[Check], env: Env | None) -> tuple[CheckResult, ...]:
    """``run_checks``, for a caller that knows the values that no text may show."""
    results = []
    for check in checks:
        try:
            check.run()
        except Exception as error:  # whatever the check or the source raises
            said = f"{type(error).__name__}: {error}"
            if not getattr(check.run, _CLEANED, False):
                said = clean(said, env)
            results.append(CheckResult(check.name, False, said))
        else:
            results.append(CheckResult(check.name, True, ""))
    return tuple(results)

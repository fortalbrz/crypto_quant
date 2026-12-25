"""Time vocabulary, table schemas and the values that providers return (design 6.1 and 6.3).

All stamps are UTC, ``timestamp[us, UTC]``. Each column has one of five Arrow types; its pandas side is in ``_DTYPES``:
stamps (missing is NaT), ``float64`` (NaN), ``Int64`` and ``boolean`` (NA), and ``str`` (NaN).
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from types import MappingProxyType
from typing import Literal, Protocol, cast

import numpy as np
import pandas as pd
import pyarrow as pa

from crypto_quant.errors import SchemaError

__all__ = [
    "TABLES",
    "Batch",
    "Clock",
    "Download",
    "Gap",
    "GapReason",
    "SystemClock",
    "TableSchema",
    "conform",
    "empty_frame",
    "utc",
]


class Clock(Protocol):
    """Where a function that needs the time gets it."""

    def now(self) -> datetime:
        """The present instant, aware, in UTC."""
        ...


class SystemClock:
    """The clock of the machine; nothing else in the package calls ``datetime.now``."""

    def now(self) -> datetime:
        """The present instant, aware, in UTC."""
        return datetime.now(UTC)


def utc(value: datetime) -> datetime:
    """Convert a stamp to UTC, without cutting anything.

    Args:
        value: A stamp with a time zone.

    Returns:
        The same instant in UTC.

    Raises:
        SchemaError: Not a stamp with a time zone (also NaT), finer than a microsecond, or out of range in UTC.
    """
    if not isinstance(value, datetime) or pd.isna(value) or value.utcoffset() is None:
        raise SchemaError(f"not a stamp with a time zone: {value!r}")
    if getattr(value, "nanosecond", 0):
        raise SchemaError(f"a stamp finer than a microsecond: {value!r}")
    try:
        return value.astimezone(UTC)
    except (OverflowError, ValueError):
        raise SchemaError(f"a stamp out of range in UTC: {value!r}") from None


# A venue is the name of a folder. Windows keeps the device names, and "none" is the folder of tables without a venue.
_VENUE = re.compile(r"(?!(?:con|prn|aux|nul|com[1-9]|lpt[1-9]|none)\Z)[a-z0-9][a-z0-9_-]*")


def _is_venue(name: str) -> bool:
    """Whether a text can name a venue, in the store and in an ``instrument_id``."""
    return _VENUE.fullmatch(name) is not None


@dataclass(frozen=True)
class TableSchema:
    """The columns of a table and how its rows are told apart."""

    name: str
    key: tuple[str, ...]
    columns: Mapping[str, pa.DataType]  # the common columns included
    time_column: str  # what `read` filters and what gives the month
    versioned: bool  # True: every version is kept, so a row is unique on key + retrieved_at


_STAMP = pa.timestamp("us", tz="UTC")
_NUMBER = pa.float64()
_COUNT = pa.int64()
_FLAG = pa.bool_()
_TEXT = pa.string()

_DTYPES = {_STAMP: "datetime64[us, UTC]", _NUMBER: "float64", _COUNT: "Int64", _FLAG: "boolean", _TEXT: "str"}

_COMMON = {
    "venue": _TEXT,
    "instrument_id": _TEXT,
    "source": _TEXT,
    "available_at": _STAMP,
    "first_seen_at": _STAMP,
    "retrieved_at": _STAMP,
    "pit": _TEXT,
}
# Series, assets and venues are no instruments.
_NO_INSTRUMENT = {name: kind for name, kind in _COMMON.items() if name != "instrument_id"}
_PIT = ("seen", "rule")
_YEARS = (1, 9999)  # what datetime, a folder name and a file name can hold


def _table(
    name: str,
    key: str,
    columns: Mapping[str, pa.DataType],
    *,
    common: Mapping[str, pa.DataType] = _COMMON,
    time_column: str = "period_end",
    versioned: bool = False,
) -> TableSchema:
    every = MappingProxyType({**common, **columns})
    return TableSchema(name, tuple(key.split()), every, time_column, versioned)


def _columns(kind: pa.DataType, names: str) -> dict[str, pa.DataType]:
    return dict.fromkeys(names.split(), kind)


TABLES: Mapping[str, TableSchema] = MappingProxyType(
    {
        table.name: table
        for table in (
            # The fields of InstrumentSpec (design 6.2): a Decimal is exact text, a nested field is JSON text.
            _table(
                "instruments",
                "instrument_id valid_from",
                {
                    **_columns(_TEXT, "symbol kind asset_id asset_class base quote settle"),
                    "inverse": _FLAG,
                    **_columns(_TEXT, "multiplier qty_unit qty_step min_qty min_notional price_rule calendar"),
                    "expiry": _STAMP,
                    **_columns(_TEXT, "strike option_type funding_schedule fee_schedule maintenance_tiers"),
                    **_columns(_STAMP, "valid_from valid_to"),
                    "valid_from_basis": _TEXT,
                },
                time_column="retrieved_at",
                versioned=True,
            ),
            _table(
                "bars",
                "instrument_id price_type interval period_start",
                {
                    **_columns(_TEXT, "price_type interval"),
                    **_columns(_STAMP, "period_start period_end"),
                    **_columns(_NUMBER, "open high low close volume_base volume_quote"),
                    "trades": _COUNT,
                    "taker_buy_base": _NUMBER,
                    "is_final": _FLAG,
                },
                time_column="period_start",
            ),
            _table(
                "funding",
                "instrument_id kind period_end",
                {
                    "kind": _TEXT,
                    **_columns(_STAMP, "period_end ts_raw"),
                    "rate": _NUMBER,
                    "interval_h": _COUNT,
                    "ref_price": _NUMBER,
                    "ref_kind": _TEXT,
                },
            ),
            _table(
                "open_interest",
                "instrument_id period_end",
                {
                    "period_end": _STAMP,
                    **_columns(_NUMBER, "oi_base oi_quote raw_value"),
                    "raw_unit": _TEXT,
                    "sides_raw": _COUNT,
                },
            ),
            _table(
                "option_quotes",
                "instrument_id period_end",
                {
                    "period_end": _STAMP,
                    **_columns(_NUMBER, "bid ask mark"),
                    "price_unit": _TEXT,
                    **_columns(_NUMBER, "bid_iv ask_iv mark_iv forward index_price oi_base"),
                    "oi_period_end": _STAMP,
                    **_columns(_NUMBER, "delta gamma vega theta"),
                    "greeks_source": _TEXT,
                },
            ),
            _table(
                "trades",
                "instrument_id venue_trade_id",
                {
                    "venue_trade_id": _TEXT,
                    **_columns(_STAMP, "ts_raw period_end"),
                    "price": _NUMBER,
                    "price_unit": _TEXT,
                    **_columns(_NUMBER, "qty_base raw_qty"),
                    **_columns(_TEXT, "raw_unit side"),
                    **_columns(_NUMBER, "iv mark index_price"),
                    **_columns(_FLAG, "is_block is_liquidation"),
                },
            ),
            _table(
                "series",
                "venue series_id period_end",
                {"series_id": _TEXT, **_columns(_STAMP, "period_end period_start"), "value": _NUMBER, "unit": _TEXT},
                common=_NO_INSTRUMENT,
                versioned=True,
            ),
            _table(
                "asset_daily",
                "venue asset_id period_end",
                {
                    "asset_id": _TEXT,
                    "period_end": _STAMP,
                    **_columns(_NUMBER, "price_usd cap_usd"),
                    "cap_kind": _TEXT,
                    **_columns(_NUMBER, "supply volume_usd"),
                },
                common=_NO_INSTRUMENT,
                versioned=True,
            ),
            _table(
                "venue_status",
                "venue period_end item",
                {"period_end": _STAMP, **_columns(_TEXT, "item state detail")},
                common=_NO_INSTRUMENT,
            ),
            _table(
                "book_snapshots",
                "instrument_id period_end side level",
                {
                    "period_end": _STAMP,
                    "side": _TEXT,
                    **_columns(_COUNT, "level sequence"),
                    **_columns(_NUMBER, "price size_base"),
                },
            ),
            _table(
                "downloads",
                "url retrieved_at",
                {
                    "url": _TEXT,
                    "retrieved_at": _STAMP,
                    "bytes": _COUNT,
                    **_columns(_TEXT, "sha256 terms_version"),
                    "rows": _COUNT,
                },
                common={},
                time_column="retrieved_at",
            ),
            _table(
                "coverage",
                "item venue scope start end retrieved_at",
                {
                    **_columns(_TEXT, "item venue scope"),
                    **_columns(_STAMP, "start end retrieved_at"),
                    **_columns(_TEXT, "state reason detail"),
                    **_columns(_COUNT, "rows bytes"),
                },
                common={},
                time_column="start",
            ),
        )
    }
)


def _schema(table: str) -> TableSchema:
    if table not in TABLES:
        raise SchemaError(f"table {table!r} does not exist")
    return TABLES[table]


def empty_frame(table: str) -> pd.DataFrame:
    """A frame without rows, with the columns and types of a table.

    Args:
        table: A name of ``TABLES``.

    Returns:
        The empty frame. An unknown table is a ``SchemaError``.
    """
    return pd.DataFrame({name: pd.Series(dtype=_DTYPES[kind]) for name, kind in _schema(table).columns.items()})


def conform(table: str, frame: pd.DataFrame) -> pd.DataFrame:
    """Check rows against a table and give them its types, without guessing and without changing a value.

    A column that holds no value at all is accepted whatever its type. A value of another type is converted only when
    that is exact: an integer to ``float64``, a whole float up to 2**53 to an integer, an aware stamp of another zone
    or resolution to UTC microseconds.

    Args:
        table: A name of ``TABLES``.
        frame: The rows, with exactly the columns of the table, in any order. It is not modified.

    Returns:
        The rows with the columns in the order of the schema, sorted by the key (a versioned table: then by
        ``retrieved_at``), with a fresh index.

        Anything else is a ``SchemaError`` that names the table, the column and the rows: a missing or unknown column,
        a value of a wrong type, a text that is not valid Unicode, a stamp without a time zone, finer than a
        microsecond or outside the years 1 to 9999, a missing value in a column of the key, a common column or the
        time column, a ``pit`` other than "seen" and "rule", an ``instrument_id`` that does not begin with the venue of
        its row and ":", a duplicate key.
    """
    schema = _schema(table)
    _check_columns(schema, list(frame.columns))
    rows = frame.reset_index(drop=True)  # from here on, a label is a position
    result = pd.DataFrame(
        {name: _column(table, name, rows[name], kind) for name, kind in schema.columns.items()}, index=rows.index
    )
    for name, kind in schema.columns.items():
        if kind == _STAMP:  # also a column that had the type already and was not converted
            year = result[name].dt.year
            _refuse(table, name, "a stamp outside the years 1 to 9999", (year < _YEARS[0]) | (year > _YEARS[1]))
    # The time column is required too: without it a row has no month to be stored in.
    for name in dict.fromkeys((*schema.key, schema.time_column, *(c for c in _COMMON if c != "instrument_id"))):
        if name in result:
            _refuse(table, name, "a missing value", result[name].isna())
    if "pit" in result:
        _refuse(table, "pit", 'a value other than "seen" and "rule"', ~result["pit"].isin(_PIT))
    if "venue" in result and "instrument_id" in result:
        _refuse_other_venue(table, result)
    unique = list(dict.fromkeys((*schema.key, "retrieved_at") if schema.versioned else schema.key))
    _refuse(table, ", ".join(unique), "a duplicate key", result.duplicated(unique))
    return result.sort_values(unique, ignore_index=True)


def _refuse_other_venue(table: str, rows: pd.DataFrame) -> None:
    """An id begins with the venue of its row; each distinct pair is looked at once."""
    pairs = rows[["venue", "instrument_id"]].drop_duplicates()
    wrong = [
        not name.startswith(f"{venue}:") for venue, name in zip(pairs["venue"], pairs["instrument_id"], strict=True)
    ]
    if any(wrong):
        bad = pd.MultiIndex.from_frame(rows[["venue", "instrument_id"]]).isin(pd.MultiIndex.from_frame(pairs[wrong]))
        _refuse(table, "instrument_id", "an id that does not begin with its venue and ':'", bad)


def _check_columns(schema: TableSchema, names: list[str]) -> None:
    faults = (
        ("missing column", [name for name in schema.columns if name not in names]),
        ("unknown column", [name for name in names if name not in schema.columns]),
        ("column given twice", sorted({name for name in schema.columns if names.count(name) > 1})),
    )
    for fault, found in faults:
        if found:
            raise SchemaError(f"table {schema.name}: {fault} {', '.join(map(repr, found))}")


def _refuse(table: str, column: str, problem: str, bad: pd.Series | np.ndarray) -> None:
    """Raise when a row is marked; the labels of ``bad``, if any, are positions."""
    marked = np.asarray(bad, dtype=bool)
    if not marked.any():
        return
    positions = bad.index[marked] if isinstance(bad, pd.Series) else np.flatnonzero(marked)
    count = len(positions)
    rows = "row" if count == 1 else "rows"
    raise SchemaError(f"table {table}, column {column}: {problem} in {count} {rows}, first at position {positions[0]}")


def _column(table: str, name: str, column: pd.Series, kind: pa.DataType) -> pd.Series:
    """One column with the pandas type of ``kind``."""
    dtype = _DTYPES[kind]
    if column.dtype == pd.api.types.pandas_dtype(dtype):
        return column
    values = column[column.notna()]
    if values.empty:
        return pd.Series(index=column.index, dtype=dtype)
    return _CONVERTERS[kind](table, name, values).reindex(column.index).rename(name)


def _require(table: str, name: str, values: pd.Series, types: tuple[type, ...], what: str) -> None:
    """Refuse every value that is not of ``types``; a bool counts only where a bool is asked for."""
    flags = bool in types

    def fits(value: object) -> bool:
        return isinstance(value, types) and (flags or not isinstance(value, bool))

    _refuse(table, name, f"a value that is not {what}", ~values.astype(object).map(fits).astype(bool))


def _numbers(table: str, name: str, values: pd.Series) -> None:
    if values.dtype.kind not in "iuf":
        _require(table, name, values, (int, float, np.integer, np.floating), "a number")


def _is_wide(dtype: object) -> bool:
    """Whether a float column is wider than float64, as ``longdouble`` is on Linux."""
    return getattr(dtype, "kind", "") == "f" and getattr(dtype, "itemsize", 8) > 8


def _keeps_value(number: float | np.number) -> bool:
    """Whether float64 holds a number, compared in a type that loses nothing."""
    if isinstance(number, (int, np.integer)):
        whole = int(number)  # NumPy would round the integer to a float before it compares
        return int(float(whole)) == whole
    return bool(np.longdouble(float(number)) == number)


def _floats(table: str, name: str, values: pd.Series) -> pd.Series:
    _numbers(table, name, values)
    try:
        with np.errstate(over="ignore"):  # a long double out of range is refused below
            result = values.astype("float64")
    except OverflowError:
        raise SchemaError(f"table {table}, column {name}: a number too large for float64") from None
    kind = values.dtype.kind
    if kind != "f" or _is_wide(values.dtype):
        # A column of integers can only have lost something from 2**53 on.
        suspects = values[np.abs(result.to_numpy()) >= 2**53] if kind in "iu" else values
        kept = suspects.astype(object).map(_keeps_value).astype(bool)
        _refuse(table, name, "a number that float64 cannot hold exactly", ~kept)
    return result


def _is_count(value: float | np.number) -> bool:
    if isinstance(value, (float, np.floating)):
        return bool(value.is_integer() and abs(value) <= 2**53)  # above, a float no longer tells integers apart
    return -(2**63) <= int(value) < 2**63


def _integers(table: str, name: str, values: pd.Series) -> pd.Series:
    _numbers(table, name, values)
    kind = values.dtype.kind
    if kind != "i":  # a signed integer column fits as it is
        if kind == "u":
            bad = values > np.iinfo(np.int64).max
        elif kind == "f" and not _is_wide(values.dtype):
            numbers = values.to_numpy(dtype="float64")
            whole = np.isfinite(numbers) & (numbers == np.trunc(numbers)) & (np.abs(numbers) <= 2**53)
            bad = pd.Series(~whole, index=values.index)
        else:
            bad = ~values.astype(object).map(_is_count).astype(bool)
        _refuse(table, name, "a fraction or a number that int64 cannot hold exactly", bad)
    return values.astype("int64").astype("Int64")


def _booleans(table: str, name: str, values: pd.Series) -> pd.Series:
    if values.dtype.kind != "b":
        _require(table, name, values, (bool, np.bool_), "a bool")
    return values.astype("boolean")


def _is_unicode(text: str) -> bool:
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def _texts(table: str, name: str, values: pd.Series) -> pd.Series:
    if pd.api.types.infer_dtype(values, skipna=False) != "string":  # one pass in C for the usual object column
        _require(table, name, values, (str,), "a text")
    objects = values.astype(object)
    try:
        return objects.astype("str")
    except UnicodeEncodeError:  # half of a pair, as json.loads gives for a cut emoji
        _refuse(table, name, "a text that is not valid Unicode", ~objects.map(_is_unicode).astype(bool))
        raise


_EPOCH = datetime(1970, 1, 1)
_MICROSECOND = timedelta(microseconds=1)


def _microseconds(value: datetime) -> int:
    """Microseconds since 1970 in UTC of an aware stamp that has no nanoseconds, by integer arithmetic."""
    if isinstance(value, pd.Timestamp):
        return int(value.as_unit("us").asm8.astype("int64"))
    # utcoffset honours fold; comparing two stamps of one zone does not.
    return (value.replace(tzinfo=None) - _EPOCH - cast("timedelta", value.utcoffset())) // _MICROSECOND


def _stamps(table: str, name: str, values: pd.Series) -> pd.Series:
    """Aware stamps as UTC microseconds.

    No ``pd.to_datetime``: its cache takes the two 01:30 of an autumn clock change for one stamp.
    """
    finer = "a stamp finer than a microsecond"
    try:
        if isinstance(values.dtype, pd.DatetimeTZDtype):
            result = values.dt.tz_convert("UTC").dt.as_unit("us")
            nanoseconds = pd.DatetimeIndex(values).nanosecond
            _refuse(table, name, finer, pd.Series(nanoseconds != 0, index=values.index))
            return result
        objects = values.astype(object)
        _require(table, name, objects, (datetime,), "a stamp")
        naive = objects.map(lambda value: value.utcoffset() is None).astype(bool)
        _refuse(table, name, "a stamp without a time zone", naive)
        _refuse(table, name, finer, objects.map(lambda value: getattr(value, "nanosecond", 0) != 0).astype(bool))
        micros = np.array([_microseconds(value) for value in objects], dtype="int64")
    except (OverflowError, NotImplementedError, pd.errors.OutOfBoundsDatetime):  # pandas raises each for a far year
        raise SchemaError(f"table {table}, column {name}: a stamp out of range") from None
    return pd.Series(pd.DatetimeIndex(micros.view("datetime64[us]")).tz_localize("UTC"), index=values.index)


_CONVERTERS: Mapping[pa.DataType, Callable[[str, str, pd.Series], pd.Series]] = {
    _STAMP: _stamps,
    _NUMBER: _floats,
    _COUNT: _integers,
    _FLAG: _booleans,
    _TEXT: _texts,
}

GapReason = Literal["empty", "geo", "rate_limit", "error", "terms", "retired", "missed", "disk"]


@dataclass(frozen=True)
class Gap:
    """A stretch of time for which rows were asked and did not come, and why."""

    start: datetime
    end: datetime
    reason: GapReason
    detail: str = ""

    def __post_init__(self) -> None:
        """Hold both stamps in UTC.

        Raises:
            SchemaError: A stamp has no time zone, or the gap ends before it starts.
        """
        object.__setattr__(self, "start", utc(self.start))
        object.__setattr__(self, "end", utc(self.end))
        if self.end < self.start:
            raise SchemaError(f"a gap ends ({self.end.isoformat()}) before it starts ({self.start.isoformat()})")


@dataclass(frozen=True)
class Download:
    """One file or answer that was fetched; a row of the table ``downloads``."""

    url: str
    retrieved_at: datetime
    bytes: int
    sha256: str
    terms_version: str
    rows: int

    def __post_init__(self) -> None:
        """Hold the stamp in UTC; a stamp without a time zone raises ``SchemaError``."""
        object.__setattr__(self, "retrieved_at", utc(self.retrieved_at))


@dataclass(frozen=True)
class Batch:
    """What a provider returns: the rows, what is missing and what was fetched. The rows are not yet checked."""

    frame: pd.DataFrame
    gaps: tuple[Gap, ...] = ()
    downloads: tuple[Download, ...] = ()

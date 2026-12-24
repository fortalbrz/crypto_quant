"""``conform`` returns exactly the values that it was given, or raises ``SchemaError``."""

from __future__ import annotations

import random
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta, timezone
from fractions import Fraction
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pyarrow as pa
import pytest

from crypto_quant.errors import SchemaError
from crypto_quant.models import Download, Gap, conform, utc
from tests.table_samples import T0, filled_row

NY = ZoneInfo("America/New_York")
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
MICRO = timedelta(microseconds=1)
WIDE = np.finfo(np.longdouble).nmant > np.finfo(np.float64).nmant  # 80 bit on Linux, a plain double on Windows


def repeated(table: str, size: int) -> pd.DataFrame:
    """``size`` rows with different keys, which ``conform`` leaves in this order."""
    rows = filled_row(table).iloc[np.zeros(size, int)].reset_index(drop=True)
    if table == "trades":
        return rows.assign(venue_trade_id=[f"{i:04d}" for i in range(size)])
    return rows.assign(level=range(size))


def converted(column: str, values: pd.Series, table: str = "trades") -> pd.Series:
    return conform(table, repeated(table, len(values)).assign(**{column: values}))[column]


def test_both_hours_of_the_autumn_clock_change_are_kept():
    instants = [datetime(2025, 11, 2, 4, tzinfo=UTC) + timedelta(hours=i) for i in range(4)]
    given = [x.astimezone(NY) for x in instants for _ in range(20)] + [datetime(2026, 1, 1, tzinfo=UTC)]
    assert converted("ts_raw", pd.Series(given)).tolist() == [x.astimezone(UTC) for x in given]


def test_a_repeated_stamp_of_one_zone_is_not_refused():
    instants = [datetime(2025, 11, 2, 4, tzinfo=UTC) + timedelta(hours=i) for i in range(4)]
    given = [x.astimezone(NY) for x in instants for _ in range(20)]
    result = converted("ts_raw", pd.Series(given, dtype=object))
    assert result.tolist() == [x for x in instants for _ in range(20)]


def test_far_stamps_beside_a_nanosecond_timestamp_are_kept():
    far = datetime(2500, 1, 1, tzinfo=UTC)
    near = pd.Timestamp("2026-01-01", tz="UTC").as_unit("ns")
    for given in ([far, near], [near, far]):
        assert converted("ts_raw", pd.Series(given, dtype=object)).tolist() == given


@pytest.mark.parametrize("kind", [np.int64, np.uint64])
def test_a_numpy_integer_in_an_object_column_is_not_rounded(kind):
    with pytest.raises(SchemaError, match=r"raw_qty.*exactly.*1 row,.*position 1"):
        converted("raw_qty", pd.Series([kind(2), kind(10**18 + 1)], dtype=object))


@pytest.mark.skipif(not WIDE, reason="longdouble is float64 here")
@pytest.mark.parametrize("dtype", [np.longdouble, object])
def test_a_long_double_is_not_rounded(dtype):
    fine = np.longdouble(1) + np.finfo(np.longdouble).eps
    values = pd.Series(np.array([np.longdouble(1), fine], dtype=dtype))
    for column, table in (("raw_qty", "trades"), ("sequence", "book_snapshots")):
        with pytest.raises(SchemaError, match=rf"{column}.*1 row,.*position 1"):
            converted(column, values, table)


@pytest.mark.parametrize(
    "values",
    [
        pd.Series(["a", "cut \ud83d", "cut \ud83d"], dtype=object),
        pd.Series(pd.Categorical.from_codes([0, 1, 1], categories=pd.Index(["a", "cut \ud83d"], dtype=object))),
    ],
    ids=["object", "categorical"],
)
def test_a_lone_surrogate_is_a_schema_error(values):
    with pytest.raises(SchemaError, match=r"trades.*price_unit.*2 rows, first at position 1"):
        converted("price_unit", values)


@pytest.mark.parametrize(
    "value",
    [
        date(2026, 1, 1),
        "2026-01-01T00:00:00Z",
        1_700_000_000,
        None,
        [T0],
        datetime(1, 1, 1, tzinfo=timezone(timedelta(hours=5))),
        datetime(9999, 12, 31, 23, tzinfo=timezone(timedelta(hours=-5))),
        pd.Timestamp("2026-01-01 00:00:00.000000001", tz="UTC"),
    ],
)
def test_utc_raises_only_a_schema_error(value):
    for make in (utc, lambda v: Gap(v, T0, "empty"), lambda v: Download("u", v, 1, "0", "1", 1)):
        with pytest.raises(SchemaError):
            make(value)


@pytest.mark.parametrize("zone", ["UTC", "America/New_York"])
def test_an_arrow_stamp_out_of_range_is_a_schema_error(zone):
    with pytest.raises(SchemaError, match=r"trades.*ts_raw"):
        converted("ts_raw", arrow([10**17], pa.timestamp("s", tz=zone)))


# Randomised, with a fixed seed: exact values in every container that is accepted.

ZONES = (UTC, NY, ZoneInfo("America/Sao_Paulo"), timezone(timedelta(hours=5, minutes=30)))
FOLD = (datetime(2025, 11, 2, 5, 30, tzinfo=UTC) - EPOCH) // MICRO
STAMPS = (0, FOLD, FOLD + 3_600_000_000, -5_000_000_000_000_000, 16_725_225_600_000_000, 200_000_000_000_000_001)
NUMBERS = (
    0,
    1,
    -7,
    2**31 - 1,
    2**53,
    2**53 + 1,
    10**18 + 1,
    2**63 - 1,
    2**63,
    2**64 - 1,
    10**30,
    0.5,
    -0.0,
    3.0,
    1e300,
)
TEXTS = ("", "a", "é 中", "x\x00y", "cut \ud83d", "1")


def sample(rng: random.Random, pool: tuple[Any, ...]) -> list[Any]:
    few = rng.sample(pool, rng.randint(1, min(4, len(pool))))
    size = rng.choice((1, 2, rng.randint(3, 49), rng.randint(51, 200)))
    share = rng.choice((0.0, 0.0, 0.3, 1.0))
    return [None if rng.random() < share else rng.choice(few) for _ in range(size)]


def arrow(values: list[Any], kind: pa.DataType) -> pd.Series:
    return pa.array(values, kind).to_pandas(types_mapper=pd.ArrowDtype)


def stamp_column(rng: random.Random, micros: list[int | None]) -> pd.Series:
    """The instants in one of the containers; a unit holds them only when that cuts nothing."""
    present = [m for m in micros if m is not None]
    units = [unit for unit, step in (("s", 10**6), ("ms", 1000), ("us", 1)) if all(m % step == 0 for m in present)]
    if all(abs(m) < 9_000_000_000_000_000 for m in present):
        units.append("ns")
    zone = rng.choice(ZONES)
    one = rng.choice((NY, NY, *ZONES, None))  # None: a zone of its own for each value
    mixed = rng.random() < 0.5  # else only datetime objects, without a pandas Timestamp

    def stamp(m: int | None) -> object:
        if m is None:
            return None
        local = (EPOCH + m * MICRO).astimezone(one or rng.choice(ZONES))
        if not mixed or rng.random() < 0.5:
            return local
        fits = "ns" in units and abs(m) < 9_000_000_000_000_000
        return pd.Timestamp(local).as_unit("ns" if fits and rng.random() < 0.5 else "us")

    shape = rng.choice(("object", "typed", "arrow"))
    if shape == "object":
        return pd.Series([stamp(m) for m in micros], dtype=object)
    unit = rng.choice(units)
    utc_values = pd.Series([None if m is None else EPOCH + m * MICRO for m in micros], dtype="datetime64[us, UTC]")
    if shape == "typed":
        return utc_values.dt.tz_convert(zone).dt.as_unit(unit)
    name = "America/New_York" if zone is NY else "UTC"
    return arrow([None if m is None else EPOCH + m * MICRO for m in micros], pa.timestamp(unit, tz=name))


def number_column(rng: random.Random, values: list[Any]) -> pd.Series:
    """The numbers in a container that holds each of them exactly; an object column holds any."""
    present = [v for v in values if v is not None]
    scalars = (np.int64, np.uint64, np.int32, np.float32, np.float64, np.longdouble)

    def scalar(value: Any, kind: type[np.number]) -> Any:
        try:
            with np.errstate(all="ignore"):
                made: Any = kind(value)
            same = int(made) if isinstance(made, np.integer) else Fraction(*made.as_integer_ratio())
            return made if same == Fraction(value) else value
        except (OverflowError, ValueError):
            return value

    def integers(dtype: type[np.integer], *, masked: bool) -> pd.Series:
        # Through NumPy: pandas rounds a list that holds both small and very large integers through a float.
        data = np.array([0 if v is None else v for v in values], dtype=dtype)
        if not masked:
            return pd.Series(data)
        return pd.Series(pd.arrays.IntegerArray(data, np.array([v is None for v in values])))

    typed: list[Callable[[], pd.Series]] = []
    if all(isinstance(v, int) and -(2**63) <= v < 2**63 for v in present):
        typed += [lambda: integers(np.int64, masked=True), lambda: arrow(values, pa.int64())]
        if len(present) == len(values):
            typed.append(lambda: integers(np.int64, masked=False))
    if all(isinstance(v, int) and 0 <= v < 2**64 for v in present):
        typed += [lambda: integers(np.uint64, masked=True), lambda: arrow(values, pa.uint64())]
        if len(present) == len(values):
            typed.append(lambda: integers(np.uint64, masked=False))
    if all(isinstance(v, float) or abs(v) <= 2**53 for v in present):
        floats = [np.nan if v is None else float(v) for v in values]
        typed += [
            lambda: pd.Series(floats),
            lambda: pd.Series(floats, dtype="Float64"),
            lambda: arrow([None if v is None else float(v) for v in values], pa.float64()),
            lambda: pd.Series(np.array(floats, dtype=np.longdouble)),
        ]
    if typed and rng.random() < 0.5:
        return rng.choice(typed)()
    one = rng.choice((*scalars, None))  # None: a type of its own for each value
    made = [v if v is None else scalar(v, one or rng.choice(scalars)) for v in values]
    return pd.Series(made, dtype=object)


def text_column(rng: random.Random, values: list[Any]) -> pd.Series:
    shape: Any = rng.choice((object, "str", "string", "string[pyarrow]", "category", "arrow"))
    try:
        if shape == "arrow":
            return arrow(values, pa.large_string())
        return pd.Series(values, dtype=object).astype(shape)
    except UnicodeEncodeError:  # only an object column can hold a lone surrogate
        return pd.Series(values, dtype=object)


def flag_column(rng: random.Random, values: list[Any]) -> pd.Series:
    shape = rng.choice((object, "boolean", "arrow", "numpy"))
    if shape == "arrow":
        return arrow(values, pa.bool_())
    if shape == "numpy":
        return pd.Series([None if v is None else np.bool_(v) for v in values], dtype=object)
    return pd.Series(values, dtype=shape)


def got(result: pd.Series) -> list[Any]:
    """The values of a result: instants as integer microseconds, numbers as Fractions."""
    if isinstance(result.dtype, pd.DatetimeTZDtype):
        micros = result.dt.tz_localize(None).to_numpy().astype("int64").tolist()
        return [None if missing else m for m, missing in zip(micros, result.isna(), strict=True)]
    values = [None if pd.isna(v) else v for v in result.astype(object)]
    if result.dtype.kind in "if":
        return [None if v is None else Fraction(v) for v in values]
    return values


def outcome(table: str, column: str, given: pd.Series) -> list[Any] | None:
    """What ``conform`` made of the column; None for a ``SchemaError``, and any other error is a failure."""
    before = given.copy(deep=True)
    try:
        result = converted(column, given, table)
    except SchemaError:
        return None
    pd.testing.assert_series_equal(given, before)
    return got(result)


def test_random_stamps_keep_their_instant():
    rng = random.Random(1)  # ruff: ignore[suspicious-non-cryptographic-random-usage]
    for _ in range(100):
        micros = sample(rng, STAMPS if rng.random() < 0.7 else STAMPS[1:3])  # the two hours of the fold
        given = stamp_column(rng, micros)
        assert outcome("trades", "ts_raw", given) == micros, (given.dtype, given.tolist()[:5])


@pytest.mark.parametrize(("table", "column"), [("trades", "raw_qty"), ("book_snapshots", "sequence")])
def test_random_numbers_are_exact_or_refused(table, column):
    rng = random.Random(2)  # ruff: ignore[suspicious-non-cryptographic-random-usage]
    for _ in range(100):
        values = sample(rng, NUMBERS)
        given = number_column(rng, values)
        present = [v for v in values if v is not None]
        if column == "raw_qty":
            easy = all(float(v) == v for v in present)
        else:
            easy = all(v == int(v) and abs(v) <= 2**53 for v in present)
        result = outcome(table, column, given)
        exact = [None if v is None else Fraction(v) for v in values]
        assert result == exact or (result is None and not easy), (given.dtype, values[:5], result and result[:5])


def test_random_texts_are_the_same_or_refused():
    rng = random.Random(3)  # ruff: ignore[suspicious-non-cryptographic-random-usage]
    for _ in range(80):
        values = sample(rng, TEXTS)
        given = text_column(rng, values)
        broken = any(v is not None and "\ud83d" in v for v in values)
        assert outcome("trades", "price_unit", given) == (None if broken else values), (given.dtype, values[:5])


def test_random_flags_are_the_same():
    rng = random.Random(4)  # ruff: ignore[suspicious-non-cryptographic-random-usage]
    for _ in range(30):
        values = sample(rng, (True, False))
        assert outcome("trades", "is_block", flag_column(rng, values)) == values

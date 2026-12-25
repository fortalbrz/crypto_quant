"""The time vocabulary, the table schemas and the values that providers return."""

from __future__ import annotations

import ast
import dataclasses
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from crypto_quant.errors import SchemaError
from crypto_quant.models import TABLES, Batch, Download, Gap, SystemClock, conform, empty_frame, utc
from tests.table_samples import T0, filled_row

COMMON = ("venue", "instrument_id", "source", "available_at", "first_seen_at", "retrieved_at", "pit")
NO_COMMON = ("downloads", "coverage")
NO_INSTRUMENT = ("series", "venue_status", "asset_daily")
DTYPES = {
    pa.timestamp("us", tz="UTC"): "datetime64[us, UTC]",
    pa.float64(): "float64",
    pa.int64(): "Int64",
    pa.bool_(): "boolean",
    pa.string(): "str",
}
# The other columns of design 6.3, plus the keys; "instruments" holds the fields of 6.2.
KEYS = {
    "instruments": "instrument_id valid_from",
    "bars": "instrument_id price_type interval period_start",
    "funding": "instrument_id kind period_end",
    "open_interest": "instrument_id period_end",
    "option_quotes": "instrument_id period_end",
    "trades": "instrument_id venue_trade_id",
    "series": "venue series_id period_end",
    "asset_daily": "venue asset_id period_end",
    "venue_status": "venue period_end item",
    "book_snapshots": "instrument_id period_end side level",
    "downloads": "url retrieved_at",
    "coverage": "item venue scope start end retrieved_at",
}
COLUMNS = {
    "instruments": "symbol kind asset_id asset_class base quote settle inverse multiplier qty_unit qty_step min_qty "
    "min_notional price_rule calendar expiry strike option_type funding_schedule fee_schedule maintenance_tiers "
    "valid_to valid_from_basis",
    "bars": "period_end open high low close volume_base volume_quote trades taker_buy_base is_final",
    "funding": "ts_raw rate interval_h ref_price ref_kind",
    "open_interest": "oi_base oi_quote raw_value raw_unit sides_raw",
    "option_quotes": "bid ask mark price_unit bid_iv ask_iv mark_iv forward index_price oi_base oi_period_end delta "
    "gamma vega theta greeks_source",
    "trades": "ts_raw period_end price price_unit qty_base raw_qty raw_unit side iv mark index_price is_block "
    "is_liquidation",
    "series": "period_start value unit",
    "asset_daily": "price_usd cap_usd cap_kind supply volume_usd",
    "venue_status": "state detail",
    "book_snapshots": "sequence price size_base",
    "downloads": "bytes sha256 terms_version rows",
    "coverage": "state reason detail rows bytes",
}


def required(table: str) -> set[str]:
    schema = TABLES[table]
    common = () if table in NO_COMMON else (c for c in COMMON if c != "instrument_id")
    return {*schema.key, schema.time_column, *(c for c in common if c in schema.columns)}


def test_utc_converts_and_refuses_a_naive_stamp():
    converted = utc(datetime(2026, 1, 1, 9, tzinfo=timezone(timedelta(hours=-3))))
    assert converted == datetime(2026, 1, 1, 12, tzinfo=UTC)
    assert converted.utcoffset() == timedelta(0)
    every: tuple[Any, ...] = (datetime(2026, 1, 1), pd.NaT)
    for bad in every:
        with pytest.raises(SchemaError, match="time zone"):
            utc(bad)


def test_keys_name_existing_columns():
    assert all(set(t.key) <= set(t.columns) and t.time_column in t.columns for t in TABLES.values())


@pytest.mark.parametrize("table", [t for t in TABLES if t not in {*NO_COMMON, *NO_INSTRUMENT}])
def test_common_columns(table):
    common = {"venue", "instrument_id", "source", "available_at", "first_seen_at", "retrieved_at", "pit"}
    assert common <= set(TABLES[table].columns)


def test_the_system_clock_gives_utc():
    before = datetime.now(UTC)
    now = SystemClock().now()
    assert now.utcoffset() == timedelta(0)
    assert before <= now <= datetime.now(UTC)


def test_the_tables_of_the_milestone():
    assert set(TABLES) == set(KEYS)
    for name, table in TABLES.items():
        assert table.name == name
        assert table.key == tuple(KEYS[name].split()), name
        common = () if name in NO_COMMON else COMMON
        common = tuple(c for c in common if not (c == "instrument_id" and name in NO_INSTRUMENT))
        assert set(table.columns) == {*KEYS[name].split(), *COLUMNS[name].split(), *common}, name
        assert table.versioned == (name in {"instruments", "series", "asset_daily"})


def test_time_columns():
    expected = dict.fromkeys(TABLES, "period_end") | {
        "instruments": "retrieved_at",
        "bars": "period_start",
        "downloads": "retrieved_at",
        "coverage": "start",
    }
    assert {name: table.time_column for name, table in TABLES.items()} == expected


def test_the_schemas_cannot_be_changed():
    with pytest.raises(TypeError):
        TABLES["bars"] = TABLES["trades"]  # pyrefly: ignore[unsupported-operation]
    with pytest.raises(TypeError):
        TABLES["bars"].columns["open"] = pa.string()  # pyrefly: ignore[unsupported-operation]
    with pytest.raises(dataclasses.FrozenInstanceError):
        TABLES["bars"].versioned = True  # pyrefly: ignore[read-only]


def test_column_types():
    kinds = {(t, c): str(k) for t, table in TABLES.items() for c, k in table.columns.items()}
    counts = {("bars", "trades"), ("funding", "interval_h"), ("open_interest", "sides_raw"),
              ("book_snapshots", "level"), ("book_snapshots", "sequence"), ("downloads", "bytes"),
              ("downloads", "rows"), ("coverage", "bytes"), ("coverage", "rows")}  # fmt: skip
    assert {pair for pair, kind in kinds.items() if kind == "int64"} == counts
    flags = {("instruments", "inverse"), ("bars", "is_final"), ("trades", "is_block"), ("trades", "is_liquidation")}
    assert {pair for pair, kind in kinds.items() if kind == "bool"} == flags
    for column in ("multiplier", "qty_step", "min_qty", "min_notional", "strike", "price_rule", "maintenance_tiers"):
        assert kinds["instruments", column] == "string"
    for column in ("valid_from", "valid_to", "expiry"):
        assert kinds["instruments", column] == "timestamp[us, tz=UTC]"
    assert kinds["option_quotes", "oi_period_end"] == kinds["coverage", "end"] == "timestamp[us, tz=UTC]"
    assert kinds["bars", "close"] == kinds["option_quotes", "theta"] == kinds["trades", "qty_base"] == "double"


@pytest.mark.parametrize("table", TABLES)
def test_empty_frame_conforms_and_keeps_its_types(table):
    frame = conform(table, empty_frame(table))
    assert list(frame.columns) == list(TABLES[table].columns)
    assert len(frame) == 0
    for name, kind in TABLES[table].columns.items():
        assert str(frame[name].dtype) == DTYPES[kind], name


def round_trip(table: str, frame: pd.DataFrame, path: Path) -> None:
    schema = pa.schema(list(TABLES[table].columns.items()))
    declared = pa.Table.from_pandas(frame, schema=schema, preserve_index=False)
    pq.write_table(declared, path / "declared.parquet")
    frame.to_parquet(path / "pandas.parquet", index=False)
    for name in ("declared.parquet", "pandas.parquet"):
        read = pd.read_parquet(path / name)
        pd.testing.assert_frame_equal(read, frame, check_exact=True)
        pd.testing.assert_frame_equal(conform(table, read), frame, check_exact=True)


@pytest.mark.parametrize("table", TABLES)
def test_a_filled_row_survives_parquet(table, tmp_path):
    row = filled_row(table)
    frame = conform(table, row)
    pd.testing.assert_frame_equal(frame, row, check_exact=True)
    assert frame.notna().all(axis=None)
    round_trip(table, frame, tmp_path)


@pytest.mark.parametrize("table", TABLES)
def test_a_row_without_optional_values_survives_parquet(table, tmp_path):
    optional = [c for c in TABLES[table].columns if c not in required(table)]
    frame = conform(table, filled_row(table).assign(**dict.fromkeys(optional)))
    assert frame[optional].isna().all(axis=None)
    assert frame[sorted(required(table))].notna().all(axis=None)
    for name, kind in TABLES[table].columns.items():
        assert str(frame[name].dtype) == DTYPES[kind], name
    round_trip(table, frame, tmp_path)


@pytest.mark.parametrize("table", TABLES)
def test_a_missing_value_in_a_required_column_is_refused(table):
    for column in required(table):
        with pytest.raises(SchemaError, match=rf"{table}.*{column}.*1 row.*position 0"):
            conform(table, filled_row(table).assign(**{column: None}))


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda f: f.drop(columns="close"), "close"),
        (lambda f: f.assign(extra=1), "extra"),
        (lambda f: f.assign(period_start=f.period_start.dt.tz_localize(None)), "period_start.*time zone"),
        (lambda f: f.assign(instrument_id=None), "instrument_id.*4 rows.*position 0"),
        (lambda f: pd.concat([f, f]), "duplicate.*4 rows.*position 4"),
        (lambda f: f.assign(pit="maybe"), "pit.*4 rows.*position 0"),
        (lambda f: f.assign(close="x"), "close"),
        (lambda f: f.assign(close="1.5"), "close"),
        (lambda f: f.assign(close=True), "close"),
        (lambda f: f.assign(close=Decimal("1.5")), "close"),
        (lambda f: f.assign(close=2**53 + 1), "close.*4 rows"),
        (lambda f: f.assign(close=10**400), "close.*too large"),
        (lambda f: f.assign(trades=1.5), "trades.*4 rows.*position 0"),
        (lambda f: f.assign(trades=np.inf), "trades"),
        (lambda f: f.assign(trades=pd.Series(1.5, index=f.index, dtype="Float64")), "trades.*4 rows"),
        (lambda f: f.assign(trades=2.0**60), "trades"),
        (lambda f: f.assign(trades=np.uint64(2**63)), "trades"),
        (lambda f: f.assign(trades=2**70), "trades"),
        (lambda f: f.assign(trades=True), "trades"),
        (lambda f: f.assign(trades="3"), "trades"),
        (lambda f: f.assign(is_final=1), "is_final"),
        (lambda f: f.assign(is_final=0.0), "is_final"),
        (lambda f: f.assign(is_final="True"), "is_final"),
        (lambda f: f.assign(source=5), "source"),
        (lambda f: f.assign(source=[b"x"] * len(f)), "source"),
        (lambda f: f.assign(period_end="2026-01-01T00:00:00Z"), "period_end"),
        (lambda f: f.assign(period_end=1_700_000_000), "period_end"),
        (lambda f: f.assign(period_end=datetime(2026, 1, 1)), "period_end.*time zone"),
        (lambda f: f.assign(period_end=f.period_end + pd.Timedelta(1, "ns")), "period_end.*microsecond.*4 rows"),
        (
            lambda f: f.assign(period_end=pd.Series([T0, datetime(2026, 1, 1), T0, T0], dtype=object)),
            "period_end.*time zone.*1 row.*position 1",
        ),
        (lambda f: f[[*f.columns, "close"]], "close"),
    ],
)
def test_conform_names_the_fault(bars, change, message):
    with pytest.raises(SchemaError, match=rf"bars.*{message}"):
        conform("bars", change(bars))


def test_the_message_does_not_print_the_frame(bars):
    with pytest.raises(SchemaError) as error:
        conform("bars", pd.concat([bars] * 1000))
    assert len(str(error.value)) < 300


def test_an_unknown_table_is_a_schema_error(bars):
    with pytest.raises(SchemaError, match="nope"):
        conform("nope", bars)
    with pytest.raises(SchemaError, match="nope"):
        empty_frame("nope")


def test_missing_numbers_stay_missing(bars):
    assert conform("bars", bars.assign(volume_quote=None)).volume_quote.isna().all()
    assert conform("bars", bars.assign(volume_quote=np.nan, trades=np.nan)).trades.isna().all()
    frame = conform("bars", bars.assign(trades=None, is_final=None, source=bars.source))
    assert frame.trades.isna().all()
    assert frame.is_final.isna().all()


def test_a_missing_stamp_of_any_kind_stays_missing():
    row = filled_row("funding")
    every: tuple[Any, ...] = (None, np.nan, pd.NaT, pd.Series([pd.NaT], dtype="datetime64[ns]"))
    for missing in every:
        assert conform("funding", row.assign(ts_raw=missing)).ts_raw.isna().all()


def test_exact_values_of_other_types_are_converted():
    row = filled_row("bars")
    changed = row.assign(
        trades=7.0,
        close=101,
        open=np.float32(100),
        high=pd.Series([102.0], dtype="Float64"),
        source=pd.Series(["binance:archive"], dtype=object),
        is_final=pd.Series([True], dtype=object),
        period_start=row.period_start.dt.tz_convert("America/Sao_Paulo"),
        period_end=row.period_end.astype("datetime64[ns, UTC]"),
        available_at=pd.Series([row.available_at[0].tz_convert("Asia/Tokyo")], dtype=object),
        first_seen_at=row.first_seen_at.astype("datetime64[s, UTC]"),
    )
    pd.testing.assert_frame_equal(conform("bars", changed), row, check_exact=True)


def test_mixed_offsets_and_large_integers_are_exact():
    rows = pd.concat([filled_row("book_snapshots")] * 2, ignore_index=True).assign(
        level=pd.Series([0, 1], dtype="uint8"),
        sequence=pd.Series([2**60 + 1, None], dtype=object),
        period_end=pd.Series([T0, T0.astimezone(timezone(timedelta(hours=2)))], dtype=object),
    )
    frame = conform("book_snapshots", rows)
    assert frame.sequence.tolist() == [2**60 + 1, pd.NA]
    assert frame.period_end.tolist() == [T0, T0]
    for dtype in ("int64", "uint64", "Int64"):
        large = rows.assign(sequence=pd.Series([2**62, 2**60 + 1], dtype=dtype))
        assert conform("book_snapshots", large).sequence.tolist() == [2**62, 2**60 + 1]


@pytest.mark.parametrize("first", [True, False])
def test_nanoseconds_in_an_object_column_are_not_cut(first):
    rows = pd.concat([filled_row("trades")] * 2, ignore_index=True).assign(venue_trade_id=["1", "2"])
    stamps = [T0, pd.Timestamp("2026-01-01 00:00:00.000000001", tz="UTC")]
    column = pd.Series(stamps if first else stamps[::-1], dtype=object)
    with pytest.raises(SchemaError, match=r"trades.*ts_raw.*microsecond.*1 row,"):
        conform("trades", rows.assign(ts_raw=column))


def test_a_stamp_out_of_range_is_a_schema_error():
    far = pd.Series(pd.DatetimeIndex(np.array(["300000-01-01"], dtype="datetime64[s]")).tz_localize("UTC"))
    with pytest.raises(SchemaError, match=r"funding.*ts_raw"):
        conform("funding", filled_row("funding").assign(ts_raw=far))


def test_conform_sorts_by_the_key_and_orders_the_columns(bars):
    shuffled = bars[list(reversed(bars.columns))].set_axis([7, 7, 3, 1])
    frame = conform("bars", shuffled)
    assert list(frame.columns) == list(TABLES["bars"].columns)
    assert list(frame.index) == [0, 1, 2, 3]
    ordered = bars.sort_values(["instrument_id", "period_start"], ignore_index=True)
    pd.testing.assert_frame_equal(frame, ordered[frame.columns], check_exact=True)


def test_conform_does_not_change_its_input(bars):
    given = bars.assign(trades=7.0).set_axis([3, 2, 1, 0])
    before = given.copy(deep=True)
    conform("bars", given)
    pd.testing.assert_frame_equal(given, before, check_exact=True)


@pytest.mark.parametrize("table", ["instruments", "series", "asset_daily"])
def test_a_versioned_table_is_unique_per_download(table):
    old = filled_row(table)
    new = old.assign(retrieved_at=old.retrieved_at + pd.Timedelta("1h"))
    frame = conform(table, pd.concat([new, old]))
    assert frame.retrieved_at.tolist() == [old.retrieved_at[0], new.retrieved_at[0]]
    with pytest.raises(SchemaError, match="duplicate"):
        conform(table, pd.concat([old, old]))


def test_another_download_is_a_duplicate_in_a_table_without_versions():
    old = filled_row("bars")
    with pytest.raises(SchemaError, match="duplicate"):
        conform("bars", pd.concat([old, old.assign(retrieved_at=old.retrieved_at + pd.Timedelta("1h"))]))


def test_a_row_may_be_available_before_it_was_first_seen_or_after():
    row = filled_row("bars")
    for shift in ("-30D", "30D"):
        conform("bars", row.assign(available_at=row.first_seen_at + pd.Timedelta(shift)))


def test_gap_and_download_hold_utc():
    local = datetime(2026, 1, 1, 9, tzinfo=timezone(timedelta(hours=-3)))
    gap = Gap(local, local, "empty")
    download = Download("https://example.invalid/AAA", local, 1, "0" * 64, "2026-01-01", 1)
    for stamp in (gap.start, gap.end, download.retrieved_at):
        assert stamp == local
        assert stamp.utcoffset() == timedelta(0)
    assert gap.detail == ""
    assert Batch(empty_frame("bars")).gaps == Batch(empty_frame("bars")).downloads == ()


@pytest.mark.parametrize(
    "make",
    [
        lambda naive: Gap(naive, T0, "empty"),
        lambda naive: Gap(T0, naive, "empty"),
        lambda naive: Download("u", naive, 1, "0", "1", 1),
    ],
)
def test_a_naive_stamp_is_refused_when_the_object_is_made(make):
    with pytest.raises(SchemaError, match="time zone"):
        make(datetime(2026, 1, 1))


def test_a_gap_cannot_end_before_it_starts():
    with pytest.raises(SchemaError, match="before"):
        Gap(T0, T0 - timedelta(microseconds=1), "error")


CLOCK_CALLS = {"datetime.datetime.now", "datetime.datetime.utcnow", "time.time", "pandas.Timestamp.now"}


def clock_reads(source: str) -> list[tuple[str, str]]:
    """``(function, name)`` for each use of a function that reads the clock, by the syntax tree."""
    tree = ast.parse(source)
    names: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                top = alias.name.split(".")[0]
                names[alias.asname or top] = alias.name if alias.asname else top
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                names[alias.asname or alias.name] = f"{node.module}.{alias.name}"

    def dotted(node: ast.AST) -> str | None:
        if isinstance(node, ast.Name):
            return names.get(node.id)
        if isinstance(node, ast.Attribute) and (base := dotted(node.value)):
            return f"{base}.{node.attr}"
        return None

    found: list[tuple[str, str]] = []

    def walk(node: ast.AST, inside: str) -> None:
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            inside = f"{inside}.{node.name}".lstrip(".")
        if isinstance(node, (ast.Name, ast.Attribute)) and (name := dotted(node)) in CLOCK_CALLS:
            found.append((inside, name))
        for child in ast.iter_child_nodes(node):
            walk(child, inside)

    walk(tree, "")
    return found


@pytest.mark.parametrize(
    "source",
    [
        "from datetime import datetime\ndatetime.now()",
        "from datetime import datetime as D\nD.utcnow()",
        "import datetime as dt\ndt.datetime.now(dt.UTC)",
        "import time\ntime.time()",
        "from time import time as clock\nclock()",
        "import pandas as pd\npd.Timestamp.now()",
        "from pandas import Timestamp\nTimestamp.now()",
        "from dataclasses import field\nfrom datetime import datetime\nx = field(default_factory=datetime.now)",
    ],
)
def test_the_scan_sees_each_way_to_read_the_clock(source):
    assert len(clock_reads(source)) == 1


def test_the_scan_passes_a_clock_that_is_given():
    assert clock_reads("def f(clock):\n    return clock.now(), SystemClock().now()") == []


def test_only_the_system_clock_reads_the_clock():
    root = Path(__file__).resolve().parents[1] / "src"
    found = [
        (path.relative_to(root).as_posix(), function)
        for path in sorted(root.rglob("*.py"))
        for function, _ in clock_reads(path.read_text(encoding="utf-8"))
    ]
    assert found == [("crypto_quant/models.py", "SystemClock.now")]


@pytest.mark.parametrize("table", [name for name, schema in TABLES.items() if "instrument_id" in schema.columns])
@pytest.mark.parametrize("wrong", ["bybit:perp:AAAUSDT", "binanceus:perp:AAAUSDT", "AAAUSDT"])
def test_an_instrument_of_another_venue_is_refused(table, wrong):
    row = filled_row(table)
    if "instrument_id" not in row or "venue" not in row:
        return
    rows = pd.concat([row, row.assign(instrument_id=wrong)], ignore_index=True)
    with pytest.raises(SchemaError, match=r"column instrument_id.*venue.*position 1"):
        conform(table, rows)


@pytest.mark.parametrize("unit", ["s", "us"])
@pytest.mark.parametrize("seconds", [253_402_300_800, -62_135_596_801], ids=["year 10000", "year 0"])
def test_a_stamp_outside_the_years_1_to_9999_is_refused(unit, seconds):
    far = pd.Series(pd.to_datetime([seconds], unit="s", utc=True)).dt.as_unit(unit)
    with pytest.raises(SchemaError, match=r"column ts_raw.*years 1 to 9999"):
        conform("funding", filled_row("funding").assign(ts_raw=far))


def test_the_first_and_last_stamp_and_a_missing_one_are_kept():
    for stamp in (datetime(1, 1, 1, tzinfo=UTC), datetime(9999, 12, 31, 23, 59, 59, 999999, tzinfo=UTC), None):
        rows = filled_row("funding").assign(ts_raw=pd.Series([stamp], dtype="datetime64[us, UTC]"))
        assert conform("funding", rows).ts_raw.isna().tolist() == [stamp is None]

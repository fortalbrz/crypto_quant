"""The append-only store: nothing is lost, hidden or rewritten."""

from __future__ import annotations

import errno
import logging
import os
import shutil
import sys
import time
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import dateutil.tz
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from crypto_quant import storage
from crypto_quant.config.loader import load_settings, profile_text
from crypto_quant.errors import ConfigError, SchemaError, StorageError
from crypto_quant.models import TABLES, Batch, Download, conform, empty_frame
from crypto_quant.storage import Store, Summary, open_store
from tests.table_samples import HOUR, T0, filled_row

T1 = T0 + 1000 * HOUR
DOWNLOAD = Download("https://example.invalid/AAA.zip", T0, 1024, "0" * 64, "2026-01-01", 24)
# The columns that a row needs; all others may be missing.
REQUIRED = {"venue", "source", "available_at", "first_seen_at", "retrieved_at", "pit"}


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "store")


@pytest.fixture
def series():
    return filled_row("series")


def seen(frame, when, **changes):
    return frame.assign(first_seen_at=when, retrieved_at=when, **changes)


def one_month(frame):
    return frame[frame.period_start.dt.month == 1]


def raise_oserror(*args, **kwargs):
    raise OSError("the disk is full")


def snapshot(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() if p.is_file() else None for p in folder.rglob("*")}


def at_venue(frame, venue):
    """The rows as rows of another venue."""
    if "instrument_id" not in frame:
        return frame.assign(venue=venue)
    return frame.assign(venue=venue, instrument_id=venue + ":" + frame.instrument_id.str.split(":", n=1).str[1])


def warnings_of(caplog):
    return [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]


def on_open(monkeypatch, target, action):
    """Call ``action`` before each opening of one file for reading; it may raise."""
    real = Path.open

    def opening(self, mode="r", *args, **options):
        if self == target and mode == "rb":
            action()
        return real(self, mode, *args, **options)

    monkeypatch.setattr(Path, "open", opening)


def raising(error):
    def action(*args, **kwargs):
        raise error

    return action


def files(folder):
    return [p for p in folder.rglob("*") if p.is_file()]


def fail_on_call(monkeypatch, number):
    """Make the given call of ``os.replace`` fail, and every other one work."""
    real, calls = os.replace, []

    def replace(source, target):
        calls.append(source)
        if len(calls) == number:
            raise OSError("the disk is full")
        real(source, target)

    monkeypatch.setattr(os, "replace", replace)


# --- writing and reading back ---


def test_round_trip(store, bars):
    store.append("bars", bars)
    pd.testing.assert_frame_equal(store.read("bars"), conform("bars", bars))


@pytest.mark.parametrize("table", list(TABLES))
def test_round_trip_of_every_table(store, table):
    row = filled_row(table)
    store.append(table, row)
    pd.testing.assert_frame_equal(store.read(table), conform(table, row))


@pytest.mark.parametrize("table", list(TABLES))
def test_round_trip_of_missing_values_and_of_no_rows(store, table):
    schema = TABLES[table]
    keep = REQUIRED | set(schema.key) | {schema.time_column}
    row = filled_row(table)
    for name in row.columns:
        if name not in keep:
            row[name] = pd.Series(index=row.index, dtype=row[name].dtype)
    pd.testing.assert_frame_equal(store.read(table), empty_frame(table))
    store.append(table, row)
    pd.testing.assert_frame_equal(store.read(table), conform(table, row))


def test_some_missing_counts_and_flags_and_large_integers_survive(store):
    rows = pd.concat([filled_row("book_snapshots").assign(level=n) for n in range(3)], ignore_index=True)
    rows["sequence"] = pd.array([2**53 + 1, None, -(2**62) - 1], dtype="Int64")
    store.append("book_snapshots", rows)
    pd.testing.assert_frame_equal(store.read("book_snapshots"), conform("book_snapshots", rows))
    flags = pd.concat([filled_row("trades").assign(venue_trade_id=str(n)) for n in range(2)], ignore_index=True)
    flags["is_block"] = pd.array([None, True], dtype="boolean")
    store.append("trades", flags)
    pd.testing.assert_frame_equal(store.read("trades"), conform("trades", flags))


def test_layout(store, bars):  # rows of 2026-01-31 and 2026-02-01
    paths = store.append("bars", bars)
    assert [p.parent.name for p in paths] == ["month=2026-01", "month=2026-02"]
    assert {p.parents[1].name for p in paths} == {"venue=binance"}
    assert {p.parents[2] for p in paths} == {store.root / "bars"}
    assert all(p.name.startswith("20260101T020000-") and p.suffix == ".parquet" and len(p.stem) == 24 for p in paths)
    assert pq.ParquetFile(paths[0]).metadata.row_group(0).column(0).compression == "ZSTD"


def test_one_file_per_venue_and_month_and_none_without_a_venue(store, bars):
    other = bars.assign(venue="bybit", instrument_id=bars.instrument_id.str.replace("binance", "bybit"))
    assert len(store.append("bars", pd.concat([bars, other]))) == 4
    (path,) = store.append("downloads", filled_row("downloads"))
    assert path.parents[1].name == "venue=none"


def test_the_name_holds_the_latest_download_of_its_rows(store, bars):
    rows = one_month(bars)
    rows = rows.assign(retrieved_at=[T0, T1])
    (path,) = store.append("bars", rows)
    assert path.name.startswith(f"{T1:%Y%m%dT%H%M%S}-")


def test_an_empty_frame_writes_nothing(store):
    assert store.append("bars", empty_frame("bars")) == ()
    assert not store.root.exists()


def test_append_does_not_change_the_frame(store, bars):
    before = bars.copy()
    store.append("bars", bars)
    pd.testing.assert_frame_equal(bars, before)


def test_nothing_of_the_machine_is_in_the_file(store, bars):
    rows = bars.assign(period_end=bars.period_end.dt.tz_convert(dateutil.tz.tzutc()))
    rows.attrs = {"folder": "a-private-folder"}
    for path in store.append("bars", rows):
        written = pq.ParquetFile(path)
        assert not written.metadata.metadata.keys() - {b"ARROW:schema"}
        assert not written.schema_arrow.metadata
        assert [str(f.type) for f in written.schema_arrow if f.name == "period_end"] == ["timestamp[us, tz=UTC]"]
        content = path.read_bytes()
        assert b"a-private-folder" not in content
        assert b"dateutil" not in content
        assert b"zoneinfo" not in content
    pd.testing.assert_frame_equal(store.read("bars"), conform("bars", bars))


def test_a_stamp_of_a_dateutil_zone_is_written_as_utc(store, bars):
    rows = bars.assign(period_end=bars.period_end.dt.tz_convert(dateutil.tz.tzutc()))
    assert rows.period_end.dtype.tz is not UTC
    store.append("bars", rows)
    assert store.read("bars").period_end.dtype.tz is UTC


def test_a_path_with_spaces_and_other_letters(tmp_path, bars):
    store = Store(tmp_path / "my data çã 日本")
    store.append("bars", bars)
    pd.testing.assert_frame_equal(store.read("bars"), conform("bars", bars))


def test_downloads_are_stored_with_the_batch(store, bars):
    store.append_batch("bars", Batch(empty_frame("bars"), (), (DOWNLOAD,)))
    assert store.read("downloads").sha256.tolist() == [DOWNLOAD.sha256]


def test_a_batch_gives_the_files_of_the_frame_then_of_the_downloads(store, bars):
    paths = store.append_batch("bars", Batch(bars, (), (DOWNLOAD,)))
    assert [p.parents[2].name for p in paths] == ["bars", "bars", "downloads"]
    assert store.append_batch("bars", Batch(empty_frame("bars"))) == ()


def test_an_existing_file_is_never_replaced(store, bars, monkeypatch):
    names = iter(["00000000", "00000000", "11111111"])
    monkeypatch.setattr("secrets.token_hex", lambda size: next(names))
    (first,) = store.append("bars", one_month(bars))
    content = first.read_bytes()
    (second,) = store.append("bars", one_month(bars))
    assert first != second
    assert first.read_bytes() == content
    assert second.stem.endswith("11111111")


@pytest.mark.parametrize("column", ["period_start", "period_end", "retrieved_at"])
@pytest.mark.parametrize("seconds", [1_767_225_600_000, -70_000_000_000], ids=["year 57971", "a negative year"])
def test_a_far_year_is_never_stored(store, bars, column, seconds):
    far = pd.to_datetime([seconds] * len(bars), unit="s", utc=True)
    with pytest.raises(SchemaError, match=f"column {column}.*years 1 to 9999"):
        store.append("bars", bars.assign(**{column: far}))
    assert not store.root.exists()


# --- duplicates and versions ---


def test_stored_twice_is_read_once_with_the_first_date(store, bars):
    store.append("bars", seen(bars, T0))
    store.append("bars", seen(bars, T1))
    assert len(store.read("bars")) == len(bars)
    assert set(store.read("bars").first_seen_at) == {T0}


def test_recorded_row_wins_over_a_later_history_row(store, bars):
    store.append("bars", seen(bars, T0, pit="seen"))
    store.append("bars", seen(bars, T1, pit="rule"))
    assert set(store.read("bars").pit) == {"seen"}


def test_final_bar_wins(store, bars):
    store.append("bars", bars.assign(is_final=False, pit="seen"))
    store.append("bars", bars.assign(is_final=True, pit="rule"))
    assert store.read("bars").is_final.all()


@pytest.mark.parametrize("table", ["downloads", "coverage"])
def test_a_table_without_the_common_columns_is_read_once(store, table):
    store.append(table, filled_row(table))
    store.append(table, filled_row(table))
    pd.testing.assert_frame_equal(store.read(table), conform(table, filled_row(table)))


def test_a_bar_without_the_flag_loses(store, bars):
    store.append("bars", seen(bars, T0, is_final=False, close=1.0))
    store.append("bars", seen(bars, T1, is_final=pd.NA, close=2.0))
    assert set(store.read("bars").close) == {1.0}


def test_the_latest_download_wins(store, bars):
    store.append("bars", seen(bars, T1, close=2.0))
    store.append("bars", seen(bars, T0, close=1.0))
    assert set(store.read("bars").close) == {2.0}


def test_every_version_of_a_series_is_kept(store, series):
    store.append("series", seen(series, T0))
    store.append("series", seen(series, T1))
    assert len(store.read("series")) == 2 * len(series)


def test_two_contents_of_one_version_keep_one_and_warn(tmp_path, series, caplog):
    Store(tmp_path / "own").append("series", series.assign(value=1.0))
    Store(tmp_path / "copy").append("series", series.assign(value=2.0))
    store = Store(tmp_path / "own", [tmp_path / "copy"])
    assert store.read("series").value.tolist() == [1.0]  # the own store first
    assert "series" in caplog.text
    assert "1 row" in caplog.text
    assert series.series_id[0] in caplog.text  # one key as an example
    assert store.read("series", columns=["value"]).value.tolist() == [1.0]


def test_two_contents_of_one_version_in_one_store_keep_the_first_file(store, series):
    paths = [*store.append("series", series.assign(value=1.0)), *store.append("series", series.assign(value=2.0))]
    values = dict(zip(paths, [1.0, 2.0], strict=True))
    assert store.read("series").value.tolist() == [values[min(paths, key=lambda p: p.name)]]


def test_a_copy_of_a_versioned_table_adds_no_version(tmp_path, series, caplog):
    for name in ("own", "copy"):
        Store(tmp_path / name).append("series", seen(series, T0))
    assert len(Store(tmp_path / "own", [tmp_path / "copy"]).read("series")) == len(series)
    assert not caplog.records


def test_the_older_first_date_of_a_copy_is_kept(tmp_path, series, caplog):
    Store(tmp_path / "own").append("series", series.assign(first_seen_at=T1))
    Store(tmp_path / "copy").append("series", series.assign(first_seen_at=T0))
    rows = Store(tmp_path / "own", [tmp_path / "copy"]).read("series")
    assert rows.first_seen_at.tolist() == [T0]
    assert not caplog.records


def _oracle(versions, table):
    """The rows that a read must give, as (key, value, first_seen) in the order of the key."""
    groups = {}
    for row in versions:
        key = (row["name"], row["hour"]) + ((row["retrieved"],) if table == "series" else ())
        groups.setdefault(key, []).append(row)
    result = []
    for key, rows in sorted(groups.items()):
        best = max(
            rows, key=lambda r: ({True: 2, False: 1, None: 0}[r.get("final")], r["pit"] == "seen", r["retrieved"])
        )
        result.append((key[0], key[1], best["value"], min(r["first"] for r in rows)))
    return result


def _frame(table, rows):
    frames = []
    for row in rows:
        start = T0 + row["hour"] * HOUR
        stamps = {"first_seen_at": T1 + row["first"] * HOUR, "retrieved_at": T1 + row["retrieved"] * HOUR}
        if table == "bars":
            own = {
                "instrument_id": row["name"],
                "period_start": start,
                "period_end": start + HOUR,
                "close": row["value"],
                "is_final": row["final"],
            }
        else:
            own = {"series_id": row["name"], "period_end": start, "value": row["value"]}
        frames.append(filled_row(table).assign(pit=row["pit"], **stamps, **own))
    return pd.concat(frames, ignore_index=True)


@pytest.mark.parametrize("seed", range(5))
@pytest.mark.parametrize("table", ["bars", "series"])
def test_the_order_of_the_appends_does_not_change_the_result(tmp_path, table, seed):
    rng = np.random.default_rng(seed)
    versions = [
        {
            "name": ["binance:perp:a", "binance:perp:b"][rng.integers(2)],
            "hour": [0, 1, 800][rng.integers(3)],
            "value": float(number),
            "pit": ["seen", "rule"][rng.integers(2)],
            "retrieved": number,  # never twice: what wins is then fixed by the rules
            "first": int(rng.integers(100)),
        }
        | ({"final": [True, False, None][rng.integers(3)]} if table == "bars" else {})
        for number in range(30)
    ]
    expected = _oracle(versions, table)
    for attempt in range(2):
        rng.shuffle(versions)
        stores = [Store(tmp_path / f"own{attempt}"), Store(tmp_path / f"copy{attempt}")]
        for row in versions:
            stores[rng.integers(2)].append(table, _frame(table, [row]))
        rows = Store(stores[0].root, [stores[1].root] if stores[1].root.exists() else []).read(table)
        name, time, value = (
            ("instrument_id", "period_start", "close") if table == "bars" else ("series_id", "period_end", "value")
        )
        found = [
            (a, int((b - T0) / HOUR), c, int((d - T1) / HOUR))
            for a, b, c, d in zip(rows[name], rows[time], rows[value], rows.first_seen_at, strict=True)
        ]
        assert found == expected


# --- venue, range and columns ---


def test_read_one_venue(store, bars):
    other = bars.assign(venue="bybit", instrument_id=bars.instrument_id.str.replace("binance", "bybit"))
    store.append("bars", pd.concat([bars, other]))
    pd.testing.assert_frame_equal(store.read("bars", venue="bybit"), conform("bars", other))
    pd.testing.assert_frame_equal(store.read("bars", venue="okx"), empty_frame("bars"))


@pytest.mark.parametrize("table", [name for name, schema in TABLES.items() if "venue" in schema.columns])
def test_one_venue_is_the_whole_read_filtered(store, table):
    row = filled_row(table)
    store.append(table, pd.concat([at_venue(row, "bybit"), at_venue(row, "binance")], ignore_index=True))
    every = store.read(table)
    assert sorted(every.venue) == ["binance", "bybit"]
    for venue in ("binance", "bybit"):
        pd.testing.assert_frame_equal(
            store.read(table, venue=venue), every[every.venue == venue].reset_index(drop=True)
        )


@pytest.mark.parametrize("table", ["series", "asset_daily"])
def test_two_venues_under_one_key_stay_two_series(store, table, caplog):
    store.append(table, at_venue(filled_row(table), "binance"))
    store.append(table, at_venue(filled_row(table), "bybit"))
    assert store.read(table).venue.tolist() == ["binance", "bybit"]
    assert not caplog.records


def test_columns_given_as_one_text_are_refused(store):
    with pytest.raises(SchemaError, match="list of names"):
        store.read("bars", columns="close")


def test_venue_on_a_table_without_that_column_is_an_error(store):
    with pytest.raises(SchemaError, match="venue"):
        store.read("downloads", venue="binance")


@pytest.mark.parametrize(
    "venue", ["../x", "a/b", "", "CON", "con", "lpt9", "com1", "none", "Binance", "a\n", "_a", "a-b"]
)
def test_a_venue_is_never_a_path(store, bars, venue):
    with pytest.raises(SchemaError, match="not a venue"):
        store.append("bars", at_venue(bars, venue))
    with pytest.raises(SchemaError, match="not a venue"):
        store.read("bars", venue=venue)
    assert not store.root.exists()


def test_venues_with_digits_and_underscores_are_fine(store, bars):
    store.append("bars", at_venue(bars, "0x_a_b"))
    assert len(store.read("bars", venue="0x_a_b")) == len(bars)


def test_range_is_half_open_and_needs_a_time_zone(store, bars):
    store.append("bars", bars)
    first = bars.period_start.min()
    pd.testing.assert_frame_equal(store.read("bars", start=first, end=first), empty_frame("bars"))
    assert len(store.read("bars", start=first, end=first + HOUR)) == 2
    assert len(store.read("bars", start=first + HOUR)) == 2
    assert len(store.read("bars", end=first + HOUR)) == 2
    elsewhere = first.to_pydatetime().astimezone(timezone(timedelta(hours=3)))
    assert len(store.read("bars", start=elsewhere)) == 4
    for bound in ({"start": datetime(2026, 1, 1)}, {"end": datetime(2026, 1, 1)}):
        with pytest.raises(SchemaError):
            store.read("bars", **bound)


def test_only_the_months_of_the_range_are_opened(store, bars):
    january, february = store.append("bars", bars)
    january.write_bytes(b"")
    february_first = datetime(2026, 2, 1, tzinfo=UTC)
    assert len(store.read("bars", start=february_first)) == 2
    assert store.unreadable() == ()
    february.write_bytes(b"")
    january.write_bytes(b"x")
    other = Store(store.root)
    other.read("bars", end=february_first)  # the end is excluded
    assert other.unreadable() == (january,)


def test_a_range_on_trades_resolves_the_rows_inside_it(store):
    early = filled_row("trades")
    late = early.assign(period_end=T0 + 40 * 24 * HOUR, price=2.0)
    store.append("trades", early.assign(retrieved_at=T0))
    store.append("trades", late.assign(retrieved_at=T1))
    assert store.read("trades").price.tolist() == [2.0]
    assert store.read("trades", end=T0 + HOUR).price.tolist() == [100.0]


def test_columns_are_those_asked_and_change_no_result(store, bars):
    store.append("bars", seen(bars, T0, pit="seen", close=1.0))
    store.append("bars", seen(bars, T1, pit="rule", close=2.0))
    every = store.read("bars")
    for names in (["close"], ["close", "venue", "first_seen_at"], ["period_end", "trades", "is_final"], []):
        pd.testing.assert_frame_equal(store.read("bars", columns=names), every[names])
    assert list(store.read("downloads", columns=["rows", "url"]).columns) == ["rows", "url"]


def record_decoding(monkeypatch):
    """The columns that each pass over a file asks for; None is every column."""
    asked = []
    for name in ("read", "iter_batches"):
        real = getattr(pq.ParquetFile, name)

        def decode(self, *args, columns=None, real=real, **options):
            asked.append(columns)
            return real(self, *args, columns=columns, **options)

        monkeypatch.setattr(pq.ParquetFile, name, decode)
    return asked


def test_a_file_is_verified_once_and_then_only_what_is_asked_is_decoded(store, bars, monkeypatch):
    (path,) = store.append("bars", one_month(bars))
    asked = record_decoding(monkeypatch)
    store.read("bars", columns=["close"])
    assert asked == [None]  # one pass over every column: nothing is decoded twice
    store.read("bars", columns=["close"])
    assert "close" in (asked[1] or ())
    assert "open" not in (asked[1] or ())
    stamp = path.stat().st_mtime_ns + 10**9
    os.utime(path, ns=(stamp, stamp))  # a file that changed is verified again
    store.read("bars", columns=["close"])
    assert asked[2:] == [None]


def test_a_read_of_every_column_is_one_plain_read_that_verifies(store, bars, monkeypatch):
    store.append("bars", one_month(bars))
    asked = record_decoding(monkeypatch)
    batches = []
    monkeypatch.setattr(pq.ParquetFile, "iter_batches", lambda *args, **options: batches.append(1))
    store.read("bars")
    store.read("bars", columns=["close"])
    assert batches == []  # batches would cost memory, and the file is verified already
    assert [len(columns or ()) == len(TABLES["bars"].columns) for columns in asked] == [True, False]


def test_columns_do_not_change_the_winner_beside_a_damaged_file(store, bars):
    store.append("bars", seen(one_month(bars), T0, close=1.0))
    (second,) = store.append("bars", seen(one_month(bars), T1, close=2.0, open=123.25))
    column = pq.ParquetFile(second).metadata.row_group(0).column(list(TABLES["bars"].columns).index("open"))
    assert column.path_in_schema == "open"
    content = bytearray(second.read_bytes())
    content[(column.dictionary_page_offset or column.data_page_offset) + column.total_compressed_size - 3] ^= 0xFF
    second.write_bytes(bytes(content))
    every = store.read("bars")
    narrow = Store(store.root)
    assert set(every.close) == {1.0}
    pd.testing.assert_frame_equal(narrow.read("bars", columns=["close"]), every[["close"]])
    assert narrow.unreadable() == store.unreadable() == (second,)


def test_unknown_names_are_errors(store, bars):
    with pytest.raises(SchemaError, match="no_such"):
        store.read("no_such")
    with pytest.raises(SchemaError, match="no_such"):
        store.append("no_such", bars)
    with pytest.raises(SchemaError, match="no_such"):
        store.read("bars", columns=["close", "no_such"])
    with pytest.raises(SchemaError, match="no_such"):
        store.size("no_such")


def test_strange_names_in_the_root_are_ignored(store, bars):
    store.append("bars", bars)
    folder = store.root / "bars"
    for name in (
        "notes.txt",
        "venue=bybit",
        "venue=CON/month=2026-01/x.parquet",
        "venue=binance/x.parquet",
        "other/month=2026-01/x.parquet",
        "venue=binance/month=2026-13/x.parquet",
        "venue=binance/month=2026-01/notes.txt",
        "venue=binance/month=2026-01/.20260101T000000-deadbeef.parquet.tmp",
        "venue=binance/month=2026-01/.hidden.parquet",
        "venue=binance/month=2026-01/sub.parquet/x.parquet",
    ):
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(b"junk")
    pd.testing.assert_frame_equal(store.read("bars"), conform("bars", bars))
    assert store.unreadable() == ()


def test_a_skipped_folder_with_parquet_files_is_named_once(store, bars, caplog):
    store.append("bars", bars)
    table = store.root / "bars"
    # Each folder that must be named, and the file that lies below it.
    odd = {
        "venue=Bybit": "month=2026-01/x.parquet",
        "venue=binance/month=2026-1": "x.parquet",
        "venue=binance/month=2026-02/old": "x.parquet",
        "venue=okx": "x.parquet",
    }
    for folder, name in odd.items():
        (table / folder / name).parent.mkdir(parents=True, exist_ok=True)
        (table / folder / name).write_bytes(b"junk")
    (table / "other").mkdir()
    (table / "other" / "notes.txt").write_bytes(b"junk")
    for _ in range(2):
        pd.testing.assert_frame_equal(store.read("bars"), conform("bars", bars))
    found = warnings_of(caplog)
    assert len(found) == len(odd)
    for folder in odd:
        named = table / folder / "x.parquet" if folder == "venue=okx" else table / folder
        assert sum(f"{named}:" in line for line in found) == 1
    assert not [line for line in found if "other" in line]


def test_a_file_out_of_place_is_named_and_not_its_folder(store, bars, caplog):
    store.append("bars", bars)
    stray = store.root / "bars" / "venue=binance" / "x.parquet"
    stray.write_bytes(b"junk")
    stray.with_name("y.parquet").write_bytes(b"junk")
    for _ in range(2):
        assert len(store.read("bars")) == len(bars)
    (line,) = warnings_of(caplog)  # once for the folder
    assert str(stray) in line or str(stray.with_name("y.parquet")) in line


def test_a_plain_file_with_a_name_of_the_layout_hides_nothing(store, bars, caplog):
    store.append("bars", bars)
    for name in ("venue=okx", "venue=binance/month=2025-01", "venue=binance/notes.txt"):
        (store.root / "bars" / name).write_bytes(b"junk")
    pd.testing.assert_frame_equal(store.read("bars"), conform("bars", bars))
    assert not caplog.records


def test_a_folder_that_is_gone_after_the_listing_is_an_error(store, bars, monkeypatch):
    store.append("bars", bars)
    real = os.scandir

    def gone(path):
        if Path(path).name == "month=2026-01":
            raise FileNotFoundError(errno.ENOENT, "gone", str(path))
        return real(path)

    monkeypatch.setattr(os, "scandir", gone)
    with pytest.raises(StorageError, match="month=2026-01"):
        store.read("bars")


def link(at, target):
    """A link to a folder that needs no privilege."""
    if sys.platform == "win32":
        import _winapi

        _winapi.CreateJunction(str(target), str(at))
    else:
        at.symlink_to(target, target_is_directory=True)


@pytest.mark.parametrize("place", ["bars", "bars/venue=okx", "bars/venue=binance/month=2025-01"])
def test_a_link_without_target_is_an_error(tmp_path, bars, place):
    store = Store(tmp_path / "own")
    if place != "bars":
        store.append("bars", bars)
    at, target = store.root / place, tmp_path / "target"
    at.parent.mkdir(parents=True, exist_ok=True)
    target.mkdir()
    link(at, target)
    target.rmdir()
    with pytest.raises(StorageError):
        store.read("bars")


def test_a_table_whose_folder_appears_while_it_is_listed_is_still_empty(tmp_path, bars, monkeypatch):
    store = Store(tmp_path / "own")
    Store(tmp_path / "writer").append("bars", bars)
    real = storage._entries

    def appears(folder):
        if folder == store.root / "bars" and not folder.exists():
            folder.parent.mkdir(parents=True, exist_ok=True)
            (tmp_path / "writer" / "bars").rename(folder)  # the first writer, right after the listing failed
            raise FileNotFoundError(folder)
        return real(folder)

    monkeypatch.setattr(storage, "_entries", appears)
    assert len(store.read("bars")) == 0
    assert len(store.read("bars")) == len(bars)


def test_a_root_that_is_a_file_is_refused(tmp_path):
    (tmp_path / "file").write_bytes(b"")
    with pytest.raises(ConfigError, match=r"paths\.store"):
        Store(tmp_path / "file")


def test_an_extra_store_without_a_table_warns_once(tmp_path, bars, caplog):
    Store(tmp_path / "deep" / "store").append("bars", bars)
    Store(tmp_path / "copy").append("bars", bars)
    store = Store(tmp_path / "own", [tmp_path / "deep", tmp_path / "copy"])
    store.read("bars")
    store.read("bars")
    (line,) = warnings_of(caplog)
    assert str(tmp_path / "deep") in line


# --- durability ---


@pytest.fixture
def synced(monkeypatch):
    calls = []
    monkeypatch.setattr(storage, "_SYNC_FOLDERS", True)
    monkeypatch.setattr(storage, "_sync_folder", calls.append)
    return calls


def test_every_folder_on_the_way_is_synced_after_the_renames(tmp_path, bars, synced, monkeypatch):
    store = Store(tmp_path / "new" / "store")
    real = os.replace

    def replace(source, target):
        assert synced == []
        real(source, target)

    monkeypatch.setattr(os, "replace", replace)
    store.append("bars", bars)
    venue = store.root / "bars" / "venue=binance"
    months = [venue / "month=2026-01", venue / "month=2026-02"]
    assert synced == [*months, venue, store.root / "bars", store.root, tmp_path / "new", tmp_path]
    synced.clear()
    store.append("bars", bars)  # the folders exist: another writer may not have synced them yet
    assert synced == [*months, venue, store.root / "bars", store.root]
    synced.clear()
    store.append("bars", empty_frame("bars"))
    assert synced == []


def test_no_folder_is_synced_on_windows():
    assert storage._SYNC_FOLDERS is (os.name != "nt")


def test_a_failed_sync_is_an_error_and_the_file_is_there(store, bars, monkeypatch):
    monkeypatch.setattr(storage, "_SYNC_FOLDERS", True)
    monkeypatch.setattr(storage, "_sync_folder", raise_oserror)
    with pytest.raises(StorageError):
        store.append("bars", bars)
    assert [p.suffix for p in files(store.root)] == [".parquet", ".parquet"]
    monkeypatch.undo()
    store.append("bars", bars)
    pd.testing.assert_frame_equal(store.read("bars"), conform("bars", bars))


@pytest.mark.parametrize(
    "number", [errno.EINVAL, errno.ENOTSUP, errno.EOPNOTSUPP], ids=["inval", "notsup", "opnotsupp"]
)
def test_a_folder_sync_that_is_not_supported_warns_once_per_store(tmp_path, bars, monkeypatch, caplog, number):
    monkeypatch.setattr(storage, "_SYNC_FOLDERS", True)
    monkeypatch.setattr(storage, "_sync_folder", raising(OSError(number, "not supported")))
    store = Store(tmp_path / "store")
    store.append("bars", bars)
    store.append("bars", bars)
    (line,) = warnings_of(caplog)
    assert str(store.root) in line
    Store(tmp_path / "store").append("bars", bars)
    assert len(warnings_of(caplog)) == 2
    pd.testing.assert_frame_equal(store.read("bars"), conform("bars", bars))


def test_a_folder_is_opened_synced_and_closed(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(os, "open", lambda path, flags: calls.append((path, flags)) or 99)
    monkeypatch.setattr(os, "fsync", raising(OSError(errno.EIO, "bad")))
    monkeypatch.setattr(os, "close", calls.append)
    with pytest.raises(OSError, match="bad"):
        storage._sync_folder(tmp_path)
    assert calls == [(tmp_path, os.O_RDONLY), 99]


@pytest.mark.skipif(sys.platform == "win32", reason="Windows opens no folder")
def test_a_folder_can_be_synced(tmp_path):
    storage._sync_folder(tmp_path)


@pytest.mark.parametrize(("failures", "stored"), [(3, True), (1000, False)], ids=["for a moment", "for good"])
def test_a_rename_held_by_a_scanner_is_tried_again(store, bars, monkeypatch, failures, stored):
    real, left, slept = os.replace, [failures], []

    def replace(source, target):
        if left[0]:
            left[0] -= 1
            raise PermissionError(errno.EACCES, "held by a scanner")
        real(source, target)

    monkeypatch.setattr(os, "replace", replace)
    monkeypatch.setattr(time, "sleep", slept.append)
    if stored:
        store.append("bars", bars)
        assert len(files(store.root)) == 2
    else:
        with pytest.raises(StorageError):
            store.append("bars", bars)
        assert files(store.root) == []
    assert 0 < sum(slept) < 0.5


def test_an_extra_store_that_goes_away_between_listing_and_loading_is_an_error(tmp_path, bars, monkeypatch):
    (january, _) = Store(tmp_path / "copy").append("bars", bars)
    store = Store(tmp_path / "own", [tmp_path / "copy"])
    on_open(monkeypatch, january.resolve(), lambda: (tmp_path / "copy").rename(tmp_path / "moved"))
    with pytest.raises(StorageError):
        store.read("bars")
    assert store.unreadable() == ()


# --- damaged files ---


def _wrong_type(path):
    table = pq.ParquetFile(path).read()
    at = table.schema.get_field_index("trades")
    pq.write_table(table.set_column(at, "trades", table["trades"].cast(pa.float64())), path)


def _missing_column(path):
    pq.write_table(pq.ParquetFile(path).read().drop_columns(["close"]), path)


def _another_column(path):
    table = pq.ParquetFile(path).read()
    pq.write_table(table.append_column("extra", table["close"]), path)


def _flipped_byte(path):
    content = bytearray(path.read_bytes())
    column = pq.ParquetFile(path).metadata.row_group(0).column(0)
    start = column.dictionary_page_offset or column.data_page_offset
    content[start + column.total_compressed_size - 3] ^= 0xFF
    path.write_bytes(bytes(content))


def _name_that_is_no_text(path):
    content = path.read_bytes()
    path.write_bytes(content.replace(b"taker_buy_base", b"taker_buy_\x93ase"))


@pytest.mark.parametrize(
    "damage",
    [
        lambda path: path.write_bytes(path.read_bytes()[:100]),
        lambda path: path.write_bytes(path.read_bytes()[:-1]),
        lambda path: path.write_bytes(b""),
        lambda path: path.write_bytes(b"not parquet at all"),
        _wrong_type,
        _missing_column,
        _another_column,
        _flipped_byte,
        _name_that_is_no_text,
    ],
    ids=["cut", "one byte short", "empty", "text", "wrong type", "missing column", "extra column", "bit", "name"],
)
def test_a_damaged_file_is_reported_and_the_rest_is_read(store, bars, caplog, damage):
    (good,) = store.append("bars", one_month(bars))
    bad = good.with_name("20260101T000000-deadbeef.parquet")
    bad.write_bytes(good.read_bytes())
    damage(bad)
    for _ in range(2):
        pd.testing.assert_frame_equal(store.read("bars"), conform("bars", one_month(bars)))
    assert store.unreadable() == (bad,)
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == 1
    assert bad.name in caplog.text


@pytest.mark.parametrize(("method", "columns"), [("read", None), ("iter_batches", ["close", "period_start"])])
def test_a_file_that_gives_fewer_rows_than_it_says_is_unreadable(store, bars, monkeypatch, method, columns):
    january, _ = store.append("bars", bars)
    real = getattr(pq.ParquetFile, method)

    def short(self, *args, **options):
        found = real(self, *args, **options)
        if method == "iter_batches":
            found = list(found)
            return found[:0] if found[0]["period_start"][0].as_py().month == 1 else found
        return found.slice(0, 0) if found["period_start"][0].as_py().month == 1 else found

    # A footer with a damaged row count of a row group reads so, without any error.
    monkeypatch.setattr(pq.ParquetFile, method, short)
    assert len(store.read("bars", columns=columns)) == 2
    assert store.unreadable() == (january,)


def test_damage_that_keeps_size_and_time_counts_for_every_read_once_seen(store, bars):
    (path,) = store.append("bars", one_month(bars))
    store.read("bars")
    stamp = path.stat().st_mtime_ns
    _flipped_byte(path)  # in the first column, venue
    os.utime(path, ns=(stamp, stamp))
    assert store.read("bars").empty
    assert store.read("bars", columns=["close"]).empty
    assert store.unreadable() == (path,)


@pytest.mark.parametrize("columns", [None, ["close"]], ids=["every column", "one column"])
def test_a_file_whose_fields_take_no_missing_value_fits_the_table(store, bars, columns):
    (january, _) = store.append("bars", bars)
    table = pq.ParquetFile(january).read()
    pq.write_table(table.cast(pa.schema([field.with_nullable(False) for field in table.schema])), january)
    expected = conform("bars", bars)
    pd.testing.assert_frame_equal(store.read("bars", columns=columns), expected[columns or list(expected.columns)])
    assert store.unreadable() == ()


def test_unreadable_files_are_sorted(store, bars):
    paths = store.append("bars", bars)
    for path in paths:
        path.write_bytes(b"")
    pd.testing.assert_frame_equal(store.read("bars"), empty_frame("bars"))
    assert store.unreadable() == tuple(sorted(paths))


@pytest.mark.parametrize(
    "error",
    [
        PermissionError(errno.EACCES, "held by another program"),
        OSError(errno.EMFILE, "too many open files"),
        FileNotFoundError(errno.ENOENT, "gone"),
    ],
    ids=["locked", "too many open files", "gone"],
)
def test_a_passing_problem_is_an_error_and_no_damaged_file(store, bars, monkeypatch, error):
    january, _ = store.append("bars", bars)
    on_open(monkeypatch, january, raising(error))
    with pytest.raises(StorageError, match=january.name):
        store.read("bars")
    assert store.unreadable() == ()


@pytest.mark.parametrize("error", [MemoryError("no memory"), pa.ArrowMemoryError("malloc failed")])
def test_a_memory_error_passes_through(store, bars, monkeypatch, error):
    store.append("bars", bars)
    monkeypatch.setattr(pq.ParquetFile, "read", raising(error))
    monkeypatch.setattr(pq.ParquetFile, "iter_batches", raising(error))
    for columns in (None, ["close"]):
        with pytest.raises(MemoryError):
            store.read("bars", columns=columns)
    assert store.unreadable() == ()


def test_a_bad_sector_is_damage(store, bars, monkeypatch):
    january, _ = store.append("bars", bars)
    on_open(monkeypatch, january, raising(OSError(errno.EIO, "bad sector")))
    assert len(store.read("bars")) == 2
    assert store.unreadable() == (january,)


def test_a_file_held_for_a_moment_is_tried_again(store, bars, monkeypatch):
    january, _ = store.append("bars", bars)
    left, slept = [PermissionError(errno.EACCES, "held")] * 3, []

    def held():
        if left:
            raise left.pop()

    on_open(monkeypatch, january, held)
    monkeypatch.setattr(time, "sleep", slept.append)
    assert len(store.read("bars")) == len(bars)
    assert len(slept) == 3


def test_the_retries_end_well_under_a_second(store, bars, monkeypatch):
    january, _ = store.append("bars", bars)
    slept = []
    on_open(monkeypatch, january, raising(PermissionError(errno.EACCES, "held")))
    monkeypatch.setattr(time, "sleep", slept.append)
    with pytest.raises(StorageError):
        store.read("bars")
    assert 0 < sum(slept) < 0.5
    assert len(slept) >= 3


def test_a_file_that_reads_well_again_is_no_longer_unreadable(store, bars, caplog):
    (path,) = store.append("bars", one_month(bars))
    content = path.read_bytes()
    for _ in range(2):
        path.write_bytes(content[:100])
        assert store.read("bars").empty
        assert store.unreadable() == (path,)
        path.write_bytes(content)
        assert len(store.read("bars")) == len(one_month(bars))
        assert store.unreadable() == ()
    assert len(warnings_of(caplog)) == 2


def test_a_folder_that_cannot_be_listed_is_an_error(store, bars, monkeypatch):
    store.append("bars", bars)
    real = os.scandir

    def refuse(path):
        if Path(path).name == "month=2026-01":
            raise PermissionError(13, "no", str(path))
        return real(path)

    monkeypatch.setattr(os, "scandir", refuse)
    with pytest.raises(StorageError, match="month=2026-01"):
        store.read("bars")


# --- failures of the disk ---


def test_a_failed_write_leaves_nothing(store, bars, monkeypatch):
    monkeypatch.setattr(os, "replace", raise_oserror)
    with pytest.raises(StorageError):
        store.append("bars", bars)
    assert files(store.root) == []  # no temporary file either


@pytest.mark.parametrize(
    "broken", ["os.fsync", "pathlib.Path.mkdir", "pathlib.Path.exists", "pyarrow.parquet.write_table"]
)
def test_every_failure_of_the_disk_is_a_storage_error(store, bars, monkeypatch, broken):
    monkeypatch.setattr(broken, raise_oserror)
    with pytest.raises(StorageError):
        store.append("bars", bars)
    monkeypatch.undo()
    assert not store.root.exists() or files(store.root) == []


def test_a_second_append_that_fails_in_its_second_month_keeps_what_was_written_valid(store, bars, monkeypatch):
    first = store.append("bars", seen(bars, T0, close=1.0))
    fail_on_call(monkeypatch, 2)
    with pytest.raises(StorageError):
        store.append("bars", seen(bars, T1, close=2.0))
    added = [p for p in files(store.root) if p not in first]
    assert [(p.parent.name, p.suffix) for p in added] == [("month=2026-01", ".parquet")]  # and no temporary file
    rows = store.read("bars")
    assert rows.groupby(rows.period_start.dt.month).close.unique().map(list).to_dict() == {1: [2.0], 2: [1.0]}
    assert store.unreadable() == ()
    store.append("bars", seen(bars, T1, close=2.0))  # a retry
    assert set(store.read("bars").close) == {2.0}
    assert len(store.read("bars")) == len(bars)


def test_all_temporary_files_are_written_before_the_first_rename(store, bars, monkeypatch):
    real, synced = os.fsync, []

    def second_fails(number):
        synced.append(number)
        if len(synced) == 2:
            raise OSError("the disk is full")
        real(number)

    monkeypatch.setattr(os, "fsync", second_fails)
    with pytest.raises(StorageError):
        store.append("bars", bars)
    assert files(store.root) == []


def test_a_temporary_file_that_cannot_be_removed_does_not_hide_the_failure(store, bars, monkeypatch, caplog):
    monkeypatch.setattr(os, "replace", raise_oserror)
    monkeypatch.setattr("pathlib.Path.unlink", raise_oserror)
    with pytest.raises(StorageError):
        store.append("bars", bars)
    assert "cannot remove" in caplog.text
    assert store.read("bars").empty


def test_a_temporary_name_in_use_is_not_taken(store, bars, monkeypatch):
    names = iter(["00000000", "11111111"])
    monkeypatch.setattr("secrets.token_hex", lambda size: next(names))
    folder = store.root / "bars" / "venue=binance" / "month=2026-01"
    folder.mkdir(parents=True)
    other = folder / ".20260101T020000-00000000.parquet.tmp"
    other.write_bytes(b"of another writer")
    (path,) = store.append("bars", one_month(bars))
    assert path.stem.endswith("11111111")
    assert other.read_bytes() == b"of another writer"


def test_a_size_that_cannot_be_read_is_an_error(store, monkeypatch):
    monkeypatch.setattr(os, "scandir", raise_oserror)
    with pytest.raises(StorageError):
        store.size()


# --- extra stores ---


def test_extra_stores_are_read_and_never_written(tmp_path, bars):
    other = Store(tmp_path / "copy")
    other.append("bars", bars)
    before = snapshot(tmp_path / "copy")
    store = Store(tmp_path / "own", [tmp_path / "copy"])
    store.append("bars", bars)
    store.append_batch("funding", Batch(filled_row("funding"), (), (DOWNLOAD,)))
    assert len(store.read("bars")) == len(bars)
    assert snapshot(tmp_path / "copy") == before


def test_a_missing_extra_store_is_an_error(tmp_path):
    with pytest.raises(ConfigError, match="extra_stores"):
        Store(tmp_path, [tmp_path / "gone"])


def test_an_extra_store_that_cannot_be_looked_at_is_an_error(tmp_path, monkeypatch):
    monkeypatch.setattr("pathlib.Path.is_dir", raise_oserror)
    with pytest.raises(ConfigError, match="extra_stores"):
        Store(tmp_path / "own", [tmp_path])


def test_an_extra_store_that_disappears_is_an_error(tmp_path, bars):
    Store(tmp_path / "copy").append("bars", bars)
    store = Store(tmp_path / "own", [tmp_path / "copy"])
    assert len(store.read("bars")) == len(bars)
    (tmp_path / "copy").rename(tmp_path / "moved")
    with pytest.raises(StorageError, match="copy"):
        store.read("bars")
    assert store.unreadable() == ()


def test_the_own_root_or_a_repeated_path_is_read_once(tmp_path, bars, monkeypatch):
    Store(tmp_path / "own").append("bars", bars)
    Store(tmp_path / "copy").append("bars", bars)
    opened = []
    real = pq.ParquetFile.__init__

    def record(self, source, *args, **options):
        opened.append(source)
        real(self, source, *args, **options)

    monkeypatch.setattr(pq.ParquetFile, "__init__", record)
    monkeypatch.chdir(tmp_path)
    store = Store(tmp_path / "own", [Path("own"), tmp_path / "copy", Path("copy"), tmp_path / "copy" / ".." / "copy"])
    store.read("bars")
    assert len(opened) == 4


def test_the_own_root_as_extra_store_need_not_exist(tmp_path):
    assert Store(tmp_path / "new", [tmp_path / "new"]).read("bars").empty


def test_a_root_that_does_not_exist_is_empty(store):
    pd.testing.assert_frame_equal(store.read("bars"), empty_frame("bars"))
    assert store.size() == 0
    assert not store.root.exists()


def test_size_counts_the_own_root(tmp_path, bars):
    Store(tmp_path / "copy").append("bars", bars)
    store = Store(tmp_path / "own", [tmp_path / "copy"])
    assert store.size() == 0
    paths = store.append_batch("bars", Batch(bars, (), (DOWNLOAD,)))
    assert store.size("bars") == sum(p.stat().st_size for p in paths[:2])
    assert store.size() == sum(p.stat().st_size for p in paths)
    assert store.size("funding") == 0


def test_open_store_takes_both_paths_from_the_file(tmp_path, bars):
    Store(tmp_path / "copy").append("bars", bars)
    text = profile_text().replace("extra_stores = []", 'extra_stores = ["copy"]')
    (tmp_path / "config.toml").write_text(text, encoding="utf-8")
    store = open_store(load_settings(tmp_path / "config.toml"))
    assert store.root == tmp_path / "data" / "store"
    assert len(store.read("bars")) == len(bars)


def test_a_folder_named_like_a_file_is_no_reason_to_warn(store, bars, caplog):
    store.append("bars", bars)
    month = store.root / "bars" / "venue=binance" / "month=2026-01"
    (month / "empty.parquet").mkdir()
    (month.parent / "notes" / "old.parquet").mkdir(parents=True)
    store.read("bars")
    assert warnings_of(caplog) == []


def test_a_damaged_file_that_was_deleted_is_not_listed(store, bars):
    january, february = store.append("bars", bars)
    january.write_bytes(b"damaged")
    february.write_bytes(b"damaged")
    store.read("bars")
    assert store.unreadable() == (january, february)
    january.unlink()
    assert store.unreadable() == (february,)


# --- what is stored, by the ends of the files, and the space that is left ---


def test_the_summary_of_a_table_is_that_of_its_rows(store, bars):
    paths = store.append("bars", bars)
    paths += store.append("bars", at_venue(one_month(bars), "deribit"))
    found = store.summary("bars")
    rows = store.read("bars")
    assert (found.rows, found.first, found.last) == (len(rows), rows.period_start.min(), rows.period_start.max())
    assert found.first is not None
    assert found.first.tzinfo is UTC
    assert (found.bytes, found.unreadable, found.venues) == (store.size("bars"), (), ("binance", "deribit"))
    assert store.summary("trades") == Summary(0, None, None, 0, (), ())
    with pytest.raises(SchemaError):
        store.summary("candles")


def test_the_summary_decodes_no_row(store, bars, monkeypatch):
    store.append("bars", bars)
    monkeypatch.setattr(pq.ParquetFile, "read", raising(AssertionError("a row was read")))
    monkeypatch.setattr(pq.ParquetFile, "iter_batches", raising(AssertionError("a row was read")))
    assert store.summary("bars").rows == len(bars)


def test_the_summary_of_a_file_without_statistics_reads_the_time_column(store, bars):
    whole = [store.append("bars", bars), store.summary("bars")][1]
    for path in files(store.root):
        pq.write_table(pq.ParquetFile(path).read(), path, write_statistics=False)
    found = store.summary("bars")
    assert (found.rows, found.first, found.last) == (whole.rows, whole.first, whole.last)


def test_the_summary_counts_the_extra_stores_and_a_row_that_was_stored_twice(tmp_path, bars):
    Store(tmp_path / "copy").append("bars", bars)
    store = Store(tmp_path / "store", [tmp_path / "copy"])
    store.append("bars", bars)
    found = store.summary("bars")
    assert found.rows == 2 * len(bars)
    assert found.bytes == 2 * store.size("bars")


@pytest.mark.parametrize("damage", [lambda path: path.write_bytes(b"not parquet at all"), _missing_column])
def test_the_summary_names_a_file_with_an_unreadable_footer(store, bars, damage):
    january, february = store.append("bars", bars)
    damage(january)
    found = store.summary("bars")
    assert (found.unreadable, found.rows) == ((january,), len(bars) - len(one_month(bars)))
    assert found.bytes == january.stat().st_size + february.stat().st_size  # it is still on the disk
    assert found.venues == ("binance",)


@pytest.mark.parametrize("end", ["min", "max"])
def test_a_flipped_bit_in_the_ends_of_a_footer_is_an_unreadable_footer(store, bars, end):
    january, _ = store.append("bars", bars)
    content = january.read_bytes()
    footer = len(content) - 8 - int.from_bytes(content[-8:-4], "little")
    at = pq.ParquetFile(january).schema_arrow.names.index(TABLES["bars"].time_column)
    stamp = getattr(pq.ParquetFile(january).metadata.row_group(0).column(at).statistics, end)
    said = ((stamp - datetime(1970, 1, 1, tzinfo=UTC)) // timedelta(microseconds=1)).to_bytes(8, "little")
    assert said in content[footer:]
    flipped = said[:-1] + bytes([said[-1] ^ 0x20])  # hundreds of thousands of years
    january.write_bytes(content[:footer] + content[footer:].replace(said, flipped))
    found = store.summary("bars")
    assert (found.unreadable, found.rows) == ((january,), len(bars) - len(one_month(bars)))


def test_a_stamp_that_python_cannot_hold_is_an_unreadable_footer_without_statistics_too(store, bars):
    (path,) = store.append("bars", one_month(bars))
    rows = pq.ParquetFile(path).read()
    at = rows.schema.names.index("period_start")
    far = pa.array([2**62] * len(rows), pa.int64()).cast(rows.schema.field(at).type)
    pq.write_table(rows.set_column(at, rows.schema.field(at), far), path, write_statistics=False)
    assert store.summary("bars").unreadable == (path,)


def test_a_sound_footer_does_not_clear_a_damaged_file(store, bars):
    (path,) = store.append("bars", one_month(bars))
    _flipped_byte(path)
    assert store.read("bars").empty
    assert store.summary("bars").unreadable == ()
    assert store.unreadable() == (path,)


def test_the_summary_of_a_file_that_is_held_is_an_error(store, bars, monkeypatch):
    january, _ = store.append("bars", bars)
    on_open(monkeypatch, january, raising(PermissionError(errno.EACCES, "held")))
    monkeypatch.setattr(time, "sleep", lambda seconds: None)
    with pytest.raises(StorageError, match=january.name):
        store.summary("bars")


def test_free_bytes_are_those_of_the_nearest_folder_that_exists(store, monkeypatch):
    asked = []
    monkeypatch.setattr(shutil, "disk_usage", lambda path: asked.append(Path(path)) or SimpleNamespace(free=1))
    assert store.free_bytes() == 1
    store.root.mkdir()
    assert store.free_bytes() == 1
    assert asked == [store.root.parent, store.root]


def test_a_disk_that_does_not_say_its_space_is_an_error(store, monkeypatch):
    monkeypatch.setattr(shutil, "disk_usage", raise_oserror)
    with pytest.raises(StorageError, match="free space"):
        store.free_bytes()

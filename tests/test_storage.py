"""The append-only store: nothing is lost, hidden or rewritten."""

from __future__ import annotations

import logging
import os
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import dateutil.tz
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from crypto_quant.config.loader import load_settings, profile_text
from crypto_quant.errors import ConfigError, SchemaError, StorageError
from crypto_quant.models import TABLES, Batch, Download, conform, empty_frame
from crypto_quant.storage import Store, open_store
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
            "name": ["a", "b"][rng.integers(2)],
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


def test_venue_on_a_table_without_that_column_is_an_error(store):
    with pytest.raises(SchemaError, match="venue"):
        store.read("downloads", venue="binance")


@pytest.mark.parametrize("venue", ["../x", "a/b", "", "CON", "con", "lpt9", "com1", "none", "Binance", "a\n", "_a"])
def test_a_venue_is_never_a_path(store, bars, venue):
    with pytest.raises(SchemaError):
        store.append("bars", bars.assign(venue=venue))
    with pytest.raises(SchemaError):
        store.read("bars", venue=venue)
    assert not store.root.exists()


def test_venues_with_digits_dashes_and_underscores_are_fine(store, bars):
    store.append("bars", bars.assign(venue="0x_a-b"))
    assert len(store.read("bars", venue="0x_a-b")) == len(bars)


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


def test_columns_that_nobody_needs_are_not_decoded(store, bars, monkeypatch):
    store.append("bars", bars)
    asked = []
    real = pq.ParquetFile.read

    def read(self, columns=None, **options):
        asked.append(set(columns or ()))
        return real(self, columns=columns, **options)

    monkeypatch.setattr(pq.ParquetFile, "read", read)
    store.read("bars", columns=["close"])
    assert asked
    assert all("close" in names and "open" not in names for names in asked)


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


def test_a_file_that_gives_fewer_rows_than_it_says_is_unreadable(store, bars, monkeypatch):
    january, _ = store.append("bars", bars)
    real = pq.ParquetFile.read

    def short(self, *args, **options):
        table = real(self, *args, **options)
        return table.slice(0, 0) if self.metadata.num_rows and table["period_start"][0].as_py().month == 1 else table

    # A footer with a damaged row count of a row group reads so, without any error.
    monkeypatch.setattr(pq.ParquetFile, "read", short)
    assert len(store.read("bars")) == 2
    assert store.unreadable() == (january,)


def test_unreadable_files_are_sorted(store, bars):
    paths = store.append("bars", bars)
    for path in paths:
        path.write_bytes(b"")
    pd.testing.assert_frame_equal(store.read("bars"), empty_frame("bars"))
    assert store.unreadable() == tuple(sorted(paths))


def test_a_file_without_permission_is_unreadable(store, bars, monkeypatch):
    january, _ = store.append("bars", bars)
    real = pq.ParquetFile.__init__

    def refuse(self, source, *args, **options):
        if Path(source) == january:
            raise PermissionError("no")
        real(self, source, *args, **options)

    monkeypatch.setattr(pq.ParquetFile, "__init__", refuse)
    assert len(store.read("bars")) == 2
    assert store.unreadable() == (january,)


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

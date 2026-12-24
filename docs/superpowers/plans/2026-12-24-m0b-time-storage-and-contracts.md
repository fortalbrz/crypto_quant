# M0b: Time, Instruments, Storage and Contract Suites Implementation Plan

> The design was approved on 2026-12-24. A change of the design changes this plan first.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A dated, append-only store and a synthetic market, with test suites that any data provider can be held against.

**Architecture:** Each table is a schema held as data. Writers only ever add files; the reader joins them, drops duplicates and derives what depends on later rows. What data may be shown follows the data: a value keeps the set of its sources, and anything that lost the set counts as private. The contract suites are plain functions, so they run from pytest and from the command line.

**Tech Stack:** Python 3.13, pandas, pyarrow, typer, rich, pytest.

**Spec:** [`docs/superpowers/specs/2026-12-24-crypto-quant-design.md`](../specs/2026-12-24-crypto-quant-design.md), sections 5.2, 6.1 to 6.3, 7.1, 14, 15.1 and 17 (row M0).

**Before:** [M0a](2026-12-24-m0a-skeleton-and-configuration.md) complete. **After:** M0c.

## Global Constraints

All constraints of M0a hold. In addition:

- "All stamps are UTC, `timestamp[us, UTC]`." A stamp without a time zone is an error, never a guess.
- Time columns are only `period_start`, `period_end`, `ts_raw`, `available_at`, `first_seen_at`, `retrieved_at`; the end of a bar is exclusive.
- "Prices and sizes are `float64`. Missing is NaN, never 0." Fields of a specification are `Decimal`.
- "Raw data is never changed." A stored file is never opened for writing again.
- "A recoverable failure returns a `Batch` with a gap and a log line; it does not raise."
- "An unknown permission is `False`."
- Each task that adds a public name, command or key changes its block and mark in `llms-full.txt` in the same commit (`tests/test_docs.py` fails otherwise).
- No module reads the clock itself: a function that needs the time takes `now: datetime` or a `Clock`.
- Invented instruments carry invented names (`AAA`, `BBB`), so that no synthetic number can pass for a real one.

## Review Focus

1. The same snapshot stored twice, or the back-fill and the recorder writing at the same moment: every row is read once (Task 4).
2. A file cut short by a power loss: the rest of the store stays readable and the loss is reported, not silent (Task 4).
3. The venue sends `"0.01000000"` today and `"0.01"` tomorrow: no new row of the specification (Task 2).
4. Private rows combined with open rows through `derive`, by any function: the result is private (Task 3).
5. A provider that returns less than was asked without saying so: the suite fails it (Task 7).

## Decisions that the design leaves open

- **`valid_to` is derived when reading**: it is the next `valid_from`. A closing row is written only when the venue itself says that the instrument ended.
- **A symbol that comes back** opens a new row under the same id, with a warning. The suffix `#2` is given only by the map in `instruments.toml`, because a pause and a new coin look the same in the data.
- **A date before the first observation** returns the first known specification with `assumed = True`.
- **`Sourced` instead of `DataFrame.attrs`**: pandas keeps `attrs` when a private column is assigned to an open frame, which would leak.
- **`available_at` of a block trade** is always `period_end + 8 h` with `pit = "rule"`, also when it was read earlier: the value then does not depend on the time of the download, and errs on the late side. Such a row may lie after `retrieved_at`.
- **The table of a plugin** is described by the plugin (`ProviderEntry.keys`), so that strict keys and "core change: none" both hold.
- Schemas of `liquidations`, `ptax` and `tax_events` come with the milestone that first writes them. `as_of`, calendars, quality flags and the enforcement of licences in services are M1.

## File Structure

| File | Responsibility |
|---|---|
| `src/crypto_quant/models.py` | `Clock`, `utc`, `TableSchema`, `TABLES`, `conform`, `Gap`, `Download`, `Batch` |
| `src/crypto_quant/instruments.py`, `instruments.toml` | `InstrumentSpec` and its parts, ids, change detection, `Specs`; asset map, fees |
| `src/crypto_quant/licence.py` | `Licence`, `Sourced`, `derive`, `output_class` |
| `src/crypto_quant/storage.py` | `Store`: append and read |
| `src/crypto_quant/coverage.py` | intervals asked, done and missing |
| `src/crypto_quant/providers/base.py`, `registry.py` | protocols; names, factories and the gate |
| `src/crypto_quant/providers/synthetic.py` | the synthetic world |
| `src/crypto_quant/testing/__init__.py`, `testing/data.py` | contract suites |
| `src/crypto_quant/cli/provider_cmds.py` | `providers list`, `providers test`, `test providers` |

`licence.py` sits beside `providers/`, not inside as in design 5.1, because charts and services need it without the providers.

---

### Task 1: Time and tables

**Files:**
- Create: `src/crypto_quant/models.py`
- Modify: `src/crypto_quant/errors.py` (`SchemaError`, `StorageError`, both `CryptoQuantError`)
- Test: `tests/test_models.py`

**Interfaces:**
- Produces:

```python
class Clock(Protocol):
    def now(self) -> datetime: ...                       # aware, UTC
class SystemClock: ...                                   # the only caller of datetime.now
def utc(value: datetime) -> datetime                     # converts; naive -> SchemaError

@dataclass(frozen=True)
class TableSchema:
    name: str
    key: tuple[str, ...]
    columns: Mapping[str, pa.DataType]                   # the common columns included
    time_column: str                                     # what `read` filters and what gives the month
    versioned: bool                                      # True: every version is kept (instruments, series, asset_daily); unique on key + retrieved_at
TABLES: Mapping[str, TableSchema]
def empty_frame(table: str) -> pd.DataFrame
def conform(table: str, frame: pd.DataFrame) -> pd.DataFrame

GapReason = Literal["empty", "geo", "rate_limit", "error", "terms", "retired", "missed", "disk"]
@dataclass(frozen=True)
class Gap:  start: datetime; end: datetime; reason: GapReason; detail: str = ""
@dataclass(frozen=True)
class Download:  url: str; retrieved_at: datetime; bytes: int; sha256: str; terms_version: str; rows: int
@dataclass(frozen=True)
class Batch:  frame: pd.DataFrame; gaps: tuple[Gap, ...] = (); downloads: tuple[Download, ...] = ()
```

- `TABLES` of M0b: `instruments`, `bars`, `funding`, `open_interest`, `option_quotes`, `trades`, `series`, `venue_status`, `asset_daily`, `book_snapshots`, `downloads` with the keys and columns of design 6.3, and `coverage` with key `item, venue, scope, start, end, retrieved_at` and the columns `state` (`done`, `gap`), `reason`, `detail`, `rows`, `bytes`. `downloads` and `coverage` have no common columns.

- [ ] **Step 1: Write the failing tests**

```python
def test_utc_converts_and_refuses_a_naive_stamp():
    assert utc(datetime(2026, 1, 1, 9, tzinfo=timezone(timedelta(hours=-3)))) == datetime(2026, 1, 1, 12, tzinfo=UTC)
    with pytest.raises(SchemaError, match="time zone"):
        utc(datetime(2026, 1, 1))

@pytest.mark.parametrize("table", TABLES)
def test_empty_frame_conforms_and_keeps_its_types(table):
    frame = conform(table, empty_frame(table))
    assert list(frame.columns) == list(TABLES[table].columns)
    for name, kind in TABLES[table].columns.items():
        if pa.types.is_timestamp(kind):
            assert str(frame[name].dtype) == "datetime64[us, UTC]"

def test_keys_name_existing_columns():
    assert all(set(t.key) <= set(t.columns) and t.time_column in t.columns for t in TABLES.values())

def test_common_columns():
    common = {"venue", "instrument_id", "source", "available_at", "first_seen_at", "retrieved_at", "pit"}
    assert common <= set(TABLES["trades"].columns)

@pytest.mark.parametrize(("change", "message"), [
    (lambda f: f.drop(columns="close"), "close"), (lambda f: f.assign(extra=1), "extra"),
    (lambda f: f.assign(period_start=f.period_start.dt.tz_localize(None)), "period_start"),
    (lambda f: f.assign(instrument_id=None), "instrument_id"), (lambda f: pd.concat([f, f]), "duplicate"),
    (lambda f: f.assign(pit="maybe"), "pit"), (lambda f: f.assign(close="x"), "close")])
def test_conform_names_the_fault(bars, change, message):
    with pytest.raises(SchemaError, match=message):
        conform("bars", change(bars))

def test_missing_numbers_stay_missing(bars):
    assert conform("bars", bars.assign(volume_quote=None)).volume_quote.isna().all()
```

`series`, `venue_status` and `asset_daily` have no instrument; there `instrument_id` is absent from the schema, and `test_common_columns` runs for each of the other tables.

- [ ] **Step 2: Run** `uv run pytest tests/test_models.py --no-cov`. Expected: FAIL, module missing
- [ ] **Step 3: Implement**; `uv add pyarrow`. `conform` sorts by the key.
- [ ] **Step 4: Run** `make check`. Expected: PASS
- [ ] **Step 5: Commit** with `feat: add the time vocabulary and the table schemas`

### Task 2: Instruments

**Files:**
- Create: `src/crypto_quant/instruments.py`, `src/crypto_quant/instruments.toml`
- Modify: `src/crypto_quant/errors.py` (`AmbiguousSpecError`)
- Test: `tests/test_instruments.py`

**Interfaces:**
- Consumes: `utc`, `conform` (Task 1).
- Produces: `InstrumentSpec` with exactly the fields of design 6.2, and

```python
Kind = Literal["spot", "perp", "future", "option", "token"]
AssetClass = Literal["crypto", "stable", "wrapped", "tradfi", "index", "premarket"]
@dataclass(frozen=True)
class Tick:  size: Decimal
@dataclass(frozen=True)
class SignificantFigures:  n: int; max_decimals: int
PriceRule = Tick | SignificantFigures
@dataclass(frozen=True)
class FundingSchedule:  interval_h: int; cap: Decimal | None; floor: Decimal | None; interest: Decimal | None; payment_price: Literal["mark", "oracle"]
@dataclass(frozen=True)
class FeeSchedule:  maker: Decimal; taker: Decimal; read_on: date
@dataclass(frozen=True)
class Tier:  up_to: Decimal | None; rate: Decimal; amount: Decimal

def make_id(venue: str, kind: Kind, symbol: str, listing: int = 1) -> str
def parse_id(instrument_id: str) -> tuple[str, Kind, str, int]
def canonical(value: Decimal) -> str                     # "0.01000000" -> "0.01", "1E+2" -> "100"
def to_rows(specs: Iterable[InstrumentSpec], *, source: str, basis: str, now: datetime) -> pd.DataFrame
def changes(stored: pd.DataFrame, snapshot: pd.DataFrame) -> pd.DataFrame       # only rows that are new
@dataclass(frozen=True)
class SpecAt:  spec: InstrumentSpec; assumed: bool
class Specs:
    def __init__(self, rows: pd.DataFrame) -> None: ...
    def at(self, instrument_id: str, t: datetime) -> SpecAt: ...                # DataNotFoundError when unknown, not listed yet, or ended
    def only(self, instrument_id: str) -> InstrumentSpec: ...                   # AmbiguousSpecError when more than one row
@dataclass(frozen=True)
class Reuse:  venue: str; symbol: str; start: datetime; listing: int
@dataclass(frozen=True)
class AssetMap:  reviewed_on: date; stables: frozenset[str]; wrapped: Mapping[str, str]; tradfi: frozenset[str]; reused: tuple[Reuse, ...]
    def asset_class(self, asset: str) -> AssetClass: ...
    def listing(self, venue: str, symbol: str, t: datetime) -> int: ...
def load_asset_map() -> AssetMap
```

- Nested fields (`price_rule`, `funding_schedule`, `fee_schedule`, `maintenance_tiers`) are stored as JSON text with sorted keys; a `Decimal` as its `canonical` text.
- `instruments.toml`: `reviewed_on`, the stable, wrapped and `tradfi` coins (M1 completes the last list from the archive; a coin in no list counts as crypto), one `[[reused]]` entry (`binance`, `LUNAUSDT`, `from = 2022-05-31`, `listing = 2`), and the standard spot and futures fees of Binance and Deribit with the date on which they were read from the venue's page.

- [ ] **Step 1: Write the failing tests**

```python
def test_ids():
    assert make_id("binance", "perp", "AAAUSDT") == "binance:perp:AAAUSDT"
    assert parse_id("binance:spot:LUNAUSDT#2") == ("binance", "spot", "LUNAUSDT", 2)
    for bad in ("binance:AAA", "Binance:spot:AAA", "binance:swap:AAA", "binance:spot:A:B", "binance:spot:A#1"):
        with pytest.raises(SchemaError): parse_id(bad)

@pytest.mark.parametrize(("raw", "text"), [("0.01000000", "0.01"), ("100", "100"), ("1E+2", "100"), ("1E-8", "0.00000001"), ("0.000", "0")])
def test_canonical(raw, text):
    assert canonical(Decimal(raw)) == text

def test_round_trip_through_parquet_is_exact(tmp_path, spec):
    rows = to_rows([spec], source="synthetic:world", basis="venue", now=T0)
    rows.to_parquet(tmp_path / "x.parquet")
    assert Specs(pd.read_parquet(tmp_path / "x.parquet")).only(spec.instrument_id) == spec

def test_the_same_values_written_differently_are_no_change(spec):
    again = replace(spec, qty_step=Decimal("0.01000000"))
    assert changes(rows_of(replace(spec, qty_step=Decimal("0.01"))), rows_of(again, now=T1)).empty

def test_a_change_starts_a_row_at_the_time_it_was_seen(spec):
    new = changes(rows_of(spec), rows_of(replace(spec, qty_step=Decimal("0.1")), now=T1))
    specs = Specs(pd.concat([rows_of(spec), new]))
    assert specs.at(spec.instrument_id, T1 - SECOND).spec.qty_step == Decimal("0.01")
    assert specs.at(spec.instrument_id, T1).spec.qty_step == Decimal("0.1")
    assert specs.at(spec.instrument_id, T1 - SECOND).spec.valid_to == T1
    with pytest.raises(AmbiguousSpecError): specs.only(spec.instrument_id)

def test_dates_outside_what_was_seen(spec):        # basis "venue": listed at L, first seen at T0
    specs = Specs(rows_of(replace(spec, valid_from=L), basis="venue", now=T0))
    assert specs.at(spec.instrument_id, T0 - DAY).assumed and not specs.at(spec.instrument_id, T0).assumed
    with pytest.raises(DataNotFoundError, match="listed"): specs.at(spec.instrument_id, L - DAY)

def test_unknown_listing_date_is_assumed_not_refused(spec):
    assert Specs(rows_of(spec, basis="first_seen", now=T0)).at(spec.instrument_id, T0 - 900 * DAY).assumed

def test_absence_from_a_snapshot_closes_nothing(spec, other):
    assert changes(rows_of(spec, other), rows_of(spec, now=T1)).empty

def test_an_ended_instrument_is_closed_and_may_come_back(spec, caplog):
    closed = changes(rows_of(spec), rows_of(replace(spec, valid_to=T1), now=T1))
    specs = Specs(pd.concat([rows_of(spec), closed]))
    with pytest.raises(DataNotFoundError, match="ended"): specs.at(spec.instrument_id, T1)
    assert not specs.at(spec.instrument_id, T1 - SECOND).assumed       # the closing row was seen later, the instrument was not
    back = changes(pd.concat([rows_of(spec), closed]), rows_of(spec, now=T2))
    assert back.valid_from.tolist() == [T2] and "came back" in caplog.text

def test_asset_classes():                            # on a map built here: one coin of each list and one of none
    assert [MAP.asset_class(a) for a in ("USDX", "WAAA", "GOLD", "AAA")] == ["stable", "wrapped", "tradfi", "crypto"]

def test_reused_symbol():
    names = load_asset_map()
    assert names.listing("binance", "LUNAUSDT", datetime(2022, 5, 1, tzinfo=UTC)) == 1
    assert names.listing("binance", "LUNAUSDT", datetime(2022, 6, 1, tzinfo=UTC)) == 2
```

- [ ] **Step 2: Run** `uv run pytest tests/test_instruments.py --no-cov`. Expected: FAIL, module missing
- [ ] **Step 3: Implement.** `changes` compares with the latest stored row of the same id, by three rules. (1) A field other than `valid_from` and `valid_to` differs: a new row with `valid_from = retrieved_at`. (2) The snapshot has a `valid_to` that the stored row lacks or that differs: a closing row, which repeats `valid_from` and has the later `retrieved_at`. (3) The stored row is closed and the snapshot is open: a new row with `valid_from = retrieved_at` and a warning. `assumed` uses the earliest `first_seen_at` of `(instrument_id, valid_from)`; `Specs` takes the latest `retrieved_at` per `(instrument_id, valid_from)`, then fills an open `valid_to` from the next row.
- [ ] **Step 4: Run** `make check`. Expected: PASS
- [ ] **Step 5: Commit** with `feat: add dated instrument specifications`

### Task 3: Licences and the sources of a value

**Files:**
- Create: `src/crypto_quant/licence.py`
- Test: `tests/test_licence.py`

**Interfaces:**
- Produces: `Licence` with exactly the fields of design 7.1, and

```python
OutputClass = Literal["open", "chart-only", "local"]
@dataclass(frozen=True)
class Sourced[T]:
    value: T
    sources: frozenset[str]                               # "binance:rest": provider and endpoint family
def from_frame(frame: pd.DataFrame) -> Sourced[pd.DataFrame]          # reads the column `source`; absent or null -> no sources
def derive[T](function: Callable[..., T], *inputs: Sourced[Any], **options: Any) -> Sourced[T]
def output_class(sources: frozenset[str], licences: Mapping[str, Licence]) -> OutputClass
```

- [ ] **Step 1: Write the failing tests**, with `LICENCES` holding one licence of each kind

```python
def test_permissions_default_to_no():
    minimal = Licence(storage="local", terms_url="https://example.org", read_on=date(2026, 12, 24))
    assert not any((minimal.redistribute, minimal.publish_charts, minimal.allow_ml, minimal.allow_index, minimal.commercial, minimal.share_models, minimal.automated))
    assert minimal.retention == "unknown"

@pytest.mark.parametrize(("sources", "expected"), [
    ({"open:a"}, "open"), ({"open:a", "chart:a"}, "chart-only"), ({"open:a", "chart:a", "private:a"}, "local"),
    ({"open:a", "nobody:knows"}, "local"), (set(), "local")])
def test_the_strictest_source_wins_and_the_unknown_is_private(sources, expected):
    assert output_class(frozenset(sources), LICENCES) == expected

def test_derive_joins_the_sources():
    joined = derive(pd.merge, from_frame(OPEN), from_frame(PRIVATE), on="t")
    assert joined.sources == {"open:a", "private:a"}

@pytest.mark.parametrize("mix", [                          # each keeps the column `source` of the open frame
    lambda a, b: a.assign(b=b.b), lambda a, b: a.merge(b[["t", "b"]], on="t"), lambda a, b: a.assign(a=a.a * b.b)])
def test_private_values_inside_an_open_frame_stay_private(mix):
    assert derive(mix, from_frame(OPEN), from_frame(PRIVATE)).sources == {"open:a", "private:a"}

def test_a_plain_input_has_no_sources_and_poisons_the_result():
    assert output_class(derive(lambda a, b: a, from_frame(OPEN), OPEN).sources, LICENCES) == "local"

def test_a_frame_with_a_missing_source_is_private():
    assert from_frame(OPEN.drop(columns="source")).sources == frozenset()
    assert from_frame(OPEN.assign(source=["open:a", None])).sources == frozenset()
```

- [ ] **Step 2: Run.** Expected: FAIL, module missing
- [ ] **Step 3: Implement.** The empty set means "unknown", so `derive` returns the empty set when any input is not `Sourced` or has none. An option that is a frame, series or array raises `TypeError`: data must come as an input. The docstrings say what the functions cannot see: `from_frame` is for a frame as read from the store or a `Batch`, before any other operation; `derive` does not see data that the function captured by itself.
- [ ] **Step 4: Run** `make check`. Expected: PASS
- [ ] **Step 5: Commit** with `feat: add licences and values that keep their sources`

### Task 4: The store

**Files:**
- Create: `src/crypto_quant/storage.py`
- Test: `tests/test_storage.py`, `tests/test_storage_parallel.py`

**Interfaces:**
- Consumes: `TABLES`, `conform`, `Batch` (Task 1).
- Produces:

```python
class Store:
    def __init__(self, root: Path, extra: Iterable[Path] = ()) -> None: ...
    def append(self, table: str, frame: pd.DataFrame) -> tuple[Path, ...]: ...       # one file per venue and month; empty frame -> ()
    def append_batch(self, table: str, batch: Batch) -> tuple[Path, ...]: ...         # the frame, then its downloads, also when the frame is empty
    def read(self, table: str, *, venue: str | None = None, start: datetime | None = None, end: datetime | None = None,
             columns: Sequence[str] | None = None) -> pd.DataFrame: ...               # [start, end) on the time column
    def unreadable(self) -> tuple[Path, ...]: ...                                     # found by the reads of this object
    def size(self, table: str | None = None) -> int: ...                              # bytes, own root only
def open_store(settings: Settings) -> Store
```

- Path: `<root>/<table>/venue=<venue>/month=<YYYY-MM>/<retrieved_at as YYYYMMDDTHHMMSS>-<8 hex>.parquet`, zstd. The month is that of `time_column`; for `instruments` that column is `retrieved_at`. A table without `venue` uses `venue=none`.
- Duplicates of a key in a table that is not `versioned`: a final bar before an open one, then `pit = "seen"` before `"rule"`, then the latest `retrieved_at`; `first_seen_at` is the earliest of all of them. A `versioned` table is unique on its key plus `retrieved_at`: an exact copy in `extra_stores` is read once.

- [ ] **Step 1: Write the failing tests**

```python
def test_round_trip(store, bars):
    store.append("bars", bars); pd.testing.assert_frame_equal(store.read("bars"), conform("bars", bars))

def test_layout(store, bars):                                  # rows of 2026-01-31 and 2026-02-01
    assert [p.parent.name for p in store.append("bars", bars)] == ["month=2026-01", "month=2026-02"]

def test_stored_twice_is_read_once_with_the_first_date(store, bars):
    store.append("bars", seen(bars, T0)); store.append("bars", seen(bars, T1))
    assert len(store.read("bars")) == len(bars) and set(store.read("bars").first_seen_at) == {T0}

def test_recorded_row_wins_over_a_later_history_row(store, bars):
    store.append("bars", seen(bars, T0, pit="seen")); store.append("bars", seen(bars, T1, pit="rule"))
    assert set(store.read("bars").pit) == {"seen"}

def test_final_bar_wins(store, bars):
    store.append("bars", bars.assign(is_final=False, pit="seen")); store.append("bars", bars.assign(is_final=True, pit="rule"))
    assert store.read("bars").is_final.all()

def test_every_version_of_a_series_is_kept(store, series):
    store.append("series", seen(series, T0)); store.append("series", seen(series, T1)); assert len(store.read("series")) == 2 * len(series)

def test_range_is_half_open_and_needs_a_time_zone(store, bars):
    store.append("bars", bars); first = bars.period_start.min()
    assert len(store.read("bars", start=first, end=first)) == 0
    with pytest.raises(SchemaError): store.read("bars", start=datetime(2026, 1, 1))

def test_a_damaged_file_is_reported_and_the_rest_is_read(store, bars, caplog):
    good, = store.append("bars", one_month(bars)); bad = good.with_name("20260101T000000-deadbeef.parquet")
    bad.write_bytes(good.read_bytes()[:100])
    assert len(store.read("bars")) == len(one_month(bars)) and store.unreadable() == (bad,) and bad.name in caplog.text

def test_a_failed_write_leaves_nothing(store, bars, monkeypatch):
    monkeypatch.setattr(os, "replace", raise_oserror)
    with pytest.raises(StorageError): store.append("bars", bars)
    assert [p for p in store.root.rglob("*") if p.is_file()] == []     # no temporary file either

def test_extra_stores_are_read_and_never_written(tmp_path, bars):
    other = Store(tmp_path / "copy"); other.append("bars", bars); before = snapshot(tmp_path / "copy")
    store = Store(tmp_path / "own", [tmp_path / "copy"]); store.append("bars", bars)
    assert len(store.read("bars")) == len(bars) and snapshot(tmp_path / "copy") == before

def test_a_copy_of_a_versioned_table_adds_no_version(tmp_path, series):
    for name in ("own", "copy"): Store(tmp_path / name).append("series", seen(series, T0))
    assert len(Store(tmp_path / "own", [tmp_path / "copy"]).read("series")) == len(series)

def test_downloads_are_stored_with_the_batch(store, bars):
    store.append_batch("bars", Batch(empty_frame("bars"), (), (DOWNLOAD,)))
    assert store.read("downloads").sha256.tolist() == [DOWNLOAD.sha256]

def test_a_missing_extra_store_is_an_error(tmp_path):
    with pytest.raises(ConfigError, match="extra_stores"): Store(tmp_path, [tmp_path / "gone"])

@pytest.mark.parametrize("venue", ["../x", "a/b", "", "CON"])
def test_a_venue_is_never_a_path(store, bars, venue):
    with pytest.raises(SchemaError): store.append("bars", bars.assign(venue=venue))
```

`tests/test_storage_parallel.py`: four processes append 25 batches each while a fifth reads in a loop; no read raises, `unreadable()` stays empty, and at the end 100 batches are there.

- [ ] **Step 2: Run.** Expected: FAIL, module missing
- [ ] **Step 3: Implement.** Write to `.<name>.tmp` in the target folder, `fsync`, then `os.replace`. Read each file by itself, so that one bad file cannot stop the others; read only the months that the range touches, except for `instruments`.
- [ ] **Step 4: Run** `make check`. Expected: PASS
- [ ] **Step 5: Commit** with `feat: add the append-only store`

### Task 5: Coverage

**Files:**
- Create: `src/crypto_quant/coverage.py`
- Test: `tests/test_coverage.py`

**Interfaces:**
- Consumes: `Store`, `Gap` (Tasks 1, 4).
- Produces: `Interval = tuple[datetime, datetime]`; `subtract(whole: Interval, parts: Iterable[Interval]) -> tuple[Interval, ...]`; `class Coverage(store: Store)` with `mark(item, venue, scope, interval, *, rows, bytes, now)`, `mark_gaps(item, venue, scope, gaps: Iterable[Gap], *, now)`, which writes one row per distinct `(start, end)` with the first reason and a `detail` that lists every "reason: detail", `missing(item, venue, scope, interval) -> tuple[Interval, ...]`, `gaps(item=None) -> pd.DataFrame`, `last_end(item, venue, scope) -> datetime | None`.

- [ ] **Step 1: Write the failing tests**

```python
def test_subtract():
    assert subtract((0, 10), [(2, 4), (3, 5), (8, 12)]) == ((0, 2), (5, 8))
    assert subtract((0, 10), []) == ((0, 10),) and subtract((0, 10), [(-1, 11)]) == ()

def test_a_gap_that_was_filled_later_is_no_gap(coverage):
    coverage.mark_gaps("trades", "v", "AAA", [Gap(H0, H4, "error")], now=T0)
    coverage.mark("trades", "v", "AAA", (H0, H3), rows=5, bytes=9, now=T1)
    assert [(g.start, g.end, g.reason) for g in coverage.gaps().itertuples()] == [(H3, H4, "error")]

def test_missing_ignores_other_scopes(coverage):
    coverage.mark("trades", "v", "AAA", (H0, H2), rows=1, bytes=1, now=T0)
    assert coverage.missing("trades", "v", "AAA", (H0, H4)) == ((H2, H4),)
    assert coverage.missing("trades", "v", "BBB", (H0, H4)) == ((H0, H4),)

def test_a_gap_is_missing_and_does_not_move_the_last_end(coverage):
    coverage.mark_gaps("trades", "v", "AAA", [Gap(H0, H4, "error")], now=T0)
    assert coverage.missing("trades", "v", "AAA", (H0, H4)) == ((H0, H4),) and coverage.last_end("trades", "v", "AAA") is None

def test_two_gaps_of_one_interval_are_one_row_with_both_reasons(coverage):
    coverage.mark_gaps("trades", "v", "AAA", [Gap(H0, H1, "error", "x"), Gap(H0, H1, "geo", "y")], now=T0)
    row, = coverage.gaps().itertuples(); assert "error: x" in row.detail and "geo: y" in row.detail

def test_zero_rows_can_be_done(coverage):       # the venue answered: nothing was traded
    coverage.mark("trades", "v", "AAA", (H0, H1), rows=0, bytes=0, now=T0); assert coverage.missing("trades", "v", "AAA", (H0, H1)) == ()
```

- [ ] **Step 2: Run.** Expected: FAIL
- [ ] **Step 3: Implement**, `subtract` first, generic in its number type; everything else uses it
- [ ] **Step 4: Run** `make check`. Expected: PASS
- [ ] **Step 5: Commit** with `feat: record what was fetched and what is missing`

### Task 6: Protocols, registry and the synthetic world

**Files:**
- Create: `src/crypto_quant/providers/__init__.py`, `base.py`, `registry.py`, `synthetic.py`
- Modify: `src/crypto_quant/errors.py` (`ProviderDisabledError(ConfigError)`), `src/crypto_quant/config/loader.py`, `src/crypto_quant/cli/config_cmds.py` (the schema with the tables of plugins)
- Test: `tests/test_registry.py`, `tests/test_synthetic.py`

**Interfaces:**
- Consumes: `Settings`, `Env` (M0a), `Batch`, `Licence`, `InstrumentSpec`.
- Produces:
  - `providers/base.py`: the protocols of design 7.1, `runtime_checkable`, and `Probe(start, end, interval, spec, asset_id, series_id, open_interest_interval)`, a frozen dataclass with `interval: str`, `open_interest_interval: timedelta | None` and `spec`, `asset_id`, `series_id` that may be None: what the contract suite asks for. `QuoteSource` and `LiquidationStream` come with their first implementation.
  - `providers/registry.py`:

```python
@dataclass(frozen=True)
class ProviderEntry:
    factory: Callable[[Mapping[str, Any], Env], Source]     # its TOML table, the environment
    licences: Mapping[str, Licence]
    needs_terms: bool
    tables: tuple[str, ...]                                 # what it fills; `providers list` shows it without building anything
    keys: Mapping[str, Key]                                 # its table [providers.<name>]; empty = needs none
    probe: Callable[[Source], Probe]                        # what the contract suite asks for (Task 7)
    network: bool = True
def providers() -> Mapping[str, ProviderEntry]              # built in, plus entry points of the group "crypto_quant.providers"
def schema_for(data: Mapping[str, Any], schema: Schema = SCHEMA) -> Schema     # adds the tables of plugins that the file names
def all_licences() -> Mapping[str, Licence]                 # "provider:family" -> Licence
def build(name: str, settings: Settings, entries: Mapping[str, ProviderEntry] | None = None) -> Source
```

  - `providers/synthetic.py`: `World(seed: int, start: datetime = 2024-01-01, days: int = 90)` and `SyntheticProvider(world, clock)`, which implements `InstrumentSource`, `BarSource`, `FundingSource`, `OpenInterestSource`, `OptionChainSource`, `TradeSource`, `SeriesSource` and `StatusSource`, venue `synthetic`, source `synthetic:world`, every permission `True`.
- `schema_for` is called by `load_settings` and `doctor` through an import inside the function, and only when the file has a table `[providers.<name>]` that `SCHEMA` does not know, so plugin code is not imported at every start. `keys` must hold `enabled` (bool) and, with `needs_terms`, `accept_terms` (date), both protected; else `ConfigError`. A name that no plugin has stays an `unknown_table`. `doctor` has no profile value for a key of a plugin, so a missing one is left to the user. `docs/configuration.md` shows `SCHEMA` only.
- The registered entry `synthetic` uses seed 20260101 and a clock fixed at the end of day 80 of the world; its probe covers days 8 to 12. Rows that were not available at the clock are not served. A snapshot with a clock outside the world gives no row and a gap `empty`.
- The world: spot and perpetual of `AAA` and `BBB` against `USDX`; a quarterly future of `AAA`; perpetual `CCC`, which ends on day 60; spot `DDD`, ended on day 20 and listed again as another coin on day 35 (`#2`); `AAA` options with 3 expiries (days 60, 90 and 120) of 9 strikes, priced by Black-76 with a smile. `USDX` falls to 0.90 on day 45 and returns. The funding interval of `BBB` goes from 8 h to 4 h on day 30. Hours 5 to 8 of day 10 are an outage.

- [ ] **Step 1: Write the failing tests**

```python
@pytest.mark.parametrize(("table", "error"), [
    (None, "providers.priv"), ({"enabled": False, "accept_terms": "2026-12-01"}, "enabled"), ({"enabled": True, "accept_terms": ""}, "accept_terms")])
def test_nothing_is_built_before_the_user_allows_it(table, error, built):
    with pytest.raises(ProviderDisabledError, match=error): build("priv", settings_with(table), ENTRIES)
    assert built == []                                        # the factory was never called

def test_no_registration_without_a_licence():
    with pytest.raises(ConfigError, match="licence"): build("bare", settings_with(ON), {"bare": entry(licences={})})

def test_a_broken_plugin_does_not_hide_the_others(monkeypatch, caplog):
    plugins(monkeypatch, bad=raise_importerror, good=ENTRY)      # patches registry.entry_points
    assert "good" in providers() and "bad" not in providers() and "bad" in caplog.text

def test_a_plugin_cannot_replace_a_built_in_name(monkeypatch, caplog):
    before = providers()["synthetic"]; plugins(monkeypatch, synthetic=ENTRY)
    assert providers()["synthetic"] is before and "synthetic" in caplog.text

def test_a_plugin_brings_its_own_table(tmp_path, monkeypatch):      # a real file, through load_settings
    plugins(monkeypatch, good=entry(keys=GOOD_KEYS))
    source = write(tmp_path / "config.toml", profile_text() + "\n[providers.good]\nenabled = true\ndepth = 5\n")
    assert build("good", load_settings(source)).name == "good"
    with pytest.raises(ConfigInvalidError, match="providers.goood"): load_settings(write(source, source.read_text().replace(".good]", ".goood]")))

def test_the_tables_of_an_entry_are_those_of_its_source():          # every built-in entry that can be built without network
    assert entry_tables("synthetic") == tables_of(build("synthetic", SETTINGS))

def test_the_window_asked_for_never_changes_a_value(world):
    whole = provider.bars(AAA, "trade", "1h", D0, D0 + 30 * DAY).frame
    part = provider.bars(AAA, "trade", "1h", D0 + 7 * DAY, D0 + 8 * DAY).frame
    assert_frame_equal(part, between(whole, D0 + 7 * DAY, D0 + 8 * DAY))

def test_same_seed_same_world_other_seed_other_world():
    assert closes(World(1)).equals(closes(World(1))) and not closes(World(1)).equals(closes(World(2)))

def test_the_outage_is_a_gap_not_a_zero():
    batch = provider.bars(AAA, "trade", "1h", D0 + 10 * DAY, D0 + 11 * DAY)
    assert len(batch.frame) == 21 and [(g.start.hour, g.end.hour, g.reason) for g in batch.gaps] == [(5, 8, "empty")]
def test_put_call_parity_holds_in_the_chain():              # with prices in coin: C - P = 1 - K / F
    assert parity_error(provider.option_chain("AAA").frame).max() < 1e-12
def test_funding_interval_change_starts_a_specification():
    assert [r.interval_h for r in schedules("BBB")] == [8, 4]
```

- [ ] **Step 2: Run.** Expected: FAIL
- [ ] **Step 3: Implement.** The world draws each path once, over its whole length, from `SeedSequence(seed).spawn` with one child per asset in a fixed order; a request only cuts it. `build` checks table, `enabled`, `accept_terms`, licences, in that order. The synthetic provider needs no table in the TOML (`network = False`).
- [ ] **Step 4: Run** `make check`. Expected: PASS
- [ ] **Step 5: Commit** with `feat: add provider protocols, registry and a synthetic market`

### Task 7: Contract suites and their commands

**Files:**
- Create: `src/crypto_quant/testing/__init__.py`, `src/crypto_quant/testing/data.py`, `src/crypto_quant/cli/provider_cmds.py`
- Test: `tests/test_contracts.py`, `tests/test_cli_providers.py`

**Interfaces:**
- Consumes: everything above.
- Produces (no import of pytest anywhere in the package):

```python
class ContractFailure(CryptoQuantError, AssertionError): ...
@dataclass(frozen=True)
class Check:  name: str; run: Callable[[], None]
@dataclass(frozen=True)
class CheckResult:  name: str; passed: bool; detail: str
def data_checks(source: Source, probe: Probe, *, now: datetime) -> tuple[Check, ...]           # by the protocols that the source implements
def run_checks(checks: Iterable[Check]) -> tuple[CheckResult, ...]           # never raises
```

Checks, for each protocol of the source: `schema` (the frame passes `conform`), `order_of_times` (`period_end <= available_at` for bars and for every row with `pit = "rule"`; `available_at <= retrieved_at` only where `pit = "seen"`), `inside_window`, `split_equals_whole` (two halves give the same rows as the whole; `retrieved_at` and `first_seen_at` are left out of the comparison, and `available_at` where `pit = "seen"`, because they belong to the call; not for snapshots), `gap_is_reported` (each stretch without rows longer than one interval lies in a `Gap`; bars: `probe.interval`; funding: the larger `interval_h` of the two neighbouring rows, at an edge that of the nearest row; open interest: `probe.open_interest_interval`, skipped when None; no other table), `source_named` (every `source` has a licence), `licence_record` (a URL and a date not in the future), `empty_is_not_an_error` (a window before the listing gives no rows, a gap, and no exception), `naive_time_refused`.

- [ ] **Step 1: Write the failing tests**

```python
@pytest.mark.parametrize("check", data_checks(SYNTHETIC, PROBE, now=NOW), ids=lambda c: c.name)
def test_the_synthetic_provider_passes(check): check.run()

@pytest.mark.parametrize(("fault", "caught_by"), FAULTS)
def test_each_fault_is_caught_by_its_check(fault, caught_by):
    failed = {r.name for r in run_checks(data_checks(fault(SYNTHETIC), PROBE, now=NOW)) if not r.passed}
    assert caught_by in failed

@pytest.mark.parametrize("source", [TICKING, FUNDING_8H_TO_4H, FRESH_BLOCK_TRADE])
def test_correct_providers_that_look_odd_pass(source): ...          # a clock that moves at each call; BBB over day 30; a block trade 1 h old
def test_the_probed_chain_is_not_empty(): assert len(SYNTHETIC.option_chain("AAA").frame) == 2 * 9 * 2      # two expiries still alive

def test_the_package_does_not_need_pytest():
    code = "import sys; sys.modules['pytest'] = None; import crypto_quant.testing"
    assert subprocess.run([sys.executable, "-c", code]).returncode == 0

def test_cli(project):
    result = run("test", "providers", "synthetic", "--json")
    assert result.exit_code == 0 and all(r["passed"] for r in json.loads(result.output)["synthetic"])

def test_cli_list_shows_state_and_terms(project):
    row = json.loads(run("providers", "list", "--json").output)["synthetic"]      # a second, disabled entry is listed and never built
    assert row == {"tables": SYNTHETIC_TABLES, "enabled": True, "terms": "not needed", "network": False}
```

`FAULTS` has one wrapper of the synthetic provider per check: a stamp without a zone in the frame, `available_at` before `period_end`, one row outside the window, a page boundary row lost when the window is split, a silent hole, an unknown source, a licence dated 2999, an exception before the listing, a naive argument accepted.

- [ ] **Step 2: Run.** Expected: FAIL
- [ ] **Step 3: Implement.** `providers test` and `test providers` are the same function. Without a name it runs every enabled provider and prints which ones it left out and why. Exit codes: 0 all passed, 1 a check failed, 2 unknown name, 3 a named provider that is not allowed yet.
- [ ] **Step 4: Run** `make check`. Expected: PASS
- [ ] **Step 5: Commit** with `feat: add contract suites for data providers`

## Coverage of the spec

| Design | Task |
|---|---|
| 6.1 stamps and names | 1 |
| 6.2 instruments, `specs.at`, `AmbiguousSpecError` | 2 |
| 6.3 tables, layout, atomic writes, versions, units of the columns | 1, 4 |
| 7.1 protocols, `Batch`, `Licence`, no provider without a licence | 1, 3, 6 |
| 5.2 registries, entry points | 6 |
| 7.3 `extra_stores` | 4 |
| 14 contract suites (data), shipped without pytest | 7 |
| 15.1 class follows the rows | 3 |
| 17, M0: "contract suites run on the synthetic provider" | 7 |

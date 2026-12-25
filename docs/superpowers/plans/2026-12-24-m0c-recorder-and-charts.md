# M0c: First Providers, Recorder and Charts Implementation Plan

> The design was approved on 2026-12-24. A change of the design changes this plan first.
>
> **Changed on 2026-12-25** by the author's answers (design 7.3, 13.1): the limits of the HTTP client and the times of the recorder are keys of the TOML file, and the recorder also takes the options that settle in USDC (`[recorder] option_settlements`), so `parse_option` accepts `BTC_USDC-5JAN27-100000-C`. Parts (b) and (c) of `2026-12-25-parameters.md` say what changes in each task; where they differ from the text below, they win.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `crypto-quant record`, called by a timer, keeps the market data that cannot be downloaded later, and says what it missed.

**Architecture:** One small HTTP client turns every failure into a reason. The Binance and Deribit connectors turn answers into the tables of M0b and know nothing about storage. The recorder decides from the `coverage` table which slots are due, so it has no state file and survives restarts. `schedule` prints the timer and installs nothing.

**Tech Stack:** Python 3.13, requests, pandas, typer, plotly (extra `viz`), pytest.

**Spec:** [`docs/superpowers/specs/2026-12-24-crypto-quant-design.md`](../specs/2026-12-24-crypto-quant-design.md), sections 6.3, 7.1 to 7.3, 13.1, 13.4, 15.1, 15.2 and 17 (row M0). Measured facts: [`docs/research/2026-12-24-market-data.md`](../../research/2026-12-24-market-data.md), sections 2.2 to 2.8 and the addendum.

**Before:** [M0a](2026-12-24-m0a-skeleton-and-configuration.md) and [M0b](2026-12-24-m0b-time-storage-and-contracts.md) complete. **After:** the pull request of M0.

## Global Constraints

All constraints of M0a and M0b hold. In addition:

- "No real exchange payload is committed." Fixtures copy the shape with invented names and numbers; no value from a real answer enters a test, a document or a commit.
- "`Terms` means that the source stays off until the user writes the date": no request goes to Deribit before that, not even by `doctor`.
- "HTTP 451 means `geo`"; "429 and 418 wait"; "an empty 200 is a gap"; "403 means `geo` too".
- "`schedule` prints the timer, cron or Task Scheduler definition and installs nothing."
- Volatility is a fraction in the store. A zero or missing bid, ask or volatility is NaN.
- Deribit limits: `get_instruments` 1 per second, others 20 per second. They are facts of the connector; the pace is `[http] requests_per_second`, 5 as shipped.
- The `User-Agent` is `crypto-quant/<version>` and carries nothing about the user.
- Tests use no network. Tests that do carry the marker `live` and never run in CI.

## Review Focus

1. The timer did not run for a day (server off): the snapshots of those hours are listed as gaps, the trades are fetched again as far as the venue keeps them (Task 5).
2. Deribit answers with half of what it should, or with an error inside an HTTP 200: a gap, never a short snapshot marked as done (Tasks 1 and 3).
3. The disk fills up: the recorder stops before that, says so and exits with code 1 (Task 5).
4. The heartbeat address is a secret: a failed ping shows it nowhere (Task 5).
5. A path with a space or a `%` in the printed timer: the service still starts (Task 6).

## Decisions that the design leaves open

- **`margin_tiers` is not a valid item yet**: it needs a signed request, so it comes with the exchange accounts (M5a).
- **One snapshot has one time**: `period_end` is when the answer arrived. The rows of one Deribit answer carry several creation times, a few seconds apart, and the table has no column for them.
- **No greeks and no `bid_iv` or `ask_iv`** in the recorded chain, because the one-call answer has none: NaN, `greeks_source = "none"`. They can be computed later from what is stored (M6).
- **A gap is a missing answer or a missing part of it.** Something odd about one symbol (an unknown type or name, a perpetual without a funding row) is a warning in the log that names it, and the item is still done. Otherwise one odd symbol would keep a daily item due at every hour and silence the heartbeat for ever.
- **Option trades are sealed after 8 hours**: `coverage` marks them as done only up to 8 hours before the read, under the item name `option_trades`, for the recorder and for `data fetch`. The next read starts at the last sealed moment, so late block trades enter by themselves.
- **The recorder reads back at most 7 days**; what is older is a gap `missed`, which `data fetch` fills after its estimate. Without a last read it takes the last 24 hours, which `www` still serves.
- **A perpetual without a funding interval** that has not ended is left out and reported, without a gap, so that its stored version stays. No interval is assumed.
- **Spot pairs that are not trading when first seen** are left out; the archive of M1 brings the dead ones with their dates.
- `config_version` stays 1: M0 is one release.

## File Structure

| File | Responsibility |
|---|---|
| `src/crypto_quant/providers/_http.py` | requests, retries, pace, reasons |
| `src/crypto_quant/providers/binance.py` | instruments, venue status |
| `src/crypto_quant/providers/deribit.py` | option chain, option trades |
| `src/crypto_quant/recorder.py` | items, slots, one pass |
| `src/crypto_quant/fetch.py` | long downloads with estimate and resume |
| `src/crypto_quant/timers.py` | text of the systemd, cron and Windows timers |
| `src/crypto_quant/charts.py` | template, `show`, `show_table`, PNG |
| `src/crypto_quant/cli/data_cmds.py` | `record`, `schedule`, `data fetch`, `status`, `gaps`, `licences` |

---

### Task 1: HTTP client

**Files:**
- Create: `src/crypto_quant/providers/_http.py`
- Modify: `tests/conftest.py`
- Test: `tests/test_http.py`

**Interfaces:**
- Produces:

```python
@dataclass(frozen=True)
class Fetched:
    payload: Any | None                       # None exactly when reason is set
    reason: GapReason | None
    detail: str
    received_at: datetime
    download: Download | None                 # rows = 0; the provider sets it
    status: int | None                        # HTTP status; None when no answer came
    error_body: Any | None                    # the JSON of a 4xx answer
    unknown_host: bool
class Http:
    def __init__(self, clock: Clock, *, per_second: float = 5.0, session: requests.Session | None = None,
                 sleep: Callable[[float], None] = time.sleep, terms_version: str = "") -> None: ...
    def get_json(self, url: str, params: Mapping[str, str | int] | None = None) -> Fetched: ...      # never raises
```

- [ ] **Step 1: Write the failing tests**, with a scripted session. In `tests/conftest.py` an autouse fixture patches `requests.adapters.HTTPAdapter.send` to raise `AssertionError`, unless the test has the marker `live`: a connection error would be swallowed as a reason, and a test that uses the network would pass slowly and unseen.

```python
@pytest.mark.parametrize(("status", "reason", "calls"), [(451, "geo", 1), (403, "geo", 1), (404, "error", 1), (400, "error", 1), (500, "error", 4)])
def test_status_gives_a_reason(status, reason, calls): ...           # Fetched.reason, len(session.calls), payload is None

def test_429_waits_as_told_then_goes_on():
    http, slept = scripted([(429, {"Retry-After": "7"}), (200, OK)])
    assert http.get_json(URL).payload == OK_JSON and 7 in slept

def test_429_without_an_end_becomes_a_gap():
    http, slept = scripted([(429, {})] * 9)
    assert http.get_json(URL).reason == "rate_limit" and len(http.session.calls) == 5 and max(slept) <= 120

@pytest.mark.parametrize("fault", [requests.ConnectionError, requests.Timeout, "body is not JSON"])
def test_faults_do_not_raise(fault): assert scripted([fault] * 4)[0].get_json(URL).reason == "error"

def test_an_absurd_wait_is_a_gap_at_once():                          # Retry-After of 30 days
    http, slept = scripted([(429, {"Retry-After": "2590125"})]); assert http.get_json(URL).reason == "rate_limit" and slept == []

def test_a_400_keeps_the_error_of_the_venue(): ...                   # reason "error", status 400, error_body["error"]["code"]

def test_pace(): ...            # 3 calls at 5 per second, the shipped `[http] requests_per_second`, with a fake clock: the sleeps sum to at least 0.4 s
def test_user_agent_says_nothing_about_the_user():
    assert sent_headers()["User-Agent"] == f"crypto-quant/{crypto_quant.__version__}"
def test_the_download_is_recorded():                                 # bytes and sha256 of the body as received
    assert (download.bytes, download.sha256) == (len(BODY), hashlib.sha256(BODY).hexdigest())
```

- [ ] **Step 2: Run** `uv run pytest tests/test_http.py --no-cov`. Expected: FAIL, module missing
- [ ] **Step 3: Implement**; `uv add requests`. Time limits 5 s to connect and 60 s to read. Server errors and connection faults: 3 more tries after 1, 2 and 4 s. A 429 or 418 waits `Retry-After`, or 10 s without one, at most 5 calls; a wait above 120 s is a gap at once. No redirect to another host.
- [ ] **Step 4: Run** `make check`. Expected: PASS
- [ ] **Step 5: Commit** with `feat: add the HTTP client of the providers`

### Task 2: Binance, instruments and status

**Files:**
- Create: `src/crypto_quant/providers/binance.py`, `tests/payloads.py` (builders of invented answers)
- Modify: `src/crypto_quant/providers/registry.py`, `src/crypto_quant/config/schema.py` (`[providers.binance]`: `enabled`), `src/crypto_quant/profiles/paper-free.toml`, `docs/configuration.md` (`make docs`)
- Test: `tests/test_binance.py`, `tests/test_binance_live.py` (marker `live`)

**Interfaces:**
- Consumes: `Http`, `InstrumentSpec`, `to_rows`, `load_asset_map`, `ProviderEntry`.
- Produces: `class BinanceProvider(http: Http)` with `instruments() -> Batch` and `status() -> Batch`; licences `rest` (local, no redistribution, no charts, no ML, no index, automated) and `archive` (as 15.1 and note 2.8 say; used from M1), each with its URL and the date of reading.
- Endpoints: `https://api.binance.com/api/v3/exchangeInfo`, `https://fapi.binance.com/fapi/v1/exchangeInfo`, `https://fapi.binance.com/fapi/v1/fundingInfo`, `https://api.binance.com/sapi/v1/system/status`.

- [ ] **Step 1: Write the failing tests** for these rules, one test each, on payloads built by `tests/payloads.py`

| Input | Result |
|---|---|
| spot pair, `TRADING`, `tickSize "0.01000000"` | `binance:spot:AAAUSDT`, `Tick(Decimal("0.01"))`, `calendar = "24/7"`, basis `first_seen` |
| `PERPETUAL`, `onboardDate` | kind `perp`, `valid_from = onboardDate`, basis `venue`, `expiry` None although `deliveryDate` is set |
| `TRADIFI_PERPETUAL` (274 of 983 symbols on 2026-12-24) | kind `perp`, like `PERPETUAL` |
| `CURRENT_QUARTER`, `NEXT_QUARTER` | kind `future`, `expiry = deliveryDate` |
| perpetual in `SETTLING` | `valid_to = deliveryDate` |
| `PENDING_TRADING`; spot in `BREAK` never seen | left out without a word, before any other rule |
| `underlyingType` `COIN`; `EQUITY`, `HK_EQUITY`, `KR_EQUITY`, `TW_EQUITY`, `CN_EQUITY`, `COMMODITY`, `FX`; `INDEX`; `PREMARKET` | crypto, stable or wrapped by the asset map; `tradfi`; `index`; `premarket` |
| an `underlyingType` or `contractType` nobody knows | that symbol left out, a warning that names it, no gap, the others kept |
| `fundingInfo` row with 4 hours, cap and floor | `FundingSchedule(4, cap, floor, None, "mark")` |
| perpetual absent from a good `fundingInfo` | `deliveryDate` ahead: left out, a warning with the symbol, no gap; passed: kept, `funding_schedule` None |
| `fundingInfo` failed | perpetuals left out, one gap; spot kept: a missing schedule must not look like a change |
| `NOTIONAL` (spot) and `MIN_NOTIONAL` (futures) filters | `min_notional` from `minNotional` and from `notional` |
| status 0; 1 | `venue_status` row `normal`; `maintenance` |

The snapshot of the next day with other text for the same numbers gives `changes(...)` of zero rows. `maintenance_tiers` is empty and `fee_schedule` comes from `instruments.toml`. `data_checks` of M0b passes on the scripted provider. The factory passes `terms_version` to `Http`: `accept_terms` where the provider needs terms, else the `read_on` of the licence. The live test asserts types, counts above zero and no warning of an unknown type, and skips on `geo`.

- [ ] **Step 2: Run.** Expected: FAIL
- [ ] **Step 3: Implement**
- [ ] **Step 4: Run** `make check`, then once `uv run pytest tests/test_binance_live.py -m live --no-cov`. Expected: PASS
- [ ] **Step 5: Commit** with `feat: add Binance instruments and status`

### Task 3: Deribit, option chain and trades

**Files:**
- Create: `src/crypto_quant/providers/deribit.py`
- Modify: `registry.py`, `schema.py` (`[providers.deribit]`: `enabled`, `accept_terms`, both protected), `paper-free.toml` (off, `""`), `tests/payloads.py`, `docs/configuration.md`
- Test: `tests/test_deribit.py`, `tests/test_deribit_live.py`

**Interfaces:**
- Produces: `class DeribitProvider(http: Http, history: Http)` with `option_chain(asset_id) -> Batch` and `trades(scope: str, start, end) -> Batch` (scope `"BTC"` or `"ETH"`: all options of that coin); `parse_option(name: str) -> tuple[str, datetime, Decimal, Literal["C", "P"]]`; licence `rest`: everything False except `automated`, retention `unknown`, URL and date of the terms read.
- Chain: `public/get_book_summary_by_currency` with `kind=option`, and `public/get_index_price` (`btc_usd`, `eth_usd`). Trades: `public/get_last_trades_by_currency_and_time`, `kind=option`, `count=1000`, `sorting=asc`, on `www.deribit.com`, or on `history.deribit.com` for a window that starts more than 24 hours ago.

- [ ] **Step 1: Write the failing tests**

```python
def test_option_name():
    assert parse_option("BTC-5JAN27-100000-C") == ("BTC", datetime(2027, 1, 5, 8, tzinfo=UTC), Decimal(100000), "C")
    for bad in ("BTC-PERPETUAL", "BTC-5JAN27-1-X"):
        with pytest.raises(SchemaError): parse_option(bad)

def test_chain_units_and_times():
    row = chain([summary(mark_iv=58.0, open_interest=12.0)], index=50_000.0, received=T).frame.iloc[0]
    assert (row.mark_iv, row.price_unit, row.oi_base, row.index_price) == (pytest.approx(0.58), "BTC", 12.0, 50_000.0)
    assert (row.period_end, row.available_at, row.oi_period_end, row.pit) == (T, T, T - 8 * HOUR, "seen")
    assert row[["bid_iv", "ask_iv", "delta", "gamma", "vega", "theta"]].isna().all() and row.greeks_source == "none"

@pytest.mark.parametrize("empty", [None, 0.0])
def test_a_zero_or_missing_quote_is_missing(empty):
    row = chain([summary(bid_price=empty, ask_price=empty, mark_iv=empty)]).frame.iloc[0]; assert row[["bid", "ask", "mark_iv"]].isna().all()

def test_without_the_index_the_chain_is_kept():       # index_price NaN, one gap that names it
def test_an_error_inside_a_200_is_a_gap():            # {"error": {...}} -> reason "error", no row, detail holds the code and no more
def test_an_empty_chain_is_a_gap():                   # reason "empty"
def test_an_unknown_name_is_left_out_with_a_warning():  # in the chain and in the trades; no gap, the other rows stay
def test_the_trades_request(): ...                    # the full set of parameters, kind=option among them

def test_paging_neither_loses_nor_repeats():          # 2,500 trades, 10 of them in the millisecond where page 1 ends
    assert batch.frame.venue_trade_id.tolist() == [t["trade_id"] for t in TRADES]
def test_a_page_that_does_not_advance_ends_with_a_gap():     # 1,000 trades in one millisecond: gap "error" from there to the end
def test_a_failure_on_page_3_keeps_two_pages_and_reports_the_rest():
    assert batch.gaps == (Gap(LAST_STAMP, END, "error", ANY),)

def test_trade_columns():
    row = trades([trade(direction="sell", iv=60.0, amount=0.5, block_trade_id="b", liquidation="M")]).frame.iloc[0]
    assert (row.side, row.iv, row.qty_base, row.raw_unit, row.is_block, row.is_liquidation, row.pit) == ("sell", 0.6, 0.5, "BTC", True, True, "rule")
    assert row.available_at == row.period_end + 8 * HOUR                # a block trade, however early it was read; without block_trade_id: period_end

@pytest.mark.parametrize(("age", "host"), [(23 * HOUR, "www.deribit.com"), (25 * HOUR, "history.deribit.com")])
def test_host(age, host): ...                         # every request of the window goes to that host
@pytest.mark.parametrize("answer", [404, 410, "unknown host", "method_switched_off_by_admin"])
def test_a_switched_off_history_is_retired(answer):   # one gap "retired" for the old part; the last 24 h still come from www
def test_no_network_at_all_is_not_a_retired_host():   # unknown host for both: gap "error"
def test_a_window_before_the_history_is_empty():      # HTTP 200, no trade: gap "empty" for the whole window

def test_nothing_is_requested_before_the_terms_are_accepted(network):
    for table in ({"enabled": True, "accept_terms": ""}, {"enabled": False, "accept_terms": "2026-12-01"}):
        with pytest.raises(ProviderDisabledError): build("deribit", settings_with(table))
    assert network.calls == []
```

The comment beside a test without a body is its assertion.

- [ ] **Step 2: Run.** Expected: FAIL
- [ ] **Step 3: Implement.** `data_checks` of M0b passes on the scripted provider, a block trade one hour old included. An unknown host means `retired` only when `www` answered in the same call. The next page starts at the last stamp of the page before; rows are dropped by `trade_id`. A warning is logged when `usOut` of the answer differs from our clock by more than 60 s. Quantities: `qty_base = amount`, `raw_qty = contracts`, both in coins, because the contract size is 1.
- [ ] **Step 4: Run** `make check`. The live test runs only with a configuration in which the user accepted the terms. Expected: PASS
- [ ] **Step 5: Commit** with `feat: add the Deribit option chain and trades`

### Task 4: Long downloads

**Files:**
- Create: `src/crypto_quant/fetch.py`, `src/crypto_quant/cli/data_cmds.py`
- Modify: `schema.py` (`[recorder]`: `option_assets`, `min_free_gb`), `paper-free.toml`, `docs/configuration.md`
- Test: `tests/test_fetch.py`, `tests/test_cli_data.py`

**Interfaces:**
- Consumes: `build`, `Store`, `Coverage`, `DeribitProvider.trades`.
- Produces:

```python
@dataclass(frozen=True)
class Estimate:  bytes_expected: int; bytes_free_after: int; allowed: bool
@dataclass(frozen=True)
class FetchReport:  rows: int; bytes: int; gaps: tuple[Gap, ...]; days_done: int; days_left: int
def estimate(first_bytes: int, first: timedelta, whole: timedelta, free: int, min_free: int) -> Estimate
def fetch_trades(source: TradeSource, store: Store, *, scopes: Sequence[str], start: datetime, end: datetime, now: datetime,
                 min_free_gb: float, confirm: Callable[[Estimate], bool], free_bytes: Callable[[], int]) -> FetchReport
```

- [ ] **Step 1: Write the failing tests**

```python
def test_estimate():
    assert estimate(7, WEEK, 10 * WEEK, free=100, min_free=30) == Estimate(70, 37, True)     # the first week is already on the disk
    assert not estimate(7, WEEK, 11 * WEEK, free=100, min_free=31).allowed

def test_it_stops_after_a_week_when_it_would_not_fit():      # coverage: 7 days done; nothing more was asked of the source
def test_each_day_is_stored_before_the_next_is_asked():      # the source raises on day 3: days 1 and 2 are in the store and in coverage
def test_resume_asks_only_for_what_is_missing():             # days 1, 2 and 4 done: requests for day 3 and from day 5 on
def test_an_empty_day_inside_the_period_is_a_gap_and_the_run_goes_on():
def test_free_space_is_checked_before_every_day():           # it falls below the minimum on day 9: gap "disk", the run ends
def test_two_coins_have_one_estimate():                      # the first week of both, then one question over the sum
def test_the_last_eight_hours_are_never_marked_as_done():    # so --resume asks for them again
def test_downloads_are_stored_also_for_a_day_with_a_gap():
```

`data fetch` loads every coin of `option_assets`, stores each batch with `Store.append_batch` and marks it in `coverage` as `option_trades`.

CLI: `data fetch --source deribit --table trades --start 2025-01-01` exits 0, 4 with gaps, 5 when the estimate refuses; a second start without `--resume` exits 2 and names the option; an unknown table or a source that does not serve it exits 2; terms not accepted exits 3. `--dry-run` prints the days that are missing and asks for nothing. `data status` shows rows, first and last day, bytes and unreadable files per table; `data gaps` and `data licences` show their tables; all take `--json`.

- [ ] **Step 2: Run.** Expected: FAIL
- [ ] **Step 3: Implement**, one UTC day per request window, oldest first
- [ ] **Step 4: Run** `make check`. Expected: PASS
- [ ] **Step 5: Commit** with `feat: add data fetch, status, gaps and licences`

### Task 5: The recorder

**Files:**
- Create: `src/crypto_quant/recorder.py`
- Modify: `schema.py` (`[recorder]`: `items`, `heartbeat_url_env`, and one rule), `paper-free.toml` (`items = []`), `config/doctor.py` (disk check reads `min_free_gb`), `cli/data_cmds.py`, `docs/configuration.md`
- Test: `tests/test_recorder.py`, `tests/test_cli_record.py`

**Interfaces:**
- Produces:

```python
@dataclass(frozen=True)
class Item:  name: str; every: timedelta; provider: str; kind: Literal["snapshot", "window"]; settle: timedelta = timedelta(0)     # newer than this is read again
ITEMS: Mapping[str, Item]
# option_chain   1 h   deribit  snapshot
# option_trades  12 h  deribit  window, settle 8 h
MAX_BACK = timedelta(days=7)
def window(last_end: datetime | None, now: datetime) -> Interval         # last_end: end of what coverage calls done
# instruments    24 h  binance  snapshot
# status         1 h   binance  snapshot
def slot(now: datetime, every: timedelta) -> datetime                    # start of the current slot, from 00:00 UTC
@dataclass(frozen=True)
class ItemResult:  item: str; scope: str; state: Literal["done", "not_due", "failed"]; rows: int; bytes: int; missed: tuple[Gap, ...]; detail: str
def record_once(settings: Settings, *, clock: Clock, build: Callable[[str], Source], free_bytes: Callable[[], int]) -> tuple[ItemResult, ...]
def ping(env: Env, name: str, http_get: Callable[..., Any]) -> bool       # False and a log line on failure
```

- [ ] **Step 1: Write the failing tests**

```python
def test_slot():
    assert slot(at("2026-01-05 13:47"), HOUR) == at("2026-01-05 13:00") and slot(at("2026-01-05 13:47"), 12 * HOUR) == at("2026-01-05 12:00")

def test_two_calls_in_one_slot_ask_once(): ...                 # states "done", then "not_due"; one request
def test_first_run_has_no_past():  assert run_at("10:05")[0].missed == ()
def test_missed_hours_are_gaps():                              # done at 10:05, next run at 14:02
    assert intervals(run_at("14:02")[0].missed) == [("11:00", "12:00"), ("12:00", "13:00"), ("13:00", "14:00")]
def test_missed_hours_are_reported_once(): ...                 # the run at 15:02 reports none
def test_a_failed_item_is_tried_again_in_the_same_slot(): ...  # 10:05 fails, 10:35 works: no gap is left
def test_one_failing_item_does_not_stop_the_others(): ...      # chain raises, status and instruments are stored
def test_trades_go_back_eight_hours_before_the_last_read():    # read at 12:05: done up to 04:05
    assert asked_window(first_read="12:05", now="+1d 00:05") == ("04:05", "+1d 00:05")
def test_first_trades(): assert window(None, NOW) == (NOW - 24 * HOUR, NOW)
def test_trades_after_a_long_stop(): ...                       # 5 days off: all of it is asked for; what the source reports as gap stays a gap
def test_trades_after_a_very_long_stop(): ...                  # 30 days: the last 7 are asked for, the rest is one gap "missed"
def test_a_fetch_closes_a_gap_of_the_recorder(): ...           # the same item name in coverage
def test_a_late_block_trade_enters_the_store_once(): ...       # in the second read, not in the first; one row, first_seen_at of the second
def test_only_changed_instruments_are_stored(): ...            # day 2 with one new tick size: one new row
def test_a_partial_snapshot_is_not_done():                     # rows and a gap: the rows are stored, state "failed"
def test_one_odd_symbol_is_done():                            # an unknown type: state "done", exit code 0, a ping
def test_downloads_are_stored(): ...                           # also when only changed instruments are kept, and with a gap
def test_no_room_no_request(): ...                             # free below min_free_gb: gap "disk" for each due item, no request, exit code 1

def test_ping_never_shows_the_address(caplog):
    env = env_with(HB="https://hc.example/secret-id")
    assert ping(env, "HB", raise_connection_error_with_url) is False and "secret-id" not in caplog.text
def test_no_ping_after_a_failure(): ...                        # one item failed: http_get was not called

def test_items_need_their_provider():                          # rule of the schema: the table is there and enabled
    assert codes('items = ["option_chain"]', deribit_enabled=False) == [("bad_value", "recorder.items")]
def test_missing_terms_stop_only_their_item(): ...             # a Binance and a Deribit item, no date: gap "terms" for one, the other done, exit code 4
```

Exit codes of `record`: 0 every due item done; 4 some done and some failed, or new missed slots; 1 nothing done, or no room; 3 configuration. An empty `items` prints how to choose them and exits 0. A ping that fails does not change the code. The comment beside a test without a body is its assertion.

- [ ] **Step 2: Run.** Expected: FAIL
- [ ] **Step 3: Implement.** For a snapshot the coverage interval is the slot. For a window, what was read without its gaps and only up to `now - settle` is done; the item is due when the last end lies before `slot - settle`. `min_free_gb` compares with the disk of `[paths] store`. The log line per item gives rows, bytes and seconds.
- [ ] **Step 4: Run** `make check`. Expected: PASS
- [ ] **Step 5: Commit** with `feat: add the recorder`

### Task 6: Timers, `init` and `doctor`

**Files:**
- Create: `src/crypto_quant/timers.py`
- Modify: `config/wizard.py`, `config/doctor.py`, `cli/data_cmds.py`, `cli/config_cmds.py`
- Test: `tests/test_timers.py`, `tests/test_config_wizard.py`, `tests/test_config_doctor_machine.py`

**Interfaces:**
- Produces: `render(kind: Literal["systemd", "cron", "windows"], *, executable: Path, config: Path) -> str`; `schedule [--kind ...]`, whose default is the system it runs on; `Answers.record: tuple[str, ...]`; the check `check_sources`.

- [ ] **Step 1: Write the failing tests**
  - The command is the absolute path of `crypto-quant`, then `--config` with the absolute path of the file, then `record`; it runs at minute 2 of every hour.
  - systemd: a service with `Type=oneshot`, `SuccessExitStatus=4`, `NoNewPrivileges=true`; a timer with `OnCalendar=*-*-* *:02:00 UTC` and `Persistent=true`. For `/srv/my data/50%/config.toml` the unit holds `"/srv/my data/50%%/config.toml"`, and `shlex.split` of the command after undoing `%%` gives the path back.
  - cron: the same path has its `%` escaped as `\%`. Windows: a `schtasks /Create` line, a path with a space inside `\"`, headed by "paste this into the Command Prompt (cmd.exe), not PowerShell"; `%` needs no escape there. On Windows one test feeds the line to `cmd` through standard input, with a program that prints its arguments in place of `schtasks`, for a path with a space and a `%`.
  - Nothing is installed: a patched `subprocess.run` was never called. The text ends with the steps that the user types.
  - No value of `.env` appears in any output.
  - `init`: the question on recording names what cannot be fetched later; choosing an item of Deribit writes `enabled = true` and leaves `accept_terms = ""`, prints the address of the terms and says that `doctor` stays red until the user types the date. The file is valid all the same (one test of `build_config` with a Deribit item): empty terms are a `problem` of the machine checks, not an issue of the schema, so the Binance items go on.
  - `check_sources`: one light request to each enabled source that is allowed (`/api/v3/ping`, `public/get_time`); no answer or `geo` is a `warn`, not a `problem`; Deribit without the date gets no request. The request goes through a factory at module level that tests replace.
- [ ] **Step 2: Run.** Expected: FAIL
- [ ] **Step 3: Implement.** On Linux with systemd present, `systemd-analyze verify` checks the rendered unit in one test, which skips elsewhere.
- [ ] **Step 4: Run** `make check`. Expected: PASS
- [ ] **Step 5: Commit** with `feat: print timers, and let init and doctor know the recorder`

### Task 7: Chart template and licence-aware output

**Files:**
- Create: `src/crypto_quant/charts.py`, `tests/notebook_scan.py`
- Modify: `pyproject.toml`, `uv.lock` (`uv add --dev ipython`)
- Test: `tests/test_charts.py`, `tests/test_notebook_scan.py`

**Interfaces:**
- Consumes: `Sourced`, `output_class`, `all_licences` (M0b).
- Produces: `template(mode: Literal["light", "dark"]) -> go.layout.Template`; `line(data: Sourced[pd.DataFrame], *, x: str, y: Sequence[str], title: str, band: tuple[str, str] | None = None) -> Sourced[go.Figure]`; `show(figure: Sourced[go.Figure]) -> None`; `show_table(table: Sourced[pd.DataFrame], *, aggregate: bool) -> None`; `to_png(figure: go.Figure, *, width: int = 1100) -> bytes`; `scan(notebook: Path) -> tuple[str, ...]` in the tests.

- [ ] **Step 1: Load the `dataviz` skill** and choose the palette with its validator, for light and for dark. Read `scripts/export_doc_figures.py` of the sister project; only its browser step is reused.
- [ ] **Step 2: Write the failing tests**
  - `show` of an open figure emits the plotly mime type; of a chart-only figure only `image/png`, with no plotly type; of a local or bare figure only a text that says that the data may not be published and how to see it (`figure.value.show()`).
  - Every output carries the metadata `{"crypto_quant": {"sources": [...], "class": ...}}`, sources sorted.
  - The footer names the sources and the first and last date. A figure with a source `synthetic:` has "synthetic data" in its title.
  - `show_table` of chart-only data with `aggregate=False` raises; with `aggregate=True` it emits HTML; of local data it emits the same text as `show`.
  - No browser found: `DependencyError` that names Chrome and Edge, never a fall back to plotly data. With a browser: the bytes start with the PNG signature (skipped where there is none).
  - Contrast of each palette colour against its background is at least 3.
  - `scan` finds: an output without a stamp, a `print` of numbers, a local source, plotly data of a chart-only source, a stamp whose class is weaker than its sources. It passes a notebook made with `show` on the synthetic world.
- [ ] **Step 3: Run.** Expected: FAIL
- [ ] **Step 4: Implement**, plotly imported inside the functions, a missing plotly names the extra `viz`. `IPython.display` is imported inside `show` and `show_table`; without it a `DependencyError` says that they need a notebook, whose kernel brings it
- [ ] **Step 5: Look at one chart in light and one in dark** as PNG, and correct what reads badly
- [ ] **Step 6: Run** `make check`. Expected: PASS
- [ ] **Step 7: Commit** with `feat: add the chart template and licence-aware output`

### Task 8: Documents, remote GPU run and the pull request

**Files:**
- Create: `docs/recorder.md`
- Modify: `README.md`, `CHANGELOG.md`, `docs/architecture.md`, `docs/roadmap.md`, `llms.txt`, `llms-full.txt`, `AGENTS.md`, `tests/test_docs.py`

- [ ] **Step 1: Extend `tests/test_docs.py`**: every item of `ITEMS` and every exit code of `record` appears in `docs/recorder.md`; its `crypto-quant` commands exist.
- [ ] **Step 2: Write `docs/recorder.md`**: what is lost without it; the terms the user has to read first; `init`, `doctor`, `record`, `schedule`; how to install the timer; `data gaps`; the `scp` recipe and `extra_stores`; the disk use per day. Until the server has run for a day, the table says "estimated from one snapshot" with the numbers of the research addendum.
- [ ] **Step 3: One recording on this machine** in a temporary folder, with Binance only: `record` twice in a row. Expected: exit code 0 twice, the second says "not due". Deribit needs a configuration in which the author typed the date; without it this step leaves Deribit out and the report says so.
- [ ] **Step 4: First run on the GPU server**: `uv run python tools/gpu_remote.py`, by the rules of the `run-autonomous` skill for the shared server. Expected: the parity tests of `backend` pass there, passed and not skipped.
- [ ] **Step 5: Run** `make check` and `make dist-check` on Windows, and CI on both systems. Expected: PASS
- [ ] **Step 6: Commit** with `docs: describe the recorder`, scan the outgoing commits for private data as its own step, push, open the pull request of M0

**Left for the author, listed in the pull request:** accept the Deribit terms by typing the date, install the timer on the server, and after one day read `data status` and `data gaps`. M0 is done only then, because design 17 asks for the recorder on the server and its real disk use.

## Coverage of the spec

| Design | Task |
|---|---|
| 7.1 reasons of a gap, waits | 1 |
| 7.2 Binance `InstrumentSource`, status; Deribit behind its terms | 2, 3 |
| 6.3 units, `oi_period_end`, late block trades | 3 |
| 7.3 `record`, order of items, disk, heartbeat, back-fill with estimate and `--resume` | 4, 5 |
| 7.3 disk use per day | 8, then the author's server |
| 13.4 `record`, `schedule`, `data ...` | 4, 5, 6 |
| 13.2 `init` and `doctor` for sources | 6 |
| 15.1, 15.2 `show`, `show_table`, stamps, scan, template | 7 |
| 17 remote GPU run | 8 |

Left out on purpose: Bybit status and every other provider (M1), `record --stream` (M8, with the liquidation study), `margin_tiers` (M5a), `data fetch --for` (with the first published notebook), the alert channels (M4).

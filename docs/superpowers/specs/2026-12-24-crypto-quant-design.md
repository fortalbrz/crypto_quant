# crypto-quant: design

Version 2, 2026-12-24. Status: **approved by the author on 2026-12-24**, with five changes accepted the same day: when cross
margin is checked (8.3), how often option trades are recorded (7.3 and 6.3), the table `coverage` and the column
`valid_from_basis` (6.3), and the key `[recorder] option_assets` (13.1). Five more were accepted later that day: late block
trades and the columns of three tables (6.3), what the recorder reads back (7.3), the type of `stops` (10) and the tables of
plugins (13.1). The author accepted these on 2026-12-25: `venue` in the key of `series` and `asset_daily`, two versions of a
settlement and the monthly merge of small files (6.1, 6.3), a source for PTAX (6.3, 7.1), a notice on the terms of the
Binance archive and Yahoo always refused (7.2), both addresses of KyberSwap (12.1), and new options and one key (13.1,
13.4). The same day the author ordered that every operational value, spending caps included, has a key in the TOML file
(13.1): no such value is a constant any more. In a third round, also on 2026-12-25, the author decided what is recorded early
(7.3), the public data of OKX (7.2), a bound for six guards (13.1), what a difference to the simulation does outside live (10),
the options of M3a and M4 (13.4) and the order of work (17), and approved the specs of M5c to M8 (16.1).

This document is the contract for releases 0.1, 0.1.1 and 0.2 (milestones M0 to M5b). What follows has a spec of its own, each
approved on 2026-12-25: [M5c](2026-12-25-m5c-more-venues-design.md), [M6](2026-12-25-m6-options-and-quoting-design.md),
[M7](2026-12-25-m7-events-and-defi-design.md) and [M8](2026-12-25-m8-advanced-models-design.md). The changes of
this document that they list (section 9 of M5c, section 11 of the others) are accepted. Their text stays there, because each is
built with its spec: from then on it replaces what stands here, and everywhere else this document wins.
Evidence lives in the [research notes](../../research/), mainly the
[synthesis](../../research/2026-12-24-synthesis.md) and the four notes of the second round:
[Nautilus backtest](../../research/2026-12-24-nautilus-backtest.md), [Nautilus live](../../research/2026-12-24-nautilus-live.md),
[paid data](../../research/2026-12-24-paid-data.md), [Brazil and operations](../../research/2026-12-24-brazil-terms-operations.md).
Where a note and this document differ, this document wins. Where the body of a note and its own Verification section
differ, the Verification section wins.

Who decided what:

- **[author]**: decided by the author in the conversation.
- **[default]**: my call. Approving this document approves these; any of them can be changed first.
- Everything without a tag is also a default of mine.
- Section 16 lists the author's answers and the few points still open, with the default used until then.

**What changed since version 1**: NautilusTrader replaces our own event simulator and the `ccxt` and `ib_async` adapters;
every setting lives in a TOML file that always exists; a full CLI with `init` and `doctor`; Python 3.13; unattended live
trading with stops resting at the venue; paid providers as optional connectors; the rules found for a resident of Brazil.

## 1. Intent

A Python SDK and a set of studies for crypto trading, the sister of `commodities_quant`. It lets one person fetch free
data, test an idea without fooling themselves, and carry the same strategy from backtest to paper to a small real trade on
an exchange, or from their own MetaMask wallet through KyberSwap. **The product is the SDK**, for other people too [author]: it
starts with paper trading and free accounts, and grows to paid data and live trading by editing one TOML file.

Why it is worth building: the research found no signal with an established profit after costs, out of sample. Many
published results come from the wrong universe, missing funding, look-ahead or one lucky coin. So the solid product is
**measurement and honest accounting**, and execution that fails safe. Signals ship as measurements with an interval.

## 2. Goals, non-goals, anti-goals

**Goals**

1. Free data behind small protocols, stored with the time at which each value could be known; paid providers as optional
   connectors behind the same protocols. [author]
2. One ledger that books price, funding, borrow, fees, slippage, liquidation and collateral currency.
3. Two backtest engines that agree with that ledger: a fast panel engine of ours and the event engine of NautilusTrader. [author]
4. Services for trend, carry, volatility, index, factors, tail risk and validation, through SDK, CLI and local HTTP API.
5. One order type, one gate and one journal for backtest, paper, exchanges, IBKR and KyberSwap, and unattended live trading that
   stays safe when the process dies. [author: IBKR, KyberSwap from MetaMask, the venues of 11.4, unattended]
6. Executed notebooks with attractive charts and a README to the standard of `commodities_quant`. [author]
7. Adding a provider, a venue or a chain never changes the core. [author]
8. Everything configured in one TOML file, with an assisted `init`, a repairing `doctor` and a command line for pipelines and
   tests. [author]
9. Records that let the user report trades to a tax authority.

**Non-goals**: live market making; CEX-DEX arbitrage; private order flow or MEV; reinforcement learning and deep nets; LLM
trading agents; copy trading; a wash-trading percentage; tax lots or a tax calculation; legal advice; cross-chain transfers; a
multi-user or hosted service.

**Anti-goals** (the project has failed if any of these happens, even if all tests pass)

- A real order leaves without every check of 11.3, or is sent twice.
- A position at an exchange stays open without a stop at the venue and nobody is told, or a coin is bought by swap without the
  warning that it will have no stop.
- The package asks for, stores or logs the private key of a wallet that holds funds, a seed phrase or a withdrawal
  permission. One exception, from 0.2.2: a Hyperliquid agent key, which can trade but not withdraw, read from the environment.
- A chart or the README suggests profit that the validation does not support.
- Exchange data that may not be redistributed is committed.
- A backtest silently ignores funding, a delisting or a data gap.
- A default exists that the user cannot see in the TOML file.

## 3. Constraints

- Same tooling as the sister project: hatchling, `uv` only, ruff, pyrefly, pytest with 90 % branch coverage, `make check`,
  Makefile, `dist.cmd`. [author: copy the general structure] CI on Windows and Linux and the MIT licence. [default]
- Generic modules are **copied and adapted**; there is no dependency on `commodities_quant`. [author]
- **Every setting lives in a TOML file, and the file always exists.** No default is hidden in code. The shipped default is
  paper trading with free accounts. [author] Section 13.
- Paper is the default. Real orders need explicit opt-in, limits and a kill switch. [author]
- Batch work never aborts on one item: log, record the gap, continue. Results do not depend on `n_jobs`. Random numbers come
  from a `SeedSequence` per worker.
- Vendor SDKs are imported lazily. A missing one raises `DependencyError` with the install command.
- Secrets come only from environment variables, which may be loaded from an optional `.env` file (13.3). [author] The TOML
  names the variable and never holds the secret. [author] Servers bind to 127.0.0.1.
- Python `>=3.13` for the whole package, CI on 3.13 and 3.14. [author] NautilusTrader v2 needs it.
- GPL and AGPL code is never copied or imported; LGPL may be imported, not copied. NautilusTrader is LGPL-3.0: we depend on
  it, never ship or copy it, and the README carries the disclaimer that its trademark policy asks for.

## 4. Approaches considered

| | Approach | Gains | Costs |
|---|---|---|---|
| A | Own package with an own event simulator and thin adapters over `ccxt` and `ib_async` (version 1) | every line is ours | we write and maintain a matching engine and six venue adapters, the riskiest code of the project |
| **B** | **Own data layer, ledger, panel engine, risk gate and journal, around NautilusTrader v2 for the event backtest, paper and the exchanges** | one engine from backtest to live; six maintained venue adapters; our accounting stays visible and testable | Python 3.13; a release candidate today; its traps need our settings (8.3, 11.3) |
| C | Research package only, export signals to freqtrade or hummingbot | least code | freqtrade is GPL, hummingbot has no Windows wheel; no IBKR or wallet execution; two different accountings of the same strategy |

**B** is used. [author] What the tests of the research showed: v2 agrees with an independent `Decimal` ledger within 8 units
of 1e-8 USDT and with the panel recursion of 8.2 within 4e-12; the last 1.x release never pays perpetual funding and does
not say so, so **1.x is not supported**. KyberSwap has no Nautilus adapter and stays our own (section 12).

**Packaging.** NautilusTrader is pinned to one exact version (`nautilus_trader==2.0.0rc11` today) [author] and is
the extra `trade`. [default] It cannot be a core dependency yet: `uv add` refuses a package whose dependency is a pre-release, while `pip`
accepts it (tested). Data, research, the panel engine and the reports work without the extra. The event backtest, paper and
live need it; without it they stop with the exact install command, and `init` and `doctor` say whether it is there.
When 2.0.0 is final the pin moves to it, and the extra joins `all`.

## 5. Architecture

```text
 config.toml (always) --> settings --> everything below
 providers/  -->  storage + asof  -->  research modules (pure)  -->  services  -->  cli | api | notebooks
 (fetch only)     (Parquet, dated)     arrays in, arrays out         (wiring)
                                              |
                                          Strategy -> Targets -> Runner -> planner -> OrderRequest
                                                                                         |
                     gate -> journal (fsync) -> executor -> NautilusTrader: backtest | paper | demo | live
                     gate -> journal (fsync) -> SwapDesk -> the user's MetaMask -> KyberSwap
                       |                                    \________ ledger ________/
                     limit store, HALT file, protection, alerts, heartbeat
```

- Research modules are pure: arrays or frames in, results out, no I/O, no clock, no configuration file.
- Only `providers/`, `storage`, `recorder`, `brokers/`, `engine_nt/` and `ops/` touch the outside world.
- `services` wires them; CLI, API and notebooks call services and hold no logic.

### 5.1 Package layout for v1

```text
src/crypto_quant/
  errors backend special stats units _ui                  copied, small changes
  config/ schema loader dotenv doctor wizard               13
  profiles/ paper-free.toml research-paid.toml live-guarded.toml
  models instruments instruments.toml                     dated specs (6.2)
  storage asof vintages calendars quality recorder fetch  data layer
  providers/ base registry licence binance bybit deribit hyperliquid okx bitstamp chainlink
             public(treasury, nyfed, ecb, cftc, bcb) ocp coinmetrics yahoo csv_drop databento tardis synthetic
  ledger funding margin stress counterparty               accounting
  panel backtest performance sweep validation study
  engine_nt/ instruments data models executor replay node  the only package that imports nautilus_trader
  engine_nt/venues/ base binance okx ibkr bybit hyperliquid deribit
  universe characteristics sorts influence index
  signals/ trend momentum carry_signal                    contracts rolls continuous carry vol_forecast realized forecast_eval overlay
  premium                                                 parts of the Brazilian premium, for notebook 16
  portfolio risk_models execution
  brokers/ types registry journal risk_gate limits protection reconcile nautilus
  brokers/dex/ kyber chains chains.toml txguard signer signing_page chain_reader
  strategy planner schedule tca monitor runner pipeline
  ops/ alerts heartbeat clock lifecycle records
  charts services api
  cli/                                                     one module per command group
  testing/                                                 contract suites and fakes for users of the SDK
```

Copied modules and what changes in each are listed in synthesis section 4. Read each file before copying it: the scan found
calendar constants, not other hidden daily assumptions. Not copied: `curve_seasonality`, `deseasonalize`, `backfill`,
`curves`, `spreads`, `b3_mirror`.

`engine_nt/executor.py` is the **one** class that sends orders to Nautilus, in backtest, paper, demo and live. A static test
fails if any other file imports a Nautilus order method.

### 5.2 Extension points [author: apply to every data and execution provider]

| To add | Write | Register in | Core change |
|---|---|---|---|
| data provider, free or paid | class with one or more source protocols (7.1) + licence record + its TOML table | `providers/registry.py` | none |
| exchange with a Nautilus adapter | one `VenueEntry` (11.4) + its tests | `engine_nt/venues/` | none |
| venue without one | class implementing `Broker` | `brokers/registry.py` | none |
| chain | one table in `chains.toml` (facts) + its `[chains.<name>]` (choices) | data only | none |
| swap aggregator | class implementing `SwapQuoter` | `brokers/registry.py` | none |
| wallet | class implementing `Signer` | `brokers/registry.py` | none |
| live reference price | class implementing `QuoteSource` | `providers/registry.py`, named in `[data] usdc_usd_sources` or `swap_price_sources` | none |
| alert channel | class implementing `AlertChannel` | `ops/alerts.py` | none |
| strategy | class implementing `Strategy` | path or entry point named in the TOML | none |

Registries are read-only mappings from name to factory, like the sister project. Third-party packages register through
Python entry points, or pass their own mapping. Every implementation must pass the shared contract suites, which ship in
`crypto_quant.testing`, so a user can test an own provider with `crypto-quant test providers`.

## 6. Data model

### 6.1 Time vocabulary

All stamps are UTC, `timestamp[us, UTC]`. These are the only time column names in the package:

| Name | Meaning |
|---|---|
| `period_start`, `period_end` | what the value describes; equal for an instant; the end is exclusive for bars |
| `ts_raw` | the venue's own stamp, when we snap it |
| `available_at` | earliest instant a user could have read it: release rule for history, receive time when live |
| `first_seen_at` | when our own store first saw the row |
| `retrieved_at` | when this version was downloaded |

`as_of(frame, t, latency, max_age)`: among rows with `available_at + latency <= t`, take the latest `period_end`, then the
latest `available_at`, then the latest version with `retrieved_at <= t`. So a final settlement counts from the time it came out,
and a preliminary one that is downloaded later never replaces it. Return the value and its age; NaN when the age exceeds `max_age`. Rows downloaded
later as history skip the `retrieved_at` test and carry `pit = "rule"`; rows we recorded live carry `pit = "seen"`. Reports
print the share of `rule` rows. Every join in the package goes through this function.

Binance and Bybit bars: `available_at = period_end`. Deribit publishes open interest 8 hours late, on futures and options
alike: its `period_end` is receive time minus 8 h. In `option_quotes` that stamp is the separate column `oi_period_end`,
because the quotes of the same row are current.

### 6.2 Instruments

`instrument_id` is `"{venue}:{kind}:{symbol}"`, with `#2`, `#3` added when a venue reuses a symbol for a new listing.
`kind` is `spot`, `perp`, `future`, `option` or `token`. `asset_id` joins the same coin across venues.

```python
@dataclass(frozen=True)
class InstrumentSpec:
    instrument_id: str; venue: str; symbol: str; kind: Kind; asset_id: str
    asset_class: AssetClass          # crypto, stable, wrapped, tradfi, index, premarket
    base: str; quote: str; settle: str
    inverse: bool; multiplier: Decimal; qty_unit: Literal["base", "contract", "quote"]
    qty_step: Decimal; min_qty: Decimal; min_notional: Decimal
    price_rule: PriceRule            # Tick(size) or SignificantFigures(n, max_decimals)
    calendar: str
    expiry: datetime | None; strike: Decimal | None; option_type: Literal["C", "P"] | None
    funding_schedule: FundingSchedule | None      # interval, cap, interest, payment price: mark or oracle
    fee_schedule: FeeSchedule; maintenance_tiers: tuple[Tier, ...]
    valid_from: datetime; valid_to: datetime | None
```

The store keeps one row per `(instrument_id, valid_from)`; any change of a field starts a new row. `specs.at(id, t)` returns
the spec in force. Reading without a date raises `AmbiguousSpecError` when more than one row exists. Margin tiers have no
free history: today's tiers applied to the past are labelled `assumed` in every result.

A converter in `engine_nt/instruments` turns a spec into a Nautilus instrument, and hides that a backtest splits spot and perpetual
into two venues: strategies see `instrument_id` only.

### 6.3 Tables

Common columns in every table except `downloads` and `coverage`: `venue, instrument_id, source, available_at, first_seen_at, retrieved_at, pit`.
`series`, `asset_daily` and `venue_status` have no `instrument_id`: they do not speak of an instrument. Prices and sizes are `float64`. Missing is NaN, never 0.

| Table | Key | Other columns |
|---|---|---|
| `instruments` | instrument_id, valid_from | the fields of 6.2, valid_from_basis (`venue`: listing date given by the venue; `first_seen`: only when we first saw it) |
| `bars` | instrument_id, price_type, interval, period_start | period_end, open, high, low, close, volume_base, volume_quote, trades, taker_buy_base, is_final |
| `funding` | instrument_id, kind, period_end | ts_raw, rate, interval_h, ref_price, ref_kind |
| `open_interest` | instrument_id, period_end | oi_base (one side), oi_quote, raw_value, raw_unit, sides_raw |
| `option_quotes` | instrument_id, period_end | bid, ask, mark, price_unit, bid_iv, ask_iv, mark_iv, forward, index_price, oi_base, oi_period_end, delta, gamma, vega, theta, greeks_source |
| `series` | venue, series_id, period_end | period_start, value, unit (macro, volatility index, supply) |
| `asset_daily` | venue, asset_id, period_end | price_usd, cap_usd, cap_kind, supply, volume_usd |
| `venue_status` | venue, period_end, item | state, detail (system status, transfer status) |
| `book_snapshots` | instrument_id, period_end, side, level | sequence, price, size_base |
| `trades` | instrument_id, venue_trade_id | ts_raw, period_end, price, price_unit, qty_base, raw_qty, raw_unit, side (of the taker), iv, mark, index_price, is_block, is_liquidation |
| `liquidations` | instrument_id, period_end, venue_event_id | side, qty_base, price, completeness (full, sampled, unknown) |
| `downloads` | url, retrieved_at | bytes, sha256, terms_version, rows |
| `coverage` | item, venue, scope, start, end, retrieved_at | state (done, gap), reason, detail, rows, bytes: what was asked for and what came back; read by `data gaps`, `--resume` and the recorder |
| `ptax` | venue, period_end | buy, sell (BRL per USD), bulletin |
| `tax_events` | event_id | operation, asset_out, qty_out, asset_in, qty_in (decimal text), price, fee, fee_asset, usd_value, usd_source, ptax_sell, ptax_date, rate_rule, brl_value, brl_fee, legal_entity, country, custodian, tax_regime, venue_ref, local_day |

- `price_type`: trade, mark, index, premium, and settlement with a `preliminary` or `final` marker (CME); an intraday settlement
  never enters the daily series. Funding `kind`: `realised` or `predicted`; only `realised` enters P&L.
- Funding `period_end` is snapped to the venue's dated schedule. `ts_raw` is kept, an offset above `[quality]
  funding_offset_s` (60) is flagged, and a missing stamp is a recorded gap, never a zero rate.
- Volatility is a fraction in code; percent only in charts. Funding above zero means longs pay. A year has 365 days.
- Layout: `data/store/<table>/venue=<venue>/month=<YYYY-MM>/*.parquet`. Writes are atomic (temporary file, then rename).
  Final rows are unique on their key; revised tables (`series`, `asset_daily`) keep every version, and so do the settlements of
  `bars`: the preliminary and the final one stay, each with its `available_at`, told apart by `is_final`.
- **Merge of small files.** A stored file is never changed, but a maintenance run, once a month at most, may merge the small files
  of a closed month: it writes one new file, compares it row by row with the old ones, and only then removes them. One that is
  interrupted loses no row and shows none twice; one that finds a difference removes nothing.
- CME open interest is known only at its publication, usually the next UTC day: `available_at` says so.
- In `trades`, `iv`, `mark` and `index_price` are filled for options only. Deribit can publish a large block trade up to 8 hours late
  under its original stamp: every block trade gets `available_at = period_end + 8 h`, recorded live or not, so that the
  value does not depend on when it was read, and the recorder reads the last 8 hours again.
- `bid_iv` and `ask_iv` may be missing; a zero bid or ask is not a quote.
- Two venues are never spliced into one series. A fallback is another instrument, and the result names it.

### 6.4 Data quality

`quality.check(bars, reference)` returns flags, not silent repairs: `outage` (missing bars on an active listing),
`flat_tail` (zero volume after delisting), `outlier` (print far from the median of other venues), `unit` (size does not match
traded value), `duplicate`, `crossed`. The reference is the median of at least
`[quality] reference_venues` (2) fresh venues. Raw data is never changed;
research functions receive the flags and state what they excluded.

## 7. Providers

### 7.1 Protocols

```python
class Source(Protocol):
    name: str
    licences: Mapping[str, Licence]       # one per endpoint family, e.g. "archive" and "rest"

class BarSource(Source, Protocol):
    def bars(self, spec, price_type, interval, start, end) -> Batch: ...
class FundingSource(Source, Protocol):
    def funding(self, spec, start, end) -> Batch: ...
class OpenInterestSource(Source, Protocol):
    def open_interest(self, spec, start, end) -> Batch: ...
class OptionChainSource(Source, Protocol):
    def option_chain(self, asset_id) -> Batch: ...                 # a live snapshot
class SeriesSource(Source, Protocol):
    def series(self, series_id, start, end) -> Batch: ...
class PtaxSource(Source, Protocol):
    def ptax(self, start, end) -> Batch: ...
class InstrumentSource(Source, Protocol):
    def instruments(self) -> Batch: ...
class AssetSource(Source, Protocol):
    def asset_daily(self, asset_id, start, end) -> Batch: ...
class BookSource(Source, Protocol):
    def book(self, spec, depth) -> Batch: ...                      # a live snapshot
class TradeSource(Source, Protocol):
    def trades(self, scope, start, end) -> Batch: ...              # scope: a spec, or an asset_id for all its options
class BookHistorySource(Source, Protocol):
    def book_history(self, spec, depth, start, end) -> Batch: ...  # table book_snapshots
class OptionHistorySource(Source, Protocol):
    def option_history(self, asset_id, start, end) -> Batch: ...
class QuoteSource(Source, Protocol):
    def quote(self, base, quote) -> Quote: ...                     # price, source time, max_age; live only, not stored
class StatusSource(Source, Protocol):
    def status(self) -> Batch: ...
class LiquidationStream(Source, Protocol):
    def liquidations(self, specs) -> Iterator[Batch]: ...

@dataclass(frozen=True)
class Batch:
    frame: pd.DataFrame                   # the table's schema; `source` names provider and endpoint family
    gaps: tuple[Gap, ...]                 # (start, end, reason): empty, geo, rate_limit, error
    downloads: tuple[Download, ...]

@dataclass(frozen=True)
class Licence:
    storage: Literal["allowed", "local", "none"]
    redistribute: bool; publish_charts: bool; allow_ml: bool; allow_index: bool; commercial: bool
    share_models: bool; automated: bool                       # automated = False: files by hand only (B3)
    retention: Literal["perpetual", "while_account_open", "delete_on_cancel", "unknown"]
    terms_url: str; read_on: date
```

A recoverable failure returns a `Batch` with a gap and a log line; it does not raise. HTTP 451 means `geo` and moves to the
fallback; 429 and 418 wait; an empty 200 is a gap. 403 means `geo` too, except at Bybit, which also uses it for its rate
limit: wait `[providers.bybit] forbidden_wait_minutes` (10), retry once, then call it `geo`. Time-outs, waits, numbers of
tries, the pace and the largest answer come from `[http]`, for every connector, and so does the difference between our clock
and the one in an answer that is worth a warning (`clock_warn_s`); where a venue allows less, its own limit holds. A
provider without a licence record cannot register, and an unknown permission is `False`. Services enforce the record: `ml`
refuses a source without `allow_ml`, `index` one without `allow_index`, the API and `export` refuse rows without
`redistribute`, a network fetch one without `automated`. `data licences` lists what must be deleted when an account closes.

### 7.2 Providers in v1

`On` means enabled in the shipped `paper-free.toml`. `Terms` means that the source stays off until the user writes the date
on which **they** read and accepted its terms (`accept_terms`); `init` and `doctor` never fill it.

The Binance archive is on without a date, but its terms count access as agreement: `init` shows their address, and the first
download gives a notice with it before it starts. [author]

| Data | First | Second source | Shipped | Note |
|---|---|---|---|---|
| spot bars | Binance archive, REST for the tail | Bybit | on | the archive keeps dead symbols |
| perp bars, mark, index | Binance | Bybit | on | Bybit has no bars of closed contracts |
| dated crypto futures | Binance quarterlies | Deribit 1-hour bars | on / terms | both serve expired contracts |
| funding | Binance REST and archive | Bybit, Hyperliquid | on | Hyperliquid was 8-hourly until 2023-06-08, then hourly |
| open interest | Binance `metrics` archive | Bybit | on | Bybit counts both sides: use the single-sided field |
| volatility index | Binance BVOL archive (from 2023-06) | Deribit DVOL (from 2021-03) | on / terms | |
| option chain, hourly snapshot | own recorder on Deribit, BTC and ETH, settled in the coin and in USDC | none | terms | cannot be fetched later (7.3) |
| option trades, last two years | Deribit back-fill, once | none | terms | the window moves every day |
| option chain, end of day, BTC, 2021-06 to 2024-09 | optionsDX files through `csv`, 0 USD | none | user's file | local; charts and ML off until the seller states a licence |
| CME bitcoin and ether futures, ES, NQ, gold | Databento, **paid**, connector or `csv` | none | key | never spliced with crypto venues; rolls masked |
| order books and trades, history | Bybit and OKX archives, **from M6** | Tardis, **paid** (M3b) | not in v1 / key | the protocols and tables exist from M0 |
| USD price of a coin for the swap guard, USDC/USD | live quotes of 12.2 | | Binance and Bybit on; OKX, Bitstamp and Chainlink: terms | read only for a swap or a live run; used at once, no quote history is stored |
| USD price of USDT and USDC (`X_k` of 8.1) | Binance USDC/USDT bars, combined with USDC/USD | Bybit USDC/USDT | on | USDC/USD is `[data] usdc_usd = 1.0` in backtest, paper and demo, labelled `assumed` in every result; in live it is one fresh quote of `[data] usdc_usd_sources` |
| rates, FX, positioning | NY Fed SOFR, Treasury, ECB, CFTC | none needed | on | COT is published twice a week since 2026-12-16 |
| BRL: PTAX, USD/BRL, Selic | BCB (SGS 1 and 11, PTAX) | none needed | on | open licence (ODbL) with attribution |
| factor and portfolio returns | Open Crypto Pricing (CC BY 4.0) | none | on | includes dead coins; coin-level files not confirmed |
| caps and supply | Coin Metrics (CC BY-NC) | volume ranking | terms | local use |
| venue status | Binance and Bybit system status | none | on | transfer status needs a key at most venues |
| public data of OKX: instruments, status, bars, funding | OKX, **by name only** | none | terms | for paper trading there; built in M4b (17) |
| anything else | `csv` | | | B3 files, downloaded by hand |

- **Paid providers are optional connectors behind the same protocols.** [author] v1 ships two, both off: `databento` (bars,
  settlements, open interest) and `tardis` (trades, books, option quotes). [default] They are written against the public
  documentation and invented payloads and carry the label `experimental` until somebody with a key passes
  `crypto-quant test providers`. Any other vendor enters through `csv` or a class of 5.2.
- **Cost guard.** A provider that charges per request needs two caps in its table, `max_cost_usd` for one request and
  `max_month_usd` for a calendar month (UTC), and all paid providers together stay within `[data] max_paid_month_usd`,
  because many small requests add up. [author: caps in the file; default: these three and how they count] The connector asks
  the vendor for the price first and refuses, before any charge, a request that would cross one of the three; without a
  price it refuses. The price is checked and booked in one transaction before the request leaves, in the limit store of
  `[paths] state` (11.3), so a restart does not forget it and two processes never use the same room. The sums are those of the
  machine, whatever the `mode`: data costs real money in paper too. The price stays booked when the answer is lost, and goes
  only when the vendor says that nothing was charged. A request that costs money is sent once: the further tries of `[http]`
  do not apply. If the store cannot be read, nothing is bought. Every cap ships as 0: nothing may be spent. A provider of a
  plugin that charges declares both keys, or it cannot register, and the core books for it. Two machines do not add up, nor
  do two folders `state`, and the docs say so. A subscription is bought by the user outside the package and has no cap
  here. The research found that no subscription up to 50 USD a month fills a gap of this design; one purchase of about 32
  USD at Databento covers the CME history. The author buys, never the package.
- **OKX is a source of public data** [author], used by name only: it never stands in for another source of this table. It is off
  until the user types the date in `[providers.okx]`. If its terms turn out to forbid automated access, it stays off, and what
  needs it is refused with that reason. While it is off, the price check of a swap has Binance and Bybit left, the two that it
  needs at least (12.2). [default: this last sentence]
- **B3 has no network provider.** Its site bans automated collection for any purpose. The user downloads by hand; rows stay
  local; committed examples use invented rows.
- **Not used**: Kraken (its terms ban scripts), Coinbase (terms ban index and ML use), CoinGecko, CryptoCompare, FRED as a
  stored source, DefiLlama, Mercado Bitcoin (terms not readable), Laevitas (terms forbid storage), payment by x402 (needs a
  private key held by the program).
- **USDC/USD in live** comes from `[data] usdc_usd_sources`, Bitstamp and Chainlink. A swap needs both to agree (12.2),
  because the price protects a trade that cannot be undone. Valuing an exchange account needs one of them, fresh and within
  `[guards] max_usdc_gap_bps` (100) of one dollar; otherwise no new entry. [default] Both are off until the user accepts
  their terms, so live at an exchange needs at least one of them.
- **Bitstamp** gives only that quote; its legal pages could not be read. Its API page allows "incorporation and redistribution" and points commercial users to a licence agreement.
- Yahoo is always refused: its terms forbid automated collection (`automated = False`), and no date changes that. ES, NQ and gold
  come from Databento. [author]

### 7.3 Recorder

`crypto-quant record` takes one snapshot of each configured item and exits; a scheduler calls it. This survives restarts and
needs no daemon. It is append-only, writes to the store, and logs every missed slot as a gap. Items, in order of what is
lost per day: Deribit option chain for BTC and ETH (hourly), of the options settled in the coin, in USDC or both, as
`option_settlements` says; Deribit option trades of the same options (every 12 hours, each time from 8 hours
before the last read, because the main host keeps only about 25 hours and the history host will be switched off); Binance
`exchangeInfo` and `fundingInfo` (daily); venue status (hourly); margin tiers (daily, only with a read-only key, since that
endpoint is signed). How often each item is read is a key of `[recorder]` (`option_chain_every_h` and so on), a number of
hours that divides the day; option trades take at most 12, or the main host would lose some. Liquidation streams need a
permanent connection: `record --stream`, optional. Option trades count as complete only 8 hours after they happened, which
follows from the late block trades of 6.3. After a stop the recorder reads back at most `read_back_days` (7), what is older
is a recorded gap for `data fetch`, and a first run takes the last `first_read_h` (24) hours.

**Recorded as early as possible** [author, 2026-12-25], because it is lost for good otherwise. All four ship switched off, and
each starts with an act of the user:

| Data | Built in | Starts when the user has |
|---|---|---|
| Deribit options settled in USDC, BTC and ETH | M0c | typed the date in `[providers.deribit]` |
| two years of Deribit option trades, both settlements, the back-fill below, once | M0c | typed the same date, and started the command |
| notices of Bybit and OKX | M7-0, right after M0c ([spec](2026-12-25-m7-events-and-defi-design.md)) | read the terms of both, and added `notices` to `items`; OKX also needs its date in `[providers.okx]` |
| liquidations of Bybit and Binance | M8-0, right after M1 ([spec](2026-12-25-m8-advanced-models-design.md)) | read the terms of both, and set `[recorder] stream` |

The author runs it on an Ubuntu server that stays on. [author] For every user, `schedule` prints the systemd timer, the cron
line or the Windows task; **installing it is the user's step**. `[recorder] min_free_gb` stops the recorder before the disk is
full: it writes the gap, logs an error and exits with code 1. A healthy run pings the optional address named in `[recorder]
heartbeat_url_env`, so silence is noticed from M0 on; the alert channels of 10.1 are added in M4. M0 measures how much one day of each item takes and the docs state it.

The back-fill of option trades is `crypto-quant data fetch --source deribit --table trades --start <date>`. It runs once and
`--resume` continues it. It first loads `[recorder] estimate_days` (7), prints the expected size of the whole period, and
refuses when that would cross `min_free_gb`.

**From the recording machine to the research machine.** The store is plain Parquet files, one writer per store. The user copies
the folder (the docs give an `scp` recipe) and lists it in `[paths] extra_stores`; the reader joins these read-only copies by key
and keeps `pit = "seen"`. No synchronisation service is built.

## 8. Accounting

### 8.1 Ledger (the truth for both engines and for live)

One wallet `C_k` per settlement currency. `M` is mark, `n` signed quantity, `m` multiplier, `X_k` the USD price of `k`.

```text
linear    dC = n m (M_new - M_old)                    inverse   dC = n m (1/M_old - 1/M_new)
fill dn at p, linear    dC = dn m (M - p)     - fee |dn| m p
fill dn at p, inverse   dC = dn m (1/p - 1/M) - fee |dn| m / p
funding at stamp s      linear dC = -n(s-) m P_f f        inverse dC = -n(s-) m f / P_f        f > 0: longs pay
borrow over dt          dC = -borrowed * rate * dt
E = sum_k X_k C_k       spot coins are wallets too
dE = price + funding + borrow + fees + slippage + collateral_fx + liquidation + adl        every term is stored
```

`P_f` is venue metadata: mark on Binance, spot oracle on Hyperliquid. Funding is charged on the position held just before the
stamp, so a rebalance after 00:00 pays the 00:00 funding on the old position. `X_k` is never a constant in code; in live a missing or
stale `X_k` denies new entries.

For a Nautilus run the terms come from its public events: price, slippage and fees from fills and **our** mark table, funding from the
position adjustments of open positions **and** of position snapshots, liquidation from order tags, borrow from our own list. The last
account event must equal the replay.

### 8.2 Panel engine

Rows are bar closes; `w[t]` is the target weight decided at close `t` on pre-trade equity `Em[t]`; `p[t]` is `exec_price`.

```text
phi[t+1] = sum over stamps s in (t, t+1] of f(s) P_f(s) / M[t]
wd[t]    = w[t-1] (1 + r[t]) / g[t]                                      wd[0] = 0
c[t]     = sum_i |w-wd| (p/M) kappa + sum_i (w-wd) (p/M - 1)             costs, and signed slippage against the mark
g[t+1]   = 1 - c[t] + sum_i ( w[t] (r[t+1] - phi[t+1]) - |w[t]| b[t+1] )
Em[t+1]  = Em[t] g[t+1]           E[t] = Em[t] (1 - c[t])
```

- **Fill rule.** `exec_price[t]` is the open of the first bar that starts at or after `t + latency`. Default: decide on the
  00:00 UTC close, latency 15 minutes, 5-minute bars (`[decision] time` and `latency_minutes`, `[backtest] fill_bar`). With
  only daily bars the next open is used, the result is stamped `approx_fill`, and it is also reported with one more bar of
  lag. Filling at the same close is a labelled upper bound.
- The formula holds for any `p`, provided that the fill comes before the next funding stamp; otherwise the panel engine
  raises and the event engine must be used.
- The result also holds quantities, and a helper turns lot-rounded quantities back into weights for the test against the event engine.
- Modes, always named in the result: `fixed_notional` (additive, comparable with the sister project), `compound` (above) and
  `scan` (positions as state: no-trade bands, impact, liquidation).
- `b` is nonzero only for what is borrowed. Dated futures keep the roll mask. Coin-margined legs and collateral currency run
  in `scan` mode.
- Loop over time, vectorised over assets and scenarios on NumPy or CuPy through `backend.array_module`.
- **Delisting.** A perpetual settles at the mean of the index over its last 30 minutes (last mark when the index is
  missing), for longs and shorts alike. A spot long takes a terminal return of `[backtest] delisting_spot_return` (-50 %),
  and every report shows it beside 0 and -100 %. The haircut is never credited to a short: a short position gains at most
  what the last traded price gives.
- `listed`, `tradable` and `has_data` are separate masks. A bar with zero volume is not tradable.

### 8.3 Event backtest on NautilusTrader

Nautilus matches orders and keeps the event clock; **our ledger stays the truth** and is rebuilt from its public events. The
engine is used only with the settings below, because its defaults do not meet 8.1. All were run together in one engine
against known answers, on Windows and on Linux.

| Topic | Setting | Why |
|---|---|---|
| funding | rate and settlement mark fed at stamp minus 1 ns, with `next_funding_ns` set | otherwise a position closed at the stamp does not pay, and a late stamp is dropped with only a debug line |
| Hyperliquid funding | rate scaled by oracle / mark | the payment price is the oracle |
| next open | a quote at each bar open plus 1 ns, and a latency model that ends at the first existing open at or after `t + latency` | a missing bar must delay the fill, not use a stale price |
| limit orders | fill only when the price trades **through** them, own fill model | the default fills on touch |
| volume | one allowance of `[backtest] volume_share` (5 %) of the bar's volume, shared by all orders of the bar; market orders are IOC | the default fills any size |
| stop and target in one bar | both orders are run and the worse result is reported | the default takes the better one |
| liquidation | built-in rule **off**; our own watcher on mark prices sends one tagged order at the bankruptcy price | the built-in rule uses the entry price: 45,250 instead of 45,226.13 |
| leverage | always given | the default is 10x |
| accounts | spot and perpetual are two simulated venues, cash and margin; shared collateral stays in `margin` | a margin account books a spot purchase as a contract |
| money | USD registered with 8 decimals | the default of 2 rounds a fee of 0.0125 to 0.01 |
| instruments | one definition per run: finest tick and lot of the period; the planner applies the dated spec | an id cannot change inside a run |
| first decision | at least one quote before it; `replay` fails on any order denied that the planner did not expect | an order without a price is denied, not delayed |

- Liquidation triggers on mark, never on last. Isolated prices, linear: long `(qP0 - W) / (q(1 - mm))`, short
  `(W + qP0) / (q(1 + mm))`; inverse with notional `Q`: long `Q(1 + mm) / (W + Q/P0)`, short `Q(1 - mm) / (Q/P0 - W)`.
  There is no liquidation price for an inverse short with `W >= Q/P0`, nor for a linear long with `W >= qP0`. Cross margin
  tests `E < sum(mm_i notional_i)` **once per instant, after all marks of that instant**: a test after each single mark liquidates a
  hedged account by mistake. The loss is shared by maintenance margin. Linear legs were tested against an exact ledger; inverse
  legs, other collateral and partial liquidation are M2 tests. [author: the timing]
- Auto-deleveraging is not predicted. A scenario hook closes a share (`[stress] adl_shares`: 25, 50, 100 %) of the winning
  legs at a given price.
- Impact is pluggable. Default `c sigma_D sqrt(Q / V_D)` with `c = [backtest] impact_coefficient` (0.9) and trailing inputs,
  shown next to the Hyperliquid 2025-26 curves; a capacity claim must hold under both.
- **Agreement with the panel engine.** The panel gets the weights left after lot rounding. Tolerance per settlement currency
  with `d` decimals: `10^-d (fills + funding payments + open positions) + 1e-15 turnover`. The gap caused by lot rounding is
  reported, not asserted. Protective stops exist only in the event engine, where a stop fires and blocks re-entry by the
  rules of 11.3, so this test runs without them.
- **Upgrade gate.** A new Nautilus version enters only when the known answers of section 14 pass on it.
- One process per run. A backtest is never started on the thread of a live node: that silently cuts its order path.
- Cost, measured on the author's PC: 100 instruments and one year of 5-minute bars take 66 to 118 s and 6.8 to 8.8 GB.

### 8.4 Counterparty and stress

`counterparty` reports exposure per venue `E_v = max(0, equity at v)`, the loss if `v` freezes
(`(1 - recovery) E_v`, and its positions leave the hedge), and the naked exposure left. Caps are `E_v / total`. The wallet is
its own bucket. The module only advises; no transfer or withdrawal function exists anywhere in the package. It shows that
funding a wallet from a Brazilian provider may be held for 24 hours from 2027-01-01.
`stress_windows.toml` holds the nine measured windows from 2020-03 to 2026-12, plus hooks for a venue outage of 1, 4 and 14
hours (`[stress] outage_hours`, latency model), a trading halt, a delisting at a given price, and a stablecoin depeg.

## 9. Research services in v1

Each is a pure module, a service and a CLI command. Defaults below are starting values from the notes; each is a
key of the table of its service (13.1). The pure module keeps its arguments; the service passes the value of the file.

| Service | Method | Honest reading |
|---|---|---|
| **trend** | `s = mean_h tanh(ln(P_t/P_{t-h}) / (sigma sqrt(h)))`, h = 14, 28, 56, 112 days, sigma EWMA half-life 20; long-only by default | best supported, yet its edge over buy and hold after 2023 is not significant; always shown beside a hold of equal volatility |
| **carry** | funding by dated events, basis `ln(F/S)/T` (crypto venues, and the CME on settlements as a separate series), return on the capital of **both** legs, T-bill hurdle, break-even days, margin and ADL stress | Binance BTC funding fell from 11.9 % (2024) to 3.4 % (2026) a year, gross |
| **funding forecast** | expanding AR(3) against no change | R² near 0.16, no costed profit shown |
| **volatility** | realised measures from 5-minute bars; log-HAR with weekend term and optional implied volatility (volatility index, option files until 2024-09, own recorder from its start; the hole between is shown); EWMA baseline; QLIKE, confidence set | good for one-day volatility |
| **volatility target** | `E = min(E_max, target / max(ewma_0.94, ewma_0.97))`, 365 days, lag 1, band of 5 points | controls risk; no Sharpe gain found |
| **index** | TOML rules: eligible, rank with buffer 15 / 25 / 20, weight `cap^p`, tiered caps by fixed point, frozen factors, divisor chain, gross and net levels | needs caps for `p > 0`; without Coin Metrics it is volume-ranked and equal-weighted |
| **factors** | momentum 1 to 4 weeks, size, low volatility, MAX, illiquidity, carry; sorts with weekday, lag and breakpoints explicit; median and range over designs; influence of one coin and one month | of 43 spreads one survives correction, gross, and fades in 2025-26 |
| **portfolio** | inverse volatility, equal risk contribution on a shrunk covariance; HRP optional; bands 5 points or 10 % relative | no rule wins |
| **tail risk** | filtered historical simulation, peaks over threshold, Kupiec, Christoffersen, FZ0 score, crypto stress windows | |
| **validation** | deflated Sharpe, Reality Check, SPA, PBO, block bootstrap (block of at least one day), purged walk-forward, **CPCV** with N = 10, k = 2 | the number of CPCV paths is never a sample size |

**Study protocol.** `study.Study` records question, null, one primary metric, sample and holdout, universe rule, number of
trials (every configuration looked at), cost model, refutation rule, placebo and data manifest. It is hashed before results
are computed. Verdicts: supported, refuted, inconclusive. A refuted study is published at the same size as the others. Samples
already seen in the pilots are labelled replications.

## 10. Strategy, planner, runner

```python
class Strategy(Protocol):                       # pure: no clock, no I/O; random only through ctx.rng
    name: str
    lookback: timedelta
    def on_bar(self, ctx: Context) -> Targets: ...

@dataclass(frozen=True)
class Targets:
    decided_at: datetime
    weights: Mapping[str, float]                # instrument_id -> signed share of equity; absent = keep, 0 = close
    stops: Mapping[str, float] = field(default_factory=dict)   # distance of the protective stop as a fraction; absent = [guards]
```

- `Context.data` exposes only what `as_of(ctx.now)` allows, and holds no reference to a broker or a Nautilus object. The panel
  engine takes a whole weight matrix (fast) or calls `on_bar` row by row (slow); a test asserts that both give equal weights.
- `planner.plan(targets, positions, equity, prices, specs, band) -> list[OrderRequest]` applies lot, tick, minimum size and
  the no-trade band, and reports the weight that a minimum size or a limit makes unreachable. `schedule` splits a parent into
  TWAP, POV or Almgren-Chriss children, the only way to reach a target above `max_order_notional`. `tca` reports implementation
  shortfall split into delay, trading, opportunity and fees.
- **One run trades one account at one venue**, in one process, and an account belongs to one run. The process takes an exclusive
  operating-system lock per environment and account in `[paths] state` before it loads the journal, and holds it until it exits; a
  second process, or another run on that account, is refused with exit code 5. A run is defined in `[runs.<name>]` and started with
  `trade run <name>`.
  `Targets` are shares of `capital`, an amount the user sets for the run; it is required in demo and live and capped at the
  account's equity. Research, simulation and `counterparty` can span venues.
- **The runner is passive**: `Runner.on_decision(ctx) -> list[OrderRequest]`. The executor calls it from the Nautilus clock in
  backtest, paper, demo and live; a small loop calls it for KyberSwap. The same code decides everywhere.
- When one leg of a pair fills and the other does not, the run goes to REDUCING and reports the open leg.
- The runner updates the ledger and journals `(slot, decided_at, input hash, targets)`. **Replay test**: a recorded day fed to
  the backtest gives identical targets; the difference in fills is the measured model error.
- **Decision slots.** A run decides at fixed slots (`[decision] time`, 00:00 UTC) on the last closed bar and sends
  `[decision] latency_minutes` later (15), the same in backtest, paper, demo and live. The slot is the decision time in the
  `client_id`; `decided_at` is the instant whose data were used. **A missed slot is not replayed**: after an outage the
  runner decides once on current data if the slot is at most `max_late_hours` (6) old, else it waits for the next one. An
  attended pass (10.1) does not wait: with a slot that is too old or already decided it reconciles, repairs stops, sends no
  entry, prints when the next slot opens and exits with code 0 if every stop is confirmed, else by the rule of 10.1. A slot
  already in the journal is not decided again: its orders that are not yet due leave at their time, and those that were due
  and never journaled are dropped. Stops do not depend on slots. [default]
- `monitor` runs two checks: `stop_limits` (the loss limits of 11.3, unrealised P&L, funding and fees included, day starting at
  00:00 UTC) and `live_vs_sim` (difference between realised and simulated P&L, in a separate process). In live a breach of
  `live_vs_sim` writes the `HALT` file with its cause, so every run of the machine cancels its entries, keeps positions and stops,
  and alerts. Its threshold is `[guards] max_live_vs_sim`, in USD per UTC day. The check covers runs at
  exchanges, not wallet swaps, and starts with the first live fill of a run. From 24 hours after that fill, no new entry leaves
  when the check has not finished for 24 hours; both are `[guards] live_vs_sim_max_age_h`. [default] In paper and demo the same
  comparison starts with the first fill of the run and only alerts: it writes no `HALT` file and changes no state. [author for
  the paper run of M4; the same for demo: default]
- Event-driven strategies (`on_event`) come with the quoting models in M6, for research only: paper, demo and live refuse
  both. [author]

### 10.1 Unattended live trading [author]

`trade run <name> --live` may run without a person at the screen, when `[runner] unattended = true`. It is a supervised service:
the operating system starts it at boot and restarts it when it dies. The rule behind every line below: **the process may be
killed at any instant, and the account must still be safe.**

With `unattended = false`, the shipped value, the command makes **one pass**: it needs a terminal, reconciles, shows the orders of
`trade plan`, asks for a typed confirmation, sends them, waits until each is final (an entry still open at its `expires_at` is
cancelled by id) and its stop is accepted, reconciles again and exits. When a position has no confirmed stop (a holding marked `position_below_stop_minimum` excepted) the
pass does not end: it stays alive under the rule of HALTED below, and if the operator ends it, it names the position as
unprotected and exits with code 1. Without a terminal it is refused with exit code 5. Between
two passes nothing watches the daily loss: positions rest on their venue stops, and the command says so. [default]

- **No position at an exchange without a protective stop resting at the venue.** Section 11.3 says how, where a short window
  remains, and why a wallet holding can have none.
- **Daily loss breached** [author]**, or drawdown** [default]: cancel the orders that open or enlarge a position, by id; keep
  positions and their stops; state HALTED; alert on every channel.
- **After a restart** [author]: reconcile first (11.3). The run continues alone only if it was ACTIVE, everything agrees and every
  intent is settled. A run that was REDUCING or HALTED waits for `trade resume`.
- **HALTED still places a missing protective stop** [author] and keeps stops at the right size (table of 11.3) [default]; it sends no
  entry and no exit. Its trigger is the original
  one; when the market is already past it, the stop distance is taken from the current reference. If the venue refuses that stop,
  nothing is sold: the alert `position_unprotected` goes to every channel and repeats every
  `[alerts] repeat_minutes` (15), and the stop is tried
  again at each reconciliation, until it rests or the operator closes the position. [default]
- **Clock gate** [default]: warning above 250 ms of offset from the venue, no new entry above 500 ms or without a measurement
  younger than 15 minutes (`[guards] clock_warn_ms`, `clock_block_ms`, `clock_max_age_min`). The three can be made stricter,
  never looser (13.1). [author]
- **Stop on purpose**: `trade stop <name>` writes a `STOP` file for that run in `[paths] state`; the runner cancels entries, lists
  the positions that stay on venue stops and journals HALTED with the cause `operator_stop`. It exits only when every entry cancel
  is final and every position has a confirmed stop (a holding marked `position_below_stop_minimum` excepted); until then it stays
  alive under the HALTED rules and repeats `position_unprotected`. `trade stop` waits for that confirmation, and when no live
  process gives it, exits with code 1, names the positions and the entries that may still rest, and tells the user to start the
  service once. A process that finds the
  file at its start exits with code 0 before it builds any client **only when the journal holds that confirmation**; otherwise it
  starts under the `STOP` row of the table in 11.3, reconciles, cancels entries, restores the stops, journals the confirmation and
  then exits with code 0. So the supervisor cannot start trading again (the systemd unit uses `Restart=on-failure`). Only
  `trade resume <name>` removes the file and raises the state; then the user starts the service. While the run is stopped nobody checks
  the stops, and the outside heartbeat alarms unless it is paused; the command says both.
- **Alerts** through Telegram, e-mail and ntfy [author], built from an allowlist of fields: severity, event code, venue,
  instrument, state, loss as a share of the limit, time, incident code. Never keys, account ids, addresses, balances, names or
  raw error text. The channels only send; no message from outside can trade.
- **Heartbeat to an outside service** [author: that there is one; default: Healthchecks.io], because a dead machine cannot report
  itself. It is sent only after a healthy pass: fresh data, clean reconciliation, clock within limits, stops confirmed. HALTED
  with every stop in place still sends it and repeats its own alert every `[alerts] halted_repeat_hours` (24).
- **Host**: the author's Ubuntu server. [author] The docs give a systemd unit and a timer, and the equal Windows Task Scheduler
  recipe. Enabling them, user lingering and the policy for automatic updates are the author's steps.
- **The server also runs GPU jobs, and has 15 GB of memory.** The unit protects the bot's memory and lowers its chance of being
  killed when memory runs out. A 100-instrument backtest does not run there. `live_vs_sim` replays only the run's own instruments.

## 11. Broker layer

### 11.1 Types and protocol

Money and quantities are `Decimal` at this boundary and `float64` inside the engines.

```python
@dataclass(frozen=True)
class OrderRequest:
    client_id: str; instrument_id: str; side: Side
    qty: Decimal | None; quote_qty: Decimal | None          # exactly one; both None only with close_position
    type: Literal["LMT", "MKT", "STP", "STP_LMT"]; limit_price: Decimal | None
    trigger_price: Decimal | None; trigger_by: Literal["last", "mark", "index", "bid_ask"] | None
    role: Literal["entry", "exit", "protect"]; protects: str | None      # client_id of the entry it protects
    close_position: bool                                     # venue closes whatever is open
    tif: Literal["GTC", "IOC", "DAY"]
    post_only: bool; reduce_only: bool; expires_at: datetime | None; reason: str

@dataclass(frozen=True)
class OrderState:
    request: OrderRequest; status: OrderStatus; unresolved: bool
    filled_qty: Decimal; avg_price: Decimal | None; venue_order_id: str | None
    detail: str; updated_at: datetime

@dataclass(frozen=True)
class Fee:        amount: Decimal; currency: str; kind: Literal["trade", "gas", "l1", "other"]
@dataclass(frozen=True)
class Fill:       venue_trade_id: str; client_id: str | None; venue_order_id: str | None; instrument_id: str
                  side: Side; qty: Decimal; price: Decimal; fees: tuple[Fee, ...]
                  liquidity: Literal["maker", "taker", "unknown"]; ts: datetime; venue_ref: str | None   # tx hash
@dataclass(frozen=True)
class AccountEvent:
                  kind: AccountEventKind; instrument_id: str | None; ts: datetime
                  qty: Decimal | None; price: Decimal | None
                  amounts: tuple[tuple[str, Decimal], ...]; venue_ref: str | None; unexplained: bool = False
@dataclass(frozen=True)
class History[T]: items: tuple[T, ...]; complete: bool

class Broker(Protocol):
    def capabilities(self) -> Capabilities: ...
    def instruments(self) -> Mapping[str, InstrumentSpec]: ...
    def submit(self, request: OrderRequest) -> OrderState: ...      # a refusal is a state, not an exception
    def cancel(self, client_id: str) -> OrderState: ...
    def cancel_entries(self) -> list[OrderState]: ...               # own entry orders, by id; never a stop
    def order(self, client_id: str) -> OrderState | None: ...       # None: the venue said "no such order"
    def open_orders(self) -> list[OrderState]: ...
    def fills(self, since: datetime) -> History[Fill]: ...
    def account_events(self, since: datetime) -> History[AccountEvent]: ...
    def positions(self) -> list[Position]: ...                      # an absent symbol is "not reported", not zero
    def balances(self) -> list[Balance]: ...
    def account_config(self) -> AccountConfig: ...                  # margin mode, position mode, leverage, products
```

- Two implementations: `NautilusBroker` (backtest, paper, demo, live) and `KyberBroker`. `submit` returning proves nothing:
  the order may not have left yet. Only a later state does.
- `AccountEventKind`: opening, funding, interest, liquidation, adl, settlement, delisting, transfer, adjustment.
- `Capabilities`: venue, environment (`backtest`, `paper`, `demo`, `live`), order types, times in force, `post_only`,
  `reduce_only`, `quote_qty`, `short`, `stop_types`, `trigger_by`, `attached_stop`, `resting_stop`, `id_pattern`,
  `min_notional`, `lookup_by_client_id`, `id_uniqueness` (none, open, always), `account_event_kinds`, `partial_fills`,
  `human_approval`.
- `AccountConfig` also holds `legal_entity`, `country`, `custodian`, `custodian_country`, `tax_regime`, the products that the venue
  reports, and the date they were read. The user types the first five and `products_allowed` (a list of `spot`, `perp`, `future`,
  `option`) in `[accounts.<name>]`; the package never derives a tax regime.
- A flag that the venue lacks is refused locally, never dropped. A market order is sent as an IOC limit at the reference
  price plus or minus the collar wherever the venue allows it; a protective stop is a real stop-market order.
- No amend, withdraw, transfer or borrow method.
- The first connection to an account writes `opening` events: all balances and positions, shown to the operator and accepted once
  with `trade reconcile --accept-opening`. In paper the opening is `[paper] capital`. Coins in the opening belong to the user: the
  run never sells them, places no stop on them and leaves them out of `capital`; opening cash in the settlement currency can be
  used up to `capital`. Coins deposited later are the user's too. An open derivative position in the opening refuses the start. [default]
- Replaying `opening`, `fills` and `account_events` must reproduce balances and positions. A change without a cause is booked as `adjustment`, `unexplained = True`, and halts trading. The package never guesses that it was funding. No live Nautilus
  adapter reports funding payments, so an `AccountReader` of ours fetches them, and deposits and withdrawals, with
  a read-only call.

### 11.2 Order life

```text
NEW --check fails--> DENIED        NEW --journaled, sent--> SUBMITTED --> ACCEPTED --> PARTIALLY_FILLED --> FILLED
SUBMITTED --> REJECTED | PARTIALLY_FILLED | FILLED | CANCELED | EXPIRED | PENDING_CANCEL
ACCEPTED | PARTIALLY_FILLED --> PENDING_CANCEL --> CANCELED | FILLED | previous state
ACCEPTED | PARTIALLY_FILLED --> CANCELED | EXPIRED        (started by the venue)
```

SUBMITTED goes straight to EXPIRED or CANCELED for an IOC order without a fill and for a swap that was never sent or is
proven dead. `unresolved` is a flag on SUBMITTED and PENDING_CANCEL, set by a timeout, and on restart for
every intent without a final answer. Only evidence from the venue, a journaled decision of the
operator (`trade reconcile --close`) or the replacement of a stop (step 5) clears it. A late fill after CANCELED or EXPIRED is legal. An overfill is recorded and halts trading. Fills
are unique by venue, account, instrument and `venue_trade_id`.

**Submit.** (1) Quantise and check; on failure DENIED. (2) Write the intent to the journal and `fsync`; if that fails, do
not send. (3) Hand it to the executor once. The adapter must also send it once: `VenueEntry` switches off every retry of
order submissions that the adapter offers, and a fake-venue test proves it; a venue that fails this test refuses live. At
OKX `order_request_ttl_ms` is `answer_timeout_s` in milliseconds (5000), so that a late packet cannot become an order; it
does not cover stop orders. (4) Without an answer the order stays SUBMITTED and `unresolved`; Nautilus queries the venue by
`client_id` and must be set to keep it unresolved (`RETAIN_UNRESOLVED`), never to declare it rejected. (5) Found: adopt. Not
found: stay unresolved. An id is never sent twice. **Exception, role `protect`:** when the position is still open and two
readings of the open orders `stop_recheck_s` (2) apart do not show the stop, a new stop with a **new** id is journaled and
sent. It cannot open a position: it is reduce-only, or on spot it sells at most the run's own coins. Once it rests, the old
intent ends as EXPIRED with reason `superseded`; if the old stop appears later, it is cancelled by id. (6) While an order is
unresolved there is no new risk in that instrument, and its full quantity counts against the limits. (7) An order that
Nautilus still shows as `INITIALIZED`, or a cancel without any local event, `answer_timeout_s` after the hand-over means
that the order path is cut: HALTED, alert, and the process restarts. An order that is SUBMITTED without an answer is step 4,
not this.

The waits of this section and of 11.3 are keys of `[orders]`: `answer_timeout_s` (5) after which an order, a sale, a stop or
a cancel counts as unanswered, `stop_recheck_s` (2) and `stop_deadline_s` (20). A shorter time-out or deadline is stricter:
we look, and act, sooner. For the two readings a longer distance is, because a stop that is only late must not get a twin;
so 2 seconds is its lower bound. The deadline must be longer than the other two together.

`client_id` is `CQ` plus 26 hexadecimal digits, a hash of run, slot, instrument, role, child number and attempt. A stop
takes the slot of the last entry it protects. The attempt starts at 0 and rises only when the journal holds a **final** state for
the previous one, when a stop is resized, or by step 5; it is journaled before it is used, so a restart produces the same id. The form fits the strictest venue, OKX (32 letters and digits, no hyphen).

### 11.3 Safety layer

It wraps both brokers, so paper runs the same path as live. The gate sits **before** Nautilus, because its native clients,
risk engine and message bus cannot be extended from Python.

**The sealed executor.** One class of ours is the only Nautilus strategy in the process, and one factory of ours is the only way
to build a node. User strategies return `Targets`. All order and cancel methods of the executor raise, except one private path:
check, journal, `fsync`, send. The factory adds no execution algorithm, plugin or built-in strategy. This protects against
mistakes, not against hostile code in the same process; the docs say so.

**What must be true for a live order.** The factory checks these before it builds a live client, since that step reads keys:

1. `mode = "live"` in the TOML;
2. the variable `CRYPTO_QUANT_LIVE_ACCOUNT` with the **exact account id or wallet address**, from the real environment, never
   from `.env`; for a service it is set in the service definition;
3. the `--live` flag of `trade run`, or of `wallet swap`;
4. every limit and guard filled in; `"unset"` is a configuration error in demo and live, and so is `protective_stop = false`;
5. exchanges only: the installed NautilusTrader is a **final 2.x release** [author] and the exact version that this release of
   ours pins; with anything else live is refused;
6. exchanges only: the demo cycle of this venue and product passed on this machine with this Nautilus version **and this version
   of our package** (`crypto-quant test execution <venue>`). An **unattended** run is also refused while our release still labels
   the venue `experimental` (section 17);
7. exchanges only: the product is in `products` of `[execution.<venue>]` **and** in `products_allowed` of the account. The user
   types both, and every profile ships `["spot"]`. Where the venue reports permissions, the smaller set applies; where it gives no
   answer, the typed value counts and the start says that the venue did not confirm it. The two typed lists are checked here, before
   any key is read; the venue's answer is read on connect, with the environment check and before the first order. For a swap: `[execution.kyberswap]` is
   enabled with its `accept_terms`, and the chain is in `chains`;
8. for an unattended run also: `unattended = true`, at least one alert channel that passed `test alerts`, and a heartbeat.

The **demo cycle** of check 6: connect and check account and products; entry filled and its id seen at the venue; stop accepted;
process killed and restarted with the position open, nothing sent twice; stop cancelled and exit filled; a second entry whose stop
triggers; `HALT` during an open entry; ledger equal to the venue at the end. Lost answers, refused stops and a cut order path are
tested on the fake venue. `doctor` shows which venue is locked and why.

The HTTP API has no order route at all.

- **Paper by default.** [author] The shipped file says `mode = "paper"`; paper reads no key and builds no live client. `demo` is
  a simulated account held at a venue, the IBKR paper login included: it reads keys or a login, and never touches real money.
- **Dry run**: real reads, full checks, the `OrderRequest` written to the journal, no execution client built.
- **Environment check** on connect: environment and returned account id must match. Keys are passed to the client explicitly
  and the process environment is cleaned of them, because native clients read keys on their own and OKX uses one variable name
  for demo and live.
- **Limits**, all required in demo and live, in USD where they are amounts: `max_order_notional`, `max_position_notional`,
  `max_gross_notional`, `max_open_orders`, `max_orders_per_minute`, `max_daily_loss`, `max_drawdown`, `max_daily_cost`,
  `max_leverage`.
- **Limits stop new risk, never its reduction.** They apply to entries. An entry above one is DENIED with its reason
  (`order_above_limit` for the order limit); it is never cut or split silently. An order with role `exit` or `protect` is counted,
  but no limit refuses it. An `exit` is bounded by the confirmed position less unresolved exits. A `protect` order is bounded by the
  confirmed position alone and, on spot, also by the run's own free coins, so an unresolved sale never blocks a stop. Neither can
  exceed its bound or change the sign of the position. All checks of an exit run **before** its stop is cancelled, and its quantity
  is computed again **after** the confirmed cancel, from the position less every fill of the stop; at zero no exit is sent. If that
  cancel has no final answer after `stop_deadline_s` (20 s; "no such order" is not one): no exit is sent, HALTED, alert
  `position_unprotected`. The trading state still applies, and a wallet swap passes
  every rule of 12.3 in both directions. The native limit of Nautilus is a second line and is set above the position limit,
  because it would also refuse stops and exits.
- **Costs.** `max_daily_cost` counts the fees and the gas of the UTC day, approvals, revokes and failed transactions included,
  and for a swap also what it brings less than the independent price (never below 0), because the normative list of 12.3 (item 5) asks for a
  budget of the total cost. The expected cost of a new order is added and reserved before it is sent, for a swap at its
  minimum output and its highest gas. The real cost replaces it; while the order is unresolved it stays reserved. An entry
  that would cross the limit is DENIED before the money is spent. The sum is in the limit store below, so a restart does not
  reset it. Exits and stops at an exchange count and are not refused; every transaction of the wallet is, in both directions
  (12.3). Gas has a second cap for each transaction, `[execution.kyberswap] max_gas_usd` (12.3). Funding and the slippage at
  an exchange cannot be refused beforehand; they count in `max_daily_loss`, as borrowing would. [default]
- **Scope.** `max_gross_notional`, `max_daily_loss`, `max_drawdown` and `max_daily_cost` are totals over every run, every venue and
  the wallet. `max_order_notional` holds per order, `max_position_notional` per asset, and `max_open_orders`,
  `max_orders_per_minute` and `max_leverage` per account. Live runs on one machine need equal `[limits]`; a run with others
  refuses to start.
- **One limit store for all processes** of a machine: a local SQLite file in `[paths] state`. A send reserves its notional in one
  transaction; only evidence from the venue releases it. Each row carries the environment, so paper and demo never use up live
  limits. When a peer process has not reported, its exposure counts in full.
- **Shared loss.** Each run writes its P&L of the UTC day (realised, unrealised, funding, fees, gas) to the store at every
  check. A position whose run has not reported for `[guards] peer_max_age_s` (60), or that sits in the wallet, is valued
  from public quotes by the run that checks; if that fails, no new entry anywhere. When the sum reaches `max_daily_loss`,
  every run of that environment goes to HALTED by the rule of 10.1. `max_drawdown` works the same way on the fall of the
  summed P&L from its highest value since the last `trade resume` that ended a halt caused by it, so that a slow loss also
  ends. [default]
- **Margin settings**: perpetuals trade only with isolated margin and one-way position mode. The adapter reads the settings
  and refuses to trade when they differ or when leverage is above the limit; it never changes them.
- **Price collar** (`[guards] price_collar`) against a fresh reference (`reference_max_age_s`); a stale or missing reference
  denies an entry. An exit at an exchange, the close after a refused stop included, then goes as a plain market order: the
  one exception to the collar of 11.1. These two and `peer_max_age_s` can be made stricter, never looser (13.1). [author]
- **Trading state**: ACTIVE; REDUCING (cancel entries by id; only orders that shrink a position, and protective stops); HALTED
  (cancel entries, query, and restore the stop invariant: place a missing stop, replace one that is too small, cancel a surplus
  one). HALTED and REDUCING are journaled with their cause and survive a restart; only
  `trade resume` by the operator raises a journaled state.
- **What each state may send.** This table is normative; where a sentence elsewhere says something else, the table wins.

| State or phase | New entry | Exit | Stop: place a missing one, replace one that is too small, cancel a surplus one | Cancel own entries | Ends by |
|---|---|---|---|---|---|
| ACTIVE | yes | yes | yes | yes | |
| REDUCING | no | yes | yes | all, on entering | `trade resume <name>` |
| HALTED | no | **no** | yes [author: a missing one; default: the other two] | all, on entering | `trade resume <name>`; with a `HALT` file, `trade resume --all` |
| start, until reconciled | no | no | yes | only those of an instrument whose stop fired; all, when the journaled state is REDUCING or HALTED | the journaled state; HALTED after a disagreement, an unsettled intent or `never`; an open flatten continues |
| `STOP` file, not yet confirmed | no | no | yes | all | confirmation journaled, the process exits; later `trade resume <name>` |
| flatten | no | yes | yes | all | HALTED, with the `HALT` file; with `--run <name>`, HALTED without it |

  A wallet swap is an entry when it buys anything but USDC and an exit when it sells into USDC; the operator's click is needed in
  every case, and no state ever sends one by itself.
- **Ending a halt.** `trade resume <name>` raises one run and is refused while a `HALT` file exists. `trade resume --all` lists every
  halted run and the cause, asks for a typed confirmation, removes the file and raises them. Neither works while the loss of the day
  is still at or above `max_daily_loss`: that halt lasts at least until 00:00 UTC. [default]
- **Kill switch**: a `HALT` file and `crypto-quant trade halt`, checked before every send and polled every `[orders]
  halt_poll_s` (1). It halts all environments. The file lives in `[paths] state`, where each run registers at its start.
  `trade halt` prints that folder, waits up to `[orders] halt_wait_s` (5) and lists every run that confirmed HALTED; it
  exits with code 1 when a registered run did not confirm, or when none is registered. An error while checking means HALTED.
  It cancels entries and keeps positions.
- **`trade halt --flatten`** is the way to ask for more. Like `trade halt` it covers every run of the machine, or one with `--run
  <name>`. It closes positions at exchanges. Coins in the wallet are only listed: `wallet swap` refuses to sell them while the
  run or the machine is halted, and the command says so; the user sells them outside the package or after the resume. It runs only in a terminal, shows the positions and asks for a typed
  confirmation. That confirmation is journaled and puts each run it names in REDUCING, also from HALTED. Until the flatten ends, the
  `HALT` file, the `STOP` file and a breached loss limit do not block its exits and stops; they still block every entry. This is
  the only exception to the kill switch and to the rule that only `trade resume` raises a state. The live process of the run
  executes it; when there is none, the command takes the account lock, reconciles first and executes it itself. Each position is
  closed by the exit rule below, and the run ends in HALTED with the `HALT` file written (with `--run`, in HALTED without the file). It sends exits and stops only. Without `--run` the file is written before the first exit. The flatten is
  journaled as open until each position is closed or journaled as not closable (below the venue minimum, refused, or unresolved);
  such a position keeps or gets its stop where one is possible, is listed with an alert, and the command exits with code 1. After
  a restart an open flatten continues once reconciliation ends, and `trade resume` is refused while one is open. [default]
- **An order at the venue that the journal does not know** halts trading and is reported, never cancelled. Use a sub-account
  where nobody trades by hand.
- **Periodic checks** of open orders and positions are switched on (Nautilus leaves them off); the factory refuses a missing
  interval.
- The venues' own dead-man timers stay off where they would cancel the stops too.
- **Keys**: read and trade only, withdrawal, transfer and borrowing off, IP allowlist. Secrets are wrapped in a type whose
  `repr` is masked, and are removed from error text before anything is logged.
- **Journal**: append-only JSONL per day and environment: intent, answer, state change, fill, cancel, check result,
  configuration hash, library versions.

**Protective stops.** `VenueEntry.protect` names the method. The invariant has two sides and is checked after every fill and at
every reconciliation: resting stops cover the whole position, and **our resting stops never exceed it**, except while one stop
replaces another. A surplus stop of ours is cancelled by id. No new entry in an instrument before the cancel of its old stop is
confirmed.

| Venue, product | Method | Window without a stop |
|---|---|---|
| Binance, OKX, Bybit: spot | one stop on the **last** price for the whole holding, renewed after each fill | from fill to acceptance, while it is renewed, and during an exit |
| Hyperliquid, Deribit: perpetual | reduce-only stop on mark for the whole position, sent by our process and renewed after each fill | from fill to acceptance |
| IBKR (demo): dated future | stop attached to the entry as a child order; the adapter refuses reduce-only, so the stop is cancelled before an exit | none by design; during an exit |
| KyberSwap: token | none possible: no order rests on chain and each sale needs a click | the whole holding time |
| paper | trigger `bid_ask`: a stop on mark is accepted by the sandbox and never fires | as simulated |

- **Price of the stop**: the average entry price of the open position times (1 - distance) for a long and (1 + distance) for a
  short. It changes only when an entry changes the quantity, and it does not trail. [default] The distance comes from
  `Targets.stops`, else from `[guards] stop_distance`. An entry whose distance is not above 0, or is above `max_stop_distance`, is
  DENIED `stop_distance_out_of_range`.
- **After a stop fires**, resting and scheduled entries of that instrument are cancelled by id in every state, and the instrument is
  `stopped_out`: no entry until the strategy has given 0 or the opposite sign once, or the operator clears it with `trade resume
  <name> --instrument <id>`, which changes nothing else: no trading state, no `STOP` file, no drawdown reference. The state is journaled and works the same in the event backtest, paper, demo and
  live. [default] The panel engine has no stops, so the reference for a live run is `simulate` with the same stops.
- **Resize.** There is one stop per holding, because venues limit their number (five per symbol at Binance). Where the venue
  allows it **and the stop is reduce-only**, the new stop is accepted before the old one is cancelled by id. On spot, at every
  venue, whether or not a stop locks the coins: cancel, confirm, place. Fills that arrive meanwhile go into the next resize.
- **Exit on a perpetual**: the stop stays until the exit has filled, and is then cancelled.
- **Exit on spot**: cancel the stop, wait for the confirmed cancel, sell. The order is the same at every venue. A Nautilus cash
  account denies the sale while the stop rests; OKX does not freeze the coins, so a stop left behind could sell coins of a later
  entry; for Binance it is not documented, and the demo cycle records it.
- **A spot sale without an answer after `answer_timeout_s`**: query the order and the **free balance**. A sale that still
  rests is cancelled by id first. Then the **run's own coins** decide: the free balance less the user's coins of that asset
  (opening and later deposits), never below 0 and never above the run's holding before the sale. Own coins that are free get
  a new stop at once, sized to them, even while the sale is unresolved; own coins that are gone mean that the sale filled,
  and the fill is fetched. The sale is never sent twice. A late fill is booked, and a stop left without coins is cancelled
  by id. The same rule holds at a restart.
- **Spot holdings come from our ledger checked against the wallet**: after a restart Nautilus can report no position while the
  coins are there.
- The stop is sized from the run's own coins after fees, and its **own** price times quantity must reach the venue minimum; otherwise the
  entry is refused (`position_below_stop_minimum`).
- **Below that minimum after all.** When a partial fill or a rounded exit leaves a holding whose stop would be too small, the
  holding is marked `position_below_stop_minimum`: one alert, the value counts in the limits and shows in `trade status`, no order
  is sent for it, no forced close and no REDUCING. No new entry in that instrument unless it lifts the holding above the minimum;
  then the stop is placed at once. The next exit takes the rest along. This is the only exception at an exchange to the rule
  of 10.1.
- **A stop that the venue refuses**: read the open orders first. If another stop of ours covers the position, it protects and
  nothing is closed. If a sale of that holding is unresolved, no second sale is sent: HALTED, and `position_unprotected` repeats by
  the rule of 10.1. Otherwise close the position and go to REDUCING.
- **A sent stop without an answer after `answer_timeout_s`** is not a refusal: query it by `client_id` and read the open
  orders. Resting: it protects. Refused: as above. Absent in two readings while the position is open: send a new stop (11.2,
  step 5). No stop confirmed `stop_deadline_s` after the fill: cancel every stop id of the position, wait for the confirmed
  cancels, close and go to REDUCING ("no such order" is not a confirmed cancel). If the venue does not answer the cancels
  either: HALTED and alert, nothing is sold.
- Step 7 of 11.2 goes before these rules, and in HALTED the rule of 10.1 replaces every close.
- **Wallet holdings.** The stop invariant, the restart repair and the rule for a refused stop apply only where
  `resting_stop = True`. `wallet swap` says before the click, on the page and in the terminal, that the bought coin will have no
  stop (USDC excepted). `max_position_notional` bounds the holding, which counts in the gross limit and the loss limits. While a
  run is active on that machine, a fall of `stop_distance` below the average price raises one alert; nothing is sold and no state
  changes. [default]
- An emulated stop (held in our process) never counts as protection.
- A stop is not a guaranteed price: a gap can pass it, and the loss can exceed the daily limit.

**Restart.** Until reconciliation ends the process acts under the row "start, until reconciled" of the table. This is a phase of the start and not a trading
state: it is never journaled as one, so a second kill in it changes nothing. Steps: load the journal; query open orders, fills
with an overlap, positions, balances, open orders again; match by client id, then venue id; apply unseen fills; compare the ledger
with the venue; place missing stops. Then the journaled state applies by the rule of 10.1 and `resume_after_restart`; a disagreement, an
intent that is still unresolved, or `never`, journals HALTED.

### 11.4 Venues

```python
@dataclass(frozen=True)
class VenueEntry:
    name: str
    data_factory: ...; exec_factory: ... | None      # Nautilus factory and config; None: data and paper only
    capabilities: Capabilities
    protect: ProtectionPlan                          # after_fill, attached, close_position
    account: AccountReader                           # settings, funding records, server time; read-only
    quirks: Mapping[str, object]
```

| Venue | Release | Live products | Tested without money by |
|---|---|---|---|
| backtest | M2 | | known answers of section 14 |
| paper (Nautilus sandbox, live public data) | M4 | | same decisions as the backtest; our ledger adds funding and liquidation, which the sandbox lacks |
| **Binance** | 0.2 | spot | fake venue offline; spot cycle on the spot testnet or demo |
| **OKX** | 0.2 | spot | fake venue offline; cycle on the demo account |
| **IBKR**: CME crypto futures | 0.2 | none: **live is refused** | fake client; the user's IBKR paper login, which runs as `mode = "demo"` |
| **KyberSwap**: Base, then Polygon | 0.2 | swaps | synthetic payloads (section 12); a local fork, marker `fork` (section 14) |
| **Bybit** | 0.2.1 | spot | testnet or demo |
| **Hyperliquid** | 0.2.2 | linear perpetuals [author] | testnet, which needs a prior real deposit |
| **Deribit** | 0.2.3 | linear USDC perpetuals [author: live; default: which product] | testnet |

- **Products follow the account, not the venue.** Binance states that it does not offer derivatives to residents of Brazil, OKX
  and Bybit that they may restrict them. So 0.2 has a live
  protection plan only for spot at these three. A live perpetual there is refused for every user until a later spec adds one;
  backtest, paper and demo have it. Hyperliquid and Deribit
  do not name Brazil as restricted; no Brazilian authorisation was found; the author accepts that risk. This is not legal
  advice, and the README says that each user must check their own country.
- **Real orders at exchanges wait for NautilusTrader 2.0.0 final** [author], which has no date. Release 0.2 therefore ships
  exchange trading complete for backtest, paper and demo, with live locked by check 5. When 2.0.0 is out, a patch release moves
  the pin, passes the upgrade gate and the demo cycles, and unlocks it. KyberSwap does not depend on this.
- **IBKR has no live trading in 0.2** [default], for reasons that hold for every user: its adapter refuses reduce-only orders, the
  retry table of Nautilus does not cover it, no account was ever tested, and its gateway needs a manual login about once a week.
  Live needs its own short spec. For the author nothing is lost: one micro bitcoin contract (about 4,800 USD) does not fit their
  limits.
- **Hyperliquid**: only an agent key, which trades and cannot withdraw; the adapter supports it. Builder attribution is switched
  off, because it needs a signature of the master key. Its scheduled cancel is not used: it would remove the stops.
- **Small orders.** With 25 USD per order, bitcoin perpetuals fit at Hyperliquid and Deribit; every Binance spot pair against
  USDT or USDC accepts such an order and a stop.
- Coin-margined contracts, dated futures and options are research-only in 0.2, except the CME crypto futures of IBKR in demo.
- Assets that a venue removed for the user's country are listed in `[accounts.<name>] denied_assets` and never bought.

## 12. Self-custody: MetaMask and KyberSwap

Decided by the author: the user's own MetaMask wallet, KyberSwap, Base and Polygon first, interfaces for more. The local page,
the guard and its thresholds, exact approvals and the switch of 12.5 are my design. A swap uses the same gate, journal and limit
store as the exchanges. It is never unattended: each transaction needs a person at MetaMask.

### 12.1 Parts

```python
class SwapQuoter(Protocol):
    def quote(self, chain: Chain, sell: Token, buy: Token, amount: int) -> SwapQuote: ...
    def build(self, quote: SwapQuote, sender: str, recipient: str, slippage_bps: int, deadline: int) -> SwapCall: ...

class SwapDesk(Protocol):                       # implemented once, in the core; owns every check and the journal
    def connect(self, address: str, chain_id: int) -> Connected | Denied: ...
    def approval(self) -> Offer | None | Denied: ...        # None: the allowance is already right
    def quote(self) -> Offer | Denied: ...                  # decoded summary, expiry, one-time release token
    def release(self, token: str, address: str, chain_id: int) -> UnsignedTx | Denied: ...   # the wallet's values now
    def report(self, token: str, result: TxHash | Refused | Unknown) -> None: ...

class Signer(Protocol):                         # one per wallet; only user interface, no decision
    def run(self, desk: SwapDesk) -> None: ...              # returns when the session ends
```

`KyberBroker.submit` creates the desk for one intent and passes it to the signer. The desk outlives the page: the order state
comes from the journal and the chain, never from the signer. A new wallet writes `run` only, so it cannot weaken a check.


- `KyberQuoter`: the public API V1 (`GET /{chain}/api/v1/routes`, then `POST /{chain}/api/v1/route/build`). The
  `routeSummary` is posted back unchanged. `slippageTolerance` is always sent, since leaving it out means zero tolerance.
  KyberSwap calls the address without a key its previous one and asks new projects to request a key by e-mail. The quoter serves
  both: with a key in the variable that `[execution.kyberswap] api_key_env` names it uses the keyed address, without one the
  public address. [author]
- `TxGuard`: a pure function `(intent, call, reference, chain state) -> Approved | Denied(reasons)`.
- `MetaMaskPage`: the first `Signer`, a short-lived local page started by the CLI, separate from the HTTP API. Its routes map
  one to one to the methods of the desk.
- `ChainReader`: read-only `web3`: balances, allowance, `eth_call`, receipts, logs. The package imports no signing or raw
  broadcast function, and a static test proves it.
- `chains.toml`: the facts of each chain: id, router, executor and code hashes, token pins `(address, decimals,
  price_asset)`, `poa`, `public_mempool`. First entries: Base (8453) and Polygon (137). [author] What is a choice stands in
  `[chains.<name>]` of the configuration: maximum notional, the two RPC addresses, confirmation time.

### 12.2 Flow

1. **Connect first.** The CLI checks limits, HALT and pins, journals the intent and opens the page. The user picks the wallet
   and connects. No quote exists yet, so nothing can go stale.
2. **Approval**, only if the allowance is too small: the **exact** amount, as its own journaled transaction and its own click.
   The desk waits until the new allowance is visible on chain. An allowance above the trade amount stops the flow and offers
   to reduce it.
3. **Quote.** The user presses "Get quote". In this order the desk reads the allowance and balance again, quotes and builds,
   fetches the independent price, runs `TxGuard`, simulates with `eth_call` and estimates gas. The page shows the decoded
   swap with a countdown of `quote_max_age_s` (15) and, for a buy of anything but USDC, the sentence that this coin will
   have no stop.
4. **Refresh.** After the countdown the button becomes "Refresh quote", which repeats **all** of step 3. Each offer has its own
   release token and voids the previous one.
5. **Send.** On the click the desk checks the quote age and HALT again, and fetches the independent price again when it is
   older than `max_age` of its source, repeating the price check. It compares the wallet's current account and network with
   the intent; a difference is DENIED and voids the offer. Under a lock per account that works across processes, it checks
   again that no other transaction is handed out and unresolved and that the limits hold, writes `HANDED_OUT` with the
   account nonce to disk, and **then** releases the transaction, which carries `from` and `chainId`. An approval is released
   the same way. MetaMask asks the user and broadcasts. Time spent in the MetaMask window is bounded by the deadline
   (`deadline_s`, 180) and the minimum output, not by the quote age. After a release no refresh is possible until it is
   resolved.
6. The returned hash is only a hint. The order is FILLED when the chain shows the same recipient, data and value, a success
   receipt and a matching `Swapped` event, after the chain's confirmation time.
7. A lost hash is found by the route id in the router's `ClientData` event, or by nonce. The order is EXPIRED only when a
   finalized block is past the deadline and neither shows it. Until then no other order may start.
8. `Refused` and `Unknown` from the page are journaled as claims; for a released swap only steps 6 and 7 end the order. So after
   a real refusal the next swap waits for finality: seconds on Polygon, about 16 to 23 minutes on Base.
9. **An approval has no deadline.** Once released it stays unresolved until it is mined, its nonce is used by another
   transaction, or the operator acknowledges it (`wallet allowance --acknowledge`). After a restart or an abandoned swap the allowance is read again and a
   revoke is offered.

**Independent price**, in USDC, the currency of the swap:

1. Asset price: median of the pair against USDC at the exchanges of `[data] swap_price_sources` (Binance, OKX and Bybit). At
   least `min_price_sources` (2) must be fresh (`price_max_age_s`, 10 s) and agree within `max_source_gap_bps` (50). Each
   pinned token names its `price_asset`. In 0.2 the pins are native ETH, WETH and USDC on Base, and native POL, WPOL and
   USDC on Polygon; WETH on Base is priced as ETH and WPOL as POL, because the wrapper redeems one to one. A bridged, staked
   or custodial token (WETH on Polygon, wrapped bitcoin) has no `price_asset` and is DENIED `no_independent_price` until a
   price source of its own is registered. [default]
2. Dollar check of USDC: Bitstamp USDC/USD (`[providers.bitstamp] max_age_s`, 10 s) **and** the Chainlink USDC/USD feed on
   Polygon (its own `max_age`, `[providers.chainlink] max_age_s`, 60 s), used for swaps on both chains; the feed on Base
   changes too rarely. Both must be fresh, agree within `max_source_gap_bps`, and lie within `[guards] max_usdc_gap_bps`
   (100) of one dollar.

Keys without a table in 12.2 to 12.4 are in `[execution.kyberswap]`; the table of another quoter has the same ones with the
same bounds. The two lists of `[data]` hold no name twice. A swap needs two different sources in each check, also when a list
names fewer, and of a USDC/USD source that a plugin brings the core accepts no quote older than 60 s, the longest age here.

Anything missing or outside is DENIED. Kraken is not used. [author] The Chainlink terms ban automated means "not provided by us"
and license the use of its "designated public interfaces"; its documentation shows this same read from Python. I read that as
allowed for one live read that is not stored. If the author or a later reading disagrees, the source goes and swaps stay denied
until another is registered.

**Paper** uses routes only, with the same guard on tokens, price and size, and needs no wallet. It fills at the worse of the
quote and a second quote taken after a chosen delay, adds gas, and never calls `build`, which can consume live market-maker
quotes. It needs the switch of 12.5 like any other request.

Every transaction, approval or swap, needs the user's own confirmation in MetaMask. That is a property of the design, not a
defect: the wallet stays in the user's hands. In the broker
protocol this gives `partial_fills = False`, `human_approval = True`, `lookup_by_client_id = False`; a limit price becomes the
minimum output that the chain enforces. A revert is REJECTED and its gas is booked as a cost.

### 12.3 What the guard refuses

All rules fail closed, and each has its own reason code. The normative text is section 6 of the
[self-custody note](../../research/2026-12-24-ext-self-custody-kyberswap.md). In short:

- another chain, account, router (only V2 `0x6131B5fae19EA4f9D964eAc0408E4408b66337b5`), executor or code hash;
- a token that is not pinned by address, such as bridged USDC on Polygon, which has the same symbol and decimals;
- a call that does not decode to the intent: selector, tokens, amount, own address as recipient, value, no fee receivers, no
  permit, flags equal to 512, and identical bytes when encoded again;
- a minimum output below `amount * independent price * (1 - max_shortfall_bps / 10000)` (100);
- slippage above `max_slippage_bps` (100; `slippage_bps` is 50), a reference older than its `max_age` in 12.2, a quote older
  than `quote_max_age_s` at the click, a deadline beyond `deadline_s` (the reference age is measured when the guard runs, at
  the quote and at the click);
- a failed simulation, too little native coin for gas, or a trade above `[chains.<name>] max_notional_usd` (100,000 USD on
  Polygon; on Base only the user can give it, and paper has none until then) or the daily cost budget (`[limits]
  max_daily_cost`, 11.3);
- gas above `max_gas_usd`. What counts is the gas limit, the estimate times `gas_limit_factor` (1.2), times the highest fee per
  unit, plus the L1 fee where the chain takes one, in USD at the independent price. The released transaction carries both
  numbers, so the cap holds before the money is spent; if the user raises them in MetaMask, the cap no longer holds, and the
  real cost is booked. It covers approvals and revokes too. 0 lets no transaction out; it ships as `"unset"`, since only the user can
  give it: paper only reports the gas, and live is refused.

### 12.4 Page security

New random port per session, bound to 127.0.0.1 with exclusive use; exact `Host` with port; `Origin` and `Sec-Fetch-Site`
checked on POST; a 256-bit session token in the URL fragment, single use, `link_max_age_s` (60) to open the page, then
exchanged for a new 256-bit secret that lives in page memory for `session_max_minutes` (10), travels in a header on every
request, is compared in constant time and is never a cookie; strict content policy with no third-party code; text written
with `textContent`; wallet chosen through EIP-6963. The docs ask for a separate browser profile that holds only MetaMask,
and a wallet that holds only trading money. Local malware is out of scope; the wallet's own screen is the last defence.

### 12.5 KyberSwap terms

The terms of 2026-09-01 prohibit third-party applications and automated access without written consent, and in another clause
offer the public API without a separate agreement. The two do not fit together, and calling the contracts directly does not
avoid the clause. The author uses the public API now, at their own risk. [author] For the public package:

- KyberSwap is **off** in the shipped TOML, paper quotes included. Turning it on needs `[execution.kyberswap] enabled = true` and
  `accept_terms = "<date>"`, written by the user;
- `init`, the README and the wallet guide state the conflict in plain words before that;
- the adapter is developed on synthetic payloads, and no recorded quote enters the repository;
- another aggregator can be registered behind `SwapQuoter`.

### 12.6 Where the wallet command runs

The robot and its limit store live on the server; MetaMask lives in the browser of the user's PC. Two machines cannot share
the local limit store, so `wallet swap` runs **on the machine that holds the store**, and the page reaches the PC through an
SSH tunnel. The command picks a new random port for every session, prints `ssh -N -L 127.0.0.1:<port>:127.0.0.1:<port>
<server>`, and waits. The user opens the tunnel and presses Enter; only then is the link made and its `link_max_age_s`
start. The page still sees `127.0.0.1` and the exact port. There is no option for a fixed port, because a service worker
left on it by another program could replace our page. At the end the page tries `wallet_revokePermissions` and the command
reminds the user to close the tunnel. Nothing listens on the network. If the user runs it on the PC instead, that machine
has its own limits, and the command says that they do not add up with the server's. [default]

The lock against a second swap is local too. Neither chain endpoint shows a swap that was handed out elsewhere and still
waits in MetaMask, so **every** `wallet swap` session asks the operator to confirm in the terminal that no swap of this
address is open on another machine or was confirmed there in the last 180 s, the longest deadline that any machine can have;
the answer is journaled. In addition, before each release the desk compares the account nonce on both RPC endpoints with the
last one in its journal. A nonce that the journal does not explain, a pending transaction, or a journal that has never seen
this address is DENIED `foreign_transaction` until the operator confirms in the terminal that no swap is open anywhere else;
the confirmation is journaled. One address should trade from one machine, and the wallet guide says so. The tunnel is not
tested yet; it is a gate of M5b.

## 13. Interfaces

### 13.1 The configuration file

**[author]**: the file always exists and holds the defaults; missing or unknown key is an error; three profiles; no secret in the
file; the tables `mode`, `data`, `providers`, `execution`, `limits`, `guards`, `runner`, `alerts` and `pipelines`. **[default]**: every
other table and key below, above all `accounts`, `runs`, `decision`, `backtest`, `paper`, `heartbeat` and the numbers in `guards`.
**[author, 2026-12-25]**: every operational value, spending caps included, is in this file; six guards have a bound at their
shipped value; the tables `[providers.okx]` and `[fees.<venue>]`.

**A TOML file always exists and its values are the defaults.** The package holds no second set of defaults in code.

- Search order: `--config` or the `config` argument, `CRYPTO_QUANT_CONFIG`, `./config.toml`.
- No file: in a terminal, any command offers to run `init`; in a script, a service or the SDK, `ConfigMissingError` with the
  command to run.
- **Tables.** A table named after something that can be added (`[providers.<name>]`, `[execution.<name>]`, `[chains.<name>]`,
  `[accounts.<name>]`, `[runs.<name>]`, `[pipelines.<name>]`, `[fees.<venue>]`) may be absent. The file then does not know
  that name; using it is an error that names the missing table, and `doctor` offers to add it, switched off. Every other
  table must be present, and a present table is complete. A provider that comes from a plugin declares the keys of its own
  table (`ProviderEntry.keys`), so that they are checked too.
- **Own fees.** `[fees.<venue>]` is for a user who does not pay the published rates of `instruments.toml`: `spot_maker_bps`,
  `spot_taker_bps`, `perp_maker_bps` and `perp_taker_bps`, in basis points, below 0 when the venue pays. No profile ships it.
  [author] It is read when `[backtest] fees = "own"`, and a venue without its table is then an error that names it. Before an
  order, `max_daily_cost` counts the higher of the published and the own rate, so the table never widens that limit. [default]
- Relative paths start at the folder of the TOML file, never at the working folder. Demo and live refuse a relative `state`, and
  `doctor` warns when `state` differs from the shipped value, because two stores do not add up.
- **Every operational value has a key**, and its default stands in the shipped file and nowhere in the code. [author;
  default: where the line is] The line: a value is operational when somebody who runs the package could want to change it
  for money, risk, pace, time, size, retention or place; it is not when it is a formula or convention (a year of 365 days),
  a schema, a fact of a venue, a contract or a law, a name of a column, an exit code, or an internal without effect on
  result, cost or risk.
- **Safety values have a bound in the schema**: what was fixed before, or had no key, and protects money, and six guards that
  a very large number would have switched off. These are `[orders]` (but `halt_wait_s`, a waiting time with a plain range),
  `[guards] max_stop_distance`, `max_usdc_gap_bps`, `live_vs_sim_max_age_h` and the six, which are `price_collar`,
  `reference_max_age_s`, `clock_warn_ms`, `clock_block_ms`, `clock_max_age_min` and `peer_max_age_s` [author, 2026-12-25],
  the two times of `[alerts]`, the age of a Bitstamp or Chainlink quote, the least number of price sources, and the checks,
  the page and the maximum of a swap. A user can make them stricter, never looser than the value approved here, which is also
  the shipped one unless the comment says otherwise. The comment of the key names the bound and `config show` prints it.
  `doctor` explains such a key, adds a missing one with the shipped value and never changes one. No option, environment
  variable, plugin or strategy can loosen one, and an absent table or a file of an older version is an error, never "no
  limit". The other keys of `[guards]` follow the rule that their comment names. [default]
- **Spending caps** are USD, and 0 means that nothing may be spent. Data: `max_cost_usd` and `max_month_usd` of each
  provider that charges per request and `[data] max_paid_month_usd` for all, shipped as 0 (7.2). Execution: `[limits]
  max_daily_cost` for the costs of a day and `[execution.kyberswap] max_gas_usd` for one transaction, `"unset"` until the user
  gives them (11.3, 12.3); who does not swap writes 0 or leaves the table out. Each is checked before the money is spent. The
  sums are in the limit store, for all processes of the machine, and survive a restart.
- **A wait that a venue asks for is held for `[http] max_hold_s` (86400) at most.** A longer `Retry-After` is held for this time only: an
  absurd value would otherwise shut a source off until the process ends. It is not below `max_wait_s`, the longest wait that
  a call still waits for. [default]
- **An option may replace a value for one call**, inside the same bounds, and the result records the value that was used.
  For a limit, a guard or a cap it can only be stricter than the file.
- A value that this document names without a number gets its key, default and bound in the plan of its milestone, by the
  same rules, and one that protects money gets a safety bound: the no-trade band of the planner; spread, mode, leverage and
  margin rule of a backtest, the fees of a user who does not pay those of `instruments.toml`, the memory above which
  `simulate` asks for `--yes`; the target and largest exposure of the volatility target, and the levels, windows, weights,
  caps, replicates and hurdle of section 9; what counts as "fresh" and as "far" in 6.1 and 6.4; the share recovered from a
  frozen venue and the caps of 8.4; the pace and method of the order schedule; the intervals of the periodic checks and how
  far they look back, the monitors, the clock and the heartbeat; how long `trade stop` waits, and the memory that the
  printed service unit protects; and, in the wallet, the delay of the second paper quote, the reserve of native coin, and
  the RPC addresses and confirmation time of each chain.
- Each milestone adds the tables of its own features, raises `config_version` and ships the step for `doctor`. A shipped profile
  holds only the tables of features that exist in that release.
- **A missing key is an error, an unknown key is an error**, a wrong type is an error. The message names file, line, key and the
  closest known key, and points to `doctor`.
- `config_version` tells `doctor` how to bring an older file up to date.
- Pure research functions take arguments and need no file; the command or service that calls them reads the value from it.
  Everything that fetches, stores, simulates with costs or trades does.
- Results and journals record the hash of the configuration they used.

Three profiles ship in the package; `init` starts from one of them:

| Profile | For | Content |
|---|---|---|
| **`paper-free.toml`** | the default | `mode = "paper"`, free sources whose terms raise no question, no key, no account |
| `research-paid.toml` | research with paid data | the same, plus the tables of the paid connectors, off until the key and `accept_terms` are there |
| `live-guarded.toml` | live trading | every limit and guard present as `"unset"`, so it cannot run before the user fills it |

An extract of `paper-free.toml` (left out: the variable names of the alert channels, and the tables and keys that a later plan adds);
the full schema with one line of explanation per key is generated into the docs:

```toml
config_version = 1
mode = "paper"                          # paper | demo | live

[paths]
store = "data/store"
journal = "data/journal"
state = "~/.crypto-quant/state"         # limit store, HALT, STOP, trading state; one per user and machine
extra_stores = []                       # read-only copies, for example from the recording machine

[compute]
device = "cpu"                          # cpu | cuda
n_jobs = 1
seed = 20260101

[http]                                  # every request that we send ourselves; a venue that allows less gets less
requests_per_second = 5                 # to one provider; 0.1 to 20
connect_timeout_s = 5                   # seconds, also for the TLS handshake and for each sending; 1 to 60
read_timeout_s = 60                     # seconds without a byte; 1 to 300
request_max_s = 300                     # seconds for one try in all; longer than read_timeout_s, up to 3600
max_body_mb = 256                       # MiB of one answer; 1 to 2048
retries = 3                             # further tries after a server error or a broken connection; 0 to 10
backoff_s = 1                           # seconds before the first of them, doubled for each next one, up to max_wait_s; 0.1 to 60
rate_limit_wait_s = 10                  # seconds after a 429 or 418 that does not say how long; 1 to 600, not above max_wait_s
rate_limit_tries = 5                    # calls that end in a 429 or 418; 1 to 10
max_wait_s = 120                        # seconds; when a venue asks for a longer wait, it is a gap at once; 1 to 3600
max_hold_s = 86400                      # seconds; the longest time that such a wait is held; not below max_wait_s, up to 604800
clock_warn_s = 60                       # seconds between our clock and the one in an answer before a warning; 1 to 3600

[data]                                  # first source, then fallbacks; two sources are never spliced
bars = ["binance", "bybit"]
funding = ["binance", "bybit"]
options = []
macro = ["nyfed", "treasury", "ecb", "cftc", "bcb"]
usdc_usd = 1.0                          # assumed in backtest, paper and demo; live reads a quote
usdc_usd_sources = ["bitstamp", "chainlink"]   # live: a swap needs both, an exchange account one
swap_price_sources = ["binance", "okx", "bybit"]   # coin against USDC, for the price check of a swap; two or more different names
max_paid_month_usd = 0                  # USD in a calendar month (UTC), all paid providers together; 0 = spend nothing

[quality]
funding_offset_s = 60                   # seconds between the venue's stamp and the schedule before a flag; 0 to 3600
reference_venues = 2                    # fresh venues in the median that a bar is compared with; at least 2

[providers.binance]
enabled = true

[providers.bybit]
enabled = true
forbidden_wait_minutes = 10             # after a 403, which may be its rate limit; at least 10

[providers.deribit]
enabled = false
accept_terms = ""                       # the date on which YOU accepted them; no tool fills this

[providers.okx]                         # public data of OKX, used by name only (7.2)
enabled = false
accept_terms = ""                       # as above; it stays off if its terms forbid automated access

[providers.bitstamp]
enabled = false
accept_terms = ""
max_age_s = 10                          # seconds since the quote; at most 10

[providers.chainlink]
enabled = false
accept_terms = ""
max_age_s = 60                          # seconds since the feed changed; at most 60

[providers.csv]
enabled = false
folder = ""                             # where the files lie that you bought or downloaded by hand

[recorder]
items = []                              # option_chain, option_trades, instruments, status, margin_tiers
option_assets = ["BTC", "ETH"]          # coins whose options are recorded
option_settlements = ["coin", "usdc"]   # coin, usdc; one or both: which of these options; what is not recorded is lost
min_free_gb = 5                         # GB; below it nothing is recorded or fetched; at least 0
heartbeat_url_env = ""
option_chain_every_h = 1                # hours; 1, 2, 3, 4, 6, 8, 12 or 24, counted from 00:00 UTC
option_trades_every_h = 12              # hours; at most 12, or the main host of Deribit loses some
instruments_every_h = 24                # hours; as option_chain_every_h
status_every_h = 1                      # hours; as option_chain_every_h
margin_tiers_every_h = 24               # hours; as option_chain_every_h
read_back_days = 7                      # days read again after a stop; what is older is a gap; at least 1
first_read_h = 24                       # hours of trades that a first run takes; 1 to 24
estimate_days = 7                       # days that `data fetch` loads before it says how much the rest needs; at least 1
start_minute = 2                        # minute of the hour in the timer that `schedule` prints; 0 to 59

[paper]
capital = 10000
currency = "USDT"

[decision]                              # the same in backtest, paper, demo and live
time = "00:00"                          # UTC
latency_minutes = 15                    # minutes from the slot to the order; 0 to 1440
max_late_hours = 6                      # hours after which a slot is no longer decided; 0 to 23

[backtest]
fill_bar = "5m"
volume_share = 0.05                     # share of a bar's volume that our orders may take; above 0, up to 1
delisting_spot_return = -0.50           # fraction; -1 to 0
impact_coefficient = 0.9                # c of 8.3; 0 to 10
fees = "published"                      # published | own: own reads [fees.<venue>], which you add

[stress]
adl_shares = [0.25, 0.50, 1.00]         # shares of the winning legs that a venue closes; above 0, up to 1
outage_hours = [1, 4, 14]               # hours without a venue; above 0

[validation]
cpcv_groups = 10                        # N; 3 to 50
cpcv_test_groups = 2                    # k; from 1, below cpcv_groups
block_days = 1                          # days in a block of the bootstrap; at least 1

[trend]
horizons_days = [14, 28, 56, 112]       # days, rising; 2 to 1000
half_life_days = 20                     # days, of the EWMA volatility; 1 to 1000
long_only = true

[carry]
forecast_lags = 3                       # order of the autoregression of funding; 1 to 20

[volatility]
bar = "5m"                              # bars of the realised measures; an interval that a provider serves
target_decays = [0.94, 0.97]            # the larger of these EWMA volatilities counts; above 0, below 1
target_band = 0.05                      # change of exposure below which nothing is traded; 0 to 1
target_lag_days = 1                     # days between data and exposure; at least 1, 0 would look ahead

[index]
members = 20                            # coins; at least 1
enter_rank = 15                         # a coin enters at this rank or better; at most members
leave_rank = 25                         # a member leaves below this rank; at least members

[factors]
momentum_weeks = [1, 2, 3, 4]           # weeks; 1 to 52

[portfolio]
band_points = 0.05                      # change of weight below which nothing is traded; 0 to 1
band_relative = 0.10                    # the same as a share of the weight; 0 to 1

[accounts.binance]
country = ""                            # typed by you; needed for records and live
legal_entity = ""
custodian = ""
custodian_country = ""
tax_regime = ""
products_allowed = ["spot"]             # what this account may trade
denied_assets = []

[runs.trend]
strategy = "trend"
venue = "binance"
account = "binance"
instruments = ["binance:spot:BTCUSDT", "binance:spot:ETHUSDT"]   # full instrument_id (6.2)
capital = "unset"                       # needed in demo and live; paper uses [paper] capital

[execution.binance]
enabled = false
products = ["spot"]                     # what you want to trade here
api_key_env = "BINANCE_API_KEY"
api_secret_env = "BINANCE_API_SECRET"

[execution.kyberswap]
enabled = false
accept_terms = ""
api_key_env = "KYBERSWAP_API_KEY"       # the NAME of the variable; it may be unset
chains = ["base", "polygon"]
slippage_bps = 50                       # above 0, not above max_slippage_bps
max_slippage_bps = 100                  # the schema accepts no value above 100
max_shortfall_bps = 100                 # least output against the independent price; at most 100
max_source_gap_bps = 50                 # between two sources of one price; at most 50
min_price_sources = 2                   # of [data] swap_price_sources, fresh and agreeing; at least 2, not above the number of names
price_max_age_s = 10                    # seconds, of the prices of [data] swap_price_sources; at most 10
quote_max_age_s = 15                    # seconds, at the click; at most 15
deadline_s = 180                        # seconds until the swap is void on chain; at most 180
gas_limit_factor = 1.2                  # gas limit, times the estimate; 1 to 1.2
max_gas_usd = "unset"                   # USD for one transaction; 0 = none; "unset" is an error in live
link_max_age_s = 60                     # seconds to open the page; at most 60
session_max_minutes = 10                # minutes that an open page may ask; at most 10

[chains.base]                           # one table for each name in `chains`
max_notional_usd = "unset"              # USD for one swap; 0 = none; only you can give it; "unset" is an error in live

[chains.polygon]
max_notional_usd = 100000               # USD for one swap; 0 = none; at most 100000

[limits]                                # USD; "unset" is allowed in paper, an error in demo and live
max_order_notional = "unset"
max_position_notional = "unset"
max_gross_notional = "unset"
max_open_orders = "unset"
max_orders_per_minute = "unset"
max_daily_loss = "unset"
max_drawdown = "unset"
max_daily_cost = "unset"                # fees, gas and shortfall of swaps in a UTC day (11.3); 0 = none
max_leverage = "unset"

[guards]
on_breach = "cancel_entries_keep_stops"
protective_stop = true                  # false only in paper
stop_distance = 0.10                    # fraction of the entry price; above 0, not above max_stop_distance
max_stop_distance = 0.20                # the schema accepts no value above 0.20
price_collar = 0.01                     # fraction of the reference; above 0, at most 0.01
reference_max_age_s = 10                # seconds; above 0, at most 10
max_usdc_gap_bps = 100                  # distance of USDC from one dollar; at most 100
clock_warn_ms = 250                     # milliseconds of offset; above 0, at most 250, not above clock_block_ms
clock_block_ms = 500                    # milliseconds of offset; above 0, at most 500
clock_max_age_min = 15                  # minutes; above 0, at most 15
peer_max_age_s = 60                     # seconds; above 0, at most 60
max_live_vs_sim = "unset"               # USD per day; a breach halts in live and only alerts in paper and demo
live_vs_sim_max_age_h = 24              # hours since that check last finished; at most 24

[orders]
answer_timeout_s = 5                    # seconds; then an order counts as unanswered; 1 to 5
stop_recheck_s = 2                      # seconds between two readings that miss a stop; 2 to 5
stop_deadline_s = 20                    # seconds from the fill to a confirmed stop; at most 20, above the sum of the two
halt_poll_s = 1                         # seconds between two looks at HALT and STOP; 0.1 to 1
halt_wait_s = 5                         # seconds that `trade halt` waits for the runs; 5 to 60

[runner]
unattended = false
resume_after_restart = "if_clean"       # if_clean | never

[alerts]
channels = []                           # telegram, email, ntfy
repeat_minutes = 15                     # minutes until `position_unprotected` is sent again; 1 to 15
halted_repeat_hours = 24                # hours until a run that stays HALTED says so again; 1 to 24

[heartbeat]
enabled = false
url_env = "HEALTHCHECKS_URL"

[records]
warn_share = 0.80                       # share of the monthly limit from which a warning is shown; above 0, up to 1

[api]
port = 8766                             # on 127.0.0.1 only; 1024 to 65535

[pipelines.daily]
steps = ["data fetch", "data gaps", "backtest", "report"]
strategy = "trend"
on_error = "continue"                   # continue | stop
```

`research-paid.toml` adds one table for each paid connector:

```toml
[providers.databento]
enabled = false
accept_terms = ""
api_key_env = "DATABENTO_API_KEY"       # the NAME of the variable, never the key
max_cost_usd = 0                        # USD for one request; 0 = spend nothing
max_month_usd = 0                       # USD in a calendar month (UTC); 0 = spend nothing
```

The author's own values (limits, venues, server, alert channels) are an example of a personal file and never a default of the
package. `config.toml`, `.env` and `data/` are git-ignored; M0 adds the first.

### 13.2 `init` and `doctor` [author]

**`init`** is an assisted guide: what do you want to do (study, paper, live), which sources, which venues, where to store, which
alerts. It explains each choice in one line, shows the file before it writes, and ends with the next command to try.
`init --defaults` writes `paper-free.toml` and asks nothing. For live it asks for each limit and **proposes no number**. It
says which extras the chosen setup needs.

**`doctor`** repairs the file: misspelled keys, wrong types, missing keys, old versions. It shows a diff, writes a backup,
asks first, and keeps comments and order. It also checks the environment variables (names only), extras, access to each
enabled source, clock, disk space, folder permissions, and whether git tracks a secret file. `doctor --check` changes
nothing and returns an exit code for scripts. **It never** enables live, raises or invents a limit or a spending cap,
loosens a guard or accepts terms: there it explains what the user has to decide.

### 13.3 The `.env` file

Environment variables are loaded from a `.env` file **if it exists**; without one nothing changes and no
warning is shown. [author] The rest of this part is my call. [default]

- One place only: the folder of the TOML file in use. Parent folders are never searched, so another project's keys are never
  picked up. `CRYPTO_QUANT_CONFIG` is therefore read from the real environment only.
- A variable already set in the real environment wins over the file.
- It is read with the configuration, never on `import crypto_quant`, and `os.environ` is not changed: the values go to the
  configuration object, which hands each connector its own keys. Variable expansion is off, so a `$` in a secret is kept.
- `CRYPTO_QUANT_LIVE_ACCOUNT` is ignored there, with a warning: a forgotten file must not count as one of the opt-ins for live.
- `init` offers to create it with empty names; the user types the values. `doctor` reports which names are set and from where
  (environment or file), never a value. On Linux it warns when other users can read the file.

### 13.4 Command line

The commands are the approved list [author] with the additions named under the table [default].

`crypto-quant`, built with `typer` and `rich`:

| Group | Commands |
|---|---|
| configuration | `init`, `doctor`, `config show`, `config diff`, `config profile` |
| pipeline | `run <name>`, `status`, `schedule` |
| data | `data fetch`, `data status`, `data gaps`, `data licences`, `record`, `providers list`, `providers test` |
| research | `backtest`, `simulate`, `sweep`, `validate`, `carry` (with `--forecast`), `trend`, `vol` (with `--target`), `index`, `factors`, `portfolio`, `risk` |
| strategies | `strategy new <name>`, `strategy list`, `strategy check` |
| execution | `paper`, `trade plan <name>`, `trade run <name>`, `trade stop <name>`, `trade status`, `trade reconcile <name>`, `trade halt` (with `--flatten`, `--run`), `trade resume <name>` or `--all` |
| wallet | `wallet quote`, `wallet swap`, `wallet allowance`, `wallet revoke` |
| output | `report <folder>...`, `notebook run`, `records export`, `serve` |
| tests for users | `test self`, `test providers`, `test strategy <name>`, `test pipeline <name>`, `test alerts`, `test execution <venue>` |

Added by me: the commands `data licences`, `portfolio`, `trade stop` and `records export`; the run name in `trade run`,
`stop` and `resume`; the options `trade halt --flatten` and `--run`, `trade resume --all` and `--instrument`, `trade
reconcile --close` and `--accept-opening`, `wallet swap --live`, `wallet allowance --acknowledge`, `carry --forecast`, `vol
--target`, `record --stream`, `data fetch --source`, `--table`, `--start` and `--for`, and `records export --month`.
[default] Added on 2026-12-25 [author]: `data fetch --instrument`, `--price-type` and `--interval`, without which no bars
can be asked for; and for the engines: `backtest` with `--strategy`, `--instrument` or `--universe`, `--start`, `--end`,
`--mode`, `--band`, `--out`, `--allow-gaps`, `--synthetic`; `sweep` with the same and `--lookback`; `validate` with
`--trials`; `simulate` with those of `backtest` and `--no-stops`, `--compare`, `--scenario`, `--yes` (runs although the
estimate of memory is high). An option such as `--band` replaces the value of the file for one call (13.1). No option
loosens a guard or raises a cap.

Accepted on 2026-12-25 from the plans of M3a and M4 [author]:

| Command | Takes |
|---|---|
| `trend`, `carry`, `vol`, `risk` | `--instrument`, `--start`, `--end`, `--trials`, `--out`, `--allow-gaps`, `--synthetic` |
| `vol`; `risk` | also `--iv` (a volatility index as input); also `--result` (the folder of a saved backtest, in place of coins) |
| `run <name>`; `status` | `--resume` and `--dry-run`; `--json` |
| `report` | the folders of saved results, and `--out` for the file |
| `strategy new` | `--folder`, in place of the folder that the file names |
| `trade plan`, `trade reconcile` | the name of a run, which may be left out when the file has only one |
| `trade status` | `--json` |
| `schedule` | `--service <name>`, which prints the service of a run, with `--kind systemd` or `windows` |
| `records export` | `--environment paper`: a file that says "paper" in its name and in each row; without it only live fills are exported |

- Common options: `--config`, `--dry-run`, `--resume`, `--json`. Exit codes are stable and documented: 0 done, 1 failed, 2
  wrong use, 3 configuration, 4 done with gaps, 5 refused by a guard.
- `backtest` uses the panel engine, `simulate` the event engine.
- A **pipeline** is a list of steps in the TOML. It logs each step, writes a sentinel per finished step, goes on or stops by
  `on_error`, and `--resume` continues after the last finished step. **No step can turn on live**: that needs the `--live` flag on `trade run` or `wallet swap`, and neither may be a
  pipeline step with that flag.
- `schedule` prints the timer, cron or Task Scheduler definition and installs nothing.
- `strategy new` writes a small strategy with its test; `strategy check` runs the look-ahead and purity tests on it.
- `test providers` and `test execution` run the contract suites of `crypto_quant.testing`. `test execution` works on demo
  environments only and records the passed cycle for check 6 of 11.3. `test alerts` asks before it sends.
- `trade reconcile` queries the venue again and lists every unresolved order with the evidence. `trade reconcile --close
  <client_id>` journals the operator's decision that the order is dead (CANCELED or EXPIRED). A fill is never declared by hand; it
  comes only from the venue. `wallet allowance --acknowledge <client_id>` records the acknowledgement of an approval (12.2, step 9);
  a released swap cannot be closed this way. Both need a terminal and the typed id. [default]
- `make check` stays the gate for the development of the package.

### 13.5 HTTP API, records, dependencies, errors

**HTTP API** (`/v1/...`, FastAPI, 127.0.0.1, `[api] port` 8766): the research services and read-only data. No order, wallet
or raw-row route for restricted data, and never a CME row.

**Records.** `records export --month YYYY-MM` writes what a report to the tax authority needs: exact quantities, price, fee,
venue, legal entity, custodian, transaction hash, USD value with its source, and for Brazil the PTAX closing sell rate with
its date and the calendar day of Brasília. It shows two totals apart, operations and disposals, warns from `[records]
warn_share` (80 %) of 35,000 BRL a month, values a stablecoin at its own price, and computes no tax.

**Dependencies**: core `numpy, pandas, pyarrow, requests, typer, rich, tomlkit, python-dotenv`. Extras: `trade`
(`nautilus_trader`, exact pin, section 4), `stats` (arch, statsmodels), `api` (fastapi, uvicorn), `viz` (plotly), `evm`
(`web3>=8,<9`, eth-abi, starlette, uvicorn), `databento`, `gpu` (cupy), `all` (everything but `gpu`, and `trade` only once its pin is
a final release).

**Name**: the distribution is **PyCryptoQuant** on PyPI, the GitHub repository `crypto_quant`, the import
`crypto_quant` and the command `crypto-quant`. [author] The
README says that it has no relation to the company CryptoQuant, nor to NautilusTrader's Nautech Systems Pty Ltd.

**Errors**: every exception derives from `CryptoQuantError`.

## 14. Tests

- Offline by default. Markers `live`, `demo`, `paid`, `ibkr_paper`, `fork` and `gpu` are opt-in and never run in CI.
- **No real exchange payload is committed.** Fixtures copy the shape of a payload with invented numbers.
- **Contract suites**, one per protocol, run against every registered implementation. Data: schema, UTC, unique keys, gap
  reported, pagination, licence record. Broker: idempotent submit, lost answer, late and duplicate fills, cancel racing a
  fill, replay from empty, stop placed and repaired. They ship in `crypto_quant.testing`.
- **Fake venue.** Exchange paths run against a scripted Nautilus venue: no key, no network.
- **Look-ahead**: change everything after `t`; every output up to `t` stays identical. Applied to each signal, index, forecast,
  universe and to `as_of`.
- **Known answers** come from the test sections of the notes. The ones that gate a milestone:

| Test | Expected |
|---|---|
| panel against ledger: random weights, three funding stamps a row, borrow, fees, fill at mark and at another price | equity equal to 1e-12 (linear legs) |
| ledger identity, with inverse legs and a depeg | change in equity equals the sum of terms to 1e-12 |
| 1x inverse short with coin collateral | USD equity constant before funding |
| liquidation `q=2, P0=50000, W=10000, mm=0.005` | long 45,226.1307; short 54,726.3682 |
| inverse liquidation `Q=100000, P0=50000, W=0.5, mm=0.005` | long 40,200; short 66,333.33; with `W = Q/P0` the short has none |
| delisting of a coin held short | the haircut scenarios do not raise its P&L |
| Almgren-Chriss table 1 | E = 911,227; sd = 603,431 |
| tiered cap 30/20 on list A of the index note | .30, .20, .166667, .111111, .088889, ... |
| counterparty: spot at A, short perp at B, price 100 to 120 | `E_A = 120`, `E_B = 5`; A frozen leaves 5 and a naked short |
| signal that knows the return from 00:00 to 00:15 | earns nothing |
| best of N on noise | deflated Sharpe does not reject |
| crash injected between each pair of submit steps | no duplicate order, position equals the venue's |
| the eight checks of 11.3, each one removed in turn | nothing is sent and no live client is built; all present: sends |
| Nautilus version `2.0.0rc11`, everything else right | live refused |
| panel against the event engine, weights after lot rounding | within the tolerance of 8.3 |
| long 2 at 50,000, fee 5 bp, mark 50,100, rate 1e-4, start 100,000 | 99,939.98; 99,950 means that funding is missing |
| funding: close at the stamp; open at the stamp | pays; does not pay |
| close and reopen over two stamps | two payments found |
| limit 95: low 95.00; low 94.99 | no fill; fill at 95.00 |
| volume cap 5 %: volumes 100, 200, 1,000, 1,000; lows 94, 94, 95, 94 | 5, 10, 0, 50 |
| next open after 15 minutes; the same with that bar missing | 103.00 at 15 min; 104.00 at 20 min |
| every order method of Nautilus fired at the fake venue | each order at the venue is in the journal, earlier |
| a new public order method after an upgrade | the build fails until somebody classifies it |
| process killed at five points around the send | no order at the venue that the journal lacks |
| no answer to a submission | SUBMITTED, `unresolved`, no second send, full quantity counted |
| spot: sell while the stop rests; after the confirmed cancel | denied; filled |
| restart with coins, a stop and an empty cache; the same without the stop | nothing sent; exactly one stop sent |
| two processes ask for 60 USD each under a gross limit of 100 | exactly one accepted |
| daily loss: realised -4, unrealised -4, funding -1, fees -1, limit 10 | entries cancelled, stop stays, HALTED, one alert per channel |
| `products_allowed = ["spot"]`, a perpetual, live | DENIED `product_not_allowed` |
| `protective_stop = false` in live; a strategy stop of 0.9 | configuration error; DENIED `stop_distance_out_of_range` |
| recorded cycle from another version of our package, or for another product | live refused |
| two runs at two venues, -6 and -4 USD, daily limit 10 | both HALTED, entries cancelled, all stops stay |
| summed P&L falls by `max_drawdown` over three days, each day under `max_daily_loss` | HALTED, entries cancelled, stops stay |
| realised and simulated P&L differ by more than `max_live_vs_sim`: in live; in paper and demo | `HALT` written with its cause, entries cancelled, stops stay; one alert, no `HALT` file, state unchanged |
| order limit 25, position 75, count and cost limits used up: exit of 75; stop; entry of 26 | sent; sent; DENIED |
| reference stale: entry; exit | DENIED; sent as a market order |
| each limit of 11.3 exceeded alone by an entry | DENIED, each with its own reason |
| an asset in `denied_assets`; returned account id differs | DENIED; the run stops before the first order |
| `HALT` file present; the check itself raises | entries cancelled, no entry and no exit; missing stops are placed; the same |
| `trade halt` from another working folder: same `state`; another `state` | the run is HALTED; exit code 1 and the folder is named |
| `trade halt --flatten` from HALTED, one spot holding and its stop | stop cancelled, one sale, no entry, state HALTED |
| `trade stop` confirmed, then the supervisor starts the process twice and once after a reboot | nothing is sent, no client is built, exit code 0 |
| process killed after `trade stop` and before the confirmation, then started | entries cancelled, stops placed, exit code 0 |
| `trade run <name> --live` with `unattended = false`: no terminal; terminal | exit code 5, nothing sent; one pass, then exit |
| an order at the venue that the journal does not know | HALTED, reported, not cancelled |
| each venue: one submission, the first answer lost | exactly one request reaches the fake venue |
| order path cut on purpose; then an order, then a cancel | HALTED within the limit in both cases |
| entry and its stop; stop cancelled for an exit, coins still held, stop placed again | different ids; a new id, accepted, exactly one stop rests |
| process killed between journal and send of a stop | after the restart exactly one stop rests |
| killed again during reconciliation, journaled state ACTIVE, everything agrees | continues as ACTIVE |
| stop accepted after 7 s; stop refused | position kept, no sale; position closed, REDUCING |
| restart in HALTED, price below the original trigger; the venue refuses the stop | one stop from the current price; no sale, repeated alert |
| spot: stop cancelled, the sale never reaches the venue | a stop rests again, no second sale |
| the same with 1 BTC of the user in the opening; the sale fills but its answer is lost | the stop never exceeds the run's own coins; none is placed, the fill is booked |
| exit of 3 prepared, the stop fills 2 before its cancel is confirmed | the exit sells 1 |
| exit: the cancel of the stop gets no final answer for 20 s | no exit, HALTED, alert |
| entry of 3 rests with 1 filled; the stop fires | the rest of the entry is cancelled, no new position |
| second process of a run; another run on the same account | refused with exit code 5 |
| `trade stop` while a spot stop is renewed | the process exits only after the new stop is confirmed |
| `trade halt`, then `trade halt --flatten`; the same after a loss breach; the same with no live process | positions closed, no entry, state HALTED |
| `HALT` present: `trade resume <name>`; `trade resume --all` | refused; file removed, runs raised |
| every cell of the table of actions in 11.3 | sent or refused as the table says |
| flatten killed halfway, then a restart; one position below the venue minimum | it continues, `trade resume` refused meanwhile; listed with an alert, exit code 1 |
| `trade resume <name> --instrument` | the instrument is free; state and drawdown reference unchanged |
| attended pass 10 h after the slot | no entry, next slot printed, exit code 0 |
| first day of a live run, `live_vs_sim` never finished; a wallet swap | the entry is sent; the check does not apply |
| perpetual: the exit fills while the stop rests | the stop is cancelled by id; the next entry waits for the confirmed cancel |
| entry of 3 in fills of 1 and 2; eight partial fills on spot | protection of 1, then 3; one stop for the total |
| entry 25 USD, fill 4.99 USD, minimum 5 USD | no stop order, no sale, state ACTIVE, one alert |
| constant target 0.5, stop fires on day 3; target 0 on day 5, 0.5 on day 6 | no entry on days 4 and 5; one entry on day 6 |
| three restarts in one slot; restart 2 h late; 7 h late | one set of orders; one decision on current data; nothing sent |
| a recorded day replayed in the backtest | identical targets |
| account with 1 BTC and 500 USDT before the first run; deposit of 100 USDT; unexplained -1 USDT | no stop on and no sale of the BTC; `transfer`, no halt; HALTED |
| unresolved order, `trade reconcile --close` with the typed id; from a script | closed and journaled, a late fill is still booked; refused |
| a backtest started on the thread of a live node | our code refuses |
| paper: each allowed trigger | fires in the sandbox |
| clock offset 499 ms; 501 ms; no fresh measurement | allowed; denied; denied |
| planted bot token, 429 and connection error | absent from log, journal and alert |
| loop alive, data stale | no heartbeat |
| TOML: key missing; key unknown; `max_daily_loss = "unset"` in demo or live | error; error with the closest name; error |
| no TOML file, SDK call | `ConfigMissingError`; nothing fetched |
| `doctor` on a file with a typo and a missing key | diff shown, backup written, comments kept, no limit or `accept_terms` filled |
| `.env`: absent; key also in the environment; `CRYPTO_QUANT_LIVE_ACCOUNT` inside | silent; environment wins; ignored with a warning |
| pipeline step that asks for live | refused |
| paid request priced above `max_cost_usd`, or without a price | refused before any charge |
| paid request one cent above what the month leaves, for its provider or for all; the same after a restart, in paper, from a second process at the same time | refused before any charge |
| gas above `max_gas_usd`; an entry or a swap that would cross `max_daily_cost`; the same after a restart | DENIED, nothing is sent or released |
| a safety key looser than its bound; an option looser than the file; an option stricter than the file | configuration error; refused; used and recorded |
| month of 35,000.00; 35,000.01 BRL | not reportable; reportable |
| 24.00 USD on 2026-12-21, PTAX sell 5.6759 | 136.22 BRL |
| 100 USDT at 0.97 USD | 97 USD in the record |
| network fetch for B3 | refused |
| guard, one mutation at a time | DENIED, each with its own reason |
| dishonest API, quote and minimum both 10 % low | DENIED by the independent price only |
| live at an exchange: one USDC/USD source fresh; none | entry allowed; entry denied, exits and stops sent |
| Chainlink value 79,314 s old | not counted as fresh; DENIED |
| WETH on Base priced from ETH/USDC; a pinned token without `price_asset` | passes; DENIED `no_independent_price` |
| local fork of Base and of Polygon, impersonated account (marker `fork`) | exact approval, swap, balance change equal to the `Swapped` event, allowance back to 0; the calldata is used at once and never committed |
| a filled swap; then a price 11 % lower | no stop order and no change of state; one alert |
| two sessions, a service worker registered on the port of the first | different ports; the second shows our page |
| swap handed out by journal A, then the command with an empty journal B | nothing is released without the operator's confirmation |
| USDC at 0.90 USD | DENIED |
| page: wrong host, port, origin; reused or expired token; request without the session secret | refused |
| loss limit breached, then a new `trade run` | still HALTED |
| two processes click at the same time on one account | exactly one transaction is released |
| account or network changed between quote and click | DENIED, offer void |
| page reports a refusal, then the transaction appears on chain | FILLED; no second swap was possible |

- **GPU**: panel engine, sweep and bootstrap agree with the CPU within a stated tolerance, with a recorded benchmark in
  `scripts/`. The CPU is the reference and CI needs no GPU. `tools/gpu_remote.py` runs these tests on the author's RTX 3090.

## 15. Notebooks, charts, README

### 15.1 What may be shown

Nearly all exchange data may be stored locally but not redistributed, and an interactive plotly chart carries its data inside
the notebook. The rule: [default]

| Class | Data | Committed output |
|---|---|---|
| **open** | synthetic world, Treasury, ECB, CFTC, BCB (ODbL), NY Fed (with its notice), Open Crypto Pricing | interactive plotly |
| **chart-only** | Binance **archive** (not REST), whose terms allow free, ad-free charts and aggregate statistics | static PNG and aggregate tables, source named under the chart |
| **local** | everything else: Binance REST, Deribit (its terms cover derived data too), Bybit, OKX, Hyperliquid, Coin Metrics, B3, and every paid source (Databento, Tardis, optionsDX) | nothing; the cell says how to run it |

- The class follows the rows: every `Batch` and every result keeps the set of sources it came from, and the strictest one
  wins. The caller does not declare it.
- Only two helpers may produce committed output from data: `show(fig)` and `show_table(aggregate)`. Both stamp the output
  with its sources and pick the allowed form; for chart-only data `show` renders the PNG at once and no plotly data is saved.
- A test scans the committed notebooks and fails on any cell output without a stamp, printed text included (a short allowlist
  covers plain status lines), on any local source, and on plotly data from a source that is not open.
- The asset class of a coin (crypto, stable, wrapped, tradfi) comes, for published notebooks, from a dated symbol map that we
  write and maintain in `instruments.toml`, not from Binance REST. Otherwise notebooks 05 and 12 would become local.
- `NOTICE` holds the attributions of ECB, BCB (ODbL) and Open Crypto Pricing, the sentence that the NY Fed requires, and the licence
  of the Binance-derived images (CC BY-NC-SA 4.0). The Treasury yield data is CC0.
- Every notebook runs offline on the synthetic world, which is what CI executes. `NOTEBOOK_DATA=real` runs it on the local
  store; `make nb-NN DATA=real` builds the published version after `crypto-quant data fetch --for nb-NN`, from archive rows only.
- A synthetic result is labelled as synthetic in the title of the chart.
- The repo ships a small seed under `data/seed/`: open sources only, with source and licence in a manifest.

### 15.2 Look

One plotly template in `crypto_quant.charts` (extra `viz`): light and dark, colours safe for colour blindness, direct labels
instead of legends where possible, one message per title, source and sample dates in the footer, interval bands drawn wherever
a statistic is shown. Chart functions take frames and return a `Figure`, so SDK users get the same charts. PNG rendering reuses
only the headless-browser step of the sister project's export script. The builder must load the `dataviz` skill before writing chart code.

### 15.3 Notebooks of v1

| Nb | Question | Class | Milestone |
|---|---|---|---|
| 01 | Tour and gallery: from raw bars to a validated book | open + chart-only | M3a |
| 02 | What do raw data hide? Outages, units, bad prints (cross-venue part local) | chart-only | M1 |
| 03 | Do the two engines agree, funding included? | open | M2 |
| 04 | How good does the best of N look on pure noise? | open | M2 |
| 05 | How much of momentum is the choice of universe? | chart-only | M2 |
| 06 | How much capital does a hedge really need? | chart-only | M2 |
| 07 | Does carry still beat a T-bill? | chart-only | M3a |
| 08 | Does trend pay after 2021? | chart-only | M3a |
| 09 | Volatility target: booster or seat belt? | chart-only | M3a |
| 10 | What forecasts volatility? (implied part local) | chart-only | M3a |
| 11 | Which VaR survives crypto? | chart-only | M3a |
| 12 | Index: does the formula matter, or the coin list? | chart-only | M3b |
| 13 | Does one coin make the factor? | chart-only | M3b |
| 14 | Life of an order: faults, restart, a frozen venue | open | M4 |
| 15 | A swap from your own wallet: quote, guard, paper | open | M5b |
| 16 | What does bitcoin cost in reais? The Brazilian premium, from Binance BTCBRL and PTAX | chart-only | M3a |
| 17 | Fair value of the B3 bitcoin future | open, on invented rows; real rows by hand and local | M3b |

B3 bans the publication of its rows without written consent, so notebook 17 publishes the method only. In notebook 07 the CME part is
local and arrives with M3b. The others in the synthesis belong to M6 to M8.

### 15.4 README and docs

README in the order of the sister project: logo, one-line promise, status, bullet list of what it does, hero chart, a diagram
of the flow, quick start in five commands that begins with `init`, list of notebooks with one line each, one section per feature with a chart and its
honest reading, gallery, configuration (the TOML file, `init`, `doctor`), data sources and licences, safety of live trading, limits,
development. It warns about the KyberSwap terms, says that each user must check what their country allows, and carries the disclaimer
about NautilusTrader. Its results come from the
executed notebooks; a test checks that each figure and number it quotes exists there.

Also: `sdk_quick_start.md` (context, math, runnable code per service), `llms.txt`, `llms-full.txt`, `AGENTS.md`, `CLAUDE.md`,
`GEMINI.md`, `CHANGELOG.md`, `docs/` (vision, architecture, roadmap, development, future features), and guides for the
recorder, live trading and the wallet. Docs tests run the code of the quick start.

## 16. Answers and open points

### 16.1 Answered by the author (2026-12-24)

| Topic | Answer |
|---|---|
| Use | personal, non-commercial, public MIT repository; resident of Brazil |
| Python | 3.13 for the whole package |
| Engine | NautilusTrader for the event backtest, paper and exchanges; real orders only on a final 2.x |
| Releases | 0.2 Binance, OKX, IBKR, KyberSwap; 0.2.1 Bybit; 0.2.2 Hyperliquid; 0.2.3 Deribit |
| Live products | spot at Binance, OKX and Bybit; real perpetuals at Hyperliquid; live at Deribit too |
| Operation | unattended from 0.2, on the author's Ubuntu server, which stays on; the recorder too |
| After a restart | resumes alone if it was active and everything agrees; HALTED may place a missing stop |
| First limits (the author's file, not defaults) | 25 USD per order, 100 USD gross, 10 USD daily loss, leverage 1 |
| On a breach | cancel entries, keep positions with their stops, alert by Telegram, e-mail and ntfy |
| KyberSwap | public API now, at own risk, with a warning to users |
| Second source for USDC/USD | Chainlink on Polygon if its terms allow it; Kraken dropped |
| Data terms | Deribit (recorder, volatility index, two years of trades) and Coin Metrics may be used, for local use only; each stays off until the author has read its terms and typed the date; Yahoo always refused (2026-12-25); no Alpaca |
| Paid data | up to 50 USD a month; I compare, the author buys |
| Brazilian studies | in; B3 rows only if allowed (they are not: 15.3) |
| Name | PyCryptoQuant |
| Demo keys | the author creates them later; until then the venues refuse live |
| Cross margin | checked once per instant, after all marks of that instant (8.3) |
| Recording of option trades | every 12 hours (7.3) |
| Additions from the plans of M0 | table `coverage`, column `valid_from_basis`, key `[recorder] option_assets` |
| Answers of 2026-12-25 | Binance archive: address of the terms and a notice, no date (7.2); `venue` in two keys (6.3); monthly merge of small files (6.3); for M1: three options of `data fetch`, `[providers.csv] folder`, both versions of a settlement, Yahoo refused; `PtaxSource` and `venue` in the key of `ptax`; options of the engines (13.4) |
| Recording Deribit although its terms ban "systematic or automated data collection" | yes, at the author's own risk, for personal use; nothing is asked before the author types the date |
| KyberSwap address | both, with and without a key (12.1) |
| Momentum rule of M2, fixed before any result | 14 days; each Monday buys the best fifth and sells the worst fifth, equal weights, half of the capital on each side |
| Specs of M5c to M8 | approved on 2026-12-25 with all their recommendations; their code comes after M5b, but for what is recorded early (17) |
| Keys and accounts | all code is built and tested without them; what never ran against the real service is labelled `experimental` |
| Heartbeat, stop distance | Healthchecks.io; 10 % |
| Numbers of the personal file (16.2, row 10) | given by the author and kept in that file, not here |
| Parameters (2026-12-25) | every operational value, spending caps included, is in the TOML file; what was fixed for safety is a key with a bound (13.1) |
| First venues in demo | Binance spot and OKX, their 14 days at the same time; a failure restarts only the count of its venue |
| Order after release 0.1 | M4 before M3b |
| Release 0.1 on PyPI | prepared and tested by me, published on the author's order |
| Wallet for KyberSwap | a new one, apart from other funds, in its own browser profile |
| CME history at Databento | not bought: in the author's edition the CME part of notebook 07 has no real rows |

Third round, 2026-12-25. "Changes" are those of this document that a spec lists; they are accepted and their text stays there.

| Topic | Answer |
|---|---|
| Recorded early | all four: Deribit options in USDC, two years of Deribit option trades, notices of OKX and Bybit, liquidations of Bybit and Binance; each off until the user has read the terms, and typed the date where one is asked for (7.3) |
| Six guards | `price_collar`, `reference_max_age_s`, `clock_warn_ms`, `clock_block_ms`, `clock_max_age_min`, `peer_max_age_s`: stricter allowed, looser refused (13.1) |
| OKX as a source | public data, by name only, off until the date is typed; off for good if its terms forbid automated access (7.2) |
| Additions from the plans of M3a and M4 | the options of 13.4, the module `premium.py` (5.1), the optional table `[fees.<venue>]` (13.1) |
| Difference to the simulation | halts in live, only alerts in the paper run of M4 (the same for demo is a default, 10) |
| Strategy of the 14 days of M4 | `trend` (17) |
| Hyperliquid | the package may read an agent key under the seven conditions of the spec of M5c, with a new wallet that holds only the money of that run; the author makes the real deposit that the testnet asks for when that part is finished |
| Deribit | one sub-account per run in place of isolated margin |
| Bybit | the author asks its support in writing whether trading by API is allowed for the account; no live there before the answer |
| Option prices for the study of the seller | month starts of Tardis first, after the user's date; files of optionsDX when the author has fetched them |
| Quoting models and `on_event` | research only; paper, demo and live refuse them |
| Data of M7 | Binance delisting notices typed by hand by the author; chain endpoint: dRPC with an account of the author, caps 0; the list of hacks is public, projects only and no persons; no unlock data are bought |
| Decay monitor of M8 | only warns |
| Changes from M5c | the sub-account at Deribit; the conditions of the agent key, and its own wallet in place of an IP list; a stop that fired and did not fill; an id leaves only once; the stop comes before the liquidation; a wider `AccountReader`; the cycle of Bybit only on its testnet; warning and refusal near the end of a key; three event codes; new keys and `test execution --environment` |
| Changes from M6 | modules and commands for options, quoting and the loss of a pool; `TapeSource`; books from Binance, then Bybit, none from OKX; delivery prices; two fields of `FeeSchedule`; a coin option is linear in its coin price; `EventStrategy`; two more refusals; notebooks 18 to 21; no machine learning on the book |
| Changes from M7 | modules and commands for events, pools and loans; tables `notices`, `events` and `chain_state` with two protocols; contracts to read as data; the recorder item `notices`; intervals at 99 % in its studies; the source `own:events`; notebooks 22 to 27 |
| Changes from M8 | `record --stream` as a second process with its own store; two columns of `liquidations`; a third check of `monitor`, which only warns; two event codes; the commands `model` and `liquidations`; the extra `stream`; notebooks 28 to 34; four rows of the brief taken out, each with its reason |
| Order of work | M0c; M1 with M7-0 beside it; M8-0; M2; M3a; M4; M3b; M5a; M5b; M5c; M6; M7; M8 (17) |

### 16.2 Open, with the default used until the author says otherwise

The numbers stay as they were; 6 (distance of the stop) and 13 (collar and age of its reference) are answered in 16.1.

| # | Point | Default |
|---|---|---|
| 1 | Chainlink terms: my reading in 12.2 is an interpretation, and Bitstamp's legal pages could not be read | use both, one live read each, nothing stored |
| 2 | What does Deribit trade live? | linear USDC perpetuals only |
| 3 | IBKR | no live; demo on the IBKR paper login |
| 4 | A short time without a stop after each entry, during a spot exit, and on spot each time the stop is renewed after another fill | accepted at the present small limits, repaired at start |
| 5 | Heartbeat service: needs an account that only the author can open | Healthchecks.io; unattended live refuses to start without a heartbeat |
| 7 | Paid connectors in v1 | Databento and Tardis, labelled `experimental` |
| 8 | Limits: 100 USD gross and 10 USD daily loss are read as **totals** over all venues and the wallet | totals; a breach halts every run |
| 9 | A coin bought through KyberSwap has no stop, and while halted `wallet swap` does not sell it either; after a daily loss breach that lasts at least until 00:00 UTC | accepted: a warning before each buy states both, size bounded by `max_position_notional`; the user can still sell outside the package |
| 10 | Numbers that only the user can give (the author gave theirs on 2026-12-24): `max_drawdown` (total loss, so that small daily losses cannot add up without end), `max_position_notional`, `max_open_orders`, `max_orders_per_minute`, `max_daily_cost`, `max_live_vs_sim` (in live a breach halts every run) and `capital` per run; since 2026-12-25 also `max_gas_usd` and `[chains.base] max_notional_usd`, not given yet | the keys exist; demo and live refuse to start until the author types them, and the run of M4 needs the limits |
| 11 | HALTED, and the venue refuses the missing stop | nothing is sold; repeated alert; the operator closes that run with `trade halt --flatten --run <name>` (without `--run` it closes the positions of **every** run) |
| 12 | May a run enter again after its stop fired? | only after the target was 0 or changed sign, or the operator clears it |
| 14 | A first release sooner: M3 split into 0.1 and 0.1.1 | split |
| 15 | Coins that are in an account before the first run, or deposited later | they are the user's: never sold, no stop; only settlement cash up to `capital` is used |
| 16 | `trade run --live` without `unattended` | one pass with a typed confirmation, then it ends |
| 17 | When a run decides | once a day at 00:00 UTC, sent 15 minutes later; after an outage once on current data, if at most 6 hours late |
| 18 | Price of the stop | average entry price less the distance; it does not trail |
| 19 | Runs per account | one |
| 20 | HALTED also corrects the size of a stop and cancels a surplus one | yes; it never sells |
| 21 | Dollar value of an exchange account in live | one of Bitstamp or Chainlink is enough; a swap needs both |
| 22 | Taxes: rate for weekends, place of self-custody, regime at Binance | recorded, not decided; ask an accountant |

**Decided, and waiting for an act of the author.** Nothing here stops the building; until the act, the source or venue stays off.

| Act | Opens | Until then |
|---|---|---|
| read the terms and type the date for Deribit, start the back-fill once | option chains, option trades | nothing of Deribit is read; the oldest day of the trades is lost every day |
| read the terms of Bybit and OKX, type the date for OKX, switch on `notices` | notices (M7-0), paper at OKX (M4b) | that venue is not read |
| read the terms of Bybit and Binance, switch on the stream | liquidations (M8-0) | not recorded |
| ask the support of Bybit in writing | live at Bybit | code, testnet and demo |
| make the wallet and the agent key, and the deposit when that part is finished | testnet and later live at Hyperliquid | data, backtest and paper |
| make the sub-account at Deribit | its test site and later live | data, backtest and paper |
| type the date for Tardis; fetch the files of optionsDX | study of the seller (M6) | it runs on invented data |
| type the Binance delisting notices; open the account at dRPC | the studies of delistings and of real pools (M7) | the first does not run; the second runs on an invented pool |

## 17. Milestones

Each milestone gets its own plan, built test first, and ends with `make check` green, docs in sync and its notebooks executed.

| M | Content | Done when |
|---|---|---|
| **M0** Foundations | skeleton, tooling, CI, errors; **configuration, profiles, `.env`, `init`, `doctor`**; time and instrument model, storage, synthetic world, `crypto_quant.testing`; Binance `InstrumentSource`, Deribit option chain (settled in the coin and in USDC) and trades with their back-fill, `record`, `schedule`; chart template and licence-aware `show`; tests of `tools/gpu_remote.py` | contract suites run on the synthetic provider; the recorder runs on the server, writes, and reports its gaps; its disk use per day is known |
| **M1** Data | free providers of 7.2, except OKX (M4b), Bitstamp and Chainlink (M5b) and the order-book and trade archives (M6); `as_of`, the monthly merge of 6.3, calendars, quality, universe, licence enforcement, seed, `csv` profiles for Databento, optionsDX and B3 | each dataset builds with Binance disabled and names what is lost; nb 02 |
| **M2** Accounting and the event engine | ledger, funding, margin, panel engine, the types of 11.1, `Strategy`, `Context`, `Targets`, the planner, the passive runner, the executor with its one path (check, journal, `fsync`, send) and the checks that need no venue, **`engine_nt` for backtests** with simulated stops, one frozen momentum rule, performance, validation with CPCV, study protocol | the 1e-12 tests; the known answers of the event engine on Windows and Linux; nb 03 to 06 |
| **M3a** Research core | trend, carry on crypto venues, volatility and its target, tail risk, chart gallery, pipelines, the `strategy` commands, `test strategy`, `test pipeline`, README | nb 01, 07 (without the CME part), 08 to 11, 16; **release 0.1** |
| **M3b** Research, rest | index, factors, portfolio, dated futures with rolls and the CME basis, paid connectors, API | nb 07 (CME part, local), 12, 13, 17; **release 0.1.1** |
| **M4** Execution core | recovery from the journal, the full gate of 11.3, limit store, protection, reconcile, the provider `okx` (its notices come with M7-0), **paper** on the live public data of Binance and OKX (`VenueEntry` with `exec_factory = None`), order schedule, TCA, the runner in a live node, monitor, counterparty, alerts, heartbeat, clock, service recipes, records | fault injection and the replay test pass; paper runs 14 days on the server without a person; nb 14 |
| **M5a** Exchanges | execution factory, `AccountReader` and protection plan of Binance and OKX, spot in demo; IBKR on a fake client and, when the user has one, on its paper login in demo | fake-venue suites; then, per venue, the demo cycle of 11.3 and 14 days of demo on the server, or it keeps the label `experimental` |
| **M5b** Wallet | chains, guard, `QuoteSource` for USDC/USD, paper quotes, page, tunnel; then, with the author at the PC, a small trade, USDC to ETH on Base, then USDC to POL on Polygon, within the author's `max_order_notional` | guard and page tests; the fork test passed on each chain before the first real trade there; nb 15; **release 0.2** |

**A run of 14 days passes** with 14 days in a row, at least 10 decisions, one planned kill and one planned network cut, no unexplained
event, no HALTED without a planned cause, no time without a stop beyond the windows of 11.3, and every alert received. A failure
starts the count again. The author opens the Telegram, ntfy, e-mail and Healthchecks.io accounts before the run of M4; until then M4
stays open and only M3a and M3b can go on. The run of M4 has every limit filled, although paper does not demand it, and includes one
planned breach of the daily loss. Its strategy is `trend`, and a difference to the simulation above `max_live_vs_sim` only alerts
in it. [author] It runs at OKX once the date for OKX is typed.

**Order of work** [author, 2026-12-25]: M0c; M1 with M7-0 beside it; M8-0; M2; M3a; M4; M3b; M5a; M5b; M5c; M6; M7; M8.

| Part | Is |
|---|---|
| M0c | the last part of M0: the recorder and the first real data, the options settled in USDC and the back-fill of option trades included |
| M4b | the second part of M4: paper and operations; it gives the provider `okx` its bars, funding, instruments and status |
| M7-0 | the part of M7 that starts early: the notices of OKX and Bybit. It needs M0c, and brings the file and the table of `okx` for the notices alone |
| M8-0 | the part of M8 that starts early: the liquidations of Bybit and Binance. It needs M1 |

M0c, M7-0 and M8-0 change `[recorder]` and `schedule`, so they are built one after the other.

M3a and M4 are independent after M2, M3b follows M3a, and M5a and M5b follow M4. Research-only users can stop at 0.1.

**Unlock of live trading at exchanges** is not a milestone with a date: it needs NautilusTrader 2.0.0 final, the new pin through
the upgrade gate, the demo cycles repeated on it, and the author's own file with limits. It ships as a patch of 0.2.

**No real order on any venue** before M4 is complete, the replay test is green, the two monitors run and the author has typed
the limits. The first real trade is made by the author, never by an agent.

**What follows**, one approved spec each; the code comes after M5b, except M7-0 and M8-0. [author]

- [**M5c**](2026-12-25-m5c-more-venues-design.md): Bybit (0.2.1), Hyperliquid (0.2.2), Deribit (0.2.3), one `VenueEntry` each.
- [**M6**](2026-12-25-m6-options-and-quoting-design.md): options (Black-76, SVI, model-free variance, variance premium), quoting models,
  LVR, queue replay: release 0.3.
- [**M7**](2026-12-25-m7-events-and-defi-design.md): event studies, AMM and lending, venue notices; the unlock study is labelled "not
  point in time": release 0.3.1.
- [**M8**](2026-12-25-m8-advanced-models-design.md): Kalman and OU residuals, regimes, macro gate, labels and sizing, decay monitor,
  price discovery and liquidations: release 0.4.

Coverage of the author's brief: rows A1 to C9 of the Gemini digest and D1 to D7 are mapped to module, data and milestone in
synthesis section 3.2; D8 is the study protocol of section 9. Several rows have a module and no notebook. Claims that the
research refuted (the CME weekend gap since 2026-05-29, half-life as a test) or that cannot be observed (signed dealer gamma)
ship as a documented finding, not as a signal.

Notebook numbers here replace those of the synthesis: 02 = 1, 03 = 2, 04 = 3, 05 = 4, 06 = 5, 07 = 6, 08 = 7, 09 = 8,
10 = 10, 11 = 11, 12 = 9, 13 = 23, 14 = 14, 15 = 15; 01 is new; 16 and 17 are the Brazilian studies.

## 18. Left to the builder

File-level structure inside each module, names of private helpers, caching, retry timing within venue limits, batch sizes,
(where a user could want another value, it is a key of the file: 13.1), the shape of the synthetic generator beyond the
tests' needs, colours within the rules of 15.2, exact wording of docs, and the order of tasks inside a milestone. Any change
to sections 2, 6, 8, 11, 12 or 13 goes back to the author.

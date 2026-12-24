# crypto-quant: design

Date: 2026-12-24. Status: **waiting for the author's approval**. No package code exists yet.

This document is the contract for release 0.1 and 0.2 (milestones M0 to M5b). Milestones M5c to M8 are an outline: each
gets its own short spec when its turn comes. Evidence lives in the [research notes](../../research/), mainly the
[synthesis](../../research/2026-12-24-synthesis.md). Where a note and this document differ, this document wins. Where the
body of a note and its own Verification section differ, the Verification section wins.

Who decided what:

- **[author]**: decided by the author in the conversation.
- **[default]**: my call. Approving this document approves these; any of them can be changed first.
- Everything without a tag is also a default of mine.
- Section 16 lists the questions only the author can answer, with the default used until then.

## 1. Intent

A Python SDK and a set of studies for crypto trading, the sister of `commodities_quant`. It lets one person fetch free
data, test an idea without fooling themselves, and carry the same strategy from backtest to paper to a small real trade on
an exchange, at IBKR, or from their own MetaMask wallet through KyberSwap.

Why it is worth building: the research found no signal with an established profit after costs, out of sample. Many
published results come from the wrong universe, missing funding, look-ahead or one lucky coin. So the solid product is
**measurement and honest accounting**, and execution that fails safe. Signals ship as measurements with an interval.

## 2. Goals, non-goals, anti-goals

**Goals**

1. Free data behind small protocols, stored with the time at which each value could be known. [author: free data]
2. One ledger that books price, funding, borrow, fees, slippage, liquidation and collateral currency.
3. Two backtest engines on that ledger: a fast panel engine and an event simulator.
4. Services for trend, carry, volatility, index, factors, tail risk and validation, through SDK, CLI and local HTTP API.
5. One broker protocol for simulator, paper, exchanges, IBKR and KyberSwap. [author: IBKR, KyberSwap from MetaMask, the venues of 11.4]
6. Executed notebooks with attractive charts and a README to the standard of `commodities_quant`. [author]
7. Adding a provider, a venue or a chain never changes the core. [author]

**Non-goals**: live market making; CEX-DEX arbitrage; private order flow or MEV; reinforcement learning and deep nets; LLM
trading agents; copy trading; a wash-trading percentage; tax lots; cross-chain transfers; a multi-user or hosted service.

**Anti-goals** (the project has failed if any of these happens, even if all tests pass)

- A real order leaves without three separate opt-ins, or is sent twice.
- The package asks for, stores or logs the private key of a wallet that holds funds, a seed phrase or a withdrawal
  permission. One exception, in M5c only: a Hyperliquid agent key, which can trade but not withdraw, read from the environment.
- A chart or the README suggests profit that the validation does not support.
- Exchange data that may not be redistributed is committed.
- A backtest silently ignores funding, a delisting or a data gap.

## 3. Constraints

- Same tooling as the sister project: hatchling, `uv` only, ruff, pyrefly, pytest with 90 % branch coverage, `make check`,
  Makefile, `dist.cmd`. [author: copy the general structure] CI on Windows and Linux and the MIT licence. [default]
- Generic modules are **copied and adapted**; there is no dependency on `commodities_quant`. [author]
- Paper is the default. Real orders need explicit opt-in, limits and a kill switch. [author]
- Batch work never aborts on one item: log, record the gap, continue. Results do not depend on `n_jobs`. Random numbers come
  from a `SeedSequence` per worker.
- Vendor SDKs are imported lazily. A missing one raises `DependencyError` with the install command.
- Secrets come only from environment variables. Servers bind to 127.0.0.1.
- Python `>=3.11`, CI on 3.11 to 3.14. [default; question 2] 3.10 reached end of life on 2026-10-01, and `ib_async` 3.x,
  FastAPI, pandas and pyarrow no longer support it in their current lines.
- GPL and AGPL code is never copied or imported; LGPL may be imported, not copied.

## 4. Approaches considered

| | Approach | Gains | Costs |
|---|---|---|---|
| **A** | **Own package, one ledger, two engines, thin adapters over `ccxt`, `ib_async` and `web3`** | same style as the sister project; every accounting term visible and testable; vectorised and GPU sweeps; small adapters | we write and maintain the simulator |
| B | Build on NautilusTrader | mature event engine, many venues | Python 3.12+; its limit orders fill on touch by default; no panel engine; KyberSwap and point-in-time data would still be ours |
| C | Research package only, export signals to freqtrade or hummingbot | least code | freqtrade is GPL, hummingbot has no Windows wheel; no IBKR or wallet execution; two different accountings of the same strategy |

**A** is used. [default; question 4] The author approved its three pillars (paper by default, own copies of the generic
modules, protocol per provider); the choice against B is mine. NautilusTrader stays an external cross-check, not a
dependency.

## 5. Architecture

```text
 providers/  -->  storage + asof  -->  research modules (pure)  -->  services  -->  cli | api | notebooks
 (fetch only)     (Parquet, dated)     arrays in, arrays out         (wiring)
                                              |
                                          Strategy -> Targets -> planner -> risk gate -> Broker
                                                                                         |
                                        SimBroker | PaperBroker | CcxtBroker | IbkrBroker | KyberBroker
                                                                 \______ ledger ______/
```

- Research modules are pure: arrays or frames in, results out, no I/O, no clock.
- Only `providers/`, `storage`, `recorder` and `brokers/` touch the outside world.
- `services` wires them; CLI, API and notebooks call services and hold no logic.

### 5.1 Package layout for v1

```text
src/crypto_quant/
  errors config backend special stats units _ui          copied, small changes
  models instruments instruments.toml                     dated specs (6.2)
  storage asof vintages calendars quality recorder fetch  data layer
  providers/ base registry licence binance bybit deribit hyperliquid okx bitstamp kraken
             public(treasury, nyfed, ecb, cftc) ocp coinmetrics csv_drop synthetic
  ledger funding margin stress counterparty               accounting
  panel backtest simulator performance sweep validation study
  universe characteristics sorts influence index
  signals/ trend momentum carry_signal                    contracts rolls continuous carry vol_forecast realized forecast_eval overlay
  portfolio risk_models execution
  brokers/ base registry journal risk_gate reconcile sim ccxt ibkr quirks.toml
  brokers/dex/ kyber chains chains.toml txguard signer signing_page chain_reader
  strategy planner schedule tca monitor runner
  charts services cli api
```

Copied modules and what changes in each are listed in synthesis section 4. Read each file before copying it: the scan found
calendar constants, not other hidden daily assumptions. Not copied: `curve_seasonality`, `deseasonalize`, `backfill`,
`curves`, `spreads`, `b3_mirror`, `providers/yahoo`.

### 5.2 Extension points [author: apply to every data and execution provider]

| To add | Write | Register in | Core change |
|---|---|---|---|
| data provider | class with one or more source protocols (7.1) + licence record | `providers/registry.py` | none |
| exchange through ccxt | one table in `quirks.toml` + golden payload test | data only | none |
| venue without ccxt | class implementing `Broker` | `brokers/registry.py` | none |
| chain | one table in `chains.toml` | data only | none |
| swap aggregator | class implementing `SwapQuoter` | `brokers/registry.py` | none |
| wallet | class implementing `Signer` | `brokers/registry.py` | none |

Registries are read-only mappings from name to factory, like the sister project. Third-party packages can pass their own
factory mapping. Every implementation must pass the shared contract tests of section 14.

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
latest version with `retrieved_at <= t`. Return the value and its age; NaN when the age exceeds `max_age`. Rows downloaded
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

### 6.3 Tables

Common columns in every table: `venue, instrument_id, source, available_at, first_seen_at, retrieved_at, pit`. Prices and
sizes are `float64`. Missing is NaN, never 0.

| Table | Key | Other columns |
|---|---|---|
| `instruments` | instrument_id, valid_from | the fields of 6.2 |
| `bars` | instrument_id, price_type, interval, period_start | period_end, open, high, low, close, volume_base, volume_quote, trades, taker_buy_base, is_final |
| `funding` | instrument_id, kind, period_end | ts_raw, rate, interval_h, ref_price, ref_kind |
| `open_interest` | instrument_id, period_end | oi_base (one side), oi_quote, raw_value, raw_unit, sides_raw |
| `option_quotes` | instrument_id, period_end | bid, ask, mark, price_unit, bid_iv, ask_iv, mark_iv, forward, index_price, oi_base, oi_period_end, delta, gamma, vega, theta, greeks_source |
| `series` | series_id, period_end | period_start, value, unit (macro, volatility index, supply) |
| `asset_daily` | asset_id, period_end | price_usd, cap_usd, cap_kind, supply, volume_usd |
| `venue_status` | venue, period_end, item | state, detail (system status, transfer status) |
| `book_snapshots` | instrument_id, period_end, side, level | sequence, price, size_base |
| `liquidations` | instrument_id, period_end, venue_event_id | side, qty_base, price, completeness (full, sampled, unknown) |
| `downloads` | url, retrieved_at | bytes, sha256, terms_version, rows |

- `price_type`: trade, mark, index, premium. Funding `kind`: `realised` or `predicted`; only `realised` enters P&L.
- Funding `period_end` is snapped to the venue's dated schedule. `ts_raw` is kept, an offset above 60 s is flagged, and a
  missing stamp is a recorded gap, never a zero rate.
- Volatility is a fraction in code; percent only in charts. Funding above zero means longs pay. A year has 365 days.
- Layout: `data/store/<table>/venue=<venue>/month=<YYYY-MM>/*.parquet`. Writes are atomic (temporary file, then rename).
  Final rows are unique on their key; revised tables (`series`, `asset_daily`) keep every version.
- Two venues are never spliced into one series. A fallback is another instrument, and the result names it.

### 6.4 Data quality

`quality.check(bars, reference)` returns flags, not silent repairs: `outage` (missing bars on an active listing),
`flat_tail` (zero volume after delisting), `outlier` (print far from the median of other venues), `unit` (size does not match
traded value), `duplicate`, `crossed`. The reference is the median of at least two fresh venues. Raw data is never changed;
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
class InstrumentSource(Source, Protocol):
    def instruments(self) -> Batch: ...
class AssetSource(Source, Protocol):
    def asset_daily(self, asset_id, start, end) -> Batch: ...
class BookSource(Source, Protocol):
    def book(self, spec, depth) -> Batch: ...                      # a live snapshot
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
    terms_url: str; read_on: date
```

A recoverable failure returns a `Batch` with a gap and a log line; it does not raise. HTTP 451 means `geo`
and moves to the fallback; 429 and 418 wait; an empty 200 is a gap. 403 means `geo` too, except at Bybit, which also uses it
for its rate limit: wait 10 minutes, retry once, then call it `geo`. A provider without a licence record cannot register, and an unknown
permission is `False`. Services enforce the record: `ml` refuses a source without `allow_ml`, `index` one without
`allow_index`, the API and `export` refuse rows without `redistribute`.

### 7.2 Providers in v1

| Data | First | Second source | Note |
|---|---|---|---|
| spot bars | Binance archive, REST for the tail | Bybit; Bitstamp (USD) once its terms are read | archive keeps dead symbols |
| perp bars, mark, index | Binance | Bybit | Bybit has no bars of closed contracts |
| dated crypto futures | Binance quarterlies | Deribit 1-hour bars (question 10) | both serve expired contracts; CME through `csv` |
| funding | Binance REST and archive | Bybit, Hyperliquid | Hyperliquid was 8-hourly until 2023-06-08, then hourly |
| open interest | Binance `metrics` archive | Bybit | Bybit counts both sides: use the single-sided field |
| volatility index | Binance BVOL archive (from 2023-06) | Deribit DVOL (from 2021-03) | Deribit is off until question 10 is answered |
| option chain | own recorder on Deribit, off until question 10 | none free with daily history | |
| USDT/USD, USDC/USD, reference price | Bitstamp, Kraken | median with Binance | |
| rates, FX, positioning | NY Fed SOFR, Treasury, ECB, CFTC | none needed | COT is published twice a week since 2026-12-16 |
| factor and portfolio returns | Open Crypto Pricing (CC BY 4.0) | none | includes dead coins; coin-level files not confirmed |
| caps and supply | Coin Metrics, **off by default** | volume ranking | CC BY-NC; question 9 |
| venue status | Binance and Bybit system status (`StatusSource`, M1) | none | transfer status needs a key at most venues |
| anything else | `csv` | | ES, NQ, gold, CME curve through the user's own file |

**Kraken and Bitstamp.** Kraken's general terms contain a clause against scripts and data extraction and no licence for its API
was found; Bitstamp's site terms were not retrieved. Until their terms are read in M1 they get the same treatment as Deribit
for stored data: no bars, no collection. The only use before that is a single live quote for the reference price, at the
user's request and not stored. If the terms of either forbid even that, the guard denies every swap until another
USD source is registered. Spot bars then have Bybit as second source.

Not used: Coinbase (terms ban index and ML use), CoinGecko, CryptoCompare, FRED as a stored source, DefiLlama. Yahoo is
not shipped (question 6). `okx` serves instruments and public books for paper trading only.

### 7.3 Recorder

`crypto-quant record` takes one snapshot of each configured item and exits; a scheduler calls it. This survives restarts and
needs no daemon. It is append-only, writes to `data/store/`, and logs every missed slot as a gap. Items, in order of what is
lost per day: Deribit option chain (hourly, **off until question 10 is answered**); Binance `exchangeInfo` and `fundingInfo`
(daily); venue status (hourly, from M1); margin tiers (daily, only with a read-only key, since that endpoint is signed). Liquidation streams need a permanent connection: `record --stream`, optional. The docs give the Windows Task
Scheduler and cron lines; installing them is the author's step (question 3).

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
stamp, so a rebalance after 00:00 pays the 00:00 funding on the old position.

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
  00:00 UTC close, latency 15 minutes, 5-minute bars. With only daily bars the next open is used, the result is stamped
  `approx_fill`, and it is also reported with one more bar of lag. Filling at the same close is a labelled upper bound.
- The formula holds for any `p`, provided that the fill comes before the next funding stamp; otherwise the panel engine
  raises and the event simulator must be used.
- Modes, always named in the result: `fixed_notional` (additive, comparable with the sister project), `compound` (above) and
  `scan` (positions as state: no-trade bands, impact, liquidation).
- `b` is nonzero only for what is borrowed. Dated futures keep the roll mask. Coin-margined legs and collateral currency run
  in `scan` mode.
- Loop over time, vectorised over assets and scenarios on NumPy or CuPy through `backend.array_module`.
- **Delisting.** A perpetual settles at the mean of the index over its last 30 minutes (last mark when the index is missing),
  for longs and shorts alike. A spot long takes a terminal return of -50 % by default, and every report shows 0, -50 and
  -100 %. The haircut is never credited to a short: a short position gains at most what the last traded price gives.
- `listed`, `tradable` and `has_data` are separate masks. A bar with zero volume is not tradable.

### 8.3 Event simulator

`SimBroker` implements the `Broker` protocol, so the same runner drives simulation, paper and live. Event order at equal
stamps: market data, funding, liquidation check, fills, strategy, new orders.

- Limit orders fill only when the price trades **through** them. Filled quantity is capped at 5 % of bar volume. If a stop
  and a target are hit in one bar, the worse one counts. Latency is a required setting without a zero default.
- Liquidation triggers on mark, never on last. Isolated prices, linear: long `(qP0 - W) / (q(1 - mm))`, short
  `(W + qP0) / (q(1 + mm))`; inverse with notional `Q`: long `Q(1 + mm) / (W + Q/P0)`, short `Q(1 - mm) / (Q/P0 - W)`.
  There is no liquidation price for an inverse short with `W >= Q/P0`, nor for a linear long with `W >= qP0`. Cross margin tests `E < sum(mm_i notional_i)` at every mark.
- Auto-deleveraging is not predicted. A scenario hook closes a share (25, 50, 100 %) of the winning legs at a given price.
- Impact is pluggable. Default `0.9 sigma_D sqrt(Q / V_D)` with trailing inputs, shown next to the Hyperliquid 2025-26
  curves; a capacity claim must hold under both.

### 8.4 Counterparty and stress

`counterparty` reports exposure per venue `E_v = max(0, equity at v)`, the loss if `v` freezes
(`(1 - recovery) E_v`, and its positions leave the hedge), and the naked exposure left. Caps are `E_v / total`. The wallet is
its own bucket. The module only advises; no transfer or withdrawal function exists anywhere in the package.
`stress_windows.toml` holds the nine measured windows from 2020-03 to 2026-12, plus hooks for a venue outage of 1, 4 and 14
hours and a stablecoin depeg.

## 9. Research services in v1

Each is a pure module, a service and a CLI command. Defaults below are starting values from the notes, all configurable.

| Service | Method | Honest reading |
|---|---|---|
| **trend** | `s = mean_h tanh(ln(P_t/P_{t-h}) / (sigma sqrt(h)))`, h = 14, 28, 56, 112 days, sigma EWMA half-life 20; long-only by default | best supported, yet its edge over buy and hold after 2023 is not significant; always shown beside a hold of equal volatility |
| **carry** | funding by dated events, basis `ln(F/S)/T`, return on the capital of **both** legs, T-bill hurdle, break-even days, margin and ADL stress | Binance BTC funding fell from 11.9 % (2024) to 3.4 % (2026) a year, gross |
| **funding forecast** | expanding AR(3) against no change | R² near 0.16, no costed profit shown |
| **volatility** | realised measures from 5-minute bars; log-HAR with weekend term and optional implied volatility; EWMA baseline; QLIKE, confidence set | good for one-day volatility |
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
```

- `Context.data` exposes only what `as_of(ctx.now)` allows. The panel engine takes a whole weight matrix (fast) or calls
  `on_bar` row by row (slow); a test asserts that both give equal weights.
- `planner.plan(targets, positions, equity, prices, specs, band) -> list[OrderRequest]` applies lot, tick, minimum size and
  the no-trade band. `schedule` splits a parent into TWAP, POV or Almgren-Chriss children. `tca` reports implementation
  shortfall split into delay, trading, opportunity and fees.
- **One run trades one account at one venue.** `Targets` are shares of `capital`, an amount the user sets for the run; it is
  required in live and capped at the account's equity. A venue account may hold spot and perpetual, which is enough for a
  carry trade. Research, simulation and `counterparty` can span venues; live orders across venues in one run cannot in v1.
- When one leg of a pair fills and the other does not, the run goes to REDUCING and reports the open leg.
- `runner.Runner(strategy, broker, feed, clock)` polls, orders events as in 8.3, updates the ledger, journals
  `(decided_at, input hash, targets)` and calls the strategy. **Replay test**: a recorded day fed to the simulator gives
  identical targets; the difference in fills is the measured model error.
- `monitor` runs two checks before any real order: `stop_limits` (daily loss and drawdown, unrealised P&L, funding and fees
  included, day starting at 00:00 UTC) and `live_vs_sim` (difference between realised and simulated P&L). A breach means HALTED:
  own orders are cancelled, positions stay, and the operator is told.
- **Live is attended in v1.** `trade plan` shows the orders, `trade submit` sends them, follows them until each is final or
  cancelled, reconciles and exits. Only simulation and paper run as an unattended loop. Between two runs an open position has
  no protection from the package, and `trade plan` says so. (question 17)
- Event-driven strategies (`on_event`) come with quoting models in M6.

## 11. Broker layer

### 11.1 Types and protocol

Money and quantities are `Decimal` at this boundary and `float64` inside the engines.

```python
@dataclass(frozen=True)
class OrderRequest:
    client_id: str; instrument_id: str; side: Side
    qty: Decimal | None; quote_qty: Decimal | None          # exactly one
    type: Literal["LMT", "MKT"]; limit_price: Decimal | None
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
class History[T]: items: tuple[T, ...]; complete: bool        # written with TypeVar on Python 3.11

class Broker(Protocol):
    def capabilities(self) -> Capabilities: ...
    def instruments(self) -> Mapping[str, InstrumentSpec]: ...
    def submit(self, request: OrderRequest) -> OrderState: ...      # a refusal is a state, not an exception
    def cancel(self, client_id: str) -> OrderState: ...
    def cancel_all(self, scope: Literal["own", "account"]) -> list[OrderState]: ...
    def order(self, client_id: str) -> OrderState | None: ...       # None: the venue said "no such order"
    def open_orders(self) -> list[OrderState]: ...
    def fills(self, since: datetime) -> History[Fill]: ...
    def account_events(self, since: datetime) -> History[AccountEvent]: ...
    def positions(self) -> list[Position]: ...                      # an absent symbol is "not reported", not zero
    def balances(self) -> list[Balance]: ...
    def account_config(self) -> AccountConfig: ...                  # margin mode, position mode, leverage per instrument
```

- `AccountEventKind`: funding, interest, liquidation, adl, settlement, delisting, transfer, adjustment.
- `Capabilities`: venue, environment (`sim`, `paper`, `testnet`, `live`), order types, times in force, `post_only`,
  `reduce_only`, `quote_qty`, `short`, `lookup_by_client_id`, `id_uniqueness` (none, open, always), `dead_man`,
  `account_event_kinds`, `partial_fills`, `human_approval`.
- The protocol is synchronous; an adapter may run an event loop inside.
- A flag that the venue lacks is refused locally, never dropped. A market order is sent as an IOC limit at the reference
  price plus or minus the collar wherever the venue allows it.
- No amend, withdraw or transfer method.
- Replaying `fills` and `account_events` from empty must reproduce balances and positions. A change without a cause is booked
  as `adjustment`, `unexplained = True`, and halts trading. The package never guesses that it was funding.

### 11.2 Order life

```text
NEW --check fails--> DENIED        NEW --journaled, sent--> SUBMITTED --> ACCEPTED --> PARTIALLY_FILLED --> FILLED
SUBMITTED --> REJECTED | PARTIALLY_FILLED | FILLED | CANCELED | EXPIRED | PENDING_CANCEL
ACCEPTED | PARTIALLY_FILLED --> PENDING_CANCEL --> CANCELED | FILLED | previous state
ACCEPTED | PARTIALLY_FILLED --> CANCELED | EXPIRED        (started by the venue)
```

SUBMITTED goes straight to EXPIRED or CANCELED for an IOC order without a fill and for a swap that was never sent or is
proven dead. `unresolved` is a flag on SUBMITTED and PENDING_CANCEL, set by a timeout, and on restart for
every intent without a final answer. Only evidence from the venue or a journaled decision
of the operator clears it. A late fill after CANCELED or EXPIRED is legal. An overfill is recorded and halts trading. Fills
are unique by venue, account, instrument and `venue_trade_id`.

**Submit.** (1) Quantise and check; on failure DENIED. (2) Write the intent to the journal and `fsync`; if that fails, do not
send. (3) Send once, library retries off. (4) On a timeout, 5xx or unreadable answer set `unresolved` and look up by
`client_id`. (5) Found: adopt. Not found: stay unresolved. Resend only the same id, and only where ids are unique for ever or
after an `expires_at` that the venue enforces. (6) While an order is unresolved there is no new risk in that instrument, and
its full quantity counts against the limits.

`client_id` is derived from run, decision time, instrument and child number, so a restart produces the same id. The quirk
record renders it in the form each venue accepts.

### 11.3 Safety layer

It wraps every broker, so paper runs the same path as live.

- **Paper by default.** [author] `mode = "paper"` when the config is silent, and no key is read.
- **Dry run**: real reads, full checks, payload written to the journal, order endpoints blocked at the transport.
- **Three opt-ins for live**: `mode = "live"` in the config, an environment variable with the **exact account id or wallet
  address**, and the `--live` flag. The HTTP API has no order route at all.
- **Environment check** on connect: host or port and the returned account id must match the expected environment.
- **Limits**, all required in live, with no default: `max_order_notional`, `max_position_notional`, `max_gross_notional`,
  `max_open_orders`, `max_orders_per_minute`, `max_daily_loss`, `max_daily_cost`, `max_leverage`. A missing limit is a configuration error.
- **Margin settings**: perpetuals trade only with isolated margin and one-way position mode. The adapter reads the settings
  and refuses to trade when they differ or when leverage is above the limit; it never changes them.
- **Price collar** against a fresh reference; a stale or missing reference denies.
- **Trading state**: ACTIVE, REDUCING (only orders that shrink a position), HALTED (cancel and query only). HALTED and
  REDUCING are journaled with their cause and survive a restart; only `trade resume` by the operator raises the state.
- **Kill switch**: a `HALT` file and `crypto-quant trade halt`, checked before every send. It survives a restart and is
  cleared by hand. An error while checking means HALTED. It cancels our orders and does not flatten unless asked.
- **Dead-man timer** where the venue has one. It cancels every order of the account, so use a separate sub-account.
- **Keys**: read and trade only, withdrawal off, IP allowlist. Secrets are wrapped in a type whose `repr` is masked.
- **Journal**: append-only JSONL per day and environment: intent, answer, state change, fill, check result, configuration
  hash, library versions.

**Restart.** HALTED until: load the journal; query open orders, fills with an overlap, positions, open orders again; match by
client id, then venue id; apply unseen fills; compare the sum of fills with the venue position. Unknown venue orders are
reported and counted in the limits, never cancelled. With nothing unresolved the state from
before the restart returns: ACTIVE only if no halt or reduction was journaled. Otherwise it stays REDUCING or HALTED until the
operator acknowledges.

### 11.4 Adapters

| Adapter | v1 status | Tested without money by |
|---|---|---|
| `SimBroker` | M2 minimal, M4 full | planted answers |
| `PaperBroker` | M4; same matching core, live public data | same bars and costs give the same result as the simulator |
| `CcxtBroker`: Binance, OKX | M5a | golden payloads offline; spot cycle on the Binance spot testnet (GitHub login); perpetual cycle on OKX demo (needs an OKX account) and, if the author has a Binance account, on Binance demo futures |
| `IbkrBroker` (`ib_async`): CME crypto futures | M5a, **experimental** | a fake client only, until the author has a funded account; paper port by default |
| `KyberBroker`: Base, then Polygon | M5b | synthetic payloads; a local fork for approval, allowance and pins; a full swap on the fork only after consent, with calldata kept out of the repository |
| `CcxtBroker`: Bybit, Deribit, Hyperliquid | M5c, after 0.2 | same as above; Hyperliquid's testnet needs a prior real deposit |

**Products in 0.2**: spot and linear (USDT or USDC) perpetuals on Binance and OKX. Coin-margined contracts, dated futures and
options are research-only at exchanges. IBKR trades CME crypto futures; its collar uses the live IBKR quote and also the spot
median in a wider band, so without a live quote the order is denied.

The venues are the author's; their order is my proposal (question 5). Hyperliquid through `ccxt` needs an override that stops two extra signed
actions; it is part of its quirk record.

## 12. Self-custody: MetaMask and KyberSwap

Decided by the author: the user's own MetaMask wallet, KyberSwap, Base and Polygon first, interfaces for more. The local page,
the guard and its thresholds, exact approvals and the consent switch are my design.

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
- `TxGuard`: a pure function `(intent, call, reference, chain state) -> Approved | Denied(reasons)`.
- `MetaMaskPage`: the first `Signer`, a short-lived local page started by the CLI, separate from the HTTP API. Its routes map
  one to one to the methods of the desk.
- `ChainReader`: read-only `web3`: balances, allowance, `eth_call`, receipts, logs. The package imports no signing or raw
  broadcast function, and a static test proves it.
- `chains.toml`: per chain the id, RPC URLs (two), router, executor and code hashes, token pins `(address, decimals)`,
  confirmation time, maximum notional, `poa`, `public_mempool`. First entries: Base (8453) and Polygon (137). [author]

### 12.2 Flow

1. **Connect first.** The CLI checks limits, HALT and pins, journals the intent and opens the page. The user picks the wallet
   and connects. No quote exists yet, so nothing can go stale.
2. **Approval**, only if the allowance is too small: the **exact** amount, as its own journaled transaction and its own click.
   The desk waits until the new allowance is visible on chain. An allowance above the trade amount stops the flow and offers
   to reduce it.
3. **Quote.** The user presses "Get quote". In this order the desk reads the allowance and balance again, quotes and builds,
   fetches the independent price, runs `TxGuard`, simulates with `eth_call` and estimates gas. The page shows the decoded
   swap with a 15-second countdown.
4. **Refresh.** After the countdown the button becomes "Refresh quote", which repeats **all** of step 3. Each offer has its own
   release token and voids the previous one.
5. **Send.** On the click the desk checks the quote age and HALT again, and fetches the independent price again when it is
   older than 10 s, repeating the price check. It compares the wallet's current account and network with the intent; a
   difference is DENIED and voids the offer. Under a lock per account that works across processes, it checks again that no
   other transaction is handed out and unresolved and that the limits hold, writes `HANDED_OUT` with the account nonce to
   disk, and **then** releases the transaction, which carries `from` and `chainId`. An approval is released the same way. MetaMask asks the user and broadcasts. Time spent in the MetaMask window is bounded by the 180 s deadline and
   the minimum output, not by the quote age. After a release no refresh is possible until it is resolved.
6. The returned hash is only a hint. The order is FILLED when the chain shows the same recipient, data and value, a success
   receipt and a matching `Swapped` event, after the chain's confirmation time.
7. A lost hash is found by the route id in the router's `ClientData` event, or by nonce. The order is EXPIRED only when a
   finalized block is past the deadline and neither shows it. Until then no other order may start.
8. `Refused` and `Unknown` from the page are journaled as claims; for a released swap only steps 6 and 7 end the order. So after
   a real refusal the next swap waits for finality: seconds on Polygon, about 16 to 23 minutes on Base.
9. **An approval has no deadline.** Once released it stays unresolved until it is mined, its nonce is used by another
   transaction, or the operator acknowledges it. After a restart or an abandoned swap the allowance is read again and a
   revoke is offered.

**Independent price**: median of Binance (times USDT/USD), Bitstamp and Kraken in USD, converted to the token received with
USDC/USD from two sources. At least two must be fresh and agree within 50 bps, and USDC must be within 100 bps of one dollar;
otherwise DENIED.

**Paper** uses routes only, with the same guard on tokens, price and size, and needs no wallet. It fills at the worse of the
quote and a second quote taken after a chosen delay, adds gas, and never calls `build`, which can consume live market-maker
quotes. It needs the consent of 12.5 like any other request.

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
- a minimum output below `amount * independent price * (1 - 100 bps)`;
- slippage above 100 bps (default 50), a reference older than 10 s, a quote older than 15 s at the click, a deadline beyond
  180 s (the reference age is measured when the guard runs, at the quote and at the click);
- a failed simulation, too little native coin for gas, or a trade above the chain's maximum (100,000 USD on Polygon) or the
  daily cost budget.

### 12.4 Page security

New random port per session, bound to 127.0.0.1 with exclusive use; exact `Host` with port; `Origin` and `Sec-Fetch-Site`
checked on POST; a 256-bit session token in the URL fragment, single use, 60 s to open the page, then exchanged for a new
256-bit secret that lives in page memory for 10 minutes, travels in a header on every request, is compared in constant time and
is never a cookie; strict content policy with no third-party code; text
written with `textContent`; wallet chosen through EIP-6963. The docs ask for a separate browser profile that holds only
MetaMask, and a wallet that holds only trading money. Local malware is out of scope; the wallet's own screen is the last
defence.

### 12.5 KyberSwap terms

The terms of 2026-09-01 prohibit third-party applications and automated access without written consent, and in another clause
offer the public API without a separate agreement. The two do not fit together, and calling the contracts directly does not
avoid the clause. So:

- the adapter is developed on synthetic payloads and its network access is off by default, paper quotes included;
- turning it on needs `[brokers.kyber] consent = "<reference to the consent>"`, written by the author (question 7);
- no recorded quote enters the repository;
- if consent does not come, 0.2 ships the guard, page and interfaces without the KyberSwap network adapter, and another
  aggregator can be registered behind `SwapQuoter`.

## 13. Interfaces

**CLI** (`crypto-quant`): `data fetch|status|gaps`, `record`, `instruments`, `universe`, `carry`, `trend`, `vol`, `index`,
`factors`, `backtest`, `simulate`, `validate`, `risk`, `paper run`, `trade plan|submit|status|reconcile|halt|resume`,
`wallet quote|swap|allowance|revoke`, `serve`.

**HTTP API** (`/v1/...`, FastAPI, 127.0.0.1:8766): the research services and read-only data. No order, wallet or raw-row route
for restricted data.

**Config**: same search order as the sister project: argument, `CRYPTO_QUANT_CONFIG`, `./config.toml`, defaults. Other
variables: `CRYPTO_QUANT_HOME`, `CRYPTO_QUANT_DEVICE`, `CRYPTO_QUANT_LIVE_ACCOUNT` and one key pair per venue. All documented
in `.env.example`.

**Dependencies**: core `numpy, pandas, pyarrow, requests`. Extras: `cli` (typer, rich), `stats` (arch, statsmodels), `api`
(fastapi, uvicorn), `viz` (plotly), `ccxt` (`>=4.5.98,<4.6`), `ibkr` (`ib_async>=3.1,<4`), `evm` (`web3>=8,<9`, eth-abi,
starlette, uvicorn), `gpu` (cupy), `all` (everything but `gpu`).

**Errors**: every exception derives from `CryptoQuantError`.

## 14. Tests

- Offline by default. Markers `live`, `testnet`, `ibkr_paper` and `fork` are opt-in and never run in CI.
- **No real exchange payload is committed.** Fixtures copy the shape of a payload with invented numbers.
- **Contract suites**, one per protocol, run against every registered implementation. Data: schema, UTC, unique keys, gap
  reported, pagination, licence record. Broker: idempotent submit, lost answer, late and duplicate fills, cancel racing a
  fill, replay from empty.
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
| the three live opt-ins, 8 combinations | exactly one sends |
| guard, one mutation at a time | DENIED, each with its own reason |
| dishonest API, quote and minimum both 10 % low | DENIED by the independent price only |
| USDC at 0.90 USD | DENIED |
| page: wrong host, port, origin; reused or expired token; request without the session secret | refused |
| loss limit breached, then a new `trade submit` | still HALTED |
| two processes click at the same time on one account | exactly one transaction is released |
| account or network changed between quote and click | DENIED, offer void |
| page reports a refusal, then the transaction appears on chain | FILLED; no second swap was possible |

- **GPU**: panel engine, sweep and bootstrap agree with the CPU within a stated tolerance, with a recorded benchmark in
  `scripts/`. The CPU is the reference and CI needs no GPU.

## 15. Notebooks, charts, README

### 15.1 What may be shown

Nearly all exchange data may be stored locally but not redistributed, and an interactive plotly chart carries its data inside
the notebook. The rule: [default]

| Class | Data | Committed output |
|---|---|---|
| **open** | synthetic world, Treasury, ECB, CFTC, Open Crypto Pricing; NY Fed once its conditions are read | interactive plotly |
| **chart-only** | Binance **archive** (not REST), whose terms allow free, ad-free charts and aggregate statistics | static PNG and aggregate tables, source named under the chart |
| **local** | everything else: Binance REST, Deribit (its terms cover derived data too), Bybit, OKX, Hyperliquid, Bitstamp, Kraken, Coin Metrics | nothing; the cell says how to run it |

- The class follows the rows: every `Batch` and every result keeps the set of sources it came from, and the strictest one
  wins. The caller does not declare it.
- Only two helpers may produce committed output from data: `show(fig)` and `show_table(aggregate)`. Both stamp the output
  with its sources and pick the allowed form; for chart-only data `show` renders the PNG at once and no plotly data is saved.
- A test scans the committed notebooks and fails on any cell output without a stamp, printed text included (a short allowlist
  covers plain status lines), on any local source, and on plotly data from a source that is not open.
- The asset class of a coin (crypto, stable, wrapped, tradfi) comes, for published notebooks, from a dated symbol map that we
  write and maintain in `instruments.toml`, not from Binance REST. Otherwise notebooks 05 and 12 would become local.
- `NOTICE` holds the attributions of ECB and Open Crypto Pricing and the licence of the Binance-derived images (CC BY-NC-SA
  4.0). The Treasury and NY Fed pages are read before any seed is committed.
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
| 01 | Tour and gallery: from raw bars to a validated book | open + chart-only | M3 |
| 02 | What do raw data hide? Outages, units, bad prints (cross-venue part local) | chart-only | M1 |
| 03 | Do the two engines agree, funding included? | open | M2 |
| 04 | How good does the best of N look on pure noise? | open | M2 |
| 05 | How much of momentum is the choice of universe? | chart-only | M2 |
| 06 | How much capital does a hedge really need? | chart-only | M2 |
| 07 | Does carry still beat a T-bill? | chart-only | M3 |
| 08 | Does trend pay after 2021? | chart-only | M3 |
| 09 | Volatility target: booster or seat belt? | chart-only | M3 |
| 10 | What forecasts volatility? (implied part local) | chart-only | M3 |
| 11 | Which VaR survives crypto? | chart-only | M3 |
| 12 | Index: does the formula matter, or the coin list? | chart-only | M3 |
| 13 | Does one coin make the factor? | chart-only | M3 |
| 14 | Life of an order: faults, restart, a frozen venue | open | M4 |
| 15 | A swap from your own wallet: quote, guard, paper | open | M5b |

Two more, the Brazilian premium and the fair value of the B3 bitcoin future, wait for the terms of B3, Mercado Bitcoin and
Upbit. They do not hold a release. The others in the synthesis belong to M6 to M8.

### 15.4 README and docs

README in the order of the sister project: logo, one-line promise, status, bullet list of what it does, hero chart, a diagram
of the flow, quick start in five commands, list of notebooks with one line each, one section per feature with a chart and its
honest reading, gallery, data sources and licences, safety of live trading, limits, development. Its results come from the
executed notebooks; a test checks that each figure and number it quotes exists there.

Also: `sdk_quick_start.md` (context, math, runnable code per service), `llms.txt`, `llms-full.txt`, `AGENTS.md`, `CLAUDE.md`,
`GEMINI.md`, `CHANGELOG.md`, `docs/` (vision, architecture, roadmap, development, future features), and guides for the
recorder, live trading and the wallet. Docs tests run the code of the quick start.

## 16. Questions for the author

The default applies until the author answers. Questions 1, 2, 4 and 5 should be settled when approving this document; 3 and 10 cost data every day they wait.

| # | Question | Default used here | If the answer differs | Needed by |
|---|---|---|---|---|
| 1 | Personal or commercial use? | personal, non-commercial, public MIT repository | Binance charts and Coin Metrics leave the project; several terms need a contract | approval |
| 2 | Python floor? | 3.11 | 3.10 freezes old versions and keeps an unsupported web stack | approval |
| 3 | Where does the recorder run? | this PC, through Task Scheduler, accepting gaps | an always-on machine gives option history without holes | M0 |
| 4 | Own simulator or NautilusTrader? | own | sections 8 and 10 are redesigned | approval |
| 5 | Venue order? | Binance, OKX, IBKR (experimental) and KyberSwap in 0.2; Bybit, Deribit, Hyperliquid after | the named venue moves to M5a | approval |
| 6 | Yahoo as an opt-in for ES, NQ, gold, against its terms? | no; user files | one more provider, off by default | M8 |
| 7 | Will you ask KyberSwap for written consent? | network access stays off | see 12.5 | M5b |
| 8 | Limits of the first real trades | none proposed; live refuses to start | | M5a |
| 9 | Accept Coin Metrics' terms for local use? | off | cap-weighted index becomes possible, local only | M3 |
| 10 | Deribit's membership terms ban "systematic or automated data collection" and limit data to personal use; it is not settled whether they bind a visitor without an account. Accept that for the hourly option-chain recorder, DVOL and a back-fill of two years of option trades? | no: all Deribit collection is off | the recorder starts at once; without it M6 has no chain history of its own, and it cannot be bought back for free | M0 |
| 11 | Do you have a funded IBKR account with CME crypto? | no | the adapter can leave `experimental` | M5a |
| 12 | Which venues may you legally use where you live? | not assessed | | M5a |
| 13 | Alpaca paper as a throw-away test target? | no | | M5a |
| 14 | May a few B3 rows be committed as a test fixture? | no; synthetic rows | | M3 |
| 15 | Any paid data? | none | | |
| 16 | Package name for PyPI? | `crypto-quant` in the repository, not published | `crypto-quant` is free, but `cryptoquant` exists there and CryptoQuant is a known company: PyPI may refuse the name as too similar | first publish |
| 17 | Should live trading ever run unattended? | no in 0.2; each live pass is started by the user | a supervised loop, heartbeats and stop orders resting at the venue enter M4 | M4 |
| 18 | (a) A GitHub login for the Binance spot testnet? (b) Accounts at OKX and Binance, for demo keys of perpetuals? | neither; the products ship `experimental` and refuse live | (a) proves Binance spot; (b) proves OKX and the perpetuals | M5a |

## 17. Milestones

Each milestone gets its own plan, built test first, and ends with `make check` green, docs in sync and its notebooks executed.

| M | Content | Done when |
|---|---|---|
| **M0** Foundations | skeleton, tooling, CI, errors, config, time and instrument model, storage, synthetic world, Binance `InstrumentSource`, Deribit `OptionChainSource`, `record` command, chart template and licence-aware `show` | contract suites run on the synthetic provider; the recorder writes and reports its gaps |
| **M1** Data | providers of 7.2, `as_of`, calendars, quality, universe, licence enforcement, seed | each dataset builds with Binance disabled and names what is lost; nb 02 |
| **M2** Accounting | ledger, funding, margin, panel engine, the types of 11.1, minimal `SimBroker`, one frozen momentum rule, performance, validation with CPCV, study protocol | the 1e-12 tests; nb 03 to 06 |
| **M3** Research | trend, carry with dated futures and rolls, volatility, index, factors, portfolio, tail risk, chart gallery, CLI, API, README | nb 01, 07 to 13; **release 0.1** |
| **M4** Execution core | journal, risk gate, reconcile, full simulator, paper, planner, schedule, TCA, runner, monitor, counterparty | fault injection passes; nb 14 |
| **M5a** Exchanges and IBKR | ccxt for Binance and OKX, IBKR on a fake client | golden payloads; then, per product, either a full demo cycle passes (question 18) or it ships `experimental` and refuses live |
| **M5b** Wallet | chains, guard, paper, page; then, with the author at the PC, a small trade on Base, then Polygon | guard and page tests; nb 15; **release 0.2** |

M3 and M4 are independent after M2, and M5a and M5b after M4. Research-only users can stop at 0.1.

**No real order on any venue** before M4 is complete, the replay test is green, the two monitors run and the author has typed
the limits. The first real trade is made by the author, never by an agent.

**Outline of what follows**, one spec each: **M5c** Bybit, Deribit, Hyperliquid adapters. **M6** options (Black-76, SVI,
model-free variance, variance premium), quoting models, LVR, queue replay: release 0.3. **M7** event studies, AMM and lending,
venue notices. **M8** Kalman and OU residuals, regimes, macro gate, labels and sizing, decay monitor, price discovery and
liquidations: release 0.4.

Coverage of the author's brief: rows A1 to C9 of the Gemini digest and D1 to D7 are mapped to module, data and milestone in
synthesis section 3.2; D8 is the study protocol of section 9. Several rows have a module and no notebook. Claims that the
research refuted (the CME weekend gap since 2026-05-29, half-life as a test) or that cannot be observed (signed dealer gamma)
ship as a documented finding, not as a signal.

Notebook numbers here replace those of the synthesis: 02 = 1, 03 = 2, 04 = 3, 05 = 4, 06 = 5, 07 = 6, 08 = 7, 09 = 8,
10 = 10, 11 = 11, 12 = 9, 13 = 23, 14 = 14, 15 = 15; 01 is new.

## 18. Left to the builder

File-level structure inside each module, names of private helpers, caching, retry timing within venue limits, batch sizes,
the shape of the synthetic generator beyond the tests' needs, colours within the rules of 15.2, exact wording of docs, and the
order of tasks inside a milestone. Any change to sections 2, 6, 8, 11 or 12 goes back to the author.

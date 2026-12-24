# NautilusTrader as the event backtest engine

Date: 2026-12-24. Question: can NautilusTrader replace the planned event simulator (design 8.3), agree with our ledger
(8.1) and panel engine (8.2), and what is left for us to write?

Marks: **[run]** executed for this note with synthetic data, **[code]** read in the source of the tag, **[doc]**
documentation of the tag, **[page]** web page or API. Three engines were tested, on Windows 11:

| Name here | What | Python |
|---|---|---|
| **v1** | 1.231.0, the documented Cython engine (`nautilus_trader.backtest.engine`) | 3.12.10 |
| **v1-rust** | the Rust engine in the same wheel, `nautilus_trader.core.nautilus_pyo3.backtest` | 3.12.10 |
| **v2** | 2.0.0rc11, Rust with PyO3 | 3.13.14 |

A fact without an engine name holds for v2. The licence part is engineering advice, not legal advice.

## 1. Verdict

1. **Yes, but only v2.** The engine that "latest release on Python 3.12" gives, v1, **never pays funding and says
   nothing about it** [run], although its own documentation describes funding settlement [doc]. Its venue config
   accepts `liquidation_enabled` and its node ignores it [code]. A silent loss of funding is an anti-goal of design
   section 2. v2 and v1-rust settle funding correctly [run].
2. **The decided floor of Python 3.12 can stay, but the event engine cannot run on it.** v2 needs Python >= 3.13 since
   rc7 [page]. Recommended: keep the package at `>=3.12`, put Nautilus in an optional extra with the marker
   `python_version >= "3.13"` (it locks and installs as intended [run]), and run the event engine, paper and live on
   3.13. The author confirms (section 6, point 1).
3. **Accounting parity is proven.** Against an independent `Decimal` ledger, v2 is within 8 units of 1e-8 USDT in runs
   of up to 2,999 fills and 1,496 funding payments [run]. Against the panel recursion, equity agrees to 4e-12 relative
   over 200 rows, **if** the panel uses the weights that remain after lot rounding [run].
4. **Our ledger stays the truth, Nautilus supplies fills.** Its public events are enough: a replay reproduced four
   balances to within 1 unit of 1e-8, split into price, slippage, fees, funding, borrow and liquidation [run].
5. **Turn its liquidation off.** It holds maintenance margin at the entry price: a long is closed at 45,250 instead of
   45,226.13, and a 1x inverse short, which can never be liquidated, is liquidated (at 10 million USD in the tested
   case) [run]. It has no isolated margin. A watcher of ours of about 20 lines hits the known values exactly [run].
6. **Speed is acceptable.** One year of 5-minute bars for 100 instruments: with bars only, 12 to 20 s and 3.4 GB; with
   the complete setup proposed here, 66 to 118 s and 6.8 to 8.8 GB [run]. v1 is 12 to 52 times slower than v2 [run].
7. **Four default behaviours are traps**: funding settles after the fills of the same instant, an off-grid funding
   stamp is dropped with only a DEBUG log line, an order released in a data gap fills at a stale price, and a market
   order fills in full whatever the volume. Each has a remedy, and all remedies were run together in one engine
   against the known answers (2.4).

## 2. Findings

### 2.1 Accounting parity (question 1)

Linear perpetuals on four instruments with prices from 0.12 to 50,000, random market orders every hour, fee 5 bp, mark
different from last, funding every 8 hours on the mark. The ledger is design 8.1 in 50-digit `Decimal`, driven by the
actual fills. Difference = Nautilus equity minus ledger equity, in units of 1e-8 USDT, account of 1,000,000 USDT
[run]:

| Fills | Funding payments | v1 | v1-rust | v2 |
|---|---|---|---|---|
| 299 | 148 | funding missing (30.44 USDT); -36 without it | 2.6 | 7.6 |
| 2,999 | 1,496 | funding missing (877.41 USDT); -324 without it | -10.3 | 0.7 |

- The only source of error in v2 is rounding: each commission and each funding payment is rounded to the precision of
  the currency; the largest single error was 0.5 unit [run]. The drift of v1 is larger and has one sign.
- **Panel recursion 8.2**: 5 instruments, 200 daily rows, decision at 00:00, fill at 00:15 at a price different from
  the mark, three funding stamps a row, account of 100,000 [run]:

| Lot | Weights in the panel | Largest relative difference in equity, any row |
|---|---|---|
| 1e-6 | recomputed from rounded quantities | 2.7e-12 (v2), 3.7e-12 (v1-rust) |
| 1e-3 | recomputed from rounded quantities | 9.1e-13 |
| 1e-6 | raw | 1.3e-8 |
| 1e-3 | raw | 1.0e-5 |
| 1 | raw | 8.5e-3 |

- **Tolerance for the cross-engine test.** Absolute, per settlement currency with `d` decimals: `10^-d (n_fills +
  n_funding + n_open) + 1e-15 turnover`. The largest error seen was under 2 % of it. The panel must be fed the
  realised weights `n M / Em`. The gap with raw weights measures lot rounding: report it, do not assert it.
- **USD has 2 decimals.** The fee of a 25 USD order at 5 bp, 0.0125 USD, is booked as 0.01 [run]. Fix, tested:
  `Currency.register(Currency("USD", 8, 840, "US dollar", CurrencyType.FIAT), overwrite=True)` before any instrument
  exists; the fee is then 0.0125. USDT, USDC and BTC have 8.
- With high precision, money, price and quantity are 128-bit integers with 16 decimals; v1 on Windows has 64 bits and
  9 [run].

### 2.2 Funding (question 2)

Rule in the source: the payment is `-n x mark x rate`; the price is the last cached `MarkPriceUpdate`, or the middle
of the book when there is none [code, run]. All cases below gave the same result in v2 and v1-rust [run].

| Case | Result |
|---|---|
| stamp on the grid, mark 101 | paid on 101 |
| mark with the same time stamp, before or after in the list | that mark is used: funding settles last |
| position opened 1 ns before the stamp | pays |
| **opened by a timer or by data exactly at the stamp** | **pays; design 8.1 says it must not** |
| **closed by a timer exactly at the stamp** | **does not pay; design 8.1 says it must** |
| opened 1 ns after the stamp | does not pay |
| **stamp 3 s late, `interval=480`, no `next_funding_ns`** | **no payment; only a DEBUG log line [code]** |
| **4-hour stamp labelled `interval=480`** | **no payment** |
| **no interval and no `next_funding_ns`** | **no payment** |
| stamp 3 s late, `next_funding_ns` = its own stamp | paid once |
| `next_funding_ns` in the past | the run stops with `RuntimeError: Late funding boundary` |
| two updates for one boundary | the last rate wins; an exact duplicate is paid once |
| 8 h, then 4 h, then 1 h stamps in one run | all paid |
| negative rate on a short | the short pays |

**Remedy.** Feed every realised rate at `s - 1 ns` with `ts_event = ts_init = next_funding_ns = s - 1 ns`, where `s`
is our snapped stamp. It ignores the interval, and the position just before `s` pays [run: closing at `s` pays,
opening at `s` does not].

- **The price must move with it.** At `s - 1 ns` a mark stamped `s` is not known yet; the one before would be used.
  Feed the settlement mark at `s - 1 ns` too. Whole remedy tested with an old mark of 90 and a settlement mark of 101:
  closing at `s` pays 1.01, opening at `s` pays 0 [run].
- **Oracle price (Hyperliquid).** Do not feed the oracle as a mark: stops and the liquidation watcher would see it.
  Scale the rate instead: `rate x oracle / mark`. Result -0.77266648 against -0.772666478 wanted [run].
- **Strategies are not told.** `PositionAdjusted` is filtered out before the Python callbacks [code], and no event
  arrived through topic subscriptions [run]. After the run it is in `position.adjustments()`. When a netting position
  is closed and reopened, the old payments move to `cache.position_snapshots()`: read both, or money disappears [run].

### 2.3 Contracts, collateral and accounts (question 3)

- **Inverse.** 1x short of 50,000 USD with 1 BTC: equity is 50,000.00 USD at 25,000, 40,000, 80,000 and 200,000 [run].
  A round trip with fees and funding ends at 0.62543750 BTC, as computed by hand [run]. v1 misses the funding.
- **Several venues and currencies in one run**: USDT at one venue, USDC and BTC at another, each with its own correct
  balance [run]. There is no total across currencies: `E = sum X_k C_k` and `collateral_fx` stay ours.
- **Spot plus perpetual in one account does not work as a wallet.** A CASH account refuses perpetuals [run]. In a
  MARGIN account a spot purchase is booked like a contract: USDT stays unchanged, no coin appears, and coins that are
  not held can be sold short without interest [run].
- **Remedy**: two Nautilus venues, for example `BINANCE_SPOT` (CASH) and `BINANCE_PERP` (MARGIN). Buying 1 BTC at
  50,000 with 60,000 USDT and a 0.1 % fee then leaves 9,950 USDT and 1 BTC [run]. Shared collateral is not modelled:
  the `margin` module must test it from outside. A fee in the bought coin works through a custom fee model [run].
- **A resting sell stop locks the coins in a CASH account.** The exit order is then `OrderDenied` with
  `CUMULATIVE_NOTIONAL_EXCEEDS_FREE_BALANCE`, also when it follows `cancel_all_orders` in the same callback; it passes
  once the cancel is confirmed [run]. A stop with `reduce_only=True` locks nothing and is accepted here [run], while
  Binance spot has no such flag and the OKX adapter denies it for spot [doc]: never use it in a spot backtest.
- `allow_cash_borrowing=True` permits negative balances, without interest [run]. A `SimulationModule` that returns
  `Money` books interest [run].
- **If `default_leverage` is omitted, margin accounts get 10x** [doc, run]. Always pass it.

### 2.4 Fills (question 4)

**Touch or through** [run, all engines]. Buy limit at 95, fill price always 95.00:

| Lowest price | `prob_fill_on_limit=1.0` (default) | `0.0` |
|---|---|---|
| 95.01 | no | no |
| 95.00, bar data | fills | **no** |
| 95.00, ask of a quote | fills | fills, because the ask reached the limit |
| 94.99 | fills | fills |

So `prob_fill_on_limit=0.0` is exactly our rule for bars.

**Quantity.** Each of the four points of a bar shows a quarter of the volume. A market order for 1,000 against a
volume of 100 fills 25 at the price and **975 one tick worse** [run]. `liquidity_consumption=True` does not change
that for market orders [run]. The 5 % cap needs a `FillModel` that returns an own `OrderBook`, plus a
`SimulationModule` whose `pre_process` sees the bar first [run]. Known answer: limit 95 for 1,000, volumes 100, 200,
1,000, 1,000, lows 94, 94, 95, 94: fills 5, 10, none, 50. Two orders in the same bar share the cap [run]. The rest of
a market order stays `PARTIALLY_FILLED` and **never fills in later bars** [run]: send it as IOC, which cancels the
rest [run], and let the executor decide about a new order.

**Stop and target in one bar.** The default path is open, high, low, close, so a long closes at its **target** [run].
`bar_adaptive_high_low_ordering=True` visits the nearer extreme first [run]. Neither is "the worse one counts".
Options: run both orders and report the worse, or flag bars that contain both levels. v1-rust ignores the adaptive
flag [run].

**First open at or after decision + 15 minutes.** Planted opens; wanted 103.00 at 15 min, or 104.00 at 20 min when
that bar is missing [run]:

| Setup | Fill | If the bar is missing |
|---|---|---|
| bars only, order in `on_bar` | 99.50 at 0 min: the decision close | |
| bars only, latency 15 min or timer at 15 min | 102.50: the previous close | |
| bars plus a quote at each open, latency exactly 15 min | depends on the order of the list | 102.50 at 15 min, stale |
| bars plus quote at open + 1 ns, **timer** at 15 min + 1 ns | 103.00 | the previous close or open, **stale** |
| bars plus quote at open + 1 ns, latency 15 min + 1 ns | 103.00 | 104.00 at 20 min |
| the same, with any timer or funding settlement inside the gap | 103.00 | 102.50 at 17 min, **stale** |
| the same, with HALT and TRADING status around the gap | | order **rejected** |
| **quote at open + 1 ns, latency model that knows the open stamps** | **103.00** | **104.00 at 20 min, timer or not** |

Use the last row: a Python `LatencyModel` whose insert delay ends at the first existing open quote of the instrument
at or after decision + 15 minutes. It uses the time stamp only, never the price. After the run, assert that every such
fill price equals the open quote of its time.

**All settings in one engine.** Run separately, the remedies hide three collisions. The rules that resolve them:

1. The latency model lets orders of the liquidation watcher and the ADL hook through at once (a shared set of order
   ids); otherwise they would wait for the next open. The watcher sends one order per position.
2. The cap is **one allowance per bar interval**, set when the open quote passes and used by fills at the open and
   inside the bar. The simulator looks up the volume of that bar; the strategy never sees it. Reset at the bar close,
   the cap would give a fill at the open the leftover of the previous bar.
3. `prob_fill_on_limit=0` does not stop a touch by a quote, so an open equal to the limit would fill. The fill model
   returns an empty book unless the price is strictly through the limit.

One script with all of it gave [run]: 103.00 at 15 min; 104.00 at 20 min with the bar missing and a timer or a funding
settlement in the gap; cap 5, 10, none, 50, also when two orders share it; no fill on an open equal to the limit;
liquidation at 45,226.13 and 54,726.37 with one order, filled in the same nanosecond, cash 0; funding -1.01 and 0.

**Latency** otherwise: `StaticLatencyModel`, or a Python subclass with separate insert, update and cancel delays
[run].

**No quote yet means a denied order, not a delayed one.** A market order for an instrument that has a mark but no quote
or bar so far is `OrderDenied` with `MARKET_PRICE_UNAVAILABLE`, before the latency model is asked [run]. Feed at least
one bar or quote before the first decision, and let `replay` fail on any `OrderDenied` that the planner did not expect.

**Bad precision is dropped.** A bar with one decimal too many is skipped with a log line and the next order fills at
the older price [run]. The only trace in the result is `summary["execution.skipped_precision_mismatch"]`: fail unless
absent.

### 2.5 Liquidation, stops, ADL, outage, delisting (question 5)

`q=2, P0=50000, W=10000, mm=0.005`, `StandardMarginModel`. Mark scanned in steps of 0.5 (1 for inverse), and of 0.01
for our watcher, so a trigger is the first step beyond the limit [run]:

| Case | Design 14 | Nautilus v2 | Our watcher in v2 |
|---|---|---|---|
| linear long | 45,226.1307 | 45,250.0 | 45,226.13 |
| linear short | 54,726.3682 | 54,750.0 | 54,726.37 |
| inverse long, `Q=100000, W=0.5` | 40,200 | 40,160 | 40,199.99 |
| inverse short, `Q=100000, W=0.5` | 66,333.33 | 66,226 | 66,333.34 |
| inverse short with `W = Q/P0` | none | **liquidated** at 10,000,000 | none up to 1.6 billion |

- Cause: maintenance margin is computed when the position changes, on the entry price. A custom `MarginModel` is not
  called again when the mark moves [run], so it cannot repair this.
- The default `LeveragedMarginModel` also divides maintenance margin by leverage: at 100x the long survives to 45,002
  [run].
- Trigger: the mark in v2; the last price in v1-rust with default settings [run]. Scope: all positions of one
  settlement currency; no isolated margin [code]. Fill: at the market, so equity can end negative (-30,000 after a gap
  to 30,000) [run]. The normal commission is charged; there is no setting for a liquidation fee [run, doc].
- **Own watcher, tested**: a strategy receives `on_mark_price`, tests `equity < mm x notional` and sends a reduce-only
  market order with the tags `LIQUIDATION` and `PX=<price>`. The fill model reads `PX=` and fills in full at that
  price, here the bankruptcy price: cash ends at 0 [run].
- **ADL hook: possible** with the same tag. 25 % of a winning long closed at 110 with the market at 120 [run].
- **Stop on mark**: `TriggerType.MARK_PRICE` works, and the fill uses the executable market, not the mark [run]. In the
  live sandbox the same order **never triggers** (`2026-12-24-nautilus-live.md`, 2.7). A
  `LAST_PRICE` stop is triggered by bars and trades, **not** by quotes [run]; `DEFAULT` uses bid and ask.
- **Trading halt: possible.** `InstrumentStatus` HALT, PAUSE and CLOSE reject new orders; a resting stop did not fire
  during a HALT and fired after it. `NOT_AVAILABLE_FOR_TRADING` does **not** block orders [run].
- **API outage: possible** through a latency model: resting orders still fill, our cancels and orders arrive when the
  outage ends [run].
- **Delisting: possible.** `InstrumentClose` with `CONTRACT_EXPIRED` closes a perpetual at the given price, cancels
  its orders and rejects later ones [run]. It **charges the taker fee** [run]; if the venue does not, our fee model
  must return 0. We compute the 30-minute index mean.

### 2.6 P&L terms (question 6)

A 20-day run with spot, a linear and an inverse perpetual, 297 fills, 118 funding payments, one forced close and a
borrow charge was replayed from public objects only [run]:

| Balance | Difference, unit 1e-8 | Terms recovered |
|---|---|---|
| spot USDT, spot BTC | 0.00, 0.00 | trade, fees |
| perpetual USDT | -0.53 | price, slippage, fees, funding, borrow, liquidation |
| perpetual BTC | -0.45 | price, slippage, fees, funding |

| Term | Source |
|---|---|
| price, slippage | `OrderFilled.last_px`, `last_qty` and **our** mark table; Nautilus stores no mark with a fill |
| fees | `OrderFilled.commission` |
| funding | `adjustments()` of open positions and of `position_snapshots()` |
| liquidation, ADL | tags of the order, read with `cache.order(client_order_id)` |
| borrow | our module keeps its own list; the account shows only a balance change |
| check | `account.events` has every balance: its last value must equal the replay |

### 2.7 Speed, memory, determinism, parallel runs (question 7)

AMD Ryzen 9 7900X, 64 GB. One year of 5-minute bars, funding every 8 hours, one market order per instrument and day
[run]:

| Instruments (bars) | Engine | Load | Run | Peak memory |
|---|---|---|---|---|
| 1 (105,120) | v2, every bar also goes to Python `on_bar` | 0.7 s | 0.1 s | 0.25 GB |
| 20 (2.1 million) | v2 | 2.1 s | 2.1 s | 0.8 GB |
| 20 | v2, `on_bar` | 2.1 s | 3.1 s | 0.8 GB |
| 20 | v2, Python cap model and module | 2.2 s | 4.2 s | 0.8 GB |
| 20 | v2, plus a quote at each open | 10.4 s | 3.9 s | 1.3 GB |
| 100 (10.5 million) | v2 | 8.9 s | 11.9 s | 3.4 GB |
| 100 | v2, `on_bar` | 8.2 s | 19.7 s | 3.4 GB |
| 1 | v1, `on_bar` | 0.2 s | 1.8 s | 0.2 GB |
| 20 | v1 | 2.6 s | 110.5 s | 0.7 GB |

- **The complete setup of 2.4** (open quotes, marks, latency and fill model, module, watcher and `on_bar` in Python)
  [run]:

| Instruments | Marks to the watcher | Load | Run | Peak memory |
|---|---|---|---|---|
| 20 | every 5 minutes | 4.4 s | 26.6 s | 1.9 GB |
| 20 | hourly | 2.9 s | 12.1 s | 1.5 GB |
| 100 | every 5 minutes | 20.6 s | 118.2 s | 8.8 GB |
| 100 | hourly | 14.7 s | 65.6 s | 6.8 GB |

- The low memory needs the wrangler of 2.8: with bars built one by one in Python, 100 instruments took 9.4 GB instead
  of 3.3 [run].
- Memory, not the processor, limits parallel runs of 100 instruments on 64 GB: about six at once.
- The 10.4 s for open quotes come from building them one by one; `QuoteTickDataWrangler` avoids it [run]. The v1 runs
  had no funding data, because v1 ignores it.
- **Import**: engine and strategy 0.10 s in v2, 0.98 s in v1, after subtracting a bare interpreter. Installed size 190
  and 321 MB.
- **Deterministic**: identical SHA-256 of all fills, trade ids included, in more than 20 separate processes; the
  complete setup was repeated once, also equal [run].
- **`n_jobs`**: one process per run. 12 processes of 20 instruments took 10.0 s against 4.7 s for one, with equal
  hashes. Four threads also gave equal results in a small test, but nothing promises that; use processes.
- **Never run a backtest on the thread of a live node.** Engine and node share one message bus per thread. After a
  small backtest on that thread, an order of the live strategy stayed `INITIALIZED` and never reached the fake venue,
  without an exception; on another thread nothing broke [run]. Use a separate process, also for `live_vs_sim`.
- 20 engines in a row in one process: memory stayed between 201 and 255 MB [run].

### 2.8 Data path and precision (question 8)

`float64` columns (NumPy arrays in the test, not a file), round to tick and lot, `decimal128(38,16)`, Arrow IPC bytes,
`BarDataWrangler`, `list[Bar]`: 105,120 bars in 0.08 s, no mismatch against the decimal input, and equal to bars built
one by one, which takes 0.74 s [run].

- Stamp bars with `ts_event = ts_init = period_end`. Use `as_decimal()`: `as_double()` can differ in the last bit
  [run].
- There is no wrangler for marks or funding: build those objects in Python.
- **An instrument has one definition per run.** Another tick under the same id raises `RuntimeError` [run]. Use the
  finest tick and lot of the period for the instrument, and apply the dated `InstrumentSpec` in our planner.
- Ids with `/`, `:`, `#` and Chinese characters are accepted; our `#2` suffix survives [run].
- **v1's `BarDataWrangler` fails with pandas 3.1.2** ("buffer source array is read-only"), a version its metadata
  allows [run].

| Limit [run] | v1 on Windows | v2 |
|---|---|---|
| most decimals of a price | 9 | 16 [doc] |
| largest price | 9.2e9 | 1.7e13 |
| largest quantity | 1.8e10 | 3.4e13 |
| largest amount of money | 9.2e9 | 1.7e13 |

v1 cannot hold a coin with 10 decimals, nor a position above 18 billion units. v2 returned the exact result for a
price of 1.234e-8 with 3e13 units. A larger quantity needs a contract multiplier.

### 2.9 Stability and licence (question 9)

- **Releases**: 1.222 to 1.231 came between January and August 2026, ten releases with 195 entries under "Breaking
  Changes"; rc3 to rc11 came every two weeks from August to December, nine releases with 627 [counted by script in the
  rc11 release notes]. Many concern Rust or single adapters. The README says that breaking changes can occur between
  releases and promises a formal deprecation process only once 2.x is stable [doc].
- **v1 is over**: only critical security backports, for "approximately three months after the v2 cutover", and "no
  feature or parity work" [doc]. The maintainer counts these months "from the stable v2 release" [page, RFC 4042], so
  the period has not started. There is no date for 2.0.0 [not found].
- **v2 is a candidate**: "We do not recommend using release candidates in production environments, such as live
  trading controlling real capital" [doc]. Backtests are not affected by that sentence.
- **Python 3.12**: rc6 was the last release with a 3.12 wheel [page]. rc6 also has 147 breaking entries of its own.
  Not advised.

| Class that we subclass | v1 to v2 |
|---|---|
| `Strategy` | survives; imports, config class and several callbacks renamed; cancel and modify take the order id |
| `FillModel` | survives with the same four methods [code]; new import path |
| `FeeModel` | survives; a fee model is now mandatory for each venue |
| `LatencyModel` | a parameter object in v1; in v2 three methods to override |
| `MarginModel` | survives; new import path |
| `SimulationModule` | new contract: `process(ts, context)` returns a list of `Money` |
| `Actor` | is now `DataActor` |

**Licence.** 1.231.0 declares `LGPL-3.0-or-later`, rc11 `LGPL-3.0-only` [page, doc]. From the licence text [doc]:

- Section 0: subclassing "is deemed a mode of using an interface provided by the Library". Our strategy and models are
  thus an Application and can stay MIT.
- Section 4 has duties for whoever **conveys a Combined Work**: a notice, copies of the GPL and LGPL, no ban on
  reverse engineering for debugging, and a replaceable library. A PyPI package that only names Nautilus as a
  dependency does not contain it; the user installs it from its own source. By this reading a core dependency and an
  extra have the same licence duties: none beyond honest attribution. The trademark policy asks for more, see below.
- The duties start if we ship it: a Docker image, an installer or a vendored wheel. Then add both licence texts and
  the notice.
- Never copy its source into the repository; a modified copy stays LGPL. State its use in the README in any case.
- **Trademark**: the name must not lead a project or package name [doc]. A module called `crypto_quant.nautilus` is
  not a package name in a registry, but `engine_nt` avoids the question; `nt` is the approved shorthand [doc].
- **A disclaimer is required.** The policy says that projects which "distribute code integrating with NautilusTrader
  (adapters, wrappers, forks, packages, libraries) must include a clear disclaimer in their README or primary
  documentation": not affiliated with, not endorsed by and not supported by "Nautech Systems Pty Ltd", which must be
  named [doc]. The public repository needs it from the first commit of `engine_nt`.

## 3. What this changes in the design

| Section | Change |
|---|---|
| 3 Constraints | Core `>=3.12`; Nautilus in an extra for Python 3.13 and later, see below |
| 4 Approaches | Approach A keeps the ledger and the panel; the event engine is Nautilus v2 |
| 5.1 Layout | Replace `simulator` by the package `engine_nt/` (below). `margin`, `funding`, `ledger` and `panel` stay |
| 6.2 Instruments | Add a converter to Nautilus instruments with the finest tick and lot of the run |
| 8.1 Ledger | Unchanged. Add the source of each term (2.6) and the check against the last account event |
| 8.2 Panel | `panel.run` also returns quantities; a helper turns rounded ones back into weights |
| 8.3 Simulator | Rewrite: Nautilus matches orders, we configure it, see below |
| 8.4 Stress | Halt through `InstrumentStatus`, API outage through the latency model, ADL through tagged orders |
| 10 Runner | The planner and the risk gate run inside one executor strategy; user strategies return `Targets` only |
| 10 Monitor | `live_vs_sim` runs its simulation in another process, never on the thread of the live node |
| 11.4 Adapters | Drop `SimBroker` as a matching engine |
| 14 Tests | Add section 4. The 1e-12 test stays between panel and ledger; Nautilus gets the tolerance of 2.1 |
| 15.4 README | The disclaimer of the trademark policy (2.9), next to the licence of the dependency |
| 16 Question 2 | 3.12 for the core as decided, 3.13 for the event engine |
| 17 Milestones | M2: `engine_nt` and the parity tests replace "minimal `SimBroker`". M4 loses "full simulator" |

**Section 3, exact text.** `event = ["nautilus_trader==2.0.0rc11; python_version >= '3.13'"]`, always one exact
version. The marker is necessary: without it `uv lock` fails for a package at `>=3.12` [run]. CI runs 3.12 without the
extra, 3.13 and 3.14 with it. A missing extra raises `DependencyError`. v1 is not supported.

**Section 8.3, settings.** Funding and its price at `s - 1 ns`; a quote at each open + 1 ns; the three rules of 2.4;
`prob_fill_on_limit=0`; own cap and fee models; `liquidation_enabled=False`; explicit leverage. "The worse one counts"
becomes "both intrabar orders are run and the worse is reported".

**Disappears**: matching, order states and partial fills in simulation, OHLC path, event queue and clock, latency
queue, position averaging, triggers for stops.

**Stays**: ledger, funding schedule and snapping, margin tiers and liquidation rule, ADL scenarios, delisting price
and haircuts, impact model, borrow interest, total equity across currencies, panel engine, planner, risk gate,
journal.

**Smallest adapter layer**, five files:

| File | Job |
|---|---|
| `instruments` | `InstrumentSpec` to Nautilus instruments; ids; spot and perpetual as two venues; USD with 8 decimals |
| `data` | tables to bars, open quotes, marks, funding at `s - 1 ns`, `InstrumentClose` |
| `models` | fill model (through only, 5 % cap, `PX=` tag) and its volume module; fees; latency and outages; borrow |
| `executor` | one strategy: `on_bar`, targets, planner, gate, orders; the liquidation watcher |
| `replay` | events to our `Fill` and `AccountEvent`, ledger replay, checks of balance, skipped data and fill prices |

## 4. Tests with known answers

The engine behaviour behind each row was run on v2 for this note. Rows marked * need code of ours that does not exist
yet: only the behaviour they rest on was run.

| Test | Expected |
|---|---|
| long 2 at 50,000, fee 5 bp, mark 50,100, rate 1e-4, start 100,000 | 99,939.98 |
| * v1 guard: the same case on the engine in use | fails loudly if the result is 99,950 |
| random linear book against the `Decimal` ledger | within `10^-d (n_fills + n_funding + n_open) + 1e-15 turnover` |
| panel with realised weights, 200 rows | the same bound |
| funding fed at `s - 1 ns`, close at `s`; open at `s` | pays; does not pay |
| * funding stamp 3 s late, fed through the adapter | one payment |
| 8 h, 4 h, 1 h stamps in one run | four payments for four stamps |
| close and reopen, two stamps | two payments found in positions plus snapshots |
| 1x inverse short, 1 BTC | 50,000 USD at 25,000 and at 200,000 |
| inverse short 50,000 at 50,000, fee 5 bp, rate 0.001 at 40,000, close at 80,000 | 0.62543750 BTC |
| limit 95: low 95.00; low 94.99 | no fill; fill at 95.00 |
| cap 5 %: volumes 100, 200, 1,000, 1,000; lows 94, 94, 95, 94 | 5, 10, 0, 50 |
| open at decision + 15 min; the same with that bar missing | 103.00 at 15 min; 104.00 at 20 min |
| own liquidation, linear | long 45,226.13; short 54,726.37; cash 0 at the bankruptcy price |
| ADL of 25 % of 4 at 110 after entry at 100 | cash +10 |
| stop 95 on mark; mark 94, last 100 | fills at 100 |
| delisting at 47 after entry at 100, no fee | -53, no open position, later order rejected |
| open quote equal to a resting limit | no fill |
| all settings of 2.4 in one engine | the answers of this table for opens, cap, liquidation and funding |
| * bar with a finer price than the instrument | the adapter raises before the run |
| two processes, same input | equal hash of the fills |
| CASH account: buy, resting sell stop, market sell | sell denied; after the confirmed cancel it fills |
| * backtest started on the thread of a running live node | our code refuses |
| own liquidation, inverse | long 40,200; short 66,333.33; none with `W = Q/P0` |
| * stop and target in one bar | the worse of the two orders is reported |

## 5. Sources

- PyPI metadata: https://pypi.org/pypi/nautilus_trader/json and https://pypi.org/pypi/nautilus_trader/2.0.0rc11/json
- Source and docs at the tags: https://github.com/nautechsystems/nautilus_trader/tree/v1.231.0 and
  https://github.com/nautechsystems/nautilus_trader/tree/v2.0.0rc11
  - `docs/concepts/backtesting/`: accounts-and-margin, bar-execution, execution-flow, fill-models,
    fill-prices-and-matching, simulation-modules; `docs/concepts/behavioral_models.md`; `docs/concepts/data/index.md`
  - `crates/backtest/src/exchange.rs`: `settle_funding_rate`, `funding_boundary`, `plan_liquidations`;
    `crates/backtest/src/engine.rs`: `finalize_timestamp`; `crates/trading/src/python/delivery.rs`
  - `MIGRATION_V2.md`, `RELEASES.md`, `README.md`, `ROADMAP.md`, `LICENSE`, `TRADEMARK.md`
- End of Python 3.12: https://github.com/nautechsystems/nautilus_trader/issues/4676
- Paper and live side: `2026-12-24-nautilus-live.md`
- Scripts, not kept in the repository and lost when the temporary folder is cleared: in the scratchpad of the session,
  `nautilus/x/` (first reader, `full.py` is the complete setup) and `verify-nautilus/w/` (second reader).

## 6. Open points

1. **For the author: Python 3.13 for the event engine, paper and live?** The package floor of 3.12 stays as decided;
   only these parts need the newer interpreter. Running them on 3.12 means v1 without funding, the
   undocumented v1-rust engine, or the outdated rc6.
2. **For the author: start on a release candidate?** Fine for backtests, with an exact pin and the parity tests as a
   gate at each upgrade. Live money should wait for 2.0.0.
3. **Instrument ids.** Splitting spot and perpetual into two venues gives backtest ids another venue suffix than the
   live adapter. The id mapping must hide that from strategies, or replay and live ids differ.
4. Not tested: options, dated futures with rolls, hedging mode, L2 book data and queue position, `BacktestNode` with
   its catalog, trailing stops, contingent order lists, Linux, liquidation in parts, margin tiers.
5. The watcher was tested with one position at a time, linear and inverse. Cross margin over several positions was
   not.
6. **One executor, two names.** This note calls it `engine_nt/executor`, the live note `brokers/nautilus/executor.py`.
   It must be one class for backtest, paper, demo and live; the layout has to pick one place.
7. The known answers of the complete setup were run with one instrument; with 20 and 100 only speed and equal hashes.
8. The panel comparison used linear contracts and synthetic prices; no market data was used.
9. Why v1-rust ignores the adaptive bar path was not examined.

## 7. Verification (2026-12-24)

A second reader tried to refute this note: new environments (2.0.0rc11 on Python 3.13.14, 1.231.0 on 3.12.10), new
downloads of both tags, own scripts and an own `Decimal` ledger; the scripts of the first reader were read, not run.
The body above is already corrected.

**Changed**

| Was | Now | Basis |
|---|---|---|
| 1x inverse short liquidated at 12.8 million USD | at 10,000,000 USD; the old value was a coarse scan step | [run] |
| extra needs "none beyond honest attribution" | the trademark policy requires a disclaimer | [doc] |
| Python decision "has to be reopened" | `>=3.12` can stay with the marker; without it the lock fails | [run] |
| end of v1 support without a start | three months from the stable 2.0.0: not begun yet | [page] |
| nothing on a backtest inside the live process | it silently cuts the order path of the live node | [run] |
| nothing on a stop in a CASH account | it locks the coins; exit denied until the cancel is confirmed | [run] |
| stop on mark "works" | in the backtest yes, in the sandbox never | [run] |
| nothing on orders before the first quote | denied with `MARKET_PRICE_UNAVAILABLE` | [run] |

**Held**

| Claim | Result of the repeat |
|---|---|
| v1 never pays funding | 99,950.00 in six variants; the strategy received each rate [run] |
| `Decimal` ledger, 399 / 4,000 / 7,997 fills | 3.5 / 8.1 / -22.6 units of 1e-8, under 1 % of the bound [run] |
| panel recursion, lots 1e-6 / 1e-3 / 1 | 4.1e-12 / 1.9e-12 / 1.1e-12 with realised weights [run] |
| the same with raw weights | 4e-10 / 6e-7 / 3e-4 [run] |
| built-in liquidation on entry margin | 45,250.0 and 54,750.0 [run] |
| own watcher | triggers at 45,226.13 and 54,726.37, cash 0 [run] |
| funding rules and `s - 1 ns` remedy | equal; order of mark and rate at `s - 1 ns` does not matter [run] |
| late boundary | `next_funding_ns` 1 ns before its own stamp already stops the run [run] |
| fills on bars and quotes | touch rules, 25 + 975, IOC, stale fill in a gap [run] |
| 5 % cap, own model | 5, 10, none, 50; two orders share it; IOC at an open fills 5 [run] |
| open quote equal to a resting limit | no fill with the strict model [run] |
| next open with the latency model | 103.00 at 15 min; 104.00 at 20 min with timer and funding in the gap [run] |
| triggers, HALT, delisting | equal, taker fee at delisting included [run] |
| speed, bars only | 1.7 s for 20 and 10.4 s for 100 instruments; equal hashes in two processes [run] |
| memory, bars only | 0.8 GB and 3.3 GB with the wrangler [run] |
| 627 and 195 breaking entries | counted again, equal [doc] |
| rc6 last release with a 3.12 wheel | equal [page] |
| LGPL sections 0 and 4 | equal [doc] |

**Not checked**

| Topic |
|---|
| v1-rust engine; v1 speed; v1 `BarDataWrangler` failure |
| P&L replay of 2.6 with spot, inverse and borrow; inverse liquidation values with collateral of 0.5 BTC |
| all settings in one engine at once: repeated only in two separate scripts |
| ADL hook, outage latency, adaptive bar path, USD with 8 decimals |
| speed and memory of the complete setup; twelve parallel processes |
| exactness of the data wrangler and size limits of 2.8; the table of subclassed classes |
| cross margin over several positions, options, L2 books, Linux |

**Later the same day, Linux.** The complete setup of the known answers ran on Ubuntu 26.04 with Python 3.13 and
`nautilus_trader` 2.0.0rc11, and printed the same values as on Windows: next open 103.00 and 104.00, volume cap 5, 10, none, 50,
liquidation 45,226.13 and 54,726.37 with cash 0, funding -1.01 and 0. Speed on Linux was not measured. "Linux" in the lists of
untested items above now covers only what that script does not run.

## Addendum: cross margin with several positions (tested 2026-12-24)

The watcher was extended to several linear positions in one account and compared with a separate exact `Decimal` ledger, on
2.0.0rc11, Windows. Rule: liquidate when `E < sum(mm_i |q_i| M_i)`; close every leg at `M_i - E s_i / q_i`, where `s_i` is the
leg's share of the maintenance margin. For one leg this is the bankruptcy price of the isolated case, and cash always ends at 0.

| Case | Exact ledger | Watcher |
|---|---|---|
| one long, 2 at 50,000, wallet 10,000 | first mark below the limit at second 37 | same second, fill 45,000, cash 0 |
| two longs falling together, rates 0.5 % and 1 % | E 600.00 below 679.50 at second 94 | same, both closed, cash 0 |
| hedged pair, both marks jump 20 % in the same second | never liquidated | **checked at each mark: false liquidation** (E read as -8,000); checked once per instant: none |
| hedged pair, the basis opens by 20 a second | E 480 below 500 at second 76 | same when checked once per instant |
| gap that leaves equity at -4,000 | second 1 | same, cash 0.02 from the rounding of the fill prices to the tick |

**The trap**: marks arrive one instrument at a time. A check after each mark sees one new and one old price, and closes a hedged
book that is safe. The check must run once per instant, after all marks of that instant; a time alert one nanosecond later did it.
Sharing the loss by maintenance margin is a convention of ours: venues close positions in their own order, often in parts.
Not tested: inverse legs in a cross account, collateral in another currency, partial liquidation.

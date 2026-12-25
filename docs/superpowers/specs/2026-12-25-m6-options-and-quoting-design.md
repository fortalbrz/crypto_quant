# M6: options and quoting models (release 0.3): design

Status: Draft for approval, 2026-12-25. No code before the author approves it.

It continues the [approved design](2026-12-24-crypto-quant-design.md), called "the design" here; "design 11.3" is its section 11.3. Same words, types, tables
and safety rules. What needs a change of it stands in section 11, nowhere else.

Marks: **[author]** the author decided it; **[default]** my call, and so is everything without a mark. Evidence: **[note]** our research notes; **[page]** opened on
2026-12-25; **[snippet]** seen only in a search result that day, the page refused us; **[calc]** computed for this spec. The numbers of section 8 are [calc],
tolerances and the values marked "published" excepted.

## 1. Intent, and the answers first

M6 adds two things to the SDK. The first measures what options say about volatility, on the chains that our own recorder and the user's files give. The second
simulates quoting (resting orders on both sides of a book) and pools, with honest fills. Both are measuring tools. Neither trades.

**Can a retail user earn by quoting? On the evidence we have: no, not on the liquid coins.**

| | bp of the filled amount |
|---|---|
| Half of the bitcoin perpetual's spread at Binance, one calm snapshot [note] | 0.01 |
| Average result one second after a maker fill, before fees; 16 groups of orders [note] | -0.06 to -1.16 |
| Maker fee, first tier: Binance USD-M / Hyperliquid [note] | 2.0 / 1.5 |
| **Average result of a retail fill at Binance** [calc] | **-2.1 to -3.2** |
| The same fills at Hyperliquid's fee [calc] | -1.6 to -2.7 |
| The same fills at the best tier, which pays the maker 0.5 bp [calc] | +0.4 to -0.7 |

- Per 1,000 USD filled, that is a loss of 0.21 to 0.32 USD at Binance. The second row already holds the spread. It comes from 232,897 real orders at Binance,
  12 to 19 February 2024 (Albers et al.): one week, one market.
- The orders that fill most easily lose most afterwards. Better software does not remove this. The one variant that the paper calls "slightly profitable"
  needs the smallest size and the best tier's rebate, which a retail account does not get.
- On Hyperliquid, algorithmic market makers gained 208 million USD in 15 months and paid 0.16 bp in fees; each trade is valued at the mid price two hours
  later (Jia et al. [page], a three-page abstract). That is about 0.83 bp before fees [calc]: less than the 1.5 bp of the first tier.
- **The one open case is small coins.** Their spread is wider, 10 bp in one snapshot of one coin [note], and half of it is more than the fee of 2 bp. We found
  no measured loss after a fill there. Study C measures one such coin. A good result on past data would still be no promise.
- For a resident of Brazil, Binance offers no perpetuals (design 11.4), and spot makers pay more: 8 bp at OKX, first tier [note, there from a search].

**Is there money in selling volatility? Not shown, and not shippable as a strategy.** For bitcoin the premium was positive over 2021 to 2026, but negative in
2026 (-3.2 points on average); for ether it was not significant [note]. All of that is before costs.

**What will a few months of our own recorder prove? Nothing about the premium.** Six months hold six windows of 30 days. The code then refuses a verdict
(5.5).

## 2. Goals and non-goals

**Goals**
1. Option prices, implied volatility and Greeks that are right for coin-settled and for USDC-settled contracts, to the second.
2. A smile per expiry with its arbitrage test, and a surface; every figure says which quotes it used and which it threw away.
3. Model-free variance for any tenor, with an estimate of its own error.
4. The variance premium as a study: implied against what followed, before and after the costs of a real seller.
5. Quoting models with exact formulas, calibration on past trades, and a simulator that returns what was planted in it.
6. A replay of quotes on recorded books in which the **fills** are a range, from a cautious to a kind assumption.
7. Event-driven strategies (`on_event`), for research only.
8. The loss of a pool to arbitrage (LVR) from prices, fee and block time alone.

**Non-goals**
- Live, demo or paper quoting. The design (section 2) excludes live market making, and section 1 above says why.
- Orders in options, at any venue. Options stay research-only, as approved in design 11.4 [author].
- A shipped "sell volatility" strategy, or a "gamma wall" signal. The side of open interest is not public [note].
- Heston, SVCJ, rough volatility; American options; the exact DVOL index; margin of short options (5.6); real pool data (M7); order books of OKX (section 11).
- Machine learning on the book. The synthesis put it here (row A5). I take it out: no source shows a gain after retail fees [note]. [default] (section 11)
- Hawkes arrivals and VPIN: the first needs an optimiser and changes no decision here, the second is disputed (section 9).

## 3. Approaches considered

| | Approach | Gains | Costs |
|---|---|---|---|
| A | NautilusTrader with its setting `queue_position` | one engine; the setting exists in the pinned `2.0.0rc11` (read in its installed interface, default off) | one fill rule only, the cautious one; each quote passes our executor with a write to disk (`fsync`), far too slow for hundreds of thousands of quotes a day |
| B | hftbacktest as an extra | both queue rules, proven | needs numba and an older numpy [note]; a third engine |
| **C** | **A small replay of our own**, one instrument, two resting orders at most, checked against A on short tapes | both rules, clear code, days run in parallel | about one module of matching logic that we must test well |

**C is recommended.** [default] It is no second backtest engine: it cannot trade a portfolio and no result of it enters 8.2 or 8.3 of the design. Nautilus stays
the judge: on the same short tape with depth, C with the cautious rule and A must give the same fills (section 8).

**Smile**: a spline fits anything and creates arbitrage; a full SSVI surface is free of arbitrage but fits bitcoin worse (error 3.7 against 0.4 points in one
unreviewed study [note]). **Recommended**: raw SVI per expiry, tested, with an SSVI slice as the fallback when the test fails. [default]

**Variance**: the sum over quoted strikes, as in DVOL and VIX, is simple but moves with the strike grid (61.7 instead of 60 with strikes 5,000 apart at 50,000
[calc]). **Recommended**: that sum and the integral of the fitted smile, side by side; their difference is the reported error. [default]

## 4. Parts and types

```text
src/crypto_quant/
  options.py                 Black-76, implied volatility, Greeks, settlement by average    copied and changed
  option_chain.py            clean a snapshot: units, forward, missing sides, flags         new
  surface.py                 SVI, SSVI slice, surface, tests against arbitrage              copied and changed
  variance.py                model-free variance, premium, power                            new
  option_study.py            a short straddle, hedged, with all costs, booked in the ledger new
  microstructure.py          imbalance, order-flow imbalance, markout, hurdle               new
  mm/ models calibrate simulate replay                                                      new
  defi/lvr.py                loss of a pool to arbitrage                                    new
  services/ options.py quoting.py lvr.py      cli/ options_cmds.py mm_cmds.py lvr_cmds.py   new
```

All but `services/` and `cli/` are pure (design section 5). NumPy is enough; SciPy is not a core dependency: Student's t comes from the extra `stats`, and
without it `options premium` and `mm replay` end with `DependencyError`. Black-76 keeps the CuPy path.

```python
# every class here is a frozen dataclass, except the two protocols
# options.py: arrays in, arrays out. Prices in USD per coin; r = 0, because the forward carries the rate
def black76_price(f, k, t, sigma, is_call, device=None) -> Array
def black76_greeks(f, k, t, sigma, is_call, device=None) -> Mapping[str, Array]   # delta gamma vega theta net_delta
def implied_vol(price, f, k, t, is_call, device=None) -> Array                    # NaN where the price does not determine it
def years(start: datetime, end: datetime) -> float                                # seconds / (365 * 86400)
def average_price_option(f, k, t, sigma, is_call, *, window: timedelta, done: float, mean_so_far: float | None) -> Array   # before the window: 0, None
# option_chain.py. ChainRules carries [options] of the configuration; `specs` come from the names of the options (5.1)
class ChainSlice:                      # one expiry of one snapshot, one settlement
    asset_id: str; settle: str; expiry: datetime; at: datetime; t: float
    forward: float; forward_source: Literal["venue", "parity"]; forward_gap_bps: float
    quotes: pd.DataFrame               # k strike is_call bid ask mid bid_iv ask_iv mid_iv mark_iv vega usable reason
def clean_chain(quotes: pd.DataFrame, specs: pd.DataFrame, at: datetime, rules: ChainRules) -> tuple[ChainSlice, ...]
# surface.py
class Smile:
    kind: Literal["svi", "ssvi"]; params: SviParams; t: float; forward: float
    rmse_vol: float; inside_spread: float; min_g: float; k_low: float; k_high: float; n: int
def fit_smile(chain: ChainSlice, min_strikes: int) -> Smile | None           # None with fewer usable strikes
class Surface:
    at: datetime; asset_id: str; settle: str; smiles: tuple[Smile, ...]; calendar_gap: float
    def vol(self, k, t) -> tuple[Array, Array]             # the volatility, and False where it is extrapolated
    def metrics(self, days: float) -> Mapping[str, float]  # atm, rr25, bf25 (forward delta)
# variance.py
class Variance:
    days: float; from_quotes: float; from_smile: float; error: float; strikes: int; low_delta: float; high_delta: float
def model_free(slices: Sequence[ChainSlice], smiles: Sequence[Smile], days: float) -> Variance | None
def premium(implied: pd.Series, bars: pd.DataFrame, days: int) -> pd.DataFrame       # looks ahead: for evaluation only
class PremiumReport:
    mean: float; interval: tuple[float, float] | None; windows: int; smallest_visible: float | None; verdict_allowed: bool
# mm/models.py: distances in the price unit, sigma in price units per square root of a second
class Market: sigma: float; a: float; k: float            # fills arrive at the rate a * exp(-k * distance) per second and side
def avellaneda_stoikov(m: Market, gamma: float, left: float, q: float) -> tuple[float, float]           # distance bid, ask
def glft(m: Market, gamma: float, q: int, limit: int, *, drift: float, impact: float, exact: bool) -> tuple[float, float]
    # q in units of one order; inf on the side that would pass the limit; exact=False takes neither drift nor impact
def to_quotes(mid, distances, *, maker_fee, tick, best_bid, best_ask) -> tuple[float | None, float | None, bool]    # clipped?
# mm/calibrate.py
def fit_intensity(trades, mids, *, low: float, high: float) -> IntensityFit           # a, k, range, error, n for each side
# mm/simulate.py. QuoteRule = Callable[[float, int], tuple[float, float]]: time left and q in, distances out
def simulate(rule: QuoteRule, m: Market, *, horizon: timedelta, limit, impact, maker_fee, paths, steps, seed, n_jobs) -> SimulatedQuotes
# strategy.py, added
class Quotes:                          # what I want to rest NOW; None: nothing on that side
    decided_at: datetime
    bid: tuple[float, float] | None    # price, quantity in base units
    ask: tuple[float, float] | None
    take: float = 0.0                  # signed quantity to trade at once against the book, at the taker fee
MarketEvent = BookChange | MarketTrade | Timer | OwnFill      # BookView: the levels on both sides as they had arrived
class EventContext:                    # what had ARRIVED by `now`; no broker, no clock, no store
    now: datetime; book: BookView; inventory: float; resting: Quotes; rng: np.random.Generator
class EventStrategy(Protocol):         # pure, like Strategy
    name: str; lookback: timedelta
    wake: frozenset[Literal["book", "trade", "timer", "fill"]]; timer: timedelta | None
    def on_event(self, ctx: EventContext, event: MarketEvent) -> Quotes | None: ...     # None: leave everything as it is
# mm/replay.py
class ReplayRules: order_latency: timedelta; data_latency: timedelta; queue: Literal["touch", "through", "low", "high"]
                   maker_fee: Decimal; taker_fee: Decimal; max_level_share: float; markouts_s: tuple[float, ...]
def replay(strategy: EventStrategy, tape: Iterable[Tape], spec: InstrumentSpec, rules: ReplayRules, seed: int) -> ReplayResult
def replay_range(strategy, days: Sequence[TapeDay], spec, rules, seed, n_jobs) -> ReplayRange       # all four fill rules, never one number
# providers/base.py, added
class Tape:                            # columns as arrays: ts_us, kind (reset, level, trade), side, price, size, sequence
    instrument_id: str; source: str; depth: int; columns: Mapping[str, np.ndarray]; gaps: tuple[Gap, ...]
class TapeSource(Source, Protocol):
    def tape(self, spec, day: date) -> Iterator[Tape]: ...          # one hour per piece, in order
```

No function has a number as its default: a service passes the value of the file (7) or of the registered study. Left to the builder: `ChainRules`,
`IntensityFit`, `SimulatedQuotes`, `ReplayResult`, `ReplayRange` (fields: what sections 5 to 7 say they report), `TapeDay` (source, instrument, day) and the
four events (time, and what changed).

**Where `on_event` runs.** In `mm simulate` and `mm replay` only. `load` accepts an `EventStrategy`, but every other command that takes a strategy
(`backtest`, `simulate`, `sweep`, `validate`, `paper`, `trade plan`, `trade run` in each mode) refuses it with exit code 5 and the reason
`event_strategy_research_only`. No class of the broker layer accepts `Quotes`. A strategy that only uses `take` is an event-driven strategy without quotes.

## 5. Options: data and methods

### 5.1 Data

| Data | Source | Class (design 15.1) | Reach |
|---|---|---|---|
| chain, hourly, coin-settled BTC and ETH | own recorder, Deribit, at the author's own risk under its terms [author] | local | from its first day |
| chain, hourly, USDC-settled BTC and ETH | own recorder, **if you agree** (open point 1) | local | from that day; cannot be fetched later |
| chain, end of day, BTC, coin-settled | optionsDX files by hand | local, no ML | 2021-06 to 2024-09 |
| chain, first day of each month, coin-settled | Tardis, free files, no key, your date under its terms; the connector of M3b | local | from 2019-04 [note] |
| option trades with `iv` and `mark`: distance of real trades from the mark | Deribit back-fill (design 7.3) | local | about two years; **the host will be switched off, no date given** [note] |
| delivery price per expiry | Deribit `get_delivery_prices`, 2,709 days [note], so from 2019-07 | local | table `series`, id `deribit.delivery.<asset>`; `available_at` = expiry + `delivery_lag_min` (5), assumed |
| volatility index | Binance BVOL archive / Deribit DVOL | **chart-only** / local | 2023-06 / 2021-03 |
| 5-minute bars, perpetual and funding | Binance archive | chart-only | M1 |

- Two sources are never joined into one series. The hole in the daily chains, from 2024-10 to the first day of the recorder, stays a hole.
- The name of an option gives strike, expiry, type and settlement (`parse_option` of M0, which learns `BTC_USDC-5JAN27-100000-C`). One option is one coin.
- The chain call of Deribit gives no `bid_iv`, no `ask_iv` and no sizes [page]. For every source `clean_chain` computes both from the prices.
- `option_chain(asset_id)` keeps its signature. With `usdc` in `option_settlements`, the Deribit provider also asks for `currency=USDC`, keeps the rows of that
  asset, and returns both in one `Batch`: two calls more per slot of `option_chain_every_h` for two assets. One half that fails is a gap with its own scope.
- A Tardis file has every change of the day, up to 12.6 GB [note]. The reader keeps the state at each minute of `[providers.tardis] snapshot_minutes` (00:01 and
  00:02 UTC as shipped) and stops after the last one. Without a key it asks only for the free files. The free quota is small and unknown: a refused month is a
  gap, and `--resume` asks again later.
- Block trades count only from `available_at` (design 6.3). `volume` of the chain is not used: it now includes trades published late [page].

### 5.2 Coin-settled and USDC-settled contracts

| | settled in the coin | settled in USDC |
|---|---|---|
| premium `v` quoted in | coin (`price_unit = "BTC"`) | USDC |
| USD value for the formulas | `V = v F`, with the **forward** of that expiry, not the index | `V = v` |
| parity | `c - p = 1 - K/F`, so `F = K / (1 - c + p)` | `c - p = F - K` |
| payoff at the delivery price `A` | `max(A - K, 0) / A` coins, below 1 coin for a call | `max(A - K, 0)` |
| hedge of one option, in coins | `net_delta = delta - v` | `delta` |

```text
d1 = ln(F/K)/(sigma sqrt T) + sigma sqrt T / 2        V_call = F N(d1) - K N(d2)        V_put = K N(-d2) - F N(-d1)
gamma = n(d1)/(F sigma sqrt T)     vega = F n(d1) sqrt T / 100  (per point)     theta = -F n(d1) sigma/(2 sqrt T)/365  (per day)
```
- Dividing by the index instead of the forward gave errors up to 0.09 coin on live marks, and whole days for `T` up to 0.01 [note].
- **Forward**: the column `forward` first. The check is parity at the strike with the smallest `|c - p|` that has both mids. A gap above `max_forward_gap_bps`
  flags the expiry. Without a stored forward, parity is used and named.
- **Accounting.** A coin option is *not* an inverse contract in the sense of design 8.1: its price is already in coins. It is a linear contract with settlement
  currency BTC and mark `v`. So the ledger formula stays as it is: `dC = n m (v_new - v_old)`. The wallet `C` is **marked** equity; the coins really held are
  `C - sum n m v`, since the premium changed hands on the first day.
- **Dollar exposure of a coin account**, in coins, `C` as above and not the coins held: `C + sum n_i (delta_i - v_i) + sum h_j`, with `h = n m` for a linear
  future or perpetual and `h = n m / S` for an inverse one. At zero, the dollar equity does not react to a small move. 0.3 has this hedge only.

### 5.3 Settlement by an average price

The delivery price is the average of the index over the last 30 minutes, 07:30 to 08:00 UTC [note]. Before that window the average has less variance than a
price at one instant:

```text
w = 30 min.  T >= w:   use T - 2w/3, that is T minus 20 minutes
inside the window, u left, share a = 1 - u/w done with mean M:   K* = (K - a M)/(1 - a),   price = (1 - a) B76(F, K*, u/3)
K* <= 0: the call is worth (1 - a)(F - K*), the put 0
```

The factor on volatility is 0.99977 at 30 days, 0.9990 at 7 days, 0.9930 at 1 day and 0.913 at 2 hours [calc]. So:
- Stored and shown volatility keeps the **venue's convention**, plain `T` to 08:00, to be comparable with its marks.
- Fits and strips use expiries of at least `min_hours_to_expiry` (24). Shorter ones, such as today's daily options, get prices from `average_price_option` and
  the label `near_expiry`, and enter no surface.
- A position held to the end is settled at the stored delivery price. If it is missing, the cycle is a gap. An index close never replaces it.
- Since April 2026 (USDC) and August 2026 (coin), an option in the money becomes a future at the strike, which is then paid in cash. Deribit says that the
  profit is the same and the delivery fee falls on the net future [snippet]. We book cash at the delivery price, and that fee once.

### 5.4 Quotes with a missing side

About 9 % of the rows of one snapshot had no bid and 3 % no ask [note]. A missing side is NaN and is never filled from the mark.

| Quote | In the smile | In the sum over strikes |
|---|---|---|
| bid and ask | mid volatility, weight `vega / max(ask_iv - bid_iv, 0.001)` | mid price |
| bid only | no weight; the fit must not lie below the bid, else a flag | not used |
| ask only | no weight; the fit must not lie above the ask, else a flag | not used, counts as missing |
| neither, or crossed | dropped with its reason | counts as missing |
| both, but the bid is below what volatility can explain (`bid_iv` is NaN) | as "ask only" | mid price |

- A smile needs `min_strikes` (5) usable strikes, as many as raw SVI has parameters.
- Only options out of the money. At the strike `K0` just below `F`, the mean of call and put.
- The sum walks outwards from `K0` and **stops after two neighbouring strikes without a bid**, the rule of the VIX. One hole is skipped.
- `mark_iv` is the venue's model, not a price anybody offers: used to compare, never to fill, and named in each table.

**Smile.** Raw SVI, `w(k) = a + b (rho (k-m) + sqrt((k-m)^2 + s^2))`, `k = ln(K/F)`, fitted to total variance by the sister project's grid search, weighted:
1. **Butterfly**: `g(k) = (1 - k w'/2w)^2 - w'^2/4 (1/w + 1/4) + w''/2 >= 0` (Gatheral, Jacquier, arXiv 1204.0646), on a grid 50 % wider than the quotes on
   each side. The fit keeps `b (1 + |rho|) <= 2` (Lee), as in the sister project, so the wings stay bounded; beyond the grid `g` is not tested.
2. If it fails, an SSVI slice is fitted instead: `w = theta/2 (1 + rho phi k + sqrt((phi k + rho)^2 + 1 - rho^2))` under `theta phi (1+|rho|) < 4` and `theta
   phi^2 (1+|rho|) <= 4`, which excludes butterfly arbitrage for that slice. `kind` says so.
3. **Calendar**: `w` may not fall from one expiry to the next at any `k`. The largest fall is `calendar_gap`. It is reported and never repaired, because mid
   prices with a spread are allowed to look like that.
4. Between expiries, total variance is linear in time at fixed `k`. Beyond the listed expiries or the quoted strikes: a value flagged `extrapolated`.

`rr25 = iv(25-delta call) - iv(25-delta put)`; the BIS uses the opposite sign.

### 5.5 Model-free variance and the premium

```text
from_quotes:  var(T) = (2/T) sum_i dK_i/K_i^2 V_i - (F/K0 - 1)^2 / T              V_i in USD, dK central, one-sided at the ends
from_smile:   the same integral on the fitted smile, k from -8 to +8 standard deviations, 2,000 steps
days:         total variance linear between the expiries on both sides of the tenor; none beyond them
error = |sqrt(from_quotes) - sqrt(from_smile)|
```

**Premium** (above zero the seller was paid): `VRP(t) = implied variance(t) - realised variance over (t, t + 30 days]`. Realised is the sum of squared
5-minute returns, times 365/30. The daily-close version is shown beside it. With jumps, implied variance is not exactly the expected realised variance; and
ours differs from DVOL, which cuts at 5 % delta, uses depth and smooths over 240 seconds [note].

**Honest statistics.**
- Hourly snapshots of a 30-day quantity share 719 of 720 hours. The sample size is the number of **windows that do not overlap**, and is printed first.
- Below `min_windows` (12) there is no interval, no t value and no verdict: `inconclusive, too short`. From 12 on, the interval is Student's t on the windows
  that do not overlap; with 12 of them a plain bootstrap rejects a true zero in 9 % of cases, not 5 % [calc]. Volatility comes in long waves, so even these
  windows are not quite independent: their correlation from one to the next is printed, and the interval is called too narrow when it is positive.
- `smallest_visible` is always printed: the mean that the sample would detect in 8 of 10 cases, `(t(0.975) + t(0.80)) sd / sqrt(n)`, both t with `n - 1`
  degrees; the factor is 3.49 at 6 windows, 3.08 at 12 and 2.84 at 70. For bitcoin since 2021 (sd 0.30 in yearly variance) or 2024 (0.18) [calc from note]:

| Windows that do not overlap | 6 (our recorder, half a year) | 12 | 24 | 42 (BVOL so far) | 70 (DVOL) |
|---|---|---|---|---|---|
| smallest visible mean, sd 0.30 / 0.18 | 0.43 / 0.26 | 0.27 / 0.16 | 0.18 / 0.11 | 0.13 / 0.08 | 0.10 / 0.06 |

  The mean since 2024 was about 0.021. To tell that from zero takes about 580 to 1,600 windows: 47 to 131 years. **So more recording will not settle this
  question; only a large change of the premium would show.** Losses in these windows are fat-tailed, so even this is kind.

### 5.6 What a seller keeps

`option_study.straddle_cycles`: one frozen rule, registered as study B. Its numbers (once a day, 5 minutes, one contract) are part of the study and no keys.
Sell a call and a put at the strike nearest to the forward, hedge once a day with the Binance perpetual, hold to the delivery price, start again. Lines, each
stored: mid to settlement, half-spread, option fee, delivery fee, hedge fees and spread, funding.
- **No quote is used twice.** Strike and expiry are chosen on one snapshot; the sale is at the **bid of the next one**. No bid there: no cycle, counted.
- **Expiry**: the last one before the next cycle may start, so that cycles never overlap. Daily files: the expiry nearest to 30 days, and the next cycle
  starts on the first snapshot after it. Month starts: the last expiry before the next month's first day.
- **Hedge**: the wallet of the trade starts at zero, so `C` in 5.2 is its own result so far; the price of the collateral is not part of the study. Delta comes
  from the smile of the day where a daily chain exists, else from the volatility at the sale. The trade is at the open of the first 5-minute bar that starts
  at least 5 minutes after the snapshot, at the taker fee and half a spread (`[backtest] fees` and `half_spread_ticks`), by the ledger, like any other.
- Option fee: `min(rate x 1 coin, cap x premium)` per coin, 0.03 % and 12.5 % [snippet; the fee page refused us]; delivery 0.015 % with the same cap, from a
  third party only. They stand with their date in `instruments.toml`, as `[fees.deribit.option]`, beside the other fees.
- **Capital is the full notional.** We could not read Deribit's margin rules for short options, so no return on margin is shown and no liquidation is
  simulated; a real seller with less capital can be closed out in the middle of a cycle. The size is one contract: the depth behind the best price is unknown.

## 6. Quoting: data and methods

### 6.1 Books and trades

| Source | What | Period | Class | Use |
|---|---|---|---|---|
| **Binance archive** `bookTicker` and trades | best bid and ask with size | 2023-05-16 to 2024-03-30 [note] | **chart-only** | the published study; it covers the week of the live experiment of section 1 |
| Bybit files, `ob500`, later `ob200`, and trades | 500 or 200 levels, every 100 ms | from 2023-01-18 [note] | local | quotes deeper than the best price |
| Tardis | 25 levels, first day of each month | from 2019-04 | local | M3b, unchanged; the second source |

- **Raw files stay files.** Written into `book_snapshots`, 200 levels every 100 ms are 346 million rows a day. So the file is kept as it came in `[paths]
  archive`, `downloads` holds its hash, and `TapeSource` reads it in pieces of an hour. For features, `book_snapshots` gets the first `[books] levels` (5) every
  `every_s` (60). Nothing deletes a raw file; the user does.
- Order inside a tape: the time of the **matching engine**. For Bybit that is `cts` and not `ts` [page]. At equal times trades come before book changes. A
  `reset` clears the book, and with it every estimate of a queue.
- A book that is crossed, a jump in the sequence or `[books] gap_s` (300) without a row is a gap. The replay then drops its resting orders and starts again.
  Inventory is kept and closed at the first price after the gap, at the taker fee.
- Archive rows have no arrival time. `available_at` is the venue's time (`pit = "rule"`), and the replay adds `data_latency`. The Bybit host is documented
  nowhere [note]; its connector stays `experimental` until a file of the user passes.
- `data fetch --tape` prints the size before it starts (about 0.3 GB per day for bitcoin at Bybit [note]) and obeys `min_free_gb`.

### 6.2 Models

World: `dS = sigma dW`; an order at distance `d` fills at the rate `A exp(-k d)`; `q` is the inventory and `gamma` the dislike of risk.

```text
Avellaneda-Stoikov   (2008)  r = S - q gamma sigma^2 (T-t)      spread = gamma sigma^2 (T-t) + (2/gamma) ln(1 + gamma/k)
GLFT exact           (Guéant, Lehalle, Fernandez-Tapia, arXiv 1105.3115)
                     M = diag(alpha q^2 - beta q) - eta (neighbours),   alpha = k gamma sigma^2/2,  beta = k drift
                     eta = A (1 + gamma/k)^-(1 + k/gamma) exp(-k impact/2);   f = eigenvector of the smallest eigenvalue
                     d_bid(q) = ln(1+gamma/k)/gamma + impact/2 + ln(f[q]/f[q+1])/k      d_ask(q): the same with f[q-1]
GLFT closed          c1 = ln(1+gamma/k)/gamma,  c2 = sqrt(gamma/(2 A k) (1+gamma/k)^(1+k/gamma)),  d_bid(q) = c1 + (2q+1)/2 sigma c2
```
- The exact form is the default: it costs nothing, and in a hard case (volatility 1.0, `A` 0.2) the closed form says 13.12 where 11.25 is right [calc].
- `gamma` is `[quoting] risk_aversion` divided by the tick, and the limit is `inventory_limit`. Both are choices; no data give them.
- The maker fee is added to both distances. A quote that would cross is moved to the best price and counted as `clipped`. No queue, tick or latency.

**Calibration.** Prints with the same time and side are one order; its depth is the farthest price less the mid just before. The rate of orders that reach `d`
is regressed as `ln rate = ln A - k d`. The range (`[quoting] fit_range_ticks`) and its error are always returned: on one day the same data gave `k` from 0.019
to 0.063 for different ranges [note]. The window ends before the first quote that uses it.

**Signals.** Imbalance `(Qb - Qa)/(Qb + Qa)`, and order-flow imbalance over every change of the best prices (Cont, Kukanov, Stoikov, arXiv 1011.6402). The
second explains the **same** ten seconds (R² 0.63 on one day) and hardly the next (0.001) [note]. The functions carry `explains` or `forecasts` in their
names. `hurdle` prints the average forecast next to the fees of the round trip.

### 6.3 Queue and replay

Our order joins behind the size shown when it **arrives** (`now + order_latency`). `front` is what stands before it. Both rules are those of hftbacktest (its
`queue.rs`, read on 2026-12-25; the weights are its power rule with exponent 1). `old size` is the size last shown, before the trades.

```text
trade x at our price, against our side:   fill = min(left, max(x - front, 0));  front = max(front - x, 0)
trade or opposite best price beyond ours: all of the rest fills at our price
size falls by c > 0 more than the trades say; back = old size - front:
  low  (all cancels behind us)            front = min(front, new size)
  high (cancels spread by queue)          p = back/(back + front);  front = max(0, min(front - (1-p) c + min(back - p c, 0), new size))
size does not fall by more than the trades: front = min(front, new size)
touch / through                           all of the rest fills on any print at our price / only beyond it; the two extremes
```
- **The range bounds the fills of one given order, not the money.** There, through <= low <= high <= touch at every moment. A strategy that reacts to its
  fills quotes differently afterwards, and more fills can mean more loss. So the result in bp is printed under all four rules, and a claim must hold in each.
- With best prices only (Binance), an order away from the best price fills only when the price goes through it. When the best price comes back to it, `low`
  puts the whole size shown in front, `high` keeps the better of the old place and that size. Nautilus is kinder than `low` here (it empties the queue when
  the price moves away), so the two are compared on tapes with depth only.
- A cancel works after `order_latency`; until then the order can fill. The strategy learns of a fill after `data_latency`. A quote that would cross on arrival
  is rejected, as a post-only order is. `take` pays the taker fee and gets at most the size shown.
- Our order is at most `max_level_share` (5 %) of the level it joins, else it is not placed. The replay has **no impact and no reaction** of others: that
  flatters the result.
- Each day starts flat and ends flat, closed at the taker fee. Days run in parallel, so results do not depend on `n_jobs`. `ReplayRange` prints the four
  rules, markout after each of `markouts_s` (1, 5 and 30), fill share, fee tier and latency (`assumed`). It has no field for a single P&L.
- Speed: a plain Python loop with one strategy call per event handled about 340,000 events a second on one PC [calc]; bitcoin has some 8 million trades and
  quotes a day [note]. No real file was read yet: task 1 of M6c measures one day. Above 10 minutes a day, study C is registered with fewer hours and says so.

### 6.4 Pools: LVR

`V` pool value, `sigma` daily volatility of the **outside** price, `g = -ln(1 - fee)`, fee taken from what is paid in, blocks at rate `lam` per day:

```text
no fee               LVR/V = sigma^2/8 (Milionis et al., arXiv 2208.06046);   a range [P/(1+w), P(1+w)] multiplies it by 1/(1 - 1/sqrt(1+w)) while in range
arbitrage trades     share of blocks  P_t = 1/(1 + sqrt(2 lam) g/sigma)      (Milionis et al., arXiv 2305.14604)
arbitrageur keeps    ARB/V = sigma^2/8 P_t exp(g/2)/(1 - sigma^2/(8 lam))          FEE/V: the rest, so that ARB + FEE = LVR
constant blocks      ARB/V = sigma^2/8 / (1 + 1.7165 g/(sigma sqrt(block time)))      (Nezlobin, Tassy, arXiv 2505.05113)
break-even           fee x (daily volume that is not arbitrage / V) >= ARB/V
```

Never set **all** fees against `ARB`: arbitrageurs' fees would count twice. There is no "best fee" function, because nobody knows how much volume leaves when
the fee rises. Real pools and the question "were LPs paid?" are M7, which calls this module.

## 7. Configuration, commands, errors, safety

```toml
[paths]
archive = "data/archive"                # raw book and trade files, as downloaded; nothing is deleted there

[recorder]
option_settlements = ["coin"]           # coin, usdc; one or both: which options of [recorder] option_assets are recorded

[providers.tardis]                      # one more key in the table of M3b
snapshot_minutes = [1, 2]               # minutes after 00:00 UTC whose option chain is kept from a free file; rising, 1 to 60

[options]
min_hours_to_expiry = 24                # hours; a shorter option enters no smile and no variance; 1 to 720
min_strikes = 5                         # usable strikes that a smile needs; 5 to 100
max_forward_gap_bps = 20                # basis points between stored forward and parity before a flag; 1 to 1000
tenors_days = [7, 30, 90]               # days, rising; 1 to 365
min_windows = 12                        # windows that do not overlap, for an interval and a verdict; at least 12
delivery_lag_min = 5                    # minutes after the expiry until a delivery price counts as known, assumed; 0 to 1440

[books]
levels = 5                              # levels of each side kept in `book_snapshots`; 1 to 200
every_s = 60                            # seconds between two of these snapshots; 1 to 3600
gap_s = 300                             # seconds without a row, then a gap; 1 to 3600

[quoting]                               # read by `mm calibrate` and `mm simulate`
risk_aversion = 0.01                    # gamma, per tick of price and order held; above 0, up to 10
inventory_limit = 3                     # orders held on one side, at most; 1 to 1000
fit_range_ticks = [1, 100]              # ticks from the mid price, nearest and farthest, for the fit of fills; 0 to 100000
horizon_s = 3600                        # seconds of one simulated path; 1 to 86400
steps = 3600                            # steps of a path; 10 to 1000000
paths = 1000                            # simulated paths; 100 to 1000000

[replay]
order_latency_ms = 250                  # milliseconds from our decision to the book, assumed, not measured; 0 to 60000
data_latency_ms = 100                   # milliseconds from the book to us, assumed; 0 to 60000
max_level_share = 0.05                  # our order, as a share of the level it joins; above 0, up to 1
markouts_s = [1, 5, 30]                 # seconds after a fill at which its result is measured; rising, above 0, up to 3600
```

`config_version` rises by one from what the part built before left, and `doctor` gets the step. All shipped values and bounds are mine [default]. None of these
keys touches an order or a limit. **What is registered with a study is no key**: its windows, rules and thresholds of refutation (section 9). Nor are parts of a
method: the grid of `g`, the width and steps of the integral, the two strikes without a bid. The files of M6 cost no money; the caps of design 7.2 stay as they
are.

| Command | Does |
|---|---|
| `options chain`, `options smile`, `options variance` with `--asset`, `--settle`, `--at`, `--tenor` | one snapshot: quotes and reasons; fit and tests; variance with its error |
| `options premium` with `--source`, `--start`, `--end` | the premium with windows, smallest visible mean, verdict or refusal |
| `options straddle` with `--source`, `--start`, `--end` | the cycles of 5.6, line by line |
| `mm calibrate`, `mm simulate`, `mm replay` with `--instrument`, `--day` or `--start` and `--end`, `--strategy`, `--synthetic` | intensity; planted world; range of the replay |
| `lvr` with `--sigma`, `--fee-bps`, `--block-seconds`, `--range`, `--volume-ratio` | loss, share kept by arbitrage, break-even |
| `data fetch --tape` | raw book and trade files of the chosen days |

Common options and exit codes as in design 13.4. The HTTP API gets `/v1/lvr` and `/v1/mm/quotes`, both pure formulas. Results from Deribit, Bybit, Tardis and
optionsDX are refused there by their licence, as design 7.1 demands.

**Errors.** One bad expiry, hour or day is logged with its reason, and the rest goes on (exit code 4). Fewer than `min_strikes` usable strikes: no smile. A
tenor outside the listed expiries: none, never the nearest one. Missing delivery price, funding or hedge bar: the cycle is a gap and is counted. A strategy that
raises ends its day, which is marked failed and counts as a trial.

**Safety.** Nothing here sends, signs or reads a key. The executor and the broker types of design section 11 do not change; the gate only refuses more. `mode`
has no effect on these commands. `paper`, `trade plan` and `trade run` also refuse every instrument of kind `option`, in each mode and whatever
`products_allowed` says, with the existing reason `product_not_allowed`. No module of `mm/` imports `brokers`, `engine_nt` or `ops`. Tests prove all of this.

**Without keys.** [author] All of it is built on invented payloads. Every connector and format that never met a real answer is `experimental` in `providers
list`, in its docstring and in the guide: linear chains, delivery prices, the Bybit books, `bookTicker`, the month starts of Tardis.

## 8. Tests with known answers

Volatility in %, unless said otherwise. Inputs are invented.

| Test | Expected |
|---|---|
| call, F 50,000, K 60,000, T 0.25, volatility 0.6; its delta, net delta, and finite difference of `F dv/dF` | 2,720.2817 USD; 0.0544056347 coin; put 0.2544056347 coin; difference -0.2; 0.3235701541, 0.2691645194, equal to 1e-8 |
| at the money, 36 hours left; the same with whole days | 0.0153438; 0.0125284, which must fail |
| at the money, 2 h left, F 50,000, volatility 0.6 | average settlement 165.08 USD; plain 180.84; simulation of 400,000 paths within 3 standard errors of 0.38 |
| half of the window done, mean so far 50,000, K 50,000, F 50,000 | 18.46 USD: half the price of an option with 5 minutes (15/3) left; with K 24,000 (`K*` < 0) the call is worth 26,000 |
| option fee per coin at premium 0.0544; 0.0024; 0.0020; 0.0005 | 0.0003; 0.0003; 0.00025; 0.0000625 |
| sell the call above at 0.0544056347, delivery at 66,000, both fees | -0.0369534562 BTC, -2,438.93 USD |
| hedge of that short call, wallet `C` (marked) 0 and 1 BTC; as an inverse future, and as a linear perpetual of 0.26916452 and -0.73083548 coins | +13,458.23 and -36,541.77 USD; change of dollar equity per dollar 0 to 1e-9; with the coins held in place of `C` it is -0.0544, which must fail |
| SSVI slice theta 0.0295890411, phi 2.5, rho -0.3 as raw SVI | a 0.0134630137, b 0.0369863014, m 0.12, s 0.3815756806; equal to 1e-15; min g on [-1.5, 1.5] 0.37909; at k = -0.2, 0, 0.2 and 30 days 65.658, 60.000, 57.310 |
| the published slice with arbitrage (a -0.0410, b 0.1331, rho 0.3060, m 0.3586, s 0.4153) | min g -0.03286 near k 0.879: rejected, the SSVI fallback is used and has min g >= 0 |
| planted SVI slice, spread 1 point, 15 strikes | every volatility back within 0.05 points |
| flat 60, 30 days, F 50,000: strikes 50 apart from 5,000 to 200,000; cut at 5 % delta; 1,000 apart; 5,000 apart from 20,000 to 100,000 | 60.00; 58.99; 60.07; 61.66 |
| the last one with no bid at 60,000; with none at 65,000 and 70,000 | 62.72, all other strikes kept; 60.75, the call side ends at 60,000 |
| the SSVI slice above, dense strikes; cut at 5 % delta | 61.88; 60.27 |
| bid only, ask only, neither, crossed | no weight in the fit, each with its own reason; no mid is invented |
| implied = true volatility 60 in the invented world; implied 65 | premium 0 within its error; 0.0625 in yearly variance within its error |
| 6 months of hourly rows; 42 windows with sd 0.299; 12 with the same sd | 6 windows, no interval, no verdict; smallest visible mean 0.132; 0.266 |
| 1,000 worlds with 12 windows and no premium, normal | the 95 % interval misses 0 in 3.6 to 6.4 % |
| Avellaneda-Stoikov: S 100, T 1, sigma 2, k 1.5, A 140; gamma 0.1; 0.01 | spread at the start 1.6908; 1.3689; mean over time 1.4918; 1.3490 with steps of 0.005; simulated with gamma 0.1: profit 65.0 ± 1, sd of final inventory 2.9 ± 0.3 (published) |
| GLFT, A 0.9, k 0.3, gamma 0.01, sigma 0.4, limit 30: exact, q = 0; 10; 20; 30; then q = 0 with drift 0.002; with impact 0.5 | bid 3.3245; 4.2307; 5.1197; inf; 3.2108; 3.5762, ask 3.3245; 2.4174; 1.5259; 0.0479; 3.4381; 3.5762 |
| planted A 8, k 0.3, 10 hours of orders; planted loss of 0.5 after each fill | both within 2 %, and the largest depth per 100 ms must fail this; markout -0.5 |
| bid, size, ask, size: (100, 5, 101, 4), (100, 7, 101, 4), (100, 7, 101, 1), (100.5, 2, 101, 1), (100.5, 2, 101.5, 6) | order-flow imbalance 2, 3, 2, 1 |
| tape T below | low: 1.0 filled at step 6; high: 1.0 filled at step 4 |
| 1,000 random tapes, one fixed order on each | filled quantity through <= low <= high <= touch at every moment |
| tape T as a book with depth through Nautilus, `queue_position` on, no latency in both | equal to low, price, time and quantity |
| best price moves away and comes back with 7, 3 in front before | front 7 in low, 3 in high |
| order arrives 250 ms after the decision, the trade comes after 200 ms; after 300 ms | no fill; fill |
| buy 0.01 at 50,000, mark 50,000.05: fee 2 bp; rebate 0.5 bp | -0.0995; +0.0255 USD, both also by the ledger |
| a stored `instruments` row without the two new fee fields, then the next snapshot | reads back with `None`; no new version is written |
| straddle on an invented chain whose bid falls between two snapshots | strike from the first, price from the second |
| each key of section 7: another value, then one step beyond its bound | the result moves with it; `ConfigError` with file, line and key |
| everything after `t` replaced | each quote, feature, fit and `k` up to `t` identical; `n_jobs` 1 and 4: equal bits |
| LVR, sigma 5 % a day, no fee; range of 1, 5, 10, 50 % | 3.125 bp a day; 201.5, 41.5, 21.5, 5.45 times |
| fee 5 and 30 bp, blocks of 12 s, random; then constant blocks; then break-even turnover a day, all volume and without arbitrage | ARB 1.4206 and 0.3812 bp, FEE 1.7044 and 2.7438 by the paper's formulas, sum equal to LVR within 1e-5, share of blocks 0.4545 and 0.1218; ARB 1.2720 and 0.3205; 0.625 and 0.104, 0.284 and 0.0127 |
| each command of section 4 with an `EventStrategy`; `paper`, `trade plan`, `trade run` with an option, also with `option` in `products_allowed` | exit code 5, `event_strategy_research_only`; `product_not_allowed` |

**Tape T.** Buy 1.0 at 100, joining behind 10.

| Step | Event at 100 | `front`, low | `front`, high |
|---|---|---|---|
| 1 | size grows from 10 to 16 | 10 | 10 |
| 2 | trade of 4, size 12 | 6 | 6 |
| 3 | size falls to 8 without a trade | 6 | 4 |
| 4 | trade of 5, size 3 | 1 | 0, **1.0 filled** |
| 5 | size confirmed at 3 | 1 | |
| 6 | trade of 2 | 0, **1.0 filled** | |

`TapeSource` gets a contract suite (order, reset, gap, licence, hash). The invented market gains a linear chain, one-sided quotes, delivery prices, a tape.

## 9. Studies and notebooks

Deribit, Bybit, Tardis and optionsDX rows are local, and so is anything derived from them. So committed notebooks show invented data or charts of the Binance
archive. The numbers of M6 are 18 to 21; M7 has 22 to 27, M8 has 28 to 34, M5c none.

| Nb | Question | Published part | Local part |
|---|---|---|---|
| 18 | What does an option chain say, and what does it hide? | invented chain, interactive: units, missing sides, smile, variance and its error | the newest recorded chain, coin and USDC side by side |
| 19 | Is the seller of volatility still paid? | Binance BVOL against Binance bars: static charts and aggregates | DVOL from 2021; studies A and B |
| 20 | Can a slow maker with retail fees earn? | Binance archive: study C, static | the same rules on Bybit books, for quotes deeper than the best price |
| 21 | Do the models return what we planted? | invented quoting and pool worlds, interactive | none |

**A. Premium, a replication: the sample was seen in the research.** Bitcoin, BVOL from 2023-06, 42 windows of 30 days, one trial. BVOL describes the next 30
days [page] and comes from the options of **Binance**, not Deribit. Metric: mean premium. Supported if the 95 % interval lies above 0; refuted if it lies
below 0; otherwise inconclusive, **which is the likely result** (5.5). Ether is shown, and is a second trial. No costs: the chart says "not a trading result".

**B. What a seller keeps**, local, bitcoin, the rule of 5.6, two trials. Metric: mean net result per cycle in % of the forward.
- Primary: Tardis month starts, 2020-01 to 2026-11, at most 83 cycles, the weak years 2025 and 2026 included. Supported if the interval of Student's t lies
  above 0; refuted if below. Fewer than 60 cycles loaded: inconclusive, whatever the number.
- Second: optionsDX, 2021-06 to 2024-09, about 39 cycles, with a daily smile for the hedge. It ends before the weak years, so a good result there says nothing
  about today. The worst cycle is always printed beside the mean, and the years apart.

**C. A slow maker.** Binance archive, 20 days drawn by seed from 2023-05-16 to 2024-03-30, without 12 to 19 February 2024; bitcoin, and one small coin: the
perpetual of median volume on the first day among those with files for the whole period. Two rules: join the best price on both sides with at most 3 units; GLFT
with a fit on the day before; its `gamma` and its range of the fit are not chosen yet and are written into the registration, before any result. Four fill rules.
Latency 250 ms; also 50 and 1,000 ms for bitcoin, first rule, `high`. 18 trials.
- Primary: net result in bp of the filled amount, bitcoin, first rule, fee 2 bp. Claim: below 0. Supported if the 95 % interval over the 20 days lies below 0
  under **all four** fill rules; **refuted if it lies above 0 under `low` and `high`**, and then section 1 of this spec and the README are corrected; else
  inconclusive. The table of section 1 makes "supported" nearly certain: this part tests the replay as much as the market.
- The open question is the small coin, registered as a study of its own with the same metric and the same rule for a verdict. It speaks for one coin that
  survived the whole period, chosen before any result, and not for "small coins". A result above 0 leads to a study on more coins, not to a strategy.
- **Outside check**: the first rule, without the inventory limit, minimum size, on 12 to 19 February 2024. The live experiment did the same: an order at each
  best price, moved when the best price moved. It filled 54.6 % of its orders, with markouts of -0.06 to -1.16 bp. Its latency is not in the paper, so the
  check runs at 10 ms and at 250 ms. If `low` to `high` does not contain 54.6 % at either, every replay carries the label `not validated`, and the notebook
  shows by how much it misses. This checks fills, not profit.

**D. Planted worlds** (nb 21). 200 worlds each for `A`, `k`, the loss after fills, and `sigma^2/8`. The code is wrong if a 95 % interval misses the truth in
more than 10 % of them. Each study is registered before its first result (design section 9), as `m6-a` to `m6-d`, with the settings it used. A refuted one is
published at the same size. **Findings without code**: signed dealer gamma cannot be observed; VPIN adds nothing beyond volume and volatility; imbalance
explains the present, barely the future; "always sell volatility" is not supported.

## 10. Order of work

M6 needs M1 (data), M2 (ledger, studies), M3a (realised variance) and, for the month starts, the Tardis connector of M3b. M6c follows M6b. M6-0 needs only M0c.
It, M7-0 (notices) and M8-0 (liquidations) all change `[recorder]` and `schedule`, so they are built one after the other, in this order.

| Part | Content | Gate |
|---|---|---|
| **M6-0**, one day, as early as possible; may be approved alone | the recorder takes linear chains (open point 1); the back-fill of option trades of design 7.3 is run once while its host answers (open point 2) | contract suite; the size of a day measured; the old items unchanged |
| **M6a** Options | 5.1 to 5.6, options in the ledger, the reader of month starts, commands, nb 18 and 19 | known answers of section 8; on recorded chains, `mark_iv` and `forward` give back 95 % of the marks within 1e-4 coin, or the miss is explained |
| **M6b** Models and pools | 6.2, 6.4, `simulate`, nb 21 | planted worlds; published tables of the models |
| **M6c** Books and replay | speed and size of one real day first; `TapeSource` for Binance, then Bybit, with the reader of Binance trade files that M8d uses too; `on_event`; nb 20 | tape T, order of the four fill rules, agreement with Nautilus, outside check done and printed |
| **Release 0.3** | docs, README, `CHANGELOG`, guide "Why this package does not quote for you" | `make check`; notebooks executed; connectors without a real run listed as `experimental` |

If the agreement with Nautilus fails, M6c stops until ours is fixed, or the difference is written down with a small tape that shows it.

## 11. What changes in the approved design

| Section | Change |
|---|---|
| 5.1, 9 | the modules of section 4, `defi/lvr.py` included, which M7 uses unchanged; services "options", "quoting" and "pool loss" |
| 6.2 | `FeeSchedule` gains `premium_cap` and `delivery`, both `Decimal` or `None`, default `None`. A `None` is not written to the stored text, or every instrument would get a new version on the next snapshot |
| 7.1 | protocol `TapeSource` and type `Tape`, for raw books in order; `BookHistorySource` stays, for the sampled levels; no new table |
| 7.2 | order books: Binance `bookTicker` archive first, then Bybit; **no OKX books**, which the design names: no study needs them, nobody has seen the format, and `TapeSource` lets anybody add them; month starts of Tardis for the option chain; delivery prices as a series of Deribit |
| 7.3, 13.1 | the recorder can take USDC-settled options: key `option_settlements` |
| 8.1 | one sentence: a coin option is linear in its coin price; the coins held are the wallet less the open option value; expiry uses the existing settlement event |
| 10 | `EventStrategy`, `EventContext`, `Quotes`; research only |
| 11.3 | two refusals more: an `EventStrategy` (`event_strategy_research_only`), and an option in every mode, whatever `products_allowed` says (`product_not_allowed`, today checked only before live) |
| 13.1, 13.4, 13.5 | the tables and keys of section 7; SciPy named in the extra `stats`; commands `options`, `mm`, `lvr`, option `data fetch --tape`; two API routes |
| 15.3, 17 | notebooks 18 to 21; M6 in three parts and M6-0; machine learning on the book, a row of the brief (A5), taken out: no source shows a gain after retail fees |

Approving this document approves these changes (design section 18). Nothing changes in sections 2 and 12; nothing is loosened in 11.

## 12. Open points for the author

Points 1 and 2 come first: **while they wait, data are lost for good.** Each can be answered without the rest of this document.

| # | Question | Recommendation | Until you answer |
|---|---|---|---|
| 1 | **Data are lost while this waits.** Shall the recorder also take the options settled in USDC? They cannot be fetched later. It adds two calls an hour at Deribit, under the terms that you accepted at your own risk (design 16.1), and an unmeasured size, probably below the 3.5 MB a day of today | **yes, now**, before the rest of M6 | only the options settled in the coin are recorded; every hour of the others is lost |
| 2 | **Data are lost while this waits.** When does the back-fill of two years of Deribit option trades run? You approved it (design 7.3, 16.1). Missing are your date in `[providers.deribit] accept_terms` and one run. Deribit says that the server behind it will be switched off and gives no date | **as soon as the recorder of M0c is installed**; later it may be gone | nothing is fetched; the window moves on every day, and its oldest day is lost |
| 3 | Study B needs past option prices from outside. (a) Tardis gives the first day of each month free and without an account; it needs your date under its terms (personal use; no passing on). (b) optionsDX gives daily chains for 0 USD, but only you can open the account and order the 40 months; it states no licence. Everything stays on your disk. Which? | **(a) now, (b) when you have half an hour**; (a) covers 2025 and 2026, (b) does not | study B runs on invented data only |
| 4 | Shall quoting and `on_event` stay research only, with paper refused too? Paper would look like a promise, and its fills are as invented as those of the replay | **yes** | research only |

Not asked, because a default is enough: the local part of notebook 20 loads 20 days of Bybit books, about 6 GB, on the PC and not on the server;
`data fetch --tape` shows the size first and obeys `min_free_gb`.

## 13. Not verified

- Deribit's fee page, contract pages and margin rules refused us (403). The fee, its cap and the two-step settlement are from search results, the delivery fee
  from a third party. A person should read them once and put the date in the file.
- The averaging window of the **USDC** options: Deribit writes that they use the delivery price of the coin options [page]; the window is from our note.
- That Nautilus' `queue_position` behaves as its documentation says. The setting is in `2.0.0rc11`; it was not run.
- The columns, the sizes and the coins of the `bookTicker` files; the trade files of Bybit; the host of its book files, whose terms nobody has read.
- How many month starts the free quota of Tardis lets through, and that 00:01 already shows every strike. The time of day of the optionsDX quote.
- Latency: that of the live experiment is not in the paper; our 250 and 100 ms are assumptions, and the clock check of M4 can measure the first one.
- The shipped values of `[quoting]` and `[books]`: my choice, tried on nothing.

## 14. Sources

Research notes of 2026-12-24, in [research](../../research/): synthesis, funding-basis-vol-options, market-making-microstructure, market-data,
ext-volatility-tails-seasonality, paid-data, nautilus-backtest, backtest-execution-methodology. Black-76 is Black 1976.

Read on 2026-12-25:
- Jia, Moallemi, Wang, Zeng, "Who Loses and Why?", AFT 2026, extended abstract: <https://doi.org/10.4230/LIPIcs.AFT.2026.36>.
- Albers et al., "The Market Maker's Dilemma", dates and rules of the live test: <https://arxiv.org/abs/2502.18625>.
- Deribit: [chain fields](https://docs.deribit.com/api-reference/market-data/public-get_book_summary_by_currency), [USDC
  options](https://insights.deribit.com/education/usdc-settled-btc-eth-options-launch/); search results for fees and settlement.
- [NautilusTrader, queue position](https://nautilustrader.io/docs/latest/concepts/backtesting/trade-execution/), newest version; [hftbacktest,
  `queue.rs`](https://github.com/nkaz001/hftbacktest/blob/master/hftbacktest/src/backtest/models/queue.rs).
- [Bybit, order-book fields](https://bybit-exchange.github.io/docs/v5/websocket/public/orderbook); [optionsDX,
  fields](https://www.optionsdx.com/option-chain-field-definitions-for-deribit-options/); [Binance, what BVOL
  is](https://www.binance.com/en/support/faq/f57e2594db3245d59cb538effe432d0d).

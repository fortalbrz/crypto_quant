# Price discovery, premia, liquidations and data quality (rows D2, D3, D4)

Date: 2026-12-24. Design stage, no package code. Evidence labels: **[opened]** = I read the text; **[abstract]** =
abstract or listing page only; **[snippet]** = search result only; **[verified]** = recomputed or re-read in the
adversarial pass (last section); **[pilot]** = my own computation on public files
downloaded today (few days, one or two venues: a sanity check, not a result). Section 6 lists the sources.

## 1. Verdict

1. **Build price discovery at 0.1 to 1 s with PILS + IPES + Hayashi-Yoshida.** Hasbrouck bounds alone say nothing at 1
   s. The perp-over-spot lead is small and depends on two clocks agreeing within 10 to 50 ms: a finding to test, not a
   fact.
2. **ETF and CME price discovery: later.** Free history is 1-minute and days long; the pilot is not identified.
3. **Premia are cheap, free and the best study here.** In normal times the BRL and KRW "bitcoin premium" is mostly a
   dollar premium (USDT against FX). When a venue suspends transfers it becomes a venue premium: up to 13 % in Brazil
   this month.
4. **No free feed gives complete liquidations for the largest venues.** Label completeness per venue; never sum venues.
5. **Crowding and early warning are studies, not v1 signals.** I found no out-of-sample, net-of-cost evidence.
6. **Do not ship a "wash-trading percentage".** Coinbase and Kraken fail the 2019 tests today.
7. **Data quality has the highest value per line of code**, with exact free fixtures (section 4).

## 2. Findings

### 2.1 Price discovery measures

Two log prices with cointegrating vector (1, -1); `d` is the first difference:

    d p_t = c + a (p1 - p2 - mu)_{t-1} + sum_{k=1..K} G_k d p_{t-k} + e_t,     Var(e) = O (2x2)
    psi = (a2, -a1) / (a2 - a1)                    common row of the long-run matrix, up to scale (orthogonal to a)

| Measure | Formula | Note |
|---|---|---|
| Component share, CS (Gonzalo-Granger) | `CS_i = psi_i` (sums to 1) | reflects the *other* market's noise, not information; can leave [0, 1] |
| Information share, IS (Hasbrouck) | `IS_i = ([psi F]_i)^2 / (psi O psi')`, `F` = lower Cholesky of `O` | depends on the order; report both orders as bounds |
| Price discovery share, PDS | `PDS_i = psi_i (O psi')_i / (psi O psi')` | order-free; equals IS when `O` is diagonal; can leave [0, 1] |
| Information leadership share, ILS | `r_i = IS_i / CS_i`, `ILS_1 = r_1^2 / (r_1^2 + r_2^2)` | valid only for uncorrelated residuals |
| **Price information leadership share, PILS** | `b = O psi' / (psi O psi')`, `PILS_i = b_i^2 / (b_1^2 + b_2^2)` | order-free, valid for correlated residuals |

Definitions follow Shen-Zivot (2024) and the Zivot-group dissertation, both [opened]. The text extraction lost Greek
letters, so I rewrote the formulas from the definitions and checked them by simulation. `b_i` is the response of market
i to the permanent shock. The sources define PILS for two venues: keep v1 bivariate, run pairs against one hub.

**Why PILS.** Simulation [pilot], T = 200,000, share of market 1:

| Case (truth) | CS | IS bounds | PDS | ILS at IS midpoint | PILS |
|---|---|---|---|---|---|
| 1 leads by one step, tiny noise (1 leads) | 1.05 | [0.999, 1.000] | 1.00 | 1.00 | 1.00 |
| Same speed, noise sd 0.2 vs 1.0 (**tie**) | 0.96 | [0.47, 1.00] | 0.96 | **0.01** | **0.500** |
| 1 leads one step but is noisier, 1.0 vs 0.2 (1 leads) | 0.53 | [0.54, 0.91] | 0.78 | 0.84 | 0.90 |
| Same speed, equal noise 0.5 (tie) | 0.51 | [0.10, 0.91] | 0.51 | 0.49 | 0.50 |

CS, IS and PDS call the quieter market the leader. ILS built on the IS midpoint, a common shortcut, can point the wrong
way.

**PILS limits.** It rewards the size of the first reaction, so a market that overshoots looks like a leader. Shen,
Huang, Zuo and Zivot (January 2026, eq. 12, 13 and 23 to 25 read on the rendered pages [verified]) score accuracy
instead:

    xi     = a_perp' / (a_perp' (I - sum G_k) 1),   a_perp = (a2, -a1)     common row of the long-run matrix, TRUE scale
    d_i    = (O xi')_i / (xi O xi')                                        first response; 1 = the full long-run effect
    IPES_i = exp(-|d_i - 1|) / sum_j exp(-|d_j - 1|)                       n markets; larger = more accurate

- It uses the **absolute** distance. The squared one is a different measure, PIES. The dissertation defines it twice
  with opposite meaning: `(d_1 - 1)^2 / sum_j (d_j - 1)^2` in eq. 2.33 (the smaller value leads), `(d_2 - 1)^2 /
  sum_j` in its Table 2.1 (the larger leads). Do not ship PIES.
- With the normalised `psi` the scale of `d` is wrong and IPES is meaningless; PILS does not depend on the scale.
- Simulation [verified], 300,000 steps, partial adjustment. First responses 1.6 and 1.0 (market 2 is right): estimated
  1.63 and 1.02, PILS_1 = 0.72 (wrong), IPES_1 = 0.35 (right). Responses 0.9 and 0.5: PILS_1 = 0.76, IPES_1 = 0.61, both
  right.
- On market data [verified], perp and spot, 0.1 s, K = 50: `d` = (0.79, 0.58) and (0.80, 0.63) on the two calm days,
  stable for K = 20 to 100; both measures name the perp (IPES 0.55 and 0.54). On **2025-10-10** `d` = (1.32, 1.03):
  the perp *overshot*, PILS = 0.62 but IPES = 0.43 (0.39 to 0.47 for K = 20 to 100). At 1 s they agree again (0.63 and
  0.55).
- Report both, with `d` and a sweep over K. If they disagree (`d_1 + d_2 > 2` or `< 0`), claim no leader.

**Sampling interval decides the answer** [pilot]. Binance BTCUSDT perp (market 1) vs spot, last trade, full UTC days:

| Interval | residual corr. (3 days) | IS bounds, 2026-12-16 | CS, 2026-12-16 | PILS (3 days) |
|---|---|---|---|---|
| 0.1 s | 0.71 / 0.76 / 0.25 | [0.40, 0.99] | 0.85 | 0.65 / 0.62 / 0.62 |
| 1 s | 0.94 / 0.94 / 0.70 | [0.18, 0.99] | 1.25 | 0.57 / 0.54 / 0.63 |
| 5 s | 0.99 / 0.99 / 0.92 | [0.08, 0.99] | 1.76 | 0.53 / 0.52 / 0.58 |
| 60 s | 1.00 / 1.00 / 0.99 | [0.07, 0.96] | 4.87 | 0.51 / 0.50 / 0.56 |

Days: 2026-12-16, 2026-12-22, 2025-10-10. The perp leads modestly, and the evidence disappears as the interval grows.
Hayashi-Yoshida on ticks, one hour per day (14 to 15 UTC): best lag **10 ms** with the perp leading on all three days,
lead-lag ratio 2.6 / 2.5 / 1.7 (lag grid 5, 10, 20 ms: 5 and 10 ms are nearly tied). Perp stamps are in milliseconds and
spot stamps in microseconds.

**One hour per day is too thin, and the lead depends on the clocks** [verified]:
- Four hours per day (03, 09, 14, 20 UTC), 5 ms grid: the perp leads in 11 of 12 hours, best lag 5 to 25 ms. On
  2026-12-22 at 09 UTC **spot leads** by 10 ms with a lead-lag ratio of 0.28.
- The ratio is *not* safe against clock skew, as an earlier version said. If perp stamps ran 20 ms early, the
  ratio would fall below or to about 1 in 7 of the 12 hours.
- PILS at 0.1 s moves from 0.65 / 0.62 / 0.62 to 0.62 / 0.59 / 0.60 with a 10 ms shift of the perp stamps, and to
  0.48 / 0.44 / 0.50 with 50 ms.
- So: always publish a clock-shift sensitivity (0, 10, 20, 50 ms) beside any leadership number. I found no official
  figure for the skew between the Binance spot and futures engines.

**ETF and CME** [pilot]: 1,482 common regular-session minutes (18 to 23 December 2026, Yahoo, daily means removed). IBIT
vs spot gives `a = (-0.62, -0.40)`: both coefficients negative, CS = -1.9, IS bounds [0.05, 0.88]. CME vs spot is alike.
One minute cannot rank them.

**Literature**
| Study | Data | Result | Status |
|---|---|---|---|
| Mohamad 2025, Comput. Econ. | ETFs vs spot, 5 min, 2024-01-11 to 2024-10-11; IS, CS, ILS | IBIT, FBTC, GBTC lead about 85 % of the time | [abstract]; 5 min is coarser than the interval at which my pilot stops being informative; paper not read, so no verdict |
| Frino et al. 2025, J. Futures Mkts | CME vs spot, 1 s, noise-aware | futures generally lead, varies by day; more around macro surprises | [abstract] |
| Plazuelo et al. 2025, arXiv 2506.08718 | CME vs Binance spot, five days in 2024 | futures IS 0.52 to 0.56 on four days, 0.16 on 5 August; HY lag 55 to 150 ms on the four | [opened]; five days only |
| Alexander-Heck 2020 | offshore perps and futures, CME, US spot, minute data | offshore perps lead; CME and US spot follow | [snippet]; pre-ETF |
| Seo et al. 2026, arXiv 2608.09188 | equity perps while the cash market is closed | IS and lead-lag tests have power equal to size when marks reference each other | [opened, abstract] |

I found no tick-level study of the ETF era that covers Binance, Bybit, OKX, Coinbase and CME together. That is a gap a
study can fill in part. None of these results is a trading return: a 10 ms lead is not capturable from a Python SDK.

**Traps**
- Trades carry bid-ask bounce and stale prices. Use midquotes where they exist: Binance UM `bookTicker` dumps stop at
  2024-03-30.
- Align on exchange time, never on arrival time, and take the last value **at or before** the grid point.
- Futures and ETFs carry a basis that drifts. Remove a daily constant, never a full-sample one in a point-in-time use.
- `leadlag.hayashi_yoshida` measures lags in *positions of the union calendar* and builds a lags x n array. Ticks need
  lags in clock time, one lag at a time or in chunks (memory O(n), not O(L n)), and last-price-per-timestamp
  de-duplication.
- Its CCF p-value assumes independent series under the null; perp and spot are near-duplicates, so use block-bootstrap
  intervals.

### 2.2 Premia and limits to arbitrage

Makarov-Schoar (JFE 2020) [opened]: arbitrage index per minute = max over venues of the minute VWAP divided by the min,
averaged over the day. January 2017 to February 2018: about 1.5 for months across all venues, below 1.03 within Korea
for most of September to December. Deviations are larger across than within countries, co-move, and open when bitcoin
rises. The common component of signed volume explains about 80 % of returns; five-minute R2 is 54 %. Their numbers are
2017-2018: do not reuse them as current.

Three legs, in log points (all free; only FX does not trade 24/7):

    total  = ln P(BTC/LCU) - ln P(BTC/USDT) - ln P(USDT/USD) - ln FX(LCU per USD)
    coin   = ln P(BTC/LCU) - ln P(BTC/USDT) - ln P(USDT/LCU)      bitcoin against the local USDT price
    stable = ln P(USDT/LCU) - ln FX(LCU per USD)                  local price of the USDT dollar
    peg    = -ln P(USDT/USD)
    total  = coin + stable + peg

Hourly [pilot], basis points, mean (sd), hours with a fresh FX quote; hub Binance BTCUSDT, USDT/USD from Coinbase. Share
= cov(leg, total) / var(total).

| Local venue | Window | total | coin | stable | peg | shares coin / stable / peg |
|---|---|---|---|---|---|---|
| Binance BTCBRL, USDTBRL | 2024-12-26 to 2026-12-24 | 31 (38) | -0.4 (1.9) | 27 (37) | 4 (6) | 0.00 / 0.96 / 0.04 |
| Mercado Bitcoin, same pairs | same | 28 (62) | 0.7 (47) | 24 (42) | 3 (6) | **0.55 / 0.44 / 0.01** |
| Mercado Bitcoin without 23 Nov to 7 Dec 2026 | same | 29 (38) | 0.9 (15) | 25 (37) | 3 (6) | 0.09 / 0.87 / 0.04 |
| Upbit KRW-BTC, KRW-USDT | 2025-08-11 to 2026-12-24 | 71 (159) | 1.1 (8.6) | 65 (159) | 5 (6) | 0.01 / 1.00 / -0.01 |

- The Binance row is nearly mechanical: all pairs sit on one platform. **A local premium must be measured on a local
  venue.**
- Korea's quarterly mean (without the peg leg) moves from +253 bp (2025Q4) to -65 bp (2026Q2). The sign changes.
- **USDT and USDC basis** [pilot], two years hourly: USDT/USD at Coinbase mean -3.4 bp, sd 6.2, hourly closes from -25
  to +51; now -12. The +51 is 2025-10-10 21:00 UTC: USDT rose in the crash. Kraken's daily high that day was 1.028.
  USDC/USDT at Binance mean 2.2, sd 5.7, from -44 to +25. Small, but not zero: never set USDT = USD.

**Two natural experiments in limits to arbitrage** [pilot; events from press reports]. They are recent, dated and free:

| Event | Gap: ln(Mercado Bitcoin BTC-BRL / Binance BTCBRL) |
|---|---|
| Binance: theft of about 6.3 bn USD late on 29 October 2026; deposits and withdrawals paused; withdrawals back in phases from 1 November [verified, two outlets] | within 8 bp on the two days before; daily median +15 bp (30 Oct), **+123 bp (31 Oct)**, +10 bp (1 Nov). Binance BTCUSDT against Coinbase BTC-USD moved only from about 1 to 11 bp (peg-adjusted), so the BRL books detached, not the dollar books |
| Mercado Bitcoin: attack on 2 November 2026; crypto transfers suspended until 17 December; no BTC candles from 2 to 23 November | **-640 bp** (23 Nov, daily median) to **+1,296 bp** (5 Dec, hourly maximum); from 8 December the daily median stays within 50 bp |

Both gaps opened while transfers were suspended, which is what limits to arbitrage predict (Makarov-Schoar make the case
for capital controls). At Binance the gap closed on the day withdrawals restarted. The timing is not clean elsewhere:
at Mercado Bitcoin the gap had mostly closed by 8 December, before withdrawals reopened on the 17th (deposits were
scheduled for the 11th), and trading was thin and only partly open. Two events, no causal test. The gaps were not free
arbitrage either: customers could not withdraw coins, and the venue itself was the risk. A backtest without a
transfer-status table would book them as alpha.

- **FX is the weak leg.** 40 % of the hours in the Brazilian window had no FX quote newer than 1 h (nights, weekends).
  PTAX is a daily fix. Report the premium only when FX is fresh, and carry `fx_age`. A forward-filled weekend FX rate
  creates a premium and its "reversion".
- **Limits to arbitrage are inputs, not code:** capital controls, account residency, taxes, withdrawal times, no
  shorting on many local venues. Brazil's BCB Resolution 521/2025 brings stablecoin services into the FX framework;
  whether an IOF tax on stablecoins is in force **could not be verified** [snippet].
- Niu (2025, [abstract]): on a P2P venue, premia predict short-term depreciation for unconstrained currencies.
  LocalBitcoins has closed, so its data cannot be extended.

### 2.3 Open interest, liquidations, auto-deleveraging

**What the public feeds omit** (tested 2026-12-24 without a key)

| Venue | Free source | Completeness and depth |
|---|---|---|
| Binance USD-M | stream `!forceOrder@arr` | one order per symbol per 1000 ms, by its own docs; every liquidation only before 2021-04-27 (Tardis). Docs say "largest" on the all-market page [verified]; Tardis says "latest" [verified]; the symbol page could not be re-read |
| Binance USD-M | file `liquidationSnapshot` | gone: directory absent; REST `allForceOrders` returns 404 |
| Binance COIN-M | file `liquidationSnapshot` | frozen: 2023-06-25 to 2024-10-14 for BTCUSD_PERP; every row duplicated in both files opened; at most one distinct row per second |
| OKX | REST and stream `liquidation-orders` | docs: "doesn't represent the total number of liquidations"; REST empty beyond about 24 h |
| Bybit | stream `allLiquidation.{symbol}` | docs: "all liquidations", every 500 ms; I found no history. `S = Buy` means a **long** was liquidated |
| Deribit | trades with field `liquidation` (M, T, MT), `history.deribit.com` | trade tape, history works for 2025-10. A 2023 notice says the field appears one hour late [snippet] |
| Bitfinex | REST `liquidations/hist` | history works for 2025-10 (small venue) |
| Kraken Futures | `api/charts/v1/analytics/{sym}/liquidation-volume` | hourly history works for 2024-01 and 2025-10, empty for 2022-01; one total, no side |
| Gate, HTX | REST | recent rows returned; October 2025 returned empty |
| Hyperliquid | S3 `hl-mainnet-node-data/node_fills_by_block` | full fills with addresses; **requester pays**, so it needs an AWS account: not free |

A preprint (arXiv 2607.27070) says the Binance dumps are "no longer served for any date". True for USD-M; COIN-M files
still download.

**How much a 1 s throttle hides** [pilot]: Deribit BTC-PERPETUAL, 2025-10-10 20:50 to 21:40 UTC: 6,771 liquidation
trades, 94.8 M USD. These are fills. Keeping one per second drops 91 % of them. It keeps 39 % of the notional if the
largest is kept, 18 % if the last is kept. Binance throttles *orders*: with fills of the same millisecond, side and flag
merged as an order proxy, 47 % and 25 %. One venue, 50 minutes. The gap grows with intensity [verified]: keeping the
largest order retains 76 % of the notional in seconds with 2 orders, 50 % with 6 to 10 and 26 % with more than 10. So
throttled totals understate the days that matter most (study S2 measures this over more days).

**Decode the side.** Deribit `direction` is the taker's. If `T`, the liquidated party is the taker; if `M`, the maker.
Reading `direction` alone gives 41 M long / 54 M short; decoding gives **73 M long / 24 M short** (`MT` counts on both
sides).

**Open interest units.** Bybit counted both sides until June 2026: the old field still returns twice
`singleOpenInterest` (70,590 vs 35,295 BTC today). The historical endpoint also returns both fields for October 2025.
Convert at the connector. Giagkiozis-Said (Ledger 2024, [opened]) compared traded volume with the variation of OI in
2023: reported OI was irreconcilable on Bybit in both periods, and on OKX and Binance in the second. Treat OI as an
indicator with error.

**October 2025.** Known with a source: about 19 billion USD liquidated market-wide (press figure repeated in arXiv
2607.27070 and Lim 2026; I did not find how it was built, and if it sums throttled feeds it is too low). Hyperliquid,
from full fills, 21:15 to 21:27 UTC: 5.51 billion of liquidations plus 2.10 billion of ADL, 98,620 events in all, of
which 34,983 are ADL (public repository, README). Chitra (arXiv 2512.01112 v3) estimates ADL overshoot at 45.0 to 51.7
M USD; an earlier version used another definition and reported a far larger figure. His text gives 10:21 UTC as the
start, which contradicts every other source and my probes (peak in the 21:00 UTC hour).

[pilot] Binance BTCUSDT OI fell 2.4 % from 20:50 to the price low at 21:20, 17 % by 21:45 and 21 % by the day's minimum.
Most of the reported fall came **after** the low. Late reporting and real late deleveraging cannot be separated with
this data. OI is therefore a poor intraday trigger. After the event, Hyperliquid spreads recovered within weeks while
depth in four of five contracts ended at 66 to 79 % of its earlier level (Lim 2026, [opened]): measure depth, not only
spread.

**ADL ranking** (for risk notes, not a model): Binance `PnL% x effective leverage` for winners, with `PnL% = unrealised
profit / abs(notional)` and `effective leverage = abs(notional) / (balance + unrealised profit)`; Hyperliquid `(mark /
entry) x (notional / account value)`. Public risk levels exist: Binance `symbolAdlRisk`, Bybit `adlAlert`. A
delta-neutral book can lose its short perp leg to ADL while the spot leg stays: the backtest needs a scenario "short leg
closed at mark".

**Crowding evidence**
| Claim | Evidence | Reading |
|---|---|---|
| High carry predicts crashes | BIS WP 1087 [opened, verified]: BTC and ETH, March 2019 to January 2022; higher carry predicts lower prices, more negative skew and more **short** liquidations (+10 % carry: +44 % of OI over a month) but **not** long ones | full-sample regressions, no out-of-sample test. It does not support "crowded longs get liquidated" |
| Liquidation share of OI is large | BitMEX 2020-21: 3.51 % (long), 1.89 % (short) of OI per day, arXiv 2102.04591 [opened] | descriptive, one venue |
| Early warning before cascades | 7 events, arXiv 2607.27070 [opened]: no variable works in all; taker-ratio variance falls before all six events with data (Fisher p about 5e-6 vs 300 placebos) | the author: not a per-event alarm; one venue, not reviewed |
| "Liquidations over 5 % of OI are self-reinforcing" | vendor blog [snippet] | no test: ignore |

Candidate features, all lagged one bar: `OI / 30-day median volume`; `z(funding)`; `d ln OI x sign(return)`; long/short
account ratio; taker-ratio variance. The dollar OI rises with price by construction: use contracts, not USD.

### 2.4 Data quality

**Wash-trading tests** (Cong, Li, Tang, Yang, Management Science 2023, [opened, working paper]); base unit u = 1e-4 BTC:
1. Benford: `chi2 = n sum_d (f_d - log10(1 + 1/d))^2 / log10(1 + 1/d)`, 8 degrees of freedom.
2. Clustering: for each multiple of 100 u (window +-50 u) or 500 u (+-100 u), frequency at the round size minus the
   highest frequency of any other size in the window; Student t on the differences.
3. Tail: Hill on the largest 10 % of sizes; "authentic" if the exponent is in (1, 2).
4. Volume estimate: regress ln(unrounded volume) on ln(round volume) by venue-week on **regulated** venues; the excess
   unrounded volume elsewhere is called wash. Result: over 70 % on 26 unregulated venues, July to November 2019.

| Trades [pilot] | n | Benford chi2 | first digit 1 (0.301) | clustering t (100 u) | Hill, CCDF / density exponent |
|---|---|---|---|---|---|
| Coinbase BTC-USD | 60,000 | 48,024 | 0.16 | -6.5 | 0.65 / 1.65 |
| Kraken XBT/USD | 40,000 | 18,859 | 0.25 | -7.3 | 0.68 / 1.68 |
| Binance BTCUSDT spot | 5,309,674 | 7,133,481 | 0.83 | -3.2 | 0.42 / 1.42 |

- The clean controls fail tests 1 and 2 today: the cause is my conjecture (minimum-size orders, one order matched
  against many). These numbers are **not** evidence of wash trading at any of the three venues. Samples: about 2 hours
  at Coinbase, 40,000 trades from 22 December at Kraken, one day at Binance; 2026 prices with the 2019 unit.
- **First-digit trap** [verified]: `int(q / 10**floor(log10(q)))` is wrong in floating point (0.0003 / 1e-4 gives
  2.999..., digit 2). It moved about 1,500 of 60,000 Coinbase trades and put chi2 at 54,417. Take the digit from the
  decimal string the venue sends. The table shows the corrected values.
- With n this large chi2 always rejects. Report effect size (mean absolute deviation) instead of the p-value.
- Hill trap: the density exponent is the CCDF exponent plus one, so the same data pass or fail (1, 2) by convention.
- Ground truth 1: Aloosh-Li (Mt. Gox internal data, [opened]): Benford separates (chi2 69.7 vs 7.9); naive clustering
  does not until the round unit scales with trade size; the tail test points the **wrong way** (genuine trades lie
  outside (1, 2)).
- Ground truth 2: Falk-Tsoukalas-Zhang (NFTs, [opened]): the roundness regression errs by -45 %, -19 % and +26 % by
  venue; Benford fails on legitimate trades too.

**Outages, bad prints, symbols: verified facts to encode**
| Fact | Evidence today |
|---|---|
| A venue can trade while cut off | Mercado Bitcoin, above: valid candles, up to 13 % away. No price filter should delete them; a `transfers_open` table should mark them |
| An outage has two signatures | Binance spot BTCUSDT 2023-03-24: 72 zero-volume minutes (11:28 to 12:39), then 80 **missing** minutes (12:40 to 13:59); first bar at 14:00 |
| Extreme prints can be real trades | 2025-10-10 21:20 UTC, spot: ATOMUSDT low 0.001 (previous close 1.864), IOTXUSDT low 0.000001. Binance cites old resting orders [reposted statement] |
| Timestamp unit differs by product | spot files in microseconds (2025-10 and 2026-12), milliseconds in 2023-03; USD-M still milliseconds |
| Rows may be unsorted | `BTCUSDT-metrics-2025-10-10.zip`: 288 rows, not in time order |
| Delisted history survives in dumps, not in the API | USD-M: 1,119 symbol folders, 281 not trading, 137 absent from `exchangeInfo`. Spot: 3,789 folders, 2,400 not trading |
| Names are reused or changed | suffix `SETTLED` on 18 folders (`AERGOUSDTSETTLEDSETTLED`); LUNA to LUNA2, MATIC to POL; `1000` prefixes on 20 |
| Perps are no longer only crypto | 274 of 983 USD-M symbols are `TRADIFI_PERPETUAL`: a crypto cross-section must filter by `contractType` |

Survivorship: Ammann, Burdorf, Liebi, Stoeckl (2022, [abstract]) estimate an annual bias of 0.93 % (value-weighted) and
62.19 % (equal-weighted) for 3,904 coins, 2014-2021. The reference `universe.py` already has spells and masks: reuse the
design.

**Outlier rule.** Flag, never delete. `flag = |ln p - ln m| > max(k x MAD, floor)`, with `m` the median of other venues
at the same minute and MAD trailing. A single-venue filter would erase the true crash of 2025-10-10. Signals use the
cross-venue median. P&L uses the traded venue; fills at a flagged price are refused by default, because a backtest
buying ATOM at 0.001 is fiction.

## 3. Recommendation

**v1** (all free; every REST and file source answered a real request today; the websocket streams were read in the docs
only, not connected)

| Item | Method | Data |
|---|---|---|
| `quality`: gap and outage table, unit and order normaliser, cross-venue outlier flags, duplicate removal | section 2.4 | public klines, dumps |
| `universe` extension: spells from dump folders + `exchangeInfo`, rename map, class filter | listing diff | `data.binance.vision` listing, `exchangeInfo` |
| `price_discovery`: VECM (OLS, BIC), CS, IS bounds, PDS, PILS, IPES, block-bootstrap interval, sweeps over interval and clock shift | section 2.1 | Binance `aggTrades` |
| `hayashi_yoshida` in clock time | port of `leadlag.py`, chunked | same |
| `premia`: coin, stable and peg legs, `fx_age`, `transfers_open` flag, arbitrage index | section 2.2 | Binance, Upbit, Mercado Bitcoin, Yahoo or BCB FX, Coinbase or Kraken USDT/USD |
| `leverage`: OI in contracts, single-counted; positioning ratios | unit table per venue | Binance `metrics` dumps from 2020-09, Bybit OI history |
| `liquidations`: one schema with `side_liquidated`, `completeness`, `throttle_ms`; Deribit and Kraken history | section 2.3 | Deribit, Kraken, Bitfinex; live streams |

**Later:** ETF and CME price discovery (needs paid tick data); Hyperliquid fills and
ADL replay (AWS requester pays); a recorder for live liquidation streams (history starts the day it runs, so an early
start has value); descriptive trade-size report against a control venue; crowding features, only if study 4 passes.

**Leave out:** a wash-trading percentage or venue blacklist from trade sizes; the ILS from the IS midpoint; liquidation
heatmaps (inferred leverage, not observable); an ADL simulator for centralised venues (no account data); cross-venue
liquidation totals; latency arbitrage; CoinGlass-type aggregates as truth.

## 4. Tests with a known answer

1. `O` diagonal: IS is the same in both orders and equals PDS (tolerance 1e-12).
2. `IS = CS` gives `ILS = 0.5`. Swapping the two markets maps every share s to 1 - s.
3. Simulated follower one step behind, tiny noise: IS and PILS of the leader above 0.99.
4. Same speed, noise sd 0.2 vs 1.0: PILS = 0.50 +- 0.01 while CS is about 0.96 (T = 200,000).
5. Hayashi-Yoshida: Poisson-sampled copies of one Brownian path shifted by 50 ms return best lag 50 ms; sign flips when
   swapped.
6. Premium identity `total = coin + stable + peg` to 1e-12; NaN when `fx_age` exceeds the limit. USDT/USD = 0.99 with
   all other legs at par gives `peg` = +100.5 bp.
7. Deribit side: (`T`, sell) long; (`M`, buy) long; (`T`, buy) short; (`M`, sell) short; `MT` counts both.
8. Bybit fixture: `openInterest = 2 x singleOpenInterest`; the connector returns the single count.
9. Outage fixture 2023-03-24: 72 zero-volume and 80 missing minutes, one event 11:28 to 14:00.
10. ATOMUSDT 2025-10-10 21:20: low flagged, close (1.997) not flagged, row kept.
11. COIN-M liquidations 2024-08-05: 1,904 rows become 952 after duplicate removal, at most one per second.
12. Hill on Pareto(alpha = 1.5): CCDF exponent 1.5, density exponent 2.5; the function name states which.
13. Benford sampler: effect size falls towards 0 while chi2 stays at about 8 on average.
14. Partial adjustment, first responses 1.6 and 1.0: `d` = 1.6 and 1.0 within 0.05, PILS_1 > 0.5 and IPES_1 < 0.5.
15. First digit of 0.0003 is 3 (and of every `k x 10^-m`, k = 1 to 9).

## 5. Proposed studies

| # | Question | Data (free) | Method | Refuted if | Figure |
|---|---|---|---|---|---|
| S1 | At which time scale can perp and spot leadership be told apart, and is it stable? | Binance `aggTrades`, 60+ days, BTC, ETH, SOL | PILS and IS bounds at 0.1 to 60 s; day-block bootstrap; HY lag; split by volatility and US hours; repeat with perp stamps shifted by 10, 20 and 50 ms | the PILS interval includes 0.5 at 0.1 s, the ranking flips between halves, or a 20 ms clock shift removes it | share against sampling interval (log axis), IS band behind the PILS line |
| S2 | How much of a cascade do public liquidation feeds hide? | Deribit tape (depth tested only for 2025-10); Binance COIN-M files; own stream recording | throttle the full tape to one per second (largest, last); compare with OI falls | captured share does not fall with intensity | captured share of notional against liquidations per second |
| S3 | Is the BRL and KRW premium a bitcoin premium or a dollar premium, and does it revert after costs? | Binance, Upbit, Mercado Bitcoin, FX | four-term identity; event study of transfer suspensions (2026-10-29, 2026-11-02); half-life on fresh-FX hours; walk-forward rule, cost grid, no local shorting | on local venues with transfers open, the coin leg exceeds 20 % of variance; or the gap does not widen when transfers stop; or net result not above zero at realistic costs | legs over time with suspension windows shaded; break-even cost curve beside it |
| S4 | Do OI, funding and positioning add anything to volatility when forecasting the left tail? | Binance `metrics` 2020-09 onwards, funding, klines | quantile regression of the next 24 h return at 1 % and 5 %; HAR-type volatility baseline; purged walk-forward; placebo onsets; deflated for trials | pinball loss not lower than the baseline out of sample | loss difference per year with intervals; reliability plot |
| S5 | Do the 2019 wash-trading tests still separate clean from suspect venues? | public trades: Coinbase, Kraken, Binance (tested); Bitstamp and others (not tested) | same tests, size-scaled round units, equal n, a year of days | controls pass and suspects fail consistently | effect size per venue, controls highlighted |
| S6 | How much do dead symbols and bad prints change a simple momentum backtest? | Binance dumps including delisted | four runs: survivors or all, raw or flagged prices | differences within the bootstrap interval | four equity curves and a difference bar |

Priority: S3 and S2 (new, cheap, clear figure), then S1, S5, S6. S4 is the most useful for trading and the most likely
to be null. A null must be published in the notebook. With about seven large cascades, S4 has little power for "crash"
labels: use quantiles.

## 6. Sources

| Source | Supports |
|---|---|
| Shen, Zivot (2024), <https://econ.washington.edu/sites/econ/files/documents/research/A_Response_to_Shrestha_and_Lee_2023.pdf> [opened] | IS, CS, IL, ILS definitions and limits |
| Dissertation, Univ. of Washington, <https://digital.lib.washington.edu/researchworks/bitstreams/64b7a0b4-7697-494a-ab1c-6496b39f86c7/download> [opened, method chapter] | MIS, PDS, PILS, pricing-error formulas |
| Shen, Huang, Zuo, Zivot (2026), <https://econ.washington.edu/sites/econ/files/documents/research/Misguided_Price_Discovery.pdf> [opened; eq. 23 to 25 verified] | overshooting mistaken for leadership; IPES |
| Shen, Zhang, Zivot (2025), <https://ideas.repec.org/a/eee/empfin/v83y2025ics092753982500060x.html> [abstract] | PILS published version |
| Putnins (2013), <https://ideas.repec.org/a/eee/empfin/v23y2013icp68-83.html> [snippet; PDF link dead] | origin of ILS |
| Mohamad (2025), <https://ideas.repec.org/a/kap/compec/v66y2025i1d10.1007_s10614-025-10998-x.html> [abstract] | ETF leadership claim |
| Frino et al. (2025), <https://ideas.repec.org/a/wly/jfutmk/v45y2025i4p269-288.html> [abstract] | CME leads at 1 s |
| Plazuelo et al. (2025), <https://arxiv.org/abs/2506.08718> [opened] | CME vs Binance spot, five days |
| Alexander, Heck (2020), <https://papers.ssrn.com/author=3583843> [snippet; page returned 403] | offshore perps lead |
| Seo et al. (2026), <https://arxiv.org/abs/2608.09188>; Wang, Liu (2026), <https://arxiv.org/abs/2611.41257> [opened, abstracts] | equity perps, closed-market limits |
| Makarov, Schoar (2020), <https://eprints.lse.ac.uk/100409> [opened] | arbitrage index, premia, common flow |
| Mercado Bitcoin incident: <https://decrypt.co/385319/brazil-mercado-bitcoin-reopens-crypto-withdrawals-six-weeks-after-hack?amp=1>, <https://investidor10.com.br/noticias/mercado-bitcoin-retoma-saques-de-criptomoedas-apos-seis-semanas-do-ataque-hacker-124579/> [opened] | dates of suspension and reopening |
| Binance theft: <https://aljazeera.com/news/2026/10/30/binance-says-6-3bn-stolen-in-biggest-crypto-heist-in-history-what-we-know>, <https://techcrunch.com/2026/11/01/binance-resumes-withdrawals-following-6-3-billion-breach/> [opened] | date, amount, paused transfers, phased restart on 1 November |
| Amberdata blog, <https://blog.amberdata.io/leverage-liquidations-the-31b-deleveraging> [snippet] | the 5 % of OI rule of thumb |
| BCB Resolution 521/2025, <https://cryptoslate.com/crypto-laws/brazil-central-bank-resolution-521-2025-virtual-assets-fx/> [snippet; 403] | stablecoins in the FX framework |
| Niu (2025), <https://arxiv.org/abs/2410.22443> [abstract] | shadow exchange rates |
| Binance all-market liquidation stream, <https://developers.binance.com/docs/derivatives/usds-margined-futures/websocket-market-streams/All-Market-Liquidation-Order-Streams> [opened] | one per symbol per 1000 ms |
| Tardis, <https://docs.tardis.dev/historical-data-details/binance-futures> [opened] | change of 2021-04-27 |
| Bybit, <https://bybit-exchange.github.io/docs/v5/websocket/public/all-liquidation>, <https://bybit-exchange.github.io/docs/changelog/v5> [opened] | full stream; `singleOpenInterest` on 2026-06-11 |
| Bybit release, <https://www.prnewswire.com/apac/news-releases/bybit-announces-transition-to-single-counted-open-interest-reporting-to-enhance-market-transparency-302784485.html> [opened] | bilateral to single counting |
| OKX API, <https://www.okx.com/docs-v5/en/> [opened] | feed is not the total |
| Deribit, <https://docs.deribit.com/api-reference/market-data/public-get_last_trades_by_instrument_and_time> [opened]; notice of 2023-10-03, <https://support.deribit.com/hc/en-us/articles/25944778989341-3-October-2023> [snippet; 403] | `liquidation` field; one-hour delay |
| Hyperliquid, <https://hyperliquid.gitbook.io/hyperliquid-docs/historical-data>, <https://hyperliquid.gitbook.io/hyperliquid-docs/trading/auto-deleveraging> [opened] | requester pays; ADL ranking |
| Binance ADL, <https://www.binance.com/en/support/faq/detail/360033525471> [opened] | ADL ranking |
| Chitra, <https://arxiv.org/abs/2512.01112> [opened, parts] | ADL theory and October estimates |
| <https://github.com/ConejoCapital/HyperMultiAssetedADL> [opened, README; no licence stated; not re-run] | Hyperliquid totals, window |
| Lim (2026), <https://journals.lincoln.ac.nz/index.php/JFDA/article/download/1395/965/3881> [opened] | spread and depth recovery |
| Garcia Seuma (2026), <https://arxiv.org/abs/2607.27070> [opened] | early-warning test over seven events |
| Giagkiozis, Said (2024), <https://arxiv.org/abs/2310.14973> [opened] | misreported open interest |
| Cheng et al. (2021), <https://arxiv.org/abs/2102.04591> [opened, parts] | liquidation share of OI |
| BIS WP 1087, <https://www.bis.org/publications/working-paper-1087-crypto-carry.pdf> [opened, parts; the old `publ/work1087.pdf` address serves the HTML page] | carry, crashes, liquidations |
| Cong et al., <https://arxiv.org/abs/2108.10984> [opened] | wash-trading tests |
| Aloosh, Li, <https://doras.dcu.ie/32898/1/Direct%20evidence%20of%20bitcoin%20wash%20trading.pdf> [opened] | tests against Mt. Gox truth |
| Falk, Tsoukalas, Zhang (2025), <https://arxiv.org/abs/2311.18717> [opened, parts] | tests against NFT truth |
| Ammann et al. (2022), <https://alexandria.unisg.ch/handle/20.500.14171/108037> [abstract] | survivorship bias |
| Binance statement, repost, <https://www.itiger.com/news/1191389591> [opened; original not found] | zero prices, timeline |

Free endpoints that answered today: Binance `openInterestHist`, `topLongShortPositionRatio`, `takerlongshortRatio`,
`insuranceBalance`, `symbolAdlRisk`; Bybit `open-interest`, `account-ratio`, `adlAlert`, `insurance`; Upbit and Bithumb
candles; Mercado Bitcoin v4 candles; BCB PTAX and SGS 1; Frankfurter; Coinbase and Kraken USDT/USD. Binance
`openInterestHist` rejected October 2025, so OI history comes from the `metrics` dumps. BitMEX API and S3 answered 403
from this machine. Pilot scripts and data (temporary):
`C:/Users/process/AppData/Local/Temp/claude/s/923027978054/scratchpad/d234`.

## 7. Open points

1. Binance USD-M throttle: "largest" or "latest"? The all-market page says "largest", Tardis says "latest"; the symbol
   page ("latest" in a search snippet) could not be re-read. Record the stream and compare it with trades.
2. Closed: the IPES formula is now in section 2.1. Open instead: the clock skew between Binance spot and futures
   engines.
3. PILS for more than two venues: no source checked. IPES is defined for n markets, so it is the way beyond pairs.
4. Closed: BIS WP 1087 was read; its results are full-sample regressions on 2019 to 2022 (section 2.3).
5. Is the Brazilian IOF on stablecoins in force? It decides the cost line in S3. The author may know from practice.
6. Should a small recorder of liquidation streams start now? It is the only free way to a Binance, Bybit and OKX
   history.
7. Bybit OI: confirm that the old field stays double-counted; the release and the changelog do not say when it ends.
8. When did each venue really reopen transfers per asset? A dated `transfers_open` table must be built by hand from
   venue notices: I found no free machine-readable history. Binance restarted withdrawals in phases on 1 November
   2026; the time per asset and network was not verified, and reports differ on whether some deposits stayed open
   during the pause.
9. Other agents should know: Binance is the default free source and hub of this SDK, and it had a 6.3 bn USD theft and
   paused transfers eight weeks ago. Counterparty and single-source risk deserve a line in the architecture.
10. Redistribution terms of Upbit, Yahoo and exchange data were not reviewed: notebooks should ship results, not raw
    data.

## Verification (2026-12-24)

Adversarial check. New code for shares, IPES, lead-lag, throttle, premia, digits and fixtures; pilot scripts rerun as a
cross-check; APIs asked again; papers re-read. Scripts (temporary):
`C:/Users/process/AppData/Local/Temp/claude/s/923027978054/scratchpad/verify_vol_pd/` (`v3.py` to `v7.py`). The local
trade files were reused, not downloaded again.

**Held**
- CS, PDS, PILS and `b_i`: match the rendered dissertation (eq. 2.22, 2.24, 2.31, Table 2.1) and eq. 13 of the 2026
  paper; the four simulated cases and the interval table reproduce.
- Premia table, identity and variance shares: own code gives the same numbers within 0.1 bp; gap series and the three
  Mercado Bitcoin and Binance dates reproduce. The theft, the pause and the Mercado Bitcoin suspension (2 November to 17
  December) are each reported by at least two outlets.
- Fixtures: 72 zero-volume and 80 missing minutes; 1,904 rows to 952; ATOM 0.001 and close 1.997; 288 unsorted metric
  rows; OI -2.4 % at 21:20, -17 % at 21:45, -21 % at the minimum; symbol counts (1,119 / 281 / 137, 274 of 983, 3,789
  / 2,400).
- Deribit: 6,771 fills, 91 % dropped, 39 % / 47 % kept; the "last per second" share is 18 to 19 % depending on tie
  order.
- Live requests: `allForceOrders` 404; no USD-M `liquidationSnapshot` folder; COIN-M folder from 2023-06-25 to
  2024-10-14; daily `bookTicker` ends 2024-03-30 (the monthly folder lists one more file, 2024-04); metrics start
  2020-09-01; Bybit old field = 2 x single, also for October 2025; Bitfinex and Deribit history answer for 2025-10-10,
  Gate and OKX return empty lists for past dates; Kraken USDT/USD daily high 1.028.
- Papers: Makarov-Schoar (1.5, 1.03, 80 %, 54 %), Cong (unit, windows, 26 venues, over 70 %), Aloosh-Li (69.7 / 7.9),
  Falk (-45, -19, +26), Plazuelo (0.52 to 0.56, 0.16, 55 to 150 ms), Lim (66 to 79 %), Chitra (v3 figures; v1 abstract
  says about 630 M USD), Ammann, Mohamad (5-minute data), Frino.
- Binance against Coinbase in dollars, peg-adjusted: 6-hour means go from about 1 to 11 bp, as stated. Benford
  sampler: mean chi2 8.1 over 300 runs, 95 % point 16.

**Changed**

| Claim | Now |
|---|---|
| Accuracy measure is a squared distance; formula unknown; "later" | absolute distance, exponential share; formula and test added; moved to v1 after a run on market data |
| Perp leads by 10 ms "on all three days" | one chosen hour; reverses in 1 of 12 hours; depends on the clocks |
| "Rest the claim on the lead-lag ratio" | wrong: the ratio also moves with clock skew |
| Crowding: BIS full text unread | read; carry predicts *short* liquidations, not long; no out-of-sample test |
| Benford chi2 of three venues | floating-point digit error corrected; the conclusion does not change |
| 34,983 events for liquidations and ADL | ADL only; 98,620 in all |
| Throttle gap "should" grow with intensity | measured on the same tape: 76 % kept falls to 26 % |
| Binance reopening unverified | phased, from 1 November; coincides with the gap closing |

**Not checked**: websocket streams (not connected); the Binance symbol-stream page (did not render); Alexander-Heck, the
Deribit notice and the BCB page (403); Hyperliquid totals beyond the README; clustering t statistics (rerun of the pilot
code only in part); how the 19 bn USD press figure was built; HTX and Kraken Futures history requests (not repeated).

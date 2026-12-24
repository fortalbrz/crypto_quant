# Perpetuals, funding, basis, volatility and options

Research date 2026-12-24. Covers rows A3, A4 and the options part of C3 and C6. Evidence tags used below:

- **[doc]** page or paper opened; **[probe]** measured by us today from public endpoints (scripts not kept in the repo);
- **[snippet]** only a search summary was seen, the page itself refused the request or was not opened;
- **[derived]** our algebra, checked numerically;
- **[V]** changed or added by the adversarial check of 2026-12-24 (section 17).

## 1. Verdict

1. The mechanics (funding, P&L, margin, coin options) are exact, public and testable. This is the solid part of v1.
2. Level carry has compressed. BTC funding on Binance averaged 11.9 % (2024), 5.1 % (2025), 3.4 % (2026) a year gross.
   On capital, after a 30 bp round trip and 25 % perp margin, 2026 is about 2.5 % [probe]. Not an alpha by default.
3. Cross-exchange funding: Hyperliquid minus Binance fell from +12.2 % (2024) to +2.3 % (2026) a year. A naive
   Binance-Bybit rule loses money at 5 bp a leg [probe].
4. The next funding rate is forecastable (out-of-sample R2 about 0.16 against no-change). We did not test whether that
   pays after costs.
5. The variance premium is real over the full history for BTC and not significant for ETH. It has decayed: BTC implied
   minus realised was **negative on average in 2026** (-3.2 vol points) [probe]. "Sell vol" must not be a default.
6. Black-76 on the per-expiry forward reproduces Deribit marks. Convert to coin with the **forward**, not the index.
7. Dealer gamma from open interest needs a sign assumption that public data do not support. The best public study that
   signs trades by taker finds the hedge flow visible and the trading value nil. Diagnostic only.
8. `commodities_quant` option code ports, with one serious change: time to expiry must be in seconds, not whole days.
9. **[V]** The perpetual's fair value must include the venue's clamp. The no-clamp closed form is the wrong benchmark on
   Binance-type contracts: at a 4 % USD rate the fair premium is about -4.6 bp, not -0.6 bp (4.2).

## 2. Funding: exact rules per venue

Common notation: `I` index (oracle) price, `P_i` premium sample, `r` interest per 8 h (0.0001), `N` interval in hours.

```
P_i    = (max(0, impact_bid - I) - max(0, I - impact_ask)) / I
Pbar   = sum(i * P_i) / sum(i)            # linear weights, later samples weigh more
F8     = Pbar + clamp(r - Pbar, -0.0005, +0.0005)
F_N    = clamp(F8 / (8 / N), floor, cap)
```

This holds for Binance, Bybit, OKX and Hyperliquid (with a simple mean). It does **not** hold for Deribit (2.2), nor for
dYdX, which has no inner clamp: `F_1h = Pbar / 8 + r_1h`, with a cap per one-minute sample and per hour [V, doc].

| Venue | Averaging | Interval | Interest | Cap | Payment base |
|---|---|---|---|---|---|
| Binance USD-M | linear, 5 s samples; equal if N = 1 | 8, 4, 1 h | 0.01 %/8 h; 0 for some | see 2.1 | mark |
| Bybit | linear weights, 1 min samples (480 per 8 h) | 8, 4, 1 h | 0.01 %/8 h; 0 for some | see 2.1 | position value |
| OKX | linear weights, 1 min samples | 8, 4, 2, 1 h | 0.01 %/8 h | per contract | mark [V] |
| Deribit | none, from mark | continuous | none | 0.5 % BTC, 1 % ETH per 8 h | coin size |
| Hyperliquid | mean of 5 s samples in the hour | 1 h, pays F8 / 8 | 0.01 %/8 h | 0.5 % per hour | size x **oracle** |
| dYdX v4 | mean of 60 one-minute medians | 1 h | 0 (cross markets) | 600 % x (IMF - MMF) per 8 h | oracle |

Sources: Binance FAQ and 2025-09-18 notice, Bybit (updated 2026-11-24), OKX (updated 2026-10-28), Deribit Insights,
Hyperliquid and dYdX docs, all [doc]. The dYdX payment base and the Deribit "none" for interest are our reading of those
pages.

### 2.1 Details that change results

- **Interval division dates from 2025-09-18 08:01 UTC on Binance** [doc]. Before it the formula had no `/(8/N)`. A
  reconstruction of 4 h symbols from premium data must switch formula on that date. Paid rates need no such correction.
- **Bybit's page prints `x (8/N)`; the rule in force is a division** [probe, V]. The page did not load for the second
  reader, so its wording rests on the first reading. The rule was tested on 42 settled rates of 14 contracts with 1 h
  and 4 h intervals and large premiums, rebuilt from 1-minute premium-index candles: dividing gives a median error of
  0.04 bp and a ratio of 1.00; multiplying is off by a factor of 4 or more, and scaling only the interest leg by 2 or
  more. The earlier argument (4 h contracts sit at 0.00005) cannot separate a division from scaled interest. Also
  corrected: of 507 live 8 h contracts the mode is **0** (276), then 0.0001 (130); of 394 4 h contracts 328 are at
  0.00005.
- Binance cap: `clamp(F, -0.75 x MMR, +0.75 x MMR)` for some contracts, a fixed 2 % for others [doc]; 2 % is the common
  case, 749 of 854 listed contracts [V, probe]. Live BTCUSDT and ETHUSDT: 0.3 % [probe]. Bybit: `min(0.75 x (IMR -
  MMR), MMR)`, coefficient adjustable from 0.5 to 1 [doc]; live BTC
  0.333 %. OKX live BTC 0.375 % [probe]. Caps are metadata with a date, never constants.
- **Intervals change without notice.** Bybit moves to hourly settlement when a cap or floor is hit; OKX steps 8 -> 4 ->
  2 -> 1 h and reverts after 12 h within 0.20 % [doc]. Store `interval_hours` with every funding row, or take it from
  the timestamps. Annualise by summing what was paid over elapsed time, never by `rate x 3 x 365`.
- **Hyperliquid cap is 0.5 % per hour** in the official page today. The 4 % per hour figure found on third-party pages
  contradicts it. HIP-3 markets use another premium: `0.5 x (impact_bid + impact_ask) / oracle - 1` [doc].
- dYdX docs show 5 % / 3 % margin for large caps; the live BTC-USD market has 2 % / 1.2 % [probe], hence a cap of 4.8 %
  per 8 h.

### 2.2 Deribit

```
premium = (mark - index) / index
F8      = max(0.00025, premium) + min(-0.00025, premium)       # zero inside +/- 2.5 bp
payment = F8 * position_in_coin * elapsed_seconds / 28800
```

- The dampener was disputed (one page's example uses 0.05 %). Across 162 live perpetuals, `|premium| - |funding|` had a
  median of 2.50 bp over the 76 with non-zero funding [probe]. 2.5 bp is right. The support pages answered 403, so
  exceptions such as PAXG (0.1 %) are [snippet] only.
- **Unit trap:** `get_funding_rate_history` returns one row per hour with `interest_1h` and `interest_8h`. Sum
  `interest_1h`. Summing `interest_8h` over hourly rows gives 82.2 % for BTC in 2024 instead of 10.3 % [probe].

### 2.3 Look-ahead traps in funding

- The rate paid at `t` was formed over `(t - N, t]`. It is known at `t`, and belongs to whoever held the position at
  `t`.
- With linear weights, the share of the final average already fixed at fraction `u` of the interval is `u^2` [derived]:
  25 % at half time, 81 % at 90 %. A "predicted funding" feature needs its observation time.
- Binance `premiumIndex.lastFundingRate` moves during the interval. Treat a live snapshot and a settled rate as two
  series.
- Binance warns of a 15 s deviation at settlement [doc]: do not backtest entries a few seconds before the stamp.

## 3. Contract P&L, margin, liquidation

`s` = +1 long, -1 short; `E` entry; `X` exit or mark; `m` maintenance rate.

```
linear : pnl_usd  = s * q * (X - E)                 q in coin
inverse: pnl_coin = s * n * (1/E - 1/X)             n in USD;  pnl_usd = pnl_coin * X  (at the time of conversion)
inverse average entry = sum(n_i) / sum(n_i / E_i)   # harmonic, not arithmetic
funding (F > 0: long pays short): linear -s*F*q*X ;  inverse -s*F*n/X in coin
```

Bybit's page confirms the inverse formula [doc], but its text says 0.0001 BTC where its own arithmetic gives 0.0004: use
the short example (1,000 USD, 70,000 -> 65,000, +0.0011 BTC) as the published value.

Isolated liquidation, collateral `M`, tier deduction `a` (the "maintenance amount"), fees ignored [derived]:

```
linear : P_liq = (M + a - s*q*E) / (q * (m - s))
inverse: P_liq = n * (s + m) / (M + s*n/E)          short with M >= n/E: no liquidation price exists
```

- Binance: maintenance margin = `notional x rate - amount`. The fetched page's example (ETH, LP 1,153.26) matches the
  linear form after adding the other positions' margin and P&L; the formula itself is an image on that page.
- Hyperliquid: `liq = price - side * margin_available / size / (1 - l * side)`, `l = 1 / maintenance leverage`,
  maintenance = half of the initial margin at maximum leverage (1.25 % to 16.7 %) [doc]. Below 2/3 of maintenance the
  vault takes the position.
- dYdX: maintenance = `sum |size x oracle x MMF|`; IMF rises linearly with open interest between two caps [doc].
- Margin uses mark or oracle, not last trade. Tiers depend on notional, so solve at the liquidation price.
- Bankruptcy, liquidation fees and auto-deleveraging (ADL) are separate events.

**1x short inverse = synthetic dollar.** Hold `n/E` coin as margin and short `n` USD: USD equity is `n` at every price
[derived, checked at 20k, 50k, 200k]. There is no price liquidation, only slow loss from negative funding. It is the
cleanest carry leg.

## 4. Pricing theory

### 4.1 Ackerer, Hugonnier, Jermann (arXiv 2310.11771v2) [doc]

`x` spot in currency `a` (USD) per unit of `b` (coin); `r_a, r_b` period rates; `kappa` premium intensity; `iota`
interest factor.

```
long cash flow : (f' - f) - kappa * (f - x) - iota * x
linear  f / x  = (kappa - iota) * (1 + r_b) / (r_b - r_a + kappa * (1 + r_b))
inverse f / x  = (r_a - r_b + kappa * (1 + r_a)) / ((kappa - iota) * (1 + r_a))
f = x exactly  : iota = (r_a - r_b) / (1 + r_b)          (inverse: (r_b - r_a) / (1 + r_a))
```

Valid for `iota < kappa` and `(1 + r_a) / ((1 + kappa)(1 + r_b)) < 1`; the inverse condition swaps `a` and `b`. The
paper's prose after eq. 24 has a sign slip ("below when delta > 0"): the formula puts the perp **above** spot when `r_a
> r_b`. Limits: constant parameters, no clamp, no costs, no margin. **Because of the missing clamp it is not the default
fair value for any venue with a dampener** [V]; use 4.2 there and keep this form for clamp-free contracts and for tests.

### 4.2 He, Manela, Ross, von Wachter (arXiv 2212.06888, v6 of 2024-08-21 and v7 of 2026-09-17) [doc, V]

**The current version is v7 and it changes the benchmark.** The first draft of this section used v6, whose price ignores
the clamp. In v7 (corollary 2), with per-interval rates, `r` the USD minus coin rate, `iota` the interest leg, `g` the
clamp width and `kappa` the premium scale:

```
F / S  = kappa / (kappa + sgn(iota - r) * g - r)                        r != iota
F / S  in [kappa / (kappa + g - r), kappa / (kappa - g - r)]            r  = iota
Binance: kappa = 1, g = 0.0005, iota = 0.0001 per 8 h
premium (F - S) / F settles where funding = r:   r - g  if r < iota,   r + g  if r > iota
```

- `iota` is 10.95 % a year, so today `r < iota` and the fair premium is about `r - 5 bp`: -4.6 bp at 4 % a year. The
  no-clamp form gives -0.6 bp. One look at live data (Binance BTC -3.3 bp, OKX premium -5.5 bp) agrees with the clamp;
  that is one snapshot, not a test. The benchmark **jumps by 10 bp** when `r` crosses `iota`.
- A negative premium of a few bp is therefore normal and is not a signal. A basis or "cheap perp" feature must subtract
  this level first.
- No-trade band: that price -/+ the round-trip cost `C`; open outside, close when the deviation `rho` from the
  clamp-adjusted price returns to 0.

BTC, January 2020 to 11 March 2024, full sample, "high" fee tier (6.75 bp spot, 1.44 bp futures, **maker** rates):

| | Sharpe | Return % a year | Costs |
|---|---|---|---|
| v7, no fee, with clamp | 11.65 | 52.6 | none |
| v7, no fee, without clamp | 6.06 | 27.5 | none |
| v7, high tier | 3.35 | 13.0 | fees |
| v7, high tier | 3.27 | 12.6 | fees and effective spread |
| v6, high tier, no clamp | 1.80 | 6.4 | fees |

v6 by year (superseded; v7 prints no high-tier table by year): 8.29 % (2020), 14.81 (2021), 0.28 (2022), 1.11 (2023),
11.97 (2024 to March). v7 still shows the decay: the mean deviation falls by almost 80 % after 2022.

Read with care: hourly data, maker fees with no fill risk, no forced liquidation in the P&L (only drawdowns are shown:
2.6 % at the high tier), Sharpe scaled from active hours only. Price convergence, not funding, gives most of the return.

### 4.3 Schmeling, Schrimpf, Todorov, "Crypto carry" (BIS WP 1087)

- Version opened: March 2023 [doc]. Carry averaged about 10 % a year from April 2019 to January 2022, with extremes
  above 40 %. Interest differentials explain about 2 % of its variation. CME cash-and-carry Sharpe 0.59, before costs.
- A 10 % rise in carry predicts short-futures liquidations up by 44 % of open interest over the next month.
- A revision of October 2025 exists. Its abstract says "sometimes exceeding 40 %" [doc: RePEc]. The figure "about 7 %
  for April 2019 to July 2024" is [snippet]; we did not get that file. Do not mix numbers of the two versions.

## 5. Carry evidence by year

### 5.1 Gross funding received by a short, % a year, simple sum [probe]

| | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 to 24 Dec |
|---|---|---|---|---|---|---|---|
| Binance BTCUSDT | 17.2 | 30.6 | 4.2 | 7.9 | 11.9 | 5.1 | 3.4 |
| Binance ETHUSDT | 27.4 | 37.5 | 0.8 | 8.3 | 13.0 | 4.9 | 2.3 |
| Bybit BTCUSD (inverse) | 12.7 | 31.9 | -0.4 | 7.9 | 12.7 | 5.9 | 3.6 |
| Deribit BTC-PERPETUAL | 9.2 | 16.5 | -2.3 | 6.9 | 10.3 | 5.4 | 1.4 |
| Deribit ETH-PERPETUAL | 6.3 | 17.3 | -6.1 | 7.9 | 8.4 | 1.0 | 1.1 |
| Hyperliquid BTC | | | | 13.5 (from 12 May) | 24.1 | 10.6 | 5.7 |

The interest leg alone is 10.95 % a year, and a rate exactly at it was the mode for years. The share of BTC settlements
at exactly 1 bp fell from 42 % (2024) to 17 % (2025) and 9 % (2026). The worst 90-day average on Binance BTC was -1.6 %
a year; on Deribit ETH -21 %.

### 5.2 Return on capital

```
carry_on_capital = (sum of funding - round_trip_cost - spot_financing) / (1 + margin_fraction)
short-leg liquidation distance (up) = (margin_fraction - m) / (1 + m)
break-even days = 365 * round_trip_cost / annual_funding
```

With 25 % margin and 30 bp per round trip once a year (our assumptions, not a quoted fee): BTC on Binance 9.3 % (2024),
3.9 % (2025), 2.5 % (2026); ETH 1.6 % (2026) [probe]. At 3.4 % a year, 30 bp needs 32 days of holding. This omits basis
moves, so it is **not** a backtest. Compare with the T-bill rate of each date (from the exogenous-data provider), never
with zero.

An independent, unreviewed study (Vine, June 2026) [doc] on 30 Binance perps, 2023 to May 2026, agrees: median funding
+7.3, +13.4, +2.8, +0.6 % a year; level harvest +5.6 % a year net, negative in 2026. Its Sharpe of 8.5 is called an
artefact by the author, since a funding-only series has almost no variance and no tail. The cross-sectional factor (long
low, short high funding) had a walk-forward Sharpe of 0.39, a -35 % drawdown and a probability of overfitting of 0.81.

### 5.3 Cross-exchange

| BTC, % a year [probe] | 2024 | 2025 | 2026 |
|---|---|---|---|
| Hyperliquid - Binance, mean | 12.2 | 5.5 | 2.3 |
| same, sign rule on lagged 7-day mean, 5 bp per leg | 11.6 | 3.3 | -3.3 |
| Bybit - Binance, same rule, 5 bp per leg | -6.3 | -7.0 | -4.9 |

The rule trades four legs per reversal and has no threshold, so it is a check on naive harvesting, not the best design.
Its levels depend on details [V]: a second coding (decision every 8 h on the last 21 differences, same cost) gives
+11.3, +1.8 and -5.2 for Hyperliquid - Binance. The means and the decay are confirmed; the rule rows are indicative
only. A reviewed study of 26 venues over 8 days in November 2025 [doc] found spreads of at least 20 bp per 8 h in 17 %
of observations, but only 8 of the top 20 trades made money after costs, with an average net P&L of $22 per $10,000 a
side.

### 5.4 Risks the engine must carry

- **ADL breaks the hedge.** On 2025-10-10 over $19bn was liquidated and some hedged shorts were closed by exchanges,
  leaving naked spot (FTI, Galaxy) [doc]. A carry backtest without an ADL scenario is wrong in its tail.
- Collateral mark: USDe printed about $0.65 on Binance that day while redemption worked [doc]. Haircut and venue price
  matter.
- The two legs sit on different venues: profit on one cannot cover margin on the other until a transfer settles.
- Quote currency: USDT, USDC and USD legs carry a stablecoin basis. Keep the settlement currency on every P&L line.

## 6. Funding prediction

- Inan (York University thesis, May 2026; also reported as a 2026 journal article, not opened) [doc]: DAR models on
  BTCUSDT, out-of-sample 2024-11-10 to 2025-03-17, 384 points. Raw MSPE beat no-change only for some windows on Binance
  (39.8 against 45.9) and **never on Bybit**. The significance comes from the Clark-West adjustment. Direction accuracy
  49 % to 62.5 %; the no-change benchmark of 23 % is weak because it never predicts a change.
- Ours [probe]: expanding AR(3), first 1,000 points as burn-in, Binance, against no-change: BTC R2 +0.16 overall (yearly
  0.04 to 0.20); ETH +0.15 (-0.05 in 2022). Lag-1 autocorrelation is 0.80.
- Default model: AR(3) with expanding window, and no-change plus "1 bp" as mandatory benchmarks. Add the running premium
  average when intraday premium data exist. Report R2 and P&L separately.

## 7. Dated futures and term structure

```
basis_annual = ln(F / S) / T          T in seconds / (365 * 86400)
forward carry between expiries = ln(F2 / F1) / (T2 - T1)
```

- Live Deribit BTC on 2026-12-24, about 08:30 UTC [probe]: 1.5 % at 15 days, 3.1 % at 3 months, 3.2 % at 6 months, 3.6 %
  at 12 months. ETH similar. Upward sloping and low.
- Under one week the annualised number is noise (-7.1 % at one day, and -4.9 % a few minutes later). Require `T >= 7
  days` or use the unannualised basis.
- Use synchronous prices. A CME settlement against a midnight UTC spot creates a false basis. CME settles to the BRR at
  16:00 London, Deribit at 08:00 UTC.
- Constant maturity: interpolate `ln(F/S)` linearly in `T` between the bracketing expiries. Never extrapolate.
- CME basis in 2026 is reported near 3 % to 5 %, down from 15 % to 20 % [snippet, press]. Compute it from data before
  using it.
- Drivers: CF Benchmarks attributes the basis to momentum and sentiment [doc], in line with BIS. Carry is thus
  correlated with trend signals (row C4). Test the marginal contribution.

## 8. Options on Deribit

### 8.1 Contract facts

- European, cash settled in coin. The final price is the average of the index over the last 30 minutes
  (Alexander-Chen-Imeraj and Deribit's margin document) [doc], 07:30 to 08:00 UTC [snippet]. Contract 1 BTC or 1 ETH.
- `kind=option&currency=BTC` returned 1,038 live options on 13 expiries, all with `interest_rate = 0` [probe].
- Delta decays linearly to 0 over the 30 minutes [doc]. Near expiry the payoff is Asian: stop using plain Black-76 at
  `T < 30 min`, or replace `T` by the averaging-adjusted variance time.
- Linear USDC options exist as another product. `settlement_currency` decides the formula.

### 8.2 Pricing in USD and coin

```
USD premium  V = Black76(F, K, T, sigma, r = 0)
coin premium v = V / F                       F = forward of that expiry (underlying_price)
payoff coin    = max(S_T - K, 0) / S_T       a call is capped at 1 coin; a put is not capped
parity in coin : c - p = 1 - K / F           ->  F = K / (1 - c + p)
duality        : c = K * Put(1/F, strike 1/K, sigma)       (zero rates)
```

Replication of all live marks with `black76_price` from the sister repo and Deribit's `mark_iv` [probe]:

| | median abs. error, coin | max |
|---|---|---|
| BTC, V / forward | 2.6e-6 to 1.3e-5 | 8.0e-5 to 3.2e-4 |
| BTC, V / index | 2.0e-4 | 9.2e-2 |
| BTC, V / forward with whole-day `T` | | **9.9e-3** (nearest expiry) |

- Forward: use the future of that expiry; where none is listed Deribit publishes `SYN.<expiry>`. Independent check:
  parity at the strike with the smallest `|c - p|`.
- `r = 0` works because the forward carries the whole rate. With `V / F` as the coin price no discounting enters.

### 8.3 Greeks and hedging

- Deribit's `delta`, `gamma`, `vega` (per vol point) and `theta` (per day) equal plain USD Black-76 values on four
  options tested (delta to 1e-5) [probe]. Its `rho` does not: it is the spot rho, `K T N(d2)`, not Black-76 rho.
  Recompute rho.
- **Net delta for a coin-margined book is `delta - v`** [derived; Deribit's margin document uses the same quantity].
  Example: 48,000 call, delta 0.570, price 0.122, net 0.448. The premium itself is coin exposure. For a linear option
  the hedge is `delta`.
- Keep two books: USD accounting and coin accounting. Lucic and Sepp (2024) report that they are equivalent when each is
  measured in the other's units, and that Deribit option premia favour sellers [doc: abstract only].
- Hedging with the perpetual adds funding and basis P&L. Attribute them on separate lines.

### 8.4 DVOL (Deribit Insights methodology, formulas read from the page images) [doc]

Prices in coin. Expiry 1 is the last with at most 30 days, expiry 2 the first beyond.

```
F        = K* / (1 - C(K*) + P(K*))                      K* = argmin |C - P|, at least 2 strikes with both mids
K0       = highest strike <= F ; OTM options only ; at K0 the mean of call and put
dK_i     = (K_{i+1} - K_{i-1}) / 2 ; one-sided at the ends
var      = (2 * sum(price_i * dK_i / K_i^2 * F) - (F / K0 - 1)^2) / t
raw      = 100 * sqrt((t1*var1*(t2 - 30/365)/(t2 - t1) + t2*var2*(30/365 - t1)/(t2 - t1)) * 365 / 30)
DVOL     = EMA of 240 one-second values
```

Defaults: instruments under 1 h old ignored; depth volume 2 BTC / 15 ETH; delta cutoff 0.05; "wide" spread if
`>= max(min(0.12 * bid, 0.03), 0.0025)`; then 1 min trade VWAP, then a 60 to 90 s old mark, then the current mark.

- Our copy with top-of-book mids and no EMA: BTC 61.9 against 62.9 live; ETH 70.0 against 69.0 [probe]. Close, not
  equal. The exact index needs full depth. In v1 store the published DVOL and use our own model-free variance for other
  tenors.
- **The delta cutoff biases DVOL down.** On a flat 60 % smile the full strip returns 60.0 and the 5 %-delta strip 59.0
  (90 % gives 88.3) [derived]. Smiles make the bias larger or smaller. Do not treat DVOL squared as an exact variance
  strike.
- With jumps the log-contract strip is not exactly expected realised variance. Strike truncation and spacing are further
  errors.
- DVOL history starts on 2021-03-24 and is free by API (we used 1-day and 60 s bars). The CME CF Bitcoin Volatility
  Index does the same on CME options [doc]; whether its history is free was not verified. It would be the clean input
  for "CME IV against Deribit IV" (C3).

### 8.5 Smile: SVI and SSVI (Gatheral-Jacquier, arXiv 1204.0646) [doc]

```
w(k, theta) = theta/2 * (1 + rho*phi*k + sqrt((phi*k + rho)^2 + 1 - rho^2))
butterfly-free if  theta*phi*(1 + |rho|) < 4  and  theta*phi^2*(1 + |rho|) <= 4
calendar-free iff  theta_t non-decreasing and 0 <= d(theta*phi)/dtheta <= (1 + sqrt(1 - rho^2)) * phi / rho^2
safe choice        phi = eta / (theta^gamma * (1 + theta)^(1 - gamma)),  eta * (1 + |rho|) <= 2
# gamma in (0, 1/2]  [V]
raw SVI map        a = theta*(1 - rho^2)/2, b = theta*phi/2, m = -rho/phi, sigma = sqrt(1 - rho^2)/phi
```

- **`gamma` must be at most 1/2 [V].** The paper gives the `eta * (1 + |rho|) <= 2` rule as the fix for the case
  `gamma = 1/2`. Above it `theta * phi^2` diverges as `theta -> 0`: with `rho = -0.3` and `eta` at the bound, `min g` is
  -0.06 at `gamma = 0.6, theta = 1e-4` and -0.78 at `gamma = 0.8, theta = 0.01`, which is butterfly arbitrage at short
  expiries. `gamma = 0.3` and `0.5` stay positive. Bound the fit, and check `g` anyway.
- One public snapshot study (5 Dec 2026, not reviewed) [doc] reports for BTC an RMS error of 0.42 vol points for SVI per
  expiry, 1.73 for eSSVI and 3.74 for plain SSVI. So: raw SVI per expiry for marking; SSVI as an arbitrage-free prior
  and for sparse expiries; eSSVI later.
- Weight by vega over spread, exclude quotes without a bid, and use OTM options only.
- The 25-delta point needs a stated delta: we use forward USD delta (not net delta). `RR25 = iv(25C) - iv(25P)`, `BF25 =
  (iv(25C) + iv(25P))/2 - iv(ATM)`. BIS uses the opposite RR sign (put minus call, over ATM). State the sign in the
  column.

### 8.6 Jump and stochastic volatility models

SVCJ with correlated jumps (Hou, Wang, Chen, Haerdle 2020, arXiv 2009.11007) [doc: abstract and introduction]; Heston,
SABR and Levy types carry over to inverse options by duality [doc: Alexander-Chen-Imeraj]; rough Bergomi for inverse
options (arXiv 2608.27575) was downloaded, not read. We found no net-of-cost evidence that they beat a daily refit of
SVI for trading. Not v1.

## 9. Variance premium

Sign convention: we define `VRP = implied variance - realised variance over the NEXT 30 days`; positive pays the seller.
Alexander-Imeraj and Lucic-Sepp describe the same fact as "negative" (the buyer's side).

Published: Almeida, Grith, Miftachov, Wang (arXiv 2410.15195v2), BTC, July 2017 to December 2022: +0.14 a year in
variance against about 0.02 for the S&P 500; 0.17 in the low-volatility regime, 0.12 in the high one [doc].

Ours: DVOL close against close-to-close variance of the Deribit index over the next 30 days [probe], vol points:

| | 2021 (from Mar) | 2022 | 2023 | 2024 | 2025 | 2026 (to 24 Nov) | all |
|---|---|---|---|---|---|---|---|
| BTC mean IV - RV | 17.8 | 12.1 | 6.4 | 6.6 | 6.4 | **-3.2** | 7.5 |
| BTC share of days > 0 | 88 % | 67 % | 71 % | 71 % | 70 % | 54 % | 70 % |
| ETH mean IV - RV | 11.3 | 8.6 | 5.6 | 3.0 | **-2.9** | **-0.7** | 4.0 |

- In variance: BTC +0.083 (Newey-West t 3.8); ETH +0.036 (t 0.9). Worst 30-day window: BTC -0.81, ETH -3.22.
- Repeated by the second reader with Binance closes in place of the Deribit index [V]: every year within 0.4 points,
  2026 BTC -3.2 and ETH -0.6; t 3.5 and 0.9 with 60 Newey-West lags. State the lag, because the t depends on it.
- 70 non-overlapping windows: BTC +0.118 (t 3.3), since 2024 +0.021 (t 0.7). ETH +0.076 (t 1.3), since 2024 -0.027 (t
  -0.7).
- The gate "sell only when IV > trailing RV" did not rescue it: since 2024 BTC +0.016, ETH -0.049.
- These are swap-equivalent payoffs **before any cost**. Vine (June 2026) [doc] reaches the same decay, and finds that
  the BTC result halves and the ETH result disappears with range-based variance, which is closer to a delta-hedged book.
- DVOL does carry information: correlation with next-30-day vol 0.58, against 0.39 (BTC) and 0.45 (ETH) for trailing
  vol. Best use in v1: a **volatility forecast input** for vol targeting (row B2), not a premium to harvest.

Relative value:

- **BTC-ETH vol spread.** ETH minus BTC DVOL averaged 17.6, 18.1, 2.2, 8.0, 23.3, 15.2 points in 2021 to 2026; now 5.7
  [probe]. The mean moves for years: daily autocorrelation 0.97. A fixed-mean reversion rule is unsafe. Compare it with
  the realised vol spread.
- **Calendar.** Compare total variance; forward variance `(w2 - w1) / (t2 - t1)` must be positive. Vega-neutral
  calendars are short gamma or long gamma by construction: report both. No net-of-cost evidence found.
- **Risk reversal.** BIS finds higher carry goes with more expensive downside protection and more negative later skew
  [doc]. We found no opened source with out-of-sample trading results.

## 10. Dealer gamma (C6)

```
GEX_usd_per_1pct = sum_i sign_i * OI_i * gamma_i * S^2 * 0.01        (gamma = USD Black-76 gamma)
```

- **`sign_i` is not observable.** Open interest has no side. The equity rule (dealers long calls, short puts) is an
  assumption. Glassnode's flow-based critique is [snippet] only (403).
- Better: sign by taker side, `dealer_flow = -taker_flow`, cumulated from each option's creation. Deribit trades carry
  `direction` and `iv`. This assumes every maker is a dealer. Options created before the free trade window (section 13)
  start with an unknown stock.
- Best public study (GitHub `YV0007/crypto-gamma`, 16.9M trades, 2022 to 2025, not reviewed) [doc]: hedge flow visible
  when pooled (t 3.8) but **not within a day** (t 0.23); a small within-day link to realised volatility survives its
  multiple-testing check, but there is no added forecast after trailing RV and DVOL (information coefficient 0.003 to
  0.023, intervals cover 0); break-even cost 0.72 bp against a 7 bp cost. Block trades were 38 % of volume and 97 % of
  net dealer flow, so dropping them changes the sign in 15 % of intervals.
- Two papers disagree on price effects: one finds expiry reversals strongest when gamma is negative (ScienceDirect
  S1544612326008688, 2026), one finds gamma walls do not matter (Lachowicz, SSRN 5782822). Both [snippet]; both pages
  refused access.
- Deribit reports delayed publication of large block RFQ trades since 2026-10-30 (headline seen, article not opened): a
  point-in-time trap for any flow-signed series.

Decision: v1 offers unsigned gamma by strike and expiry (gross, no direction claim). Signed GEX is later, with the
assumption named.

## 11. What ports from commodities_quant

| Item | Verdict | Change |
|---|---|---|
| `black76_price`, `_black76`, `implied_vol` | as is | `r = 0`; CuPy path kept. Input USD premium = `v x F` |
| `black76_greeks` | as is, plus | add `net_delta = delta - v`, coin Greeks; vega per point, theta per day at the edge |
| `year_fraction` | **must change** | it floors to whole days. Use seconds / (365 x 86400) and UTC expiry at 08:00 |
| `validate_quotes` | must change | drops same-day expiries; add settlement currency, price unit, bid, ask, timestamps |
| `attach_forwards` | must change | joins a daily `last_price`; needs an as-of join, `underlying_price`, then parity |
| `implied_vols` | must change | same `T`; convert coin to USD first; bid, ask and mid IV |
| `SviParams`, `svi_total_variance`, `svi_butterfly`, `svi_calendar_violations`, `svi_skew` | as is | none |
| `svi_fit` | extend | add weights. Recovered a planted slice with RMSE 5e-8 in 0.1 s |
| `VolSurface` | as is, plus | `base_date` becomes a timestamp. Flat wings suit marking, not a variance strip |
| `delta_hedged_pnl` | extend | USD-linear only; add coin accounting, funding on the hedge, fees, irregular steps |
| `iv_minus_rv`, `variance_risk_premium` | change defaults | 365 periods, 30 days; zero mean (the first demeans) |
| Bachelier, BAW, `american_tree` | leave out | Deribit options are European; premiums and forwards are positive |

## 12. Claims table

| Row | Claim | Verdict | Source |
|---|---|---|---|
| A3 | Cash-and-carry earns a premium | partly | 9.3 % on capital in 2024, 2.5 % in 2026 (5.2), before basis and ADL |
| A3 | Cross-exchange funding arbitrage | partly | Hyperliquid spread shrinking; naive CEX rule loses at 5 bp (5.3) |
| A3 | Funding can be predicted | partly | R2 0.16 against no-change (6); no proof of net profit |
| A3 | Multi-leg carry with options | unverifiable | no source with net results found |
| A4 | Vol carry (implied minus realised) | partly | BTC positive to 2025, negative in 2026; ETH not significant (9) |
| A4 | Calendar spreads | unverifiable | mechanics clear, no net evidence found |
| A4 | BTC-ETH vol spread mean reverts | partly | very persistent, mean shifts by 20 points (9) |
| A4 | Deribit is the venue for this | confirmed | live chain of 1,038 BTC options; free API (8) |
| C3 | CME basis against offshore funding | partly | BIS: carry correlates 60 to 70 % with offshore; no net result |
| C3 | CME IV or RR against Deribit | partly | different expiry times; CME CF index exists; no result found |
| C5 | Extreme contango means crowding | partly | BIS: high carry predicts liquidations and crashes, to January 2022 |
| C6 | Dealer net gamma defines a regime | partly | flow effect pooled only; no forecast gain; sign unobserved (10) |

## 13. Recommendation

### Build in v1

| Item | Method | Data (all free unless noted) |
|---|---|---|
| Venue funding rules | dated TOML: interval, caps, interest, dampener, payment base | venue docs, instrument API |
| Funding store | paid rate, time, interval, settlement currency | Binance, Bybit, Deribit, Hyperliquid by API |
| Contract maths | section 3, linear and inverse, funding, isolated and cross liquidation | instrument metadata |
| Carry analytics | return on capital, break-even days, basis/funding split, ADL stress | funding, spot, marks |
| Perp fair value | clamp-adjusted price of 4.2 with cost band; AHJ form only if no clamp [V] | exogenous rates |
| Dated basis | synchronous, constant maturity, forward carry | Deribit futures; CME source chosen elsewhere |
| Option chain | snapshots: coin and USD premium, forward, seconds `T` | `get_book_summary_by_currency` |
| Smile | raw SVI per expiry with checks, SSVI prior; ATM, RR25, BF25, term structure | same |
| Model-free variance | DVOL formula with our own tenors; DVOL itself stored | same; DVOL from 2021-03-24 |
| Variance premium report | point-in-time predictor and forward evaluation, kept apart by name | DVOL, index prices |
| Funding forecast | AR(3) with mandatory benchmarks | funding history |

**Start the option collectors first, chain snapshots and trades.** Deribit's guide says past books are not served, so
bid and ask must be collected live [doc]; the gamma study reports the same for Greeks and open interest. Missed days
cannot be recovered for free.

**Free option trades are shallower than expected.** `history.deribit.com` returns trades with `iv`, `direction` and
`index_price`, but a bisection today finds the first day at about 2024-11-21, 763 days back; probes in 2020 to June 2024
return empty lists without an error [probe]. The oldest trade served is stamped 2024-11-21 00:00:02 UTC, and
`include_old=true` or a query by an old instrument name does not go further back [V]. The gamma study collected 2022 to
2025 trades from public endpoints, so older history may have been cut since; we could not confirm it. Whether the
window rolls is unknown: back up what exists now. Expired instrument **definitions** do go back to the start (128,028
BTC options).

### Later

- eSSVI; smile-adjusted deltas; option backtests with bid and ask from our own snapshots.
- Flow-signed gamma, cross-sectional funding factor (belongs to the cross-section module), CME against Deribit
  volatility.
- SVCJ, Heston and rough models; everlasting options; portfolio margin replication.

### Leave out

- Any default "sell volatility" or "always-on carry" strategy: recent evidence does not support them.
- Open-interest GEX with equity signs. American and Bachelier models. Exact DVOL replication (needs one-second depth).

## 14. Tests with a planted answer

| Test | Expected |
|---|---|
| Hyperliquid doc example: premium 1 %, interest 0.01 % | F8 = 0.95 %, hourly payment 0.11875 % |
| OKX example: average premium 0.10 %, N = 1 | 0.05 % / 8 = 0.00625 % |
| Neutral premium, N = 4 | 0.00005 (what Binance and Bybit show live) |
| Premium -100 bp, N = 4 [V] | -0.95 % / 2 = -0.475 % (the neutral case cannot tell a division from scaled interest) |
| Deribit premium 0, 2.5, 5, 100 bp (BTC) | 0, 0, 2.5, 50 bp (cap) |
| Weighted average, constant premium | equals that premium; share fixed at `u` tends to `u^2` |
| AHJ linear, `r_a=5e-5, r_b=1e-5, kappa=0.1, iota=2e-5` | f/x = 1.0002000760296517; the series sum agrees to 1e-15 |
| AHJ inverse, same inputs | 1.000600100021004 |
| AHJ with the corollary's `iota` | exactly 1 |
| Clamp price [V], `kappa=1, g=5e-4, iota=1e-4`, r = 4 % / 1095 | 0.999536744385593 |
| Same, r = 15 % / 1095 | 1.0006373923115408 |
| Same: funding function evaluated at `(F - S) / F` | equals `r` (this is the identity to test) |
| Bybit short inverse, 1,000 USD, 70,000 -> 65,000 | +0.00109890 BTC |
| 1x short inverse with full coin margin | USD equity constant at any price |
| Linear long: q 0.2, E 50,000, M 1,000, m 0.4 % | P_liq 45,180.72 (short: 54,780.88) |
| Inverse: n 10,000, E 50,000, M 0.02 BTC, m 1 % | long 45,909.09, short 55,000.00; equity equals maintenance there |
| Binance multi-position example | LP 1,153.26 (inputs in the FAQ) |
| Coin call F 50,000, K 60,000, T 0.25, vol 0.6 | 0.0544056347; equals the duality value; parity -0.2 |
| Same option, d(coin price)/dF x F by finite difference | 0.2691645 = delta - v |
| Synthetic forward from coin parity | recovers F |
| Variance strip on a flat 60 % smile, dense strikes | 60.00; with 5 % delta cutoff 59.0 +/- 0.1 (grid) [V] |
| SSVI to raw SVI map | equal to 1e-15; `min g > 0` if `eta (1 + abs(rho)) <= 2` and `gamma <= 1/2` [V] |
| Synthetic world, implied vol = true vol | VRP mean 0 within its error; planted +5 points recovered |
| Truncation test | cutting data at `t` leaves every value at or before `t` unchanged |
| Hourly `interest_1h` sum against `interest_8h` mean x 3 x 365 | within 0.1 point a year (2024: 10.28, 10.24) |

## 15. Sources

Opened:

- Binance funding FAQ:
  <https://www.binance.com/en/support/faq/introduction-to-binance-futures-funding-rates-360033525031>, formula, caps
- Binance notice 2025-09-18:
  <https://www.binance.com/en-AE/support/announcement/detail/c00588a7e8504b3eb28d02a2da00530b>, `/(8/N)`
- Binance liquidation FAQ: <https://www.binance.com/en/support/faq/b3c689c1f50a44cabb3a84e663b81d93>, worked example
- Bybit funding: <https://www.bybit.com/en/help-center/article/Introduction-to-Funding-Rate>, formula, limits, misprint
- Bybit inverse P&L: <https://www.bybit.com/en/help-center/article/Profit-Loss-calculations-Inverse-Contracts>, inverse
  formula
- OKX funding: <https://www.okx.com/en-us/help/perps-funding-fee-mechanism>, formula, interval steps
- Deribit funding: <https://insights.deribit.com/education/perpetual-swap-funding/>, dampener, caps
- Deribit DVOL: <https://insights.deribit.com/exchange-updates/dvol-deribit-implied-volatility-index/>, full method
- Deribit margin model (Jan 2022): <https://statics.deribit.com/files/DeribitPortfolioMarginModel.pdf>, net delta,
  settlement decay
- Deribit options data guide: <https://docs.deribit.com/articles/options-data-collection-best-practices.md>, endpoints
- Hyperliquid: <https://hyperliquid.gitbook.io/hyperliquid-docs/trading/funding.md>, also `margining.md`,
  `liquidations.md`
- dYdX: <https://docs.dydx.xyz/concepts/trading/funding> and <https://docs.dydx.xyz/concepts/trading/margin>
- Ackerer, Hugonnier, Jermann: <https://arxiv.org/abs/2310.11771>, perp pricing
- He, Manela, Ross, von Wachter: <https://arxiv.org/abs/2212.06888>, v7: clamp price, spreads; v6: returns by year
- Schmeling, Schrimpf, Todorov: <https://www.bis.org/publications/working-paper-1087-crypto-carry.pdf> (March 2023
  version)
- Same, revised abstract: <https://ideas.repec.org/p/cpr/ceprdp/20719.html>
- Vine, funding: <https://bryanvine.github.io/alpha-research/paper2.html>; variance premium: `paper1.html` (both
  unreviewed)
- Funding across 26 venues: <https://www.mdpi.com/2227-7390/14/2/346>, net results of 20 trades
- Inan thesis: <https://yorkspace.library.yorku.ca/bitstreams/5666316b-0118-4fba-bed0-bb3ed03f7a24/download>, funding
  forecasts
- Alexander, Chen, Imeraj: <https://arxiv.org/abs/2107.12041>, inverse option payoff, duality, incompleteness
- Lucic, Sepp (abstract): <https://ideas.repec.org/a/taf/quantf/v24y2024i7p851-869.html>
- Gatheral, Jacquier: <https://arxiv.org/abs/1204.0646>, SSVI conditions
- Almeida, Grith, Miftachov, Wang: <https://arxiv.org/abs/2410.15195>, BTC variance premium
- Hou, Wang, Chen, Haerdle (first pages): <https://arxiv.org/abs/2009.11007>, SVCJ
- Dealer gamma study: <https://github.com/YV0007/crypto-gamma>; surface study:
  <https://github.com/NovaIMario/vol-surface> (both unreviewed)
- FTI: <https://www.fticonsulting.com/insights/articles/crypto-crash-october-2025-leverage-met-liquidity>, ADL
- Galaxy: <https://www.galaxy.com/insights/research/cryptos-flash-crash-liquidation-binance-adl-auto-deleveraging>,
  USDe, ADL
- CF Benchmarks: "Revisiting the Bitcoin Basis" (PDF on cfbinfo.cfbenchmarks.com) and CME CF volatility index
  methodology (docs.cfbenchmarks.com)
- Public APIs probed: Binance, Bybit, OKX, Deribit, Hyperliquid, dYdX indexer

Refused or not opened, seen only as search summaries: Deribit support pages (403), SSRN 5782822 and 3383734 (403),
ScienceDirect S1544612326008688 (403), Glassnode gamma articles (403), press on the 2026 CME basis, the journal version
of Inan.

## 16. Open points

1. Deribit margin for short options, exact settlement text and per-contract dampeners: the support site blocks automated
   reading. A person should save the pages, or v1 can read what the API gives. The documented `extended=true` fields did
   not come back today.
2. The October 2025 version of "Crypto carry" (7 % average to July 2024) should be obtained before quoting it.
3. Our carry table has no basis P&L or slippage. A full backtest with perp marks, spot and an ADL scenario is the first
   notebook.
4. Fees are assumptions, except Deribit (1.5 bp maker, 3.5 bp taker on BTC and ETH perpetuals, from the API today).
5. Is the negative 2026 variance premium a regime or a sample effect? 11 months hold about 11 independent windows.
6. Historical chain with bid and ask, and option trades before November 2024: not found free; vendors were not surveyed
   here.
7. Why our DVOL copy is 1 point off in opposite directions for BTC and ETH: depth, fallback prices and few strikes in
   expiry 1 (9 and 10 after the cutoff) are candidates, none tested.
8. OKX funding history by API was not measured for depth; Bybit inverse history starts in November 2018.

## 17. Verification (2026-12-24)

Second reader, adversarial: papers opened again, public endpoints queried again without a key, formulas coded again.

**Changed**

| Where | Before | Now |
|---|---|---|
| 4.2, 13, 14 | v6 of He et al.; no-clamp fair value as the v1 method | v7: clamp-adjusted price is the default |
| 8.5, 14 | SSVI safe choice for any `gamma` | only for `gamma <= 1/2`; arbitrage shown above it |
| 2, 2.1 | common formula for all venues | not for dYdX; OKX pays on mark |
| 2.1 | Bybit division inferred from the 0.00005 mode; "8 h mode 0.0001" | shown on 42 settled rates; 8 h mode is 0 |
| 5.3 | rule returns as facts | levels depend on the coding, sign and decay hold |
| 9 | t-statistic without its lag | lag stated for the repeat |
| 14 | strip value 59.03 | tolerance, since it depends on the strike grid |

**Confirmed, and how**

- Binance yearly funding for BTC and ETH, all years; share at exactly 1 bp (42, 17, 9 %); Deribit BTC and ETH, all
  years, and the 82.2 % trap; Hyperliquid 2025 and 2026; Hyperliquid minus Binance 12.2, 5.5, 2.3.
- AR(3): R2 0.160 (BTC) and 0.150 (ETH) against no-change; lag-1 autocorrelation 0.80.
- Rules read again: Binance formula, notice time and 15 s; OKX steps and 12 h rule; Deribit dampener and caps;
  Hyperliquid 0.5 % per hour (raw page text); dYdX 600 % rule and live 2 % / 1.2 % margins.
- AHJ formulas, corollaries, the sign slip in the prose; BIS March 2023 numbers; Almeida et al. 0.14, 0.17, 0.12; SSVI
  theorem 4.1; the DVOL rules and defaults (text only, the formula images were not read again); Deribit's net delta and
  30-minute decay.
- 1,038 options on 13 expiries, all with zero rate. Marks against `V / forward`: median error per expiry 3e-6 to 5e-5,
  max 7e-4; against `V / index`: max 9e-2.
- Section 14: every expected value, liquidation prices and coin option included, except the Binance multi-position
  example (LP 1,153.26), which was not recomputed. DVOL starts 2021-03-24.
- Vine paper 2 and the dealer gamma study: the quoted figures are on the pages. Both remain unreviewed.

**Not checked again:** Bybit inverse history and the Bybit - Binance rows; the CF Benchmarks, FTI, Galaxy and MDPI
sources; Inan's thesis; Vine paper 1; the surface study; Lucic-Sepp; the live term structure; Hyperliquid 2023 and 2024
levels on their own; the port table of section 11 beyond `year_fraction`, `iv_minus_rv` and `variance_risk_premium`.
Still blocked: the Deribit support site (403) and the Bybit help page (no answer).

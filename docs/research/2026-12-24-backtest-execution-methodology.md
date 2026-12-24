# Backtest and execution methodology for crypto, and the open-source landscape

Date: 2026-12-24. All times UTC. Evidence tags: **[P]** primary source opened; **[M]** measured by us today from a
public API; **[D]** derived or computed here, including the scratch prototype; **[S]** search snippet only,
page not opened; **[3P]** third-party page; **[V]** changed or added by the adversarial check of 2026-12-24 (section 8).
Nothing here is package code: signatures are a specification. Licence notes are engineering advice, not legal advice.

## 1. Verdict

1. Build two engines on **one ledger**: a vectorised panel and an event simulator behind the live `Broker` protocol.
2. `commodities_quant` cannot be ported as is: no equity state, no funding, additive returns, 252, missing pnl earns 0.
3. The weight recursion in 2.2 equals the event ledger to 4e-15 in a scratch prototype (linear legs): the main test.
4. Store funding as **events**: Binance alone runs 1 h, 4 h and 8 h schedules, and they change per symbol.
5. The square-root law held on MtGox (2011-13); on Hyperliquid (2025-26) it does not fit. Make impact pluggable.
6. Liquidate on mark, never on last. ADL can remove the winning leg of a hedge: provide it as a stress hook.
7. Reuse `ccxt` and `ib_async`; NautilusTrader (LGPL) and hftbacktest (MIT) as optional cross-checks. Copy nothing from
   freqtrade (GPL), backtesting.py (AGPL) or vectorbt (Commons Clause) into an MIT package.

## 2. Findings

### 2.1 What must change from `commodities_quant`

The reference repo rejected an event-driven engine (architecture.md, 2026-12-19). Crypto reverses that decision:
liquidation, funding stamps, maker queues and outages depend on the path inside a bar.

| Where | Today | Change for crypto |
|---|---|---|
| `performance.py:25` | `PERIODS_PER_YEAR = 252` | `periods_per_year` argument from bar size; 365 for daily |
| `portfolio.py:276` | second constant, `TRADING_DAYS = 252` | delete, one source |
| `validation.py:206,305` | literal `periods: int = 252` defaults | same argument, no default constant |
| signals, `cov_window` | 21 / 63 / 126 / 252 rows | durations ("30D", "365D") turned into rows once |
| `panel.py` | `base_date` daily index | `ts` = tz-aware UTC bar **close**; any bar size |
| `panel.py` | `pnl, rolled, traded` | add `price, mark, funding, borrow, volume, tradable, delist` |
| `panel.traded` | False = holiday, carry | split: `listed`, `tradable` (halt, outage), `has_data` |
| `backtest._run` | NaN pnl while held earns 0 | terminal delisting return; other gaps stop or flag the run |
| `backtest._run` | gross - cost, additive | equity recursion (2.2); keep additive as a named mode |
| `backtest._run` | `rolled` mask per asset | keep for dated futures; always False for perpetuals and spot |
| `performance._stats` | drawdown on the cumulative sum | on equity: `1 - E/cummax(E)`; geometric return too |
| `execution_costs` | `base*(ref/volume)**alpha` | is a liquidity multiplier, **not** impact: no trade size in it |
| `portfolio.impact_drag` | `y*sigma*sqrt(q*C/ADV)`, y=0.5 | right shape; per-row ADV, exponent and equity as inputs |
| `limit_locked` | daily price limits | drop; `lock_positions` is reusable for halts and outages |
| `fx_adjust` | currency to USD | reusable for USDT / USDC to USD (depeg) |
| `margin_usage` | margin as share of capital | reports only; add maintenance margin and liquidation |
| `_default_block` | `n**(1/3)` rows | floor of one day (better one week) of bars for intraday data |
| `validation.py` | purged K-fold, walk-forward, CSCV / PBO | **no CPCV**: row C9 asks for it, so it is new work |

Annualisation: daily crypto data have 365 rows a year. Using 252 understates Sharpe and volatility by the factor
sqrt(252/365) = 0.831 **[D]**. For bar length `d`, `periods = 365 * 24h / d`. A strategy that can trade only in sessions
still has 365 calendar rows, with zeros. Never compare a 252-based with a 365-based Sharpe.

Reusable as is: the t to t+1 rule, `carry_index`, `buffer` (no-trade band, row C8), the NumPy / CuPy `xp` pattern, PSR,
DSR, SPA, PBO, purged K-fold, and per-replicate `SeedSequence`.

### 2.2 The accounting identity

Conventions. Row `t` is a bar close. Interval `t` is `(t-1, t]`. `M` = mark price in quote currency, `n` = signed
quantity, `m` = contract multiplier, `X_k` = USD price of settlement currency `k`, `E` = equity in USD.

**Ledger (truth, both engines).** For each settlement currency `k` keep one wallet `C_k`, marked to the last mark:

```
linear    dC_k = n*m*(M_new - M_old)               on every mark
inverse   dC_k = n*m*(1/M_old - 1/M_new)           m in USD per contract, C_k in coin
fill dn at price p (linear)   dC_k = dn*m*(M - p) - fee_rate*|dn|*m*p            slippage appears as M - p
fill dn at price p (inverse)  dC_k = dn*m*(1/p - 1/M) - fee_rate*|dn|*m/p
funding at stamp s (linear)   dC_k = - n(s-)*m*P_f(s)*f(s)                       f > 0: longs pay
funding at stamp s (inverse)  dC_k = - n(s-)*m/P_f(s)*f(s)
borrow over dt                dC_k = - borrowed_k * rate_k * dt
E = sum_k X_k * C_k           spot coins are wallets too
dE = price + funding + borrow + fees + slippage + collateral_fx + liquidation + adl     (every term is stored)
```

`P_f` is venue metadata: **mark** on Binance **[P]**, **spot oracle** on Hyperliquid **[P]**.

**Weight recursion (panel, linear USD).** `w_t` = target weight at close `t` on pre-trade equity `Em_t`; `r` = price
return; `phi` = funding per unit of notional; `b` = borrow per unit of notional; `kappa` = fee + half-spread + impact:

```
phi[t+1]  = sum over stamps s in (t, t+1] of  f(s) * P_f(s) / M[t]            not sum f(s)
wd[t]     = w[t-1] * (1 + r[t]) / g[t]                                         drifted weight, wd[0] = 0
c[t]      = sum_i |w[t] - wd[t]| * kappa[t]
g[t+1]    = 1 - c[t] + sum_i ( w[t]*(r[t+1] - phi[t+1]) - |w[t]|*b[t+1] )
Em[t+1]   = Em[t] * g[t+1]
E[t]      = Em[t] * (1 - c[t])                                                 post-trade equity
```

- **Timing.** The weight matrix is indexed by **decision** time: `w[t]` uses data up to close `t` and sizes units with
  `Em[t]/M[t]`. The default fill is the next open `p[t]`, after `t`. The ledger is then exact if `c[t]` gains the signed
  slippage `sum_i (w[t]-wd[t])*(p[t]/M[t] - 1)` and fees use `|w[t]-wd[t]|*p[t]/M[t]`. With `p[t] = M[t]` this is the
  same-close fill, allowed only as a labelled upper bound. The prototype matched the
  ledger in both cases (4e-15 and 2e-15), linear legs only; inverse legs in a book and collateral FX were not run.
  A second, independent ledger agrees (1.3e-15 and 2.7e-15; 400 rows, 5 assets, 3 stamps a row, borrow, fees) [V].
- **Borrow.** `b` is nonzero only for what is borrowed: the coin of a spot short, or the quote behind a levered spot
  long. It is 0 for perpetuals, futures and unlevered longs. For a levered book charge the quote wallet, not `|w|`.
- The subtle point: units are set from `Em[t]`, before the cost, so exposure on `E[t]` is `w/(1-c)`. Writing
  `E[t+1] = E[t]*(1 + w*r)` is a different convention and fails the 1e-12 test. Pick this one and write it down.
- **Cost of the recursion.** `c[t]` enters `g[t+1]`, which enters `wd[t+1]` and so `c[t+1]`: one scalar per scenario is
  carried from row to row. So it is a loop over `T`, vectorised over assets and scenarios on `xp`. Without costs it
  is a plain `cumprod`. Dropping `c` inside `g` when computing `wd` allows full batching with a second-order error
  (cost times turnover): fine for a coarse sweep if labelled, but it fails the 1e-12 test.
- `compound` mode needs only that scalar. No-trade bands, impact (needs `E`), liquidation and drifting holds need the
  positions as state too: `scan` mode.
- Using `sum f` instead of `phi` gave a 3 % error in the funding term in the prototype **[D]** (synthetic, 3 stamps).
- Inverse contracts: a 1x short of `Q` USD against `Q/P0` coins is worth exactly `Q` USD at any price
  (`P1*(Q/P0 - Q*(1/P0 - 1/P1)) = Q`). In USD at `P1` the inverse leg earns `Q*r`, the same as a linear leg; the
  difference is the coin collateral, held as a wallet. So one engine covers both.
- Three modes, always named in the result: `fixed_notional` (additive, comparable with the sister repo), `compound`
  (weight recursion), `scan` (path dependent). Report which one ran.

**Funding boundary rule.** Funding at stamp `s` is charged on the position held just before `s`. A decision at close
`t` fills strictly after `t`, so a rebalance at 00:00 pays the 00:00 funding on the **old** position. Traps:
- Stamps jitter: Binance returned 1798041600001 and 1798070400002 **[M]**. A strict `(t-1, t]` test then moves the
  payment to the next bar. **Snapping to the nearest minute is not enough [V]:** the full Hyperliquid BTC history
  (31,158 rows since 2023-05-12) has 16 stamps more than 1 s late, 5 of them more than 60 s, up to 888 s (2025-07-19
  10:14:47) and 1,433 s (2023-05-23). The earlier "+82 ms" was a short sample. Snap to the venue's **funding schedule**
  (the hour, or the interval), keep the raw stamp, and flag every offset above 60 s.
- Missing hours exist [V]: 84 gaps above 1.5 h on Hyperliquid, 81 of them in May and June 2023, one in August 2024. A
  gap is not a zero rate: flag it, and never forward-fill it silently.
- Binance says the charge can occur up to 15 s from the scheduled time **[P]**: in a stress run charge the worse of the
  old and new position for trades within 15 s of a stamp.
- Binance klines are labelled by **open** time. Index by close, or a signal sees a full bar of future.
- The funding rate known before the stamp is a prediction. Use the settled rate for pnl only, never as a signal
  earlier than its stamp.

### 2.3 Venue facts to store as metadata

| Venue | Funding | Notional price | Source |
|---|---|---|---|
| Binance USD-M | 8, 4 or 1 h (385, 464 and 5 contracts in `fundingInfo` [V]); venue may change it | mark | [P] [M] |
| Hyperliquid | hourly, 1/8 of the 8 h rate; cap 0.5 %/h | spot oracle | [P] |
| Bybit BTCUSDT | 480 min; rate limits +-0.333 % | not checked | [M] |
| OKX BTC-USDT-SWAP | 8 h; rate limits +-0.375 % | mark [V] | [M], price [P] |
| Deribit | accrued continuously, quoted as 8 h rate, 0.025 % damper, cap 0.5 % BTC, 1 % ETH | coin size | [P] [V] |

Binance: `F = [P + clamp(I - P, -0.05%, +0.05%)] / (8/N)`, `N` = interval in hours **[P]**.
Hyperliquid: same clamp, `I` = 0.01 % per 8 h, premium sampled every 5 s **[P]**.

**Fees, base tier, percent of notional (2026-12-24).** Fees change: store them with `valid_from` and tier.

| Venue, product | Maker | Taker | Top tier maker / taker | Evidence |
|---|---|---|---|---|
| Binance USD-M | 0.020 | 0.050 | not verified | [P]; 10 % off when paid in BNB |
| Binance COIN-M | not verified | 0.050 | not verified | [P], from the FAQ's worked example |
| Binance spot | not verified | not verified | | fee table did not come up |
| Hyperliquid perp | 0.015 | 0.045 | 0.000 / 0.024 | [P]; maker rebate up to -0.003 |
| Hyperliquid spot | 0.040 | 0.070 | 0.000 / 0.025 | [P] |
| Deribit BTC perp and futures | 0.015 | 0.035 | | [M] instrument API; cap not verified |
| Deribit BTC options | 0.030 | 0.030 | | [M] of underlying; cap 12.5 % of premium [S, third party, V] |
| Kraken Pro spot | 0.40 | 0.80 | 0.00 / 0.05 | [P]; many sites still show 0.25 / 0.40 |
| Kraken futures | 0.020 | 0.050 | -0.006 / 0.0125 | [P] page and API; other schedules differ at the top [V] |
| Bybit perp | 0.020 | 0.055 | | [3P] only |
| OKX spot | 0.080 | 0.100 | | [S] OKX page; swap rate not verified |
| Coinbase | conflicting | conflicting | | could not verify (403) |
| IBKR spot crypto | 0.18, 0.15, 0.12 % [V] | same | steps at USD 100k, 1M a month; min 1.75, max 1 % | [S], 403 |
| CME BTC / MBT via IBKR | USD 7.50 / 1.15 | per contract | exchange part only | [S] |

The fee is charged on the **execution** price; COIN-M on `contracts*multiplier/price`, in coin **[P]**.
Kraken margin: 0.01-0.04 % to open and again every 4 h **[P]**. Kraken's API gives margin call 80, stop 40 **[M]**.

**Spread now [M]** (one snapshot, Binance USD-M, calm market): BTC 0.02 bp, ETH 0.19, SOL 1.7, DOGE 2.0, ATOM 10.5.
For majors the spread is one tick and the fee dominates; for alts the tick is the spread. In stress: Hyperliquid's
pooled median spread was 9.4 bp (95th percentile 87.5 bp) in the hour of 21:00 on 2025-10-10, and depth was still at
66-79 % of its earlier level in four of five contracts 23 days later **[P, abstract]**.

### 2.4 Fills

- **Vectorised.** Decide at close `t`, fill in the next bar. Default price: next open plus half-spread plus impact.
  Alternative: TWAP over the first `h` hours. Filling at the same close is allowed only as a labelled upper bound.
- **Event, bars only.** A limit order fills only if price trades **through** it; a touch does not fill. Cap the filled
  quantity at `participation * bar volume` (default 5 %, our choice). If stop and target sit in one bar, take the worse.
- **Event, L2 plus trades.** Queue model. The conservative one advances only on trades at the price. The probabilistic
  one also advances on cancels: `front = front - (1-p)*chg + min(back - p*chg, 0)`, capped at the new level size, with
  the trade volume subtracted from `chg` to avoid double counting (hftbacktest source **[P]**).
- **Partial fills** are normal: orders carry `leaves_qty`, and every fill is an event.
- **Latency**: two numbers, order entry and market data. Default to a measured value, never 0.
- NautilusTrader's `prob_fill_on_limit` defaults to 1.0, always fill on touch: optimistic. It also has no native
  next-bar-open fill and warns about look-ahead **[P]**. Freqtrade fills at the requested price without slippage when
  the price is inside the candle **[P]**. These defaults explain part of the gap between public backtests and live.

**Maker or taker [D].** `h` half-spread, `ft`, `fm` fees, `a` adverse selection after a fill, `p` fill probability, `d`
cost of drift when unfilled. Posting wins if `p*(2h + ft - fm - a) > (1-p)*d`. For BTC perpetuals `h` is about 0.01 bp,
so the gain is only the 3 bp fee gap, and `a` decides. `p` and `a` are correlated: fills arrive when price moves
against you. Estimate both from recorded trades, never assume `a = 0`.

### 2.5 Impact

Definition: `I = Y * sigma_D * phi**delta`, `phi = Q / V_D`, `sigma_D` daily volatility, `V_D` daily volume.

| Study | Data | Result |
|---|---|---|
| Donier-Bonart, arXiv 1412.4503 [P] | MtGox, 2011-08 to 2013-11, over 1M metaorders | delta 0.5 over 4 decades, Y 0.9 |
| Sato-Kanazawa, arXiv 2411.13965 [P abstract] | all liquid Tokyo stocks, 8 years | delta 1/2 per stock and trader |
| Barone-Lillo, arXiv 2606.15715v2 [P] | Hyperliquid, 199 perps, Jul 2025 to Mar 2026 | see below |

Barone-Lillo compare 465,000 native TWAPs with 4.3M reconstructed metaorders. Impact is the mid move from start to
end over Parkinson volatility, without fees. Fits: TWAP `log10 I = -0.738 + 0.316*log10 phi`; other orders
`log10 I = 0.238*atan(3.304*log10 phi + 8.012) - 1.419`. TWAPs moved the price about 10 bp less than comparable orders.
MtGox had 0.6 % fees and about 0.6 % spread, so its `Y` is not a modern calibration.

End-of-order impact in units of daily volatility **[D]**:

| phi | sqrt, Y=0.9 | sqrt, Y=0.5 | HL TWAP | HL other |
|---|---|---|---|---|
| 1e-4 | 0.009 | 0.005 | 0.010 | 0.018 |
| 1e-3 | 0.028 | 0.016 | 0.021 | 0.021 |
| 1e-2 | 0.090 | 0.050 | 0.043 | 0.064 |
| 1e-1 | 0.285 | 0.158 | 0.088 | 0.080 |

- **Default**: sqrt with `Y = 0.9`. It is conservative from 1e-3 up, but **too low for very small orders**. Report the
  Hyperliquid curves next to it. Allow no capacity claim that holds under only one curve.
- **Peak versus average**: if the path is `q**delta`, the average fill pays `1/(1+delta)` of the peak: 2/3 for sqrt.
  `impact_drag` with `y = 0.5` as an average cost equals a peak `Y` of 0.75. State which one a number is.
- Use trailing `sigma_D` and `V_D`. The paper normalises with the 24 h **after** the start, which is look-ahead in a
  backtest (it reports about the same estimates with the 24 h before).
- Traps: reported volume may be wash traded; impact does not reset between child orders; the theory is still debated
  (Bouchaud et al., arXiv 2610.10053, October 2026 **[P abstract]**).

### 2.6 Margin, liquidation, insurance fund, ADL

Isolated, one position, wallet `W`, entry `P0`, maintenance rate `mm`, quantity `q`, inverse notional `Q` in USD
(checked by plugging back; the linear form equals Hyperliquid's published formula) **[D]**:

```
linear long    P_liq = (q*P0 - W) / (q*(1 - mm))         linear short   P_liq = (W + q*P0) / (q*(1 + mm))
inverse long   P_liq = Q*(1 + mm) / (W + Q/P0)           inverse short  P_liq = Q*(1 - mm) / (Q/P0 - W)
                                                         (inverse short: none if W >= Q/P0)
```

Cross margin: test `E < sum(mm_i * notional_i)` at every mark; there is no single price. Rates come in notional tiers.

- **Trigger on mark, fill on book.** Binance: mark = median(Price 1, Price 2, last), with Price 1 = index adjusted by
  the last funding rate and Price 2 = index + 30 s average basis **[P]**. Backtests that liquidate on last price are
  wrong, and so are those that ignore the low of the mark inside the bar. `markPriceKlines` are free **[M]**.
- **Hyperliquid**: maintenance is half the initial margin at maximum leverage; positions over 100k USDC first send 20 %;
  below 2/3 of maintenance the backstop vault takes over and the margin is not returned; no clearance fee **[P]**.
- **Loss waterfall**: liquidation order on the book, then the insurance fund, then ADL when the fund cannot take over
  the bankrupt position **[P]** (Binance FAQ, Chitra). The simulator books the shortfall below zero equity as its own
  term.
- **ADL**: Binance ranks profitable positions by `pnl% * effective leverage` and closes at the **bankruptcy price** of
  the liquidated order, without a fee **[P]**. Hyperliquid ranks by `mark/entry * notional/account value` and closes at
  the **previous mark** **[P]**. A hedged book therefore loses its winning leg and stays with the losing one.
- Simulator: do not predict ADL. Provide a scenario hook: at time `t*` close a share `x` of each winning derivative leg
  at price `p*`, and leave the rest of the book as it is. Default stress `x` = 0.25, 0.5, 1 (our choice).

**2025-10-10, the reference case [M]** (Binance, 1-minute bars, 20:30-22:30; move from the 20:30 open):

| Perp | Open | Low, last | Low, mark | Low, index | Move to low |
|---|---|---|---|---|---|
| BTC | 117,014 | 101,516.5 | 101,877.7 | 102,582.8 | -13.2 % |
| ETH | 4,021.28 | 3,400.00 | 3,425.34 | 3,432.52 | -15.4 % |
| SOL | 207.44 | 141.28 | 143.83 | 153.70 | -31.9 % |
| DOGE | 0.23433 | 0.08385 | 0.08867 | 0.09581 | -64.2 % |
| ATOM | 3.932 | 1.460 | 1.504 | 1.560 | -62.9 % |
| SUI | 3.2611 | 0.5669 | 0.5794 | 0.5793 | -82.6 % |

All lows fell at 21:20-21:21. On Binance spot: ATOM printed 0.001, USDe 0.65 (21:54), WBETH 430.65 from 4,340 (21:44),
BNSOL 34.9 from 222.8 (21:43) **[M]**. Consequences: (i) collateral haircuts must be able to go to one venue's price;
(ii) a raw daily low such as 0.001 destroys range-based volatility (Yang-Zhang, Parkinson) and stop logic, so keep raw
data but flag prints far from the index. Binance paid about USD 283M for the depegs **[S]**. Hyperliquid's ADL closed
USD 2.1bn in 12 minutes; the excess haircut on winners is estimated at USD 45.0-51.7M (Chitra, arXiv 2512.01112 **v3
[P]**; do not cite v1, whose figures were corrected).

### 2.7 Stress scenarios

Measured from Binance spot hourly bars **[M]**: highest high to a later low inside the window.

| Window | BTC | ETH | SOL | Worst BTC hour, open to low |
|---|---|---|---|---|
| 2020-03-11 to 13 (Covid) | -52.6 % | -57.7 % | n/a | -24.5 % (03-12 10:00) |
| 2021-05-18 to 19 | -34.5 % | -47.1 % | -54.6 % | -16.0 % (05-19 12:00) |
| 2022-05-05 to 12 (Luna) | -33.0 % | -39.1 % | -60.8 % | -7.9 % |
| 2022-11-05 to 10 (FTX) | -27.4 % | -35.6 % | -68.1 % | -7.7 % |
| 2024-08-04 to 05 | -19.8 % | -28.1 % | -24.7 % | -7.1 % |
| 2025-10-10 to 11 | -16.8 % | -21.8 % | -24.8 % | -10.7 % (21:00) |
| 2026-01-28 to 02-07 | -33.8 % | -42.6 % | -47.4 % | -4.6 % |
| 2026-05-31 to 06-08 | -20.4 % | -26.1 % | -27.9 % | -2.8 % |
| 2026-12-01 to 05 | -33.6 % | -28.0 % | -30.0 % | -8.7 % (12-04 23:00) |

- Worst BTC UTC days of 2026, open to close: 02-05 -14.0 %, 12-04 -13.9 %, 12-03 -10.3 %. The December 2026 fall is
  three weeks old and larger in BTC than October 2025: include it.
- Token failures: LUNA 77.3 to 0.00004 between 05-07 and 05-13 2022; UST low 0.225; FTT 24.08 to 2.01 in
  2022-11-06 to 09 **[M]**.
- Stablecoins, Bitstamp hourly lows: USDT/USD 0.910 (2022-05-12 07:00), USDC/USD 0.805 (2023-03-11 07:00) **[M]**. The
  USDC/USDT print of 0.122 on Bitstamp shows that a thin pair is not a reference rate: use a median over venues.
- Liquidation totals are third-party and disagree: USD 19bn for October 2025; 1.4 to 2.65bn for February 2026; 3.6 to
  4bn for December 2026 **[S]**. Never calibrate on them.
- Outages: BitMEX 2020-03-13, delays 02:16-02:40, normal at 03:00, at the bottom of the crash **[3P]**; AWS incidents
  hit Coinbase in October 2025 (about 14 h) and May 2026 (several hours) **[3P]**. Scenario: venue unreachable for 1,
  4 and 14 h from the worst bar: no cancel, no hedge, funding and liquidation go on. Kraken documents `cancel_only`
  and `post_only` modes **[P]**: the simulator needs those market states.

### 2.8 Rolls, borrow, delisting, calendar

- **Dated futures**: roll on a calendar rule fixed in advance; trade `|old| + |new|`; pnl always from the held contract.
  Deribit lists daily, weekly and monthly expiries to 2027-12-31 **[M]**.
- **Borrow** (spot shorts, leverage): free history exists. Bitfinex funding statistics and the OKX lending rate need no
  key **[M]**. Units differ (per day, per hour, per year): store a rate per second with its source unit. Default when
  absent: no short in spot, never a zero cost.
- **Delisting**: Binance settles perpetuals at the mean of the index over the last 30 minutes (1,800 samples) and
  charges the taker fee; new exposure is blocked in that window **[P]**. For spot, use the last tradable price with a
  haircut. Defaults (our choice): -50 % for a normal delisting, -100 % for a failed project, always reported both ways.
- **Size of the bias**: 0.93 % a year value weighted, 62.19 % equal weighted, on 3,904 coins, 2014-2021 (Ammann et al.
  2022 **[P abstract]**).
- **Trap found today [M]**: the free Binance archive goes on printing flat, zero-volume bars after a delisting: FTTUSDT
  perp at 1.5900 with volume 0 in 2026-11, SRMUSDT at 0.2870 in 2024-05. "Has a bar" is not "tradable": need volume > 0
  and a listing spell. The good side: archives of dead symbols (LUNA, FTT, SRM) are free.
- **Day boundary**: 00:00 UTC, which is also a funding stamp on 8 h, 4 h and 1 h schedules. Test how much the results
  move when the day closes at 04, 08, ... 20:00; a large spread means a fragile strategy.
- **CME** launched 24/7 crypto trading on 2026-05-29 **[S]**. The "CME gap" (row C3) is a pre-June-2026 effect.
  Snippets of CME's own pages give a pause of 16:00-16:02 CT on weekdays and 02:00-04:00 CT on Saturday [S, V]: still a
  session mask.

### 2.9 Optimal execution

**Almgren-Chriss (2000), discrete form [P]**, checked numerically. `N` steps of `tau`, `T = N*tau`:

```
eta~ = eta - gamma*tau/2          kt^2 = lambda*sigma^2 / eta~          (2/tau^2)*(cosh(kappa*tau) - 1) = kt^2
x_j  = X * sinh(kappa*(T - t_j)) / sinh(kappa*T)
n_j  = X * 2*sinh(kappa*tau/2) / sinh(kappa*T) * cosh(kappa*(T - t_{j-1/2}))
E    = gamma*X^2/2 + eps*sum|n_j| + eta~/tau * sum n_j^2                V = sigma^2 * tau * sum_{j>=1} x_j^2
```

Units: `sigma` in price per sqrt(time), **not** a return. `gamma` = permanent, `eta` = temporary, `eps` = half-spread
plus fee. `1/kappa` is called the "half-life" but is the time to fall by a factor `e`. Model limits: linear impact (the
data say concave), no drift, no volume curve. For the volume curve, run it in volume time. `lambda -> 0` gives TWAP.

**Schedules.** TWAP: equal slices, with random size and time. VWAP: slices in proportion to the expected curve `u_h`,
estimated on trailing data only. POV: `rate * realised volume`, capped; no completion guarantee. Never use the day's
realised volume in a VWAP backtest.

Hourly share of daily volume, Binance USD-M, 52 weeks to 2026-12-23, percent **[M]** (uniform = 4.17, s.e. <= 0.25):

```
hour     0    1    2    3    4    5    6    7    8    9   10   11
BTC    3.7  3.8  3.6  3.3  2.9  3.2  3.1  3.5  4.0  3.6  3.3  3.3
ETH    3.4  3.7  3.6  3.3  2.8  3.2  3.2  3.4  4.1  3.8  3.3  3.4
hour    12   13   14   15   16   17   18   19   20   21   22   23
BTC    4.8  6.7  8.4  7.8  5.7  4.7  4.1  3.3  3.1  3.0  3.6  3.7
ETH    4.7  6.6  8.4  7.7  5.9  4.8  4.2  3.4  3.0  3.1  3.6  3.5
```

Hours 13-16 carry about 29 % of the day. BTC weekend volume is 0.58 (Saturday) and 0.64 (Sunday) of the mean day. Hansen
et al. (arXiv 2109.12142 **[P]**, 2020-10 to 2021-05) found spikes at 0 h and 16 h, less at 8 h, at funding times; in
our 2026 hourly shares there is no spike at 0 h. So estimate the curve on a trailing window; never hard-code it.

**Implementation shortfall [D, textbook].** Side `s`, decision price `Pd`, arrival `Pa`, fills `(q_i, p_i)`, target `Q`:

```
IS = s*sum q_i*(p_i - Pd) + s*(Q - sum q_i)*(P_end - Pd) + fees
   = delay s*sum(q_i)*(Pa - Pd) + trading s*sum q_i*(p_i - Pa) + opportunity s*(Q - sum q_i)*(P_end - Pd) + fees
```

Report in bp of `Q*Pd`, plus: slippage against interval VWAP, participation, maker share, markout after 1 s, 10 s, 1 min
and 5 min, reject and cancel rates, and expected minus realised cost by impact model. Arrival is the mid, not the last.

**Slicing per venue.**
- Hyperliquid has native TWAP: a child every 30 s, from 5 min to 24 h, 3 % maximum slippage per slice **[P, in
  Barone-Lillo]**. It is public on chain; that paper found little or no front-running.
- OKX exposes `maxIcebergSz` **[M]**. Iceberg support on other venues: not verified.
- IBKR spot crypto: market orders are IOC, buys use `cashQty`; limit orders DAY, GTC, IOC; no other types **[S]**.
  So no native algos: slice on the client. IBKR documentation refused our requests (403): confirm in a paper account.
- One client-side slicer for all venues (TWAP, POV, VWAP), native algos as an option. Keep a parent order with an
  idempotent client id per child, so that a reconnect does not send a child twice.

### 2.10 One strategy, two engines, live

Parity comes from structure, not from discipline:

```
class Strategy(Protocol):                                   # pure: no clock, no I/O, no random without ctx.rng
    def on_bar(self, ctx: Context) -> Targets: ...          # ctx exposes data with ts_available <= ctx.now only
    def on_event(self, ctx: Context, ev: Event) -> Sequence[OrderIntent]: ...        # optional: maker strategies

class Broker(Protocol):                                     # SimBroker | PaperBroker | IbkrBroker | CcxtBroker
    def instruments(self) -> Mapping[str, InstrumentSpec]: ...
    def submit(self, order: OrderIntent) -> OrderId: ...    # client_order_id is the idempotency key
    def cancel(self, oid: OrderId) -> None: ...
    def open_orders(self) -> Sequence[Order]: ...
    def positions(self) -> Mapping[str, Position]: ...
    def balances(self) -> Mapping[str, Decimal]: ...
    def events(self) -> Iterator[Event]: ...                # Ack Reject Fill Cancel Funding Liquidation Adl MarketState

def panel_backtest(weights, panel: MarketPanel, costs: CostModel, mode="compound", fill=NextOpen()) -> BacktestResult
def simulate(strategy, feed: Iterable[Event], broker: SimBroker, clock: SimClock) -> BacktestResult
```

- Shared by all modes: `Strategy`, `Targets -> OrderIntent` planner (lot, tick, minimum size, band), risk gate, ledger.
  Only `Broker`, `feed` and `clock` change. `BacktestResult` holds the per-term ledger, equity, held, fills.
- The panel engine calls the same `on_bar` on a rolling context (slow, for tests) or takes a weight matrix (fast). A
  test asserts that both give equal weights: this finds look-ahead in vectorised signals.
- Decisions are logged as `(ts, input hash, targets)`. **Replay test**: feed a recorded live day to `simulate`; the
  targets must be identical and the fill difference is the measured model error.
- Event order at equal time stamps, fixed: market data, funding, liquidation check, fills, strategy, new orders.
- Money as `Decimal` or integer ticks at the broker boundary, `float64` inside the panel engine.

### 2.11 Open-source landscape (GitHub, PyPI, 2026-12-24 [M])

| Project | Licence | Latest release | Last commit | Python | Use |
|---|---|---|---|---|---|
| NautilusTrader | LGPL-3.0 | 1.231.0, 2026-08-02 | 2026-12-24 | 3.12-3.14 | optional extra, reference engine |
| hftbacktest | MIT | 2.4.4, 2025-12-10 | 2025-12-23 | >=3.11 | optional, queue fills; a year quiet |
| vectorbt | Apache + Commons Clause | 1.2.2, 2026-11-28 | 2026-12-23 | 3.11-3.14 | no: may not be sold |
| freqtrade | GPL-3.0 | 2026.11 | 2026-12-24 | >=3.12 | ideas only; exchange data by file |
| hummingbot | Apache-2.0 | 2.18.0, 2026-11-18 | 2026-12-23 (any branch) | >=3.10.12 | connectors as reading material |
| jesse | MIT | 3.7.7, 2026-12-18 | 2026-12-18 | >=3.10 | nothing needed |
| backtesting.py | AGPL-3.0 | 0.6.6, 2026-07-22 | 2026-08-05 | >=3.9 | no |
| qlib | MIT | 0.9.8, 2026-10-08 (PyPI: 0.9.7) | 2026-12-07 | >=3.8 | ML workflow ideas; not crypto specific |
| LEAN | Apache-2.0 | rolling | 2026-12-23 | C# | not evaluated |
| ccxt | MIT | 4.5.98, 2026-12-17 | 2026-12-23 | >=3.10 | **reuse**: CEX connector |
| ib_async | BSD-2 | 3.1.0, 2026-12-07 | 2026-12-15 | >=3.11 | **reuse**: IBKR connector |
| cvxportfolio | GPL-3.0 | not checked | 2026-04-27 | not checked | no copy |
| backtrader | GPL-3.0 | not checked | 2024-08-19 | not checked | no; inactive |

- LGPL allows import as a dependency; copying its code into an MIT package does not work. GPL and AGPL: neither import
  nor copy in the distributed package; a separate process or files is the clean way. MIT, BSD, Apache: copying is
  possible with the notice (and `NOTICE` for Apache). `commodities_quant` is MIT.
- NautilusTrader already has funding settlement from `FundingRateUpdate`, margin liquidation, L2 queue tracking, and
  stable Binance, Hyperliquid and IBKR adapters, with the same strategy code live **[P]**. The honest alternative is to
  adopt it as **the** event engine. Against it: Python 3.12, a large Rust binary, breaking changes between releases as
  its own README says, and our need for one small ledger that is testable next to the panel engine.

## 3. Claims and requirement rows covered

| Row | Claim | Verdict | Evidence |
|---|---|---|---|
| B2 | 365 days for annualisation | confirmed | 24/7 bars; 0.831 factor [D] |
| C9 | 24/7 versus session calendars is a trap | confirmed | hourly and weekend volume [M] |
| C9 | margin and funding costs matter | confirmed | per-symbol intervals, fees, mark lows [P] [M] |
| C9 | roll is a trap | partly | true for dated futures; perpetuals do not roll |
| C9 | CPCV and DSR against data snooping | unverifiable | not researched here; the sister repo has DSR, not CPCV |
| C3 | CME gap | partly | 24/7 since about 2026-05-29, so historical [S] |
| A3 | funding arbitrage, cash-and-carry | partly | cost side only: ADL can remove the hedge leg [P] |
| A8 | counterparty risk | confirmed | FTX, venue-local depeg, outages [M] [3P] |
| C8 | execution layer with no-trade zone | unverifiable | benefit not tested here; `buffer` exists, needs scan mode |
| A5 | RL for slippage, fill probability | unverifiable | no out-of-sample evidence searched; RL is left out of v1 |
| task | square-root law holds in bitcoin | partly | yes on MtGox; not on Hyperliquid 2025-26 [P] |
| common default, not in the list | funding every 8 hours | wrong | 1 h, 4 h and 8 h, and it changes [M] |

Alpha claims in A1 to C7 are outside this file and were not tested here.

## 4. Recommendation

**v1**

| Item | Method | Data | Free |
|---|---|---|---|
| Ledger | 2.2, per currency, every term stored | none | yes |
| Panel engine | weight recursion plus scan mode, on `xp` | klines, funding, mark | yes, Binance archive |
| Funding events | snapped stamps, venue price rule | funding history + mark | yes, Binance and Hyperliquid |
| Event simulator | bars and trades, through-fill, participation cap | klines, aggTrades | yes |
| Liquidation | mark-based, tiers, cross and isolated | markPriceKlines, tiers | klines yes; tiers to check |
| Costs | fee table with dates, spread, pluggable impact | bookTicker, volume | yes |
| Universe safety | listing spells, volume > 0, delisting return | archive of dead symbols | yes |
| Stress pack | table 2.7, plus ADL, outage and depeg hooks | klines | yes |
| Execution | TWAP, POV, VWAP slicer; Almgren-Chriss; TCA | trailing volume curve | yes |
| Statistics | `periods_per_year`, block floor, CPCV | none | yes |

**Later**: L2 queue simulation (needs recorded depth: record it from day one, `bookDepth` daily files are a coarse
start); NautilusTrader and hftbacktest adapters; options margin; impact calibrated on own fills; portfolio margin.

**Leave out**: L3 simulation; ADL prediction; an RL execution agent (no simulator we could trust to train it); own
exchange connectors where `ccxt` works; colocated or sub-second market making claims.

**Python version**: `ib_async` 3.1.0 and hftbacktest need 3.11, NautilusTrader needs 3.12. With `requires-python >=
3.10` the IBKR extra must pin an older `ib_async` or carry an environment marker. Raising the floor to 3.11 is
simpler: decide now. Detail [V]: `ib_async` 2.1.0 (2025-12-08) is the last release for Python 3.10, and 2.2.0 to 3.1.0
all date from December 2026. So with `ib_async>=2.1` an installer picks 2.1.0 on 3.10 and 3.x on 3.11, two **major**
versions of the API to support at once. That is the real cost of a 3.10 floor. hftbacktest also pins `numpy<2.3` and
`numba~=0.61`.

## 5. Tests with a planted answer

1. **Cross-engine**: random weights, 3 funding stamps per row, borrow, fees, no liquidation: equal equity to 1e-12.
2. **Ledger identity**: `E_T - E_0` equals the sum of all stored terms to 1e-12, also with inverse legs and a depeg.
3. **Synthetic dollar**: 1x inverse short with coin collateral: USD equity constant for any path, before funding.
4. **Constant funding**: flat price, rate `f`, `K` stamps: a long of weight 1 not rebalanced loses exactly `K*f`.
5. **Boundary**: a position opened at 00:00 pays nothing at 00:00; closed at 00:00 it pays. Stamps jittered by +82 ms
   **and by +15 min** must give the same result as clean stamps, with a flag for the second; a missing hour is flagged
   [V]. An interval change from 8 h to 1 h inside the sample must be handled.
6. **Liquidation**: `q=2, P0=50,000, W=10,000, mm=0.005`: long 45,226.1307, short 54,726.3682. Inverse `Q=100,000,
   P0=50,000, W=0.5`: long 40,200, short 66,333.33. A last-price wick without a mark wick must not liquidate.
7. **Almgren-Chriss Table 1**: `X=1e6, T=N=5, sigma=0.95, eps=0.0625, gamma=2.5e-7, eta=2.5e-6, lambda=1e-6`. The paper
   gives kappa about 0.6 per day and T/theta about 3. Our exact values: kappa 0.607076; holdings 541,955.6, 289,854.2,
   147,897.5, 62,141.8, 0; E = 911,227; sd = 603,431. TWAP: E = 662,500; sd = 1,040,673. A direct solve of the
   quadratic problem gave the same holdings **[D]**.
8. **Impact**: simulate `sigma*Y*phi**delta` plus noise; the calibration recovers `Y` and `delta` within its interval.
9. **Delisting**: a coin that dies with -100 %: the equal-weight return includes it; dropping it must raise the return.
10. **Zero-volume tail**: append flat bars with volume 0: positions, volatility and universe must not change.
11. **No look-ahead**: change all data after `t`; the decisions up to `t` stay bit-identical.
12. **Noise**: random signals must have a net Sharpe below zero by the cost drag, and a DSR that does not reject.

## 6. Sources

Opened:
- Donier, Bonart, <https://arxiv.org/pdf/1412.4503>: square-root law on MtGox, period, Y, fees.
- Barone, Lillo, <https://arxiv.org/pdf/2606.15715>: Hyperliquid impact fits, TWAP mechanics.
- Sato, Kanazawa, <https://arxiv.org/pdf/2411.13965> and Bouchaud et al., <https://arxiv.org/pdf/2610.10053>: abstracts.
- Chitra, <https://arxiv.org/pdf/2512.01112>: v3, ADL size and overshoot, trilemma.
- Hansen et al., <https://arxiv.org/pdf/2109.12142>: periodicity of volume and volatility.
- Almgren, Chriss, <https://www.smallake.kr/wp-content/uploads/2016/03/optliq.pdf>: December 2000 text, Table 1.
- Ammann et al., <https://alexandria.unisg.ch/handle/20.500.14171/108037>: abstract, survivorship bias.
- Lim, <https://journals.lincoln.ac.nz/index.php/JFDA/article/view/1395>: abstract, spread and depth.
- Binance FAQ, base `https://www.binance.com/en/support/faq/`: `360033544231` fees, `360033525031` funding,
  `360033525071` mark price, `360033525471` ADL, `dd60dfbf654d4055aa6b217ea6d5ddba` delisting.
- Hyperliquid docs, base `https://hyperliquid.gitbook.io/hyperliquid-docs/trading/`: `fees`, `funding`, `liquidations`,
  `auto-deleveraging`.
- Kraken, <https://www.kraken.com/pro/fees> and <https://docs.kraken.com/api/docs/guides/spot-errors>: fees, modes.
- NautilusTrader docs (`docs/concepts/backtesting/`), hftbacktest source and `order_fill.rst` (through Context7 and
  GitHub), freqtrade `docs/backtesting.md`, vectorbt `LICENSE.md`: engine defaults and licence.
- The Block, <https://www.theblock.co/post/58675/>: March 2020 outages. The Next Web,
  <https://thenextweb.com/news/aws-northern-virginia-cooling-outage-coinbase>: AWS outages.

Measured, public and without a key: Binance `data-api`, `fapi`, `data.binance.vision`; Bitstamp OHLC; Deribit, OKX,
Bybit, Hyperliquid, Kraken and Bitfinex metadata; GitHub and PyPI.

Snippet only, not opened: IBKR commissions and order types, CME 24/7 launch and fees, Deribit funding rules, Bybit and
OKX fees, liquidation totals, the Binance USD 283M compensation.

## 7. Open points

1. IBKR: crypto order types, algos, commissions and API limits: pages returned 403. Confirm by hand.
2. Coinbase, Bybit and OKX swap fees, Binance spot fees and VIP tables: could not verify.
3. Deribit: delivery fee; option fee cap from an official page (support site returns 403).
4. Bybit: funding notional price. Bybit and OKX: ADL ranking and close price.
5. CME 24/7: trade date and settlement of weekend trades; start and pauses from an opened page (403 or no answer).
6. History of maintenance-margin tiers: no free point-in-time source is known to us, and we did not search in depth.
   Today's tiers applied backwards are a look-ahead assumption that must be labelled.
7. Insurance fund use in October 2025 on Binance: not found.
8. Impact on Binance or CME in 2025-26: one search found no public metaorder study; Hyperliquid is
   the only modern evidence here.
9. Decisions for the lead: Python floor 3.11; own event simulator or NautilusTrader as the event engine.

## 8. Verification (2026-12-24)

Second reader, adversarial: own ledger and solver, public endpoints queried again without a key, papers and pages opened
again.

**Changed**

| Where | Before | Now |
|---|---|---|
| 2.2, 5 | Hyperliquid stamps up to 82 ms late, snap to the minute | up to 24 min late, gaps; snap to schedule |
| 2.3 | OKX notional not checked, Deribit [S] | OKX mark, Deribit rule read on its own site |
| 2.3 | IBKR range 0.12 to 0.18 % | three volume steps, still snippet only |
| 2.8 | CME start "around" 29 May | that date, with the remaining pauses, still snippet only |
| 4 | pin or marker needed for `ib_async` | last 3.10 release is 2.1.0; the issue is two major versions |
| 2.11 | qlib 0.9.8 | GitHub only, PyPI has 0.9.7 |

**Confirmed, and how**

- Weight recursion against an independent ledger, same-close and next-open fills. An inverse long with coin collateral:
  USD change equals collateral change plus `Q*r`. Maker or taker inequality and the shortfall split: derived again.
- Almgren-Chriss example: kappa, holdings, E and sd for the optimum and for TWAP, all digits. Liquidation prices, both
  kinds. The impact table and the fits; Donier-Bonart period, Y, fee and spread; Barone-Lillo counts and normalisation.
- Crash table of 2025-10-10: last, mark and index lows and times of all six perpetuals, and the four spot prints. Stress
  table: every cell, from hourly bars.
- Hyperliquid fees, liquidation, ADL ranking and price; Binance ADL ranking, bankruptcy price, mark price and delisting
  rules; Kraken spot and futures base tiers; Chitra v3 figures; Deribit perpetual fees.
- Versions and Python floors on PyPI; licences of NautilusTrader, vectorbt, hftbacktest, `ib_async`,
  `commodities_quant`; `prob_fill_on_limit = 1.0` by default (docs through Context7); freqtrade's fill rule.
- Constants and line numbers in `commodities_quant`; it has CSCV and no CPCV.

**Not checked again:** the hourly volume curve and weekend shares; stablecoin lows, LUNA, UST and FTT paths; zero-volume
bars after delisting; daily returns of 2026; spreads; borrow data sources; last-commit dates (GitHub API limit reached);
Hansen et al. and Ammann et al. beyond the abstract; outage reports; Kraken margin levels; the Binance fee page.

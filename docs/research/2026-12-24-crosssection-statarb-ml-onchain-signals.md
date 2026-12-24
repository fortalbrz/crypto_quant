# Cross-section, statistical arbitrage, regimes, on-chain signals and ML at daily / hourly horizon

Date: 2026-12-24. Rows covered: A6, A7, B4 (plus C7, C9 where they touch regimes and CPCV). Design stage, no code.

Every number carries a tag: **[paper]** read in the paper; **[abstract]** only the abstract was read; **[blog]**
unreviewed web study; **[computed]** computed here on 2026-12-24 from public data or a simulation (method stated);
**[probe]** seen in a live unauthenticated API answer today. Weekly returns are simple, annualised with 52 weeks.

## 1. Verdict

1. Row B4 is right about the factor list and wrong if read as "these work". Post-2020 the best supported one is
   **1-2 week cross-sectional momentum** in coins above about $100M; its Sharpe depends heavily on the design.
2. **There is no size premium to harvest**: with breakpoints at $100M large beat small, but t is only -1.73 since
   2020-08; the sign is significant in 2025-26 alone (t -2.72). Sorting only coins >= $100M gives the same picture
   (2.2). The published size premium leans on coins too small to trade.
3. Of 43 characteristic spreads tested on 2020-08 to 2026-11, **one** survives a Holm correction gross of cost, none
   with a one-day lag [computed]. Factors must ship as *measurements with uncertainty*, not as alphas.
4. **Market-neutral stat-arb is contested net of cost**: of three sources opened, one paper reports net Sharpe 0.97,
   one paper on a near-identical method is clearly negative, one blog audit is negative. Build it as a research tool.
5. **HMM switching between trend and reversion (A6): no net-of-cost crypto evidence found.** Use regimes for exposure.
6. **On-chain (A7): the claimed 1-7 day horizon is unverified.** Published predictability is at hours, with R2 below
   0.5 %, on data whose history is relabelled. Free exchange flows cover BTC and ETH only and are not point in time.
7. ML adds little over a few simple characteristics; ridge first, trees as a challenger.
8. **CPCV is the one missing validation tool**; formulas, invariants and example values are in section 2.9.

## 2. Findings

### 2.1 The published factor models

**Liu, Tsyvinski, Wu (LTW)**, 2019 working paper read here; the Journal of Finance 2022 version was not opened.
- Sample 2014-2018, 1,707 coins, market cap >= $1M, value weights, 52-week calendar (Jan 1-7 = week 1) [paper].
- Weekly long-short quintile returns [paper]: market cap 3.4 % (small minus big); momentum 2.7 / 3.3 / 4.1 / 2.5 % for
  1 / 2 / 3 / 4 weeks; dollar volume 3.2 % (low minus high).
- CSMB and CMOM: 30 / 40 / 30 % groups, value weighted; CMOM on the 3-week return [paper]. Open Crypto Pricing
  describes the published version's CMOM as a size x momentum double sort: the two versions are not the same factor.
- Momentum is in larger coins: 0.6 % per week (not significant) below the median cap, 4.2 % above it [paper].

**Borri, Liu, Tsyvinski, Wu**, review, v4 2026-03: C-4 model = market, size, 2-week momentum, value (price / new
addresses). CoinGecko with 29,230 inactive coins included, to 2025-09. High-minus-low quintile, weekly [paper]:

| Sort | Full sample | Post-2020 |
|---|---|---|
| Market cap (5-1; negative = small wins) | -2.3 % (t -2.66) | -0.9 % (t -1.69) |
| 2-week return | +2.6 % (t 3.89) | +2.1 % (t 3.70) |
| Price / new addresses (negative = cheap wins) | -3.5 % (t -3.50) | -2.3 % (t -2.32) |

The same paper states that 12- and 24-week momentum, volatility, volume and beta do not earn significant spreads
post-2020. We saw no cost adjustment in these tables. Size here includes micro-caps down to $1M; see 2.2.

**Cong, Karolyi, Tang, Zhao** (C-5: market, size, momentum, value, network): momentum only in the largest caps,
**reversal in the other size groups**, value and network-adoption premia [abstract and parts of the paper].

**CTREND** (Fieberg et al., JFQA): elastic-net combination of technical indicators, weekly, 2015-04 to 2022-05.
Long-short 3.87 % gross, 2.90 % net at 30 bp (long) / 40 bp (short), turnover 68 % per week, break-even 1.41 %.
Largest 100 coins: 3.40 % gross, 2.45 % net, break-even 1.25 % [paper]. No evidence after 2022-05 was opened.

**Design sensitivity**: 43 sorts x 20,736 designs; the spread between designs exceeds the statistical standard error;
reducing the weight of the smallest coins reduces it; size and momentum called robust [abstract].

### 2.2 Out of sample to December 2026

Source: Open Crypto Pricing (Stoeckl, Pukrop; CC BY 4.0; updated weekly; delisted coins kept). Standard: ISO week,
cap >= $1M, terciles with breakpoints from coins >= $100M, value weights, 2-week momentum, no cost. **All coins >= $1M
are assigned to the terciles**; only the breakpoints use the $100M set, so the small leg still holds coins below $100M.
Table [computed]: mean per week / Newey-West t (4 lags) / annualised Sharpe.

| Series (CoinGecko) | 2020-08 to 2026-12 | 2023-2024 | 2025-2026 |
|---|---|---|---|
| CMKT | 0.64 % / 1.24 / 0.55 | 1.49 % / 2.04 / 1.52 | -0.65 % / -0.90 / -0.72 |
| CSIZE, breakpoints >= $100M | -0.61 % / -1.73 / -0.91 | -0.62 % / -1.46 / -1.23 | -1.12 % / -2.72 / -2.17 |
| CSIZE, all-coin breakpoints | -0.23 % / -0.54 / -0.33 | -0.18 % / -0.34 / -0.32 | -1.60 % / -3.96 / -3.29 |
| CMOM, breakpoints >= $100M | 1.23 % / 3.24 / 1.28 | 0.92 % / 2.81 / 1.42 | 0.71 % / 1.32 / 0.88 |
| CMOM, "LTW exact", all coins | 0.23 % / 0.76 / 0.29 | 0.08 % / 0.18 / 0.13 | 0.58 % / 1.18 / 0.84 |
| CMOM, "LTW exact", >= $100M | 0.64 % / 1.95 / 0.79 | 0.06 % / 0.12 / 0.09 | 0.77 % / 1.30 / 0.94 |

- **Calendar luck** [computed]: the same standard CMOM from 2020-08 has Sharpe 1.28 for weeks closing on Sunday and
  2.17 for Thursday; over 8 calendars and lags of 0 / 1 day the range is 1.22 to 2.17.
- **Weighting** [computed, their 2018+ multiverse, median Sharpe]: CMOM value-weighted 1.10, equal-weighted -0.53.
  5-95 % range over all designs -3.55 to 1.54; for value weights, cap >= $1M and investable breakpoints 0.55 to 1.73.
- The standard itself was chosen among 249,024 designs, so its Sharpe carries selection bias.
- **Cost** [computed, assumption: CTREND's 68-69 % turnover applies to CMOM; that figure is one-way per leg, so the
  charge is `2 x turnover x (c_long + c_short)`, which reproduces CTREND's own net return and break-even]: at 10 bp per
  side net 0.95 % per week (t 2.51); at 20 bp 0.67 % (t 1.78); at 30 / 40 bp 0.26 % (t 0.68). Break-even about 44 bp per
  side. Funding on the short leg and coins that cannot be shorted are not included.
- **Other characteristics** [computed on their quintile portfolios >= $100M, 2020-08 to 2026-11, high minus low, gross].
  Nominal |t| > 1.96 in 18 of 43; Holm 5 % leaves only the 1-week return (1.50 %, t 3.49); with a 1-day lag none.
  The spreads are near-duplicates: effective number of tests 7.8 of 43 by `(sum l)^2 / sum l^2` of their correlation
  eigenvalues, so Holm on 43 is conservative.
- **The one survivor faded** [computed]: the 1-week return spread is 0.19 % (t 0.26) in 2025-26; the 2-week one 1.13 %
  (t 1.74). Cap sorted only among coins >= $100M (our reading of the file
  label `inv100m`; about 50 coins per quintile), large minus small: 0.63 % (t 1.55) since 2020-08, 1.44 % (t 2.84) in
  2025-26.

| Characteristic | Mean / t, 2020-08 to 2026-11 | Reading |
|---|---|---|
| 1 / 2 / 3 / 4-week return | 1.50 / 1.26 / 1.26 / 0.94 %, t 3.49 / 2.80 / 2.77 / 2.41 | continuation, not reversal |
| 8, 16, 50, 100-week return | 0.25 / 0.34 / -0.20 / -0.21 %, abs(t) < 0.8 | nothing |
| Idiosyncratic volatility 30 d | -1.27 %, t -2.36 | low-vol sign |
| Max daily return 30 d | -1.04 %, t -2.08 | equity sign; opposite to the paper below |
| Amihud illiquidity 7 d / 30 d | -0.74 / -0.64 %, t -2.55 / -2.04 | **no** illiquidity premium |
| Volume shock 30 d | 1.00 %, t 2.36 | attention |
| Beta 30 d | -0.98 %, t -1.74 | weak low-beta |

### 2.3 Factor definitions to implement

`i` coin, `t` decision time (UTC close), all inputs known at `t`, holding from `t+1`; `P` close, `M` circulating cap.
- Momentum: `r(i,t,J) = P(t) / P(t-J) - 1`, `J` in {7, 14, 21, 28} days. Default 14 (Borri et al.). `skip` default 0;
  Grobys et al. skip one day. Risk-adjusted: divide by the trailing daily volatility over `J`; no source tested it.
- Size: `-ln M(i,t)`. Keep as an attribution factor; do not promise a premium.
- Value: `ln(M / new addresses)`, `ln(M / active addresses)`, `ln(M / annualised fees)`. Only the first has the C-4
  evidence, and new addresses are not in the free Coin Metrics list for BTC [probe]. Cap / fees: **no test opened**.
- Carry: `C(i,t) = -sum of funding rates settled in (t-7d, t]`, summed per day because settlement cadence differs by
  coin. P&L of a perp book: `sum_i w_i r_i - sum_i w_i f_i` (a long pays positive funding).
- Low vol: `-stdev` of 30 daily returns. MAX: mean of the `n` largest daily returns in 30 days, `n` = 1. Skewness:
  third standardised moment over the same window (noisy at 30 points).
- Amihud: `mean(abs(r_d) / dollar volume_d)`. Use it as a filter and a cost proxy, not as a premium.
- Positioning: `OI_usd / M`; `dOI = ln(OI_coin(t) / OI_coin(t-J))` in **coin units** (USD units embed the return).
  No cross-sectional evidence was found: exploratory.
- Supply inflation: `ln(S(t) / S(t-J))` of circulating supply, plus scheduled unlock / supply when known in advance.
- Score: winsorised cross-sectional z-score or rank in [-0.5, 0.5], averaged, then smoothed. The reference `cs_rank`
  and `risk_adjust` already cover the last step.

### 2.4 What each factor's evidence is worth

- **Carry.** The BTC cash-and-carry had Sharpe 6.45 over 2020-08 to 2025-05, 4.06 from 2024, negative in 2025 [paper].
  In crypto futures 2017-2021 the basis was the strongest cross-sectional signal, momentum not statistically
  powerful, significance vanishing at the monthly frequency [abstract]. The dollar-neutral funding sort on 30 Binance
  perps 2023-2026: in-sample Sharpe 0.71, walk-forward 0.39, drawdown -35 %, PBO 0.81, and funding does not predict
  price (rank IC -0.005, t -0.89) [blog; one author, survivor universe, spot returns used for perps].
- **Reversal.** Bianchi, Babiak, Dickerson, daily, 2017-03 to 2022-03: sits in pairs with low volume shock. Net of
  20 / 30 bp (table note; the text of the same paper says 30 / 40): low-volume equal-weighted 0.73 % per day,
  **value-weighted 0.125 % and not significant** [paper]. At 15 minutes, 90 % of 183 Binance pairs show it but the gross
  edge peaks near 1.3 bp against a 5 bp cheapest round trip [paper, 2026].
- **MAX.** Weekly 3.03 % *positive* high-minus-low decile spread [abstract]; negative in the investable set above.
  The sign depends on universe and period, so do not hard-code it.
- **Time-series momentum.** Long-only market timing, 28-day look-back, 5-day holding: Sharpe 1.51 against 0.84 for the
  market to 2023-08; shorting the market after falls loses in most cases. Look-backs chosen in sample [paper].
- **Unlocks.** Keyrock: about 16,000 events in 40 tokens, 90 % with negative pressure, starting 30 days before
  [vendor study]. No control sample beyond ETH-relative prices, overlapping monthly events, no trading cost.
- **Open interest quality.** Over whole 2023 sample periods the total variation of reported OI exceeded traded volume on
  ByBit and OKX, which is impossible for consistent data. **At daily, hourly and minute resolution nearly every venue
  violates it, Binance included**; BTC perpetuals only [paper]. So `sum abs(dOI) <= volume` (same units) is a quality
  **score per venue and period**, not a rejection rule: as a filter it would drop the main free source.

### 2.5 Momentum crashes

- Top-30 coins, equal weight, 30-day formation, one-day skip, weekly, 2016-2023: mean 0.90 % per week, insignificant,
  one week at **-255 %**; density exponent 2.87 (equal-weighted) and 2.45
  (value-weighted), so the authors call the variance undefined. This is the **density** convention (variance needs an
  exponent above 3); the usual tail index is one lower, about 1.9 and 1.4. Volatility
  scaling helps the equal-weighted book (alpha 0.76 to 1.69 % per week) but not the value-weighted one, whose scaled
  mean stays **significantly negative** (t -2.71 to -3.50) [paper].
- Scaling (their eq.): `w_t = c / s_t`, `s_t = sqrt( (1/j) sum_{k=1..j} r_{t-k}^2 )`, `j` in {4, 8, 12} weeks. Strictly
  lagged; choose `c` ex ante (matching full-sample volatility is look-ahead).
- Han, Kang, Ryu: with 15 bp cost and daily marking, 5 of 21 cross-sectional momentum portfolios are **liquidated**,
  profit comes from the long leg, the short leg loses; ten have mean t > 2 but only three have mean *log* return
  t > 2 [paper]. Consequence: mark daily (or finer), stop at equity <= maintenance margin, report log growth.

### 2.6 Liquidity filters, delisting, universe

- Survivorship and delisting bias, 3,904 coins, 2014-2021: 0.93 % a year value-weighted, **62.19 % equal-weighted**;
  the size premium is overstated by 50 % in survivors [abstract, Ammann et al.].
- Open Crypto Pricing needs a complete run of daily returns in the week. A coin that dies mid-week therefore drops out
  and its last loss is not booked (our inference; its page states no delisting-return rule).
- **Delisting return is an explicit parameter.** After the last trade apply `d` to the held weight; report `d` in
  {0, -30 %, -100 %} for spot (scenario values, no source). For a perp use the venue's settlement price. NaN is wrong.
- Filters are point in time: median daily volume over 30 days, minimum age, exclusion of pegged, wrapped and staked
  tokens, and a cap ceiling (coin-days above Bitcoin's cap are errors: one bad supply figure destroys the market
  factor). OCP's return filter: a daily return >= 300 % with a two-day return < 50 % is set to missing, so is anything
  above 1,000 %. Keep the raw value and a flag: the filter uses the next day, so it is for **cleaning history only**
  and must not feed a live signal.

### 2.7 Residual and pair reversion

**Avellaneda-Lee** (equities; net Sharpe 1.44 for PCA in 1997-2007, 0.9 in 2003-2007 [paper]):
1. Correlation matrix of standardised returns, `m` eigenportfolios with weights `v_ij / sigma_i` (15 factors or 55 % of
   variance; 60-day regression window) [paper].
2. Regress each return on the factor returns, cumulate residuals `X_k = sum_{j<=k} e_j`; so `X_60 = 0` by construction.
3. AR(1) `X_{n+1} = a + b X_n + z`: `kappa = -ln(b) D`, `m = a / (1 - b)`, `sigma_eq = sqrt(var(z) / (1 - b^2))`,
   `s = -m / sigma_eq`, with `m` centred by its cross-sectional mean. `D` = 252 in the paper, **365 here (our change)**.
   Checked on a simulated OU: kappa 30.1 for 30, sigma_eq 0.0772 for 0.0775 [computed].
4. Open long at `s < -1.25`, short at `s > 1.25`; close long at `s > -0.50`, close short at `s < 0.75`; trade only if
   `kappa > 252/30` (`b < 0.9672`) [paper].

**The paper's reversion filter does not test reversion** [computed]. For a pure random walk, demeaned so that
`X_60 = 0`, the median fitted `b` is 0.88 and **98.5 % pass** `b < 0.9672`. The 5 % critical value of `b` is 0.719 for
60 rows (half-life 2.1), 0.807 for 90, 0.853 for 120, 0.901 for 180. Use a simulated null, not the kappa rule.

Crypto evidence, contradictory:
- Copula / cointegration pairs, ten Binance perps, hourly, 2021-2023: Sharpe -2.64 to -3.67 at 8 bp round trip; the
  best variant is still -1.88 at 4 bp and -3.40 at 12 bp [paper, 2026]. The paper gives its baseline as 8 bp in one
  place and 12 bp (with spread) in another, and its text and tables disagree on the overlay return: weak on detail.
- Daily PCA residual, 30 coins, 2023-2026: gross Sharpe -0.06, net -0.58 at 5 bp; the hourly "edge" grows as
  liquidity falls (stale prices); 210 in-sample cointegrated pairs lose out of sample even gross [blog].
- Tadi, Witzany, copula on cointegrated pairs, 20 Binance perps, hourly, 2021-01 to 2023-01, 3-week formation and 1-week
  trading: Sharpe 0.97 at the best of three thresholds, falling to 0.48 (Engle-Granger) and 0.93 to 0.16 (KSS), after
  commissions of 12-48 % of gross P&L [paper]. We saw no slippage term, and only 176-254 transactions.
- Multiple testing: 30 coins give 435 pairs, so a 5 % test yields about 22 false pairs. Apply `adjust_pvalues`.

### 2.8 Regimes

- The reference has a Gaussian HMM (fit on the first window, forward filter only) and a CUSUM. Keep both.
- **Add the statistical jump model** [paper, Shu, Yu, Mulvey 2024]:
  `min over theta, s of sum_{t=0..T-1} l(x_t, theta_{s_t}) + lambda sum_{t=1..T-1} 1{s_{t-1} != s_t}`,
  `l(x, theta) = 0.5 ||x - theta||^2` on standardised features. Fit by alternating state means and a dynamic programme,
  ten starts, keep the lowest objective.
- Online state (no look-ahead, parameters fixed):
  `V_t(k) = l(x_t, theta_k) + min( V_{t-1}(k), min_j V_{t-1}(j) + lambda )`, state `argmin_k V_t(k)`.
  This equals the last state of the optimal path through `t`.
- Their defaults, equities: downside deviation (half-life 10 days), Sortino (20 and 60), 3,000-day window, refit every
  6 months, `lambda` re-chosen monthly by Sharpe net of 10 bp with a one-day delay; `lambda` 50-100 gives under one
  switch a year. **Few coins have 3,000 days of history**: shorter windows would be our choice.
- HMM smoothing in the same paper: a trailing mean of the online state above 0.5 (median filter). It adds delay.
- Cortese, Kolm, Lindstrom: three states describe large-coin returns best [abstract]; in sample, not a trading test.
- Traps: smoothed (two-sided) probabilities; relabelling of states between refits; standardising on the full sample.

### 2.9 Validation: CPCV, exact

What exists in `commodities_quant.validation`: PSR, MinTRL, DSR, p-value adjusters, HLZ haircut, Reality Check / SPA,
bootstrap CI, PBO (CSCV), `purged_kfold`, `walk_forward`. **CPCV is missing.** The book (Lopez de Prado 2018) was not
opened; the formulas are supported by the skfolio source and by the counting argument below.

Rows `0..T-1`, `N` contiguous groups `G_j = [a_j, b_j]`, `k` test groups per split, label horizon `h`, embargo `e`:
- Splits: `S = C(N, k)`. Paths: `phi = (k / N) C(N, k) = C(N-1, k-1)`. Reason: the splits test `k C(N, k)` groups in
  total, each of the `N` groups equally often, and one path needs each group once.
- Train rows of split `c`: all rows outside the union over `j in c` of `[a_j - h, b_j + h + e]`. This is the existing
  `purged_kfold` rule applied per test group; with `k = 1` it must return the same splits (checked [computed]).
- Path assembly: enumerate splits lexicographically; the `p`-th split (from 0) that tests group `j` supplies the
  forecast of group `j` in path `p`. Every path is then a full out-of-sample series of `T` rows.
- Train share before purging `1 - k/N`; each contiguous test block costs at most `2h + e` further rows.
- Turnover and cost are computed on the **assembled** path, including the position change at group borders.

| N, k | splits | paths | train share |
|---|---|---|---|
| 6, 2 | 15 | 5 | 0.67 |
| 10, 2 | 45 | 9 | 0.80 |
| 10, 8 | 45 | 36 | 0.20 |
| 16, 8 | 12,870 | 6,435 | 0.50 |

Default proposed: `N = 10, k = 2` (45 fits, 9 paths; our choice; skfolio defaults to 10 and 8). `e` at least `h`.

How to read it:
- **Paths are not independent**: they share the realised returns. In a no-skill world (ridge, 5 features, T = 600,
  N = 6, k = 2, 200 worlds) the spread across paths is 0.027 per period while the true sampling error is 0.039
  [computed]. Never feed `phi` as a sample size to a t-test; use the bootstrap on each path.
- A rule with nothing to fit gives identical paths. Return the paths but flag it.
- CPCV trains on the future of most test groups. It measures the stability of a *fitting procedure*; the headline
  number stays walk-forward. One 2026 preprint argues that sufficiency, coverage and causality cannot all hold.
  A comparison reporting CPCV superior on synthetic data (Arian et al. 2024) was seen in search results only.
- **PSR / DSR in crypto**: both use the fourth moment, which does not exist at the tail exponents found in section 2.5.
  Always report the bootstrap interval and the worst week beside them.
- `n_trials` must count every variant tried, calendars and lags included. An effective count such as
  `(sum l)^2 / sum l^2` is a judgement call: print both.

### 2.10 On-chain and flow signals

| Signal | Free source seen today [probe] | Verdict for v1 |
|---|---|---|
| Stablecoin supply | DefiLlama `stablecoincharts/all`, daily from 2017-11, latest values only | snapshot, study later |
| Exchange net flow | Coin Metrics community, BTC and ETH only, daily | snapshot, study later |
| Lending utilisation | `yields.llama.fi/chartLendBorrow/{pool}`, supply and borrow, from 2023-02 | descriptive |
| New / active addresses | new: not in the free BTC list; active: 138 assets | value study later |
| Tracked wallets | none; labels are proprietary and assigned after the fact | leave out |

- Stablecoin supply: 565 issuances, 2019-04 to 2020-03: the market falls in the week before, abnormal returns are
  positive in the 24 h before and after, issuance size does not matter [abstract].
  That fits issuance *responding* to demand.
- Exchange flow, 2017-12 to 2023-01, 1 to 6 h: USDT inflow predicts BTC at 1-2 h (t about 4 at 1 h) with adjusted R2
  0.000 to 0.003; ETH inflow predicts ETH negatively at every interval; BTC inflow predicts BTC only at 4 h [paper].
- Lending utilisation and tracked wallets: no study found that shows return prediction.
- **Relabelling is look-ahead.** Glassnode documents that exchange metrics change retroactively as clusters and labels
  improve. Its point-in-time variants exist for a limited BTC / ETH / token list and for all metrics only from
  July 2025; `computed_at` is recorded from September 2024. They need an API key; the price was not verified.
- **Measured on the free source** [probe]: for days since 2024-01, 77 % of BTC and 92 % of ETH `FlowInExNtv` rows carry
  a status time more than 7 days after the day they describe, and **every** row since 2024-01 has status `flash`, so the
  status never signals a final value. The likely
  reading is recomputation long after the fact; how much the values moved cannot be seen, only the last one is served.
- Delay after the UTC day ends [probe, repeated]: BTC since June 2026 median 2.2 h, 90 % within 3.4 h, but **10 of 206
  days took more than 24 h, the worst 229 h** (a stall in mid-December). For ETH the delay cannot be read before
  November: old rows were restamped. A fixed one-day lag is therefore not safe; use `first_seen_at` and a staleness
  limit.
- Coin Metrics community data is CC BY-**NC** 4.0: do not commit it to the repository, do not redistribute it.
- DefiLlama marks the free `yields.llama.fi` `/pools` and `/chart/{pool}` as **deprecated, "will shut down soon"**; the
  unlock schedule (`/api/emissions`) is absent from the free documentation; "needs a paid key" is **unsupported** by the
  source opened. `chartLendBorrow` answers today but is not in the free docs.

### 2.11 Machine learning

- Cakici et al.: all models earn economic gains, **complexity adds little**; price, past alpha, illiquidity and
  momentum carry it; profits survive cost for most models but come from small, illiquid, volatile coins [abstract].
- CTREND (elastic net) is the only ML-type result opened with a cost table and a large-coin subset; it ends 2022-05.
- Borri et al.: a four-factor model with a few higher-order terms captures most of what neural networks do [paper].
- No honest net number for trees or neural networks on liquid coins after 2022 was found. Say so in the notebook.
- Metrics: `R2_oos = 1 - sum (r - f)^2 / sum r^2` (zero benchmark, as the reference `ml.py`), rank IC per date with a
  Newey-West t over dates (never pooled over coins), quintile spread net of cost, turnover, large-coin subset.
- Traps: features ranked with coins listed later; target scaled with future volatility; hyper-parameters chosen on the
  test paths; overlapping `h`-day labels without purging; hourly bars of illiquid coins (stale prices).

## 3. Claims

| Row | Claim | Verdict | Source |
|---|---|---|---|
| A6 | Cross-sectional momentum in baskets works | partly | S1, S2, S4, computed on S3: gross yes, design dependent |
| A6 | Cross-sectional reversal in baskets works | partly | S8, S9: small or illiquid pairs, or below cost |
| A6 | HMM switching trend / reversion adds value | unverifiable | no net-of-cost crypto test found |
| A6 | Pairs / residual stat-arb is profitable net | partly | S13 yes (0.97); S11 paper and S12 blog no |
| A7 | Stablecoin mint / burn predicts returns | partly | S15: +-24 h, size irrelevant; causality disputed |
| A7 | Exchange net flow predicts returns | partly | S14: hours, tiny R2, relabelled data |
| A7 | Lending utilisation predicts returns | unverifiable | nothing found |
| A7 | Tracked wallets predict returns | unverifiable | nothing found; label look-ahead |
| A7 | Horizon is 1-7 days | unverifiable | evidence opened is at 1-6 h and +-24 h |
| B4 | Risk-adjusted momentum | partly | raw momentum supported; the adjustment itself untested |
| B4 | Size premium | not supported since 2020 | computed on S3: sign negative, t -1.73; S2 all coins t -1.69 |
| B4 | Value as cap / fees | unverifiable | S2 supports cap / new addresses, not fees |
| B4 | Carry (funding) in the cross-section | partly | S10 abstract, S12 blog |
| B4 | Positioning (open interest) | unverifiable | S16 only shows OI data can be wrong |
| B4 | Supply inflation / unlocks | unverifiable | only S17, a vendor event study without cost or significance |
| B4 | Trend overlay | partly | S5: long / flat to 2023-08; shorting falls loses |
| B4 | Crisis-volatility overlay | partly | S6: helps equal-weighted momentum; value-weighted stays negative |
| C7 | Smooth regimes by vote or hysteresis | partly | S7, equities: works, a jump penalty does it better |
| C9 | CPCV and DSR as protection from snooping | partly | S18, S19; paths are dependent, not causal |

## 4. Recommendation

**v1**

| Item | Method | Data | Free? |
|---|---|---|---|
| Point-in-time universe | spells, filters, flags, delisting return | listings, OCP, Coin Metrics cap | yes, cap NC |
| Benchmark factors | loader for OCP factors; attribution regression | weekly and daily CSV | yes, CC BY 4.0 |
| Characteristics | momentum, size, low vol, MAX, Amihud, funding carry, OI | klines, funding, OI | yes |
| Portfolio sorts | breakpoints universe, weights, weekday, lag, legs all explicit | from above | yes |
| Design-spread report | Sharpe over calendars x lags x weights x breakpoints, median and range | from above | yes |
| Crash control | lagged volatility scaling, daily marking, liquidation stop | from above | yes |
| CPCV | section 2.9 | any returns | yes |
| Jump model + existing HMM | exposure scaling only | returns | yes |
| Residual reversion (research) | PCA + AR(1) + simulated null + liquidity terciles + cost sweep | klines | yes |
| Ridge baseline | reference `ml.py`, date-wise rank IC, CPCV | from above | yes |
| Snapshot store | append-only `(value, observed_at)`, on-chain | DefiLlama, Coin Metrics | yes, NC licence |

**Later**: cap / active-address and cap / fees value; LightGBM challenger; elastic-net trend factor (CTREND);
stablecoin and exchange-flow studies once own vintages exist; unlock events (needs a paid or hand-made calendar);
three-state sparse jump model with exogenous inputs.

**Leave out**: neural networks at daily horizon (no net gain shown, small sample); tracked-wallet signals (label
look-ahead); a "trend / reversion switch" strategy (no evidence); large-scale cointegration pair scans; any default
that shorts micro-caps (not borrowable, equal-weight results are not tradable).

Binance open interest: REST `openInterestHist` returned 30 daily rows for `limit=500`; the public archive
`data.binance.vision/data/futures/um/daily/metrics/` starts 2020-09-01 for BTCUSDT [probe].

## 5. Tests with a planted answer

1. **CPCV counts**: the four rows of the table in 2.9; every (path, group) cell filled exactly once; no train row in any
   `[a_j - h, b_j + h + e]`; `k = 1` equals `purged_kfold`.
2. **CPCV published indices** (skfolio docstring, T = 12, N = 3, k = 2), reproduced here by the rule of 2.9 (skfolio
   puts the remainder of T / N in the last fold and refuses k = 1, so compare only when N divides T): training rows with
   purge 1: `[9,10,11]`, `[5,6]`, `[0,1,2]`; with embargo 1: `[9,10,11]`, `[5,6,7]`, `[0,1,2,3]`.
3. **CPCV null**: noise features give a mean path Sharpe near 0; a feature equal to the label plus noise is found; a
   leaking label (`h` = 5 with purge 0) inflates it, and purging removes the inflation.
4. **DSR**: annual SR 2.5, 250 days, T = 1250, skew -3, kurtosis 10, variance of annual SR 1/2 gives 0.9004 at N = 100
   and 0.9505 at N = 46; normal returns 0.9505 at N = 88. The text of the paper shows 0.9505 twice and "90 %"; the
   inputs were unreadable in the extracted text and are inferred from these three matches.
5. **PBO**: `C(16, 8) = 12,870`. The paper prints 12,780: a typo, do not copy it into a test.
6. **Sorts**: plant `r(i,t+1) = c z(i,t) + noise`; the spread must recover `c (E[z | top] - E[z | bottom])`. A design
   that peeks at `t+1` must fail a shift test.
7. **Factor replication**: our CMOM built from OCP definitions against their CSV (correlation, tracking error). Target
   level to be set after the first run; their own correlation with LTW is 0.68 (size) and 0.63 (momentum) with LTW's
   week labels, 0.50 and 0.52 with their own.
8. **Delisting**: a coin with weight 0.1 that stops trading and `d = -1` costs exactly 10 % of equity.
9. **Liquidation**: a short in a coin that rises 300 % intraweek and returns must liquidate under daily marking.
10. **OU mapping**: simulated OU recovers kappa, m, sigma_eq; random-walk residuals must be rejected about 95 % of the
    time with the simulated critical values and pass about 98 % of the time under the paper's rule.
11. **Jump model**: `lambda = 0` equals k-means assignment; very large `lambda` gives one state; the online state at `t`
    is unchanged when future rows are appended.
12. **Stale prices**: two coins driven by one factor, one with a price updated with probability 0.3 per bar: reversion
    appears gross and must vanish when execution uses the next *traded* price.
13. **Vintages**: a series revised after the fact must give a different backtest under `as_of` than under latest values.
14. **OI identity**: synthetic trades satisfy `sum abs(dOI) <= volume`; a corrupted series is flagged, not dropped.

## 6. Sources

Opened in full text or in the parts used:
- S1 Liu, Tsyvinski, Wu, 2019 working paper: factor construction, 2014-2018 results.
  <https://cowles.yale.edu/sites/default/files/2022-10/LiuTsyvinskiWu2019%20COMMON%20RISK%20FACTORS.pdf>
- S2 Borri, Liu, Tsyvinski, Wu, arXiv 2510.14435v4: post-2020 factor table, carry decay. <https://arxiv.org/pdf/2510.14435>
- S3 Open Crypto Pricing: data behind every [computed] factor number. <https://opencryptopricing.com/methodology.html>,
  <https://huggingface.co/datasets/sstoeckl/opencryptoassetpricing>
- S4 Fieberg et al., CTREND, JFQA: cost table, large coins, design choices.
  <https://www.cambridge.org/core/services/aop-cambridge-core/content/view/S0022109024000747>
- S5 Han, Kang, Ryu: time-series and cross-sectional momentum with liquidation.
  <https://acfr.aut.ac.nz/__data/assets/pdf_file/0009/918729/Time_Series_and_Cross_Sectional_Momentum_in_the_Cryptocurrency_Market_with_IA.pdf>
- S6 Grobys et al. 2025: momentum crashes. <https://link.springer.com/article/10.1007/s11408-025-00474-9>
- S7 Shu, Yu, Mulvey, arXiv 2402.05272: jump model. <https://arxiv.org/html/2402.05272v3>
- S8 Bianchi, Babiak, Dickerson, Riksbank WP 413: reversal and volume.
  <https://www.riksbank.se/globalassets/media/rapporter/working-papers/2022/no.-413-trading-volume-and-liquidity-provision-in-cryptocurreny-markets.pdf>
- S9 Kitron, Wengrowicz, arXiv 2608.21888: 15-minute reversal below cost. <https://arxiv.org/pdf/2608.21888>
- S11 Copula pairs on Binance perps, QFE 2026: negative net.
  <https://www.aimspress.com/aimspress-data/qfe/2026/2/PDF/QFE-10-02-016.pdf>
- S13 Tadi, Witzany, arXiv 2305.06961. <https://arxiv.org/pdf/2305.06961>
- S14 Chi, Chu, Hao, arXiv 2411.06327: exchange flows. <https://arxiv.org/pdf/2411.06327>
- S16 Giagkiozis, Said, Ledger: OI against volume. <https://ledger.pitt.edu/ojs/ledger/article/download/325/265?inline=1>
- S18 Bailey, Lopez de Prado, deflated Sharpe. <https://www.davidhbailey.com/dhbpapers/deflated-sharpe.pdf>;
  Bailey et al., PBO. <https://www.davidhbailey.com/dhbpapers/backtest-prob.pdf>
- S19 skfolio CPCV source: split and path counts, docstring indices.
  <https://github.com/skfolio/skfolio/blob/main/src/skfolio/model_selection/_combinatorial.py>;
  Li, arXiv 2609.29530: limits of non-causal validation. <https://arxiv.org/pdf/2609.29530>
- Avellaneda, Lee: s-score and thresholds. <https://math.nyu.edu/~avellane/AvellanedaLeeStatArb071008.pdf>
- Cong, Karolyi, Tang, Zhao (2022 draft): C-5.
  <https://acfr.aut.ac.nz/__data/assets/pdf_file/0008/690326/CKTZ_CryptoFactors_0907_RoF-format.pdf>
- Glassnode, point-in-time metrics. <https://docs.glassnode.com/data/point-in-time-metrics>
- Coin Metrics community licence. <https://docs.coinmetrics.io/packages/coin-metrics-community-data>
- DefiLlama free API and deprecations. <https://api-docs.defillama.com/llms-free.txt>

Abstract only:
- S10 Chi, Hao, Hu, Ran 2023, futures factors. <https://ideas.repec.org/a/wly/jfutmk/v43y2023i8p1161-1180.html>
- S15 Stablecoin issuance event study, BRL WP 11.
  <https://www.blockchainresearchlab.org/wp-content/uploads/2020/05/The_Influence_of_Stablecoin_Issuances_on_Cryptocurrency_Markets_BRL_Working_Paper_No_11.pdf>
- Ammann, Burdorf, Liebi, Stoeckl 2022, delisting bias. <https://alexandria.unisg.ch/handle/20.500.14171/108037>
- Cakici et al. 2024, ML. <https://ideas.repec.org/a/eee/finana/v94y2024ics1057521924001765.html>
- Fieberg et al. 2024, non-standard errors. <https://ideas.repec.org/a/eee/finana/v92y2024ics1057521924000383.html>
- MAX effect. <https://link.springer.com/article/10.1186/s40854-021-00291-9>
- Cortese, Kolm, Lindstrom, sparse jump model. <https://link.springer.com/article/10.1007/s42521-023-00085-x>

Blog or vendor, unreviewed:
- S12 Vine 2026, funding cross-section and stat-arb audit. <https://bryanvine.github.io/alpha-research/paper2.html>,
  <https://bryanvine.github.io/alpha-research/paper3.html>
- S17 Keyrock, unlocks. <https://keyrock.com/from-locked-to-liquidity-what-16000-token-unlocks-teach-us/>

Seen only in search results, not relied on: Arian et al. 2024 (CPCV comparison); Griffin and Shams 2020 and Lyons and
Viswanath-Natraj on Tether (they disagree on causality); Schmeling et al. on carry; the book of Lopez de Prado 2018.

## 7. Open points

1. Does CMOM survive with measured turnover, per-coin cost, funding and only shortable coins? First study to run (D8).
2. Free market caps before our own snapshots start: Coin Metrics community `CapMrktEstUSD` (index file, 2.9) covers 864
   assets, dead ones included: BTC from 2019-06-22, 154 assets by January 2020. It is CC BY-NC, its supply is reported
   through third parties, and no revision policy is published: **free of survivorship, not proven point in time**. Raw
   CoinGecko and CoinMarketCap history is under their terms.
3. Why the ISO week (Sunday close) is among the weakest calendars for momentum: luck or weekend liquidity?
4. Whether `chartLendBorrow` survives the announced shutdown of the free yields host.
5. Price and plan of Glassnode point-in-time access; whether Coin Metrics publishes revision history.
6. The published LTW version, the CPCV book chapter and Arian et al. should be read before the docs cite them.
7. The 68 % turnover applied to CMOM comes from another factor; replace it with a measured one.

## Verification (2026-12-24)

A second pass tried to refute the statements the design rests on. "Recomputed" means independent code; the factor tables
were recomputed from the researcher's downloaded Open Crypto Pricing files, not from raw prices.

**Changed**

| Topic | What changed |
|---|---|
| Size (verdict 2, 2.2, B4) | "Turned negative" softened: significant only in 2025-26; universe of the legs stated |
| 1-week momentum (2.2) | Added: the only Holm survivor is 0.19 % (t 0.26) in 2025-26 |
| Open interest rule (2.4, test 14) | From rejection rule to quality score: Binance fails it too at short intervals |
| Coin Metrics flows (2.10) | Pooled 2.7 h delay replaced by BTC figures with a 229 h stall; all rows are `flash` |
| Momentum crashes (2.5) | Density convention of the exponent; value-weighted scaled book significantly negative |
| Cost convention (2.2) | Written out; the numbers themselves stand |
| Free caps (section 4, open point 2) | Now consistent with the index file, with licence and revision caveats |
| Smaller items | Copula baseline, Bianchi cost note, `/api/emissions`, OCP correlations, skfolio folds |

**Checked and found right**

| Claim | How |
|---|---|
| Every cell of the factor table, 1.22-2.17 over calendars, 18 of 43, Holm, 7.8 effective tests | Recomputed |
| CMOM net 0.95 / 0.67 / 0.26-0.27 %, break-even about 44 bp | Recomputed; break-even 44.8 bp |
| CMOM and CSIZE on the second source (CoinMarketCap) | 1.26 %, t 3.22 and -0.51 %, t -1.46: same reading |
| LTW, Borri, CTREND, Grobys, Tadi, Kitron, Chi, Shu, copula-paper tables | Read in the papers |
| CPCV counts, paths, docstring indices, `k = 1` identity | Recoded |
| DSR 0.9004 / 0.9505 / 0.9505; the 12,780 misprint in the PBO paper | Recomputed; read in the text (twice) |
| Avellaneda-Lee thresholds; filter passes 98.5 % of random walks; critical values | Paper; own simulation (98.7 %) |
| Binance OI: 30 rows; archive from 2020-09-01 (404 one day earlier) | Requests repeated |
| OCP licence CC BY 4.0; Coin Metrics CC BY-NC 4.0; Glassnode dates; DefiLlama deprecations | Pages opened |

**Not checked:** the multiverse medians (1.10, -0.53) and the CPCV spread 0.027 against 0.039 (not rerun); Vine and
Keyrock; all sources marked abstract only; Cong et al.; the published LTW version. Han-Kang-Ryu returned 403 and was
read in the researcher's stored copy.

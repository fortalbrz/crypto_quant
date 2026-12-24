# Crypto index methodology, volatility targeting and risk weights (rows B1 to B5)

Research date: 2026-12-24. Design stage, no package code. Status tags: **[O]** document opened and read;
**[A]** only the abstract read; **[S]** only a search snippet seen; **[P]** own probe or derivation (reproducible,
not a published result). Everything untagged in a formula block comes from the source named above it.

## 1. Verdict

1. Every published index is the same small machine: eligibility, liquidity screen, rank with a buffer, cap, freeze
   the weight factors, chain with a divisor. Build one engine and describe indices as TOML.
2. The numbers in the notes are only partly right. CoinDesk 20 caps the **largest at 30 %** and the others at 20 %;
   its liquidity rule is a **rank** (90-day median), not a dollar floor. "1 million" belongs to MarketVector (a mean).
3. CoinDesk 20 weights by **circulating supply**. Real free float (CF Benchmarks, Bitwise) needs on-chain holder data.
4. A free market cap **without survivorship bias** exists: Coin Metrics community `CapMrktEstUSD`, 864 assets, dead
   coins such as LUNA and FTT included, BTC from 2019-06-22. It is **not proven point in time**: supply is a reported
   figure taken through third parties and no revision policy is published. Licence CC BY-**NC** 4.0: no commercial use;
   project policy should be not to redistribute or commit it. Its timestamp carries the **end-of-day** value: lag it by
   one day.
5. Volatility targeting is a **risk-control** tool. Equity evidence is mixed out of sample; for crypto no peer-reviewed
   net-of-cost study was found. Own probe on BTC and ETH: no Sharpe gain, volatility on target.
6. Yang-Zhang on 24/7 bars has no overnight term. It becomes about 86 % Rogers-Satchell + 14 % open-to-close
   variance. "One third of the RMSE" is about right in ideal simulation (0.36 to 0.39) and wrong on real BTC bars.
   Hourly realised variance is better and also free.
7. HRP, ERC and inverse vol are close to each other in a point-in-time crypto test, and none of 27 candidates beats
   plain HRP after a data-snooping test; all three had a lower Sharpe than holding BTC. Ship inverse vol and ERC; HRP is
   optional.

## 2. Findings

### 2.1 What the official rulebooks say

| Index | Universe and liquidity screen |
|---|---|
| CoinDesk 20 [O] | Top 250; top 40 (50 if current) by 90-day MDVT; >= 2 qualified custodians (1 if current) |
| CoinDesk 5 [O] | Members of CoinDesk 20 |
| Nasdaq CME NCI [O, not the rulebook] | >= 2 platforms, >= 1 custodian; volume >= 0.5 % of top; cap >= 0.5 % of total |
| MarketVector MVDA [O] | **Mean** daily value >= USD 1m (0.6m if current) |
| CF Benchmarks multi-asset [O] | >= 2 exchanges, >= 1 custodian; 30-day median >= 0.05 % of the highest |
| Bitwise 10 [O] | 30-day volume > 1 % of free-float cap; price > USD 0.01; >= 87.5 % in SEC-approved ETP assets |
| FTSE Global Digital Asset [O] | Weekly median turnover >= 0.05 % in 10 of 12 weeks (current: 0.04 % in 8) |
| S&P Digital Assets [S] | Cap >= USD 100m; 3-month MDVT >= USD 0.1m, and 1m for large/mid and Top 20/30 |

| Index | Buffer | Weight and cap | Review |
|---|---|---|---|
| CoinDesk 20 | in <= 15, stay <= 25 | Circulating cap; 30 % largest, 20 % others | Last business day Jan/Apr/Jul/Oct |
| CoinDesk 5 | 4 / 6 | Uncapped; CD5E equal weight | As CoinDesk 20 |
| NCI | Volume 0.5 % in, 0.25 % out | Circulating cap, **no cap on weights** | First business day Mar/Jun/Sep/Dec |
| MVDA (100 names) | 80 / 120 | Uncapped | Monthly |
| CF Benchmarks | 80 % / 120 % of the minimum | Free float | First business day Mar/Jun/Sep/Dec |
| Bitwise 10 | Challenger 10 % larger, 5 days running | Free float | Monthly, last business day |
| FTSE Top 20 | in <= 18, out >= 23 | Capped variant 25 % | Third Friday Mar/Jun/Sep/Dec |
| S&P | Current kept to 120 % of target | Not seen | Third Friday Mar/Jun/Sep/Dec |

- CoinDesk 20 exclusions: wrapped, pegged, staked tokens, memecoins, privacy tokens, gas tokens of a chain that has a
  separate primary token, unregistered securities. Additions need two qualified custodians in
  the current **and** the previous reconstitution, current members one, from 2026-10-15. Before that only Coinbase
  Custody counted, a rule introduced in early 2025; no custody rule existed earlier. The rule must carry a validity
  interval.
- CoinDesk 20 selection order: liquidity rank, custodians, cap rank, top 15 in, then current constituents ranked
  16 to 25 until 20, then the best non-constituents. "Top 15 plus buffer 16-25" is therefore correct.
- CoinDesk 20 dates (published example, use as golden test): reference 2025-12-30, announcement 2026-01-02,
  weighting 2026-01-23, effective 2026-01-30. Weights are frozen as factors 7 calendar days early, so the index
  is **not** exactly at the caps on the effective date.
- Bitwise 10: if approved assets fall below 86 % on a daily check, the index rebalances the same day to 87.5 %.
- NCI calls its weights "free float" but defines them by **circulating supply** without capping; the 2025 filing
  approximates it by total supply times a median float factor when it is not available.
- NCI weights on 2026-09-30: BTC 73.72 %, ETH 11.99 %, XRP 5.21 %, SOL 4.02 %, HYPE 3.42 %, four others. An uncapped
  crypto index is close to a BTC position.
- Free float at CF Benchmarks [O]: UTXO coins unmoved for 7 years are excluded; for account chains an address holding
  >= 2.5 % / 1 % / 0.5 % / 0.2 % / 0.1 % of supply is discounted 100 / 80 / 60 / 40 / 20 % (exchanges and DeFi exempt);
  the float change per rebalance is limited to 5 %, the rest carried over.
- FTSE: a current constituent that fails 8 of 12 weeks gets a second test, 4 of the last 6 weeks.
- FTSE liquidity golden value: supply 20m, volume USD 30,000, price USD 1.5 gives turnover 0.1 %.

**Look-ahead in published histories.** CoinDesk 20 launched 2024-01-12 with base date 2022-10-04, and was extended back
to 2017-12-29 in September 2024; its history before August 2022 uses
constituents carried back from a 2022-08-29 list, with other counts and caps (5, 10, then 20 names). MVDA launched
2017-10-23 with a base date of 2014-12-31. Do not use these histories as an out-of-sample benchmark.

### 2.2 Cap and redistribution

```
w_i = cap_i / sum(cap)
repeat: fix every breaching name at its cap; scale the uncapped names pro rata to cap to fill 1 - sum(fixed)
until no uncapped name breaches
WAF_i = w_i(target) / cap_i, divided by max(WAF)      # frozen at the weighting date
feasible only if sum(caps) >= 1: flat cap c needs n >= 1/c; 30/20 needs n >= 5 (0.30 + 0.20*(n-1) >= 1)
```

- Infeasible caps must raise an error, not loop or return weights that do not sum to 1.
- **Ambiguity [P].** The CoinDesk text tests the largest name first. With caps 28/26/16/10/8/5/3/2/1/1 the largest
  passes 30 %, but redistribution from the second lifts it to 30.27 %. Use the fixed point
  `w_i = min(c_i, x * cap_i / sum(cap))` with `x` solved so that weights sum to 1; it gives 30.00 % and 20.00 %.
- Alternative to hard caps, CF Diversified [O]: split each weight into 4 % slices and divide slice m by m:
  `w' = IP * sum_{j=1..k} 1/j + (w - k*IP)/(k+1)`, `k = floor(w/IP)`, `IP = 0.04`, then renormalise. No cliff at a cap.
- Equal weight and square root of cap are tilts of the same step: `w_i ~ cap_i^p`, p = 0, 0.5, 1. No provider document
  using the square root of an EWMA cap was found. Smooth with an EWMA only up to the reference date.

### 2.3 Divisor, events, total return

```
I_t   = sum_i P_i,t * S_i * WAF_i / D
D_new = D_old * sum_new(P * S * WAF) / sum_old(P * S * WAF)      # same prices P: level is continuous
```

- **Rebalancing cost** is absent from CoinDesk and MarketVector levels. Report a separate net series:
  `I_net *= 1 - sum_i cost_i * |w_i,new - w_i,drifted|`.
- **Fork.** CoinDesk [O]: expected forked value < 10 % of the parent, no change; otherwise add the forked asset at
  price 0 with the same supply and WAF, then mark it to market. MarketVector [O]: adjusted price
  `(p*A - p_fork*B)/A`, divisor unchanged. Bitwise [O]: forks, airdrops and staking are not in the index.
- **Deletion between reviews.** CoinDesk 20 and FTSE: not replaced, weight goes pro rata to the rest, no recapping.
  In a backtest take the last tradable price, and a configurable haircut if trading stopped (LUNA, FTT).
- **Token migration** [O, CoinDesk]: only one of the old and new token is in the index at a time.
- **Staking total return** (CoinDesk Ether Total Return [O]) is **additive**:
  `TR_t = TR_{t-1} * (P_t/P_{t-1} + y_t/365)`, daily at 4 p.m. ET, price rounded to 2 decimals, CESR to 6.
- CESR [O brochure and 2023 update; the methodology PDF returned 404]: mean annualised validator yield, consensus
  rewards plus priority fees, net of penalties, 365-day basis.
- CF Benchmarks total return [O] excludes staking rewards, because they need an action by the holder. "Total return" has
  no standard meaning in crypto: the metadata must name what is included.
- **Decrement**: subtract `d/basis` per day, `I_t = I_{t-1} * (1 + r_t - d/365)`. The Nasdaq product in 2.5 charges
  0.50 % a year on ACT/360. The basis must be a field.

### 2.4 Reference price

CF Benchmarks BRR [O, guide v17.3]: window 15:00 to 16:00 London (BRRNY: New York), 12 partitions of 5 minutes. Per
partition, the **volume-weighted median** of all trades pooled over exchanges; the rate is the plain mean of the
partitions. Exact half of the volume: average the two prices. Empty partitions are dropped. An exchange is flagged when
its own median deviates more than the asset's limit (5 % for BTC and ETH) from the median of exchanges.

NCI settlement [O, Federal Register 2025-03-07]: time-weighted mean of one-minute VWAPs, 15:50 to 16:00 New York, with
penalty factors for outlying platforms. Compass CCRI [O]: 12 partitions, exchanges with >= 5 % of 60-day volume.

Consequence: a UTC daily close is a different price from a 16:00 New York or London fixing. The fixing time and zone
must
be stored with every series, and a daylight-saving calendar is needed (a New York day can have 23 or 25 hours).

### 2.5 Volatility targeting

S&P risk control [O, through two SEC filings of 2012; the S&P PDF returned 403]:

```
E_rb   = min(MaxE, Target / Vol_{rb-d})                         d = 2 trading days, MaxE = 150 %
Vol_t  = max(Vol_short, Vol_long)
Var_t  = lam * Var_{t-1} + (1 - lam) * ln(U_t/U_{t-1})^2        lam = 0.94 and 0.97
Vol    = sqrt(A * Var)                                          A = 252 there; use 365 for daily crypto bars
half-life = ln(0.5)/ln(lam)                                     11.2 and 22.8 days
I_t    = I_rb * (1 + E*(U_t/U_rb - 1) + (1 - E)*cash_return)    (1 - E) < 0 is borrowing
```

- The maximum of the two makes exposure fall fast and rise slowly. The seed variance comes from data before the start.
- Annualise with 365 for daily bars, 8,760 for hourly. Mixing 252 with 24/7 bars understates volatility by 17 %.
- **Execution lag**: a weight set at close t may use returns only up to close t-1 (lag 1) if the fixing is not
  tradable; it earns from t to t+1. Default lag 1, option 2 to match S&P.
- **Cash leg**: `E <= 1` earns the cash rate on `1 - E`. `E > 1` pays the borrowing rate plus a spread; Nasdaq-100
  Bitcoin Trends [O] charges Fed Funds + 1.50 % on bitcoin. With perpetuals replace it by the funding actually paid:
  `I_t = I_{t-1} * (1 + E*(r_t - sum f) + cash)`, only over the 8-hour stamps inside the holding interval.
- **Closed loop, Nasdaq form** [O]: multiply by `max(0.8, min(1.2, Target^2 / realised_index_variance))`,
  EWMA 0.97 on the controlled index.
- **Closed loop, control form** (Devanathan et al., arXiv 2603.01298 [O]): `w = min(exp(k_t)*target/vol, L)`,
  `e = ln(vol_index/target)`, `k_t = (1-th)*clip(-g*e, -1, 1) + th*k_{t-1}`. On 17 ETPs in 2010-2024 the median tracking
  error fell from 0.148 to 0.019, while turnover rose from 79 % to 530 % a year. Gross of costs, no crypto. The authors
  claim no alpha, and at or below 250 % turnover a plain **no-trade band** did better than filtering the correction.
- **Volatility drag** [P, standard log-normal result]: `g(E) = r + E*(mu-r) - E^2*s^2/2`; the maximum is at
  `E* = (mu-r)/s^2`, so the growth-optimal **target volatility equals the Sharpe ratio** (Sharpe 0.8: 80 %; half Kelly:
  40 %). Growth is back to `r` at twice that. The Sharpe ratio is estimated with large error: use it as a ceiling.

**Own probe [P]**: Binance daily closes 2017-08 to 2026-12, 3,375 test days, lam 0.94/0.97, 10 bps per unit traded,
cash at 0 %:

| Asset, rule | Net Sharpe | Vol | Max drawdown | Vol of vol | Turnover / year |
|---|---|---|---|---|---|
| BTC hold | 0.743 | 66.0 % | -83.2 % | 0.441 | 0 |
| BTC constant 61.4 % (same vol, gross) | 0.743 | 40.6 % | -63.4 % | 0.441 | not computed |
| BTC target 40 %, max 1.0, lag 1 | 0.684 | 40.6 % | -63.3 % | 0.307 | 5.5 |
| BTC same, 5-point band | 0.711 | 39.8 % | -62.8 % | 0.309 | 3.5 |
| BTC same, with the Nasdaq closed loop | 0.643 | 40.2 % | -61.5 % | 0.254 | 7.9 |
| ETH hold | 0.642 | 84.9 % | -94.0 % | 0.393 | 0 |
| ETH constant 47.6 % (same vol, gross) | 0.642 | 40.4 % | -70.1 % | 0.393 | not computed |
| ETH target 40 %, max 1.0, lag 1 | 0.592 | 40.4 % | -64.5 % | 0.258 | 5.2 |
| ETH same, 5-point band | 0.589 | 39.8 % | -64.0 % | 0.263 | 2.8 |

Recomputed with independent code on the same bars: the rows agree; the closed loop gives Sharpe 0.655
against 0.643 above, turnover 7.9. The bootstrap
intervals below were not recomputed.

- Sharpe difference against holding: BTC -0.059, 95 % block-bootstrap interval [-0.325, 0.209]; ETH -0.051,
  [-0.276, 0.186]. No evidence of a gain or of a loss. Parameters were taken from S&P, not tuned.
- Lower drawdown is mostly lower average exposure: for BTC the constant mix has the same drawdown. What the rule buys is
  **steadier volatility** (vol of vol 0.44 to 0.31). The report must compare with the constant mix of equal volatility.
- The band halves turnover at the 20 % target at no loss. The closed loop costs 40 to 50 % more turnover.
- Leverage effect: correlation of the day's return with the change in 10-day log variance is -0.04 (BTC), -0.03 (ETH).

**Published evidence.** Moreira and Muir [O, workshop copy]: market alpha 4.9 %, scaled by inverse **variance**.
Cederburg
et al. 2020 [O]: 103 equity strategies, the managed version wins in 53, and only 8 differences in its favour are
significant; real-time combinations usually do worse than the original. Barroso and Detzel 2021 [A]: after costs, zero
abnormal return except for the market factor. Harvey et al. 2018 [O]: Sharpe of US equities 0.40 to 0.48-0.51; the gain
appears in assets with a leverage effect (equity, credit) and is negligible in bonds, currencies and commodities.
Bongaerts et al. 2020 [A]: conventional targeting fails to improve performance consistently; acting only in extreme
states does better. Crypto, arXiv 2603.23480 [O]: one test year, 1 bp cost, realised volatility above target: weak.

### 2.6 Volatility estimators on 24/7 bars

With `o,h,l,c` in logs, per bar, mean over n bars:

```
PK = (h-l)^2 / (4 ln 2)            GK = 0.5 (h-l)^2 - (2 ln 2 - 1)(c-o)^2
RS = (h-c)(h-o) + (l-c)(l-o)       YZ = Var(o_t - c_{t-1}) + k Var(c-o) + (1-k) mean(RS)
k  = 0.34 / (1.34 + (n+1)/(n-1))   k = 0.133 (n=10), 0.141 (n=30)        Var with ddof = 1
```

Formulas from the TTR reference [O]; the Yang-Zhang paper was read only as an abstract.

- **No overnight gap.** On Binance UTC bars the overnight term is 0.025 % of BTC variance. YZ then equals
  `k Var(c-o) + (1-k) RS`. It is not plain RS, and its special benefit (opening jumps) disappears.
- RMSE of the **variance** estimate relative to close-to-close, simulated driftless Brownian motion [P]. For volatility
  the ratios are slightly higher (YZ 0.38 at n = 10, 0.40 at n = 30):

| Estimator | n=10, 1,440 steps a day | n=30, 1,440 steps a day |
|---|---|---|
| Parkinson | 0.43 | 0.45 |
| Garman-Klass | 0.35 | 0.39 |
| Rogers-Satchell | 0.39 | 0.43 |
| Yang-Zhang | 0.36 | 0.39 |
| Hourly realised variance | 0.20 | 0.20 |

- The ratio for YZ falls below one third only for tiny windows (n=2: 0.28). With 288 steps a day it is 0.39 (n=10)
  and 0.50 (n=30), because range estimators are biased low by discrete sampling.
- With strong drift Parkinson and zero-mean close-to-close are badly biased; RS and YZ are not.
- **Real BTC**, 1,452 days from 2023, 30-day windows, error against hourly realised variance [P]: Parkinson 0.72,
  Garman-Klass 0.79, Rogers-Satchell 0.89, **Yang-Zhang 0.80** of the close-to-close error. The gain is far smaller than
  in simulation, and range estimators read **higher** (49 to 50 % against 47 %), probably from wicks.
- Weekend variance is 44 % of weekday variance. A window that is not a multiple of 7 days adds a weekly ripple.
- Default: EWMA of daily squared returns for index rules (published, replicable); hourly realised variance for risk.

### 2.7 Inverse volatility, ERC, HRP

- **Inverse vol**: `w_i = (1/s_i)/sum(1/s_j)`. FTSE Bitcoin and Gold [O] uses 90-day deviation, quarterly.
- **ERC**: `w_i (C w)_i` equal for all i, long only. It exists and is unique for a positive definite covariance [S], and
  equals inverse vol when all correlations are equal, and always for two assets. Shrink the covariance first.
- **HRP**: distance `sqrt((1-rho)/2)`, hierarchical clustering, quasi-diagonal order, recursive bisection by cluster
  variance. Fix linkage and tie-breaking, or results differ between machines. The original paper was not opened.

UCEMA WP 928, June 2026 [O]: point-in-time Binance universe, 146 symbols, 76 monthly rebalances, 12 bps.

| Rule | Sharpe | Weight turnover (L1) per rebalance |
|---|---|---|
| HRP | 0.741 | 0.35 |
| Inverse vol | 0.697 | 0.35 |
| ERC | 0.663 | 0.37 |
| Minimum variance | 1.057 (concentrated in BTC) | 0.38 |
| BTC hold | 0.868 | none |

- Hansen SPA p-value 0.51 over 27 candidates, and **the benchmark of that test is baseline HRP**, not BTC or equal
  weight. Pairwise, HRP against inverse vol has p = 0.071 and against ERC p = 0.051, uncorrected: not significant at 5
  %. HRP, inverse vol and ERC had a lower Sharpe than BTC in this sample. The universe is ranked by Binance quote
  volume.
- **Tree stability**: adjusted Rand index between consecutive months, mean 0.744 (Pearson distance), 0.614 (tail
  dependence). The tree moves, yet HRP turnover equals inverse vol; the authors find the clustering step matters little.
- Smoothing the weights (0.25) cut turnover from 0.36 to 0.23 for a Sharpe of 0.731 instead of 0.741.
- Burggraf 2021 [A] reports better tail-adjusted returns for HRP; the abstract gives no cost or turnover figure.

### 2.8 Factors and overlays (B4): partial coverage

- CoinDesk Trend Indicator [O]: mean of four signs of EWMA pairs with half-lives 1/5, 2.5/10, 5/20 and 10/40 days, on a
  fixed 180-day window, `lam = 0.5^(1/h)`, `NF = 1/(1 - lam^180)`; output in {-1, -0.5, 0, 0.5, 1}. A tie counts as +1.
- Liu, Tsyvinski and Wu 2022 [S]: market, size and momentum factors. Cong et al. [S]: value defined as **active
  addresses
  to market cap**, not cap to fees. BIS WP 1087 [S]: high futures carry predicts price crashes. These rows are treated
  with opened sources in the cross-section and exogenous files: read those first.
- Supply inflation, positioning (open interest) and cap-to-fees were **not** researched here.

### 2.9 Free data, probed on 2026-12-24 without a key

| Need | Source | Result |
|---|---|---|
| Historical cap | Coin Metrics community `CapMrktEstUSD`, daily | 864 assets, LUNA and FTT present; CC BY-NC |
| Exact cap and supply | Same API, `CapMrktCurUSD`, `SplyCur` | BTC, ETH, ADA, XRP, DOGE, LTC work; SOL returns 403 |
| Free float | Same API, `SplyFF` | 403: not free |
| Current cap, volume | CoinGecko public `coins/markets` | Works; history limited to the past 365 days |
| Daily bars | `data-api.binance.vision` | Works; LUNAUSDT of May 2022 still served |
| Funding | `fapi.binance.com/fapi/v1/fundingRate` | From 2019-09-10; `startTime=0` returns the **latest** row |
| Staking yield, proxy | Lido stETH APR endpoint | Works; short window; one 9.27 among 2.3s: filter outliers |

- `CapMrktEstUSD` coverage on 1 January: 154 assets (2020), 255 (2021), 365 (2022), 483 (2024), 731 (2026).
- `CapMrktEstUSD` at 2022-01-01: BTC differs 0.005 % and ETH 0.8 % from `CapMrktCurUSD`. **They are not the same
  concept**: for XRP the estimate is 0.45 (2020) to 0.62 (2026) of `CapMrktCurUSD`, because the latter uses the supply
  on chain. Never mix the two in one ranking.
- Definition [O, provider page through extraction]: reported circulating supply times the 00:00 UTC close; supply comes
  from projects or third parties, for ERC-20 from Etherscan through CoinGecko.
- LUNA reads USD 1.1m on 2022-05-12 and 3.7bn on 05-14: consistent with a stale supply figure while supply exploded
  (our inference). Flag such jumps.
- **Timestamp trap [P]**: the row stamped day D 00:00 matches the Binance **close** of D (mean gap 0.30 %) and not the
  open (3.3 %), June 2022. Repeated for BTC, SOL, ADA and LINK in four other months, 2022 to 2026: 0.1 to 0.7 % against
  2.5 to 3.3 %. Reading it as known at the start of D is a one-day look-ahead.
- The 864 assets include stablecoins and wrapped tokens (USDT, WBTC, stETH): the exclusion list is still ours to keep.

### 2.10 Index engine specification

```toml
[indices.CQ20]
universe    = { source = "cap_estimate", top = 250, exclude = ["stable", "wrapped", "pegged", "staked"] }
liquidity   = { stat = "median", window_days = 90, rule = "rank", new = 40, current = 50 }
              # rule: rank | usd_floor | share_of_top | turnover;  stat: median | mean
selection   = { rank_by = "cap", target = 20, enter = 15, stay = 25 }
weighting   = { scheme = "cap_power", power = 1.0, supply = "circulating", caps = [0.30, 0.20] }
              # scheme: cap_power | equal | inverse_vol | erc | hrp | harmonic; the last cap applies to the rest
calendar    = { months = [1, 4, 7, 10], anchor = "last_business_day", announce_weeks = 4,
                reference_business_days = 2, weighting_days = 7 }
fixing      = { time = "00:00", tz = "UTC", window_minutes = 0, method = "close" }
events      = { fork_threshold = 0.10, deletion = "pro_rata", dead_price = "last_trade", dead_haircut = 1.0 }
variant     = { kind = "price", staking = "none", decrement = 0.0, day_count = 365 }   # price | total | excess
costs       = { bps = 10 }
base        = { date = 2020-04-30, value = 1000.0 }

[overlays.VT40]
index = "CQ20"
target = 0.40
estimator = { kind = "ewma", lambdas = [0.94, 0.97], combine = "max", annualise = 365 }
max_exposure = 1.0
lag = 1
band = 0.05
cash = { lend = "cash_rate", borrow_spread = 0.015 }
```

(Inline tables are wrapped here for reading; TOML 1.0 needs them on one line or as sub-tables.)

Pure functions, in order: `eligible -> select -> weights -> cap -> factors -> level -> overlay`. Each takes data already
cut at its own date. Outputs: gross level, net level, constituents, factors, divisor and an event log per review.
Tag assets (stable, wrapped, staked, meme, privacy) in metadata with `valid_from`, so that a tag is not applied
backwards.

## 3. Claims

"Notes" are the numbers in the task; "Row" is the requirement file.

| Row | Claim | Verdict | Source |
|---|---|---|---|
| B1 | CoinDesk 20 has a 20 % cap | partly | 30 % largest, 20 % others: CoinDesk 20 PDF |
| B1 | CoinDesk 20 is free-float weighted | wrong | Circulating supply: CoinDesk 20 PDF |
| B1 | Excess weight is redistributed pro rata to uncapped names | confirmed | CoinDesk 20 PDF |
| B1 | Square root of (EWMA) cap is an index standard | unverifiable | No provider document found |
| B1 | Total return with staking exists as an index | confirmed | CoinDesk ETHTR, additive, 365 |
| B2 | `E = min(Emax, target/vol_{t-1})` | confirmed | S&P form in SEC filings; the published lag is 2, not 1 |
| B2 | Dual window, maximum of two EWMAs | confirmed | S&P 0.94/0.97; Nasdaq 0.93/0.97 |
| B2 | Closed-loop control improves tracking | partly | arXiv 2603.01298: yes on ETPs, turnover about 6.7 times |
| B2 | Volatility targeting raises Sharpe | partly | Harvey: equity and credit; Cederburg: 53 of 103; own probe: no |
| B2 | Yang-Zhang has one third of the RMSE | partly | 0.36-0.39 simulated; not a general number |
| B2 | Yang-Zhang without a gap is Rogers-Satchell | partly | 86-87 % RS plus 13-14 % open-to-close variance |
| B2 | Compass CCVT rules | unverifiable | No methodology found |
| B3 | HRP tree is stable in crypto | partly | Adjusted Rand index 0.744 month to month: UCEMA WP 928 |
| B3 | HRP beats simple rules in crypto | unverifiable | UCEMA p = 0.071 against inverse vol; Burggraf [A] favours HRP |
| B4 | Size and momentum are priced factors | unverifiable | Snippets only; net-of-cost evidence not checked |
| B4 | Value is cap / fees | unverifiable | The study found uses active addresses / cap [S] |
| B5 | CoinDesk 20: top 15 plus buffer 16-25 | confirmed | CoinDesk 20 PDF; MarketVector large cap also 15-25 |
| B5 | MDVT of USD 1 million | partly | MVDA: a mean, 1m; S&P sub-indices: median, 1m [S]; not CoinDesk |
| B5 | Pegged assets are excluded | confirmed | All rulebooks opened |
| B5 | Multi-venue reference rate | confirmed | BRR, NCI, CCRI |

## 4. Recommendation

### Build in v1

| Item | Method | Data (free?) | Why |
|---|---|---|---|
| Index engine | TOML rules, divisor chain, frozen factors | Bars, cap (free) | Covers 2.1 except free float, custodians |
| Universe | Lagged cap, dated exclusion tags, rank or floor on 90-day MDVT | Free, cap is NC | Includes dead coins |
| Buffer | `enter`, `stay`, `target` | none | One rule covers CoinDesk, FTSE, MarketVector |
| Weights | cap power 0 / 0.5 / 1, tiered caps by fixed point | cap | Fixes the 30.27 % ambiguity |
| Vol target | max of EWMA 0.94/0.97, 365, lag 1, band 5 points | bars (free) | Published and replicable |
| Estimators | EWMA, PK, GK, RS, YZ, hourly realised variance | bars (free) | Cheap; all testable |
| Inverse vol, ERC | Shrunk covariance | bars (free) | ERC reduces to inverse vol: easy check |
| Gross and net levels | Cost per unit traded, decrement, funding leg | funding (free) | Published levels omit costs |
| Trend overlay | CoinDesk Trend Indicator | bars (free) | Exact rules and golden constants |

### Later

- HRP (deterministic linkage), harmonic weights, control-form closed loop, 60-minute reference rate from trades,
  staking total return (after a free yield history is verified), fork and airdrop accrual.

### Leave out

- Holder-based free float (`SplyFF` is not free), custodian screens as computed data (keep an optional dated list),
  Compass CCVT replication, history before 2019-06, any claim that volatility targeting adds return.

## 5. Tests with a planted answer

- List A, caps: 1400, 350, 150, 100, 80, 40, 30, 20, 15, 15. List B, caps: 28, 26, 16, 10, 8, 5, 3, 2, 1, 1.
- Example C: P = (100, 10), S = (10, 50), D = 1.5. Then P = (110, 9) and the second asset is replaced by one with
  P = 2, S = 300. Then P = (121, 1.9).

| Test | Input | Expected |
|---|---|---|
| Tiered cap, cascade | list A, 30/20 | .30, .20, .166667, .111111, .088889, .044444, .033333, .022222, .016667 x2 |
| Cap ambiguity | list B, 30/20 | .30, .20, .173913, .108696, .086957, .054348, .032609, .021739, .010870 x2 |
| Flat 25 % cap | list A | .25, .25, .166667, .111111, .088889, then as the first row |
| Infeasible cap | 4 names, 20 % | Error |
| Harmonic weights | list A, IP 4 % | first three .332652, .204778, .133283 |
| Divisor | example C | 1000; 1033.3333; D 1.6451613, level unchanged; 1081.9608 |
| Ether total return | 1000, 2500 to 2550, yield 2.85 % | 1020.078082 |
| Risk control | variance 0.03^2, log returns .05, -.04, .01, target 40 % | exposure .663413, .651663, .670071 |
| Cash leg | 1000, E .65, r 3 %, cash 4 % | 1019.538356 |
| Borrowing | 1000, E 1.4, r 3 %, 4 % + 1.5 % | 1041.939726 |
| Perpetual funding | 1000, E 1.4, r 3 %, 3 stamps of 0.01 %, cash 0 | 1041.58 |
| Trend lam (published) | h = 1, 2.5, 5, 10, 20, 40 | .5, .757858283, .870550563, .933032992, .965936329, .982820599 |
| Trend NF (published) | same h | 1, 1, 1, 1, 1.0020, 1.0462 |
| Weighted median | prices 100, 101, 105; volumes 1, 3, 2 / 1, 2, 3 | 101 / 103 (exact half) |
| Calendar (published) | CoinDesk 20, January 2026 | 2025-12-30, 2026-01-02, 2026-01-23, 2026-01-30 |
| ERC, equal correlation 0.6 | vols .5, .8, 1.0 | .470588, .294118, .235294; equal risk shares |

Identities: the level does not move at a review on unchanged prices; equal weights when all caps are equal; scaling all
prices or supplies leaves returns unchanged; exposure at the target when volatility is constant.

Look-ahead test: change all data after date t and require identical output up to t. Survivorship test: a synthetic coin
that goes to zero must stay in the history and pull the index down. Estimator test: simulated Brownian bars at 1,440
steps,
n = 10, RMSE ratio of the YZ **variance** within 0.33 to 0.40 (expected 0.365, fixed seed). Vol target test: two-regime
simulation, realised volatility near target in both regimes. Planted Sharpe effect with volatilities a, b equally
likely, `q = ((a+b)/2) / sqrt((a^2+b^2)/2)`: if mean return is proportional to volatility, hold / targeted Sharpe = q
(targeting wins); if it is proportional to variance, targeted / hold = q (targeting loses). For 0.4 and 0.8, q = 0.9487
(own derivation, small daily means).

## 6. Sources

Opened:

- CoinDesk 20: https://downloads.coindesk.com/cd3/CDI/CoinDesk-20-Index-Methodology.pdf (rules, caps, calendar, history)
- CoinDesk 5 and others: https://downloads.coindesk.com/cd3/CDI/CoinDesk-Multi-Digital-Asset-Indices-Methodology.pdf
- CoinDesk policy: https://downloads.coindesk.com/cd3/CDI/CoinDesk-Digital-Asset-Indices-Policy-Methodology.pdf (forks)
- Trend Indicator: https://downloads.coindesk.com/cd3/CDI/Trend-Indicator-Methodology.pdf (formula, constants)
- Ether total return:
  https://downloads.coindesk.com/cd3/CDI/CoinDesk-Single-Digital-Asset-Total-Return-Indices-Methodology.pdf
- CESR: https://downloads.coindesk.com/cd3/CDI/CESR-Brochure.pdf and
  https://downloads.coindesk.com/cd3/CDI/IA/CESR%20Methodology%20Update%20202312.pdf
- NCI: https://www.govinfo.gov/content/pkg/FR-2025-03-07/html/2025-03662.htm (eligibility, settlement) and
  https://indexes.nasdaqomx.com/docs/Overview%20of%20the%20Nasdaq%20CME%20Crypto%20Index%20(NCI).pdf (weights)
- Nasdaq-100 Bitcoin Trends 15 %: https://indexes.nasdaqomx.com/docs/methodology_XNDXBT15.pdf (closed loop, funding)
- MVDA: https://prod.marketvector.com/rulebooks/download/MVDA_Index_Guide.pdf (USD 1m mean, buffers, forks)
- CF reference rates: https://docs.cfbenchmarks.com/CME%20CF%20Reference%20Rates%20Methodology.pdf
- CF multi-asset (free float, liquidity):
  https://docs.cfbenchmarks.com/CF%20Digital%20Asset%20Index%20Family%20Multi%20Asset%20Series%20-%20Ground%20Rules.pdf
- CF Diversified: https://docs.cfbenchmarks.com/CF%20Diversified%20Series%20Methodology.pdf (harmonic weights)
- Bitwise: https://bitwiseinvestments.com/indexes/methodologies/bitwise-crypto-asset-index-methodology
- FTSE ground rules:
  https://www.lseg.com/content/dam/ftse-russell/en_us/documents/ground-rules/ftse-global-digital-asset-index-series-ground-rules.pdf
- FTSE liquidity test:
  https://www.lseg.com/content/dam/ftse-russell/en_us/documents/policy-documents/ftse-global-digital-asset-index-series-guide-to-calculation-method-for-the-liquidity-test.pdf
- Compass CCRI: https://www.compassft.com/wp-content/uploads/CCRI_Methodology.pdf
- S&P risk control in SEC filings:
  https://www.sec.gov/Archives/edgar/data/19617/000089109212000590/e47139_424b2.pdf and
  https://www.sec.gov/Archives/edgar/data/895421/000095010312002328/dp30321_424b2-ps142.htm
- Devanathan et al.: https://arxiv.org/pdf/2603.01298 (closed loop); crypto test: https://arxiv.org/pdf/2603.23480
- Moreira and Muir: https://law.yale.edu/sites/default/files/area/workshop/leo/leo17_moreira.pdf
- Cederburg et al.: https://www.lehigh.edu/~xuy219/research/COWY.pdf
- Harvey et al.: https://people.duke.edu/~charvey/Research/Published_Papers/P135_The_impact_of.pdf
- UCEMA WP 928: https://maynard.ucema.edu.ar/sites/default/files/2026-06/dt928.pdf (HRP, ERC, tree stability)
- Coin Metrics market cap definition (redirect from docs.coinmetrics.io):
  https://kb.talostrading.com/coinmetrics/network-data/network-data-overview/market/market-capitalization and licence:
  https://docs.coinmetrics.io/packages/coin-metrics-community-data
- TTR volatility reference: https://search.r-project.org/CRAN/refmans/TTR/html/volatility.html (estimator formulas)

Abstract only:

- Barroso and Detzel: https://econpapers.repec.org/RePEc:eee:jfinec:v:140:y:2021:i:3:p:744-767
- Bongaerts et al.: https://repub.eur.nl/pub/130215
- Yang and Zhang 2000: https://econpapers.repec.org/RePEc:ucp:jnlbus:v:73:y:2000:i:3:p:477-91
- Burggraf: https://ideas.repec.org/a/eee/finlet/v38y2021ics154461232030177x.html

Snippet only (check before relying on them):

- S&P Digital Assets: https://www.spglobal.com/spdji/en/documents/methodologies/methodology-sp-digital-assets-indices.pdf
- Liu et al.: https://econpapers.repec.org/RePEc:bla:jfinan:v:77:y:2022:i:2:p:1133-1177
- Cong et al.: https://pubsonline.informs.org/doi/10.1287/mnsc.2024.05875
- BIS WP 1087: https://www.bis.org/publ/work1087.pdf
- Maillard et al.: https://www.finance.dauphine.fr/?p=1092

## 7. Open points

1. Coin Metrics: whether `CapMrktEstUSD` history is revised is not documented. Snapshot it with `first_seen_at` and
   measure revisions. Is the CC BY-NC licence acceptable for the intended use? That is the owner's decision.
2. S&P (403) and the NCI rulebook (403): confirm the S&P thresholds and the December 2026 change by hand in a browser.
3. Compass CCVT: no rules found.
4. CESR: no free history verified; Lido APR is after Lido's fee and is only a proxy.
5. Trades for a 60-minute multi-venue rate: volume and free history per venue not checked here.
6. Volume quality: Binance volume is one venue; the effect on a liquidity rank against a multi-venue median is unknown.
7. Closed: Yang-Zhang on real BTC bars gives 0.80 of the close-to-close error (2.6).
8. B4 needs its own evidence review: net-of-cost value, carry, positioning and supply inflation.
9. The probe covers BTC and ETH only, both survivors, with cash at 0 % and one parameter set.

## Verification (2026-12-24)

A second pass tried to refute the statements the design rests on. "Recomputed" means independent code; Binance bars were
the researcher's downloaded files.

**Changed**

| Topic | What changed |
|---|---|
| Free market cap (verdict 4, 2.9, v1) | "Point in time" withdrawn; CC BY-NC added; differs from `CapMrktCurUSD` |
| HRP evidence (verdict 7, 2.7, B3) | The SPA benchmark is baseline HRP, not a simple rule |
| NCI (2.1) | It has a buffer (0.5 % / 0.25 % of top volume) and a cap floor of 0.5 % |
| CoinDesk 20 custody and history (2.1) | One custodian for current members; rule history; base date and extension |
| Bitwise 10 (2.1) | 87.5 % approved-asset rule was missing |
| Funding endpoint (2.9) | History from 2019-09-10; `startTime=0` trap |
| Yang-Zhang (2.6, section 5) | Table is for variance; real-BTC value 0.80 added |

**Checked and found right**

| Claim | How |
|---|---|
| All golden values of section 5: caps, harmonic, divisor, total return, risk control, trend, ERC | Recomputed |
| Cap ambiguity 30.27 % | Recomputed with the sequential method |
| CoinDesk 20 rules and dates; CF free-float table; FTSE and MVDA rules; BRR partitions; CCRI | Read in the rulebooks |
| Nasdaq closed loop: `VT^2 / (252 * variance)`, clip 0.8 to 1.2, lambda 0.97 | Read on the rendered PDF page |
| Fork rule (10 %), NCI settlement, NCI weights of 2026-09-30 | Read in the documents |
| Volatility-target probe, including the constant mix and the closed loop | Recomputed |
| Estimator table and real-BTC ratios | Recomputed, within 0.01 |
| UCEMA Sharpes, turnover, Rand indices; Devanathan; Cederburg 53 of 103; Harvey | Read in the papers |
| 864 assets; 403 for SOL `CapMrktCurUSD` and for `SplyFF`; Lido outlier | Requests repeated |

**Not checked:** S&P Digital Assets and the NCI rulebook (403); the S&P risk-control filing was read only in the
researcher's stored copy (403 for me); block-bootstrap intervals; Barroso-Detzel, Bongaerts, Burggraf (abstracts);
CESR basis; Maillard et al.; the MarketVector fork formula.

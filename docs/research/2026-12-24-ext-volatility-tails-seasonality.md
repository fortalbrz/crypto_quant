# D1. Volatility forecasting, tail risk and seasonality

Research note, 2026-12-24. Design stage, no package code. Two kinds of evidence, always labelled:

- **[Lit]** a paper or page that was opened (section 6 lists which were opened, seen as an abstract or snippet, or not
  opened).
- **[Pilot]** own computation for this note: Binance spot 5-minute closes, BTC and ETH, 2017-08-17 to 2026-11-30;
  Deribit DVOL from 2021-03-24; 13 coins daily from 2020-10-01. One venue, no parameter search; run twice (the second
  run only imputed outage days). It is a feasibility check, not a study. Forecast losses are out of sample. Nothing
  here is a trading P&L; costs appear only where stated.

## 1. Verdict
All figures here are [Pilot]: one venue, gross of any cost.

1. Build 5-minute realised measures and a **log-HAR** (lags 1 / 7 / 30); at one day it beats EWMA 0.94 and GARCH(1,1).
2. **Calendar beats model refinements**: a weekend dummy cuts one-day QLIKE by 17 % (BTC) and 12 % (ETH).
3. **Implied volatility looks better at 30 days** (raw DVOL: QLIKE about -20 % on both coins), but only 54 independent
   months support it (section 2.2); at one day it does not beat log-HAR. Combine both.
4. HAR-J, CHAR and SHAR do not beat log-HAR; a rough kernel is worse in five of six cells and ties in the sixth.
   Realised GARCH and neural nets: not in v1, untested here.
5. **Tails**: filter volatility first; FHS, GARCH-EVT and a realised filter tie. Add ES backtests and the FZ0 loss.
6. **Crashes are joint**: 8 or more of 13 coins in their 5 % tail on 3.5 % of days, 2.0 % under a Gaussian copula.
7. **Variance seasonality is strong**: US hours went from 31 % to 45 % of weekday RV; the rise began before the ETFs.
8. Mean-return seasonality is not established: a study, not a feature.

## 2. Findings

### 2.1 Realised measures
`M` returns per day `r_i` (log, close to close), `M = 288` for 5 minutes, day = 00:00 to 24:00 UTC, annualise by 365.
Formulas checked against the rendered pages [BPQ16 eq. 5, 14-16; MMF20 Table 1] and by simulation (section 4).

| Measure | Formula | Use |
|---|---|---|
| RV | `sum r_i^2` | target and regressor |
| Semivariance | `RS- = sum r_i^2 1{r_i<0}`, `RS+ = sum r_i^2 1{r_i>0}`; `RV = RS- + RS+` | asymmetry |
| Signed jump variation | `RS+ - RS-` | description |
| Bipower BV | `(pi/2) (M/(M-1)) sum_{i>=2} abs(r_i) abs(r_{i-1})` | jump-robust variance |
| MedRV | `pi/(pi+6-4 sqrt3) (M/(M-2)) sum med(abs r_i, abs r_{i-1}, abs r_{i-2})^2` | **default** robust variance |
| MedRQ | `3 pi/(9 pi+72-52 sqrt3) (M^2/(M-2)) sum med(...)^4` | jump-robust quarticity |
| Quarticity RQ | `(M/3) sum r_i^4` | HARQ, error of RV: `Var(RV - IV) = 2 IQ / M` |
| Tripower TP | `mu^-3 (M^2/(M-2)) sum (abs r_i abs r_{i-1} abs r_{i-2})^(4/3)` | BNS test |
| `mu` in TP | `2^(2/3) Gamma(7/6) / Gamma(1/2)` | constant |
| Jump part | `J = max(RV - BV, 0)` | HAR-J |

**Jump tests** (one-sided, N(0,1) without jumps) [MMF20 Table 1]:

- BNS ratio: `(1 - BV/RV) / sqrt(((pi/2)^2 + pi - 5) / M * max(1, TP/BV^2))`.
- MedRV: `(1 - MedRV/RV) / sqrt(0.96 / M * max(1, MedRQ/MedRV^2))`.
- C-Tz (Corsi, Pirino, Reno): the BNS form, with a return beyond `3` local standard deviations replaced by its
  expected size (`1.094 sqrt(theta)` for power 1, `1.129 theta^(2/3)` for power 4/3, `theta = 9 V_local`).

MMF20 find MinRV and MedRV the best sized, BNS and C-Tz oversized under volatility jumps. Default: **MedRV at 0.1 %**.

What crypto shows:
- Days on which the 0.1 % test rejects: BNS 11.5 %, MedRV 14.3 % (BTC); 11.3 % and 13.6 % (ETH), 2018-2026 [Pilot].
  These are test rejections, not confirmed jumps: moving volatility and zero-return bars also trigger them.
- `sum J / sum RV` is only 8 % (BTC) and 7 % (ETH): frequent and small [Pilot].
- Hu, Kuo and Haerdle found 64 % of days with a jump on a single exchange; averaging several exchanges removed many of
  them [Lit]. A "jump" on one venue is often that venue's order book: require confirmation on a second venue before
  naming an event.
- A deterministic intraday pattern can fake jumps: strong hourly spikes with **no** jump made BNS reject 8.5 % of days
  at a 0.1 % level (simulation). On real data, dividing by a trailing 90-day pattern did **not** lower detections (BNS
  11.5 % to 12.4 %) [Pilot], so periodicity does not explain them. Offer the filter as an option; do not promise that
  it matters.

Sampling: BPQ16 found 1-minute noise-robust estimators worse than HARQ on 5-minute RV, for equities. Keep 5 minutes;
use a signature plot (mean RV against sampling step) to justify the step for thin coins. No TSRV / kernel estimators
in v1.

### 2.2 Forecasting models
Target for horizon `h`: `y_t = (1/h) sum_{j=1..h} RV_{t+j}`. Direct regression, one per horizon. Averages: `RVw =
mean(RV_t..RV_{t-6})`, `RVm = mean(RV_t..RV_{t-29})`.

| Model | Form | Note |
|---|---|---|
| EWMA | `s_t = l s_{t-1} + (1-l) x_t`, `x` = squared return or RV | baseline |
| GARCH(1,1) | `s2_{t+1} = v(1-p) + a e_t^2 + b s2_t`, `p = a+b`; h-mean `v + (s2_{t+1}-v)(1-p^h)/(h(1-p))` | baseline |
| HAR | `y = b0 + b1 RV + b2 RVw + b3 RVm` | [Corsi 2009]: 1 / 5 / 22 trading days |
| HARQ | HAR + `b1Q sqrt(RQ_t) RV_t` | [BPQ16 eq. 13] |
| HAR-J / CHAR | HAR + `J_t` / BV in place of RV | [BPQ16 eq. 14, 16] |
| SHAR | `RS-_t`, `RS+_t` in place of `RV_t` | Patton and Sheppard |
| **log-HAR + calendar** | logs on both sides + weekend(target day) + weekend(today) | **recommended** |
| log-HAR + calendar + IV | add `log(DVOL_t^2 / 365 / 100^2)` | recommended where an IV exists |
| Rough (RFSV) | below | comparison only |

- **Back to variance**: `F = exp(yhat + s2/2)`, `s2` the residual variance of the *training* window. Omitting it
  biases forecasts low.
- **Insanity filter** [BPQ16 fn. 17]: a forecast outside the target range of the estimation window becomes that
  window's mean.
- **Window**: 1000 days rolling [BPQ16]. An expanding window is acceptable when the history is short (DVOL).
- **Rough kernel** [Gatheral, Jaisson, Rosenbaum eq. 5.1]: `E log s2_{t+D} = (cos(H pi)/pi) D^(H+1/2) int log s2_s /
  ((t-s+D)(t-s)^(H+1/2)) ds`.
- **Realised GARCH, log-linear** [Hansen, Huang, Shek 2010]: `r = sqrt(h) z`; `log h_t = w + b log h_{t-1} + g log
  x_{t-1}`; `log x_t = xi + phi log h_t + t1 z_t + t2 (z_t^2 - 1) + u_t`; persistence `b + phi g`.

**One-day and longer results** [Pilot], out of sample 2020-07-01 to 2026-11, about 2 300 days, QLIKE divided by that
of HAR (below 1 is better). `*` = Diebold-Mariano absolute t above 1.96 against HAR (Newey-West, `max(10, 2h)` lags).

| Model | BTC 1d | BTC 7d | BTC 30d | ETH 1d | ETH 7d | ETH 30d |
|---|---|---|---|---|---|---|
| Random walk | 1.39* | 1.32 | 1.24 | 1.26* | 1.16 | 1.03 |
| EWMA 0.94 on squared returns | 1.20* | 1.25 | 1.44* | 1.15 | 1.09 | 1.14 |
| GARCH(1,1) daily returns | 1.14* | 1.04 | 0.94 | 1.09* | 0.96 | 0.85* |
| HAR 1/7/30 (QLIKE itself) | 1 (0.341) | 1 (0.237) | 1 (0.194) | 1 (0.321) | 1 (0.258) | 1 (0.230) |
| HAR 1/5/22 | 1.02* | 1.02* | 1.01 | 1.03* | 1.02 | 1.01 |
| HARQ | 0.95* | 0.94* | 0.98* | 0.92* | 0.92* | 0.96* |
| HAR-J | 1.00 | 0.99 | 0.99 | 1.02 | 0.99 | 1.00 |
| CHAR | 1.01 | 1.00 | 1.00 | 1.02* | 1.01 | 1.00 |
| SHAR | 1.05* | 0.99 | 1.00 | 1.08* | 1.00 | 1.00 |
| log-HAR | 0.92 | 0.90 | 0.86* | 0.87 | 0.82* | 0.76* |
| Rough kernel, H = 0.10 | 0.97 | 1.06 | 0.93 | 0.90 | 0.90 | 0.74 |
| **log-HAR + weekend** | **0.76*** | **0.89** | **0.85*** | **0.77*** | **0.81*** | **0.76*** |

Reading it:
- **Log-HAR against GARCH(1,1)** directly: QLIKE 19 % (BTC, t -2.7) and 20 % (ETH, t -2.9) lower at one day; 9 to 14 %
  lower at 7 and 30 days, never significant (t -1.4 to -1.9).
- The 90 % **model confidence set** at one day still holds most of the HAR family; EWMA 0.94 and GARCH are out (BTC
  and ETH). QLIKE cannot rank HAR variants finely, so choose on simplicity.
- **Weekend dummy** against the same log-HAR, whole period: one-day QLIKE -17 % (BTC, t -7.9) and -12 % (ETH, t -6.9);
  from 2022-05 on, -21 % and -15 %. At 7 and 30 days 1 to 2 %, because the horizon averages over the week.
- **HARQ is fragile**: better QLIKE everywhere, but one-day BTC **MSE** is 16 % worse (extreme `sqrt(RQ) RV`).
- **Not in the table: log-HAR plus a jump term** `ln(RV / min(BV, RV))`. The pilot ran it. Against plain log-HAR its
  QLIKE ratio is 0.986 (BTC 1 d, t -2.2), 1.014 (ETH 1 d) and 0.98 to 1.00 at 7 and 30 days (never significant): no
  reason to add it.
- **Log-HAR at 30 days is regime dependent**: in 2024-2026 its ratio is 1.02 (BTC) and 1.00 (ETH); all its gain is
  2020-2023.

**Implied volatility** [Pilot], 2022-05 to 2026-11, expanding window, QLIKE divided by log-HAR (`*` as above, against
log-HAR):

| | BTC 1d | BTC 7d | BTC 30d | ETH 1d | ETH 7d | ETH 30d |
|---|---|---|---|---|---|---|
| Raw DVOL | 1.14 | 0.97 | 0.79* | 1.14 | 0.95 | 0.78* |
| DVOL, rescaled by regression | 1.20* | 0.99 | 0.77* | 1.19* | 0.99 | 0.84* |
| log-HAR + DVOL | 0.97* | 0.95* | 0.80* | 0.98* | 0.92* | 0.87* |
| log-HAR + weekend + DVOL | 0.77* | 0.93* | 0.80* | 0.84* | 0.91* | 0.87* |

- **How strong is the 30-day result?** The table uses 1 645 overlapping days, that is 54 independent windows.
  Recomputed on every one of the 30 possible non-overlapping samples [Verified]: the raw DVOL / log-HAR ratio has median
  0.78 (BTC, range 0.67 to 1.00) and 0.80 (ETH, 0.64 to 0.99), median t -2.3 and -1.8; t is below -1.96 in 57 % and 40 %
  of the samples. From 2024 on (34 windows): 0.72 (t -2.0) and 0.84 (t -1.1). The direction is stable, the
  significance is not: S2 decides.
- Raw DVOL at one day is 14 % worse with t 1.5 to 1.6 over the whole period; from 2024 it is 19 to 20 % worse (t 4.4
  BTC, 3.3 ETH).
- Mean implied minus realised 30-day volatility: BTC 8.0 points (2021-03 to 2023), 2.6 (2024 on); ETH 5.5, then 0.8.
  Overlapping windows, gross, no option costs. It has shrunk: row A4 (vol carry) should not extrapolate the early
  years.
- Two papers say IV adds little. Chi and Hao: one expiry, six months of data, next-day target. The Kalshi paper: lagged
  DVOL insignificant for BTC (t 1.58, in sample), five-day target. Neither tests 30 days, the horizon DVOL describes.

**What the literature says about crypto**, with its limits:

| Source | Sample | Result | Status |
|---|---|---|---|
| Shen, Urquhart, Wang | BTC 2012 to 2018-09 | HARQ-F-J best at 1 day, 1 week, 1 month | peer reviewed, OOS |
| Hu, Kuo, Haerdle | BTC 2017 to 2020 | plain HAR best at 1 day; jumps / signs help at 30 days | preprint, OOS |
| Alsamaani, Aldhahi | 12 coins 2018-09 to 2020-09 | HAR short, EGARCH long horizon; no clear winner | reviewed, OOS |
| Zhang et al. (factors) | 5 coins 2018-01 to 2021-04 | factor-augmented LSTM lowers BTC loss | conference, OOS |
| Brini | 50 equity / FX / futures, **no crypto** | 6 of 9 never beat log-HAR; TTM does, narrowly | preprint, OOS |
| Kalshi macro contracts | 2023-01 to 2026-03 | small gains (loss ratio 0.96 to 0.98), some fail OOS | preprint, OOS |

Shen et al. contradict the choice to leave out HARQ-F and jump terms, on Bitstamp data that end in 2018 and against
HAR in levels. S1 should include HARQ-F-J once, as the published winner.

The HAR horse races listed above all stop before the spot ETFs (the Kalshi paper does not, but it does not rank
models). That gap is the
reason for study S1. On neural nets the evidence is mixed: Zhang et al. report an LSTM ahead of plain HAR for BTC, but
the sample ends in 2021-04 and the HAR shown has no calendar term.

**Leverage effect**: splitting RV by sign adds nothing to log-HAR (one-day QLIKE ratio 1.006 BTC, 0.999 ETH) [Pilot],
and Chi and Hao find no asymmetry. Do not import GJR / EGARCH defaults from equities.

**Rough volatility**: slope estimates on daily log RV give `H` = 0.11 (5-minute), 0.10 (15), 0.08 (60) for BTC
[Pilot]. `H` falls as RV gets noisier, which is what Cont and Das predict: realised volatility looks rough even when
spot volatility is an ordinary diffusion. Pontiggia (preprint, student work) **reversed his result**: version 3 (2025)
found no valid roughness index for BTC 2017-2024; version 4 (July 2026, abstract) finds one in about 90 % of 90-day
windows, medians 0.054 to 0.086, and says that this does not identify the roughness of spot volatility. The kernel
forecast does not beat log-HAR (QLIKE ratio 1.03 to 1.17 in five cells; 0.97, t -0.3, for ETH at 30 days). If
roughness matters later, the MA(1) error term in log-HAR (Bennedsen et al. 2026, ten ETFs) is far simpler. Rough
Bergomi pricing is out of scope here.

### 2.3 Loss functions and tests
- `QLIKE = RV/F - ln(RV/F) - 1` [BPQ16]; `MSE = (RV - F)^2`, both on **variance**. Ranking with a noisy proxy is safe
  only for losses robust to it; Patton (2011) is the reference (abstract only). Do not rank by MAE or by MSE of
  volatility or logs.
- QLIKE needs `F > 0` and `RV > 0`: an outage day with `RV = 0` gives infinity (this happened in the pilot).
- **Diebold-Mariano**: `d_t = L1_t - L2_t`, `t = mean(d) / sqrt(LRV/n)`, with a Newey-West long-run variance of at least
  `h-1` lags. For nested models an expanding window needs Clark-West (used by Shen et al.); a fixed rolling window
  compares forecasting *methods*.
- **Model confidence set** [Hansen, Lunde, Nason 2011, sec. 3.1.2]: excess loss `dbar_i = Lbar_i - avg_j(Lbar_j)`,
  `t_i = dbar_i / se(dbar_i)`, `Tmax = max t_i`. Block-bootstrap the recentred `dbar`; if rejected, drop `argmax t_i`.
  The p-value of a dropped model is the running maximum of the test p-values. Default: 10 % level, 10 000 resamples,
  mean block `max(20, 2h)` (the pilot used 2 000 moving-block resamples). Reuse `stationary_indices` of the sister's
  `validation.py`; do not write a second bootstrap.

### 2.4 Tail risk
**What `risk_models.py` has and lacks** (read in full):

| Item | Today | Change for crypto |
|---|---|---|
| `garch_fit` | Gaussian, one series at a time | batch assets x parameters on `xp`; accept an outside variance path |
| `fhs_var` | bootstraps GARCH residuals, multi-day | keep; allow a log-HAR filter instead of GARCH |
| `evt_var` | Pareto on **raw** returns, though it cites McNeil-Frey (filtered) | add the filtered version |
| Backtests | Kupiec, Christoffersen (VaR only) | add ES tests and FZ0; reuse DM and the confidence set |
| `rolling_var` | window 250, refit 21, level 0.99 | window 1000, refit 30, levels 0.975 and 0.99, 365-day year |
| `_roll_ewma` | normal quantile | keep only as a baseline that should fail |
| `STRESS_WINDOWS` | commodity dates | crypto windows, below |
| Missing | realised measures, loss comparison, co-crash measures | new |

**Formulas**
- Filtered model: `VaR_t = -(mu + sigma_t q_a(z))`, `ES_t = -(mu + sigma_t E[z | z <= q_a])`, `z_s = (r_s - mu) /
  sigma_s` with every `sigma_s` forecast **before** day `s`. The EVT version takes `q` and the ES of `-z` from the
  Pareto formulas already in `evt_var`.
- **FZ0 loss** [Patton, Ziegel, Chen eq. 6], `v` and `e` negative returns, level `a`: `L = -(1/(a e)) 1{Y <= v} (v -
  Y) + v/e + ln(-e) - 1`. Lower is better; it ranks VaR and ES jointly.
- **ES backtests** [Acerbi, Szekely 2014 eq. 4, 6], `X` = P&L, `ES > 0`, `I_t = 1{X_t + VaR_t < 0}`, `N = sum I_t`:
  `Z1 = (1/N) sum X_t I_t / ES_t + 1`; `Z2 = sum X_t I_t / (T a ES_t) + 1`. Expected 0; negative means risk
  understated.
- **The -0.7 threshold is only for T = 250 at 2.5 %** (at 1 % it is -1.12 for the same T). Simulated 5 % critical
  values (normal): -0.70 at T = 250, -0.57 at 365, -0.34 at 1000, -0.23 at 2000; with t(4): -0.75, -0.37, -0.25 at T =
  250, 1000, 2000. Simulate for the actual `T`; a hard-coded -0.7 on a crypto year is too lenient.

**Backtest** [Pilot], one day ahead, 2022-01-01 to 2026-11-30, T = 1795. `Z2` is flagged `!` when below its 5 %
critical value for this T.

| Model | BTC 2.5 %: hits (45 expected) | Z2 | BTC 1 %: hits (18) | Z2 | ETH 1 %: hits (18) | Z2 |
|---|---|---|---|---|---|---|
| Historical 250 | 51 | -0.21 | 24 | -0.45! | 32 | -0.82! |
| Historical 1000 | 29 | +0.38 | 11 | +0.42 | 14 | +0.28 |
| EWMA 0.94, normal | 63 | -0.72! | 42 | -1.86! | 44 | -1.90! |
| Filtered historical, GARCH | 38 | +0.21 | 12 | +0.36 | 17 | +0.10 |
| GARCH-EVT | 36 | +0.24 | 12 | +0.37 | 15 | +0.18 |
| Filtered historical, log-HAR | 44 | +0.02 | 19 | -0.05 | 22 | -0.18 |

- FZ0: the three filtered models beat Historical 1000 (t about 3) and do not differ from each other (absolute t below
  1.4).
- After filtering, the Pareto shape is about 0.01 (threshold 90 %): most of the fat tail is volatility clustering.
- The literature agrees: Trucios and Taylor (800 days, BTC and ETH) find the confidence set holds almost every model,
  with no winner for BTC; combinations do not help. Oliveira et al. (2026) cannot reject equality with GARCH(1,1).
- For 99.9 % or multi-day liquidation risk neither the sample nor EVT is enough: use stress windows.

**Dependence in crashes**
- Correlation computed only on large-move days is biased. With **constant** `rho` and variance of the conditioning
  asset raised by `(1 + d)`: `rho_c = rho sqrt((1 + d) / (1 + d rho^2))`; undo it with `rho = rho_c / sqrt(1 + d (1 -
  rho_c^2))`. Simulated: `rho = 0.60` reads 0.87 on the 5 % most extreme days. This is the argument of Forbes and
  Rigobon (abstract seen in a search only; formula verified here).
- On BTC's worst 5 % of days [Pilot], ETH's correlation is 0.74 (0.78 expected under constant `rho`): no "breakdown".
  Point estimates of **beta** rise: ETH 1.10 to 1.34, SOL 1.17 to 1.72, XRP 1.03 to 1.57, TRX 0.67 to 1.42. But they
  rest on 113 days. Bootstrap 95 % intervals of the *change* [Verified]: TRX +0.24 to +1.39, XRP 0.00 to +1.19, BNB
  +0.01 to +1.09; for the other nine coins the interval contains zero (ETH -0.10 to +0.58, SOL -0.48 to +1.60).
  The mean change over the 12 coins is +0.36, interval -0.12 to +0.92 (whole days resampled), so a common rise is not
  shown either. SOL falls from 1.72 to 1.31 without 2022-11-09 and 2025-10-10. **"Beta rises in crashes" is plausible,
  not established**; only TRX is clear of zero, with XRP and BNB borderline and no correction for 12 tests. Report
  stress beta only with its interval.
- Co-crash, 13 survivors, 2020-10 to 2026-11 [Pilot], GARCH-filtered in full sample (description, not forecast):

| Level | P(j in tail given i): down / up / Gaussian / t4 | P(8 or more of 13): down / up / Gaussian / t4 |
|---|---|---|
| 5 % | 0.60 / 0.33 / 0.38 / 0.47 | 3.5 % / 1.9 % / 2.0 % / 2.7 % |
| 1 % | 0.53 / 0.11 / 0.26 / 0.41 | 0.62 % / 0.04 % / 0.23 % / 0.46 % |

- On unfiltered returns the 5 % event is 3.6 %, 82 days, 95 % block-bootstrap interval 2.7 % to 4.7 % [Verified]: the
  Gaussian 2.0 % is outside it.
- Mallela and Leonelli (2026 preprint, 13 coins, 2 076 days) report 0.038 against 0.018 for the same event. Their
  "eightfold" is for **all thirteen** together (0.0072 against 0.0009): quote it only with that definition.
- A symmetric t copula still understates the lower tail and overstates the upper one. For v1, resample whole days of
  filtered residual **vectors** (filtered historical simulation, multivariate): it keeps this dependence with no
  copula to choose.

Stress windows for the registry (equal-weight mean of daily **log** returns x 100, 13 coins, UTC days; -40 is about
-33 % simple): 2021-05-19 (-40), 2021-06-21 (-24), 2022-05-09 (-19), 2022-05-11 (-19), 2022-11-09 (-20),
2025-10-10 (-19). Add 2020-03-12,
outside this panel. Daily closes hide the intraday low, which is what liquidates a position.

### 2.5 Seasonality
**Variance and volume** [Pilot], BTC, 95 % intervals from a 4-week block bootstrap. US session = 09:30-16:00 New York,
weekdays (27 % of the clock).

| Period | Weekend / weekday RV | Same, volume | US share of RV | US share of volume |
|---|---|---|---|---|
| 2019-2020 | 0.66 [0.58, 0.74] | 0.73 | 0.31 [0.30, 0.33] | 0.31 |
| 2021 to 2024-01-10 | 0.44 [0.38, 0.51] | 0.59 | 0.37 [0.35, 0.40] | 0.35 |
| ETF to 2026-05-28 | 0.35 [0.31, 0.39] | 0.48 | 0.45 [0.44, 0.47] | 0.40 |
| CME 24/7, 26 weeks | 0.33 [0.24, 0.42] | 0.53 | 0.44 [0.42, 0.46] | 0.37 |

- ETH moves the same way (US share 0.32, 0.36, 0.41, 0.42; weekend 0.69, 0.52, 0.44, 0.41).
- Weekday hourly profile after the ETFs: quietest 04:00 to 06:00 UTC (about 0.5 of average), peak 14:00 (2.5 x). The
  profile is stable: rank correlation of hourly shares before and after the ETFs is 0.90.
- Hansen, Kim and Kimbrough (2020-10 to 2021-05): lows near 05 UTC, highs near 16, quieter Saturdays, bursts in the
  first minute of the hour and each quarter hour. They *conjecture* a funding link.
- **Funding hours are no longer special**: variance of the first 5 minutes of the hour against its neighbours was 2.3
  / 1.8 / 1.5 at 00 / 08 / 16 UTC in 2019-20 (other hours 1.5), and 1.3 / 1.3 / 1.0 after the ETFs (other hours 1.2).
  Every full hour has a burst.
- **CME 24/7** has not flattened weekends in its first 26 weeks: 0.33 against 0.35 before, well inside the interval.
- **ETFs**: the shift to US hours is real, its cause is not identified. Volmex (a vendor of volatility indices, 2024)
  reports that realised volatility rose on *weekdays* after the ETFs, with no significant change in weekend implied
  volatility. Ebadollahyvahed and Umeorah (2026 preprint) are **not** evidence on the weekend ratio: their late-2023
  break is in the link from weekend crypto variance to *Monday variance of the S&P 500, gold and Treasuries*, and that
  link does not depend on ETF flows.

**Mean returns**
- Since 2021 the largest hourly mean is at 21:00 UTC (t 2.2 BTC, 2.3 ETH); after Holm over 24 hours p = 0.71 and 0.56.
  The rank correlation of hourly means before and after the ETFs is -0.04 (BTC), -0.15 (ETH): there is no stable
  profile.
- One rule fixed in advance: Quantpedia published "long 21:00 to 23:00 UTC" on 2022-02-18, on Gemini data to
  2022-02-03. **After** that date [Pilot], gross: BTC +4.7 bp per day (t 2.75), ETH +5.7 (t 2.4); near zero in
  2022-2023 (t 0.9 and 0.2), positive since 2024 (t 2.9 and 3.0). Break-even cost is **2.3 bp per side** (BTC) and 2.8
  (ETH) for one round trip a day. It is a study, not a strategy: it may help time trades that must be done anyway, and
  it dies at taker fees above those figures.
- Wu and Pinsky (2026): best of 300 day / night rules is not significant under Hansen's SPA; BTC's rule fails its
  2021-2025 holdout; ETH's rule persists there (abstract).

**Implementation**
- `diurnal(d, i)`: mean of `r_i^2 / RV_day` per slot over a trailing 90 days, separately for weekdays and weekends,
  normalised to mean 1. Intraday variance forecast = daily forecast / M x profile. Use it for execution, stops,
  quoting width and jump scaling.
- Compute US slots on the `America/New_York` clock and store UTC: in fixed UTC, daylight saving smears the 13:30 /
  14:30 opening.

### 2.6 Traps
1. **Target overlap**: for horizon `h`, a training row `s` is usable at `t` only if `s + h <= t`. Off by `h` rows is a
   silent look-ahead.
2. **DVOL candles** are stamped at the *start* of the day; the close is known only at the end. DVOL is a percentage,
   annualised, 30 days.
3. **Microseconds**: Binance *spot* archives switch from ms to us on 2025-01-01 (README; confirmed in the files).
   Detect by magnitude.
4. **Outages**: 33 days have a missing 5-minute bar; 18 lack more than 10 % of bars (all before 2021-08-14);
   2018-02-09 is empty. Carry a `coverage` column, drop those days as targets, never let `RV = 0` reach a log.
5. A gap forward-filled produces one large return at the reopening, which looks like a jump.
6. **Day cut**: 00:00 UTC is also a funding time. State the cut; ETF and CME studies need a New York cut.
7. Annualise by 365. The 252-day habit understates volatility by 17 %.
8. Full-sample seasonal factors, full-sample GARCH filters and full-sample `H` are look-ahead: only trailing versions
   in signals.
9. The 13-coin panel holds **survivors**: LUNA and FTT are absent, so tail losses are understated. Their archives still
   exist (header request for LUNAUSDT 2022-05 and FTTUSDT 2022-11: HTTP 200).
10. Spot RV is not perpetual RV: liquidation wicks differ. Use the series of the instrument that is traded.

## 3. Recommendation

### v1
| Item | Method | Data (all free; request made 2026-12-24) |
|---|---|---|
| `realized.py` | section 2.1 measures, coverage; `(assets, days, M)` on `xp` | Binance 5-minute klines, 2017-08 on |
| Jump day flag | MedRV test at 0.1 %; optional periodicity filter and second venue | same + Coinbase candles |
| `vol_forecast.py` | EWMA, GARCH, HAR, HARQ, **log-HAR + calendar + extra columns** | same + Deribit DVOL, 2021-03 on |
| `forecast_eval.py` | QLIKE, MSE, FZ0, Diebold-Mariano, model confidence set | none |
| Tail models | FHS and filtered EVT behind any variance path; multivariate day-vector resampling | daily klines |
| ES backtests | Z1, Z2 with a simulated critical value for the actual `T` | none |
| `intraday_seasonality` | trailing diurnal profile, session shares, weekend ratio, bootstrap bands | 5-minute klines |
| Co-crash report | co-exceedance against Gaussian; stress beta *with interval*; adjusted correlation | daily klines |

Share `forecast_eval.py` with rows A5 / A6 / D6: a new model is adopted only if it enters the confidence set *and*
beats log-HAR + calendar.

### Design constraints
- Year of 365 days; day cut 00:00 UTC by default, New York cut as an option; US slots on the New York clock.
- Every measure carries `coverage`; low-coverage days are never targets and never reach a log.
- Signals use trailing estimates only; full-sample filters are for description and say so.
- Tail models take any variance path; the forecaster is chosen outside them.
- ES critical values are simulated for the actual sample length and level.
- Archive readers detect ms or us by magnitude; bad days and coins give a sentinel and a log line, never an abort.
- Batched over assets on `xp`; bootstrap streams from `SeedSequence`, so results do not depend on workers or device.

### Later
- Pooled HAR across coins (one slope set, asset effects): the way to serve short-history coins. No crypto OOS evidence
  was found for it.
- Realised covariance (daily 5-minute matrix) for portfolio risk; MA(1) "rough" log-HAR; realised GARCH if a joint
  return density is needed.
- FZ0-estimated dynamic models (GAS); own model-free IV from the option chain for coins without DVOL.
- Event dummies (CPI, FOMC, expiry) from the macro calendar of row C2: known in advance, like the weekend.

### Leave out
- Rough Bergomi / fractional estimation; full HARQ (HARQ-F); SHAR and CHAR as defaults; EGARCH / GJR / FIGARCH /
  Markov-switching zoo.
- Parametric copulas (Clayton, BB1, vines) and extremal graphical models: resampled day vectors answer the risk
  question.
- Noise-robust kernel estimators, tick-level RV.
- LSTM / foundation models for RV (untested here): allowed in a study against log-HAR + calendar, not in the package.
- Any "best hour to buy" signal in the library.

## 4. Tests with a known answer
Values marked (sim) were reproduced for this note, seed 0, 20 000 days of 288 Gaussian returns unless stated.

| Test | Expected |
|---|---|
| Constant volatility `s2` | mean of RV, BV, MedRV over `s2`, and of RQ, TP, MedRQ over `s2^2`: 1 within 0.002 (sim) |
| `sd(ln RV)` | `sqrt(2/288)` = 0.0833 (sim 0.0835) |
| `RS+ + RS- = RV` | exact |
| Size of jump tests at 5 % / 1 % | BNS 0.053 / 0.011, MedRV 0.048 / 0.010 (sim) |
| One return of size `J` added | RV rises by about `J^2`, MedRV by a vanishing amount |
| QLIKE | 0 at `F = RV`; QLIKE(2F) = `1/2 + ln 2 - 1` = 0.1931 |
| HAR on noiseless data built from known coefficients | coefficients recovered to 1e-8 |
| HAR forecast at `t` | unchanged when every value after `t` is altered (look-ahead test, for each `h`) |
| FZ0 expected loss, N(0,1), 5 % | minimum at (-1.645, -2.063) (sim -1.645, -2.064) |
| `Z2` under a true normal model | mean 0; 5 % quantile -0.70 at T = 250, -0.34 at T = 1000 (sim) |
| Tail-conditional correlation, `rho = 0.6`, 5 % most extreme days | 0.870; adjusted back to 0.599 (sim) |
| Pareto sample, `xi = 0.2` | probability-weighted moments recover `xi` within sampling error |
| Confidence set | a much worse model drops first, p near 0; equal models all kept in about 90 % of runs |
| Millisecond and microsecond files of the same day | identical frames |
| GARCH batch of N assets | equals N single fits; same result on CPU and GPU within tolerance |

## 5. Proposed studies
**S1. What forecasts crypto volatility after the ETFs?** Data: 5-minute klines and DVOL, BTC and ETH, plus 10 coins
with shorter history. Method: the section 2.2 table with everything frozen in advance; QLIKE, DM, confidence set;
sub-periods 2020-23 and 2024-26; economic value as the tracking error and turnover of a volatility target (row B2),
net of costs. *Refuted if* log-HAR + calendar + IV is not in the confidence set at each horizon, or if
volatility-target turnover costs eat the gain. **Figure**: cumulative QLIKE difference against HAR per model, with ETF
and CME 24/7 dates marked.

**S2. When does implied beat realised?** Data: DVOL, RV. Method: loss ratio at horizons 1 to 45 days; encompassing
regression with overlap-robust errors; non-overlapping months as a check. *Refuted if* the crossover vanishes on
non-overlapping windows. **Figure**: QLIKE ratio (DVOL / log-HAR) against horizon, with a bootstrap band and the
crossover.

**S3. Did ETFs and CME 24/7 move the crypto clock?** Data: 5-minute klines, BTC, ETH and coins **without** a US spot
ETF as controls. Method: US-session share and weekend ratio by week; unknown-date break test; difference in
differences; placebo dates. *Refuted (the ETF as cause) if* controls move equally or the break precedes ETF
anticipation. The pilot already leans that way. **Figure**: week-by-hour heat map of variance share, 2019 to 2026,
with the weekly US share below.

**S4. Which VaR / ES survives crypto?** Data: daily klines, about 13 coins **plus delisted ones** where archives
exist. Method: section 2.4 models, FZ0, Z1 / Z2 with correct critical values, confidence set; separate October 2025.
*Refuted if* unfiltered models match filtered ones on FZ0. **Figure**: returns with VaR and ES bands and hits, beside
a bar of hits against expected.

**S5. Does diversification survive a crash?** Data: daily panel. Method: co-exceedance curves from 10 % to 1 %, down
and up, against Gaussian, t4 and day-vector resampling; stress beta; bias-adjusted correlation. *Refuted if* the
Gaussian copula lies in the bootstrap band. **Figure**: P(at least k of 13 in their 5 % tail) against k, log scale,
four lines.

**S6. Is there a good hour?** Data: 5-minute klines, two venues. Method: all 24 hours x 7 days with SPA / Holm; the
Quantpedia rule as the single pre-registered test, from its publication on; break-even cost. *Refuted if* the
post-publication t falls below 2 on a second venue or the break-even is under the maker fee. **Figure**:
hour-by-weekday heat map of mean return with only corrected-significant cells outlined.

## 6. Sources
Status: **O** opened (full text read in part), **A** abstract or listing only, **S** search snippet only.

- **O** Bollerslev, Patton, Quaedvlieg (2016), <https://cris.maastrichtuniversity.nl/ws/files/12579554/1600566.pdf>:
  HARQ, HAR-J, CHAR, SHAR, QLIKE, insanity filter, 1000-day window.
- **O** Corsi (2009),
  <https://statmath.wu.ac.at/~hauser/LVs/FinEtricsQF/References/Corsi2009JFinEtrics_LMmodelRealizedVola.pdf>: HAR, 1 /
  5 / 22.
- **O** Maneesoonthorn, Martin, Forbes: jump tests, <https://arxiv.org/pdf/1708.09520> (2020 version): test
  statistics, size and power.
- **O** Corsi, Pirino, Reno (2010), <https://openaccess.city.ac.uk/id/eprint/4435/1/CorsiPirinoReno_TBV_sub2010.pdf>:
  C-Tz, threshold bipower, 3-sigma.
- **O** Patton, Sheppard, 2009 draft,
  <https://www.econ.upenn.edu/sites/default/files/filevault/event_papers/Econometrics040620090.pdf>: semivariance; the
  2015 version: A.
- **O** Hansen, Huang, Shek (2010), <https://repec.econ.au.dk/repec/creates/rp/10/rp10_13.pdf>: realised GARCH.
- **O** Hansen, Lunde, Nason (2011),
  <https://reinhardhansen.github.io/papers/2011HansenLundeNason-MCS-Econometrica.pdf>: confidence set; also the source
  used for Diebold-Mariano.
- **A** Patton (2011), <https://econpapers.repec.org/RePEc:eee:econom:v:160:y:2011:i:1:p:246-256>: robust losses.
- **O** Shen, Urquhart, Wang (2020),
  <https://centaur.reading.ac.uk/87932/1/R%26R_Forecasting%20the%20Volatility%20of%20Bitcoin_complete.pdf>: BTC HAR
  horse race.
- **O** Hu, Kuo, Haerdle (2021), <https://arxiv.org/pdf/1912.05228v3.pdf>: BTC jumps, HAR at 1 / 7 / 30.
- **A** Alsamaani, Aldhahi (2026), <https://www.mdpi.com/2227-7072/14/4/90>: 12 coins.
- **O** Zhang et al. (2025), <https://arxiv.org/pdf/2508.01880v3>: factor augmentation, 5 coins.
- **O** Chi, Hao (2020), <https://arxiv.org/pdf/2010.07402>: GARCH against IV, next day.
- **O** Kalshi and crypto volatility (2026), <https://arxiv.org/pdf/2604.01431>: macro contracts, DVOL control.
- **A** Brini (2026), <https://arxiv.org/pdf/2607.05291>: foundation models against log-HAR.
- **O** Gatheral, Jaisson, Rosenbaum (2014), <https://arxiv.org/pdf/1410.3394>: rough kernel.
- **O** Cont, Das (2023), <https://arxiv.org/pdf/2203.13820>: roughness as an artefact.
- **A** Pontiggia, <https://arxiv.org/abs/2507.00575>: v3 (2025) no roughness index for BTC; v4 (2026-07-23) the
  opposite. Cite v4.
- **O** Bennedsen et al. (2026), <https://arxiv.org/pdf/2609.21587>: MA(1) log-HAR, ETFs.
- **O** Trucios, Taylor (2022), <https://users.ox.ac.uk/~mast0315/ImprovingCrypto_JF.pdf>: VaR / ES horse race.
- **O** Oliveira, Felix, Rodrigues (2026), <https://periodicos.fgv.br/rbfin/article/download/97569/90775/227612>: BTC
  VaR / ES, GARCH not beaten.
- **O** Patton, Ziegel, Chen (2017), <https://arxiv.org/pdf/1707.05108>: FZ0 loss.
- **O** Acerbi, Szekely (2014), <https://www.msci.com/documents/1296102/1636401/risk1214msci.pdf>: Z1, Z2, thresholds
  for T = 250.
- **S** Forbes, Rigobon (1999), <https://www.nber.org/papers/w7267>: correlation bias.
- **O** Mallela, Leonelli (2026), <https://arxiv.org/pdf/2606.16840>: co-crash of 13 coins.
- **O** Hansen, Kim, Kimbrough (2021), <https://arxiv.org/pdf/2109.12142v2.pdf>: intraday and weekly patterns.
- **O** Volmex Labs (2024), <https://volmex.finance/The%20Impact%20of%20Spot%20Bitcoin%20ETFs.pdf>: vendor, ETF and
  weekends.
- **A** Ebadollahyvahed, Umeorah (2026), <https://arxiv.org/pdf/2610.35702>: weekend crypto variance and Monday variance
  of *traditional* assets.
- **O** Quantpedia (2022), <https://quantpedia.com/are-there-seasonal-intraday-or-overnight-anomalies-in-bitcoin/>:
  21:00-23:00 rule and its sample end.
- **A** Wu, Pinsky (2026), <https://www.mdpi.com/1911-8074/19/9/692>: session rules fail SPA.
- **O** CME 24/7 launch, press release of 2026-06-01 as carried by
  <https://finviz.com/news/358591/cme-group-announces-launch-of-247-cryptocurrency-futures-and-options-trading>: live
  since Friday 2026-05-29. CME's own page refuses scripts.
- **O** Binance archive README, <https://raw.githubusercontent.com/binance/binance-public-data/master/README.md>:
  microseconds from 2025.
- **O** Binance klines, <https://data.binance.vision/data/spot/monthly/klines/BTCUSDT/5m/BTCUSDT-5m-2026-11.zip>: 224
  monthly files read.
- **O** Deribit DVOL, <https://www.deribit.com/api/v2/public/get_volatility_index_data>: daily candles, paged by
  `continuation`.

Also requested: `data-api.binance.vision/api/v3/klines` (daily and 5-minute) and, header only, Binance USD-M 5-minute
klines and funding files for 2026-11, the two delisted
archives, and Coinbase `api.exchange.coinbase.com/products/BTC-USD/candles` (5-minute, 2018-01-01): all HTTP 200,
no key.

## 7. Open points
1. **Not opened**: Espel on ETFs and intraday regimes (SSRN 4779488, refused); the preprint on conditional EVT for
   crypto (refused); Diebold-Mariano (1995); McNeil and Frey (2000); the DVOL methodology page (row A4 owns it).
2. **Could not verify**: any peer-reviewed crypto result, after costs, that better volatility forecasts earn money. S1
   must measure it.
3. The pilot uses one venue and spot only. Repeat on perpetuals before any default is fixed for a leveraged book.
4. The weekend dummy was tested once and was motivated by the literature, but on the period in which the effect is
   strongest. If CME 24/7 or 24-hour equities flatten weekends, it must decay: a rolling window handles that; S3
   monitors it.
5. The pilot has already looked at 2020-07 to 2026-11, so S1, S4 and S6 are not blind on BTC and ETH there. Keep other
   coins, a second venue and data after 2026-11 as the untouched confirmation set.
6. Conflict to settle with rows B2 / A4: one volatility forecaster for vol targeting, option carry and risk. Proposal:
   all call `vol_forecast.py`; B2's EWMA and Yang-Zhang stay as baselines inside it.
7. Which package owns the shared code (`validation.py`, `risk_models.py`): copied, or a dependency on the sister
   project? Lead designer.
8. Pilot scripts and raw downloads are temporary, in
   `C:/Users/process/AppData/Local/Temp/claude/s/923027978054/scratchpad/d1-vol/` (`py/`, `data/`, `papers/`). The
   studies should re-implement them, not import them.

## Verification (2026-12-24)
Adversarial check. New code was written for the headline numbers; the pilot scripts were then rerun as a cross-check.
Label **[Verified]** in the text = computed in this pass. Scripts (temporary):
`C:/Users/process/AppData/Local/Temp/claude/s/923027978054/scratchpad/verify_vol_pd/` (`v1.py`, `v2.py`, `v6.py`, `v7.py`).
It uses the same downloaded files as the pilot, so an error in the raw data would not show.

**Held**
- *Weekend dummy*: independent log-HAR, outage days dropped as targets instead of imputed: QLIKE -17 % (BTC, t -7.9) and
  -12 % (ETH, t -6.9), the same as the pilot; -27 % and -19 % from 2024. Altering all data after `t` leaves the forecast
  unchanged at 1, 7 and 30 days.
- *GARCH comparison*: with an optimiser instead of the coarse grid, log-HAR is still 20 % (BTC) and 21 % (ETH) better;
  18 % and 21 % after rescaling GARCH to the RV level. The gap is not an artefact of the baseline.
- *Every cell of the forecast, DVOL, tail and seasonality tables* that was spot-checked matches a rerun.
- *Formulas*: BNS, MedRV, MedRQ, TP and C-Tz match the rendered Table 1 of MMF20; 1.094 and 1.129 re-derived by
  quadrature; bias, size, FZ0 and Z2 values reproduced; the T = 365 critical value (-0.57), which the pilot script did
  not contain, confirmed.
- *DVOL stamp*: the daily candle opens with the hourly candle of the same stamp and closes at the next day's open.
- *CME 24/7 date*, Quantpedia rule, time zone and sample end, and the figures quoted from Hu-Kuo-Haerdle (64 %), Mallela
  (0.038 / 0.018, 0.0072 / 0.0009), Kalshi (t 1.58), Trucios (800 days) and Chi-Hao (one expiry): found in the texts.

**Changed**

| Claim | Now |
|---|---|
| Implied volatility "wins" at 30 days | direction holds, but 54 independent windows; median t -2.3 / -1.8; softened |
| "Beta rises" in crashes | point estimates only; mean change +0.36, interval -0.12 to +0.92; intervals added |
| Pontiggia: no roughness index for BTC | superseded by v4, which says the opposite |
| Ebadollahyvahed-Umeorah as ETF / weekend evidence | wrong context: spillover to Monday traditional markets |
| Volmex "calmer weekends" | the paper reports a rise on weekdays |
| Rough kernel never beats log-HAR | ties for ETH at 30 days |
| Shen et al. best "at 1 day" | at 1 day, 1 week and 1 month; tension with leaving out HARQ-F stated |
| Brini "as a class" | one model (TTM) is narrowly ahead |
| Wu-Pinsky | the ETH rule that survives the holdout was not mentioned |
| 3.6 % in the verdict, 3.5 % in the table | two samples (raw, filtered); both now explained |
| Implied minus realised, BTC 2021 to 2023: 7.9 | 8.0 |
| log-HAR + jump term computed but not reported | reported |

**Not checked**: the LSTM ranking of Zhang et al. and the Table 5 figures of Hu-Kuo-Haerdle (tables garbled in the text
extraction); the "small gains" range of the Kalshi row beyond the three ratios 0.959, 0.979 and 0.983; Espel and the
conditional-EVT preprint (still closed); the full text of Pontiggia v4; Patton-Sheppard 2015 and Forbes-Rigobon full
texts; other venues or perpetuals; the co-crash panel with delisted coins.

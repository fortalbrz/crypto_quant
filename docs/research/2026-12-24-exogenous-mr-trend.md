# Mean reversion and trend with exogenous series (rows C1 to C9)

Date 2026-12-24. Marks: **[P]** primary source opened; **[A]** abstract, secondary page or search snippet only; **[O]**
own probe or simulation of today (throwaway scripts, not in the repo); **[T]** textbook result or own derivation, no
source opened.

## 1. Verdict

1. **Trend is the core; exogenous series are risk context.** Long-biased trend is the best supported alpha of part C,
   but its published Sharpe is an in-sample maximum. No opened source tests a macro gate on crypto: ship it off (`lambda
   = 0`).
2. **The equity beta is real** (one-break estimate Dec 2020, about 0 to 1.3); Nasdaq adds little beyond it, and
   Treasuries, real yields, gold and the dollar are weak or unstable. Use betas for hedging and risk, not as a forecast.
3. **Do not fit an OU to filter innovations** (white by design). Make the reverting part a state, or cumulate the
   regression residual.
4. **A half-life filter is not a test:** 77 % of pure random walks pass "1 to 20 days" on a 60-day window [O].
5. **The CME weekend gap ended on 2026-05-29** with 24/7 trading; before, fills were close to a random walk's. Daily
   bars still step.
6. **COT leveraged-fund shorts are mostly basis trades:** crowding context, not a bearish signal. Since 2026-12-16 the
   report is **semiweekly** (2.11): row-count windows and a fixed lag break.
7. **Forward-filled weekends bias betas down**, to 5/7 when factors move as much on closed days as on open ones (the
   planted case, probably the worst one).

## 2. Findings

### 2.1 Which exogenous series matter (C1)

- Drexler, Guettler, Sun, Chicago Fed WP 2026-16 [P]. Data Apr 2013 to Mar 2026: 30-minute market-hour returns for the
  rolling betas, daily returns for the breaks. One-break betas: Dow -0.0008 to **1.317**, break 2020-12 (CI 2020-08 to
  2021-09); Nasdaq about 0 to 0.428, break 2020-06 (CI 2018-07 to 2022-02). Nasdaq residualised on Dow averages 0.11
  after 2020, Dow residualised on Nasdaq 0.79. The 10-year Treasury beta is not distinguishable from zero. The
  introduction quotes 0.4 to 1.5 for the Dow, which does not match its Table 1; the table is used here.
- Hong et al., arXiv 2512.12815 [P]: BTC-S&P correlation up after Jan 2024, gold near zero, DXY "negative or
  negligible". **Weak inference**: the headline Chow tests run on 30/60-day *overlapping* rolling correlations, which
  are strongly autocorrelated. On returns, the paper reports a break for gold only at 10 % (p = 0.099) and for DXY (p =
  0.0002), and **none for the S&P beta** (p = 0.867): the ETF date is not an equity-beta break.
- Own check [O], daily BTC=F on ES, then NQ, DXY, ZN, GC orthogonalised in that order (Yahoo bars, same settlement
  clock, HC0 t; the orthogonalisation uses each full year, so it is descriptive, not tradable):

  | Year | beta ES (t) | R2, ES only | beta NQ given ES (t) | beta DXY (t) | beta GC (t) | R2, all |
  |---|---|---|---|---|---|---|
  | 2018 | 0.36 (0.9) | 0.01 | -0.28 (-0.4) | 0.79 (0.8) | -0.45 (-0.7) | 0.02 |
  | 2019 | -0.70 (-1.4) | 0.01 | 1.01 (1.1) | -1.73 (-2.0) | 1.63 (2.6) | 0.06 |
  | 2020 | 0.73 (3.4) | 0.13 | 0.72 (2.6) | -1.29 (-1.5) | 0.92 (4.0) | 0.23 |
  | 2021 | 1.22 (3.4) | 0.04 | 0.39 (0.8) | -2.08 (-2.3) | -0.40 (-1.1) | 0.08 |
  | 2022 | 1.57 (9.1) | 0.32 | 1.06 (2.7) | -0.53 (-1.1) | 0.01 (0.0) | 0.34 |
  | 2023 | 0.78 (3.5) | 0.04 | 0.58 (1.2) | -0.36 (-0.6) | 0.44 (1.2) | 0.06 |
  | 2024 | 1.49 (4.2) | 0.12 | -0.25 (-0.4) | -0.55 (-0.8) | 0.12 (0.4) | 0.13 |
  | 2025 | 0.96 (5.6) | 0.17 | 2.23 (4.4) | -0.60 (-1.6) | 0.02 (0.1) | 0.26 |
  | 2026 | 1.53 (9.5) | 0.27 | -0.02 (-0.1) | -0.84 (-1.8) | 0.15 (1.6) | 0.29 |

  Reading: ES is significant every year since 2020, NQ given ES in some years (2025 yes, 2026 no), gold only 2019-2020.
  R2 runs from 4 % to 34 %, so most BTC variance stays idiosyncratic. AUDJPY, USDJPY, 2Y, MOVE and VIX were not tested.
  The ES betas and R2 were recomputed on the same bars and agree. The t values came out lower in some years (2020: 2.9,
  2025: 5.0); the cause was not established and no conclusion depends on it.
- Real yields and breakevens [O]: change in DFII10 added to ES, by year 2018 to 2026: |t| <= 1.2 in **every** year.
  T10YIE: t = 2.3 in 2026, 1.8 or less before. No published test was found; commentary only [A]. Treat the real-yield
  effect as unproven.
- AUDUSD [O]: with Yahoo's date label, |t| <= 1.6 in every year; with the label moved by one day, t = 3.0 in 2021 and
  2.8 in 2026. The answer depends on the bar's clock, so it is **unresolved** until AUD is sampled at the ES instant: a
  live example of the calendar trap.

### 2.2 Time-varying betas by Kalman filter (C2)

**Clock.** Let `tau_k` be the TradFi observation instants (one per TradFi session) and `D_k = tau_k - tau_{k-1}` in days
(Monday: 3).

```
y_k = log P(tau_k) - log P(tau_{k-1})      # crypto sampled AT the TradFi instant: hourly crypto history is free
x_k = factor returns over the same interval (tau_{k-1}, tau_k]
```

**Which instant.** Default `tau_k` = 17:00 New York (16:00 CT): the Globex daily close and the FX daily close coincide
there. If a source gives an earlier price (a 15:00 CT settlement, a cash close), sample crypto at that factor's own
stamp and use one common stamp for all of `x_k`, the earliest one; a factor that cannot be sampled there is left out of
`x_k`. H.15 yields never enter `x_k` (published a day late): use ZN futures for rates and keep DFII10 as a lagged state
variable. This needs no intraday TradFi history if the source's stamp is known; for Yahoo daily bars it is not (open
point 5). Never pair a 00:00 UTC crypto close with a New York close.

**State.** `s = [beta (n), u, u_lag]`; `u` is the reverting deviation, `eta` the permanent idiosyncratic noise:

```
y_k    = x_k' beta_k + u_k - u_{k-1} + eta_k ,       eta_k ~ N(0, R D_k)
beta_k = beta_{k-1} + w_k ,                          w_k   ~ N(0, Q_beta D_k)
u_k    = phi^D_k u_{k-1} + eps_k ,                   Var eps_k = s_u^2 (1 - phi^(2 D_k)) / (1 - phi^2)

predict:  s = F s ;  P = F P F' + Q_k         F: beta -> beta ; u -> phi^D u ; u_lag -> old u
observe:  H = [x_k', 1, -1] ;  v = y - H s ;  S = H P H' + R D
update:   K = P H' / S ;  s += K v ;  P = (I - K H) P (I - K H)' + K (R D) K'       (Joseph form)
loglik += -0.5 (log 2 pi S + v^2 / S)
```

Start: `beta` from OLS on a warm-up of 250 sessions and its covariance; `u = 0` with variance `V_u = s_u^2 / (1 -
phi^2)`.

**Signal.** `z_k = u_hat_{k|k} / sqrt(V_u - P_uu)`. The filtered estimate has variance `V_u - P_uu`, not `V_u`: dividing
by `sqrt(V_u)` made |z| so small that the entry threshold was never reached in the prototype [O].

**Weekend (missing regressor).** On a closed day the missing item is `x`, not `y`.
- With `F = I`, n predict-only steps equal one step with `n Q`: an exact identity to test.
- Keep a **checkpoint** (last TradFi instant) and a **provisional branch**. The branch starts from the checkpoint, uses
  `x = 0` with `R' = R D + beta' Sigma_f beta D`, and is discarded at the reopen, when the exact interval-matched update
  runs from the checkpoint. No observation is used twice; the provisional signal is stored as it was known.
- Forward-filled prices give `x = 0` at weekends and a 3-day `x` on Monday against a 1-day `y`: OLS beta converges to
  `beta (4 + 1) / (4 + 3) = 5/7 beta` for equal daily factor variance. Checked: 1.5 becomes 1.08, theory 1.07 [O].

**Setting Q.**
- **Default: random walk with `q_beta` by likelihood**, `Q_k = q_beta D_k I`, in units of beta squared for factors with
  ES-like volatility (multiply by `(sd_ES / sd_j)^2` for factor j). Grid {1e-5, 1e-4, 3e-4, 1e-3, 3e-3, 1e-2} per day,
  together with `(phi, s_u, R)`, on data before the fold only. In the synthetic world likelihood picked 1e-3 in 22 of 25
  cases, inside the grid, with beta RMSE 0.246 against 0.243 for the best q; `q = 1e-6` gave 0.45 because beta lags [O].
- **Alternative: discount, for the beta block only** (never for the OU state, whose Q is fixed by `phi` and `s_u`):
  `P_{k|k-1} = P / delta`, i.e. `W = P (1 - delta) / delta`, typical delta 0.9 to 0.99 [A: Durham DLM notes, opened in
  part, citing West-Harrison 1997]; memory about `1 / (1 - delta)` observations. Apply it **once per observed session**
  whatever `D_k` is: repeated on closed days it inflates P geometrically (3 days at 0.99: 3.1 %). The two rules are
  alternatives; do not combine them.
- **Filter, never smoother**, in any signal. A smoother or an EM fit over the full sample is look-ahead even if the plot
  looks causal.

**Reuse of `kalman_hedge`.** It is causal and correct for its purpose but does not fit here: one regressor; intersects
dates (weekends vanish); R fixed from the warm-up; Q = `delta/(1-delta) I` is scale-dependent and not scaled by elapsed
time; the random-walk intercept absorbs mean reversion. Its `spread` is an innovation, so it is close to white by
construction. Write a new kernel.

**Baseline to beat: cumulated residual.** Trailing 250-session beta, cumulated residual over 60 sessions, AR(1) fit,
s-score (the Avellaneda-Lee style [T]). This is the sensible reading of "OU residual" and it does work when reversion is
strong, but less well than the state model (which was given the true `phi`): net Sharpe 0.00 against 0.31 in the hard
world and 1.36 against 1.75 in the easy one [O].

### 2.3 Orthogonal factors (C1, C9)

- **Default: Gram-Schmidt in a fixed economic order**, coefficients from a trailing window ending at `k-1`: ES, NQ,
  dollar, ZN, gold, VIX. The order matters: Chicago Fed's tech exposure "depends critically on this assignment" [P].
- **Rolling PCA** as an alternative: standardise with trailing moments; eigenvectors of the trailing correlation;
  **match** components to the previous date by maximum `|v_i(t)' v_j(t-1)|`, then flip the sign so the product is
  positive. Skipping the matching swaps factors when eigenvalues cross. If the matched |cosine| < 0.7, mark a break and
  reset P for those betas.
- **Ridge** when names are kept: `b = (X'X + kI)^-1 X'y` on standardised X. A Kalman filter with prior `N(0, R/k I)` and
  `Q = 0` gives the same number: an identity test.
- Hedge ratios must be mapped back to tradable legs: with `f = A x`, `beta_x = A' beta_f`.

### 2.4 OU estimation, bias, variance ratio, half-life (C2)

- AR(1) with intercept: Kendall / Marriott-Pope bias `E[phi_hat] - phi ~ -(1 + 3 phi)/n` [A]. The delta method on `kappa
  = -ln(phi)/h`, including the second-order term, with `T = n h`, gives [T, own derivation]

  ```
  bias(kappa_hat) ~ (5 + 2 e^(kappa h) + e^(2 kappa h)) / (2 T)      (about 4/T; unknown mean)
  ```

  Known mean: `(3 + e^(2 kappa h)) / (2T)`, about `2/T`. Tang-Chen (2009) and Yu (2012) treat this bias, but **neither
  paper could be opened** (HTTP 403), so the formula is not attributed to them here. Simulation, 40 000 paths, h = 1 day
  [O]:

  | True half-life | n | kappa | simulated bias | formula | median raw half-life | median after correction |
  |---|---|---|---|---|---|---|
  | 5 | 250 | 0.139 | 0.0184 | 0.0172 | 4.6 | 5.1 |
  | 10 | 60 | 0.069 | 0.0839 | 0.0691 | 5.2 | 10.9 |
  | 10 | 250 | 0.069 | 0.0177 | 0.0166 | 8.4 | 10.5 |
  | 20 | 120 | 0.035 | 0.0403 | 0.0339 | 10.7 | 22.3 |
  | 20 | 500 | 0.035 | 0.0087 | 0.0081 | 16.8 | 21.0 |

  The bias depends on calendar span T, not on n: intraday sampling does not help.
- Jackknife, two halves: `kappa_J = 2 kappa_full - mean(kappa_half)`. Mean bias falls to -0.002 at n = 250 but the
  standard deviation rises about 21 % (0.0364 against 0.0300) and more on short windows [O]. **Default: subtract the
  formula**; if the result is <= 0 report "no reversion", never a clipped half-life.
- **The half-life filter alone is worthless**, and the bias correction does not rescue it: corrected half-lives of 2 to
  20 days still appear in 33, 26, 21 and 7 % of random walks at n = 60, 90, 120 and 250 [O]. Share of pure random walks
  with an OLS half-life of 1 to 20 days [O]: 77 % (n = 60), 64 % (90), 53 % (120), 19 % (250). Adding a Dickey-Fuller 5
  % test brings each to about 5 %. For a residual of *estimated* betas the usual DF critical values are too loose:
  simulate them by running the same filter on random walks.
- **Variance ratio** (formulas from Zivot's lecture slides [P], which present Lo-MacKinlay):

  ```
  VR(q) = s2(q) / s2(1) ;  s2(1) = sum (r_t - mu)^2 / (T - 1)
  s2(q) = sum_t (r_t(q) - q mu)^2 / m ,  m = q (T - q + 1)(1 - q/T)
  z*(q) = (VR(q) - 1) / sqrt( sum_{j=1}^{q-1} (2(q-j)/q)^2 d_j )
  d_j = sum a_t^2 a_{t-j}^2 / (sum a_t^2)^2 ,  a = r - mu
  ```

  Size at a nominal 5 % under GARCH(1,1) with T = 1000: 5.7, 5.5, 5.1 % for q = 2, 5, 10 [O]. Several q need a joint
  correction (Holm via the existing `adjust_pvalues`, or a bootstrap).
- For the model of 2.2: `VR(q) = [q s_e^2 + 2 V_u (1 - phi^q)] / [q (s_e^2 + 2 V_u (1 - phi))]`, with `s_e^2` the daily
  variance of `eta`. Theory 0.952, 0.904, 0.840 against simulated 0.959, 0.908, 0.837 for q = 5, 10, 20 [O].

### 2.5 Macro announcements (C2 blackout)

- NY Fed Staff Report 1052 [P]: 30-minute windows (-5 to +25 min), Bitcoin sample 2017-2022. Of the **macro** releases
  only core CPI is significant, at 5 %, and that disappears on 2017-2021. Of the **monetary** surprises the FOMC *path*
  factor is negative and significant at 5 % in the 30-minute window (47 observations) and not in the one-hour window;
  target and asset-purchase factors are not significant. The sample ends before the ETFs, so it does not describe today.
  Later work reporting volume and volatility spikes in 2020-2023 was seen only as a snippet [A].
- So a blackout is defensible as **cost and volatility control**, not as alpha. Rule: no new MR entries from 60 min
  before to 120 min after FOMC, CPI and payrolls; existing positions keep their stops; trend is untouched. The widths
  are own choices.
- Event times come from published calendars stored with the date they were known. Surprises need consensus data, which
  is not free.

### 2.6 CME: 24/7 trading and the gap (C3)

**Status today.** Live. Trading began **Fri 2026-05-29, 16:00 CT** on Globex, with a two-hour weekend maintenance
window, more than 7,200 contracts and about 50 m USD on the first weekend [A, press pages opened: Bitcoin Magazine; The
Block agrees on date and volume]. CME's own pages returned 403, so these CME statements are **snippets only** [A]: the
press release is dated 1 June; an earlier text said 16:02 CT; Spot-Quoted futures are excluded; the daily pause is given
as 16:00-16:01 CT in one document and 16:00-17:00 in another; trades from Friday evening to Sunday evening carry the
**next business day's trade date**, and clearing runs on business days only. The launch time and the two-hour weekend
window were read again in Bitcoin Magazine; the trade-date and clearing rules remain snippets.

**What this does to the gap signal.**
1. A gap feature must be bounded to dates before 2026-05-29. After that it has no meaning.
2. Daily settlement series still step from Friday to Monday. Yahoo's `BTC=F` daily bars have **no** Saturday or Sunday
   row after the launch [O]. A "gap" computed from them is an artefact. Add a validity interval per venue calendar in
   the metadata.
3. Yahoo's hourly `BTC=F` is patchy: 18 Saturday bars in the whole period since launch, 9 holes longer than 30 h in 30
   weekends [O]. It cannot measure weekend basis or volume. An actual CME feed (IBKR or paid) is needed.

**Was the gap ever a signal?** No peer-reviewed study was found; "77 %", "90 %", "98 %" fill rates circulate without
method. The right benchmark is the retrace probability of a driftless walk, `P = 2 Phi(-|g| / (sigma sqrt(h)))`. Own
test on Yahoo hourly bars [O], gaps > 0.25 % between Aug 2024 and 28 May 2026, null = same distance and horizon from
ordinary bars of the same series:

| Horizon | n | filled | null | z |
|---|---|---|---|---|
| 23 trading hours | 87 | 58.6 % | 56.8 % | 0.4 |
| 115 | 86 | 86.0 % | 77.7 % | 2.1 |
| 460 | 83 | 95.2 % | 89.2 % | 1.9 |

High fill rates are what a random walk gives. The two longer horizons are nominally suggestive, but windows overlap,
three horizons were tried and no cost is charged: not evidence of an edge. Keep it only as a teaching example of a wrong
null.

### 2.7 Basis, funding, implied vol, COT (C3, C5)

- BIS WP 1087 [P], text of the PDF: carry on crypto-native venues correlates above 90 % with each other but only **60 to
  70 % with CME**. A larger basis predicts lower later spot returns and more negative skew; realised skew is significant
  only for OKEx. **For 1-month CME futures the spot-return regression is insignificant** (the only venue), which the
  authors link partly to CME then having no weekend trading. **At 3 months CME has the largest coefficients in absolute
  value**, so the effect is not only offshore. The cross-venue sample is Aug 2020 to Jan 2022, short and one bull
  market. A 10 % rise in carry predicts sell (short) liquidations higher by 44 % **of total open interest** over the
  next month: the unit is open interest, not a relative change (OKEx data).
- The same paper gives cash-and-carry a Sharpe of about **0.6 before costs and financing spreads** (CME, 1-month), and
  the futures leg at 10x leverage is liquidated in more than half of the months. "Risk-free basis" is wrong.
- Row C5: *extreme contango = crowding* is **supported**, offshore and in 3-month CME futures. *Moderate contango
  confirms* and *backwardation = stress* are **plausible only**: no opened source tests them.
- Definitions: `basis_ann = (F/S - 1) * 365 / days_to_expiry`, minus SOFR; `funding_ann = rate_8h * 3 * 365` (use the
  venue's true interval). Compare on the same horizon: funding is realised and floating, basis is locked. S must be read
  at the time of F.
- Perpetual deviations are large and shrinking (He, Manela, Ross, von Wachter, arXiv 2212.06888 [A]); it is not a CME
  comparison.
- CME against Deribit implied vol or risk reversal: **no source found** for a tradable spread. Vendor reports [A] say
  IBIT and Deribit surfaces differed for most of 2025. No free source of CME option data was found. Leave out.
- **COT.** CME bitcoin (code 133741) is in the **Traders in Financial Futures** report (Socrata `gpe5-46if`); the same
  query on the disaggregated report `72hh-3qpy` returns no rows [O], so `load_cot`'s column map does not apply. Groups:
  dealer, asset manager, leveraged funds, other. On 2026-12-21: open interest 17,633; leveraged funds 4,237 long, 9,510
  short.
- CF Benchmarks [P, interested party] and press [A] attribute leveraged-fund shorts to basis trades. Feature: `lev_net /
  OI` read with the basis: shorts that grow *with* the basis fit arbitrage; shorts that grow while the basis falls may
  be directional (both hypotheses). No forecast sign is assumed.
- ETF flows follow price: DWF Labs, 694 days to 2026-10-16, as reported by ForkLog [A]: correlation 0.54 with the prior
  week's return, 0.09 with the next day, 0.03 with the next week. Not an alpha.

### 2.8 Trend (C4)

- Han, Kang, Ryu [P], market portfolio, 2014-01 to 2023-08, 15 bp: best long-only (28-day look-back, 5-day hold) Sharpe
  1.51 against 0.85 for the market. Entry rule: the look-back return is in the **top third of its own history** (not
  just positive), so it is invested 48 % of the time. **It is the maximum of 20 pairs**; the authors say this
  "introduces a look-ahead bias". All but one long-only pair beat the market; short-only loses in nearly every pair;
  long-short is worse than long-only.
- Zarattini, Pagani, Barbon, SFI 25-80 [A]: Donchian ensemble, top-20 coins, net Sharpe above 1.5, alpha 10.8 % against
  BTC. The full text was not opened, so sample split and trial count are unchecked.
- Own check on BTC-USD daily [O], 15 bp per unit traded, no funding cost; the second period starts after the first
  paper's sample:

  | Rule | Sharpe 2018-09 to 2023-08 | Sharpe 2023-09 to 2026-12 | Max drawdown, second period |
  |---|---|---|---|
  | Buy and hold | 0.73 | 0.61 | -66 % |
  | (28,5) long-only | 1.24 | 0.89 | -26 % |
  | Multi-horizon, long-short | 1.34 | 0.92 | -22 % |
  | Multi-horizon, long-only | 1.58 | 1.02 | -16 % |
  | Vol target alone, no trend | 0.62 | 0.52 | -54 % |

  Settings of the table: (28,5) enters above the expanding 2/3 quantile, five overlapping tranches. The multi-horizon
  and vol-target rows use a **30 % target, leverage cap 1.5 and a 0.1 position buffer**. With the settings proposed in
  4.2 (20 %, cap 1) long-only gives 1.29 / 0.85 and -13 % at a realised volatility of only 9 %.

  Standard errors are 0.45 and 0.55: **the later advantage over buy and hold is not significant**. What survives is the
  smaller drawdown, and most of that is lower exposure: buy and hold scaled to the same realised volatility draws
  down 24 % against 16 % (multi-horizon long-only) and 38 % against 26 % for (28,5). Vol targeting alone does not
  explain it. Always report the hold scaled to equal volatility beside the rule. Expect a net Sharpe well below the
  published 1.5.
- **Signal.** Horizons `h in {14, 28, 56, 112}` days; `s = mean_h tanh( ln(P_t / P_{t-h}) / (sigma_t sqrt(h)) )`, sigma
  = daily EWMA with half-life 20. Default long-only `max(s, 0)`; long-short as an option. `signals/trend.py` (EWMAC with
  an expanding FDM) can be reused; its `MIN_ROWS = 252` and speeds are in rows, so check them for a 365-day year.
- **Macro gate.** No evidence was found in crypto. For equities and futures only secondary summaries were seen [A].
  Specification:

  ```
  m_t = mean of signed z:  -z(63d change DFII10), -z(63d change dollar), -z(63d change HY spread), +z(63d ES return)
        z against the trailing 756 sessions, clipped to +-3, as-of joined
        NaN members dropped ; fewer than 2 members: m = 0
  g_t = 1 + lambda * tanh( sign(s_t) * m_t ) ,   lambda in [0, 0.5] ,  default 0 (off)
  ```

  Smooth, bounded, neutral at 1, one free parameter. Signs are fixed in advance. Accept only if the paired net
  difference against `lambda = 0` passes the validation of 2.12.
- **Carry confirmation**, longs only: `c_t = 1` while the 365-day trailing percentile of `basis - SOFR` is below 0.80,
  falling linearly to 0.5 at 0.95. Supported in sign by BIS WP 1087, thresholds are own choices. No boost for moderate
  contango.

### 2.9 Spillovers and dealer gamma (C6)

- TVP-VAR connectedness (Antonakakis et al. 2020 [P via page extraction], working paper MPRA 78282 [P]): forgetting
  factors 0.99 for coefficients and 0.96 for covariance, VAR(1) by BIC, 12-step horizon, 60-observation OLS prior.

  ```
  A_{t|t-1} = A_{t-1} ;  P_{t|t-1} = P_{t-1} / k1 ;  S_t = k2 S_{t-1} + (1 - k2) e_t e_t'
  psi_ij(H) = S_jj^-1 sum_{h<H} (e_i' B_h S e_j)^2 / sum_{h<H} (e_i' B_h S B_h' e_i) ;  rows normalised to 1
  TCI = 100/N * sum_{i != j} psi_ij ;  NET_i = TO_i - FROM_i
  ```

  Generalised FEVD in the standard Pesaran-Shin form [T]; the extracted text of the paper was damaged at that equation.
  The page also showed a sum to H-1: fix the convention in a test.
- It is a **descriptive** measure: it says who shares shocks, not who leads tradably. Asynchronous closes create false
  lead-lag, so it needs the clock of 2.2. Notebook only, no signal. For lead-lag reuse `leadlag.py` (Hayashi-Yoshida
  handles unequal clocks).
- Dealer gamma: dealer positions are not observed. Public GEX assumes a sign for each open contract; Glassnode infers it
  from taker flow [A]. No academic test for bitcoin was found. **Unverifiable**; if ever built, label it `gex_proxy` and
  keep it out of signals.

### 2.10 Regimes (C7)

- **HMM with exogenous inputs**: transitions `p_ij(t) = softmax_j(a_ij + b_ij' x_{t-1})`, `x` lagged and as-of. Koki,
  Leonardos, Piliouras (arXiv 2011.03741 [P, in part]) find a 4-state non-homogeneous model the best forecaster on BTC,
  ETH, XRP; US yield and VIX have predictive power for all three. The out-of-sample test is 30 points and no trading
  result was seen. Overfitting risk is high: K states and d inputs cost K(K-1)(d+1) transition parameters.
- **Statistical jump model** (Shu, Yu, Mulvey, arXiv 2402.05272 [P]): `min sum_t 0.5 ||x_t - theta_{s_t}||^2 + lambda
  sum_t 1{s_t != s_{t-1}}`, fitted by coordinate descent (centroids; dynamic programming over states; 10 starts).
  **Online**: run the DP over a trailing window ending at t and take the last state. S&P 500 1990-2023, 10 bp, one-day
  delay: Sharpe 0.68, HMM 0.54, buy and hold 0.48; turnover 44 % against 141 %; detection lag about half a month. These
  are **equity indices, not crypto**. Cortese, Kolm, Lindstrom (2023) [P, in part] fit a 3-state sparse version to
  crypto and find return, trend, volume and attention features selected.
- **Choice for v1:** jump model, K = 2, on standardised downside deviation (half-life 10) and Sortino ratios (half-lives
  20 and 60), the paper's features. `regime.hmm_filter` as the baseline. It is univariate, has fixed parameters after
  the first window and no inputs, so inputs require new code. Penalty grid {5, 15, 35, 70, 150} as in the paper's Table
  3, chosen on past data by the online (not in-sample) states; the paper's values are for equities, so expect others.
  Its 3000-day window and 12 + 8 years do not fit crypto. Own starting choice: train on the last 1000 days (at least
  730), refit monthly, choose the penalty on the online states of the trailing 730 days, two states only.
- **Smoothing without look-ahead.** Hysteresis: enter stress at `p >= 0.7`, leave at `p <= 0.4`. Trailing majority vote
  over odd k: a clean switch shows after `(k+1)/2` observations; a **centred** vote is look-ahead. For the jump model
  the penalty already does this: do not stack both.
- Trap: a full-sample Viterbi path or smoothed probabilities in a backtest. Test: truncating the data at t must not
  change states <= t.

### 2.11 Calendars and the as-of join (C9)

Every exogenous row carries `obs_time` (UTC instant the value describes), `avail_time` (UTC instant it could be read)
and `source`. Join on **`avail_time + latency <= decision_time`**, backward, with a maximum age per series; also return
`age`. Never join on `obs_time`. A stale value is NaN, not an old number.

| Series | obs_time | avail_time rule | Basis |
|---|---|---|---|
| CME crypto settlement | 15:00 CT (VWAP 14:59-15:00) | same day, after publication; use + 60 min | snippets [A] |
| CME session change | 16:00 CT | same | [A] |
| CME final settlement (BRR) | 16:00 London | same day | [A] |
| FX daily bar | 17:00 New York | bar close + latency | market convention [T] |
| DGS2, DGS10, DFII10 (H.15) | US session close | **next business day 16:15 New York** (see below) | Fed page [P] + probe [O] |
| T10YIE, T10Y2Y (FRED spreads) | US session close | same evening; use + 1 day | probe [O] |
| COT (TFF) to 2026-12-08 | Tuesday | **15:30 New York on the release date** (normally Friday) | CFTC page [P] |
| COT (TFF) from 2026-12-14 | Mon / Wed | 15:30 New York, normally Wed / Fri; use the calendar | CFTC [P] |

- Probe at 2026-12-24 08:22 UTC [O]: DGS2, DGS10, DFII10, VIXCLS, SOFR and the HY spread ended on 22 Dec; T10YIE and
  T10Y2Y already had 23 Dec; DTWEXBGS ended on 18 Dec. This fits the 16:15 next-business-day rule for H.15; the rule
  itself is an inference from the page and one probe. **The lag is per series, not one "FRED lag".** Record
  `first_seen_at` on every download so that real availability replaces the rule over time.
- `BAMLH0A0HYM2` (HY spread) on FRED now holds only **3 years** of history (starts 2023-12-26; FRED states the change
  took effect in April 2026) [O]. The z-score window of 756 sessions therefore cannot be filled before it: archive it
  now, or use VIX.
- **COT is semiweekly since 2026-12-16** (CFTC releases 9316-26 and 9336-26 [P]): Monday positions are published on
  Wednesday, Wednesday positions on Friday, 15:30 New York; the lag falls from three days to two; TFF included. The API
  agrees: report dates 2026-12-08 (Tue), 12-14 (Mon), 12-16 (Wed), 12-21 (Mon) [O]. Holidays move releases, and the 2027
  calendar is tentative. Consequences for the loader:
  - A fixed `COT_LAG_DAYS = 4` and a 156-row window are wrong: after the change 156 rows are about 1.5 years, not 3.
  - Windows and z-scores in **calendar time**; differences divided by elapsed days (2 or 5, before 7).
  - Release dates come from the stored CFTC calendar, with a validity interval per cadence.
- **Daylight saving.** Store zone names (`America/Chicago`, `America/New_York`, `Europe/London`), convert with
  `zoneinfo`, never fixed offsets. 15:00 CT is 21:00 UTC in winter and 20:00 in summer. The US changes on the second
  Sunday of March and first of November, the EU on the last Sundays of March and October [A]: for some weeks the New
  York-London distance is 4 h. On Windows `zoneinfo` needs `tzdata`.
- `exogenous.align_release` has the right idea but is timezone-naive and daily, and it admits a value released at any
  hour of the decision date. Write a UTC-instant version.
- Revisions: yields and spreads are rarely revised; macro aggregates are. Reuse `vintages.py` for the latter.

### 2.12 Costs and data snooping (C9)

- Costs to charge: fee and half-spread per side on *each* leg (crypto plus hedge legs), funding on perpetuals at each
  stamp, roll of futures, margin financing. A beta hedge multiplies turnover by about `1 + |beta|`.
- `validation.py` has deflated Sharpe, PBO by CSCV, Reality Check / SPA, purged K-fold with embargo and walk-forward; it
  has **no CPCV path generator**. Purge at least the longest label plus the MR holding time. Log every trial, including
  rejected gates.
- Few effective observations: with 3.3 years the standard error of an annual Sharpe is about 0.55. Most rows of part C
  cannot be decided by crypto history alone. Prefer simple priors to tuning.

**What survives, what does not.**

| Idea | Status |
|---|---|
| Long-biased multi-horizon trend with vol target | Best supported; net-of-cost; magnitude overstated in print |
| Equity beta for hedging and risk | Supported in sample, time-varying; not an alpha |
| Extreme carry reduces longs | Supported in sign, short sample; offshore, and CME at 3 months |
| Regime filter to cut drawdown | Supported on equity indices; plausible for crypto |
| Residual mean reversion against macro factors | Plausible; no net-of-cost evidence found |
| Macro gate, COT signal, curve "confirmation", CME-Deribit vol spread | Plausible or untested |
| CME gap | Dead by construction since 2026-05-29; earlier evidence no better than chance |

## 3. Claims table

| Row | Claim | Verdict | Source or evidence |
|---|---|---|---|
| C1 | Macro set explains BTC | partly | Equity yes; Treasury no; gold near zero; NQ given ES unstable (Chicago Fed; own table) |
| C1 | Real yields, AUD, AUDJPY, MOVE drive BTC | unverifiable | Own check: DFII10 never significant given ES; AUD depends on the bar clock; rest untested |
| C2 | Time-varying betas on orthogonal factors | confirmed | Beta breaks shown; the orthogonalisation order matters |
| C2 | Predict-only steps when TradFi is closed | partly | Right for beta; the crypto return must be accumulated over the same interval |
| C2 | OU on the Kalman residual | partly | Wrong for innovations (white); works on a cumulated residual, better as a state |
| C2 | Half-life filter selects reverting residuals | wrong | 77 % of random walks pass at n = 60 (own simulation) |
| C2 | OU bias check | confirmed | About 4/T upward; own derivation and simulation; Tang-Chen and Yu not opened |
| C2 | Macro-event blackout | partly | Volatility control; only core CPI and the FOMC path factor respond (NY Fed) |
| C3 | CME basis against offshore funding | partly | Segmentation confirmed (correlation 60-70 %); tradable edge net of costs not shown |
| C3 | Conditioned CME gap | wrong | 24/7 since 2026-05-29; before that close to the random-walk null |
| C3 | CME against Deribit IV / risk reversal | unverifiable | No study and no free CME option data found |
| C3 | COT read together with ETF flows | partly | Shorts are largely basis trades; flows follow price |
| C4 | Multi-horizon TSMOM x vol target | partly | Han-Kang-Ryu: best of 20 in-sample single-horizon pairs; own later check positive, not significant |
| C4 | Macro gate improves it | unverifiable | No crypto evidence found |
| C5 | Extreme contango = crowding | partly | BIS: lower later returns, worse skew; CME weak at 1 m, not at 3 m |
| C5 | Moderate contango confirms; backwardation = stress | unverifiable | Heuristics only |
| C6 | TVP-VAR spillovers | partly | Method confirmed; descriptive, not a trading signal |
| C6 | Dealer net gamma regime | unverifiable | Positions unobserved; proxies only |
| C7 | HMM with exogenous inputs | partly | Better density forecasts on a very small test; no trading evidence seen |
| C7 | Majority vote or hysteresis | confirmed | If trailing; the jump penalty is the better-tested alternative (equities) |
| C8 | Regime + MR + trend + risk layers | partly | Sound design; no evidence for the whole; MR book must earn its place |
| C9 | As-of joins, filter not smoother, lags, collinearity, snooping, roll | confirmed | Beta falls to 5/7 in the planted world; FRED probe; Chicago Fed; authors' own caveat |

## 4. Recommendation

### 4.1 Build in v1

| Item | Data | Free? |
|---|---|---|
| UTC as-of join with `obs_time`, `avail_time`, `first_seen_at`, maximum age | any | yes |
| Venue calendars with validity intervals (CME before and after 2026-05-29) | metadata | yes |
| Multi-factor Kalman kernel with elapsed time, checkpoint and provisional branch, OU state | hourly crypto; daily ES, NQ, GC, DXY | yes (Yahoo, unofficial; exchange APIs) |
| Factor builder: Gram-Schmidt, rolling PCA with matching | same | yes |
| OU tools: corrected kappa, VR z*, simulated critical values | none | yes |
| Trend book: multi-horizon, long-only default | crypto daily | yes |
| Carry haircut on longs | perpetual funding, dated futures, SOFR (FRED) | yes offshore; CME curve patchy |
| Jump-model regime with online inference | crypto daily | yes |
| COT TFF loader: release calendar, two cadences, calendar-time windows | CFTC Socrata | yes |
| Event calendar for the blackout | Fed, BLS schedules | yes |

### 4.2 Architecture to test (C8)

Decision once a day at 00:15 UTC (the MR state is the provisional branch from the last TradFi instant); all inputs
as-of. Units: fraction of equity per coin. `sigma` is annual, 365 days.

```
1 DATA     as_of(t) -> crypto returns, x_k, basis, funding, macro, ages.
             any stale mandatory input: that book holds, no new entry
2 REGIME   r_t in {calm, stress}: jump model, trailing window, one-day delay.
             w_trend = 1.0 in both ;  w_mr = 1.0 calm, 0 stress (exits still allowed)
3 TREND    s  = mean_h tanh(ln(P/P_-h) / (sigma_d sqrt h)), h = 14, 28, 56, 112 ;  long-only: max(s, 0)
           q_T = clip( s * g(m) * c * sig_T / sigma , -L, L )
           g = 1 by default ; c = carry haircut ; sig_T = 0.20 ; L = 1
4 MR       fit (phi, s_u, R, q_beta) on the last 1000 sessions (min 500), refit every 63 ; kappa corrected (2.4)
           tradable only if: likelihood ratio against "no OU state" above its simulated 95 % value
                             AND corrected half-life in [2, 20] days AND expected edge > 2 x round-trip cost
             edge = |u_hat| (1 - phi^H),  H = one half-life
           enter -sign(u_hat) at |z| >= 1.25 ; exit at |z| <= 0.5 or sign change
           stop at |z| >= 3.5 or age > 3 half-lives
           no entry in the blackout window ; q_M = direction * sig_M / sigma_resid, sig_M = 0.05
           hedge legs: -q_M * beta_x on ES (others only if |beta| > 2 standard errors)
           no new entry while hedges are closed
5 COMBINE  q* = w_trend q_T + w_mr q_M ; scale to book volatility 0.20 with a trailing shrunk covariance ; gross <= 1.5
6 EXECUTE  trade only if |q* - q| > 0.10 * max(|q*|, 0.25) ; then trade to the band edge ; costs on every leg
7 RISK     daily loss > 4 sigma_day or data failure: halve and freeze entries for 1 day ; drawdown > 20 %: gross x 0.5
```

The two alphas are orthogonal by construction only if the MR book trades the hedged residual. Report the realised
correlation, and each book alone, together, and with each overlay removed. All thresholds without a citation in section
2 are own starting values, chosen without fitting to crypto data.

### 4.3 Later

TVP-VAR connectedness notebook; HMM with inputs; macro gate activation (only after validation); CPCV paths; CME-offshore
basis monitor when an IBKR feed exists; sparse jump model.

### 4.4 Leave out

- CME gap signal: the mechanism ended.
- Dealer gamma signal: positions are unobservable.
- CME-Deribit vol spread: no free data found, no evidence.
- ETF flow alpha: flows follow price.
- COT as a directional sign.
- Consensus-surprise signals: no free consensus history found.

## 5. Tests with a planted answer

### 5.1 Exact or closed-form

| Test | Expected |
|---|---|
| n predict-only steps against one step with elapsed time n (beta block) | equal to 1e-12 |
| Kalman with Q = 0 and prior N(0, R/k I) against ridge | equal to 1e-10 |
| Provisional weekend branch, then reopen | checkpoint state identical with and without the branch |
| Append future rows, or change them | every output at rows <= t unchanged (filter, PCA, z-scores, regime) |
| Constant beta 1.5, forward-filled weekends | naive OLS near 1.07 (5/7); interval-matched near 1.50 |
| Barrier: driftless walk, g in sigma units | fill rate `2 Phi(-g / sqrt h)`; 0.838, 0.540, 0.307 for g = 1, 3, 5 with h = 24 (minute grid: 0.830, 0.536, 0.303) |
| TVP-VAR rows of psi | sum to 1; independent series give TCI near 0 |
| Jump model, lambda = 0 / very large | k-means assignment / one single state |
| DST: 15:00 CT on 2026-03-06 and 2026-03-09 | 21:00 UTC and 20:00 UTC |
| Value with avail_time one second after the decision | not visible |

### 5.2 Synthetic world

Daily, 430 weeks, weekends closed for factors but with latent factor moves; factor sd 1 %/day; `beta_t = 1.2 + 0.6 sin(2
pi t / 1500)`; OU half-life 8 days. The table is what the prototype produced [O], 25 worlds, true `phi, s_u, R`, q by
likelihood, 10 bp per leg:

| World (daily sd) | corr(u_hat, u) | innovation variance, lag-1 autocorrelation | MR Sharpe gross / net | Null Sharpe gross / net |
|---|---|---|---|---|
| Hard: s_u 1.2 %, eta 1.8 % | 0.32 | 1.00, 0.00 | 0.51 / 0.31 | -0.02 / -0.21 |
| Easy: s_u 2.0 %, eta 0.8 % | 0.69 | 0.99, 0.00 | 1.94 / 1.74 | -0.06 / -0.19 |

Null = the OU term replaced by permanent shocks of the same daily size. This is the **ungated** book: entry and exit
rules of 4.2 without stop, regime switch or statistical gates, deciding at the TradFi instant, q picked on the whole
sample, which flatters it. The Sharpe spread across worlds is about 0.3. **Lesson:** with plausible idiosyncratic noise
the reverting part is barely visible *even with known parameters*; the live edge will be lower. In the hard world VR(20)
rejects in 61 % of 8-year samples (one-sided 5 %).

Likelihood ratio for "OU state against none", 40 worlds each, grid over half-life and variance share, `q_beta = 1e-3`
[O]: hard world, null 95 % value 2.2, planted median 4.3, power 72 %; easy world, 3.3, 53, 100 %. With a far too small
`q_beta` (3e-6; 20 worlds, another grid) the null 90 % value was 4.6: probably beta misfit taken for reversion. Four
years of data, as in 4.2, give less power than these eight.

Suggested checks, seeded, averaged over at least 25 worlds:
- **Kernel** (planted worlds only): beta RMSE < 0.30; innovation variance in [0.95, 1.05]; absolute lag-1
  autocorrelation < 0.03. In the easy null world the model is misspecified: 1.05 and 0.11 are normal there.
- **Ungated book:** easy-world net Sharpe > 1.2; null gross Sharpe within 0.2 of zero; null net Sharpe below zero,
  over at least 200 worlds (its mean is about -0.1 with a spread of 0.37, so 25 worlds would fail about one time in
  ten).
- **Gate alone:** opens in at most 10 % of null worlds and in at least 90 % of easy worlds; report the hard-world rate,
  do not require one.
- **Not prototyped:** planted trend (drift switching sign), one stress regime (volatility x 2.5), and a macro series
  that truly gates the trend in world A and not in world B: the gate must be accepted in A and rejected in B.

### 5.3 Published values

Connectedness: no reference numbers were extracted. VR z*: size near 5 % under GARCH. OU bias: table in 2.4.

## 6. Sources

Opened, at least in the parts used:
- Chicago Fed WP 2026-16: <https://www.chicagofed.org/-/media/publications/working-papers/2026/wp2026-16.pdf?sc_lang=en>
  (equity beta, breaks)
- NY Fed SR 1052: <https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr1052.pdf> - macro news
  response.
- BIS WP 1087: <https://www.bis.org/publications/working-paper-1087-crypto-carry.pdf> - carry, crash risk,
  cash-and-carry.
- Hong et al.: <https://arxiv.org/pdf/2512.12815v1> - correlations after the ETFs.
- Han, Kang, Ryu:
  <https://acfr.aut.ac.nz/__data/assets/pdf_file/0009/918729/Time_Series_and_Cross_Sectional_Momentum_in_the_Cryptocurrency_Market_with_IA.pdf>
  (TSMOM)
- Shu, Yu, Mulvey: <https://arxiv.org/pdf/2402.05272v3> - jump model.
- Cortese, Kolm, Lindstrom: <https://link.springer.com/content/pdf/10.1007/s42521-023-00085-x.pdf> - crypto states
  (searched, not read in full).
- Koki, Leonardos, Piliouras: <https://arxiv.org/pdf/2011.03741> - HMM with inputs (searched, not read in full).
- Antonakakis et al.: <https://www.mdpi.com/1911-8074/13/4/84> and <https://mpra.ub.uni-muenchen.de/78282/> - TVP-VAR
  connectedness.
- Zivot, slides: <https://faculty.washington.edu/ezivot/econ589/returnpredictabilitySlides.pdf> - variance ratio
  formulas.
- Durham DLM notes: <https://maths.dur.ac.uk/stats/people/jcr/DLM/dlm7.pdf> - discount factors.
- CF Benchmarks, "Revisiting the Bitcoin Basis":
  <https://cfbinfo.cfbenchmarks.com/hubfs/Files%20-%20CF%20Benchmarks/Keep_Research%20and%20Collateral/Revisiting%20the%20Bitcoin%20Basis.pdf>
  - leveraged-fund shorts, basis history.
- Bitcoin Magazine: <https://bitcoinmagazine.com/news/cme-group-goes-live-with-24-7-crypto>; The Block:
  <https://www.theblock.co/post/403304/cme-groups-crypto-derivatives-50-million> - 24/7 launch.
- H.15: <https://www.federalreserve.gov/releases/h15/>; CFTC:
  <https://www.cftc.gov/MarketReports/CommitmentsofTraders/ReleaseSchedule/index.htm> - publication times; semiweekly
  COT: <https://www.cftc.gov/PressRoom/PressReleases/9316-26>, <https://www.cftc.gov/PressRoom/PressReleases/9336-26>.
- CFTC API `https://publicreporting.cftc.gov/resource/gpe5-46if.json`; FRED
  `https://fred.stlouisfed.org/graph/fredgraph.csv?id=...`; Yahoo chart API (unofficial) - probes.

Abstract, secondary or snippet only: Zarattini et al. <https://ideas.repec.org/p/chf/rpseri/rp2580.html>; He et al.
<https://arxiv.org/abs/2212.06888>; DWF Labs via
<https://forklog.com/en/dwf-labs-questions-whether-etf-flows-predict-bitcoins-future-price-moves/>; Hedgeweek on COT
<https://hedgeweek.com/news/hedge-funds-unwind-bitcoin-basis-trades-as-cme-short-positions-fall-89>; Kendall and
Marriott-Pope via <https://mpra.ub.uni-muenchen.de/26550/1/MPRA_paper_26550.pdf>; CME FAQ, clearing guidelines and
rulebook (403). Not opened: Tang-Chen (2009), Yu (2012), Lo-MacKinlay (1988), West-Harrison (1997), Liu-Tsyvinski
(2021).

## 7. Open points

1. CME pages must be read by hand: exact maintenance windows, trade-date rule, settlement on weekends, open-interest
   dates.
2. Weekend CME depth: one outlet (snippet) reports 6.2 bn USD of weekend notional in six months; not verified.
3. Tang-Chen and Yu formulas should be compared with 2.4 when a copy is available.
4. Closed: COT moved to a semiweekly schedule on 2026-12-16 (2.11). Still open: whether z-scores computed across the
   change of cadence are comparable; the new series has only three reports so far.
5. Yahoo daily futures bars had closes outside the high-low range on several December rows [O]: settlement against last
   trade. Decide which price is "close", and whether Yahoo is acceptable at all for futures.
6. AUDJPY, USDJPY, 2Y, MOVE and VIX betas were not estimated; AUDUSD needs a common clock.
7. The own gap, beta and trend checks are single-source and exploratory: repeat them with stored data before quoting
   them.
8. Likelihood-ratio critical values for the OU state need simulation per window length (the parameter is on the
   boundary).

## Verification (2026-12-24)

A second pass tried to refute the statements the design rests on. "Recomputed" means independent code; where the input
was the researcher's downloaded data, that is said.

**Changed**

| Topic | What changed |
|---|---|
| COT cadence (2.11, 2.7, 4.1, open point 4) | Semiweekly since 2026-12-16; lag, window and loader rules rewritten |
| BIS WP 1087 (2.7, 2.12, C5) | 3-month CME coefficients are the largest; 44 % is in units of open interest |
| NY Fed SR 1052 (2.5, C2) | The FOMC path surprise is also significant in the 30-minute window |
| Hong et al. (2.1) | No break in the S&P beta at Jan 2024 (p = 0.867) added |
| Trend table (2.8) | Settings stated, vol-target-only row added, drawdown compared at equal volatility |
| Half-life filter (2.4) | Pass rates after bias correction added: still 7 to 33 % |
| Synthetic tests (5.2) | Kernel check limited to planted worlds; the null net check needs about 200 worlds |

**Checked and found right**

| Claim | How |
|---|---|
| Kalman form, `V_u - P_uu`, table 5.2 | Recoded from the text, 200 worlds: 0.57 / 0.37 and 1.97 / 1.78 |
| 5/7 weekend bias, OU bias formula, half-life pass rates, VR size | Symbolic derivation and simulation |
| Barrier fill values, VR model values | Closed form; the "minute grid" values match a continuity correction |
| Trend table | Rerun on the researcher's Yahoo file: all four original rows reproduced |
| ES betas by year | Recomputed on the researcher's Yahoo files |
| Chicago Fed, BIS, Hong, Shu, Koki, Han-Kang-Ryu | Read in the papers; the last in the stored copy (403 today) |
| TVP-VAR values 0.99 and 0.96, 60-month prior | MDPI page through extraction; the 2017 draft uses 0.99 twice |
| FRED lags by series, HY spread from 2023-12-26 | Same requests repeated at 08:40 UTC |
| COT market code, report, values of 2026-12-21 | Socrata query repeated |
| Yahoo `BTC=F`: no weekend daily rows, closes outside the range | Same requests repeated |
| 24/7 launch, 7,200 contracts, USD 50m | The Block and Bitcoin Magazine opened |

**Not checked:** CME's own pages (no answer or 403; trade-date and clearing rules stay snippets); the gap table and the
likelihood-ratio powers (scripts read, not rerun); regressions with NQ, DXY and gold; Tang-Chen, Yu, Zarattini, DWF
Labs and He et al. beyond what section 6 states; the page-damaged GFEVD formula; which of the two TVP-VAR factors
belongs to the coefficients (0.99 is assumed, the draft's text and formula disagree on the labels).

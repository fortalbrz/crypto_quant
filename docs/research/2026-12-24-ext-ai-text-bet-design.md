# Text, attention and AI (D6); bet design (D7)

Research note, 2026-12-24. Design stage, no code. Evidence labels: **[full]** opened and read in the relevant parts;
**[abs]** abstract or record only; **[snip]** search snippet or secondary source only, so confirm before relying on it;
**[own]** derived or simulated here (scratch scripts, fixed seeds). Papers marked arXiv are preprints.

## 1. Verdict
- **Put the v1 effort into bet design (D7)**: labels, sizing, monitoring, stops. Deterministic, with exact tests.
- **Meta-labelling filters, it does not create alpha.** Crypto evidence is one five-quarter study without slippage.
- **Decay is slow to see**: Sharpe 1 falling to 0 takes about 2 years to detect at one false alarm in 7 years; a daily
  look at "PSR > 95 %" raises false alarms in 26 % of one-year records.
- **Zero-shot foundation models**: no consistent edge on returns, and a net loss on hourly BTC; on volatility 1 to 2 %
  at best, and that disappears at 1 and 5 days once the benchmark's level is adjusted. A study, not a module.
- **LLM trading agents are hype so far.** Useful result: refuse backtests that predate the model.
- **Fear and Greed is about 70 % past return and volatility.** Free since 2018: a study, not a signal.
- **Prediction markets stay out of v1**: neither API could be reached from the author's network (section 2.4).

## 2. Findings

### 2.1 Sentiment and attention
**Crypto Fear and Greed (alternative.me).** Weights: volatility 25 %, momentum/volume 25 %, social 15 %, surveys 15 %
(paused), dominance 10 %, Google Trends 10 %. So at least half is a transform of price and volume [full, web page].
- Tested: `GET https://api.alternative.me/fng/?limit=0&format=json` returned 3,245 daily values, 2018-02-01 to
  2026-12-24, stamped 00:00 UTC, with gaps on 2018-04-14 to 16 and 2024-10-26. Commercial use allowed with attribution
  beside the data.
- He et al. (2023) report significant in- and out-of-sample power at 1 day to 1 week [abs].
- Probe [own], BTCUSDT daily closes, expanding regressions from observation 730, about 2,500 forecasts:
  - correlation of the level with the past 30-day return 0.72, 60-day 0.77; R2 on past 7/30/90-day returns and 30-day
    volatility **0.70**;
  - out-of-sample R2 against the historical mean +0.12 % (1 day) and +0.31 % (7 days), Clark-West t 1.61 and 1.26; at
    30 days -2.1 %;
  - the slope is **positive**: it acts as momentum. "Buy extreme fear" (long if index <= 25, 10 bp per unit of
    turnover) had net Sharpe -0.07; long if index >= 50 had 0.64; plain 30-day momentum 0.69; buy and hold 0.29.
  - This is one asset, one path and no multiplicity correction. It is weaker than He et al. claim, not a refutation.
- Traps: whether the history was ever revised is unknown; the method changed (surveys paused). Store a daily snapshot.

**Attention.** Liu and Tsyvinski report that Google searches and tweets predict weekly returns [snip]. A 2026 review
quotes Yae and Tian (2022): well-known in-sample predictors, attention included, fail out of sample [snip].
- Google Trends numbers are a *sample*. Re-drawing the same query 40 times for 24 published papers shrank t-statistics
  by 31 % over 3,640 estimates (IZA DP 18892) [abs]. The website also rescales to 0-100 on each request, so the peak of
  the window leaks into every earlier value. An official API with stable scaling is an alpha with restricted access
  [snip].
- **Wikipedia page views are the clean substitute**: counts, not samples, not rescaled. Tested:
  `https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article` +
  `/en.wikipedia/all-access/user/Bitcoin/daily/20150701/20261223` returned 4,194 days. The value for 12-23 was there at
  08:20 UTC on 12-24: lag one full day.

**Social media.** Tweets by 180 influencers were followed by average returns of -2.24 % (10 days) and -6.53 % (30 days)
[snip]: a reason to avoid promoted small caps, not an easy short. Reddit's public JSON answered 403.

**News.** CoinDesk and Cointelegraph RSS answered 200, but a feed has only recent items: **no history**, the archive
must be collected forward. GDELT DOC answered one one-week query, then 429 (its rule is one request per 5 seconds). Its
historical depth is therefore **not verified**.

### 2.2 LLM signals and agents
**Knowledge-cutoff leakage is the central fact.**
- Lopez-Lira, Tang and Zhu: before the cutoff, skill cannot be identified, because any output is consistent with
  memory. Instructions to ignore the future fail, masking names and dates fails, and embeddings leak too [abs].
- Gao, Jiang and Yan give a test [full]. Ask a *date-only* recall question, `LAP = P(up) + P(down)` against "unknown",
  then regress the outcome on `f`, `LAP` and `f x LAP`. A positive interaction flags contamination. After the cutoff
  the largest LAP over 7,806 queries was below 1e-4, and the interaction vanished.
- He et al. put look-ahead at 13 % of pre-cutoff Sharpe (one-sided 95 % bound 46 %) with annual model vintages [abs].
  DatedGPT finds a look-ahead premium of 26.4 bp per standard deviation [abs]. The size is disputed; the rule is not.

**Post-cutoff, net of cost (US stocks).** Lopez-Lira and Tang (v6) [full]: the headline long-short Sharpe fell from
6.54 (2021Q4) to 3.68 (2022), 2.33 (2023) and 1.22 (January-May 2024), gross. It is unprofitable at 20 bp per round
trip, and at 10 bp the Sharpe is 1.29 against 2.97 gross. I found no equivalent clean, net, post-cutoff study for
crypto.

**Live agents.**
- Agent Market Arena, 2025-08-01 to 09-30 [full]: InvestorAgent lost on BTC with all five models (-1.2 % to -7.1 %)
  while buy and hold made +0.66 %. That is the worst case, not the average: on the same table TradeAgent with Gemini
  made +5.0 % on BTC, and HedgeFundAgent +39.7 % on ETH against +18.6 %. But HedgeFundAgent's rows are identical for
  every model, so read that table with care. Two months only.
- AI-Trader [full, parts], crypto, **1 to 14 November 2025 only**: six agents from -12.2 % to -18.6 % while the index
  baseline fell **14.3 %**; one of six beat it. This says "no edge over the index", not "agents lose money".
- The largest live record found [abs], arXiv 2609.05663: 500 to 599 user-made agents on Hyperliquid perpetuals, June to
  August 2026. Not profitable, 41 % winning round trips against 50 % for matched retail traders, no directional edge;
  decision quality not distinguishable between frontier models.
- StockBench: most models fail to beat buy and hold [abs]. Alpha Arena, real money on Hyperliquid, 17 days, six models:
  two up, four down in the press reports; nof1's own post returned 404 [snip].
- A review with cutoff 2026-08-31 finds no general AI architecture with persistent, capacity-aware net alpha [full,
  parts].
- Arithmetic [own]: over 17 days the standard error of an annual Sharpe is `sqrt(365/17)` = 4.6. Such contests rank
  luck.

**The defensible LLM use is research assistance under a fixed evaluator.** Huang et al. let an agent propose factors in
a restricted language with fixed splits: Sharpe 1.55 in 2024-2026 after 5 bp one way, but the value-weighted version
performs poorly [full]. Two warnings: 5 bp is cheap for illiquid tokens, and a model that has read about 2024-25 can
propose what worked then. The paper's walls stop code leakage, not this. Every proposal must count as a trial in the
deflated Sharpe.

### 2.3 Time-series foundation models
**Returns.**
- Preregistered study on NQ and ES futures, 5 to 120 minutes [full]: **0 of 160** cells beat no-change on a blind set,
  SPA p = 1.000, for Chronos-Bolt, Chronos-2, TimesFM 2.5, Moirai 2.0 and TiRex. Kronos, tested separately, showed a
  daily rank signal that did not survive translation into positions or a later sample.
- Rahimikia et al., daily excess returns [full, parts]: zero-shot Chronos (Large) R2 -1.37 % at 512 days, long-short
  Sharpe 2.92 against 6.39 for CatBoost. Zero-shot Toto comes close at 6.10. None beats the tree benchmark
  consistently, and all figures are equal-weight, daily rebalanced and **gross**.
- **Hourly bitcoin, 2018 to 2025** [full, parts], arXiv 2612.03609: frozen Chronos, Chronos-2, Moirai, TimesFM, TiRex,
  Toto and TTM. Every family has a higher one-hour error than the last price, and at 10 bp per unit of turnover all
  seven yearly-selected procedures lose, -6.8 % to -47.0 %. Its intervals against active controls contain zero. No
  volatility test and no Kronos.
- Five US stocks: gains over the random walk "small and sparse"; significant in 2 cases [abs].

**Volatility.** Brini, 50 assets (stocks, FX, futures; **no crypto**) [full]: only TTM (< 1M parameters) beats Log-HAR
at 1, 5 and 22 days, by 1.1 to 1.6 % of QLIKE. The equal-weight mean of TTM and Log-HAR matches the best model.
**The gain is fragile**: under either of the paper's level adjustments TTM no longer beats Log-HAR at 1 and 5 days,
only at 22. So the primary test must score forecasts adjusted the same way. At 5 minutes on NQ/ES one model beats HAR
but loses to a causal EWMA (QLIKE ratio 1.016) [full]. **Always include the EWMA baseline.** Goel et al. find that
TimesFM needs incremental fine-tuning to beat econometric models [abs].

**Kronos.** Trained on 45 exchanges including Binance perpetual swaps, data to June 2024, tests from July 2024 [full].
Its crypto evidence is the authors' own rank metrics. The preregistered study shows that within-day RankIC also rewards
a trivial revert-to-mean rule (+0.35 at 30 minutes). I found no independent crypto evaluation: a real gap for a study.

**Licences and dates** (Hugging Face metadata read today). The date is when the repository was created: a *lower
bound*. The safe start of a clean test is the date of the last commit that changed the **weights file** (corrected: not
the date of the last repository commit, which is often a README edit).

| Model | Weights licence | Parameters | Repo created (lower bound) |
|---|---|---|---|
| `amazon/chronos-3-*` (tiny to large) | Apache-2.0 | 25M to 1.5B | 2026-11-27 (weights 2026-11-30); **documented cutoff 2025-01-15** |
| `amazon/chronos-3-synth-*` | Apache-2.0 | 25M to 1.5B | 2026-12-18; **trained on synthetic data only** |
| `amazon/chronos-2` | Apache-2.0 | 119M | 2025-10-30 (weights unchanged since) |
| `google/timesfm-2.5-200m-pytorch` | Apache-2.0 | 231M | 2025-09-02 (weights 2025-10-01) |
| `google/timesfm-3.0-pytorch` | **non-commercial, non-production** | not read | 2026-08-24 |
| `Salesforce/moirai-2.0-R-small` | **CC-BY-NC-4.0** | 11M | 2025-08-06 |
| `NeoQuasar/Kronos-small`, `-base` | MIT | 25M, 102M | 2025-06-30 (data to 2024-06) |
| `ibm-granite/granite-timeseries-ttm-r2` | Apache-2.0 | 0.8M | 2024-10-08 (weights 2024-10-09, main branch) |
| `Datadog/Toto-2.0-*` | Apache-2.0 | 4M to 2.5B | 2026-04-14 (some later) |
| `NX-AI/TiRex-2` | Apache-2.0 | 83M | 2026-06-16 |
| `NX-AI/TiRex` (first) | NX-AI community licence | not read | 2025-05-26 |

Pin the commit hash. The `chronos-2` commits of 2026-12-17 only edit the README, which now points to **Chronos-3**
(released December 2026, missed by the first version of this note). With the old rule the clean window would have
shrunk from 14 months to one week. Most training corpora do not list their series, so "zero-shot" on old BTC data may
be memory. **Chronos-3 is the exception**: its card states the cutoff and lists its sources; a text search finds no
crypto price source, but there are CFTC reports and Wikimedia data. The **synthetic-only twin saw no real-world data,
per its card [page]**, a vendor statement we cannot test; if it holds, the full history from 2017 is usable, and real
minus synthetic measures what real data adds.

### 2.4 Prediction markets
**Access.** On 2026-12-24 none of `gamma-api`, `clob`, `data-api`, `docs` (polymarket.com) or `api.elections`,
`external-api`, `docs` (kalshi.com) resolved in DNS, while other hosts did. Brazilian press reports that Resolution CMN
5.298 (24 April 2026) restricts event derivatives and that 27 platforms, both of these included, were ordered blocked
the same day [snip]. (Our second search confirmed the rule and the block, with 27 or 28 platforms, but not the number
5.298. Economic events seem to be treated differently: B3 lists its own event contracts on bitcoin, for professional
investors only [page].) The failure is consistent with that order. No other resolver, proxy or mirror was tried for
the data, and the SDK must not ship one. The official text was not read; whether *reading* prices is restricted is a
question for the author, perhaps for a lawyer.

**What the documentation says** (through Context7; **no request succeeded, so "free" is not verified**):
- Polymarket `GET https://data-api.polymarket.com/v2/prices-history`: `token_id` plus one of `start`/`end` (15 days at
  most), `interval` (`max` gives the whole life in 12-hour buckets) or `as_of` (point in time). An older CLOB path also
  exists.
- Kalshi `GET https://external-api.kalshi.com/trade-api/v2/historical/markets/{ticker}/candlesticks` with `start_ts`,
  `end_ts`, `period_interval` in {1, 60, 1440}, 5,000 periods at most. Whether a key is needed is unresolved.

**Evidence.**
- Macro: Kalshi's median and mode were right on the day before every FOMC meeting in the sample, and beat the Bloomberg
  consensus on headline CPI (Diercks, Katz and Wright, September 2026) [full, parts]. The value is a fast density, not
  a trading edge.
- Prices are not probabilities: on Kalshi contracts below 10 c lose over 60 % of the stake [full, parts]. On Polymarket
  purchases below 10 c lose 19.3 % by trade, but gain 4.1 % when grouped by event [abs]. Calibration depends on domain
  and horizon [abs].
- BTC thresholds: Polymarket stood 5.6 points above the Binance option value over 214 hours of one 2023 contract, 6.3
  points over 287 hours in three; the arbitrage proxy is only marginally significant [full, parts]. A tiny, old sample,
  and the benchmark is Black-Scholes without a skew term. The author says a smile would widen the gap; by the formula
  below a left skew raises the option value and narrows it, so check the sign.

**Free substitute, already in the SDK's scope: event probabilities from an option surface** [own derivation, Black-76]:
`P(S_T > K) = N(d2) - F phi(d1) sqrt(T) dsigma/dK` (undiscounted, risk-neutral). Two traps: omitting the skew term, and
confusing "finishes above" with "touches" (for a driftless log price the touch probability is twice the finish one).

### 2.5 Triple barrier and meta-labelling
Definition to implement (the method is Lopez de Prado's, whose book was not opened; checked against two papers that use
it):
1. An event at bar `t0` has side `s` in {+1, -1}, volatility `sigma_t0` from bars `<= t0`, multiples `u`, `l`, life `H`
   bars.
2. Entry at the open of `t0+1`, price `P0`. Barriers in side-adjusted *simple* return: `+u w`, `-l w`. Width `w` is
   `sigma_t0`, or a fixed constant (second mode: the one crypto study used fixed widths). A price-unit mode serves the
   tests.
3. `t1` = first bar in `t0+1 .. t0+H` whose high or low touches a barrier; otherwise `t0+H` (vertical barrier).
4. Exit price: the barrier, or the bar's open if it gapped through. If one bar touches **both**, the order is unknown:
   use finer bars or assume the stop first (default). Report the count of such bars.
5. Label `y` in {+1, -1, 0}; the vertical case gives 0 or the sign of the return: an explicit parameter.
6. Net return `r_i = s (P1/P0 - 1) - entry cost - exit cost - funding over [t0+1, t1]`. **Meta-label `z_i = 1{r_i >
   0}`.**
7. Overlap: concurrency `c_t` = number of live events; uniqueness `ubar_i = mean over the life of 1/c_t` as sample
   weight.
8. Cross-validation: purge with the label's end `t1`, or conservatively `H`; then the reference repo's
   `purged_kfold(horizon=H)` is enough on a regular grid.

**Break-even** [own]: with cost `c` per round trip, act only if `p > (l + c)/(u + l)`. For u=4 %, l=2 %, c=0.2 % this
is 0.367; for 2 %/2 % it is 0.55. A meta-model must beat *this*, not 0.5 or the base rate. `p` must be calibrated out
of fold.

**Evidence.**
- Gradzki, Wojcik and Lessmann (Financial Innovation, 2025) [full]: BTC and ETH, expanding quarterly window, five test
  quarters (Q2 2022 to Q2 2023), 0.1 % per trade. Next-bar labels: 29 of 210 experiments positive. CUSUM bars with
  triple barrier: best Sharpe about 2. But slippage is excluded, the threshold grid is scored on the test data, no
  deflated Sharpe is given, and volatility-scaled barriers did **not** help. Encouraging, weak.
- Meta-labelling proper: Joubert's framework paper rests on simulated AR data; calibration helps fixed sizing rules but
  not rules fitted on the training data (Meyer et al.) [snip]. I found no independent net-of-cost crypto evidence.
- Own check: an uninformative filter keeping half the trades leaves per-trade quality unchanged and halves P&L, so the
  annual Sharpe falls by `sqrt(1/2)`. Higher precision alone is therefore not success.
- Traps: `sigma` including bar `t0+1`; barriers tuned on test data; touches judged on closes while stops fill intrabar;
  a primary signal selected on the sample used to train the filter; labels ignoring funding and fees.

### 2.6 Sizing: fractional Kelly with estimation error [own derivation, simulated]
Setting: annual Sharpe `S`, `T` years of data, `N` independent bets, known covariance.
- Full Kelly `w = inv(Sigma) mu` has growth `S^2/2` and annual volatility **equal to `S`**. A strategy with S=1 at full
  Kelly runs at 100 % volatility, so a volatility target is a Kelly fraction: `c = sigma_target / S`.
- Fraction `c` of the *plug-in* estimate has expected growth `g(c) = c S^2 - (c^2/2)(S^2 + N/T)`, so `c* = S^2/(S^2 +
  N/T)`. With S=1, N=1: T=1 gives c* 0.50 and full Kelly grows at **zero**; T=3 gives 0.75; S=0.5, T=3 gives 0.43 and a
  loss at full Kelly.
- `c*` needs the true `S`; the estimate is inflated (`E[S_hat^2] = S^2 + N/T`, more after selection). Practical rule:
  `S2 = max(0, S_hat^2 - N/T)` with `S_hat` already deflated for trials, `c = S2 / S_hat^2`, capped at 0.5.
- Chance of ever falling to a fraction `x` of the start: `x^(2/c - 1)`. For x = 0.5: 50 % at full Kelly, 12.5 % at
  half, 0.8 % at a quarter.
- Why the cap: 20 % volatility on a believed S of 1 is c = 0.2, a 0.2 % chance of ever halving. If the true S is 0.3
  the same position is c = 0.67 and the chance is 25 %. Backtest-to-live shrinkage of that order is reported: median
  Sharpe 1.20 to 0.31 over 215 bank strategies (Suhonen et al.) [snip].
- One bet with win `W`, loss `L` (net of cost), probability `p`: `f = p/L - (1-p)/W`, zero if negative, then times `c`.
- That shrinking is optimal under parameter uncertainty is also the result of Baker and McHale (2013) [abs]; their
  exact formula was not seen. Not modelled: jumps, liquidation, fat tails. All argue for less. In perps cap by
  liquidation distance too.

### 2.7 Allocation across strategies
Default: **equal risk per strategy**, no estimated Sharpe. DeMiguel et al. (2009): none of 14 models consistently beat
1/N [snip]. Simulation [own]: 6 strategies, correlation 0.2, true Sharpe uniform on 0 to 1.2, true Sharpe of the mix by
years of data:

| Rule | 1 year | 2 years | 5 years | 2 years, true Sharpe within 0.5 to 0.7 |
|---|---|---|---|---|
| equal risk | 1.04 | 1.05 | 1.05 | 1.04 |
| plug-in mean-variance | 0.66 | 0.84 | 1.07 | 0.54 |
| long-only mean-variance | 1.00 | 1.07 | 1.17 | 0.87 |
| 80 % shrunk to the mean, long only | 1.05 | 1.11 | 1.16 | 0.97 |
| pick the best | 0.76 | 0.81 | 0.89 | 0.61 |

So performance tilts pay only with long records and really different strategies. Plug-in mean-variance and picking the
recent best both lose clearly to equal risk on short records. Reuse `risk_parity`, `hrp` and `ledoit_wolf` of the
reference repo on strategy return streams; nothing new is needed.

### 2.8 Drawdown control and stop limits
Bailey and Lopez de Prado (2015) [full], IID normal returns with mean `mu` and deviation `sigma` per period, `z =
Phi^-1(alpha)`:
- maximum quantile loss `MaxQL = (z sigma)^2 / (4 mu)` at `t* = (z sigma / (2 mu))^2`;
- quantile time under water `TuW = (z sigma / mu)^2 = 4 t*` ("triple penance": recovery takes three times the fall);
- implied time under water of a loss `x < 0` after `t` periods: `ITuW = x^2/(mu^2 t) - 2x/mu + t`. Stop when it exceeds
  TuW.
- Positive autocorrelation makes both limits larger; an IID limit then stops good strategies.
- `MaxQL` is a quantile at one fixed date, not the distribution of the maximum drawdown, which is worse. For that use
  the stationary bootstrap already in the reference repo.

Stops do not create return: under a random walk a 0/1 stop always lowers expected return; it helps under momentum
(Kaminski and Lo) [snip]. Offer one linear de-risking overlay, `scale = clip(1 - DD/DD_max, 0, 1)`, **off by default**,
computed on the previous close, with a re-entry rule: at scale 0 the strategy earns nothing and would never recover by
itself.

### 2.9 Decay monitoring
**Layer 1, implementation.** Compare live with the same-day simulation: `d_t = r_live - r_sim`. The common noise
cancels. With 2 % a year of missing return and 2 % volatility of `d`, the monitored Sharpe is 1; on raw returns at 20 %
volatility it is 0.1, so detection needs about 100 times less data [own]. Do this first.

**Layer 2, CUSUM for a fall in Sharpe** from `S1` to `S0` (`P` periods a year, `sigma_t` known at `t-1`): `C_t = max(0,
C_{t-1} + k - r_t/sigma_t)`, `k = (S1 + S0)/(2 sqrt(P))`, alarm when `C_t > h`, then restart. Average run length at
true per-period drift `d` of the increments (Siegmund), `b = h + 1.166`: `(exp(-2db) + 2db - 1)/(2 d^2)`. Solve `h` for
the accepted false-alarm interval. Values from a Markov chain, and Siegmund agrees within 0.02 years [own]. They assume
Gaussian IID returns with known variance; fat tails shorten the false-alarm interval, so calibrate `h` by bootstrap on
the strategy itself:

| Sharpe before, after | h daily (P=365) | h monthly | false alarm every | average detection |
|---|---|---|---|---|
| 0.5, 0 | 40.31 | 6.35 | 7 years | 3.39 years |
| 1.0, 0 | 34.15 | 5.24 | 7 years | 2.01 years |
| 1.5, 0 | 29.72 | 4.44 | 7 years | 1.35 years |
| 2.0, 0 | 26.39 | 3.83 | 7 years | 0.97 years |

- Daily data do **not** speed this up: information about a mean grows with time, not with the number of bars.
- An R implementation of Philips, Yashchin and Stein documents 6.66 for 84 months and detection in 41 [full, code]. My
  chain gives 92.6 and 43.5 months at 6.66, and 84 and 40.7 at 6.35. Its variance filter may explain this. The paper
  itself was not opened.
- **The reference repo's `cusum` is the wrong tool here**: `k = 0.5` daily deviations is tuned to a shift of one daily
  deviation, about 19 in annual Sharpe, and it compares returns with their own expanding mean instead of the promised
  Sharpe.

**Layer 3, probabilistic Sharpe on the live record.** `PSR = Phi((SR - SR*) sqrt(n-1) / sqrt(1 - g3 SR + (g4-1)/4
SR^2))`, per-period SR, already in the reference repo.
- It is valid at **one** date fixed in advance. Checked daily from day 30 with true Sharpe 0, "PSR > 95 %" fires in
  25.7 % of 1-year and 32.7 % of 3-year records, against 5 % nominal [own, 40,000 paths].
- Length for 95 % on normal daily returns: 10.8 years at Sharpe 0.5, 2.7 at 1, 1.2 at 1.5, 0.7 at 2 [own].
- For continuous looking use a time-uniform bound (Robbins mixture; general theory in Howard et al. [full, parts]).
  With `Z_t` the sum of standardised returns less `SR* t`, reject when `Z_t > sqrt(2 (t+rho) ln(1 + sqrt((t+rho)/rho)
  / (2 alpha)))` (Howard et al., Proposition 6, eq. 53 [full, parts]). The first version printed the two-sided bound
  at `2 alpha`, without the `1 +`: it is slightly too low for a one-sided guarantee. With `rho = 120`, alpha 5 %,
  start at day 30 and an expanding deviation, false alarms are 1.0 % over 1 year, 2.2 % over 3 and 3.3 % over 10
  (40,000 and 10,000 paths). Median detection 5.7 years at Sharpe 1 (25 % of paths still undetected after 10 years),
  1.5 at 2, 0.8 at 3 [own]. That is the price of peeking. This bound shows that a Sharpe is *above* `SR*`; to show
  decay, apply it to `-Z_t` with `SR*` the promised Sharpe.
- With an estimated deviation the bound is approximate; an exact Gaussian version exists (Wang and Ramdas) [abs].
  Volatility clustering and autocorrelation were not simulated.

**Stop rule, written before going live:** (a) implementation gap: pause and repair; (b) loss or ITuW beyond the limit:
halve; (c) CUSUM alarm: halve and review; (d) a second alarm, or a broken premise (delisting, fee or rule change):
stop. The restart rule is written too. Never re-estimate `S1` from the live record: the benchmark would fall with the
strategy.

## 3. Recommendation
Rule for v1: deterministic with a known-answer test, data verified free today, no heavy dependency.

**v1**

| Item | Method | Data |
|---|---|---|
| `labels.triple_barrier` | section 2.5, high/low touches, stop-first tie, net of cost and funding | OHLC, free |
| `labels.meta_labels`, `uniqueness`, `break_even` | section 2.5, points 6 and 7 | none |
| `sizing.kelly_fraction`, `ruin_probability` | section 2.6, cap 0.5, liquidation cap | none |
| `monitor.sharpe_cusum`, `cusum_threshold` | section 2.9, `h` solved from the false-alarm interval | live returns |
| `monitor.sequential_sharpe` | time-uniform bound; PSR kept for a fixed date | live returns |
| `monitor.stop_limits`, `live_vs_sim` | MaxQL, TuW, ITuW; paired difference | live and simulated returns |
| provenance guard | `known_from` date on every model-derived signal; earlier rows are an error | model card date |
| `attention` provider | Fear and Greed, Wikipedia page views, daily snapshots | free, both tested |

Copy `probabilistic_sharpe`, `min_track_record`, `deflated_sharpe`, `purged_kfold`, `risk_parity`, `hrp` from the
reference repo.

**Provenance guard.** A model-derived signal carries `model_id`, `revision`, `knowledge_cutoff`, `released_at`,
`prompt_hash`, with `known_from = released_at` (date of the last commit that changed the weights file). A *documented*
earlier cutoff may replace it only by explicit opt-in, as in study 6. A backtest that uses an earlier row raises an
error, unless `contaminated=True`, which stamps the result. It costs little to build.

**Later:** optional `forecast` extra with one adapter protocol (Chronos-3 and TTM first) if study 2 is positive;
forward news archive with first-seen timestamps, and LLM scoring over it once a year has accumulated; the LAP test;
option-implied event probabilities when the surface exists; a prediction-market reader over *user-supplied files*, if
the author settles the legal point.

**Leave out:** autonomous LLM agents; X, Reddit and influencer scraping; Google Trends; TimesFM 3.0 and Moirai 2.0 as
shipped defaults (licence); fine-tuning or training foundation models; return forecasts from them; a Polymarket or
Kalshi connector; return-chasing allocation across strategies; full Kelly as an option without a warning.

## 4. Tests with a known answer
1. **Barrier on a +-1 walk** (exact; price-unit barriers at half steps, 3.5 and 1.5, so that touches happen at 4 and 2;
   no vertical). Fair: u=4, l=2 gives P(up)=1/3 and mean life 8; u=l=3 (barriers 2.5) gives 1/2 and 9. With p=0.55,
   u=4, l=2: `(1-q^2)/(1-q^6)`, q=0.45/0.55, is 0.47224, and mean life 8.3347. Do not test Gaussian bars against the
   continuous formula: overshoot gives 0.362, not 0.333, and life 12.1, not 8.
2. **Barrier by hand:** a bar touching both gives the stop; a gap exits at the open; no touch gives `t1 = t0+H`;
   changing any bar after `t1` changes nothing; changing bar `t0+1` does not move the barrier multiples.
3. **Mirror:** negating side-adjusted returns and swapping u and l negates the labels (without double-touch bars).
4. **Uniqueness:** disjoint events give 1; two identical events give 0.5 each.
5. **Break-even:** (4 %, 2 %, 0.2 %) gives 0.36667; Kelly at exactly the break-even probability is 0.
6. **Kelly:** S=1, T=3, N=1 gives c* 0.75, g(1) = 1/3, g(c*) = 0.375; ruin(0.5, c=0.5) = 0.125.
7. **Triple penance** (the paper's example): mean 10 and deviation 10 a year, monthly, 95 %: MaxQL **6.76386**, TuW
   **2.7055 years**; loss 5 after 24 months gives ITuW **3.125 years**. Reproduced here.
8. **CUSUM:** the table in 2.9 within 1 % by Markov chain; a constant return above k never alarms.
9. **Peeking:** simulated null, 3 years, first look at day 30: naive PSR 32.7 % +- 1; sequential bound at most 5 %.
10. **Guard:** a signal row one day before `known_from` raises an error.

## 5. Proposed studies
**1. Is Fear and Greed more than momentum?** Data: the index and Binance daily klines (free, tested). Method: expanding
forecasts at 1 and 7 days against the mean, momentum, and momentum plus index; Clark-West; block bootstrap; repeat on
ETH; a contrarian rule net of cost. *Refuted (it adds nothing)* if the index does not improve on momentum after
correction for the horizons tried. Figure: index against its fit from past returns, beside cumulative squared-error
gain over time.

**2. Do foundation models beat Log-HAR on crypto volatility?** No crypto volatility test found (one exists for prices,
2.3). Data: Binance 5-minute klines (free; one request answered, back to August 2017). Method: realised variance for
BTC, ETH and 10 liquid coins; Chronos-3 and its synthetic twin, Chronos-2, TTM, TimesFM 2.5 and Kronos-small, frozen,
against EWMA, Log-HAR and the equal-weight mix; QLIKE at 1, 5 and 22 days, Diebold-Mariano, model confidence set.
**Primary window for comparing models: one common sample from 2025-10-30**, the latest weights date in the list. It is
about 14 months, only about 19 non-overlapping 22-day periods, so the 22-day horizon has low power. Secondary, each
model alone against Log-HAR: from its own weights date or documented cutoff (Chronos-3 from 2025-01-16, Kronos from
July 2024), and the synthetic twin on the whole history. Score all with the same level adjustment. *Refuted* if no
model has a loss ratio below 1 with the interval excluding 1. Figure: forest plot of loss ratios, before and after
release.

**3. How long until you know a strategy has died?** Data: simulation with fat tails and volatility clustering, plus a
simple BTC trend rule. Method: switch Sharpe 1 to 0 at a known date; compare CUSUM, daily PSR, drawdown limit and
sequential test at *equal* false-alarm rates. *Refuted (CUSUM is not better)* if the drawdown limit detects as fast.
Figure: detection delay against false alarms.

**4. Does meta-labelling help a crypto trend rule?** Data: Binance hourly klines and funding (`fapi/v1/fundingRate`
answered, back to September 2019), 20 coins. Method: one fixed primary rule; arms: none, volatility filter, meta-model,
meta-model with shuffled labels; purged walk-forward; deflated Sharpe over all barrier settings; fees, spread and
funding. *Refuted* if the meta-model does not beat the plain volatility filter on net Sharpe **and** total P&L. Figure:
net equity of the four arms, with the reliability diagram beside it.

**5. What fraction of Kelly survives?** Data: BTC and ETH trend and carry returns. Method: estimate on `T` years, trade
the next year at c = 0.1 to 1; compare realised growth and worst loss with `g(c)` and `x^(2/c-1)`. *Refuted* if
realised growth peaks near c = 1. Figure: growth against fraction, theory and realised, with the chance of halving on a
second panel.

**6. Where does the look-ahead stop?** Data: Kronos on BTC klines, training data documented to June 2024. Method:
skill relative to a control trained only on earlier data, before and after the cutoff, with placebo dates. Second arm,
cleaner: Chronos-3 minus Chronos-3-synth of the same size, before and after 2025-01-15; the pair differs only in real
training data. *Refuted (no contamination)* if the change at the cutoff lies inside the placebo distribution. Figure:
relative skill by month with the cutoff marked.

Order: 3, 1, 5 (light, no new dependency), then 4, then 2 and 6 (need a model extra; a GPU helps).

## 6. Sources
Opened, relevant parts read:
- arXiv [2611.12141](https://arxiv.org/abs/2611.12141): preregistered index-futures test, EWMA control, RankIC
  artefact.
- arXiv [2607.05291](https://arxiv.org/abs/2607.05291): nine foundation models against econometric volatility models.
- arXiv [2511.18578](https://arxiv.org/abs/2511.18578): foundation models on daily excess returns, gross.
- arXiv [2508.02739](https://arxiv.org/abs/2508.02739): Kronos, data cutoff, Binance coverage.
- arXiv [2304.07619](https://arxiv.org/abs/2304.07619) v6: LLM headline signal, decay by year, cost sensitivity.
- arXiv [2512.23847](https://arxiv.org/abs/2512.23847): look-ahead propensity test.
- arXiv [2612.03609](https://arxiv.org/abs/2612.03609): frozen foundation models on hourly bitcoin, net of cost.
- arXiv [1810.08240](https://arxiv.org/abs/1810.08240): one-sided normal-mixture bound (Proposition 6).
- Model cards of [chronos-3-base](https://huggingface.co/amazon/chronos-3-base) (with TRAINING_DATA.md) and
  [chronos-3-synth-base](https://huggingface.co/amazon/chronos-3-synth-base): cutoff, sources, synthetic-only training.
- arXiv [2604.26747](https://arxiv.org/abs/2604.26747): constrained LLM factor search in crypto.
- arXiv [2510.11695](https://arxiv.org/abs/2510.11695), [2512.10971](https://arxiv.org/abs/2512.10971): live agent
  benchmarks.
- arXiv [2609.04917](https://arxiv.org/abs/2609.04917): review of AI in equity and crypto markets.
- arXiv [2606.19517](https://arxiv.org/abs/2606.19517): Polymarket against Binance options.
- [Gradzki et al. 2025](https://link.springer.com/article/10.1186/s40854-025-00866-w): triple barrier on BTC and ETH.
- arXiv [2612.08107](https://arxiv.org/abs/2612.08107): meta-labelling on US stocks; uniqueness weights.
- [Bailey and Lopez de Prado 2015](https://escholarship.org/uc/item/758637dr): stop-outs, triple penance.
- [Diercks, Katz and Wright
  2026](https://www.ecb.europa.eu/press/conferences/shared/pdf/20261005_monpolconf/Wright_paper.pdf): Kalshi macro.
- [Burgi, Deng and Whelan 2026](https://www2.gwu.edu/~forcpgm/2026-001.pdf): Kalshi returns by price.
- [R code `cusumActMgr`](https://rdrr.io/github/kecoli/PCRM/src/R/cusumActMgr.R): CUSUM recursion and threshold.
- [Fear and Greed page](https://alternative.me/crypto/fear-and-greed-index/): weights, API, terms.
- [TimesFM README](https://github.com/google-research/timesfm): licence split between 2.5 and 3.0; Hugging Face model
  metadata.

Abstract or record only:
- arXiv [2504.14765](https://arxiv.org/abs/2504.14765), [2510.11677](https://arxiv.org/abs/2510.11677),
  [2603.11838](https://arxiv.org/abs/2603.11838): memorisation, chronologically consistent models, DatedGPT.
- arXiv [2510.02209](https://arxiv.org/abs/2510.02209): StockBench. [2606.27100](https://arxiv.org/abs/2606.27100),
  [2505.11163](https://arxiv.org/abs/2505.11163): foundation models on five stocks; TimesFM volatility.
- arXiv [2609.12878](https://arxiv.org/abs/2609.12878), [2602.19520](https://arxiv.org/abs/2602.19520): Polymarket and
  Kalshi calibration.
- arXiv [2310.03722](https://arxiv.org/abs/2310.03722): time-uniform inference, unknown variance.
- arXiv [2609.05663](https://arxiv.org/abs/2609.05663): production record of LLM trading agents.
- [IZA DP 18892](https://docs.iza.org/dp18892.pdf): Google Trends resampling.
- [He et al. 2023](https://ideas.repec.org/a/eee/finlet/v58y2023ipas154461232300778x.html): Fear and Greed
  predictability.
- [Baker and McHale 2013](https://ideas.repec.org/a/inm/ordeca/v10y2013i3p189-199.html): Kelly under uncertainty
  (abstract as quoted by search).

Snippet or secondary, to be confirmed:
- [Liu and Tsyvinski](https://www.nber.org/papers/w24877); [Yae and Tian
  2022](https://doi.org/10.1016/j.physa.2022.127379).
- [Merkley et al. 2024](https://ideas.repec.org/a/spr/reaccs/v29y2024i3d10.1007_s11142-024-09838-4.html): influencers.
- [Kaminski and Lo 2014](https://dspace.mit.edu/handle/1721.1/114876); [DeMiguel et al.
  2009](https://ideas.repec.org/a/oup/rfinst/v22y2009i5p1915-1953.html).
- [Suhonen et al.](https://alphaarchitect.com/beware-of-backtest-overfitting/) through Alpha Architect (page answered
  403).
- [Meta-labelling article](https://en.wikipedia.org/wiki/Meta-Labeling): Joubert, Meyer et al.
- [Alpha Arena](https://forklog.com/en/four-out-of-six-ai-models-suffer-losses-in-trading-tournament/amp); [Google
  Trends API alpha](https://developers.google.com/search/blog/2025/07/trends-api).
- Brazil: [Teletime](https://teletime.com.br/27/04/2026/governo-bloqueia-apostas-previsao/); Machado Meyer note (search
  snippet).
- Polymarket and Kalshi documentation through Context7 (`/websites/polymarket_api-reference`, `/websites/kalshi`), not
  live.

## 7. Open points
1. **Author's decision:** may the project use prediction-market data at all from Brazil? Read the official CMN and
   Finance Ministry texts first.
2. Is the Fear and Greed history revised? Compare a snapshot saved now with a later download.
3. GDELT's historical depth, and its value for crypto, are unverified: one weekly query succeeded.
4. The original texts of Philips et al. (2003), Baker and McHale (2013), Joubert and Meyer et al. were not opened.
5. The sequential bound under volatility clustering needs a simulation before its default `rho` is fixed.
6. A weights date is only a proxy for the data cutoff, which most model cards do not state (Chronos-3 does).
7. Hyperliquid, Binance and other venue terms for live monitoring belong to rows A and D3, not here.

## Verification (2026-12-24)
Second agent, adversarial. "Redone" = my own code or request; "re-run" = the author's script on saved data.

**Redone and correct.** Barrier walk (0.47224, 8.3347, Gaussian 0.362 and 12.1); break-even; Kelly growth, `c*` and
ruin; triple penance (6.76386, 2.7055, 3.125); option digital with skew, checked against a numerical derivative; track
lengths; the whole CUSUM table by Markov chain and Siegmund, plus the 6.66 / 6.35 check; the allocation table (within
0.05); the index R2 (0.68 to 0.70), out-of-sample R2 at 1, 7 and 30 days; the 3,245 index values, gaps and stamp;
4,194 Wikipedia days; licences, sizes and creation dates of all models; the reference functions to copy, all present,
`purged_kfold` with `horizon`. Prediction-market hosts still do not resolve here. Re-run: the index rules (-0.07,
0.64, 0.69, 0.29).

**Papers opened again.** 2611.12141, 2607.05291, 2511.18578, 2508.02739, 2304.07619, 2512.23847, 2604.26747,
2510.11695, 2512.10971, 2606.19517, 2612.08107, Gradzki, Burgi, Diercks, trends resampling: numbers match except
below. Abstracts of the "abstract only" arXiv items match.

| Changed | Was | Now |
|---|---|---|
| Start of a clean test | last repository commit | last commit of the weights file |
| Model list | Chronos-2 newest | Chronos-3, documented cutoff, and its synthetic-only twin |
| Studies 2 and 6 | window after the latest repository date; Kronos only | common window from 2025-10-30 plus own windows; twin pair as the cleaner test |
| Volatility gain of TTM | 1 to 2 % | same, but lost at 1 and 5 days after level adjustment |
| Agent results | losses without benchmark | benchmark added; best cases added; large live record added |
| Sequential bound | two-sided form at `2 alpha` | published one-sided closed form, and the direction for decay |
| Peeking rates | 25.8 / 32.4 % | 25.7 / 32.7 % (more paths) |
| CMN rule number | stated | not confirmed by a second search |

**Not checked.** The Bailey paper itself (its formulas were re-derived); a Chronos-3 paper or its code; snippet-only
sources, except that a search repeats the numbers of Merkley et al. and Suhonen et al.; Baker and McHale's formula;
Philips et al.; GDELT; news feeds; the Context7 texts on Polymarket and Kalshi.
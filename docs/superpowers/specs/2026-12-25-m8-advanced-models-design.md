# M8: advanced models and monitors (release 0.4): design

Status: Draft for approval, 2026-12-25. No code before the author approves it.

It continues the [approved design](2026-12-24-crypto-quant-design.md), called "the design" here; "design 11.3" is its section 11.3. Same words, types, tables and safety rules. What needs a change of it stands in section 11,
nowhere else.

Marks: **[author]** the author decided it; **[default]** my call, and so is everything without a mark. Evidence: **[note]** our research notes; **[page]** opened on 2026-12-25; **[calc]** computed for this spec, on invented data unless
it says otherwise; section 8 gives each invented world.

## 1. Intent, and the answers first

M8 answers six questions of a trader who already has a simple rule. Is this coin out of line with bitcoin? Is the market calm or in stress? Does macro help? Does a second model improve my trades? How large may I bet? Is my
strategy still alive? It also measures two things that many people quote and few check: which market moves first, and how many liquidations a public feed hides.

**What can be said before any study**

- **None of these methods has shown a gain on crypto after costs.** We looked, and found either nothing or results that do not agree. So each one ships as a tool with a test, next to a simpler rule that it must beat. **None
  ships as a strategy.**
- **A regime chart almost always lies.** If the states are found with the whole history, today's label knows the future. On invented prices *without any regime*, such labels turned a Sharpe of 0.29 into 1.20. The honest version,
  which sees only the past, gave 0.16 [calc].
- **A volatility target is hard to beat.** In an invented market *with* real regimes, holding gave 0.62, the jump model 0.66 and a volatility target with the same average exposure 0.81 [calc]. The regime switch is the most
  famous part of M8, and I expect it to fail.
- **"This spread has a half-life of 8 days" means little.** Of pure random walks, 77 % pass a filter of 1 to 20 days on 60 observations [calc].
- **A dead strategy takes long to notice.** With a promised Sharpe of 1 and one false alarm in 7 years, a strategy whose edge is gone is caught after 2.0 years on average [calc]. No clever test changes that much: a plain
  drawdown limit, set with the same care, needs 2.1 years.
- **The public liquidation feed of Binance shows one order per coin and second** [page]. A total built from it is a lower bound.

## 2. What earns a place

| Method | Evidence for crypto, after costs | Decision | Simple rule it must beat |
|---|---|---|---|
| Residual with a drifting beta (Kalman) and a mean-reverting state (OU) | none against macro factors; daily PCA residuals at 5 bp: net Sharpe -0.58; pairs: contested [note] | **module and study**, off | zero, and the plain z-score of the summed residual |
| Regimes: jump model, with a filtered HMM beside it | equity indices only; no crypto result out of sample after costs found, searched on 2026-12-25 | **module and study**, off | volatility target at equal average exposure |
| Macro gate | none [note] | **small function and study**, off (`strength = 0`) | the same rule without it, and 1,000 shifted copies |
| Less long exposure when carry is extreme | right sign, short sample [note] | **second gate in the same study**, off | the same |
| Triple barrier labels | exact arithmetic | **module** | none needed |
| Second model on the trades (meta-labelling) | none for the filter itself. The nearest study forecasts triple-barrier labels: 5 quarters, no slippage [note] | **module and study**, off | a plain volatility filter, and a random skip |
| Kelly-type sizing | exact, if the edge is known; it never is | **only as an upper limit** | volatility target |
| Decay monitor | exact statistics | **module, warns only** | a drawdown limit with the same false-alarm rate |
| Price discovery | exact as a measure; answers depend on clocks [note] | **measure and notebook** | the lead-lag ratio |
| Liquidations | the feeds are real, no early warning shown [note] | **recorder, measure, notebook** | not a signal |

**Left out, each with its reason**

| Idea | Why |
|---|---|
| Trees, boosting, neural nets, foundation models, language-model agents | no honest net result on liquid coins after 2022 [note]; deep nets and agents are non-goals of the design |
| One switch between trend and reversion by HMM | no evidence at all [note]; the trend rule keeps its size in both states |
| HMM with outside inputs, three-state or sparse jump model | more to fit on the same few crises |
| A portfolio of PCA residuals (synthesis A6); 15-minute reversal | negative after 5 bp [note], and study R asks the same coin by coin; gross edge about 1.3 bp against 5 bp of costs [page] |
| Exchange flows and other on-chain series (A7) | nothing at 1 to 7 days [note]; the source also asks for a consent |
| CME gap, COT direction, CME-Deribit volatility spread, ETF flows (C3) | gap ended with 24-hour trading on 2026-05-29; the others show nothing [note]. `cftc` stays as data |
| Trend and reversion books run together (C8) | the second book has not passed study R; the rules for combining are in the design |
| Connectedness, dealer gamma (C6); Fear and Greed, page views (D6) | the first only describes, the sign of the second is not public, the last two are no use as a signal [note] |
| "ILS" from midpoints, percent of wash trading, liquidation maps, liquidations summed over venues | wrong or not observable [note] |

## 3. Goals and non-goals

**Goals**
1. A residual, a calm or stress state, gates and labels that use only the past, each judged beside a simple rule. The tests prove the first, the studies the second.
2. A size limit that shrinks when the track record is short, and that can never raise a position.
3. An alarm for a dying strategy with a stated false-alarm rate.
4. Measures of price leadership that say "no leader" when the methods, the lags or the clocks disagree.
5. A recorder for liquidations, the only data of M8 that cannot be fetched later.

**Non-goals**
- Any new strategy for `paper` or `trade run`. A user may write one with these modules; it is then their own `Strategy` under all rules of the design.
- An automatic change of a running strategy: no stop, no halving, no new size from anything in M8.
- New paid data. Studies that need ES, Nasdaq or gold run only on a file of the user.
- A trading signal from liquidations or price leadership.

## 4. Approaches considered

**How to ship methods without proof**

| | Approach | Gains | Costs |
|---|---|---|---|
| A | Finished strategies: "regime trend", "residual reversion" | looks rich, easy to start | sells what nobody has shown; one command away from real money |
| B | Only notebooks | honest, little code | users copy cells, and copy the look-ahead with them |
| **C, recommended** | **Pure functions, each with a study against a simple rule; nothing registered for trading** | the safe form is the easy one; a refuted method is published as a finding | the user must write a few lines to combine them |

**Residual.** (1) Rolling regression and z-score: simple, but the regression window eats part of the reversion. (2) A Kalman filter for beta and an OU fit on its one-step errors: common on the web and wrong, because those errors
are white by construction [note]. (3) Beta and reversion as states of one filter. **Recommended: 3, with 1 as the rule to beat.**

**Machine learning.** scikit-learn with boosted trees, or one logistic regression of our own in NumPy. **Recommended: the second.** A few hundred trades cannot feed trees, and the package gains no dependency. **Computing.** All
studies fit on one processor (section 9), so M8 brings **no GPU code**. The one candidate, the bootstrap of 6.1, gets a recorded benchmark. It moves to the GPU only if the whole study becomes three times faster.

## 5. Parts and types

```text
src/crypto_quant/
  residual.py          Kalman filter with OU state, bootstrap test, plain z-score         new
  regime.py            jump model, filtered HMM                                          copied and changed (HMM), new
  gate.py              macro gate, carry haircut                                         new
  labels.py            triple barrier, overlap weights, break-even                       new
  ml.py                L2 logistic, purged walk-forward                                  copied and changed
  sizing.py            volatility target with an upper limit from the track record       new
  decay.py             CUSUM and its limit, bound for a positive mean                     new
  price_discovery.py   error-correction model, PILS, IPES, IS bounds                     new
  leadlag.py           Hayashi-Yoshida in clock time                                     copied and rewritten
  liquidations.py      counts, throttle simulation                                       new
  stream.py            the permanent connection of `record --stream`                     new
  providers/ binance bybit okx     `liquidations`; Binance archive trades (`TradeSource`, with the file reader of M6c)   changed
  monitor.py           one more check                                                    changed
  services/ residual.py regime.py gate.py sizing.py trade_filter.py leadership.py liquidations.py    cli/ models_cmds.py   new
```

All but `stream`, `providers/`, `monitor`, `services/` and `cli/` are pure (design section 5). SciPy stays no core dependency. `statsmodels` (extra `stats`) serves only as an outside check in tests. **No number below has a
default in code**: a service passes the value of the file (7.2) or of the registered study.

```python
# every class is a frozen dataclass; arrays are (time,) or (time, factors); time is UTC and rising
# residual.py
class OUGrid: half_lives: tuple[float, ...]; shares: tuple[float, ...]; drifts: tuple[float, ...]
class OUModel: half_life: float; half_life_low: float; half_life_high: float; share: float; q: float; scale: float; loglik: float
class ResidualPath: beta: np.ndarray; u: np.ndarray; z: np.ndarray; loglik: float           # filtered only
def fit_ou(y, x, days, grid: OUGrid) -> OUModel
def bootstrap_p(y, x, days, grid: OUGrid, draws: int, seed: np.random.SeedSequence) -> float
def filter_ou(y, x, days, model: OUModel) -> ResidualPath
def filter_rows(y, x, days, phi, s2, R, q, b0, P0, u0) -> ResidualPath                       # the recursion under all of these: any units and start, every row counts
def summed_z(y, x, beta_window: int, window: int) -> np.ndarray                              # the rule to beat
def ar1_half_life(series) -> tuple[float, float | None]                                      # raw, corrected for bias; None: no reversion left
# regime.py; half_lives: of the downside deviation, then of the two ratios
class JumpModel: centroids: np.ndarray; penalty: float; mean: np.ndarray; scale: np.ndarray; fitted_until: datetime    # state 0 is calm
def features(returns, half_lives: tuple[float, float, float]) -> np.ndarray
def fit_jump(features, penalty: float, starts: int, seed: np.random.SeedSequence) -> JumpModel
def online_states(features, model: JumpModel) -> np.ndarray                                  # never revises a state
def hmm_filter(returns, train: int) -> np.ndarray
# gate.py: results multiply a weight; at strength 0 the macro gate is exactly 1
def macro_score(members: Mapping[str, np.ndarray], signs: Mapping[str, int], window: int) -> np.ndarray
def macro_gate(score, side, strength: float) -> np.ndarray
def carry_share(funding_daily, mean_days: int, window: int) -> np.ndarray                    # share of the past STRICTLY below today
def carry_haircut(share, low: float, high: float, floor: float) -> np.ndarray
# labels.py
class Barriers: up: float; down: float; days: int                                            # up, down in units of the forecast move
class Label: entry: datetime; exit: datetime; reason: Literal["target", "stop", "time"]; gross: float; net: float; win: bool; weight: float
def triple_barrier(bars, entries, entry_prices, sides, vol, barriers, cost, funding) -> list[Label]
def break_even(up: float, down: float, cost: float) -> float
# sizing.py
def size_limit(sharpe: float, years: float, max_fraction: float) -> float                    # highest yearly volatility
def sized_weight(vol_target: float, vol_forecast: float, limit: float, max_weight: float) -> float
# decay.py
class DecayRule: promised: float; after: float; k: float; h: float; false_alarm_years: float
class DecayState: day: date; value: float; share: float; alarm: bool; active_days: int       # share = value / h
def decay_rule(promised: float, after: float, false_alarm_years: float) -> DecayRule
def standardise(net, decay: float, first: int) -> np.ndarray                                 # day / forecast of the day before; the first days only give the start
def decay_path(standardised, days, rule: DecayRule) -> list[DecayState]
def positive_mean_bound(n: int, alpha: float, rho: float) -> float
# price_discovery.py; times in microseconds
class Measures: pils: float; ipes: float; is_low: float; is_high: float; cs: float; r: tuple[float, float]
class Leadership: main: Measures; leader: Literal[1, 2] | None; reason: str; table: pd.DataFrame   # one row per lag count and clock shift
def measures(p1, p2, lags: int) -> Measures                                                  # two log prices on one grid
def leadership(t1, p1, t2, p2, grid_s: float, lags: Sequence[int], shifts_ms: Sequence[float], band: float) -> Leadership
# leadlag.py, times in microseconds
def hy_correlation(t1, p1, t2, p2, lags_us) -> np.ndarray      # pairs market 1 at t with market 2 at t + lag; a peak at lag > 0: market 1 leads
def lead_lag_ratio(lags_us, rho) -> float                      # sum of rho^2 over lags > 0, divided by that over lags < 0
# ml.py
class Logistic: coef: np.ndarray; mean: np.ndarray; scale: np.ndarray; fitted_until: datetime
def fit_logistic(X, y, weights, penalty: float) -> Logistic                                  # predict(model, X) -> np.ndarray
def forward_folds(entries, exits, train_min: timedelta, test: timedelta) -> Iterator[tuple[np.ndarray, np.ndarray]]    # purged by exit
# liquidations.py and stream.py
def throttle(events, window: timedelta, keep: Literal["largest", "last"]) -> pd.DataFrame
def summary(events, freq: str) -> pd.DataFrame                                               # one venue; raises on two
def run_stream(sources: Sequence[LiquidationStream], specs, store, stop: threading.Event) -> None    # one thread per venue
```

`regime.py` and `ml.py` start from modules of the sister project; `leadlag` there counts lags in rows and is rewritten for clock time. No code imports it. A result that used the whole sample exists only in the notebooks, in a
function named `hindsight_states` inside the notebook helpers. No service returns it.

## 6. Methods

### 6.1 Residual of a coin against a factor
Daily log returns: `y` of the coin, `x` of the factor, `D` days since the last row. The hidden numbers are the beta `b`, the gap `u` and its last value.

```text
y_t = b_t x_t + (u_t - u_{t-1}) + e_t          Var e = R D
b_t = b_{t-1} + noise                          Var = q D
u_t = phi^D u_{t-1} + shock                    Var = s2 (1 - phi^(2D)) / (1 - phi^2)
z_t = u_t / sqrt(V - P_t)                      V = s2 / (1 - phi^2);  P_t = variance of the filter's error in u
```

- The update uses the Joseph form. `phi^D` lets a gap in the data pass without invented rows. `y` and `x` are divided by their deviation in the training part.
- **Start and fit.** `b = 0` with variance 10, `u = 0` with variance `V`; the first 20 rows do not count in the likelihood (parts of the method, no keys). The daily noise without drift is one unit, of which the share `w` belongs
  to the gap: `V = w / (2 (1 - phi))`, `R = 1 - w`. The likelihood is taken on the 150 points of the grid in 7.2 (`half_lives_days`, `gap_shares` for `w`, `beta_drifts` for `q`), not by a search; the size of the unit is solved
  directly. Last `fit_days` (1,000), at least `min_fit_days` (500), new fit on the first day of every `refit_months`-th month (1: each month).
- **Is there a gap at all?** The likelihood ratio against "no gap" (`w = 0`) does not follow a textbook table, and it depends on fat tails. So the test is a **wild bootstrap**: fit without the gap, flip the sign of each one-step
  error at random, build `bootstrap_draws` (99) new samples with the same filter, fit each again. `p = (1 + number at least as large) / (1 + draws)`; open if `p <= test_level` (0.05). In 800 invented series without a gap it
  opened in 2.5 % (normal) and 4.8 % (fat tails).
- **It misses much, and it is asked often.** With a weak but real gap it opens in 28 % of the cases, with a strong one always (200 series each) [calc]. A closed test means "not shown". Of 20 coins without any gap, about one
  opens each month by luck.
- **The half-life is printed as a range**: all grid values whose log likelihood is within 1.92 of the best. For a weak gap of 8 days the median range was 2 to 20, which means "unknown"; for a strong one 5 to 12 [calc]. The
  correction for bias of the notes, `(5 + 2 e^k + e^(2k)) / (2 n)` on `k = ln 2 / half-life`, holds for a regression on the last value, so only `ar1_half_life` uses it; the likelihood does not need it (median 8 for a true 8).
- **Rule for the study** [note]: enter against the gap at `1.25 <= |z| < 3.5`; leave at `|z| <= 0.5`, at a change of sign, at `|z| >= 3.5`, or after three half-lives. Entry only if the test is open and `|u| (1 - phi^H) > 2 x`
  the round-trip cost of both legs, `H` one half-life. The hedge is `-b` in the factor. The plain rule has the same thresholds on `summed_z`, and its own half-life: beta of 250 days through the origin; `X` = running sum of the
  last 60 residuals; regression of `X` on its last value with a constant; `z` = distance of the last `X` from the mean of that regression over its lasting deviation; 0 if `phi` is outside (0, 1).

**Factor.** With shipped data the factor is bitcoin. It trades at the same hours as the coins and needs no weekend rule. ES, Nasdaq and gold need the user's `csv` or Databento file. For them the filter runs on their sessions,
the coin is sampled at the same instant, `D` counts the days between closes, and on weekends the state is held.

### 6.2 Calm or stress
Three features of the coin's own daily returns: log of the downside deviation (half-life 10 days), and mean over downside deviation with half-lives 20 and 60. They are those of the paper [page]; the log, because the deviation is
skewed, and returns without subtracting a bill rate are ours. Mean and scale come from the training part. The jump model (Shu, Yu, Mulvey) finds two centres `c_k` with a price `L` for each change:

```text
fit:     min over states s and centres c of   sum_t 0.5 |f_t - c_{s_t}|^2 + L x (number of changes)
online:  V_t(k) = 0.5 |f_t - c_k|^2 + min( V_{t-1}(k), min_j V_{t-1}(j) + L );   state_t = the k with the smallest V_t(k)
```

- `online_states` stores a state once. The best path through *all* days, which most examples plot, would change it later. Fits: last `fit_days` (1,000, at least 730), every `refit_months` (1), best of `starts` (10), one of them
  split at the median downside deviation. After a new fit `V` is computed again over its window; stored states stay.
- Calm is the centre with the lower downside deviation. `L` is `penalty`: 35 in the file and in study S; 15 instead moved the online result by 0.04 at most. The paper chooses `L` by the past Sharpe over eight years; coins do not
  have them. 5, 15, 70 and 150 are extra trials.
- Exposure 1 in calm, 0 in stress, decided at the slot after the close and filled by design 8.2. The filtered two-state HMM gives the same output and is a second trial.
- **The fair rival**: volatility target (`target_volatility`, `target_decays` and `target_band` of `[volatility]`) with a cap of 1, scaled so that its average exposure *in the training window* equals that of the switch, with the
  band of the design. Without this step a switch looks good only because it holds less.

### 6.3 Gates
```text
macro:   m = mean of ( -z(change of the 10-year real yield over 63 sessions), +z(change of EURUSD over 63 sessions) ),  z on 756 sessions
         g = 1 + strength x tanh( sign(side) x m ),   strength in [0, 0.5], default 0
carry:   s = share of the last 365 days whose funding (mean of 7 days) was STRICTLY below today's
         c = 1 up to s = 0.80, falling in a line to 0.5 at s = 0.95 and beyond, for longs only
```

- **Why strictly below.** The clamp in the formula of Binance often puts funding at exactly one value, 0.01 % per 8 hours [note]. Counting equal days would put this normal value near the top and cut longs in a quiet market. The
  mean of 7 days needs all its stamps, else `c = 1` with a reason.
- The euro stands for the dollar: a weaker dollar is `+EURUSD`. The two free members are Treasury and ECB. The high-yield spread and equities have no source that we may store. Each member is read with `as_of` and its release
  time; M1 sets 18:00 in New York for the Treasury and 16:30 in Berlin for the ECB, both before 00:00 UTC. With one member missing or older than `[freshness]` allows, `m = 0` and the reason is stated. The numbers of both
  formulas are the shipped values of `[gate]`.
- `g` can reach 1.5, but the weight still passes every cap that comes after it. In the study the gated rule is scaled to the same volatility.
- **Judge**: the gain in net Sharpe must beat the gains of 1,000 copies of the gate shifted in time (at least 180 days). Study G asks for the 97.5th percentile, since it tests two gates. In my worlds this accepts an irrelevant
  gate in 3 %, one that moves the yearly Sharpe of the rule by 1 per unit in 78 %, and one half as strong in only 27 % [calc]. A shift keeps the persistence of the gate, which a shuffle would destroy.

### 6.4 Labels, and a second model
1. Decision at the slot. Entry at `exec_price` of design 8.2: the open of the first bar at or after slot + latency. Barriers are watched on every bar from there on.
2. Barriers: `entry x (1 + side x up x v)` and `entry x (1 - side x down x v)`. `v` is the volatility forecast for the horizon, known at the slot.
3. If one bar touches both, the **stop** counts, and such bars are counted. A stop that opens beyond its barrier fills at the open; a target fills at its barrier, never better.
4. Otherwise the trade ends at the close of the last bar.
5. Net return = gross less fees, slippage and funding by date (rules of the ledger). `win = net > 0`.
6. Weight of a trade = average over its bars of 1 / number of trades open in that bar.
7. Break-even win rate when every trade ends at a barrier: `(down + cost) / (up + down)`.

**The second model** answers "take this trade or skip it?". Five inputs, all known at the slot: volatility forecast, strength of the first rule, `s` of 6.3, the online state of **bitcoin** (6.2; most coins are too young for
their own), the coin's 7-day return. L2 logistic regression on standardised inputs, penalty 1, trade weights from step 6. Folds run forward in time; trades that overlap the test period are dropped. It never enlarges a trade and
never reverses one.

- **When it takes a trade**: forecast win rate above `L / (W + L)`, `W` and `L` the mean net win and mean net loss of the *training* trades. The formula of step 7 would be wrong here: many trades end by time, with neither
  barrier paid.
- **Four arms, same trades and costs**: all trades; skip when volatility is above its median of the past; the model; a **random skip** of as many trades, 1,000 draws. The placebo of the notes, a model trained on shuffled labels,
  is too weak: it skips most trades and so "beats" a losing rule (-0.05 % against -0.20 % a trade [calc]).
- A filter without skill that drops half of independent trades cuts the Sharpe to 0.71 of what it was. So net Sharpe **and** total net profit count, never the hit rate.
- `services/trade_filter.py` builds the labels, fits and compares the arms; notebook 31 calls it, no command does. It calls `licence.require(rows, "allow_ml", ...)` first. The terms of the Binance archive allow models of the
  user for their own trading on their own account, and forbid handing models, weights or outputs to third parties under that permission [page]. So fitted models are written only below `[paths] state`, are never part of a notebook,
  and `share_models` stays `False`.

### 6.5 Size
Kelly says: bet in proportion to the edge. The trap is that nobody knows the edge. With a net Sharpe `S` measured over `T` years, whose square is too high by `1/T` on average:

```text
S2 = max(0, S^2 - 1/T)            c = min( S2 / S^2, max_fraction )          highest yearly volatility = c x S
weight = min( volatility target, that limit ) / volatility forecast,   then every cap that already exists
```

- **It can only lower a size.** The gate of design 11.3 stays after it, unchanged. With a record that is too short, the limit is 0 and the text says "the record does not support a position by this rule". `S` must come from data
  that did not choose the rule; the field says so.
- `max_fraction` is a safety value: 0.5, half Kelly, as shipped and as its upper bound. Under the model's own assumptions, capital halves at some time with probability 1/2 at full Kelly, 1/8 at half and 1/128 at a quarter.

### 6.6 Is the strategy still alive?
The user types what the strategy promised: a **net** yearly Sharpe per active day. The live record never changes it. Each active day gives `x = net return of the day / volatility forecast of the day before`, from the run's own
P&L (`day_pnl` of M4, all costs included) over its `capital`.

```text
C_t = max( 0, C_{t-1} + k - x_t )        k = (promised + after) / (2 sqrt(365))        alarm when C_t > h
```

- `h` is solved so that a healthy strategy waits `false_alarm_years` on average for its first false alarm: Siegmund's formula, `days = (exp(-2 d b) + 2 d b - 1) / (2 d^2)`, `b = h + 1.166`, `d` = mean step of the chart. A Markov
  chain with 500 states agrees within 0.02 in `h` and is the check in the tests. `after` is 0: the edge is gone.
- **The chart is not set back after an alarm.** It stays above `h` if the edge is gone, and falls back by itself if the alarm was false. It starts on the first active day after `promised_sharpe` was typed or changed;
  `trade status` prints that day, so a lowered promise shows. The check runs once in a UTC day, after the first `live_vs_sim` of that day has finished, and computes the chart anew from the journal; no state is stored.
- The volatility forecast is an exponential average of the squared returns of active days, weight `volatility_decay` on the past. It starts as their mean over the first `min_active_days`; the chart begins on the next active day.
  A day without position and without trade is skipped: a rule that waits is not dying.
- **Active days, not calendar days.** Promised Sharpe per active day = Sharpe of the backtest / sqrt(share of active days): 1.0 with a position on half of the days is 1.41. The 7 years are 2,555 active days, 14 calendar years
  for such a rule. `model size` and `trade status` print both forms, so that nobody types the wrong one.

| Promised Sharpe | One false alarm in 3 years | in 7 years | in 15 years |
|---|---|---|---|
| 0.5 | caught after 1.8 years | 3.4 | 5.6 |
| 1.0 | 1.2 | **2.0** | 3.0 |
| 1.5 | 0.9 | 1.3 | 1.9 |

- **The rival is `k = 0`**: the same chart is then simply the drawdown in units of volatility. At 7 years it needs 3.42, 2.08 and 1.06 years for a promise of 0.5, 1 and 2, against 3.39, 2.01 and 0.97. The gain is 1 to 8 %. The
  real gain is the honest `h`, and both share the code. `trade status` shows both. Fat tails moved the 7 years to 7.4, clustered volatility with an estimated forecast to 6.4 [calc].
- **Is it proven good?** That is another question, with a bound that stays valid if you look every day (Howard et al.; `alpha` = `proven_level`, 0.05 below; `rho` = 120 days is part of the formula): `sum of x > sqrt( 2 (n + 120)
  ln( 1 + sqrt((n + 120) / 120) / 0.1 ) )`. After one year this asks for a realised Sharpe of 2.85, after five years for 1.26 [calc]. Testing the usual 95 % figure every day from day 30 instead calls 33 % of worthless strategies
  "proven" within 3 years; the bound 2 %.

**What an alarm does**: event code `strategy_decay`, severity warning, on the channels of design 10.1, again every `repeat_days` while the chart stays above `h`, and a line in `trade status`. The state stays ACTIVE, orders go
on, and the user decides. One false alarm in 7 years is the shipped value; the table shows what 3 or 15 years would cost.

### 6.7 Which market moves first
Two log prices of one coin, last trade at or before each point of a grid of `grid_s` (1 second; study P also takes 0.1, 10 and 60). An error-correction model with `K` lags gives the pull `a` of each price towards the other, the
covariance `O` of the shocks and the lag sums `G`. The model has a constant for each day, which takes up the basis. With `w = (a2, -a1) / (a2 - a1)`:

- **PILS** (main number): `v = O w`; share of market 1 = `v1^2 / (v1^2 + v2^2)`. It does not take noise for lateness.
- **IPES**: `r_i` = the first reaction of price `i` to a lasting shock of size 1: `r = O x / (x' O x)`, `x = w / (w' (I - G) 1)`. Share of 1 = `exp(-|r1 - 1|) / ( exp(-|r1 - 1|) + exp(-|r2 - 1|) )`. It sees a market that
  overshoots, which PILS takes for a leader.
- Information share, both orders, as a **range**; component share: shown for comparison with papers. In an invented tie with one noisy market, the component share said 0.975 and PILS 0.506.
- **Lead-lag ratio**: Hayashi-Yoshida correlation at lags in milliseconds on the raw trades, without a grid; squares summed over positive lags, divided by those over negative ones. This is the simple rule.

**"No leader"** if PILS or IPES lies within `no_leader_band` (0.05) of one half, if a reaction is below 0, if PILS and IPES name different markets (the same as `r1 + r2 > 2`), if another `K` of `lags` (5, 10, 20, 50) changes the
name, or if a clock error of `clock_shifts_ms` (10, 20 or 50) does. The clocks of the two engines cannot be compared from outside, so an answer faster than that is not an answer. Perpetual stamps are in milliseconds, spot in
microseconds since 2025 [note].

### 6.8 Liquidations
| Feed | What it says about itself [page] | `completeness` | `side` of the forced order | `qty_base` | `price`, `price_kind` |
|---|---|---|---|---|---|
| Bybit `allLiquidation.{symbol}`, 500 ms | "all liquidations that occur on Bybit" | full, as the venue states | `S` is the side of the **position**: `Buy` becomes `sell`, `Sell` becomes `buy` | `v` | `p`, bankruptcy |
| Binance `<symbol>@forceOrder`, 1,000 ms | only the **largest** order per symbol in 1,000 ms | sampled | `S` | `z`, filled | `ap`, average |
| OKX `liquidation-orders`, all swaps in one channel | "doesn't represent the total number of liquidations"; not in order of time | sampled | `side` | `sz` contracts x size of one | `bkPx`, bankruptcy |
| Binance COIN-M files, 2023-06-25 to 2024-10-14 [note] | every row doubled in the files opened, one row a second at most | sampled | as given | contracts x multiplier / price | average |

- `side` = `sell` closes a long. `period_end` is the stamp of the event (`T`, `ts`), `available_at` the time of receipt.
- **One symbol per stream at Binance, not `!forceOrder@arr`.** That stream now mixes USD-M and COIN-M contracts, whose sizes have different units [page].
- `throttle(events, window)` applies the Binance rule to a full feed: it keeps the largest per second. On a Bybit tape this shows what such a feed would hide. In the pilot on Deribit it kept 39 % of the amount, and less when it
  mattered most: 76 %, 50 %, then 26 % as the pace rose [note].
- Output per hour and day: amount, share of longs, largest order, seconds with an event, each with its completeness. **Venues are never added up**, and a bankruptcy price is not a trade price. Shares of open interest use the
  single-sided figure of the design.
- No forecast. Carry foretells the liquidation of shorts, not of longs, in the one careful source, and no test out of sample was found [note].

## 7. Recorder, configuration, commands, errors, safety

### 7.1 `record --stream`
A second process, started by systemd or Task Scheduler as printed by `schedule`. It keeps one connection per venue, with the extra `stream` (`websockets`).

- It writes into **its own store** (`[paths] stream`), because the design allows one writer per store. The user lists it in `extra_stores`.
- Each message first goes to an append-only file, flushed every `stream_flush_s`, and every `stream_roll_min` into Parquet with an atomic rename. After a crash the file is read again; keys remove doubles. It is removed only when
  its Parquet file has been written and read back.
- `venue_event_id`: no feed gives an id, so it is a hash of symbol, time, side, size, price and the count of equal events before it in the same message.
- **Silence proves nothing.** A wrong address or symbol gives an open connection, answered pings and no event for ever: since 2026-04-23 Binance sends these streams only below `/market`, and an old address stays silent [page].
  So each connection also takes one busy **witness** stream, which is not stored: `btcusdt@markPrice`, `tickers.BTCUSDT` (every 100 ms), `mark-price` of OKX (every 10 s at least) [page]. Each subscription must be confirmed. An
  hour counts as `done` with 0 rows only while the witness speaks.
- No witness for `stream_quiet_s`: reconnect; the wait doubles between the two values of `stream_reconnect_s`. The time from the last witness to the first one after the confirmed subscription is a gap in `coverage`.
- Binance ends every connection after 24 hours [page]. After `stream_renew_h` a second one opens, and the first closes once the witness of the second has spoken; keys remove what both saw. Pings: the server's every 3 minutes at
  Binance, ours every 20 seconds at Bybit and OKX [page].
- `LiquidationStream.liquidations` yields an empty `Batch` at least every `stream_flush_s` while the witness speaks, so that the loop can stop and flush, and a `Batch` with a `Gap` after each reconnect.
- It obeys `min_free_gb`, pings its own heartbeat address, needs no key and cannot send orders. **What it did not record is lost.** The size of a day is unknown and is measured in the first week.

### 7.2 Configuration
```toml
[paths]
stream = "data/stream"                  # the store of `record --stream`; list it in extra_stores too
[recorder]
stream = []                             # liquidations, or empty
stream_venues = ["bybit", "binance"]    # bybit, binance, okx; okx needs your date in [providers.okx]
stream_assets = ["BTC", "ETH"]          # the USDT perpetual of each
stream_flush_s = 10                     # seconds; 1 to 60
stream_quiet_s = 60                     # seconds without the witness, then reconnect; 20 to 600
stream_reconnect_s = [1, 60]            # seconds, first and longest wait before a new try; 1 to 600
stream_renew_h = 23                     # hours until a new connection takes over; 1 to 23
stream_roll_min = 60                    # minutes between Parquet files; 5 to 60
stream_heartbeat_url_env = ""           # the NAME of the variable
[residual]                              # read by `model residual`; days are daily bars
factor = "BTC"                          # an asset id with daily bars; not the coin itself
fit_days = 1000                         # 500 to 3000
min_fit_days = 500                      # at least 500, at most fit_days
refit_months = 1                        # months between two fits; 1 to 12
half_lives_days = [2, 3, 5, 8, 12, 20]  # the grid of 6.1; above 0, rising
gap_shares = [0.1, 0.25, 0.5, 0.75, 0.9] # each above 0, below 1, rising
beta_drifts = [0.0, 1e-5, 1e-4, 1e-3, 1e-2] # each 0 to 0.1, rising; 0 = fixed beta
bootstrap_draws = 99                    # samples of the test for a gap; 99 to 9999
test_level = 0.05                       # the test is open at or below it; 0.01 to 0.10
[regime]                                # read by `model regime`
penalty = 35.0                          # price L of a change of state; above 0, up to 1000
fit_days = 1000                         # 730 to 3000
min_fit_days = 730                      # at least 730, at most fit_days
refit_months = 1                        # months between two fits; 1 to 12
half_lives_days = [10, 20, 60]          # of the deviation, then of the two ratios; each 2 to 250
starts = 10                             # tries of one fit, the best counts; 1 to 100
[gate]                                  # read by `model gate`
macro_strength = 0.0                    # 0 = no gate; 0 to 0.5
macro_change_sessions = 63              # 5 to 252
macro_window_sessions = 756             # at least 252, up to 5000
carry_window_days = 365                 # at least 180, up to 3650
carry_mean_days = 7                     # 1 to 30
carry_from = 0.80                       # share of days below; 0.5 to 0.99, below carry_to
carry_to = 0.95                         # share from which the smallest factor holds; 0.5 to 1
carry_floor = 0.5                       # smallest factor; 0 to 1
[sizing]                                # read by `model size`
max_fraction = 0.5                      # share of full Kelly; above 0, at most 0.5 (safety bound)
[leadership]                            # read by `model leadership`
grid_s = 1.0                            # seconds between two points; 0.1 to 60
lags = [10, 5, 20, 50]                  # 1 to 100 each; the first is the main one
clock_shifts_ms = [10, 20, 50]          # 0 to 1000 each, in both directions
no_leader_band = 0.05                   # distance from one half; 0.05 to 0.5
max_gap_s = 60                          # seconds; a day with a longer hole has no result; 1 to 600
[decay]                                 # read by `monitor`
false_alarm_years = 7.0                 # years of 365 active days until a healthy strategy gives one false alarm; 1 to 100
sharpe_after = 0.0                      # yearly Sharpe of a dead strategy; 0 to 10, below promised_sharpe unless that is 0
volatility_decay = 0.97                 # weight of the past in the volatility forecast; above 0, below 1
min_active_days = 30                    # days that give the first forecast; at least 30, up to 365
proven_level = 0.05                     # error level of "proven"; 0.001 to 0.10
repeat_days = 7                         # days until the alert is sent again; 1 to 30
unknown_after_days = 7                  # days without a figure, then `decay_unknown`; 1 to 7
[runs.<name>]
promised_sharpe = 0                     # net yearly Sharpe per active day, typed by you; 0 = the decay check is "not armed"; 0 to 10
```

`[residual]`, `[regime]`, `[gate]`, `[sizing]` and `[leadership]` serve these commands. **No run in `paper`, demo or live reads them.** Labels, the second model and the trading rules of the studies have no command, so they have
no key: their numbers stand in the registered study, and users pass their own as arguments. **What is registered with a study is no key.** Shipped values and bounds are mine [default]. `promised_sharpe` is 0 and not `"unset"`,
because an unset key stops a live run; `doctor` adds it as 0 and never fills it. Nothing in M8 costs money. `[providers.okx]` comes with M4b. `config_version` rises by one from what the part built before left; `doctor` gets the
step.

### 7.3 Commands
| Command | Does |
|---|---|
| `model residual` with `--asset`, `--factor`, `--at` | beta, gap, `z`, range of the half-life, `p`, and "open" or "not shown" |
| `model regime` with `--asset`, `--at` | online state, days in it, exposure, beside the volatility target |
| `model gate` with `--asset`, `--side`, `--strength`, `--at` | each macro member with its age, `m`, `g`; funding of 7 days, `s`, `c` |
| `model size` with `--sharpe`, `--years`, `--trials`, `--active-share` | the limit of 6.5; the Sharpe per calendar day and per active day; prints beside it how good the best of that many useless rules would look |
| `model leadership` with `--asset`, `--day`, `--grid` | the measures of 6.7, or "no leader" with the reason |
| `liquidations` with `--venue`, `--asset`, `--start`, `--end`, `--throttle` | the figures of 6.8 with their completeness |
| `trade status`, changed | `C / h`, first day, active days, the drawdown chart beside it, "proven" or not |
| `data fetch --source binance --table liquidations` | the COIN-M files |

`backtest` and `validate` get no new option: a gate or state is used inside the user's `Strategy`, where the purity test and `strategy check` see it. Studies run through their notebooks. Exit codes as in design 13.4; a "not
shown" is code 0. The HTTP API gets `/v1/model/size` and `/v1/model/break-even`, formulas only.

### 7.4 Errors
| Situation | Behaviour |
|---|---|
| fewer rows than the minimum, or a constant factor | no fit, reason given; the other coins go on (code 4) |
| no convergence, a covariance that is not positive, both centres equal | that fit fails and counts; the last fit is **not** used again |
| a fit or feature uses a row with `available_at` after the decision | error `look_ahead`; the study stops. This one is never skipped |
| source without `allow_ml` | `LicenceError`, exit code 5 |
| the P&L of a day is missing | the day is not counted; after `unknown_after_days` such days in a row `decay_unknown` is sent |
| a subscription refused, or an unknown field that is needed | that venue is a gap with its reason, an error in the log; the other goes on |

### 7.5 Safety
- Nothing here sends, signs or reads a key. Tests prove that no pure module of section 5 imports `brokers`, `engine_nt` or `ops`, and that `stream` imports of these only the heartbeat of `ops`. Only `monitor.py` and `services/`
  call `decay`.
- **M8 changes no row of the state table of design 11.3.** The decay check can only add an alert. It cannot loosen, delay or replace a stop, a limit or `live_vs_sim`.
- `strategy list` shows no strategy of M8, and `trade run` knows none. One may be proposed only after its study says "supported", and then as a new spec for the author.
- **Built without keys** [author]. Streams are tested on invented messages with a loopback server (`testing/loopback/`; M8-0 brings its common part, M5c adds its three venues) and stay `experimental` until their live test has
  run once.
- Personal numbers (promised Sharpe, sizes) appear in no alert: the alert says "monitor at 104 % of its limit".

## 8. Tests with known answers

Exact values are asserted to half a unit of their last digit. Random worlds are asserted as bounds, with their own seed.

### 8.1 Exact
| # | Case | Answer |
|---|---|---|
| 1 | `filter_rows`, `phi = 0.9`, `s2 = 1e-4`, `R = 4e-4`, `q = 1e-3`, start `b = 1` with variance 0.04, `u` at its stationary variance; rows `(y, x, D)` = (0.02, 0.01, 1), (-0.03, -0.01, 1), (0.01, 0.02, 3) | `b` 1.008049, 1.024098, 1.017737; `u` 0.00103328, -0.00115179, -0.00187931; `z` 0.443084, -0.363761, -0.428179; log likelihood 7.553556 |
| 2 | one row `(y, x, D)` = (0.01, 0.02, 3), other values of test 1 but `q = 0`, start `b = 1`, `u = 0.01`, both with variance (0.04, 4e-4); in one step, and in three daily steps that keep the last *observed* `u` | both: `b` 0.99609112, `u` 0.00647116, log likelihood 2.31707507; covariances equal to 1e-15 |
| 3 | `ar1_half_life`: bias of `kappa`, 250 rows | true half-life 10: 0.016584; 5: 0.017234 |
| 4 | measured `phi` 0.93, 0.97, 0.985, 250 rows: corrected half-life | 12.39 days (raw 9.55); 48.78 (22.76); "none" (45.86) |
| 5 | jump model, centres -1 and 1, `L = 2`, values -1.2, -0.8, 0.6, -1.1, 0.9, 1.3, 0.7, 1.1 | online 0 0 0 0 0 1 1 1; best full path 0 0 0 0 1 1 1 1; `L = 0`: 0 0 1 0 1 1 1 1 |
| 6 | clean change from -1 to 1: observation on which the online state changes | `L` = 5, 15, 35, 70, 150: the 3rd, 8th, 18th, 36th, 76th; full path: the 1st |
| 7 | carry haircut at the shares 0.79, 0.875, 0.95, 0.99; 365 days, 200 of them equal to today, 30 above | 1, 0.75, 0.5, 0.5; share 0.369863, haircut 1 (counting equal days: 0.917808, haircut 0.607306) |
| 8 | barriers. Bars (open, high, low, close): (100, 101, 99, 100), (100, 105, 97, 103), (103, 104, 102, 102.5), (97, 99, 95, 98), (101, 102, 100, 101.5); cost 0.2 %. (a) long at bar 2, +4 %, -2 %; (b) long at bar 3, the same; (c) long at bar 3, +4 %, -8 %, 3 bars; (d) short at bar 3, +4 %, -2 % | (a) both touched: stop at 98, net -0.022; (b) gap: stop at 97, gross -0.058252, net -0.060252; (c) time, 101.5, gross -0.014563, net -0.016563; (d) target at 98.88, not at the open of 97: net +0.038 |
| 9 | trades over bars 1 to 4, 3 to 6, 8 to 9: weights | 0.75, 0.75, 1 |
| 10 | break-even, (4 %, 2 %, 0.2 %) and (2 %, 2 %, 0.2 %) | 0.366667; 0.55 |
| 11 | coin tosses of ±1, target 4, stop 2 | win 1/3, mean length 8. With an end after 6: win 0.125, stop 0.453125, time 0.421875, length 4.625. With 55 % heads, no end: win 0.472245, length 8.334677 |
| 12 | size limit for (S, T) = (0.8, 4), (0.8, 2), (0.4, 4), (1.2, 4) | 0.40, 0.175, 0, 0.60 |
| 13 | growth with one estimated number, S = 1, T = 3 | best fraction 0.75 gives 0.375 of growth, full Kelly 0.3333; at T = 1: 0.5 gives 0.25, full Kelly 0 |
| 14 | `h` at 7 years for a promise of 0.5, 1, 1.5, 2 | 40.30, 34.14, 29.72, 26.38 (tolerance 0.05); mean delay 3.39, 2.01, 1.35, 0.97 years; the Markov chain of the test gives the same within 0.02 and 1 % |
| 15 | bound of 6.6 at 365 days, `alpha` 0.05, `rho` 120 | 54.3873 |
| 16 | `a = (-0.1, 0.3)`, `O = [[1, 0.6], [0.6, 1.5]]`, no lags | PILS 0.543396; information share of 1: 0.485106 to 0.919149; component share 0.75; `r` 1.021277, 0.936170; IPES 0.510637 |
| 17 | (a) same, with lag sums [[-0.2, 0.1], [0.15, -0.1]]; (b) reactions `r` 1.6 and 1.0; PILS is also `r1^2 / (r1^2 + r2^2)` | (a) PILS 0.543396; `r` 1.085106, 0.994681; IPES 0.480064: **no leader** (inside the band). (b) PILS 0.719101, IPES 0.354344: outside the band but they disagree: **no leader** |
| 18 | same `a`, `O = diag(1, 1.5)` | PILS 0.8; information share 0.857143 in both orders; IPES 0.570947 |
| 19 | Hayashi-Yoshida: x at 0, 2, 5, 9 = 0, 1, 0, 2; y at 0, 3, 6, 9 = 0, 1, 1, 3; market 1 is x; lags -1, 0, 1 | 0.730297, 0.730297, 0.912871: x leads |
| 20 | liquidations in three seconds: (5, 3, 1), (10), (2, 2) | total 23; largest per second keeps 17 (73.9 %); last keeps 13 (56.5 %) |
| 21 | invented messages: Bybit `S` Buy, `v` 2, `p` 100; Binance `S` SELL, `z` 3, `p` 98, `ap` 99; OKX `side` buy, `sz` 13, contract of 0.01 | sell 2 at 100, bankruptcy; sell 3 at 99, average; buy 0.13, bankruptcy |

### 8.2 Invented worlds
Each is a function in `crypto_quant.testing` with these numbers. "Seen" is what my own prototype gave (regimes: 6 starts, new fit every 30 days). The full size runs once at the gate of its part; CI runs a tenth of it with wider
bounds.

| World | Seen | Test asserts at full size |
|---|---|---|
| **Half-life.** Random walks, 60, 120, 250 rows, 20,000 each: share with an `ar1_half_life` (raw) of 1 to 20 days | 77 %, 53 %, 19 % | within 2 points |
| **Residual.** 1,000 days of fit, 730 of test. `x` normal, 3 % a day; `beta = 1.2 + 0.6 sin(2 pi t / 1500)`; gap with a half-life of 8 days; daily shock of the gap and other noise 1.2 % and 1.8 % (weak), 2.0 % and 0.8 % (strong), 0 and 1.8 % (none), normal | | |
| test opens: none, 400 series; the same with fat tails (`t`, 4 degrees, variance `0.05 + 0.10 e^2 + 0.85 v`); weak and strong, 200 each | 2.5 %; 4.8 %; 28 %; 100 % | none: at most 8 %; strong: at least 90 % |
| net Sharpe of the rule of 6.1 without test and cost condition, 10 bp per side and leg, 200 series; state filter / plain rule with 24 days as its longest trade | strong 1.71 / 1.10; weak 0.26 / 0.00; none -0.21 / -0.23 | strong: above 1.3, and 0.3 above the plain rule; none: below 0.1 |
| **No regimes.** Normal returns, volatility 60 %, Sharpe 0.3, 2,920 days, first 1,000 for the fit, `L = 35`, 10 bp, 400 worlds | hold 0.29; online 0.16; volatility target 0.26; hindsight 1.20 | hindsight at least 0.5 above online; online not above hold by 0.1 |
| **Two regimes.** Calm: drift +60 % a year, volatility 40 %, 250 days on average; stress: -60 %, 90 %, 80 days; the rest as above | true state 1.29; volatility target 0.81; online 0.66; hold 0.62; hindsight 1.52 | the true state beats online by 0.3; report only the rest |
| **Gate.** A rule with a yearly Sharpe of `1 + a z`, `z` a normal AR(1) with a half-life of 90 days, seen a day before; volatility 40 %, 3,250 days, 10 bp, 1,000 shifts, 400 worlds | above the 97.5th percentile: `a = 0` 3 %, 0.5 27 %, 1 78 % | `a = 0`: at most 6 %; `a = 1`: at least 65 % |
| **Second model.** Win +3.8 %, loss -2.2 % net; log odds `-0.7328 + 0.5 x1`, so 1/3 on average; four inputs without effect; 400 trades to learn, 800 to test, 400 worlds | per signal: all -0.20 %; perfect filter +0.17 %, takes 35 %; model +0.14 % | model above all trades and above the random skip, below the perfect filter |
| **Decay.** Sharpe 1, one false alarm in 7 years, 4,000 paths: normal; `t` with 4 degrees; the same with variance `0.02 + 0.08 e^2 + 0.90 v` and the forecast of 6.6 | 6.9; 7.4; 6.4 years | 5.5 to 8.5 |
| **Looking every day.** No edge, from day 30, 3 years | bound 2.2 %, usual 95 % figure 32.7 % [note] | below 5 %; above 20 % |
| **Leadership.** One price seen by two markets with noise 0.2 and 1.0; one market a step behind; 200,000 steps | PILS 0.50, component share 0.96; PILS above 0.99 [note] | PILS 0.49 to 0.51, no leader; leader named |
| **Clock.** One path, trades at random times in two markets, the second 50 ms later | best lag +50 ms [note] | exact; sign turns when swapped |

### 8.3 Behaviour
- **No look-ahead**: change every row after `t`; all outputs up to `t` stay bit for bit the same. For `residual`, `regime`, `gate`, `ml`, `decay`. The hindsight helper must *fail* this test.
- **Same result for any number of workers**: each coin, date and draw gets its own `SeedSequence` key, so 1, 4 and 16 workers give identical bytes.
- `sized_weight` never exceeds the weight without the limit; a gate at strength 0 leaves every weight unchanged. An alarm changes no state, order or file but the journal and the alert. A replay of the day gives the same alarm.
- Stream, against a loopback server: cut in the middle of a message; change of connection after 23 hours with no loss and no double; doubled message; events stop but the witness speaks (`done`, 0 rows); pings answered but no
  witness (gap); subscription never confirmed (gap); full disk; unknown field.
- Each key of 7.2: another value moves the result, one step beyond its bound is a `ConfigError` with file, line and key.
- Every source without `allow_ml` is refused, tested over the whole registry. No committed notebook holds coefficients.

## 9. Studies and notebooks

Rules are fixed now. Each study is registered before its first result (design section 9), as `m8-r`, `m8-s` and so on, with the settings it used, with the intervals named here as input of `judge` (M2), and a refuted one is
published at the same size. Costs unless stated: 10 bp per side and leg, funding by date, the same at double cost as a second look.

| # | Question | Sample | Intervals judged | Supported / refuted |
|---|---|---|---|---|
| R | Do gaps to bitcoin close, after costs? | Binance archive; each month the 20 perpetuals largest by volume of the month before **among those with 500 days of bars**, no stable, wrapped or tradfi coin; 2022-01 to 2026-11, judged as a whole; 2025-01 on is the holdout, shown apart | net Sharpe of the equal-risk book of open pairs; its difference to the plain rule; 95 % each | both above 0 / either below 0 |
| S | Does the calm-or-stress switch beat a volatility target? | bitcoin and ether spot, from 1,000 days after 2017-08-17 to 2026-11 | difference in net Sharpe at equal average exposure, one for each coin, 97.5 % | either above 0 / both below 0 |
| G | Does macro, or extreme carry, improve the trend rule of M3a? | bitcoin spot; macro (`strength = 0.5`) from 2018-01; carry from 2020-09, one year after the first funding | rank of the gain in net Sharpe among 1,000 shifts, one for each gate | either above 0.975 / both at or below 0.5 |
| M | Does a second model save a trend rule? | the author's weekly momentum rule on the universe of R, but with 365 days of funding instead of the 500 days; a trade is one coin from one Monday, barriers 2 and 1, at most 7 days, 1-hour bars; 2021-07 to 2023-06 only to learn, test 2023-07 to 2026-11 in steps of 90 days | model less volatility filter in net Sharpe, the same in total net profit, model less the mean random skip in net Sharpe; 95 % each | all above 0 / any below 0 |
| P | Does the perpetual lead spot? | bitcoin, 30 days drawn by seed from 2025-01 to 2026-11, without the pilot days of the notes; 1 second, 10 lags | mean PILS of the perpetual over **all** valid days, bootstrap of days: as stamped, and with its stamps moved 50 ms each way; 95 % each | all three above 0.5 / all below 0.5 |

- **Why R and M start late.** The perpetuals of Binance began in September 2019, and most coins came in 2020. With 500 days of bars a cross-section exists from about 2022. A month with fewer than 10 such coins is left out, and
  the count is shown.
- **D** (nb 32: the table of 6.6 and the world "Decay") is a calculation, and **L** (nb 34: the share that a one-per-second feed keeps of 30 days of our own Bybit record) is a measure. Neither has a verdict.
- M trains on some 800 trades, but they come from about 100 Mondays and move together. The intervals are drawn by weeks.
- **What will likely come out.** Samples of 3.4 to 8.9 years give a Sharpe with an error of 0.54 to 0.34. With 80 % power they find an effect of 1.5 to 0.9, or a difference of 0.7 to 0.4 between two rules that move together
  (0.9) [calc]. So R, S and M will most likely end as *inconclusive*. That is a result: "no gain shown" is then written beside the module, in the guide and in the docstring.
- Trials are counted: R 2; S 2 coins x (5 penalties + HMM) = 12; G 2; M 3; P 4 (one for each grid). Intervals use the paired block bootstrap of the design.
- R and M use perpetuals, which a resident of Brazil does not get at Binance (design 11.4). They are research. Second looks: M on spot, long only; R with ES, Nasdaq or gold from the user's file, local and never published. Those
  hourly bars cost about 3 USD once at Databento, or its credit [note]; the author has bought no CME history (design 16.1), and first R must show something with bitcoin alone.
- **Time**: the bootstrap took about 0.5 seconds per coin and month on one processor, so R needs about 10 minutes. A leadership day has millions of trades; M8d measures one day first, and above 10 minutes a day uses fewer hours
  and says so.
- The numbers of M8 are 28 to 34; M6 has 18 to 21 and M7 has 22 to 27.

| Nb | Question | Class and committed part | Local part |
|---|---|---|---|
| 28 | Is your regime chart looking into the future? | invented prices, interactive; study S on the Binance archive, static | none |
| 29 | Does the gap close, or does it only look so? | random walks, interactive; study R, static | ES, Nasdaq, gold |
| 30 | Does macro help a trend rule? | Treasury and ECB, interactive; study G, static | none |
| 31 | Does a second model save a trend rule? | labels by hand, invented; study M as four arms, static, no coefficients | none |
| 32 | How long until you know that a strategy has died? | invented, interactive: size limit and decay chart with sliders built from fixed frames | the user's own run |
| 33 | Who moves first, spot or perpetual? | invented pairs, interactive; study P, static | other venues |
| 34 | What does a liquidation feed hide? | invented tape, interactive; Binance COIN-M file of 2024-08-05, static | study L, OKX |

Everything from Bybit, OKX and the Binance **stream** is local, results included, so notebook 34 publishes no figure of study L. Title, class and stamp as in design 15.1 and 15.2.

## 10. Order of work

| Part | Content | Needs | Gate |
|---|---|---|---|
| **M8-0** Stream recorder; may be approved alone | `record --stream`, Bybit and Binance, then OKX; table `liquidations`, COIN-M files; `liquidations` command | M1; for OKX M4b; your word (open point 1) | test 21, behaviour tests; the COIN-M file of 2024-08-05: 1,904 rows become 952 [note]; 7 days on the server, every gap explained, size of a day printed |
| **M8a** Labels, size, decay | `labels`, `sizing`, `decay`, check in `monitor`; nb 32 | M3a; the check itself needs M4 | tests 8 to 15; replay of a recorded day gives the same alarm; no change of state |
| **M8b** Regimes and gates | `regime`, `gate`; studies S, G; nb 28, 30 | M3a | tests 5, 6, 7; look-ahead test; studies registered before results |
| **M8c** Residual and second model | `residual`, `ml`; studies R, M; nb 29, 31 | M8a (labels), M8b (state) | tests 1 to 4; worlds "Residual" and "Second model"; licence test |
| **M8d** Leadership and liquidations | `price_discovery`, `leadlag`, Binance trades; studies P, L; nb 33, 34 | M1; the reader of Binance trade files of M6c; 30 days of M8-0 for study L only | tests 16 to 20; size and time of one real day printed first |
| **Release 0.4** | docs, `CHANGELOG`, guide "What did not work, and how we know" | M8a and M8b, and one of M8c, M8d | `make check`; notebooks executed; unproven connectors listed as `experimental` |

M8 needs M2 (ledger, studies) and M3a (trend, volatility), M8d also M6c, and does not touch orders. M8-0 may start long before the rest. It, M6-0 (options) and M7-0 (notices) all change `[recorder]` and `schedule`, so they are
built one after the other: M6-0, M7-0, M8-0. If a study of M8b or M8c is refuted, its module stays for its notebook, with the finding in its first line. No release waits for a good result.

## 11. What changes in the approved design

| Section | Change |
|---|---|
| 5, 5.1, 9 | `stream` joins the parts that touch the outside world; the files and services of section 5; the invented worlds of 8.2 join `testing` |
| 6.3 | `liquidations`: `side` is defined as the side of the forced order; new columns `price_kind` (average, bankruptcy) and `throttle_ms` (0 if none). The table is written for the first time |
| 7.1 | protocol `LiquidationStream` as written in the design, now in the code, with the rule of 7.1 for empty batches |
| 7.2 | rows for liquidations (Bybit, Binance, OKX; local) and Binance trades (archive `aggTrades` through `TradeSource`, table `trades`; chart-only) |
| 7.3 | `record --stream` as a second process with its own store and heartbeat |
| 10 | `monitor` runs a **third** check, `decay`: a warning only. The design says "runs two checks" |
| 10.1 | event codes `strategy_decay` and `decay_unknown`; one more allowed field, "monitor as a share of its limit" |
| 13.1, 13.4 | the tables and keys of 7.2; commands `model`, `liquidations`; more lines in `trade status` |
| 13.5 | extra `stream` (`websockets`), part of `all`; two API routes |
| 15.3, 17 | notebooks 28 to 34; M8 in five parts. The extreme-carry gate is new in M8; flows (A7), attention (D6), connectedness (C6) and PCA portfolios (A6), rows of the brief, are taken out, each with its reason in section 2 |

Approving this document approves these changes (design section 18). Nothing changes in sections 2, 8, 11 and 12.

## 12. Open points for the author

Point 1 comes first: **while it waits, data are lost for good.** It can be answered without the rest of this document.

| # | Question | Recommendation | Until you answer |
|---|---|---|---|
| 1 | **Data are lost while this waits.** Shall the liquidation recorder start now, before the rest of M8? The feeds have no history. It needs a second small service on your server and one open connection per venue, no key. The streams of Bybit and Binance are public, but their data may only stay on your machine, and the terms of the Binance stream, unlike those of its archive, give no permission for personal trading [note] | **yes, right after M1, with Bybit and Binance**, for study only, after you have read the terms. OKX joins once its date stands in `[providers.okx]`, the same one that paper trading at OKX (M4b) needs | nothing is recorded; every day without it is lost |
| 2 | **The decay alarm only warns.** Or should it also stop new entries, like a breach of `live_vs_sim`? | **only warn**: a healthy strategy too gives an alarm, after 7 years on average, and a stop at that moment may also cost | it only warns |

Approving this spec also approves two calls of mine: no strategy of M8 can be traded by a shipped command until a separate spec says so, and machine learning stays at one small linear model.

## 13. Not verified

- That Bybit's feed is complete: it is the venue's own statement. How often OKX pushes, and that its `bkPx` is the bankruptcy price: the page calls it "liquidation mark price".
- The size of a day of liquidations; whether the streams may be used from every country; how often the witness of Binance speaks.
- The size of the Binance `aggTrades` files, and the number of perpetuals with 500 days of bars in 2022-01, or with 365 days of funding in 2021-07. M8c and M8d print them before their studies are registered.
- The clauses of the Binance terms on models (dataset terms 1.1, 4.2) are my reading, not legal advice. The licence record of M0c must say `allow_ml` for the archive, as the notes read it; else study M refuses itself.
- The shipped values of 7.2, but for those that the text gives a source.
- All results marked [calc] come from worlds that I invented, with one design each. They test code and show traps. They say nothing about real prices.
- The absence of crypto evidence for jump models, meta-labelling and Kalman residuals rests on the notes and a few searches. That is no proof of absence.

## 14. Sources

Research notes of 2026-12-24, in [research](../../research/): synthesis, exogenous-mr-trend, ext-price-discovery-liquidations, ext-ai-text-bet-design, crosssection-statarb-ml-onchain-signals, exogenous-onchain-data, paid-data,
market-data, backtest-execution-methodology.

Read on 2026-12-25:
- Binance, [liquidation stream](https://developers.binance.com/docs/derivatives/usds-margined-futures/websocket-market-streams/All-Market-Liquidation-Order-Streams) (largest order, 1,000 ms, USD-M and COIN-M mixed), and its
  pages `Connect` (24 hours, pings) and `Important-WebSocket-Change-Notice` (`/market`, end of the old addresses); [columns of the archive](https://github.com/binance/binance-public-data/).
- Binance, [Vision Dataset Terms](https://data.binance.vision/Binance_Vision-Terms_of_Use.pdf), version 1.1, updated 2026-12-21, sections 2 to 4: own models, personal trading, no handing on.
- Bybit, [all liquidations](https://bybit-exchange.github.io/docs/v5/websocket/public/all-liquidation): topic, 500 ms, `S` as side of the position, bankruptcy price; pages `ws/connect` (ping every 20 seconds) and `ticker`.
- OKX, [API](https://www.okx.com/docs-v5/en/), "Liquidation orders channel", "Mark price channel", "Connect": fields, contracts, not the total, not in order.
- Shu, Yu, Mulvey, version 3, <https://arxiv.org/html/2402.05272v3>: objective, features, choice of the penalty.
- Kitron, Wengrowicz, "Short-horizon mean reversion in cryptocurrency markets", abstract: <https://arxiv.org/abs/2608.21888>.

Methods, from the notes (opened there on 2026-12-24):
- Gradzki et al., triple barrier on bitcoin and ether: <https://doi.org/10.1186/s40854-025-00866-w>.
- Shen, Huang, Zuo, Zivot, "Misguided Price Discovery" (IPES); Shen, Zhang, Zivot 2025 (PILS); Shen, Zivot 2024 (limits of the older measures): department pages of the University of Washington.
- Bailey, Lopez de Prado, stop-outs: <https://escholarship.org/uc/item/758637dr>. BIS Working Paper 1087, carry and liquidations: <https://www.bis.org/publications/working-paper-1087-crypto-carry.pdf>. Howard et al., bound that
  holds at every look; Siegmund, length of a CUSUM; Avellaneda, Lee, residuals of equities; Hayashi, Yoshida: cited in the notes.

# Market making, microstructure, LVR and ML on the book (rows A1, A2, A5)

Date: 2026-12-24. Scope: what can be shipped in a Python research package with no low-latency path.
Tags: **[P]** read in the paper or source code, **[A]** abstract or skim only, **[D]** our derivation,
**[X]** our own probe (throwaway script, synthetic or one day of data), **[V]** changed or added by the adversarial
check of 2026-12-24 (section 8). Vendor and backtest claims are marked as such.

## 1. Verdict

- The closed-form part is solid and cheap: Avellaneda-Stoikov (AS), Guéant-Lehalle-Fernandez-Tapia (GLFT) and LVR
  have exact formulas. We reproduced published values or simulations for all three. Build them in v1.
- They are models, not strategies. The best live evidence we read (Binance BTC perpetual, 232,897 orders) finds
  negative mean one-second markouts in all 16 cells of its table, and calls common imbalance strategies unprofitable.
- Order-flow imbalance *explains* the same interval (R² about 65 % in equities) and barely *predicts* the next one.
  Mixing the two is the most common error in this topic.
- VPIN is disputed at the root. Crypto trade files carry the true aggressor side, so bulk classification is not needed.
- ML on the book: benchmark papers show large drops on new data. For crypto, boosting or logistic regression is as
  good as deep nets in the one comparison we read. No opened source shows a robust edge net of retail fees.
- LVR is the best product here: it needs only prices, pool state and fees, and no speed.
- Ship simulation, calibration, measurement and cost hurdles. Do not ship a live quoting bot, RL or deep nets.
- Free data is enough for research on perpetuals (Bybit L2 archive, trades archives, Tardis first day of each month).

## 2. Findings

### 2.1 Avellaneda-Stoikov (2008) [P]

World: `dS = σ dW`, unit orders, fills Poisson with `λ(δ) = A exp(-k δ)`, exponential utility with risk aversion `γ`.
`σ` is in price units per square root of time (arithmetic), not a percentage volatility.

- Reservation price (eq. 29): `r = S - q γ σ² (T-t)`.
- Total spread (eq. 30): `δa + δb = γ σ² (T-t) + (2/γ) ln(1 + γ/k)`; ask `r + spread/2`, bid `r - spread/2`.
- Stationary reservation prices (section 2.3), with `ω > γ²σ²q²/2`:
  `ra = S + (1/γ) ln(1 + (1-2q) γ²σ² / (2ω - γ²q²σ²))`,
  `rb = S + (1/γ) ln(1 + (-1-2q) γ²σ² / (2ω - γ²q²σ²))`, suggested `ω = γ²σ²(q_max+1)²/2`.
  These are for the no-trading problem, so use GLFT for stationary quotes.
- Eq. 29-30 come from a first-order expansion of the arrival term. The spread does not depend on `q`.

Published example (S=100, T=1, σ=2, dt=0.005, k=1.5, A=140, 1000 paths), with our run on 20,000 paths [X]:

| γ | Strategy | Spread paper / ours | Profit paper / ours | Std paper / ours | Std final q paper / ours |
|---|---|---|---|---|---|
| 0.1 | inventory | 1.49 / 1.492 | 65.0 / 64.9 | 6.6 / 6.5 | 2.9 / 2.9 |
| 0.1 | symmetric | 1.49 / 1.492 | 68.4 / 68.2 | 12.7 / 13.6 | 8.4 / 8.5 |
| 0.01 | inventory | 1.35 / 1.349 | 68.6 / 68.3 | 8.7 / 8.9 | 5.1 / 5.2 |
| 0.01 | symmetric | 1.35 / 1.349 | 68.8 / 68.6 | 12.8 / 13.8 | 8.7 / 8.8 |

The symmetric std is about 7 % above the paper in both cases. Use a loose tolerance there, a tight one on the spread.

### 2.2 GLFT: stationary quotes with inventory limits [P]

Same world with `|q| <= Q`. General form (Guéant 2017, eq. 4.6-4.7), order size `Δ`, `ξ` = aversion to non-execution
risk (`ξ = γ` in model A, exponential utility; `ξ = 0` in model B, running quadratic penalty):

```
c1 = ln(1 + ξΔ/k) / (ξΔ)                                      ; 1/k            if ξ = 0
c2 = sqrt( γ / (2 A Δ k) * (1 + ξΔ/k)^(k/(ξΔ) + 1) )          ; sqrt(γ e / (2 A Δ k)) if ξ = 0
δb(q) = c1 + (2q + Δ)/2 * σ * c2
δa(q) = c1 - (2q - Δ)/2 * σ * c2
spread = 2 c1 + Δ σ c2      (constant in q);   skew per unit of inventory = σ c2
```

Bid = `S - δb`, ask = `S + δa`. Original GLFT is `Δ = 1, ξ = γ`.

Exact asymptotic quotes (GLFT theorem 2): `f0` is the eigenvector of the smallest eigenvalue of the tridiagonal matrix
with diagonal `α q²` and off-diagonals `-η`, where `α = k γ σ²/2` and `η = A (1 + γ/k)^(-(1 + k/γ))`:

```
δb(q) = ln(1 + γ/k)/γ + ln(f0[q] / f0[q+1])/k      δa(q) = ln(1 + γ/k)/γ + ln(f0[q] / f0[q-1])/k
```

Extensions in the same paper:
- Drift `μ` (short-term alpha): replace `(2q+1)/2` by `-μ/(γσ²) + (2q+1)/2` in the bid, and `-(2q-1)/2` by
  `μ/(γσ²) - (2q-1)/2` in the ask. The spread does not change. Diagonal becomes `α q² - β q`, `β = k μ`.
- Adverse selection as a jump `ξ_imp` against each fill (`dS = σ dW + ξ_imp dNa - ξ_imp dNb`): add `ξ_imp/2` to each
  side and use `η exp(-k ξ_imp/2)` in the matrix. This is the cheapest honest way to put adverse selection in quotes.

Our check of approximation versus eigenvector, Q=30, k=0.3, γ=0.01 (parameters of the paper's figure 4) [X]:

| σ, A | q | δb exact | δb approx | δa exact | δa approx |
|---|---|---|---|---|---|
| 0.4, 0.9 | 0 | 3.3245 | 3.3242 | 3.3245 | 3.3242 |
| 0.4, 0.9 | 10 | 4.2307 | 4.2291 | 2.4174 | 2.4193 |
| 0.4, 0.9 | 20 | 5.1197 | 5.1340 | 1.5259 | 1.5145 |
| 1.0, 0.2 | 0 | 3.5257 | 3.5189 | 3.5257 | 3.5189 |
| 1.0, 0.2 | 10 | 8.0227 | 8.3178 | -1.0722 | -1.2799 |
| 1.0, 0.2 | 20 | 11.2452 | 13.1166 | -4.4149 | -6.0788 |

Failure modes:
- The approximation is bad near the limit and with high `σ²γ/(kA)`. The eigenvector costs nothing, so make it the
  default and offer the closed form as an option.
- Negative `δ` means a quote through the mid. A real post-only order cannot do that. Clip at the touch and report it.
- No fees, no queue, no tick, no latency. Fees shift each side: a maker fee `f` in price units adds `f` to `δ` [D].
- The hftbacktest GLFT tutorial says the raw model lost money and multiplies the skew by 0.05 to fix it [P].
  Such an adjustment is an in-sample fit. Treat it as a tuned parameter with its own trial count.

### 2.3 Calibrating A and k from trades

`λ(δ)` is the rate of market orders that reach at least depth `δ` from the reference price.

1. Group trades that share timestamp and side into one market order. Depth = farthest price minus the mid
   just before the order. One market order is many prints.
2. Per side, `λ(δ_j) = #{orders with depth >= δ_j} / T`. Regress `ln λ` on `δ`: slope `-k`, intercept `ln A`.
3. If depths really are exponential, maximum likelihood is `A = n/T`, `k = 1/mean(depth)`. Use it as a check.
4. `σ` = std of mid changes per step divided by `sqrt(step)`, in the same price unit as `δ`.

Traps:
- The hftbacktest tutorial takes the *maximum* depth per 100 ms bin [P]. That undercounts when orders are frequent.
  Planted world with A=8, k=0.3: it returns 6.21 and 0.277. With `λ = -ln(1 - p)/dt`, `p` = share of bins that
  reach `δ`, it returns 8.00 and 0.2996, the same as counting every order [X].
- The same page says its own bins are in half ticks and not fixed [P]. Do not copy its numbers.
- The fit range decides the answer. Tutorial: k = 0.0170 on the full range, 0.0424 on the first 70 ticks [P].
  Our fit on one day of BTCUSDT perpetual (2026-12-01) [X]: k = 0.063 (0-10 ticks, R² 0.59), 0.032 (0-70, R² 0.99),
  0.019 (20-200, R² 0.97). The exponential law is a local approximation: always return the range and the fit error.
- `λ(δ)` ignores the queue. At the touch it is an upper bound on the fill rate of a new order.
- Look-ahead: calibrate on a trailing window that ends before the quote. Use arrival time, not exchange time.

### 2.4 Signals from the book

**Order book imbalance.** `ρ = (Vb - Va)/(Vb + Va)` at the touch, in [-1, 1] (Cartea-Jaimungal slides [P]). Some papers
use `I = Vb/(Vb + Va)` in [0, 1]. Pick one and name it. Slides: imbalance shifts the odds of the side of the next market
order and of the next mid move on Nasdaq. The published paper (Cartea-Donnelly-Jaimungal 2018) was not reachable [A].
Cartea-Wang (2020): stop quoting the side that the alpha runs over [A].

**Order flow imbalance** (Cont-Kukanov-Stoikov [P]), summed over every top-of-book update `n` in the interval:

```
e_n = 1{Pb_n >= Pb_(n-1)} qb_n - 1{Pb_n <= Pb_(n-1)} qb_(n-1)
    - 1{Pa_n <= Pa_(n-1)} qa_n + 1{Pa_n >= Pa_(n-1)} qa_(n-1)
OFI_k = sum e_n        ΔP_k = β OFI_k + ε        β is about c / depth^λ, λ near 1
```

Evidence: 50 US stocks, April 2010, 10 s bars: average R² 65 % for OFI, 32 % for trade imbalance.
This is a **same-interval** regression. It measures impact, not forecasting.

Our one-day check, BTCUSDT perpetual, 2026-12-01, Tardis top-of-book quotes [X]:

| Bar | R² same bar, OFI | R² same bar, trades | R² next bar, OFI | R² next bar, imbalance | Gross bp, top decile |
|---|---|---|---|---|---|
| 1 s | 0.567 | 0.231 | 0.019 | 0.064 | 0.44 |
| 10 s | 0.630 | 0.318 | 0.001 | 0.020 | 0.59 |
| 60 s | 0.519 | 0.448 | 0.008 | 0.006 | 0.41 |

Last column: mean signed next-bar mid return on the 10 % strongest forecasts of a linear model, last 30 % of the day.
A round trip of taker orders at the best tier quoted by Albers et al. (1.5 bp) costs 3 bp. One day proves nothing about
stability; the order of magnitude is the point. At the Binance base tier (5 bp taker, see the methodology file) the
round trip costs 10 bp, not 3 [V].

Trap: snapshots at a fixed step lose the updates in between, so `e_n` from 100 ms snapshots is not the paper's OFI.
Name it differently.

**Micro-price** (Stoikov; slides [P], published paper seen as abstract [A]). State `x = (I, spread)`, discretised:

```
Q_ij  = P(mid unchanged, next state j | i)       R1_ik = P(mid moves by k | i)
R2_ij = P(mid moves, next state j | i)           g1 = (I - Q)^-1 R1 k
B = (I - Q)^-1 R2                                g_(i+1) = B g_i       micro = mid + sum g_i
```

- Symmetrise the data: `g1(I, s) = -g1(1-I, s)` and `B(x, y) = B(x', y')` with mirrored states. The slide prints
  `1 - g1`, which cannot be right for a price adjustment. Symmetry gives `W g1 = 0`, needed for convergence.
- Sum the series numerically. The slide's spectral formula uses `exp(λ_i)`, which we could not justify.
- Do not confuse it with the weighted mid `I Pa + (1-I) Pb`. The slides show that one falling after an ask cancels.
- On BTCUSDT perpetual the spread is one tick in 99.6 % of updates and a tick is 0.017 bp [X]. The spread state is
  empty there; the method suits large-tick pairs.

**Kyle lambda, Roll, Amihud, VPIN as features** (Easley-O'Hara-Yang-Zhang, 5 coins, window `W` of 50 or 100 bars [P]):
- Kyle: `(p_t - p_(t-W)) / sum(b_i V_i)`, `b_i = sign(p_i - p_(i-1))`. The denominator can be near zero. We prefer the
  slope of `ΔP` on signed volume, with true signs [D].
- Roll: `2 sqrt(|cov(Δp_t, Δp_(t-1))|)`. Amihud: mean of `|r_i| / (p_i V_i)`.
- Result: out-of-sample accuracy 0.52 to 0.58 for the *sign of changes in volatility, kurtosis, autocorrelation*,
  0.50 for skewness. It does not forecast the price direction, and there is no trading test.

### 2.5 VPIN: use only as a diagnostic

Definition (Easley-López de Prado-O'Hara, working paper [P]): volume buckets of size `V` = average daily volume / 50,
`VPIN = sum_{τ=1..n} |VS_τ - VB_τ| / (n V)`, `n = 50`. Bulk classification on time bars:
`VB = sum V_i Z((P_i - P_(i-1)) / σ_ΔP)`, `Z` = normal CDF, `VS = V - VB`.

Critique (Andersen-Bondarenko, two CREATES papers [P]; the 2014 journal article only as abstract [A]):
- Bulk classification is less accurate than a tick rule per trade.
- With accurate signs, VPIN behaves in the opposite way to bulk VPIN.
- Its forecast power for volatility comes from classification errors tied to volume and volatility. With controls for
  both, no incremental power remains. The original authors dispute this.

Our one-day check on true aggressor signs [X]: the correlation between true and bulk bucket imbalance falls from 0.84
(1 s bars) to 0.55 (60 s bars), at 50 buckets. Bulk imbalance on 60 s bars correlates 0.28 with bucket volatility,
true imbalance 0.09. That agrees with the critique, on one day.

Rules: use `is_buyer_maker` or `side`; report VPIN next to realised volatility and volume; any claim must beat a model
with those two. Traps: full-sample `σ_ΔP`, full-sample average volume and the full-sample CDF of VPIN are look-ahead.

### 2.6 Hawkes intensities [P]

`λ_i(t) = μ_i + sum_j ∫ φ_ij(t-s) dN_j(s)`, `φ(t) = α β exp(-β t)`. Stable if the spectral radius of the matrix of
kernel integrals is below 1 (one dimension: `α < 1`, the share of events caused by other events).
Log-likelihood (Bacry et al. eq. 70), written for one dimension [D]:

```
R_1 = 0,  R_i = exp(-β (t_i - t_(i-1))) (1 + R_(i-1))
ln L = sum ln(μ + α β R_i) - μ T - α sum (1 - exp(-β (T - t_i)))
```

Cost is linear in events with exponential kernels, quadratic otherwise. Test by simulation (thinning) and by residuals:
the compensator increments must be Exp(1).
Traps: ties at the same millisecond (group them first), and a daily activity cycle that inflates `α`.
Value here: a realistic arrival process for the simulator. One crypto paper claims forecast gains on USDT/USD, tested
by Monte Carlo [A]. Not enough to sell it as a signal.

### 2.7 Queue position and fills

HftBacktest models, read in its source code [P]. An order joins behind the displayed quantity `front`. A trade at the
price reduces `front`. For a drop `chg` in quantity not explained by trades, with `back = prev_qty - front`:

```
risk-averse : front = min(front, new_qty)                                  (cancels are all behind us)
probability : front = min(front - (1-p) chg + min(back - p chg, 0), new_qty)
p = f(back)/(f(back)+f(front))  or  f(back)/f(back+front)  or  1 - f(front/(front+back))
f(x) = x^n  or  ln(1+x)
```

The order fills when `round(-front / lot) > 0`, so at least half a lot past zero, not at `front < 0` [V], or when the
price trades through. The replay has no market impact.
Its docs ask users to calibrate the queue model against live fills. We cannot, so the honest output is a **range**:
risk-averse as the low case, a probability model as the high case.

Live evidence, Albers et al. 2025 [P]: Binance BTC perpetual, one week in February 2024, 232,897 minimum-size
orders at the touch, 127,051 filled.
- Fill probability from about 30 % (large own queue, small opposite) to above 90 % (small own, large opposite).
- A linear fit on own queue, opposite queue and imbalance explains the binned surface with R² 0.946. The fit is on
  20 x 20 cell averages, not on single orders [V], so it says nothing about order-level accuracy.
- Markout one second after the fill, limit price to mid, **before** the maker rebate, in bp:

| Own queue / opposite | Position 0-10 % | 10-40 % | 40-75 % | 75-100 % |
|---|---|---|---|---|
| large / small | -0.058 | -0.586 | -0.743 | -0.775 |
| large / large | -0.296 | -0.882 | -0.967 | -1.157 |
| small / small | -0.562 | -0.711 | -0.622 | -0.677 |
| small / large | -0.539 | -0.645 | -0.686 | -0.763 |

With the best-tier rebate of 0.5 bp, only front-of-queue fills in a large own queue stay positive [D]. An account
without a rebate loses in every cell. The better the fill odds, the worse the return after the fill.
Their profitable variant is "slightly profitable" with minimum size and low fees, and "likely not scalable".
Their naive two-sided quoting lost 0.44 bp per round trip *after* two rebates, almost 60 % in 3.3 days [V].

An earlier live test by the same group (Bybit inverse BTC, 8 to 13 July 2021, 1.5M USD filled) earned +0.53 bp per
round trip: -4.47 bp of price plus 5 bp of rebates (2.5 bp a leg) [V, section 6.3 read]. The result is the rebate: at a
maker *fee* (2 bp on Bybit today, third-party table) it is a loss. The benchmark ran on other days, so the 1 bp gap is
not a paired test. In the same paper taker strategies lose on average across markets even at the lowest fees (mean of
-4,114 bp or worse over two test days), with exceptions: the baseline model was positive on the FTX and Binance USDT
perpetuals [V].

Other fill models: queueing theory on FX spot (Lokin-Yu [A]), survival analysis with transformers (Arroyo et al. [A]).
Albers et al. warn that models trained on other people's orders inherit those traders' choices (signal bias).

### 2.8 LVR and AMM arbitrage

**Frictionless** (Milionis et al. 2022 [P]): LP result = delta exposure + fees - LVR. For any CFMM the rate is
`σ² P² |x*'(P)| / 2`.
- Constant product: `LVR = σ²/8 * V` per unit of time. σ = 5 % a day gives 3.125 bp a day.
- Range `[Pa, Pb]` with liquidity `L`: `LVR = L σ² sqrt(P) / 4` in range, 0 outside, with
  `V = L (2 sqrt(P) - P/sqrt(Pb) - sqrt(Pa))`.
  So `LVR/V = σ² / (4 (2 - sqrt(P/Pb) - sqrt(Pa/P)))` [D]. For `Pb = P(1+w)`, `Pa = P/(1+w)` this is
  `1/(1 - 1/sqrt(1+w))` times the constant product rate: 201x at 1 %, 41x at 5 %, 21x at 10 %, 5.4x at 50 %.

**Fees and Poisson blocks** (Milionis et al., arXiv v3 of 2026-12-06 [P]). `γ = -ln(1 - fee)`, fee paid in the input
asset, mean block time `Δt = 1/λ`:

```
P_trade = 1 / (1 + sqrt(2λ) γ / σ)
ARB/V   = σ²/8 * P_trade * exp(γ/2) / (1 - σ²/(8λ))                      needs σ²/8 < λ
FEE/V   = σ²/8 * (exp(γ/2) - exp(-γ/2))/γ / ((1 + σ/(sqrt(2λ) γ)) (1 + σ/(2 sqrt(2λ))))    arbitrage fees only
ARB + FEE = LVR                       (their theorem 9, path by path, reserves actually held)
```

Fast blocks: `ARB/V ≈ σ³ sqrt(Δt/2) / (8γ)` [D, from their P_trade]: square root of block time, cube of volatility.
The `exp(γ/2)` factor depends on the fee convention, so state "fee in the input asset" in the docstring.
The identity is exact for the reserves actually held, on each path. The two closed forms above add up to `σ²/8` only up
to second order: the ratio is 1 + 6e-8 at 5 bp and 1 + 5e-7 at 30 bp (σ = 5 % a day, 12 s) [V]. Test with 1e-5, not
1e-12.

**Constant blocks** (Nezlobin-Tassy 2025 [P]). Their `γ` is the *full* width of the no-trade band, so it is `2γ` in the
notation above, and `ℓ = V/4`. In our notation, with `σb = σ sqrt(Δt)`:

```
ARB/V = σ²/8 / (1 + sqrt(2π) γ / (|ζ(1/2)| σb))        sqrt(2π)/|ζ(1/2)| = 1.7165   (Poisson has sqrt(2) = 1.4142)
P_trade = 1 / (sqrt(2) γ/σb + |ζ(1/2)|/sqrt(π))
```

Constant blocks therefore lose less than Poisson, by at most 17.6 % (the paper prints 17.4 %).
Mixing the two `γ` conventions gives an error of a factor near two. Their corollaries 3.1 and 4.2 also differ by a
factor `sqrt(2)` as printed; the formula above is corollary 3.1 (and table 1), and two independent simulations support
it [V].

Our Monte Carlo (σ = 5 % a day, 12 s blocks, 4000 paths by 4000 blocks), bp of pool value a day [X]:

| γ | Blocks | ARB formula | ARB simulated | FEE formula | FEE simulated | P_trade formula / simulated |
|---|---|---|---|---|---|---|
| 5 bp | Poisson | 1.4208 | 1.4199 | 1.7042 | 1.7035 | 0.4545 / 0.4543 |
| 30 bp | Poisson | 0.3817 | 0.3812 | 2.7433 | 2.7422 | 0.1220 / 0.1221 |
| 5 bp | constant | 1.2722 | 1.2707 | none | 1.8523 | 0.4941 / 0.4947 |
| 30 bp | constant | 0.3209 | 0.3198 | none | 2.7937 | 0.1246 / 0.1244 |

**Fee tier break-even** [D, from the identities above]. Let `u` = daily volume / pool value.
- Using all volume: LP breaks even when `f * u_total >= σ²/8`. At σ = 5 % a day: `u_total >= 0.625` for 5 bp,
  `0.104` for 30 bp.
- Using only non-arbitrage volume: `f * u_noise >= ARB/V`. Poisson 12 s blocks: `0.284` for 5 bp, `0.0127` for 30 bp.
- The two are the same condition, if noise trades do not move the pool price much. Never compare *total* fees with
  ARB: arbitrage fees would count twice.
- In range, fees and LVR scale with the same `L`, so the ratio fee/LVR does not depend on the range width. Width only
  scales the size, plus the time out of range. This assumes that the pool is large next to the position.
- The formula cannot say which tier is best: that depends on how much noise volume leaves when the fee rises. Do not
  ship an "optimal fee" function without a demand curve given by the user.

Evidence (Fritsch-Canidio, Uniswap, January 2022 to December 2023 [P]): in most large v3 ETH and BTC pools fees were
below simulated arbitrage losses (WETH-USDC 5 bp: about 80 %). Small-token v3 pools and v2 pools did better. Block
times of 100 ms instead of 12 s cut losses by 20 to 70 %. The study ignores gas and uses a passive full-range position.
**These ratios flatter the LP [V].** The paper defines the loss as "the profits that the arbitrageurs make on these
trades", simulates trades up to the marginal price "taking fees into account", and finds it inversely proportional to
the pool fee. So its loss is `ARB` (after the fee), while its fees are all fees, arbitrage fees included: the double
count that the break-even rule above forbids. Do not reuse the 80 % figure as an LP break-even ratio.

**CEX-DEX arbitrage as a business.**
- 233.8 million USD extracted by 19 searchers, August 2023 to March 2025, in 7.2 million trades; three searchers took
  three quarters (Wu et al. [P in part]).
- Neutral searchers keep median margins of about 30-70 %, most searchers tied to one block builder 20-40 %.
  The study counts a trade as arbitrage only if it was private.
- Eleven searchers made over 80 % of 132 billion USD of non-atomic arbitrage volume from the merge to October 2023
  (Heimbach et al. [A]).
- So the "very high entry barrier" is consistent with the concentration, but no source measures the barrier.

LVR traps: annual versus daily `σ`; close-to-close volatility on a pool price (use the external price); `σ` estimated
over the window that is being evaluated is fine for attribution and is look-ahead for a decision.

### 2.9 Machine learning on the book

| Study | Data | What it shows | What it does not show |
|---|---|---|---|
| DeepLOB [P in part] | LSE, one year | stable accuracy, transfers across stocks | profit: mid to mid, no costs |
| LOBCAST [P] | FI-2010, Nasdaq | 15 models drop; F1 48-61 % on new data | profit "far from guaranteed" |
| LOBFrame [P in part] | Nasdaq | good scores do not mean tradable signals | large-tick stocks look best |
| Wang 2025 [P] | Bybit, 2.8 h | boosting and logistic match deep nets | any result net of fees |
| Bieganowski-Ślepaczuk 2026 [P] | Binance, 5 perps | same features matter across coins | latency; see below |

- **LOBCAST**: the best model on FI-2010 (BINCTABL) loses about 19.6 points of F1 on the 2021-2022 data.
- **Wang 2025** contains a look-ahead. Its Savitzky-Golay filter uses a centred window, `j = -10..10`, so each
  feature sees one second into the future at 100 ms steps. Accuracy rises from 0.59-0.65 (raw) to 0.63-0.73 (filtered)
  at 500 ms. We count only the raw rows, where XGBoost (0.654) and logistic regression (0.652) beat DeepLOB (0.633).
  The sample is the first 100,000 snapshots (100 ms) of 2025-01-30, about 2.8 hours, tested on the last 20,000 rows at
  most (the paper gives a minimum of 5,442) [V]. A gap of 2 points on half an hour of one market ranks nothing.
- **Bieganowski-Ślepaczuk**: taker t-tests against buy and hold are significant for 3 of 5 coins and for no maker
  strategy; BTC taker has t = -0.67. The text says that both strategies profit on most assets, yet the maker table is
  negative for ENJ and ETC. Latency is not modelled, the fee treatment of the tables is unclear, and the authors
  attribute the ROSE result largely to one crash day (2025-10-10).
- The hftbacktest imbalance tutorial prints Sharpe ratios of 3 to 14. It assumes the top 0.5 bp rebate and has no live
  check. The return per trade in 2025 is 0.86 bp *including* that rebate [P]. Not evidence for a normal account.

**RL for execution.** Double DQN beats TWAP on 7 of 9 stocks (Ning et al. [P, conclusions]). DQN beats simple
schedules inside the ABIDES simulator (Hafsi-Vittori [P in part]), so it learned the simulator. We found no crypto study
with live or cost-complete results. An Almgren-Chriss schedule is the fair baseline, not TWAP.

**Label traps**: overlapping horizons need purging and an embargo; smoothed labels leak; class thresholds and scalers
must come from the training window; random splits are invalid; accuracy at 100 ms is mostly "no change".
Report the **hurdle**: mean absolute forecast on the traded subset against round-trip cost.

### 2.10 Cross-venue hedge

- Guéant 2017 gives multi-asset quotes with correlated inventory [P in part], the right base for "quote A, hedge B".
- Zeng-Liu 2026 derives when a hedge pays: low hedge correlation or high fees favour tight inventory limits and no
  hedge [A]. It is theory, and its headline yields of 50-200 % are model outputs, not results.
- Le 2026 adds funding as a state for perpetuals: better than AS in 100-seed simulations on Hyperliquid data for ETH
  and BTC. The author says that queue, latency and adverse selection are missing [P in part].
- Rule for v1 [D]: hedging one unit costs taker fee + half spread + funding difference over the holding time. It
  leaves a share `1-ρ²` of the variance, so test it in the simulator against a tighter inventory limit.

### 2.11 Free data, checked on 2026-12-24

| Source | What | Checked | Limit |
|---|---|---|---|
| Binance archive | USD-M trades, aggTrades | file of 2026-12-10 | none seen; has aggressor flag |
| Binance archive | USD-M `bookDepth` | opened 2026-12-10 | **not a book**: see below |
| Binance archive | USD-M `bookTicker` | listed | starts 2023-05-16, **ends 2024-03-30** |
| Binance archive | spot | listed | trades and klines only, no book |
| Bybit archive | linear and spot `ob200` | opened 2026-12-10 | 100 ms, 319 MB a day; older days are `ob500` [V] |
| Bybit archive | trades | 2026-12-23 listed | contents not opened |
| Tardis | L2, 25 levels, quotes, trades | 2026-12-01 | no key on first day of month only (401 on day 2) |
| REST depth | Binance spot, USD-M, Bybit | HTTP 200 | a snapshot now, no history |
| Hyperliquid S3 | L2 snapshots | docs snippet [A] | requester pays, gaps possible |

- `bookDepth` columns: `timestamp, percentage, depth, notional`: cumulative depth at ±0.2, 1, 2, 3, 4, 5 % about every
  30 s. Good for liquidity and capacity. Useless for imbalance at the touch, OFI, micro-price or queues.
- Bybit files are JSON lines: one snapshot, then deltas. `ts` and `cts` differ (102 ms in the first row), so use one
  of them consistently. The 500-level futures file returned 404 for that date; 200 levels exist.
  The depth changed: `ob500` exists on 2023-01-18, 2023-06-10, 2025-06-10 and 2025-08-15, `ob200` on 2025-09-15 and all
  later dates tried [V]. The provider must try both names and store the depth with the data.
- **Tardis licence [V]:** its FAQ allows internal, research and personal use, forbids redistribution, and applies the
  same terms to free data. Derived charts and candles of 10 minutes or longer may be shared. Never commit samples.
- Tardis files carry `timestamp` (exchange) and `local_timestamp` (arrival). Signals must use arrival time.
- Order-level (L3) data: Bitfinex, Coinbase, Bitstamp, Kraken and KuCoin, according to Albers et al. Not checked.

## 3. Claims

| Row | Claim | Verdict | Basis |
|---|---|---|---|
| A1 | AS with inventory control is a sound base | confirmed | 2.1, 2.2; as a model, not as a profit source |
| A1 | Order-book imbalance helps quoting | partly | 2.4, 2.7; it predicts, but queue position eats the gain |
| A1 | Flow toxicity (VPIN) helps | partly | 2.5; disputed, no power beyond volume and volatility |
| A1 | Cross-venue hedge | partly | 2.10; theory and simulation only |
| A2 | LVR measures the LP loss to arbitrage | confirmed | 2.8; reproduced by simulation |
| A2 | Private order flow, very high entry barrier | partly | 2.8; concentration measured, barrier inferred |
| A5 | Light GBDTs are a good choice | partly | 2.9; match deep nets in one study of 2.8 hours of data [V] |
| A5 | CNN-LSTM / Transformers on L2/L3 | partly | 2.9; accuracy yes, poor transfer, no net profit shown |
| A5 | Fill probability models | confirmed | 2.7; easy to predict, but tied to worse returns |
| A5 | RL reduces slippage | unverifiable | 2.9; stocks and simulators only |

## 4. Recommendation

### Build in v1

| Item | Method | Data | Free? |
|---|---|---|---|
| Quoting models | AS, GLFT eigenvector (default) and closed form, drift and impact terms | none | yes |
| Intensity calibration | one depth per market order, fit range and error returned | trades + top of book | yes |
| Book features | imbalance, OFI on events, micro-price, Kyle slope, Roll, Amihud | quotes or L2 | yes |
| LVR and break-even | CPMM and range, Poisson and constant blocks, fee split, u-threshold | prices, pool state | yes |
| Markout and hurdle report | mid move after fills at 1, 5, 30 s against fee tier | trades + mid | yes |
| Simulator | Poisson fills with planted alpha and impact; optional Hawkes arrivals | none | yes |
| Queue replay | risk-averse and probability models, latency argument, result as a range | Bybit L2, Tardis | yes |
| Baseline ML | logistic or ridge, LightGBM as extra, purged walk-forward, net of fees | same | yes |

Also: VPIN with true signs, in the diagnostics group and not among the signals.

What is honest to say in the docs: "simulation and analysis; fills are modelled, not observed; not a live quoting
system". Every maker backtest prints the fee tier, latency, queue model and the low-high range.

**Without any book data** the package can still do: 2.1, 2.2, 2.6, 2.8, the simulator, and `A, k` against a proxy
reference (last trade before the order), flagged as biased. **With the free books**: everything in the table.

### Later
- Queue-reactive simulator (Huang-Lehalle-Rosenbaum [A]): needs state-dependent rates from L2 data.
- Funding as a state variable; multi-asset GLFT for quote and hedge.
- A websocket recorder for spot books, since Binance publishes no spot book archive.
- Survival models of fill time. An adapter to hftbacktest as an optional extra.
- Pool-level LVR from on-chain swaps, once an on-chain provider exists.

### Leave out
- Live market making and CEX-DEX arbitrage: a Python REST or websocket client joins the back of the queue, the cells
  with the worst markouts in 2.7, and arbitrage needs private inclusion.
- DeepLOB, transformers and generative books: GPU-heavy, poor transfer, no net evidence. A notebook can cite them.
- RL execution: the result depends on the simulator. Use Almgren-Chriss.
- Bulk volume classification as a default, and any "crash alarm" from VPIN.
- An "optimal fee tier" function.

## 5. Tests with a planted answer

| Test | Expected |
|---|---|
| AS mean spread, table in 2.1 | 1.492 and 1.349 with dt = 0.005; 1.4908 and 1.3489 in continuous time |
| AS simulation | profit within 1, std of final q within 0.3 of the paper; inventory std below symmetric |
| GLFT `ξ -> 0` | equals the `ξ = 0` branch: σ=0.4, A=0.9, k=0.3, γ=0.01, q=3 gives 3.64744, 3.10897 |
| GLFT eigenvector | table in 2.2; `δb(q) = δa(-q)`; adding drift leaves the closed-form spread unchanged |
| GLFT drift | first set, q=0, μ=0.002: exact δb 3.2108, δa 3.4381; closed form 3.2111, 3.4373 |
| A, k recovery | A=8, k=0.3 within 2 % on 10 h of synthetic orders; max-per-bin must fail this |
| Micro-price | see the note below [V]: `g1 = I - 1/2` to 1e-10; `B g1 = 0` |
| Micro-price | mid independent of imbalance: adjustment is 0 |
| OFI | hand-made five-row book; pure size change at the bid gives `Δqb`; swap of sides flips the sign |
| Look-ahead | shuffle or change data after `t`: every feature at `t` must stay identical |
| LVR | 3.125 bp a day; range formula tends to the CPMM rate for a wide range; `ARB + FEE = LVR` within 1e-5 [V] |
| LVR simulation | table in 2.8 within 1 %; constant blocks below Poisson |
| Hawkes | simulate, refit, residuals Exp(1); `α = 0` gives the Poisson likelihood |
| Queue | risk-averse fills are a subset of probability-model fills on the same tape |
| Adverse selection | planted jump per fill: markout equals minus the jump; the impact-aware quote wins |
| ML harness | pure noise gives no edge; a centred filter must be caught by the look-ahead test |

**Micro-price world [V].** `I` walks ±h on {0, h, ..., 1}. At an edge, with probability 0.5 the mid jumps by ±1,
otherwise `I` bounces; **after a bounce and after a jump `I` restarts at 1/2**. Then `g1 = I - 1/2` (error 2e-16 in our
check). If the bounce goes to the neighbour state instead, `g1` is 5/3 of that for h = 0.1 and tends to `2I - 1`. The
slide says only "bounces back", so the restart rule has to be written in the test.

## 6. Sources

Opened and used:
- Avellaneda-Stoikov 2008, <https://math.nyu.edu/~avellane/HighFrequencyTrading.pdf>: 2.1 formulas, tables 1 and 2.
- Guéant-Lehalle-Fernandez-Tapia, <https://arxiv.org/abs/1105.3115>: eigenvector, closed form, drift, impact.
- Guéant 2017, <https://arxiv.org/abs/1605.01862>: eq. 4.6-4.9, order size, models A and B.
- Cont-Kukanov-Stoikov, <https://arxiv.org/abs/1011.6402>: OFI definition and R².
- Stoikov slides, <https://www.ma.imperial.ac.uk/~ajacquie/Gatheral60/Slides/Gatheral60%20-%20Stoikov.pdf>.
- Cartea-Jaimungal slides, <https://www.math.ualberta.ca/~cfrei/PIMS/OrderImbalance.pdf>: imbalance definition.
- VPIN working paper, <https://www.stern.nyu.edu/sites/default/files/assets/documents/con_035928.pdf>.
- Andersen-Bondarenko, <https://repec.econ.au.dk/repec/creates/rp/13/rp13_42.pdf> and
  <https://repec.econ.au.dk/repec/creates/rp/13/rp13_43.pdf>: critique (opening sections and abstracts).
- Easley et al. 2024, <https://stoye.economics.cornell.edu/docs/Easley_ssrn-4814346.pdf>: features and accuracy.
- Bacry et al., <https://arxiv.org/abs/1502.04592>: Hawkes kernels, stability, likelihood.
- Albers et al. 2025, <https://arxiv.org/abs/2502.18625>: live fills and markouts.
- Albers et al. 2021, <https://arxiv.org/abs/2108.09750>: fees and lead-lag, results sections in part.
- Milionis et al., <https://arxiv.org/abs/2208.06046> and <https://arxiv.org/abs/2305.14604> (v3): LVR, fees, blocks.
- Nezlobin-Tassy, <https://arxiv.org/abs/2505.05113>: constant blocks.
- Fritsch-Canidio, <https://arxiv.org/abs/2404.05803>: fees against losses on Uniswap.
- Wu et al., <https://arxiv.org/abs/2507.13023>: searchers and builders, in part.
- LOBCAST <https://arxiv.org/abs/2308.01915>, LOBFrame <https://arxiv.org/abs/2403.09267>,
  DeepLOB <https://arxiv.org/abs/1808.03668>: ML evidence.
- Wang 2025, <https://arxiv.org/abs/2506.05764>; Bieganowski-Ślepaczuk, <https://arxiv.org/abs/2602.00776>: crypto ML.
- Ning et al. <https://arxiv.org/abs/1812.06600>, Hafsi-Vittori <https://arxiv.org/abs/2411.06389>: RL, in part.
- Le 2026, <https://arxiv.org/abs/2605.06405>: funding-aware quoting, in part.
- HftBacktest docs, <https://hftbacktest.readthedocs.io/en/latest/order_fill.html>, its GLFT and imbalance tutorials
  (read through a summarising fetch), and `queue.rs` in <https://github.com/nkaz001/hftbacktest>: queue formulas.
- Data probes: <https://data.binance.vision>, <https://public.bybit.com>, `quote-saver.bycsi.com`,
  <https://docs.tardis.dev/downloadable-csv-files/data-types.md>, <https://datasets.tardis.dev>.

Abstract, first page or search snippet only:
- Lokin-Yu <https://arxiv.org/abs/2403.02572>, Arroyo et al. <https://arxiv.org/abs/2306.05479>,
  Huang et al. <https://arxiv.org/abs/1312.0563>, LOB-Bench <https://arxiv.org/abs/2502.09172>,
  Heimbach et al. <https://arxiv.org/abs/2401.01622>, Hawkes on USDT <https://arxiv.org/abs/2312.16190>,
  Zeng-Liu <https://arxiv.org/abs/2607.11888>.
- Cartea-Donnelly-Jaimungal 2018, Cartea-Wang 2020, Stoikov 2018 (journal), Andersen-Bondarenko 2014 (journal),
  Hyperliquid historical data page.

## 7. Open points

- Fee tiers: the Binance fee page returned no table, so 1.5 / -0.5 bp is the best tier as quoted by Albers et al. for
  2024. Fees must be configuration, with a source and a date.
- Licence terms of the Bybit and Binance archives (redistribution, commercial use): not found. Tardis: settled, no
  redistribution (2.11) [V]. Ship synthetic fixtures only.
- Bybit archive: older files do have 500 levels; the change falls between 2025-08-15 and 2025-09-15 [V]. The first date
  was not searched. The host is not documented on a page we opened, so it may change without notice.
- hftbacktest 2.4.4 needs Python >= 3.11 and pins numpy < 2.3 and numba 0.61 (PyPI). Our floor is Python 3.10, so it
  can only be an optional extra or a separate environment.
- Speed: one BTCUSDT day is 5.9 million trades and 2.4 million quotes. The queue replay is a loop per event: decide
  between numba as an extra and a coarser NumPy version. Not measured.
- The market data results marked [X] use one day. A stability study over the free first-of-month days is cheap.
- Fritsch-Canidio: answered, the loss is after the fee paid by the arbitrageur, so the ratios flatter the LP (2.8) [V].
- Whether maker fills can ever be validated: only with a live account. Until then, the queue range stays wide.

## 8. Verification (2026-12-24)

Second reader, adversarial. Tools: papers downloaded again and read as text, own scripts (not kept in the repo), public
requests without a key.

**Changed**

| Where | Before | Now |
|---|---|---|
| 2.8 | whether Fritsch-Canidio losses are net of the fee was open | they are net, so fee/loss ratios flatter the LP |
| 2.8, 5 | `ARB + FEE = LVR` with no tolerance | closed forms agree with `σ²/8` to 5e-7, not to machine precision |
| 5 | micro-price test without a restart rule | expected value holds only with a restart at 1/2 |
| 2.7 | earlier live test "positive over five days" | +0.53 bp per round trip, of which 5 bp are 2021 rebates |
| 2.7 | order fills when `front < 0` | fills after rounding to lots (`queue.rs`) |
| 2.7 | "no deep net needed" | removed: the R² is on cell averages |
| 2.9 | Wang 2025 "one day" | first 100,000 snapshots, about 2.8 hours |
| 2.4 | hurdle 3 bp | 3 bp at the best tier, 10 bp at the base tier |
| 2.11, 7 | Bybit depth and Tardis licence open | `ob500` before, `ob200` after about 2025-09; no redistribution |

**Confirmed, and how**

- AS spreads, and the simulation: profit 64.9 and 68.4, std 6.5 and 8.9, std of q 2.9 and 5.2 (20,000 paths). Symmetric
  with a constant spread: std 13.5 and 13.7 (200,000 paths), so the excess over the paper is not our
  sampling noise.
- GLFT: both blocks of the exact and approximate table, the drift values and the `ξ = 0` values, all digits. Impact
  term: proposition 5 of the paper.
- LVR: Poisson and constant tables recomputed; constant blocks simulated again (1.2718 and 0.3213 bp, P_trade 0.4947 and
  0.1246). Range multiples, break-even turnovers, 17.6 %. The `sqrt(2)` mismatch between corollaries 3.1 and 4.2 is
  there.
- Albers 2025: order counts, fill range, R², all 16 markouts, fee tier, quotes. Table 1 of the paper has its row labels
  misplaced; the assignment here agrees with the text.
- Cont et al. 65 % and 32 %; LOBCAST 19.6 points and the profit quote; Wang's centred
  filter and raw accuracies; Bieganowski t-tests; Wu et al. totals and margins;
  Milionis v3 date and corollary 2; the queue formulas in `queue.rs`; arXiv numbers and titles of the abstract-only
  list.
- Probes: `bookTicker` ends 2024-03-30, `bookDepth` and Bybit files exist, Tardis 200 on day 1 and 401 on day 2.

**Not checked again:** every one-day [X] result on market data (calibration of k, OFI and imbalance R², VPIN
correlations); the hftbacktest tutorial numbers; Andersen-Bondarenko, Easley et al. and Bacry et al.; the two errors
claimed in the Stoikov slides; DeepLOB, LOBFrame and the RL papers beyond their abstracts.

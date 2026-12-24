# D5. DeFi and token events

Research note, 2026-12-24. Evidence tags: **[read]** = I read the source text; **[page]** = read through a page
summariser; **[snippet]** = search result only, not opened; **[probe]** = my own request or simulation today. Probes
are small, not studies.

## 1. Verdict
1. Build one thing very well: an **event-study engine** (announcement clock, matched benchmarks, clustering-robust
   tests, placebo dates). It serves listings, delistings, unlocks, macro dates and any later event set.
2. Add two small pure modules: **AMM position P&L** (v2 / v3) and **lending and leverage loop**; fixed yield later.
   Formulas are closed form, tests have known answers, and the data can be read free from a chain archive node.
3. Add a **read-only Hyperliquid account / vault reader**. I found no Hyperliquid-specific evidence that copying
   wallets pays (one preregistered study of the venue shows that watching a trader does not warn of his blow-up);
   evidence from neighbouring markets is weak to negative. Treat it as a research object, not a signal.
4. Best v1 studies: **Binance delistings / listings net of delay**, **stETH loop carry**, **vault skill vs luck**.
5. **Unlocks**: the popular "90% are negative" is probably confounded by the drift of young tokens. A vendor's own
   matched test finds no significant effect for established tokens, but still -16.0% for newly listed ones, so the
   question is open for young tokens. No free, documented schedule source passed: study later, on a curated list.
6. **Leave out**: halving as a signal (n = 4), airdrop farming, copy-trading execution, liquidation hunting.

## 2. Findings

### 2.1 AMM liquidity provision
`P` = token1 per token0, position liquidity `L`, range `[a, b]`, `s = sqrt(clip(P, a, b))`.

| Quantity | Formula |
|---|---|
| Amounts | `x = L (1/s - 1/sqrt(b))`, `y = L (s - sqrt(a))` |
| Value | `V(P) = x P + y`. Below `a` all token0, above `b` all token1 (value capped) |
| Impermanent loss | `IL = V(P) / (x0 P + y0) - 1`, against holding the **entry amounts** |
| Full range (v2) | `IL = 2 sqrt(k) / (1 + k) - 1`, `k = P / P0` |
| Concentration | `c = 1 / (1 - (sqrt(P0/b) + sqrt(a/P0)) / 2)` = L per unit of value, relative to full range |
| Fees, exact | `fees = l (fr(t1) - fr(t0))` (6.28), `fr = fg - fb(lower) - fa(upper)` (6.19), per token |
| Fee sides | `fa(i) = fg - fo(i)` if `tick >= i` else `fo(i)`; `fb(i) = fo(i)` if `tick >= i` else `fg - fo(i)` |
| P&L vs hold | `V(P1) + fees - gas - (x0 P1 + y0)` |
| P&L vs rebalancing | fees minus LVR. LVR belongs to the A2 note; the interface is `V''`: in range, `-P^2 V''/2 = L sqrt(P)/4` |

The equation numbers are the Uniswap v3 whitepaper [read]. The value identities I derived and checked numerically
[probe].

**IL and LVR are different questions.** IL is path-independent, against holding. LVR is path-dependent, against a
rebalancing portfolio. Report both, never add them. Fees minus LVR measures skill at quoting; P&L vs hold also carries
a delta bet.

Evidence:

| Source | Sample | Result | Status |
|---|---|---|---|
| Loesch et al. 2021 [read in part] | 17 v3 pools, 43% of TVL, to Sep 2021 | fees 199.3m vs IL 260.1m USD; 49.5% of LPs negative; active users not better; IL / fees 1.8x up to a day, 1.1x over a month | IL net of fees only, gas excluded; a press headline ties the study to Bancor, a competitor [snippet] |
| Fritsch, Canidio 2024 [read in part] | large pools, 2022-2023, full-range position | WETH-USDC 5 bp fees about 80% of arbitrage loss; WETH-USDT 5 bp about break-even; v2 pools fees up to 3x losses | simulated arbitrage, no gas |

Conclusion: passive LP in the deepest v3 pools was not paid for its risk in these samples. Neither covers 2024-2026.

Failure modes and traps:
- **Token order.** In the USDC/WETH 5 bp pool token0 is USDC, so the raw price is inverted; decimals differ (6 and
  18).
- **Uninitialised ticks** have `fo = 0` and give wrong `fr`. A hypothetical range needs swap logs, or the
  approximation `L * sum(dfg * in_range)` on sampled blocks, which is wrong in intervals that cross a bound. State the
  sampling error.
- `fg` is a uint256 that **wraps**: subtract modulo 2^256.
- A hypothetical position must be small against pool liquidity, otherwise it dilutes its own fees.
- "Pool APY" times capital is not LP return: it ignores IL, and range width changes the fee share.
- Uncollected v3 fees do not compound. Reward tokens must be priced at claim, not at the end.

### 2.2 Lending and leverage loops
Aave v3 borrow rate [page], utilisation `U`, kink `U*`: `R = R0 + S1 U/U*` if `U <= U*`, else `R = R0 + S1 + S2 (U -
U*)/(1 - U*)`. Supply rate `Rs = R Us (1 - RF)`, now **confirmed in the contract source** [read]
(`DefaultReserveInterestRateStrategyV2`). `Us = debt / (liquidity + debt + unbacked)` can be lower than the `U` used in
the borrow formula. The reserve factor RF read from the pool today is 10% for USDC and 15% for WETH.

Loop with loan-to-value `l`, `n` borrow rounds, collateral yield `r`, borrow rate `b`:
- leverage `m = (1 - l^(n+1)) / (1 - l)`, limit `1/(1-l)` (Xiong et al. eq. for the direct case, price 1 [read])
- net return on equity `m r - (m-1) b`; break-even `b/r = m/(m-1)`
- health factor `HF = LT m / (m-1)`; liquidation when the oracle collateral price falls by `1 - (m-1)/(m LT)`
- mark-to-market exit also pays `m` times the change of the secondary-market discount

Real parameters, Aave v3 e-mode category 1 (the ETH-correlated one, by its values), raw words from the pool [probe]:

| Block | Date | LTV | LT | Limit `1/(1-l)` | at `m = 10`: HF | fall to liquidation |
|---|---|---|---|---|---|---|
| 16,800,000 | 2023-03-10 | 90% | 93% | 10.0 | 1.033 | **3.2%** |
| 26,640,000 | 2026-12-16 | 93% | 95% | 14.3 | 1.056 | 5.3% |

So 10x was the theoretical ceiling in 2023, not a normal position: S2 must cap leverage by the LTV in force at each
block. Outside e-mode wstETH has LTV 79% and LT 82% today, i.e. at most 4.8x. Check that the collateral belongs to the
category at that block.

**Realised carry, my own measurement [probe].** Growth of the wstETH rate against the Aave v3 WETH debt index, archive
reads at 9 blocks, annualised:

| Period | Staking | WETH borrow | Spread |
|---|---|---|---|
| 2023-03 to 2023-09 | 4.66% | 3.83% | +0.82% |
| 2023-09 to 2024-03 | 3.68% | 2.85% | +0.83% |
| 2024-03 to 2024-09 | 3.21% | 2.57% | +0.64% |
| 2024-09 to 2025-03 | 3.07% | 2.75% | +0.33% |
| 2025-03 to 2025-09 | 2.86% | 2.86% | -0.01% |
| 2025-09 to 2026-03 | 2.61% | 2.33% | +0.28% |
| 2026-03 to 2026-09 | 2.40% | 2.46% | -0.06% |
| 2026-09 to 2026-12 | 2.52% | 2.08% | +0.43% |
| **Full, 3.77 years** | **3.16%** | **2.76%** | **+0.41%** |

At constant 10x the full period gives `10 x 3.161 - 9 x 2.755 = 6.8%` a year in ETH, before gas, exit cost and
rebalancing. The spread was near zero in two half-years. A 0.2% wider discount costs 2% of equity at 10x. This is not
hypothetical: the Curve quote for 1 stETH was 0.99950 on 2026-12-10 and 0.99801 on 2026-12-16 [probe], i.e. about 1.5%
of equity at 10x within a week.

Xiong et al. [read: abstract and framework]: 442 leverage-staking positions over 963 days; 81.7% beat plain staking
APR. In-sample and early period; the table above suggests the premium has since shrunk.

Traps: APY and APR are mixed across sources; use **index ratios**, which are exact. Rates jump past the kink, so an
average hides the days that matter. The lending oracle may use the redemption rate, not the market price: check per
market.

### 2.3 Staking and the liquid-staking discount
Discount `d = p_mkt(stETH in ETH) / redemption - 1`, redemption 1 for stETH and `stEthPerToken` for wstETH. Annualised
yield if bought and redeemed: `(1/(1+d))^(365/q) - 1`, `q` = queue days. Queued stETH earns **no** reward and the
payout is capped at the amount requested; an uncovered loss can lower it (Lido docs [page]). Queue time is a state
variable, not a constant: Lido's calculator quoted 2027-01-15 for a request today, about 22 days [probe].

Same-block Curve quote for selling 1 stETH [probe]:

| 2022-05-02 | 2022-06-18 | 2023-01-27 | 2024-06-01 | 2025-12-13 | 2026-12-10 |
|---|---|---|---|---|---|
| 0.99925 | **0.93633** | 0.99794 | 0.99966 | 0.99980 | 0.99950 |

- Withdrawals from Ethereum changed the regime (Lido queue data starts May 2023 in the draft below). Do not pool 2022
  with later data.
- Lehar, Parlour, Yuan, draft 2026 [read in part]: daily, May 2023 to April 2026. The discount Granger-causes
  redemptions (F = 12.80, p < 0.001); the reverse fails (F = 1.25, p = 0.26). Marked preliminary.
- Hasbrouck, Ma, Saleh and Schwarz-Schilling 2026 [read in part]: staking and lending yields do not co-move as
  equilibrium requires; capital moves slowly.
- **Trap:** the normal discount is only 0.02% to 0.2%, so dividing two USD series stamped minutes apart can drown it.
  My daily series did not even align by date. Use same-block quotes.

### 2.4 Fixed-yield markets (Pendle)
`PT = (1 + i)^(-T/365)` in units of the accounting asset; `i = exp(lnImpliedYield) - 1`; the rate actually traded is
`(PT amount / underlying)^(365/days) - 1` [page]. The page gives the second and third formulas; the PT price is their
inverse, which is our step. PT held to expiry is a zero-coupon bond in that asset, with contract and asset risk. YT
profits if the realised yield exceeds the implied yield.

- I found no paper that tests whether implied yield forecasts realised yield. This is an open and testable question.
  The nearest is arXiv 2610.34930 (hourly dataset, 340 Pendle markets, 24 months) [read in part].
- Data are good: 870 markets on `markets/all`, of which **784 expired**, so no survivorship filter [probe].
- One market returned 1,306 daily rows from 2023-05-29 with `impliedApy`, `underlyingApy`, `tvl` [probe].
- Traps (my judgement, not sourced): points and airdrops are paid to YT but absent from `underlyingApy`, so YT looks
  overpriced; `underlyingApy` is a trailing average; the accounting asset may not be the token; thin pools.

### 2.5 Hyperliquid: public positions and vaults
The documented `POST https://api.hyperliquid.xyz/info` takes any address, with no key. Positions and fills were tested
on protocol-owned addresses only (the HLP vault, one child strategy) and on a dummy address. `vaultDetails` was also
called on one closed user vault.

| Request | Exposes | Limit |
|---|---|---|
| `clearinghouseState` | account value, margin, every perp position: size, entry, leverage, liquidation price, unrealised P&L, funding | snapshot, weight 2 |
| `userFills`, `userFillsByTime` | price, size, side, start position, closed P&L, fee, taker flag, hash | 2,000 per call, **last 10,000 only** |
| `openOrders`, `historicalOrders` | resting orders; last 2,000 orders | weight 20 |
| `portfolio` | account value and P&L history (day, week, month, all time) | coarse: 106 all-time points for HLP |
| `userFunding`, `userNonFundingLedgerUpdates` | funding, deposits, withdrawals, vault flows | paged by time |
| `subAccounts`, `userRole`, `referral`, `delegations` | account links | `userRole` weight 60 |
| `vaultDetails` | leader, followers, commission, lock-up, P&L history, child addresses | works for closed vaults |

The budget is 1,200 weight per minute per IP, with extra weight per 20 items returned [page]. One HLP child held 175
positions and made 178 fills in 10 minutes, so 10,000 fills last about 9 hours: **history of an active address must be
recorded, it cannot be backfilled** by the API. The S3 archives are requester-pays (AWS credentials), uploaded about
monthly, with no completeness guarantee [page].

Undocumented files behind the web site also answered: `stats-data.hyperliquid.xyz/Mainnet/leaderboard` (48,727 rows,
40 MB, with display names) and `/vaults` (9,482 vaults, **6,471 closed**, 14 MB). A closed vault still returned 63
all-time points. The leaderboard copy was deleted after counting rows, because it holds names.

Vault terms [page]: lock-up 4 days for HLP, 1 day for user vaults; the leader takes a profit share (10% in the
example). Liquidation price: `price - side * margin_available / size / (1 - l * side)`, `l = 1 / maintenance leverage`
[page].

**Is a public wallet a signal?**

| Source | Market | Result |
|---|---|---|
| Jia, Sun, Oct 2026 [read in part] | Polymarket, 1,101 wallets | profitable wallets have 2.63x odds of a profitable next week, but AUC falls to 0.577 once zero-P&L rows go. Paper +44.18, live -3.04 USDC; excluding one trade, paper is -11.89 |
| Luo et al. 2026 [read in part] | meme coins | copiers are a target: bots fake track records and front-run followers. Their own filtered system claims 3% per trade in test |
| Kawai et al., CHI 2024 [snippet] | two CEX copy platforms | leaderboards steer followers and give leaders perverse incentives. Paper not reachable |

**Hyperliquid itself** (corrected: an earlier version said that no paper exists). Peng, arXiv 2611.27988 [abstract,
introduction]: preregistered, 37,895 leaderboard addresses, 2,621 loss-driven blow-ups. Behaviour leads the equity
loss in 9% of cases, 69% come with no gradual signal, and the detector is at chance (AUC 0.49). It tests early
warning, **not** whether copying pays; I still found no such test. Consequence: any copy or vault rule needs a plain
equity stop, not a behaviour score. Reasons for caution: multiple testing over about 50,000 accounts; a visible leg
may be one side of a hedge held elsewhere; one person can hold many addresses; a public wallet can be bait;
leaderboard rank is dollar P&L, i.e. size and leverage.

Feasibility only [probe]: among 179 open user vaults (TVL above 10k USD, older than 90 days), P&L before the last
month and last-month P&L have rank correlation 0.21; 54.7% of past winners and 39.8% of past losers were positive.
This is one month, survivors only, in dollars.

**Ethics rules for the SDK.** Addresses are pseudonymous, not anonymous. (1) No feature to label, name or cluster an
address to a person. (2) No committed address lists except protocol-owned ones. (3) Publish aggregates only, with
addresses hashed. (4) No display names stored. (5) No tool that searches for liquidation prices of single accounts to
trade against them; aggregates by price bucket are enough (see D3).

### 2.6 Event studies: method

**Clock.** Every event has `t_public` (first public notice, ms UTC), `t_effective`, `source_url`, `t_recorded`. The
reference price is the last 1-minute close strictly before `t_public`. A tradable return starts at the first bar open
after `t_public + delay`, with delay in {1, 5, 60 min}. Report the untradable jump and the tradable drift separately.

**First notice wins.** On 2026-12-15 Binance announced the margin delisting of PNUT at 11:45 UTC and the spot
delisting at 17:13 [probe]. A study dated on the spot notice puts the reaction in its "pre-trend". Take the earliest
notice across margin, futures and spot.

**Abnormal return.**

| Model | `AR_it` | Use |
|---|---|---|
| Market-adjusted | `r_i - r_m` | tokens with no history |
| Market model | `r_i - a_i - b_i r_m`, fitted on `[-150, -31]` days | default when 120 days exist |
| Two factors | BTC plus an equal-weight altcoin index | default for altcoins |
| **Matched peers** | `r_i - mean(r_peers)`, matched on age, cap, volume, prior 30-day return | **required for unlocks and listings** |

Use an index that excludes the event token. Compute `CAR_i = sum AR_it`, and buy-and-hold `BHAR` for windows over 10
days, as summed arithmetic returns mislead at crypto volatility. Set `a_i = 0` for tokens listed after a run-up: the
fitted alpha is not repeatable.

**Tests** (formulas from EventStudyTools [page]; of the original Kolari-Pynnonen 2010 paper **only the abstract** was
seen), `M` = estimation days, `K` = parameters:
- `SAR_i = AR_i / S_i`, with `S_i^2 = s_i^2 (1 + 1/M + (r_m - mean)^2 / sum (r_m - mean)^2)`
- Patell `z = sum(SAR_i) / sqrt(sum((M-K)/(M-K-2)))`; BMP `t = sqrt(N) mean(SAR) / sd(SAR)`
- **multi-day CAR over `L` days** (the page uses `L S_i^2`, which is too small):
  `S^2(CAR_i) = s_i^2 (L + L^2/M + (sum_L (r_m - mean))^2 / sum_est (r_m - mean)^2)`. With `L` = 30, `M` = 120, summing
  the one-day variances gives a Patell test of size 7.7%; this form gives 5.1% (3,000 simulations [probe]). BMP is not
  affected, because it rescales by the cross-section
- adjusted BMP `t * sqrt((1 - rbar) / (1 + (N-1) rbar))`, `rbar` = mean pairwise correlation of estimation-window
  residuals

Rejection rate under the null at nominal 5%, 40,000 simulations, `M` = 120, token volatility uniform on 3% to 12% a day
[probe]. (An earlier version used 4,000 simulations and was up to 2 points too low.)

| N | residual corr. | event variance | plain t | Patell | BMP | adjusted BMP |
|---|---|---|---|---|---|---|
| 30 | 0.0 | normal | 5.0% | 4.1% | 5.1% | 5.3% |
| 30 | 0.1 | normal | 31.4% | 29.8% | 33.1% | **5.3%** |
| 100 | 0.1 | normal | 54.7% | 54.5% | 56.8% | **5.2%** |
| 100 | 0.3 | normal | 75.1% | 71.9% | 76.4% | **5.1%** |
| 100 | 0.0 | sd x 2 | 4.8% | 32.0% | 4.9% | 5.1% |

**Known answer**, exact for the plain t with equal variances and a close approximation for BMP: `2 T_(N-1)(-t_c / k)`,
with `t_c` the 5% critical value and `k = sqrt((1 + (N-1) rho) / (1 - rho))`. It gives 33.4%, 57.0% and 76.5% for the
three correlated rows: use this as the known answer, not the simulated table.

A residual correlation of only 0.1 makes a naive test wrong one time in two for 100 events that share a date. The
simulation uses normal residuals with equal correlation; real, fat-tailed residuals are the job of study S7.

**Which correction when.**
- Same date (one notice, many tokens): adjusted BMP, or collapse the notice to **one equal-weight portfolio
  observation**.
- Staggered but overlapping windows: the adjustment above, with one common `rbar`, does not apply as it stands.
  Kolari, Pape and Pynnonen (2018, SSRN 3167271) extend it to partial overlap and Pynnonen (2022) gives a rank test
  [both snippet]. Without them use a **calendar-time portfolio** (each day, equal-weight all tokens in an event
  window; regress on factors; HAC errors) or a **calendar-block bootstrap** (resample blocks of dates, block at least
  the window length, keep all events inside).
- Repeated events of one token (linear vesting): cluster by token as well; keep only the first, or non-overlapping,
  events.
- **Placebo**: same tokens, random dates at least a window away from any event, 1,000 draws. Report the real CAR as a
  percentile of the placebo.
- Report median and trimmed mean beside the mean, and adjust for the number of windows and subgroups tried.

**Power first.** With 6% idiosyncratic daily volatility a 30-day CAR has sd 33%. The detectable effect at 80% power is
about `2.8 x 33% / sqrt(N)`: 15% for N = 36 and 7% for N = 164, before any clustering. Most unlock studies cannot see
a 3% effect.

### 2.7 Evidence by event type

| Event | Evidence | Reading |
|---|---|---|
| **Listing** | Li et al., conference draft [read in part]: 2017-2021, Coinbase 112 and Binance 300 events. Day-0 mean 32.8% / 22.7%, median 18.4% / 10.1%. The authors say no reversal to 180 days, but the **Binance cumulative mean falls from 22.7% (day 0) to 16.4% (day 9), then ends at 26.0% (day 29); the median goes 10.1%, 5.2%, 7.3%** | **raw** returns, no benchmark (their footnote 11), daily bars, day 0 includes the jump. Gross, in-sample. So on Binance a dip and a recovery in the mean, while the median stays below day 0 (cumulative averages, not a tested post-notice return): S1 must report several horizons |
| Listing, pre-trend | Felez-Vinas et al. [snippet]: run-up from about 250 h before Coinbase notices; suspected insider trading in 10-25% of listings | a pre-notice drift is not an available signal |
| Cross-listing | Laucht thesis, 390 events, 2020-21 [snippet]: positive before, negative from day 1 | agrees with "buy the rumour" and contradicts the draft above |
| **Delisting** | leads, **none opened** [snippet]: a vendor (CoinSight, quoted by an exchange blog) gives a median of -26.3% after 24 h and -36.9% after 7 days for 101 Binance token delistings, against **+0.1%** (24 h) for pair removals; Yang and Kwon, 104 Binance notices; one Turkish-language study | unverified; how much falls in the first minute is unknown, which is the question of S1. Never pool delistings with pair removals |
| **Unlock** | Keyrock [page]: 16,000 events but **40 tokens**, about 90% negative against ETH, drift starts 30 days before | overlapping windows, no placebo; young tokens probably fall against ETH anyway (S5 tests this) |
| Unlock, matched | Tokenomist, a vendor [page]: raw median -16.26% vs BTC (236 events); against matched peers -4.85%; established tokens **-2.57%, p = 0.42**; newly listed -16.02%, no p-value | most of the raw effect is not the unlock **for established tokens**. If the peers were matched on age, -16% for new tokens is not age drift; the page does not say how it matched |
| **Airdrop** | arXiv 2312.02752, current version [read in part]: nine airdrops; first action after claim is a sale for up to **65.75%** (Lido) | an older version is quoted with 95%: do not repeat it. Behaviour, not a return test |
| **Halving** | Virtonen 2025, a student capstone [read in part]: synthetic control; 2024 positive, 2020 not significant | the in-time placebo diverged about 50 days early; donors are altcoins that depend on BTC. n = 4 and the date is known years ahead |

## 3. Recommendation

### 3.1 Data, three classes

| Source | Tested today | Class |
|---|---|---|
| Hyperliquid `info` | yes, fills and positions | documented, free, no key |
| Aave v3 API, `api.v3.aave.com/graphql`, `borrowAPYHistory` | yes, 365 daily points | official API, free; one year at the tested window |
| Ethereum archive reads, `eth.drpc.org` | yes, back to block 14.7m | free public node, no service guarantee; publicnode refuses archive reads (403) |
| Pendle `api-v2.pendle.finance` | yes, active, expired and history | official, free |
| Lido `eth-api`, `wq-api` | yes, 7-day APR and queue time | official, free, **no history**: record it. One daily value in the 7-day APR reply was 9.27 against about 2.3 for the others, so its average misleads: use the share rate |
| OKX `support/announcements` | yes, 66 listing pages, 10 delisting pages | documented, free, ms timestamps |
| Bybit `v5/announcements/index` | yes, 1,882 listing and 532 delisting items | documented, free |
| Binance `bapi/.../cms/article/list/query` | yes, listings from 2017-07 (2,326 items), delistings from **2022-02** (458 notices, of which only **38 are full token delistings**, 160 tokens; 262 are pair removals, by title) | **undocumented** web endpoint, may change |
| Upbit `api-manager` notices | yes, 851 trade notices | undocumented, Korean titles |
| Binance monthly klines | yes, delisted ANT and MULTI still served | free, so no survivorship hole for prices |
| Binance futures `exchangeInfo` | yes, 983 symbols with `onboardDate` | current symbols only: survivorship |
| Coinbase `products` | yes, 852 rows with `delisted` status | free, but **no dates** |
| Binance `delist-schedule` | 400, needs an API key | not free of sign-up |
| GeckoTerminal daily candles | 183 rows although 1,000 were asked | too short |
| DefiLlama `yields /pools`, `/chart/{pool}` | yes, from 2022 | free but marked **deprecated**; `chartLendBorrow` answered, yet is documented as paid |
| DefiLlama emissions (unlocks) | documented route returns **402, paid** (300 USD / month) | not free |

**DefiLlama terms** [page]: personal and non-commercial use, no republishing, and no API other than the official
public one. So no DefiLlama data may be committed as seed data. A static bucket behind their site did serve one unlock
schedule without a key. I made that single request before reading the terms, then deleted the file and used no number
from it. **The SDK must not use that route.**

### 3.2 Build in v1

| Item | Content | Data |
|---|---|---|
| `events.py` | `EventTable` (schema above), windows, four AR models, BHAR, adjusted BMP, calendar-time, block bootstrap and placebo on `xp` | any price panel |
| `providers/announcements` | OKX and Bybit (documented), Binance (flagged experimental); raw title kept; typed parser with an `unparsed` bucket | free |
| `defi/amm.py` | v2 / v3 amounts, value, IL, concentration, fee growth with wrap, P&L split; vectorised on ranges x paths | none; archive node for real pools |
| `defi/lending.py` | kinked rate, loop leverage, HF, liquidation move, realised carry from index ratios | archive node, Aave API |
| `providers/hyperliquid_account` | positions, fills, portfolio, vaults; forward recorder; privacy rules of 2.5 | free |

### 3.3 Later
- `defi/fixed_yield.py` and the Pendle study: small and free, but needs points / airdrop handling.
- Unlock study on a hand-made TOML of 30 to 60 cliff unlocks from project documents, with the date each schedule was
  first published.
- Full swap-log replay for hypothetical ranges. One year of one pool is about 3.5 GB of JSON by extrapolation (135 kB
  per 100 blocks).
- Recorders for the Lido queue and Hyperliquid snapshots: value grows only with time, so start early if wanted.

### 3.4 Leave out
Halving signal; airdrop farming or price rules; copy-trading execution; single-account liquidation hunting; LP range
"optimisers" (overfit, and fees do not cover losses in the main pools); any transaction signing; paid unlock feeds.

## 4. Tests with a known answer
1. Full range, `k = 4`: IL = **-20%** exactly.
2. `P0 = 2000`, range `[1600, 2500]`: IL at 1600 and at 2500 both **-5.8652%** (the range is symmetric in log price);
   at 3000 -15.2786%, at 1200 -20.5737%; `V/V0` at any `P >= 2500` is 1.059017; concentration **9.472136**.
3. Second difference of `V` in range: `-P^2 V''/2 = L sqrt(P)/4` (11.18034 at `P = 2000`, `L = 1`).
4. Range `(0, inf)` limit equals the v2 formula to 1e-9.
5. Fee growth that wraps past 2^256 gives a small positive difference; moving the tick across a bound and back leaves
   `fr` continuous.
6. Loop: `l = 0.9` gives `m = 4.68559` at `n = 5` and 10 in the limit; starting `HF = LT m/(m-1)`; after a
   collateral fall of `1 - (m-1)/(m LT)` HF is exactly 1.
7. Kinked rate is continuous at `U*`.
8. PT at 0.95 with 90 days left: implied `(1/0.95)^(365/90) - 1` = 23.1%. (One web glossary rounds this to 22%.)
9. Event tests: the closed-form rejection rates in 2.6 within Monte Carlo error; the multi-day variance keeps Patell
   at 5% for a 30-day CAR; `rbar = 0` reduces adjusted BMP to BMP; an injected 5% jump is recovered without bias.
10. Look-ahead: changing any price after `t` leaves betas and peer sets at `t` unchanged; adding a later event does
    not alter earlier ARs.
11. Bootstrap and placebo results do not depend on `n_jobs`, chunk size or device.

## 5. Proposed studies

| # | Question | Data | Method | Refuted if | Figure |
|---|---|---|---|---|---|
| **S1** | After a **delisting or listing notice**, is anything left for a trader who acts 1, 5 or 60 minutes later? | Binance, OKX, Bybit notices; 1-minute klines, incl. delisted symbols; 2022-02 on | earliest notice; **token delistings, pair removals and futures delistings as separate event types**; matched peers; one observation per notice; net of taker fee, spread and funding; placebo. State the detectable effect first: `2.8 sd / sqrt(38)` for Binance token delistings, 4.5% if the CAR sd is 10% | the net CAR from `t + delay` lies inside the 95% placebo band | CAR in minutes, log time axis, jump and tradable part in two colours, placebo band |
| **S2** | Does **leveraged staking** pay after rate spikes and discount moves? | wstETH rate, Aave debt index, Curve same-block quote, daily, 2023-03 on | mark-to-market equity at 1x, 3x, 5x, 10x; daily exit value; stress with the 0.936 quote of June 2022 | 10x excess return over 1x is at most 0 in the last 24 months, or one exit wipes a year of carry | spread bars above equity curves by leverage |
| **S3** | Do Hyperliquid **vaults** show skill or luck? | vault list incl. closed ones, `vaultDetails` histories | return = change in P&L / prior equity; strip BTC / ETH beta; rank in one half, measure in the other; compare with a bootstrap of zero-alpha vaults | the top decile's later alpha, after the leader's share, is inside the zero-alpha band | past-rank decile vs later alpha, with the luck band |
| **S4** | Are **LPs paid** for the variance they sell, 2024-2026? | two pools, archive samples of `slot0` and `feeGrowthGlobal`; CEX prices | fees vs IL and vs LVR (formula from A2) by range width; gas included | fees / LVR is at least 1 in both pools | fees / LVR ratio through time, line at 1 |
| **S5** | Is the **unlock effect** real beyond young-token drift? (later) | curated cliff list | the same events under four benchmarks: raw, ETH, two factors, matched peers; placebo | the matched CAR is significant and near the raw CAR (this refutes "confounded") | one CAR line per benchmark |
| **S6** | Does **Pendle implied yield** predict realised yield? (later) | 784 expired markets | regress realised on implied at 30 / 90 days; cluster by underlying and date | *forecasts*: the slope interval contains 0. *Premium*: the mean gap lies inside a declared equivalence band. (Not rejecting slope 1 refutes neither) | implied vs realised scatter with the 45-degree line |
| **S7** | Methods notebook: how many "significant" events are produced by clustering alone? | simulation plus random dates on real tokens | the table in 2.6 on real residuals | naive tests reject near 5% | rejection rate vs residual correlation |

Order: S7 (validates the engine), S1, S2, S3, then S4. Fix windows, delays and filters in the notebook header before
looking at results.

S3 caveats: closed vaults must stay in the sample; equity includes deposits, so drop periods with flows above a
threshold or use ledger data; all-time histories are coarse (63 to 106 points), so only monthly tests are honest.

## 6. Sources

| Source | Supports | Read |
|---|---|---|
| <https://uniswap.org/whitepaper-v3.pdf> | fee growth, liquidity equations | read in part |
| <https://arxiv.org/abs/2111.09192> | LP fees vs IL | abstract and parts |
| <https://arxiv.org/abs/2404.05803> | fees vs arbitrage losses | parts |
| <https://arxiv.org/abs/2401.08610> | leverage staking | abstract, framework |
| <https://arxiv.org/abs/2611.27988> | Hyperliquid blow-ups, no early warning | abstract, introduction |
| <https://arxiv.org/abs/2610.34930> | Pendle dataset | parts |
| <https://github.com/aave-dao/aave-v3-origin> (`DefaultReserveInterestRateStrategyV2.sol`) | borrow and supply rate | source |
| <https://docs.lido.fi/contracts/withdrawal-queue-erc721> | no reward in the queue, capped payout | page |
| <https://arxiv.org/abs/2602.20771> | staking and lending yields do not co-move | abstract, introduction |
| <https://www.snb.ch/dam/jcr:ae3a755a-bb04-451b-95a0-6d7c8678ad15/sem_2026_05_22_yuan.n.pdf> | discount and redemptions | empirical section |
| <https://aave.com/docs/aave-v3/smart-contracts/interest-rate-strategy> | borrow-rate formula | page |
| <https://docs.pendle.finance/pendle-v2/ProtocolMechanics/PendleMarketAPYCalculation> | implied-yield formulas | page |
| <https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/info-endpoint> | requests and limits | page |
| <https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/rate-limits-and-user-limits> | weights | page |
| <https://hyperliquid.gitbook.io/hyperliquid-docs/historical-data> | S3 archives, requester pays | page |
| <https://hyperliquid.gitbook.io/hyperliquid-docs/hypercore/vaults/for-vault-depositors> | lock-ups, profit share | page |
| <https://hyperliquid.gitbook.io/hyperliquid-docs/trading/liquidations> | liquidation price | page |
| <https://arxiv.org/abs/2610.34754> | wallet persistence, live copy test | parts |
| <https://arxiv.org/abs/2601.08641> | manipulation of copiers | abstract, parts |
| <https://www.andrew.cmu.edu/user/nicolasc/publications/Kawai-CHI24.pdf> | copy-platform incentives | **snippet only** |
| <https://www.eventstudytools.com/methodology/test-statistics> | test formulas | page |
| <https://ideas.repec.org/a/oup/rfinst/v23y2010i11p3996-4025.html> | Kolari-Pynnonen 2010 | **snippet only** |
| <https://loyola.edu/_media/sellinger-business/documents/academics/departments/finance/wealth-management-conference/speakers/J_Li.pdf> | listing returns (draft of SSRN 4715718) | parts |
| <https://clsbluesky.law.columbia.edu/2022/08/26/insider-traders-have-found-their-way-to-cryptocurrency-markets/> | pre-listing run-up | **snippet only** |
| <https://thesis.eur.nl/pub/65625/Laucht_603384_Thesis.pdf> | cross-listings | **snippet only** |
| <https://dergipark.org.tr/en/download/article-file/2032416> | delisting notices | **snippet only** |
| <https://keyrock.com/from-locked-to-liquidity-what-16000-token-unlocks-teach-us/> | the 90% claim and its sample | page |
| <https://tokenomist.ai/learn/glossary-term/unlock-price-impact> | matched-peer unlock result | page |
| <https://arxiv.org/abs/2312.02752> | airdrop sales | parts |
| <https://arxiv.org/abs/2511.05512> | halving, synthetic control | parts |
| <https://api-docs.defillama.com/llms.txt>, <https://defillama.com/terms> | free vs paid routes, terms | text / page |

## 7. Open points
1. **Unlock data**: accept a curated list of 30 to 60 events, pay for a feed, or drop S5?
2. **Binance notices** come from an undocumented endpoint. Ship as experimental, or only OKX and Bybit? S1 loses most
   of its delistings without Binance. Its terms of use were not checked, nor those of the other venues.
3. Binance delistings before 2022-02 may sit in another catalogue; not checked. Catalogue 48 mixes listings with
   collateral, tokenised-stock and futures notices, and many pair-removal titles carry no ticker, so article bodies
   must be parsed. The parse rate is unknown.
4. `releaseDate` is assumed to be first publication. Edited or postponed notices exist; the lag to social media was
   not measured.
5. LTV and liquidation threshold were read at two blocks (2.2); the oracle type for wstETH was not. S2 needs all three
   per block.
6. Kolari-Pynnonen (2010) was seen as an abstract only: it confirms the modified BMP statistic and its use on
   multi-day CARs, not the formula. The Aave supply rate is settled.
7. How long the free archive node will tolerate a daily back-fill (about 1,400 days x 4 calls) was not tested.
8. Overlap to settle with other notes: LVR (A2), liquidation clusters (D3), delisted-symbol prices (D4), Polymarket
   (D6), bootstrap code (validation).

## Verification (2026-12-24)
Second agent, adversarial. "Redone" = my own code or request; "re-run" = the author's script on saved data.

**Redone and correct.** All AMM values and identities (tests 1 to 4); loop, HF, PT and break-even arithmetic; power
figures; wstETH and WETH-debt growth (3.161% and 2.755% over 3.77 years, and the last two periods); the Curve quote
0.93633; Pendle 870 markets; Aave 365 daily points; Binance 458, Bybit 532 and OKX 10 pages of delistings; the Lido
queue estimate; publicnode 403; DefiLlama emissions 402; Hyperliquid limits, weights, lock-ups, liquidation formula;
DefiLlama terms (they also forbid automated access to the *site*). The PNUT notice times match the saved response.
Re-run: vault feasibility numbers (179 vaults, 0.21, 54.7%, 39.8%).

**Papers opened again.** Loesch, Fritsch, Xiong, Lehar, Jia-Sun, Luo, Messias, Li, Virtonen: numbers match, except the
two points on Li et al. below.

| Changed | Was | Now |
|---|---|---|
| Li et al., tables | "Tables 2 and 3 differ (26% vs 22.7%)" | **refuted**: both show 22.7%; 26.0% is the 30-day column |
| Li et al., reversal | "No reversal" | Binance mean dips about 6 points by day 9 and is back by day 29 (26.0%); the median is not (7.3%) |
| Null table | 4,000 runs, up to 2 points low | 40,000 runs plus a closed form |
| Multi-day CAR variance | missing; the cited page's version over-rejects | full formula |
| Aave supply rate, Lido reward in queue | assumed | confirmed at the source |
| Loop example | illustrative 90 / 95 | real 90 / 93 (2023) and 93 / 95 (2026) |
| Author of 2602.20771 | "John et al." | Hasbrouck, Ma, Saleh, Schwarz-Schilling |
| "No Hyperliquid paper" | stated | one found; the conclusion is unchanged |
| Delisting sample | 458 | 38 token notices, 262 pair removals (classified by title) |
| S6 rule | slope 1 "refutes" prediction | two separate rules |

**Not checked.** The label and bit layout of e-mode category 1; middle periods of the carry table; the 2022 to 2025
Curve quotes except June 2022; fee-growth reads; Upbit, GeckoTerminal and Coinbase counts; the 3.5 GB extrapolation;
the snippet-only sources; venue terms of use.
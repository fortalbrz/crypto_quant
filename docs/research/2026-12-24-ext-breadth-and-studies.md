# D8. Breadth scan, study catalogue, and how to present the studies

Date: 2026-12-24. Design stage, no code. It adds only what rows A to D miss, and points to the sibling notes otherwise.
Tags: **[P]** read in the paper or official document; **[D]** own derivation; **[X]** own probe today,
unauthenticated; **[page]** web page read through a summarising fetch; **[S]** search snippet only, not opened.

## 1. Verdict

1. **Filter the universe.** 273 of 838 trading Binance USD-M contracts are stocks, metals, oil, FX or pre-IPO names:
   24 of today's top 50 by volume, 34 % of volume [X, one day]. (The price-discovery note found the same class; the
   volume share is new.)
2. **Date every instrument fact** (2.2). The B3 bitcoin future shrank tenfold on 2025-06-16; a constant is a 10x
   error.
3. **Add a small B3 provider**: free settlements, about 18 months, and one clean study nobody else here covers.
   **Urgent**: the oldest file served today is 2025-06-10; only four sessions with the old contract size remain. Save
   now.
4. **The missing piece is a study protocol** (2.7), not a signal: rule, trials, costs and placebo fixed before the
   result.
5. Published factors break on details: the corrected crypto trend factor falls from Sharpe 2.08 to 0.01, or to 1.21 if
   one coin is excluded (one preprint). Expect null results and publish them.
6. Leave out tax lots, tokenised-stock and leveraged-token trading, and a multi-venue portfolio-margin engine.

## 2. Findings

### 2.1 What a serious SDK would include that rows A to D miss

| Topic | State in December 2026 | Relevant? | Decision |
|---|---|---|---|
| Contracts on stocks, metals, FX at crypto venues | Binance 273 trading [X]; Hyperliquid `xyz` dex 160 listed, 140 live; `para` 34 and `io` 29 live [X] | yes: contaminates every universe | **v1**: a class field and a default filter |
| Effective-dated instrument facts | see 2.2 | yes: accounting is wrong without it | **v1** |
| Brazilian listed crypto (B3) | BIT, ETR, SOL, new USD BTC, options since 2026-07-06 [P] | yes: free, unusual, author's market | **v1** provider for futures |
| Study protocol and trial registry | practice, see 2.7 | yes: decides if the studies are credible | **v1** |
| Influence analysis (drop one coin, one week) | one coin drives a published factor [P] | yes | **v1**, about 30 lines |
| Carry hurdle and reference yields | T-bill file and sUSDe yield history are free [X] | yes: carry without a hurdle misleads | **v1** (series only) |
| CME 24/7 | live since 2026-05-29 [page] | yes, as a regime break | **v1** calendar dates (siblings agree) |
| Capital split across venues | margin on one venue does not protect the other | yes | **v1** formula 2.4, no engine |
| Options on spot ETFs (IBIT) | open interest peaked near $53bn in Oct 2025 [P, vendor] | yes, but no free history found | **later** |
| CME bitcoin volatility futures (BVI) | live since June 2026 [S] | small sample | **later**; use Deribit DVOL |
| US-regulated perpetuals | CFTC approved Kalshi BTCPERP on 2026-05-29 [page] | a new venue for price discovery | **later** |
| Wallet-level order data | Hyperliquid publishes identities; one free archive | yes for one study | **later**; heavy (4-10 GB a month) |
| Portfolio margin (Deribit, Hyperliquid) | scenario grid or ratio; parameters change | useful for an options book | **later**, one venue at a time |
| B3 event contracts on bitcoin | listed; pay R$ 100 or nothing; professional investors only [page] | a legal local digital; data not looked for | **later**, note for D6 |
| Prediction markets on BTC price | gap to options 5.6-6.3 points, 287 hours, 3 contracts [P] | interesting, tiny sample | leave to D6 |
| On-chain order books (Hyperliquid) | a standard book, public by wallet; L2 and trades covered by siblings | yes, as a venue | adapter in the market-data note; wallet study 18 later |
| Stablecoin yield | bill yield, funding or lending spread under another name | yes, as a hurdle, not as alpha | **v1** series; depeg stress is in the backtest note |
| Basis tokens (sUSDe) | $813M on the pool page, 5.1 % APY today [X]; the on-chain rate gives 4.3 % a year from March to December 2026 [X] | as a carry benchmark | study 21, no module |
| Tokenised stocks | about $1.5bn, 95 % from two issuers [P, slides] | not crypto alpha; thin | **leave out** |
| Treasury companies (premium to holdings) | needs point-in-time holdings from filings | side topic | **leave out** |
| Leveraged tokens | 80 % have no chain interaction; 97 % open to front-running [P] | closed formula is enough | **leave out**, keep test T7 |
| Tax lots | country-specific and changing | not research | **leave out**, see 2.8 |

### 2.2 Facts that changed, so metadata needs validity dates

| Fact | Before | After | Source |
|---|---|---|---|
| B3 bitcoin future (BIT) size | 0.1 BTC | 0.01 BTC from 2025-06-16 | B3 page; both sizes recovered from volume; the files of 2025-06-13 (0.1000) and 2025-06-16 (0.0100) fix the date [X] |
| B3 crypto session | to 18:30 | 09:00-20:00 now, **start date not found**; options to 18:30 | B3 hours page. A January circular said 08:00-20:00 and was **revoked** [P] |
| CME crypto session | closed Friday to Sunday | 24/7 from 2026-05-29 | release copy [page]; weekend bars appear only after it [X] |
| Binance off-hours index of commodity perps | fixed price | order-book moving average from 2026-05-08; date for stock perps **unknown** | Cointelegraph [page] |
| Binance off-hours premium of TradFi perps | full | multiplied by 0.5 from 2026-12-03 03:30 UTC, **only while the index is in order-book EWMA mode** | Binance notice [page] |
| Binance funding interval | | 464 contracts at 4 h, 385 at 8 h, 5 at 1 h today | `fundingInfo` [X] |

Rule [D]: a spec is a list of `(valid_from, field, value)` and `spec.at(t)` picks the last one with `valid_from <= t`.
Reading a spec without a date must raise when the field has more than one value. The loader checks the size against
data:

    multiplier_hat = traded_value / (contracts * average_price)      # B3: NtlFinVol / (FinInstrmQty * TradAvrgPric)

Values [X]: BIT 0.10000 on 2025-06-10 and 0.01000 on 2025-08-15. For ETR and SOL the ratio equals `size * USDBRL`; the
two must imply one FX rate. On 2026-12-22 they do: 1.41214 / 0.25 = 28.2432 / 5 = 5.6486. That rate is **not** the
PTAX sell rate of the day (5.6635) nor of the day before (5.6759), so its definition is an open point; do not label it
PTAX.

### 2.3 Universe hygiene

- Class every instrument: `crypto`, `stable`, `wrapped`, `tradfi_equity`, `tradfi_commodity`, `tradfi_fx`,
  `premarket`, `index`. On Binance use `underlyingType == "COIN"`; `contractType` alone fails, since the index perps
  BTCDOMUSDT and ALLUSDT are plain `PERPETUAL`. Values today: COIN, EQUITY and four regional `*_EQUITY`, COMMODITY,
  FX, PREMARKET, INDEX. An unknown value must raise. COIN still contains stablecoins and wrapped coins: these need an
  own list.
- On Hyperliquid the dex prefix does **not** give the class (corrected): there are 10 builder dexes, three with a live
  book of TradFi contracts, and `para` mixes TOTAL2, OTHERS and BTCD (crypto indices) with stocks and bond yields.
  Rule: main dex = crypto, except PAXG (gold; the only such name we see among 177 live); every other dex = excluded
  unless a symbol map says otherwise.
- Default for any crypto cross-section: `crypto` only. The filter must be a visible argument, with a count in the
  output.
- **Trap**: `exchangeInfo` describes *today*. Archive the snapshot daily; for history use the file list of
  `data.binance.vision`, which keeps dead symbols (FTTUSDT and LUNAUSDT are in today's listing [X]; counts are in the
  market-data note).
- **Trap**: do not assume the index of a stock perp is frozen off-hours. In May 2026 the press said stock perps kept a
  fixed off-hours index [page], yet TSLAUSDT index bars moved 13 bp per hour on Saturdays in June against 32-42 bp on
  weekdays [X]. The December notice describes an order-book EWMA index for off-hours but does not say which contracts
  use it, so off-hours "basis" may be measured against the contract itself. FX perps have the same mode [S].
- **Trap**: symbol identity. In the audit below one coin with conflicting quotes across sources was enough to flip a
  result.

Influence of one asset. For a statistic `theta` (Sharpe, mean, alpha) on portfolio returns rebuilt without asset `i`:

    d_i = theta - theta_(-i);   report  max |d_i|,  min_i theta_(-i),  and the same for each calendar month removed

Rebuild ranks and weights without `i`; deleting its P&L column is not the same thing. Why it matters [P]: Pang and
Wang (November 2026) re-ran the crypto trend factor of the JFQA paper. After full correction of timing, indicators and
accounting, mean weekly return fell from 4.07 % to 0.05 % and Sharpe from 2.08 to 0.01. Excluding **one** coin
(INNBCL) over its whole history gives 2.66 % and 1.21. Both statements are true, and only the influence table shows
it. The sibling cross-section note lists this factor as "later" and cites the original cost table: it should cite this
audit too.

### 2.4 Capital for a two-venue hedge

A short perp on venue B hedges a long on venue A. Gains on A do not reach B in time. With margin `N / L` on B,
isolated or alone on that venue, maintenance rate `m`, no top-up, funding ignored, the short is liquidated when price
reaches

    S / S0 = (1 + 1/L) / (1 + m)

Under a lognormal price with drift `mu` and volatility `s`, with `b = ln((1 + 1/L)/(1 + m))`, `nu = mu - s^2/2`:

    P(liquidated by T) = Phi((-b + nu T)/(s sqrt T)) + exp(2 nu b / s^2) * Phi((-b - nu T)/(s sqrt T))

| L (m = 0.5 %, s = 60 %, mu = 0) | price trigger | P in 7 days | P in 30 days |
|---|---|---|---|
| 2 | +49.3 % | 0.0000 | 0.0162 |
| 3 | +32.7 % | 0.0006 | 0.0869 |
| 5 | +19.4 % | 0.0300 | 0.2764 |
| 10 | +9.45 % | 0.2647 | 0.5723 |

A simulation with 4,000 paths and 2,000 steps gives 0.085 for L = 3 at 30 days [X]. For the long-perp leg use the
mirror barrier `(1 - 1/L)/(1 - m)`. Failure modes: volatility clustering and jumps make the formula optimistic;
maintenance rates rise with size; auto-deleveraging can close the winning leg. Carry must be quoted per unit of
**total** capital: `return = (carry * N - costs) / (N_spot + N/L + buffer)`, minus the T-bill yield. Related work:
Krestenko et al. [P, abstract] solve the collateral share for one spot-perp pair and find results mostly explained by
the funding regime.

### 2.5 B3: the cross-rate identity

B3's own fallback model prices the dollar bitcoin future (code BTC, 0.01 BTC, launched 2026-09-21, last Friday of the
month, settled on the Nasdaq reference) from two BRL futures of the same maturity [P, circular 039/2026-PRE]:

    F_BTCUSD(T) = 1000 * F_BIT(T) / F_DOL(T)          # DOL is quoted in BRL per 1000 USD, interpolated to T
    carry_BRL(T) = ln(F_BIT(T) / (S_BTCUSD * USDBRL)) / tau      compare with the DI rate for T

First look [X], seven days, front BIT against first-listed DOL, Binance BTCUSDT average price 17:50-18:00 BRT: on
2026-12-22 the ratio is 47,009.9 against 46,968.4 (+0.09 %). BIT against BTCUSDT x USDTBRL ranged -0.48 % to +0.74 %
for the front contract. This is a feasibility check, not a result: maturities were not matched. The low end, -0.48 %, is
23 December, the **last session of the December contract**: its expiry Friday is the 25th, a holiday in London and New
York, and B3 has no derivatives session on the 24th (B3 circular 009/2026-VPC and holiday page; the inference is ours).
Drop the expiry session, or compare it with the final settlement rule.

Traps: (a) BIT settles on 17:50-18:00 BRT [page]; the DOL window was not verified and is probably different, so noise
is expected; (b) an untraded back month carries a model price: on 2025-06-10 and 2025-08-15 the second BIT month
equalled the first to the cent [X]: drop rows with no trades; (c) the back month can be thin (1,729 trades on
2026-12-22 against 118,955 in front) and moved from below to 1.4 % above the front in a day, which was the roll day:
use the back month only once it trades more than the front; (d) the USD contract had **no row** in the daily files of
22 and 23 December [X], and neither had options: do not promise either; (e) retention is limited: today the oldest
non-empty file is 2025-06-10, and older dates answer **HTTP 200 with zero bytes**, so test the size, not the status.
If the window rolls, the pre-June-2025 contract size leaves it within days: archive now; (f) expiry is the last Friday
unless it is a holiday in London **and** New York (corrected by B3 in February 2026).

### 2.6 Equity perps: what the evidence says

- Wang and Liu, November 2026 [P], 4,060 stock-weeks, 319 stocks: +1 point of weekend perp return goes with +0.592
  point at the Monday open. In a common sample of 1,408 stock-weeks, once the first five overnight minutes are known
  the incremental R2 falls from 7.12 to 0.07 points. So weekend perps **inform** and the information is **gone** when
  the stock can be traded. The paper disclaims transaction-cost meaning. Preliminary draft. The price-discovery note
  adds a warning from Seo et al.: lead-lag tests have no power while marks reference each other.
- A Crypto.com report [P, vendor] tells users that shorting technology stocks on negative weekend signals lost money,
  and admits it ignores execution costs. A report on Hyperliquid weekends (94.9 % direction hits) was **not opened**
  [S].
- Free data and power [X]: Binance hourly bars for 14 US names and ETFs, 37 to 47 weekends each, mean pairwise
  correlation of weekend returns 0.71. Effective names `N / (1 + (N - 1) rho)` = 1.37, so about 64 effective
  observations and a detectable correlation of about `2.8 / sqrt(64)` = 0.35 at 80 % power. Saturday volume is 11 % to
  29 % of a midweek hour. The published correlation at the open (0.385) is barely detectable with this subset.

### 2.7 Study protocol

Header cell of every study, hashed into the output before results are computed:

    question, null, primary metric (exactly one), sample and holdout dates, universe rule, trials N, cost model,
    refutation rule (a number), placebo, data manifest (url, bytes, sha256, retrieved_at)

- **Trials** count every configuration looked at, including discarded ones and those in the cited paper if it
  selected. They feed the deflated Sharpe of the copied `validation` module.
- **Placebos**: (i) same pipeline on block-bootstrapped returns with cross-section kept and time order broken; (ii)
  signal shifted by a random circular offset, which keeps its autocorrelation; (iii) random universe of equal size.
- **Refutation rule** uses an interval, never "p > 0.05". To claim "no effect", use an equivalence bound, as Wang and
  Liu do with +-10 bp per point. State the minimum detectable effect beside every null result.
- **Holdout discipline**: this note saw dispersion and counts, not the tested effect, for study 7. For study 8 it saw
  seven days, which are burnt. Sibling probes also saw samples used by studies 2, 4, 12 and 17: call those
  replications and take new evidence only from data after today.
- **Three verdicts, not two**: refuted (rule met), supported (interval inside the declared band or on the claimed
  side), inconclusive (neither). Where a rule below says "the interval contains 0", it withdraws the claim of an
  effect; it does not prove that there is none.
- A study that fails its rule is published with the same figure size and a "refuted" label.

### 2.8 Topics rejected, with the reason

- **Tax lots.** The open-source tool rp2 already does lot accounting for several countries (README, introduction
  read). Brazil's tax authority (2026 Q&A, questions 473 and 653 [P]) separates assets held abroad (yearly return, no
  exemption) from those held in Brazil (monthly, gains taxed above R$ 35,000 of sales), and counts coin-for-coin swaps
  as sales. We found no lot method prescribed in the two answers read. Export fills to CSV and stop there. Not tax
  advice.
- **Multi-venue portfolio margin.** No venue nets against another. Inside one venue the rule is `max over scenarios of
  loss + add-ons`. The Deribit document that opened is from January 2022 (+-15 % price, +45 / -30 % volatility scaled
  by `(30/days)^power`, initial = 120 % of maintenance); newer parameters differ [S]. Any shipped table would be
  stale.
- **IBIT options.** Vendor study (Kaiko and MerQube, June 2026 [P]): surfaces diverged, then largely converged by late
  2025; American exercise and session hours make them not directly comparable. Cboe's delayed-quote file answered 403
  to a plain request and we did not work around it.

### 2.9 What good figures and READMEs do

Basis: READMEs of the projects named, one hftbacktest tutorial, and four images opened (marked "image").

| Project | What works | Copy as |
|---|---|---|
| commodities_quant, `validation_noise_vs_trend.png` (image) | the title states the result; noise and real panels share one axis; only the chosen rule is orange; the luck line is labelled in place | house style for every selection result |
| commodities_quant, `risk_var_backtest.png` (image) | expected count drawn as a dashed line on the bars | same, but put the finding in the title and print values that are too small to see (one p-value bar is invisible) |
| vectorbt, window heatmap (image) | about 10,000 rules in one picture; good results show as islands, not a plateau | a sweep as a surface, never only the best cell |
| alphalens, returns tear sheet (image) | same page for every factor; the quantile bars rise in order, readable in seconds | one standard page per signal, with quantile bars first |
| hftbacktest, latency tutorial | one strategy under three latencies: Sharpe -0.20, 1.54, -0.38 | change **one** assumption, show the sign flip |
| arch | short example, then a link to an executed notebook per topic | README stays short; depth is in notebooks |
| Open Source Asset Pricing | paper, data and code separated; users can take only the data | publish each study's result table as a file |

What to avoid, seen in the same material: the vectorbt heatmap shows total return with no benchmark in the axes,
mirrors every cell across the diagonal, and labels colours with six decimals; its first README example is a bitcoin
purchase in 2014. The alphalens page has no cost line and its spread panels are mostly noise. The latency tutorial
covers five days, with a maker rebate, and one run starts from a different snapshot. A study of 863,878 notebook runs
reproduced only 4 % [S], so execute notebooks in CI from committed sample data.

Rules for our notebooks:
1. **Title is the question, first figure is the answer**, subtitle is the verdict with its interval ("Refuted: -1.2 to
   0.8 %").
2. Always draw the benchmark or luck band in the same axes. No equity curve without costs, drawdown and a buy-and-hold
   line.
3. One accent colour for the tested object, grey for context, one fixed colour per venue and coin across the
   repository.
4. Log scale for multi-year prices; shade sample, holdout and known regime breaks; print dates in UTC.
5. Show gross, then each cost, then net as a waterfall. Put sample size and trials in the caption.
6. Each notebook runs offline on a small committed sample in under two minutes; `live=True` refreshes it.
7. README: one sentence, install, 10 lines of code that give one figure, then a **table of studies with verdicts**
   (supported, refuted, inconclusive). That table is the most distinctive thing the project can show.
8. Alt text for each figure and a static PNG beside interactive output, since GitHub does not run scripts.

## 3. Recommendation

**v1**

| Item | Method | Data | Free, tested today |
|---|---|---|---|
| Instrument class and crypto-only default | 2.3 | Binance `exchangeInfo`, Hyperliquid `perpDexs` | yes, 200 |
| Effective-dated specs, multiplier check | 2.2 | venue notices, B3 volume | yes |
| B3 provider (BIT, ETR, SOL, DOL) | copy the reference repo's provider, add traded flag | `TradeInformationConsolidatedFile` | yes, 2025-06-10 to 2026-12-23 |
| BRL references | as-of join | BCB series 1, USDTBRL, Mercado Bitcoin candles, Binance `USDBRLUSDT` perp (since 2026-09-21, thin: under 0.6M USDT a day) | yes |
| Hurdle and carry benchmarks | subtract bill yield | Treasury bill CSV; sUSDe from the vault rate on chain, `convertToAssets(1e18)` at `0x9D39A5DE30e57443BfF2A8307A4256c8797A3497` | yes (four archive reads); FRED timed out. **Not DefiLlama**: its terms forbid republishing and commercial use, and the chart route is marked deprecated |
| Influence table | 2.3 | any backtest | yes |
| Two-venue margin formula | 2.4 | mark price 1m | yes |
| Study protocol, manifest, verdict table | 2.7 | none | yes |

**Later**: TradFi perps as a research universe; CME BVI and US perpetuals once they have two years; Hyperliquid wallet
archive (Zenodo, CC BY 4.0, trades of Oct 2025 to Jan 2026, 3.9 to 10 GB per month); one venue's scenario margin; IBIT
options if a free or licensed chain history appears; B3 options once they show volume.

**Leave out**: tax lots; tokenised-stock and leveraged-token trading; treasury-company premium; a generic multi-venue
margin engine; copy-trading of public wallets (the abstract of Zhai 2026 shows one-second predictability, not profit
after costs).

## 4. Tests with a known answer

| # | Test | Expected |
|---|---|---|
| T1 | B3 multiplier from volume | BIT 0.1000 on 2025-06-13, 0.0100 on 2025-06-16, tolerance 1e-4 (commit the rows, the files may vanish) |
| T2 | ETR and SOL imply one FX rate, 2026-12-22 | ratio of the two multipliers = 20.000 +- 0.001 |
| T3 | `1000 * 265864.5 / 5655.495` | 47,009.94 |
| T4 | Barrier formula, table 2.4 | L = 3, 30 days: 0.0869; a simulation with step `dt` matches the formula with `b + 0.5826 s sqrt(dt)` within 3 standard errors (2,000 steps: 0.0844) |
| T5 | `spec.at(2025-06-15)` and `spec.at(2025-06-16)` | 0.1 then 0.01; an undated read raises |
| T6 | Inverse perp: long 1 BTC, short `P0` USD of inverse contracts | value `P0` USD at every later price, before funding |
| T7 | Constant-leverage token, `L_T = (S_T/S_0)^k * exp(-(k^2 - k) s^2 T / 2)`, flat price, s = 60 %, 1 year | k = 3: 0.3396; k = -1: 0.6977 |
| T8 | Influence: planted panel where one asset carries all alpha | removing it gives alpha 0 within noise; removing any other changes nothing |
| T9 | Universe filter on a saved `exchangeInfo` | 0 rows of class `tradfi_*`, `premarket` or `index`, and the count of removed symbols is reported |
| T10 | Placebo by circular shift on a white-noise signal | rejection rate at 5 % inside the binomial band over 1,000 seeds |
| T11 | Effective names, N = 14, rho = 0.708 | 1.37 |

## 5. Study catalogue

Ranked by interest times robustness. Common rules: protocol 2.7; costs = dated venue fee table + half spread +
realised funding; block bootstrap intervals; "BV" = `data.binance.vision`. Every BV file family named below answered
200 today [X] unless marked. "Prior" is our honest guess before running.

**1. How much of a crypto momentum backtest is the universe?** (B5, A6, D4)
Data: BV klines of all perps including dead ones, 2020-2026. Method: one frozen 2-week momentum rule on four
universes: point in time and crypto only; today's survivors; point in time with TradFi contracts; raw, unflagged
prices (merges S6 of the price-discovery note, run once). Module: `universe`, `panel`, `backtest`. Figure: four equity
curves, and a stacked area of TradFi share in the top 50. Refuted if every paired Sharpe difference has a 95 %
interval inside +-0.2. Trials: 4. Prior: survivorship matters, TradFi only in 2026.

**2. Does bitcoin and ether carry still beat a T-bill?** (A3)
Data: BV funding, spot and perp klines, bill yields, 2020-2026. Method: always-on spot long and perp short, return on
total capital (2.4), by year. Module: `funding`, `ledger`, `margin`. Figure: waterfall from gross funding to net
excess, one per year. Hypothesis: no net excess for a retail fee tier since 2024. Refuted if the lower 95 % bound for
the last 24 months is above 0. Trials: 2 coins x 2 fee tiers. Prior: supported; the funding note's probe finds about
2.5 % on capital in 2026, so this too is a replication of a seen sample. He et al. [P] report Sharpe 3.35 at retail
fees, for a threshold rule on data to early 2024, and deviations shrinking 22 points a year; do not compare that
Sharpe with always-on carry.

**3. How much capital does a "market-neutral" trade need?** (A3, A8, D3)
Data: synthetic lognormal world, then BV 1-minute mark prices of 30 coins. Method: start a hedge every day, L = 2, 3,
5, 10, 30-day horizon; compare liquidation frequency with formula 2.4 using trailing volatility. Module: `margin`,
`stress`. Figure: probability by leverage, formula line against realised dots, 2025-10-10 highlighted. Hypothesis: the
formula understates risk. Refuted if realised frequency lies in the formula's 95 % band for every L. Trials: 4.
Synthetic arm must recover the formula.

**4. Does one coin make the factor?** (A6, B4)
Data: Open Crypto Pricing (CC BY, tested by the sibling note) and BV. Method: momentum, size, low volatility; rebuild
without each coin and each month; add a multiverse over weights, caps, rebalance day. Module: `factors`, `influence`.
Figure: sorted specification curve, with a strip marking the most influential coin. Refuted (robust) if the minimum
leave-one-out t-value stays above 2 for value weights. Trials: all specifications, declared. Prior: momentum survives
one-coin removal, equal weights do not.

**5. How good does the best of N look on pure noise, in crypto?** (C9, validation)
Data: block-bootstrapped returns of 20 coins. Method: trend grid of N = 10 to 5,000 rules; best Sharpe against the
expected maximum; same grid on real data. Module: `validation`, `sweep`. Figure: best Sharpe against N, with the luck
line and the real-data point. Refuted (method wrong) if placebo rejection at 5 % leaves the 3.6 to 6.4 % band over
1,000 seeds.

**6. Does time-series trend still pay after 2021?** (C4)
Hypothesis: it stopped. Data: BV and 2017+ spot klines, 10 oldest liquid coins fixed by a point-in-time rule. Method:
one frozen multi-horizon ensemble, volatility target, costs and funding; two eras. Module: `signals.trend`,
`backtest`. Figure: rolling 2-year Sharpe with its interval, eras shaded. Refuted if the net Sharpe of 2022-2026 has a
lower 95 % bound above 0. Trials: 1 primary, 27 in a robustness surface. Prior: positive but not distinguishable from
0.

**7. Do weekend stock perps know Monday's open?** (new)
Data: BV `TRADIFI_PERPETUAL` hourly klines from January 2026; Yahoo daily opens. Method: regress the Friday-close to
Monday-open return on the Friday 20:00 to Sunday 21:00 UTC perp return, clustered by weekend; adjust the Friday hour
for US winter time. Module: `providers`, `events`. Figure: scatter with one colour per weekend and the 0.592 line of
Wang and Liu. Refuted if the slope interval contains 0. It cannot show tradability: free data has no reliable first
overnight minutes. Power: see 2.6.

**8. Is the Brazilian bitcoin future fairly priced in dollars?** (new, C5, D2)
Data: B3 daily files, BV minute klines, DI futures from the same file. Method: identity 2.5 with matched maturities;
implied BRL carry minus DI; keep rows with trades. Module: `providers.b3`, `basis`. Figure: basis in basis points with
a cost band, contract size change marked. Hypothesis: median absolute deviation is within 50 bp. Refuted if its lower
95 % bound is above 50 bp. Sample: 18 months, growing.

**9. Which fill assumption makes a market maker profitable?** (A1)
Data: BV `aggTrades` and book files, 20 random days, BTC and one small coin (`bookDepth` tested; quote files not
tested here). Method: one frozen quoting rule under fill on touch, fill on trade-through, and queue model. Module:
`simulator`, `mm`. Figure: three P&L lines from the same quotes and a bar of post-fill price move. Refuted if the sign
of net P&L is the same in all three. Trials: 3 x 2.

**10. How much regime-model performance is look-ahead?** (C7)
Data: simulated two-regime returns, then BTC and ETH daily. Method: the same exposure rule on smoothed, filtered and
filtered-with-refit probabilities. Module: `regime`. Figure: the three curves, and the days when labels disagree.
Refuted if the smoothed minus refit Sharpe difference has a 95 % interval containing 0. Prior: large gap. Best
teaching value.

**11. Can a simple model beat yesterday's volatility, and can the options market?** (D1, A4)
Owned by the volatility note (its S1 and S2): run **one** notebook, theirs. Data: BV 5-minute klines, Deribit DVOL
(200 [X]). Method: frozen forecasts at 1, 7 and 30 days, QLIKE, Diebold-Mariano, model confidence set. Module:
`volatility`. Figure: loss relative to log-HAR with intervals. Refuted if log-HAR with calendar and implied volatility
leaves the confidence set at every horizon. To add from here: a circular-shift placebo for each extra regressor.

**12. Is bitcoin's variance premium still there?** (A4)
Data: DVOL from March 2021, realised variance from klines. Method: DVOL^2 minus the next 30-day realised variance,
non-overlapping months; payoff of a variance seller as a proxy, **not** a tradable P&L. Module: `options`,
`volatility`. Figure: monthly bars, worst months labelled. Hypothesis: positive over the whole sample but not since
2025. Refuted if the 2025-26 mean has a lower 95 % bound above 0. About 65 months in all, so low power. The funding
note's probe already saw -3.2 volatility points in 2026: the sample is partly burnt, so label it a replication.

**13. Which VaR model survived 10 October 2025?** (D1, D3)
Owned by the volatility note (its S4). Data: BV klines, 13 coins plus dead ones. Method: historical, EWMA, filtered
simulation, tail model; exception tests and the FZ0 loss. Module: `risk_models`. Figure: returns with VaR bands and
hits. Refuted if unfiltered models match filtered ones on FZ0. To add from here: remove each coin in turn (2.3),
because dead coins can dominate the tail.

**14. Does a macro gate help trend, or does any slow gate?** (C1, C4)
Data: study 6 plus real yield, dollar index, VIX with release lags. Method: gated minus ungated Sharpe against 1,000
circularly shifted gates. Module: `exogenous`, `signals`. Figure: histogram of placebo gains with the real one marked.
Refuted (gate works) if the real gain exceeds the 95th placebo percentile. Prior: it does not.

**15. How often does a Kalman residual look mean-reverting when nothing is?** (C2)
Data: planted worlds: random-walk residual, and a true mean-reverting one with half-life 10 days; then BTC on NQ and
DXY. Method: the full pipeline, share of runs passing the half-life filter. Module: `kalman`, `stats`. Figure: pass
rate against process noise for both worlds. Refuted (pipeline is safe) if the false-pass rate is at most 5 %. Prior:
far higher.

**16. Does crowded open interest warn of crashes beyond volatility?** (D3)
Owned by the price-discovery note (its S4), which uses quantiles because large cascades are few. Data: BV `metrics`,
funding, klines. Method: tail quantile regression over a volatility baseline, purged walk-forward, placebo onsets.
Module: `leverage`. Figure: loss difference per year with intervals. Refuted if the out-of-sample pinball loss is not
lower than the baseline. Prior: null.

**17. Is volatility targeting a return booster or a seat belt?** (B2)
Data: BTC, ETH, equal-weight basket, 2017-2026. Method: 5 targets, buffer, costs, same average exposure as the static
book. Module: `portfolio`. Figure: Sharpe difference beside drawdown difference. Hypothesis: no Sharpe gain. Refuted
if the Sharpe gain's lower bound is above 0. The index note's probe agrees with the hypothesis.

**18. What does a public wallet reveal?** (D3, D5; later)
Data: Zenodo trades archive with both wallets and pre-trade position (schema read; file not downloaded). Method: rank
wallets by 10-second price move after their aggressive trades in one ten-day window, test in the next. Module: `flow`.
Figure: past rank against later markout, with placebo cohorts. Refuted if the rank correlation interval contains 0;
Zhai (2026) finds 0.52.

**19. Do planted market-making and AMM worlds return their own parameters?** (A1, A2)
Data: synthetic. Method: Poisson fills with known `A, k`; optimal quotes against simulated P&L; constant-product pool
with loss-versus-rebalancing rate `s^2 / 8`. Module: `mm`, `lvr`. Figure: recovered against true, 45-degree line.
Refuted if any 95 % interval misses the truth in more than 10 % of 200 worlds.

**20. What does a digital dollar cost in reais?** (D2)
Owned by the price-discovery note (its S3), whose pilot finds a mean of 28 bp for Brazil, almost all of it in the
stablecoin leg. Data: USDTBRL, FX, Mercado Bitcoin, Upbit. Method: three-leg split, half-life on fresh FX hours, cost
grid. Module: `fx`. Figure: stacked legs and a break-even curve. Refuted if the coin leg explains more than 10 % of
the variance. To add from here: split at the 2026 Brazilian rule changes, and compare with BIS WP 1340 [page]. Study 8
needs this premium as an input.

**21. Is a "basis token" just funding?** (A3)
Data: sUSDe vault rate on chain since February 2024 (weekly archive reads), BTC and ETH funding, bill yield. Method:
weekly **changes**, not levels; lagged funding; out-of-sample fit. Module: `carry`. Figure: reported yield against
replicated yield. Refuted if out-of-sample R2 is at most 0.3. Trap: levels trend together and give a false high fit;
reserve mix is not in the data.

**22. Is a 1x short inverse perp a dollar?** (contract maths)
Data: BV coin-margined `BTCUSD_PERP`, funding, Coinbase BTC-USD. Method: value of one bitcoin hedged at 1x through May
2022, November 2022 and October 2025. Module: `contracts`, `ledger`. Figure: deviation from one dollar, split into
basis and funding. Refuted if the excursion before funding exceeds 1 % outside the listed stress days.

**23. Did 24/7 CME trading change bitcoin's weekend?** (C3, C9)
Owned by the volatility note (its S3), which adds ETF dates and placebo dates. Data: BV hourly BTC and ETH, with coins
that have no US product as control. Method: weekend / weekday volatility ratio, difference in differences at
2026-05-29. Module: `calendars`. Figure: monthly ratio for both groups. Refuted (no change) if the interval lies
inside +-10 % of the earlier ratio. Only 30 weekends since the change: expect "inconclusive". Do not measure CME
volume from Yahoo: its hourly `BTC=F` has Saturday prices only between 00 and 05 UTC in what we received [X].

**24. Does the index formula matter, or only the coin list?** (B1, B3)
Data: Coin Metrics caps (tested by the sibling note), BV. Method: cap, capped cap, square root, equal, inverse
volatility on one universe, then one weighting on five universes; turnover costs. Module: `index`. Figure: spread of
outcomes by choice of weights and by choice of list. Refuted if the weights' spread is the larger one.

Also run, owned by siblings: from the AI and bet-design note, time to detect a dead strategy (its 3), Fear and Greed
against momentum (1), fraction of Kelly (5) and meta-labelling (4); from the price-discovery note, hidden liquidations
(S2); from the volatility note, crash diversification (its S5) and "is there a good hour" (S6); from the token-events
note: delisting notices (its S1), Hyperliquid vault skill (S3), clustering in event tests (S7).

Coverage: A1 9, 19; A2 19; A3 2, 3, 21, 22; A4 11, 12; A6 1, 4; A8 3; B 1, 4, 17, 24; C 5, 6, 10, 14, 15, 23; D1 11,
13; D2 8, 20; D3 3, 16, 18; D4 1; D5 to D7 in the sibling notes. **No study** for A5 (book ML) and A7 (on-chain
flows): the siblings found no edge net of retail fees for the first and no free point-in-time history for the second.

**Suggested first eight notebooks**: 5, 1, 2, 3, 10, 8, 9, 6. They cover validation, universe, carry, margin,
look-ahead, B3, fills and trend; two rely on planted answers; at least three will probably report "no" or "not
proven".

## 6. Sources

| Source | Supports | Read |
|---|---|---|
| arxiv.org/abs/2611.01951, Pang and Wang, 2026 | trend factor audit | abstract, introduction, INNBCL passages |
| arxiv.org/abs/2611.41257, Wang and Liu, 2026 | weekend perps and Monday open | abstract, introduction, main tables |
| arxiv.org/abs/2212.06888 v7, He, Manela, Ross, von Wachter | perp deviations, threshold strategy Sharpe | introduction, strategy section |
| doi.org/10.4230/LIPIcs.AFT.2026.36, Jia et al. | who loses on Hyperliquid: retail $1.11bn, of which fees $725M | full extended abstract |
| arxiv.org/abs/2608.04373, Zhai | wallet ranking 0.52, one-second R2 | abstract, introduction |
| arxiv.org/abs/2606.15715 v2, Barone and Lillo | announced orders cost about 10 bp less | abstract, introduction |
| arxiv.org/abs/2603.15963, Campbell et al. | auto-deleveraging as optimisation; repository named, not opened | abstract |
| arxiv.org/abs/2605.05089, Krestenko et al. | collateral control of the basis trade | abstract |
| arxiv.org/abs/2606.19517, Portnaya | Polymarket against options, 16-trade backtest | abstract, tables 7, cost paragraph |
| arxiv.org/abs/1810.08055, Rule et al. | notebook rules | rule headings |
| doi.org/10.4230/LIPIcs.AFT.2024.23, Rahimian and Clark | leveraged tokens | abstract |
| bis.org/publ/work1340.htm, bis.org/publ/work1087.htm | stablecoin FX gaps; crypto carry | abstract pages |
| suomenpankki.fi, rabetti_sra2026.pdf, Cong et al. slides | tokenised stock size | first slides |
| resources.kaiko.com, MerQube-Measuring-Risk-in-Crypto-Options.pdf | IBIT and Deribit (vendor) | main text |
| mkt-static.crypto.com, real-world-asset-perpetuals report | weekend signals (vendor) | summary, method |
| b3.com.br circulars 025/2026-VPC, 039/2026-PRE, 002/2026-VNC (revoked) | options, BTC model, hours plan | read |
| b3.com.br, futuros-de-ethereum-e-solana.htm and derivativos/criptoativos hours page | sizes, dates, hours | page |
| borainvestir.b3.com.br, futuro de bitcoin em dolares | USD contract size, expiry | page |
| finviz.com/news/358591 (copy of the CME release); cftc.gov 9240-26 | CME 24/7; Kalshi approval | page |
| binance.com/square/post/394204185249304; cointelegraph.com, off-hours pricing | off-hours index and premium | page |
| hyperliquid.gitbook.io: info endpoint, historical data, portfolio margin | dex parameter, archive, margin ratio | page |
| zenodo.org/records/18184441 and its SCHEMA.md | wallet-level archive, CC BY 4.0 | read |
| static.deribit.com/files/DeribitPortfolioMarginModel.pdf (2022) | scenario margin | read |
| gov.br, p-r-irpf-2026-v1-00-2026-04-23.pdf | questions 473, 653 | read |
| GitHub READMEs: hftbacktest, vectorbt, alphalens-reloaded, arch, CrossSection, rp2, ccxt, qlib; hftbacktest latency tutorial | section 2.9 | first four, CrossSection and the rp2 introduction read; ccxt and qlib headings only |

Added by the verifier: B3 circular 009/2026-VPC and holiday page (expiry rule, no session on 24 December) [read]; B3
bitcoin event contracts [page]; api-docs.defillama.com/llms.txt and defillama.com/terms [page].

Snippets only: CME BVI specification; the text of Seo et al.; newer Deribit margin parameters; Hyperliquid weekend
report; notebook reproducibility figures. Probe scripts: scratchpad folder `d8-breadth/scripts`.

## 7. Open points

1. **For the lead**: rows B5 and A6 should adopt the instrument class filter (two notes now ask for it); the
   cross-section note should add the trend factor audit next to the original paper.
2. The TradFi share was measured on one day (24 December). Repeat with 30-day medians before quoting it in public.
3. CME pages did not answer (time-out, 403). Maintenance windows and weekend trade dates rest on siblings' secondary
   sources.
4. Which FX rate B3 uses for traded value of ETR and SOL, the DOL settlement window, and why the USD contract is
   missing from the daily file.
5. Counts of Yahoo Saturday bars differ between notes (18 and 87). We count non-empty hourly rows of `BTC=F` with
   `range=730d`, all between 00 and 05 UTC on 27 Saturdays. Both agree that it cannot measure weekend volume.
6. The BIS papers, the ADL repository and the Hyperliquid order archive were not opened in full; the ADL
   repository's licence must be checked before committing any sample.
7. When stock perps moved to the order-book index, and therefore how to read their off-hours premium before that date.
8. Study thresholds (50 bp, +-0.2 Sharpe, R2 0.3) are judgement. Fix them, with the fee table, before the first run.

## Verification (2026-12-24)
Second agent, adversarial. "Redone" = my own code or request; "re-run" = the author's script on saved data.

**Redone and correct.** The two-venue margin formula, its whole table and T4 (40,000 paths: 0.0842; formula 0.0844);
T3, T7, T11; the binomial band; 273 of 838, 24 of the top 50, 33.5 % of volume; funding intervals 464 / 385 / 5; the
1,043-day chart; Zenodo licence and file list; the B3 hours page; dead symbols FTTUSDT and LUNAUSDT in the archive;
six more B3 files. The five of 10 to 16 June 2025 were downloaded to a temporary folder outside the repository: copy
them. Re-run: the B3 table for seven days, all values. CME 24/7 from 2026-05-29 and the CFTC order on BTCPERP agree
with a search of the official releases [snippet].

**Papers read again**, some in the author's saved copies. Pang-Wang, Wang-Liu, He et al., Jia et al. ($1.11bn, $725M),
Zhai, Barone-Lillo, Portnaya, Rahimian-Clark, Kaiko, Cong slides, Crypto.com, Deribit 2022, B3 circulars: numbers
match.

| Changed | Was | Now |
|---|---|---|
| Hyperliquid class rule | dex prefix marks it | refuted; symbol map needed, main dex only by default |
| Binance class rule | `contractType` or `underlyingType` | `underlyingType` only; `premarket` added; unknown raises |
| sUSDe source | DefiLlama | on-chain vault rate; the other source breaks the committed-sample rule |
| B3 retention | "about 18 months" | oldest file is 2025-06-10; empty files answer 200; save now |
| B3 size change | date from the page | proven from the files of 13 and 16 June 2025 |
| B3 first look | range read as basis noise | low end is the expiry session; back-month jump is the roll |
| Binance 0.5 factor | all TradFi perps | only in order-book EWMA mode |
| New data | | `USDBRLUSDT` perp; B3 event contracts on bitcoin |

**Not checked.** BVI, IBIT data access, README claims and images of section 2.9, the tax answers beyond the R$ 35,000
text, weekend perp power figures, Mercado Bitcoin and Treasury requests, and the priors of the study catalogue.
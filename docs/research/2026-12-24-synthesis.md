# Synthesis: coverage, contradictions, module map, milestones, decisions

Date: 2026-12-24. Design stage, no package code. Input for the design document. It decides between the research notes;
it does not repeat their formulas. Notes are cited by code, with their section numbers:

| Code | File `2026-12-24-...` | Code | File |
|---|---|---|---|
| MD | market-data | MM | market-making-microstructure |
| BT | backtest-execution-methodology | XS | crosssection-statarb-ml-onchain-signals |
| CX | connectors-execution-venues | VT | ext-volatility-tails-seasonality |
| KY | ext-self-custody-kyberswap | PD | ext-price-discovery-liquidations |
| IX | index-methodology | DF | ext-defi-token-events |
| MR | exogenous-mr-trend | AI | ext-ai-text-bet-design |
| OC | exogenous-onchain-data | BR | ext-breadth-and-studies |
| FV | funding-basis-vol-options | | |

Tags: **[P]** my own probe or simulation today; **[page]** web page read through a summarising fetch; **[S]** search
snippet only. A statement without a tag comes from the cited note.

## 1. Verdict

1. **The research is enough to write the design.** Every row A1 to D8 has a method or a reasoned rejection. The one row
   nobody had researched, off-exchange custody (A8), is closed in 2.5: a risk model, not a connector.
2. **The solid product is measurement and honest accounting**: ledger, funding events, contract maths, validation,
   volatility forecasting, quoting and LVR formulas, order safety. No alpha in the notes is established net of cost
and out of sample. Long-biased trend is the best supported; ship every other signal as a measurement with an interval.
3. **The notes contradict each other in 30 places** (section 2). The three that shape the code: one `Broker` protocol
   (CX 4.1 plus one method), one time vocabulary with one join column, one dated `InstrumentSpec`.
4. **The sum of the notes' "v1" lists is several releases.** Cut to four: research core, execution, volatility and
   microstructure, then exogenous and DeFi (section 5). Trend, carry and index come before market making and options.
5. **Recorders come before everything.** Option chains, listings, liquidation streams and restated on-chain series
   cannot be bought back for free. This needs a machine that is always on: an author decision.
6. **Five decisions block design text, not only code** (section 7). The two largest: the Python floor (3.10 reached end
   of life on 2026-10-01 [P]) and personal versus commercial use, which drives almost every data licence.
7. **Binance is the hub of nearly every free dataset, and it lost about 6.3 bn USD and paused transfers eight weeks
   ago** (PD 2.2). Every v1 dataset needs a tested second source.

## 2. Findings: contradictions, each with one decision

### 2.1 Interfaces and schema

- **1.** Broker: BT 2.10 (`events()` iterator, `OrderIntent`) against CX 4.1 (sync, `OrderRequest`). **Decision:** CX
  4.1 wins, with the additions of 2.2.
- **2.** CX 4.1 reports no funding, liquidation or ADL, yet BT's ledger needs them. **Decision:** add
  `account_events(since)` (2.2).
- **3.** Time columns: MR `obs_time/avail_time`, OC `usable_at/retrieved_at`, MD `available_at/observed_at`.
  **Decision:** one vocabulary (2.3).
- **4.** Instrument facts: MD validity rows, BR 2.2 field lists, CX `InstrumentSpec`, MD `tick`. **Decision:** dated
  rows, one spec (2.4).
- **5.** Fill fee: CX one `fee, fee_currency`; KY gas plus L1 fee in native units. **Decision:** `fees: tuple[Fee,
  ...]` and `venue_ref` (tx hash).
- **6.** Paper: BT `SimBroker` and `PaperBroker`, CX `PaperBroker`. **Decision:** one matching core, two clocks and
  feeds.
- **7.** Bars: MD keyed by `ts_open`, BT indexed by bar close. **Decision:** store `ts_open`; panel index is `ts_close
  = ts_open + interval`.
- **8.** Module ownership: VT asks copy or dependency. **Decision:** settled by the author: copy and adapt.

### 2.2 The broker protocol

CX 4.1 as written, plus one method and three capability fields (and item 5's fees):

```text
account_events(since) -> (list[AccountEvent], history_complete: bool)
AccountEvent(kind, symbol | None, ts, qty, price, amounts: tuple[(currency, Decimal)], venue_ref)
kind in {funding, interest, liquidation, adl, settlement, delisting, transfer, adjustment}
capabilities() also returns: account_event_kinds: frozenset, partial_fills: bool, human_approval: bool
```

- Reason for polling and not `events()`: CX's core is synchronous and daily to hourly. The runner polls, orders the
  events (BT 2.10: market data, funding, liquidation, fills, strategy, orders) and calls `Strategy.on_event`. The same
  runner drives `SimBroker`, so simulated and live runs see the same events.
- Support differs. What ccxt 4.5.98 *declares* in `has` [P, offline, not tested with an account]:

| Venue | `fetchFundingHistory` | `fetchLedger` | `fetchMyLiquidations` | `fetchPositionsADLRank` |
|---|---|---|---|---|
| binance, bybit | yes | yes | yes | yes |
| okx | yes | yes | not declared | not declared |
| hyperliquid | yes | yes | yes | not declared |
| deribit | not declared | not declared | yes | not declared |

- Where a kind is missing, reconciliation finds a position or balance change without a cause. It is booked as
  `adjustment` with `unexplained = True` and trips the halt. Never guess that it was funding.
- Market state (halt, cancel-only, delisting window) belongs to the **data feed**, not to the broker.
- `KyberBroker` sets `partial_fills = False`, `human_approval = True`, no lookup by client id; it stays inside the
  protocol through the RouteID and nonce rules of KY 5.3 and 5.5.
- Invariant: replaying `fills` and `account_events` from empty reproduces `balances()` and `positions()`.

### 2.3 One time vocabulary

- `period_start`, `period_end`: what the value describes; for an instant both are equal. Replaces `obs_time`, `date`.
- `ts_raw`: the venue's own stamp when we snap it.
- `available_at`: earliest instant a user could read it; rule or release table for history, receive time when live.
  Replaces `avail_time`, `usable_at`, `observed_at`.
- `first_seen_at`: when our own store first saw the row.
- `retrieved_at`: when this vintage was downloaded. Replaces `ingested_at`.

`as_of(t)`: among rows with `available_at + latency <= t` take the latest `period_end`, then the latest vintage with
`retrieved_at <= t`; return the value **and** its age; NaN when age > `max_age` of that series. History downloaded
later has no vintage from the time: it skips the `retrieved_at` test and is marked. Consequences:
- Binance and Bybit bars: `available_at = ts_close`. Deribit public OI: `period_end = observed - 8 h`, joined on receive
  time (MD 2.5).
- History without own vintages carries `pit = "rule"`; recorded data carries `pit = "seen"`. Reports print the share of
  `rule` rows. It is the honest label for Coin Metrics and all on-chain series.

### 2.4 One dated specification

`instruments` stores one row per `(instrument_id, valid_from, valid_to)`; a change of any field starts a new row and
keeps the id. `spec.at(t)` reads it; reading without a date raises when more than one row exists (BR 2.2). Fields: the
union of MD 2.9 and CX 4.1, with `price_rule` in place of `tick` (Hyperliquid uses five significant figures) and with
`asset_class` (BR 2.3), `funding_schedule`, `fee_schedule` and `maintenance_tiers`. Free tier history was not found:
today's tiers applied to the past are labelled `assumed`.

### 2.5 A8, off-exchange settlement: the unresearched row, closed

What it is: collateral stays with a custodian and is mirrored to a venue sub-account; profit and loss settles
periodically.
- Binance MirrorX (Ceffu): VIP and institutional clients after a business check, corporate customers only, mirrored
  1:1 to a `3rd-Party Custodian` sub-account, settled at T+1 [page, post of 2023]. Current terms not verified.
- Copper ClearLoop: on Bitget a configurable four-hour cycle [page, 2026-12-22]. Exchange lists that name OKX, Bybit
  and Deribit are from 2024 [S]; I found no Binance entry. Eligibility: could not verify (product page 404).
- Bybit theft of February 2025: Copper claims that over 1.6 bn USD of delegated balances was protected [page, vendor].
  No independent audit found.
- What is left: gains not yet settled stay owed by the venue; the custodian can fail too; keeping assets
  apart does not settle who can enforce a claim [page].

**Decision.** No connector: I found no such service open to a personal account. Build a pure `counterparty` module:

    E_v = max(0, equity held at v)                          direct custody
    E_v = max(0, P&L accrued at v since the last settlement)   off-exchange; collateral counts for the custodian
    loss(v frozen) = (1 - recovery) E_v, and every open position at v disappears from the hedge

Limits: `E_v / total <= cap_v`; report the largest single-venue loss and the naked exposure left behind. Wallet
balances (KY) form their own bucket with contract risk. No withdraw or transfer method exists (CX), so the module can
only *advise* a sweep.

**Transfer status (PD open point 8).** A `transfers_open` table can be recorded but not rebuilt. Without a key today
[P]: Bitget returns `withdrawable` and `rechargeable` per chain; Kraken `Assets` and Coinbase `currencies` return an
asset status; Bybit and OKX demand a key; Binance answered 400. History exists nowhere we looked, so PD's two events
stay hand-made rows.

### 2.6 Data and licences

- **9.** Yahoo feeds MR's ES, NQ, GC, DXY in v1; MD and OC say its terms bar scripts. **Decision:** not shipped as
  default. `yahoo` opt-in only if the author accepts.
- **10.** FRED in MR (SOFR, DFII10) against OC (no caching). **Decision:** NY Fed SOFR, Treasury real yields, ECB FX.
  FRED is never persisted.
- **11.** Coin Metrics as committed seed: MD "candidate"; IX, XS, OC no. **Decision:** never commit; local store, off
  until the author accepts CC BY-NC.
- **12.** Coin Metrics lag: 6 h (OC), 1 day (IX), up to 229 h observed (XS). **Decision:** history `period_end + 6 h`,
  tested again at 1 and 10 days; live `first_seen_at`.
- **13.** DefiLlama snapshots in v1 (XS) against no-copy terms (OC, DF, BR). **Decision:** not in v1; if accepted,
  fetch at run time, no store.
- **14.** Coinbase left out (MD) but used for USDT/USD (PD), prices (KY), jumps (VT), study 22 (BR). **Decision:**
  Bitstamp and Kraken USDT/USD (both answered, 0.9988 [P]); Bitstamp bars as the second venue.
- **15.** Real seed data: MD "only Coin Metrics". **Decision:** Treasury, CFTC, BLS, ECB (cite it), Open Crypto
  Pricing (CC BY 4.0), plus synthetic.
- **16.** Past option chains: FV "none free"; MD finds Tardis month starts from 2019-04. **Decision:** they exist: use
  to test surfaces, not for a daily backtest.
- **17.** Deribit late block prints: 2026-10-30 (FV, a headline) or 2026-11-10 (MD, changelog). **Decision:**
  2026-11-10.
- **18.** Deribit liquidations (PD) and option trades (FV) rest on `history.deribit.com`, which will be switched off
  (MD). **Decision:** back up first, if its terms allow.
- **19.** Class filter: PD `contractType`; BR, verified, `underlyingType`. **Decision:** `underlyingType == "COIN"`
  minus own stable and wrapped list; unknown raises.
- **20.** Outlier rule needs a cross-venue median now (PD); reference rate is "later" (MD). **Decision:** minimal
  median in v1; the index-grade rate later.

Item 14 also settles the guard of KY: the independent price is the median of Binance (times USDT/USD), Bitstamp and
Kraken, and needs two fresh sources that agree within a set band, else the order is DENIED. Bitstamp's and Kraken's
terms were not fully read (MD 7).

### 2.7 Conventions and defaults

- **21.** Hyperliquid 2023: "gaps" (BT 2.2) or 8 h schedule (MD 2.5). **Decision:** schedule, proven below; compare
  with the dated interval.
- **22.** Funding stamps: "< 0.3 s late" (MD) against up to 24 min (BT). **Decision:** snap to the dated schedule,
  keep `ts_raw`, flag > 60 s.
- **23.** Basis: `(F/S - 1) * 365/d` (MR) against `ln(F/S)/T` (FV). **Decision:** log, `T` = seconds / (365 * 86400);
  turn SOFR (ACT/360) into the same unit.
- **24.** Variance premium in 2024+: +2.6 points (VT) against 6.6, 6.4, -3.2 by year (FV). **Decision:** not the same
  statistic, see below.
- **25.** Volatility: max of EWMA 0.94/0.97 (IX), half-life 20 (MR), log-HAR (VT), DVOL (FV). **Decision:** one module
  `vol_forecast`; index rules keep EWMA.
- **26.** Bands: 5 points (IX), 10 % relative (MR). **Decision:** both, as named rules of one scan function.
- **27.** Delisting: -50/-100 % (BT), 0/-30/-100 % (XS), haircut 1.0 (IX). **Decision:** one parameter; always report
  0, -50, -100 %.
- **28.** Liquidity window: 90 days (IX), 30 days (XS). **Decision:** parameter; index 90, cross-section 30.
- **29.** Clock: decide 00:15 UTC (MR), fill at next open = 00:00 (BT). **Decision:** see below.
- **30.** Jump model: 1,000 days, refit monthly (MR) against the paper's 3,000 days, six months (XS). **Decision:**
  MR's values; the window counts as a trial.

- **21, proven [P].** BTC funding on Hyperliquid, 2023-05-12 to 2023-07-09, 848 rows: exactly 81 intervals of 8 h, the
  last one ending 2023-06-08 00:00 UTC, then hourly, with one real 2 h hole (2023-07-02 19:00). BT's "81 gaps in May and
  June 2023" are the old schedule, so its missing-hour warning applies to the other 3 of its 84.
- **24.** FV squares daily closes; VT uses 5-minute returns; the averages also cover different windows. Decision:
  `VRP = implied - realised over the NEXT 30 days`, positive pays the seller, in variance and in points; the estimator
  (`cc_1d` or `rv_5m`) is part of the column name. Never quote a figure without its window and estimator. Both notes
  agree on the message: it has shrunk, so there is no default "sell volatility".
- **29.** A signal from the 00:00 close cannot fill at the 00:00 open when the decision is at 00:15. The panel takes an
  `exec_price` column: the first bar open at or after `decision + latency`, from hourly or 5-minute bars. With only
  daily bars the run is stamped `approx_fill` and also reported with one more bar of lag. At 00:15 on day D+1 the newest
  usable Coin Metrics row is D-1, because row D is usable only from 06:00 on.
- **Sign list for the docs.** RR25 = call minus put; imbalance in [-1, 1]; IV as a fraction in code, percent only at the
  edge; OI single-counted; taker-side flags decoded at the connector; funding positive means longs pay; 365 days.
- **Bybit funding base**: BT lists it as open; FV's table answers "position value". **CPCV**: later in MR, v1 in BT and
  XS: v1. **CUSUM**: the reference `cusum` finds breaks in returns; decay monitoring uses AI's `sharpe_cusum`.
- **Scope of venues.** CX puts Bybit, Deribit and Hyperliquid in v1.1 and adds Alpaca. The author chose Binance,
  Bybit, OKX, Hyperliquid and Deribit besides IBKR. All six are planned, but staged: Binance, OKX and an
  `experimental` IBKR adapter (fake client until a funded account exists) in M5a, the other three in M5c. **This
  staging is my proposal and needs the author's yes** (section 7, item 5). Alpaca is an optional test target only.
  IBKR, Kyber and Hyperliquid are documented exceptions to CX's "no-money environment" rule.
- **Kyber chains**: open in KY, settled by the author: Base, then Polygon (with its USDC pin, public mempool and the
  100k USD ceiling as chain metadata).
- **Stress dates** appear in BT 2.7, VT 2.4 and PD: one `stress_windows.toml`. BT's intraday highs and lows lead; VT's
  daily means hide the low that liquidates.
- **Licence statements in MM** ("not found" for Binance and Bybit archives) are superseded by MD 2.8.

### 2.8 Python floor

Latest releases on PyPI today [P]: numpy 2.5.5 and scipy 1.18.1 need 3.12; pandas 3.1.2, pyarrow 27.0.0, fastapi
0.168.4, typer 0.29.5, ib_async 3.1.0, cupy-cuda13x 14.3.0 and hftbacktest 2.4.4 need 3.11; ccxt 4.5.98 and web3 8.0.0
accept 3.10. An installer on 3.10 falls back to old lines of most of the stack, and the web stack that signs trades
would no longer get fixes. Recommendation: `>=3.11`, CI on 3.11 to 3.14. The same argument holds, weaker, against 3.11:
it ends in 2027-10 and already gets older numpy and scipy lines, so 3.12 is a fair third option. NautilusTrader (3.12)
stays an external cross-check. This changes the brief (">= 3.10"), so the author must confirm.

## 3. Coverage

Evidence: **exact** = formula or fact with a known answer; **good** = out of sample and net of cost, or several sources
agree; **mixed**; **none** = nothing found that supports the trading claim; **refuted**. Notebooks: section 5.3.

### 3.1 Row, method, evidence

| Row | Method in the package | Evidence |
|---|---|---|
| A1 | AS, GLFT eigenvector, A/k calibration, imbalance, OFI, markouts | exact as a model; no retail profit shown |
| A2 | LVR for v2 and ranges, fee break-even; no private order flow | exact; the barrier claim is only inferred |
| A3 | dated funding rules, return on capital, AR(3) forecast, margin | exact accounting; carry mixed, shrinking |
| A4 | Black-76, SVI/SSVI, model-free variance, VRP report, calendars | exact pricing; premium mixed; calendars none |
| A5 | ridge, logistic; LightGBM as an extra; fill replay as a range | mixed; RL none, left out |
| A6 | cross-section sorts, residual reversion, exposure by regime | momentum mixed; HMM trend/reversion switch none |
| A7 | exchange flows and stablecoin supply as vintaged series | none at 1 to 7 days; hours only, tiny R2 |
| A8 | exposure per counterparty, frozen-venue stress, wallet bucket | risk confirmed; off-exchange custody unusable |
| B1 | cap power 1, 0.5, 0; tiered caps; staking total return for ETH | exact; the square root is no index standard |
| B2 | `E_t = min(E_max, target/vol)`, lag 1, max of two EWMAs, band | exact control; no Sharpe gain found |
| B3 | inverse vol, ERC on a shrunk covariance; HRP optional | exact weights; no rule wins in crypto |
| B4 | momentum, size, low vol, carry, OI as measured spreads | 1 of 43 survives Holm, gross; size refuted |
| B5 | point-in-time eligibility, class filter, volume rank, buffer | confirmed; the 1m MDVT is not CoinDesk's |
| C1 | as-of public series; Gram-Schmidt or rolling PCA factors | equity beta good; rates, gold, dollar weak |
| C2 | Kalman betas, elapsed time, OU as a **state**, LR gate | mixed; half-life filter refuted as a test |
| C3 | CME against offshore carry, COT context, transfer events | gap refuted since 2026-05-29; IV spread none |
| C4 | multi-horizon trend, vol target, gate `g` with lambda = 0 | trend mixed to good; macro gate none |
| C5 | extreme carry reduces longs | extreme side mixed; other two readings none |
| C6 | connectedness as a notebook; unsigned gamma as a diagnostic | descriptive only; dealer sign unobservable |
| C7 | jump model by default, filtered HMM as baseline, both on trailing fits | mixed, mostly equities |
| C8 | trend book first; MR book behind its gate; planner, band, risk | design sound; no evidence for the whole |
| C9 | `as_of`, calendars, vintages, CPCV, DSR, dated specs | confirmed |
| D1 | realised measures, log-HAR + weekend + DVOL, FHS, filtered EVT, FZ0 | good for one-day volatility |
| D2 | PILS, IPES, IS bounds, Hayashi-Yoshida; premium legs | exact; leadership depends on clocks |
| D3 | single-count OI, liquidations with a completeness label | mixed; no early warning per event |
| D4 | outage, unit, outlier and duplicate flags; no "wash" percentage | exact fixtures |
| D5 | event-study engine, AMM P&L, lending loop, vault reader | exact maths; unlock effect open for new tokens |
| D6 | Fear and Greed, page views; provenance guard `known_from` | none as a signal; look-ahead confirmed |
| D7 | triple barrier, meta labels, capped Kelly, decay monitor | exact; meta-labelling mixed |
| D8 | study protocol, one ranked list | see 5.3 |

In the notes' vocabulary: exact and good = confirmed; mixed = partly; none = unverifiable; refuted = wrong. The verdict
per claim, with its source, is in the claims table of each note named in 3.2.

### 3.2 Row, module, data, notebook, milestone, source

Free: Y yes, L yes but local only by licence, N not free or not clean.

| Row | Module | Data (free?) | Nb | M | Source |
|---|---|---|---|---|---|
| A1 | `mm`, `microstructure`, `simulator` | Binance trades (L), Bybit L2 files (L), synthetic | 16 | M6 | MM |
| A2 | `defi.lvr`, `defi.amm` | prices (L), pool state from an archive node (Y) | 17 | M6, M7 | MM, DF |
| A3 | `funding`, `ledger`, `carry`, `margin` | funding of three venues (L), T-bill (Y) | 5, 6 | M2, M3 | FV, BR |
| A4 | `options`, `surface`, `variance` | own chain recorder (L), DVOL (L) | 18, 19 | M6 | FV, VT |
| A5 | `ml`, `microstructure` | as A1 | none | M6 | MM, XS |
| A6 | `characteristics`, `sorts`, `statarb` | klines (L), Open Crypto Pricing (Y) | 4, 20 | M3, M8 | XS |
| A7 | `providers.coinmetrics`, `vintages` | L, author's consent needed | none | M8 | OC, XS |
| A8 | `counterparty`, `stress` | own balances | 14 | M4 | 2.5 |
| B1 | `index` | caps (L, consent); ETH staking share rate on chain (Y) | 9 | M3 | IX, DF |
| B2 | `vol_forecast`, `overlay` | klines (L) | 8, 10 | M3 | IX, VT |
| B3 | `portfolio` | klines (L) | 9 | M3 | IX |
| B4 | `characteristics`, `sorts`, `influence` | klines (L); value and supply N | 4, 23 | M3 | XS, BR |
| B5 | `universe`, `index` | archive listing, `exchangeInfo` (L) | 4, 9 | M1, M3 | IX, BR |
| C1 | `exogenous`, `providers.public` | Treasury, NY Fed, ECB, CFTC (Y); ES, NQ, gold, MOVE N | 21 | M1, M8 | OC, MR |
| C2 | `kalman`, `ou` | synthetic; ES through IBKR or a file (N) | 21 | M8 | MR |
| C3 | `carry`, `exogenous.cot` | CFTC (Y); CME curve and ETF flows N | none | M8 | MR, OC |
| C4 | `signals.trend`, `gate` | klines (L), Treasury (Y) | 7, 22 | M3, M8 | MR, 6.1 |
| C5 | `carry` | offshore futures (L); CME curve N | none | M8 | FV, MR |
| C6 | `connectedness`, `surface` | option chain recorder (L) | none | M8 | MR, FV |
| C7 | `regime` | klines (L) | 20 | M8 | MR, XS |
| C8 | `planner`, `brokers.risk_gate`, `services` | none | 7, 14 | M4, M8 | MR, BT |
| C9 | `asof`, `calendars`, `validation`, `vintages` | none | 3 | M1, M2 | OC, XS, BT |
| D1 | `realized`, `vol_forecast`, `forecast_eval`, `risk_models` | 5-minute klines, DVOL (L) | 10, 11 | M3 | VT |
| D2 | `price_discovery`, `premia`, `leadlag` | trades, FX (mixed) | 12, 27 | M3, M8 | PD |
| D3 | `leverage`, `liquidations` | Binance `metrics` (L), Deribit tape (L), own streams | 28 | M1, M8 | PD |
| D4 | `quality` | klines (L) | 1 | M1 | PD, MD |
| D5 | `events`, `defi` | venue notices, archive node (Y) | 24, 25 | M7 | DF |
| D6 | `attention`, `provenance` | Fear and Greed, Wikipedia (Y) | none | M8 | AI |
| D7 | `labels`, `sizing`, `monitor` | returns | 26 | M4, M8 | AI |

### 3.3 What stays uncovered

- **No clean free source**: CME curve history, ES, NQ, gold, MOVE; ETF flows; unlocks; free float; daily option chains
  with bid and ask before our own recorder; history of maintenance tiers. All enter through `csv` or a user's own feed.
- **No evidence found**: moderate contango and backwardation (C5), macro gate (C4), HMM switch (A6), lending
  utilisation and tracked wallets (A7), cap over fees and supply inflation (B4), dealer gamma (C6), RL (A5).
- **Not estimated**: betas to AUDJPY, USDJPY, 2Y, MOVE and VIX (C1).
- **Trend factor (B4, "later" in XS)**: attach the audit BR found. After corrections its Sharpe falls from 2.08 to
  0.01, or to 1.21 when one coin is excluded (one preprint, BR 2.3).
- **Staking total return (B1)**: closer than IX assumes. DF 2.2 reads the wstETH share rate from an archive node back to
  2023-03, so an ETH leg is free. Nothing equal was found for SOL and others: ship ETH only.
- **Loose ends of the brief**: "IBKR and others" is covered, but every real IBKR session, paper included, needs a
  funded account (CX), so its connector stays `experimental` until the author runs it.

## 4. Module map against `commodities_quant`

Basis: **c** = a note read the code; **s** = only architecture.md and my line scan for
`252`, `365.25`, `base_date` and date-only types [P]. "As is" still means a copy, a renamed package and its tests.

### 4.1 Port as is

| Module | Basis | Remark |
|---|---|---|
| `errors`, `backend`, `special`, `_ui` | s | device variable renamed |
| `stats`, `unitroot`, `cointegration` | s | `kalman_hedge` stays for pairs; C2 needs a new kernel |
| `seasonality`, `units` | s | `units` serves the CME and B3 contracts only |
| `vintages` | s | feeds `as_of`, which adds `available_at` around it |

### 4.2 Port with changes

- `config`, `instruments`, `contracts`: *Basis* s; *Change* 24/7 products; dated specs (2.4); seconds in expiry;
  inverse contracts.
- `calendars`, `rolls`, `continuous`, `carry`: *Basis* s; *Change* intraday stamps, dated session masks; for CME, B3,
  dated futures.
- `models`, `storage`, `fetch`: *Basis* s; *Change* `base_date` to the MD tables and 2.3 columns; partition by venue
  and month.
- `providers/base`, `registry`, `csv_drop`, `b3`: *Basis* s; *Change* protocol per data type (4.4); licence flags;
  `traded` flag for B3.
- `panel`, `backtest`, `performance`, `sweep`: *Basis* c (`sweep`: s); *Change* equity recursion, event rows,
  listed/tradable/has_data, 365 (BT 2.1).
- `execution`: *Basis* c; *Change* keep liquidity cost and `fx_adjust`; drop `limit_locked`; pluggable impact.
- `portfolio`: *Basis* c; *Change* no `TRADING_DAYS`; maintenance margin; band by scan.
- `validation`: *Basis* c; *Change* `periods` argument, block floor of a day, **CPCV** added.
- `options`, `option_models`, `surface`: *Basis* c; *Change* FV 11: seconds, coin premium, as-of forwards; no
  Bachelier, BAW, tree.
- `risk_models`: *Basis* c; *Change* filter behind any variance path, ES tests, FZ0, crypto stress dates (VT 2.4).
- `risk`: *Basis* s; *Change* factors per asset, inverse P&L, currency to USD.
- `leadlag`: *Basis* c; *Change* Hayashi-Yoshida in clock time, chunked (PD).
- `universe`: *Basis* c; *Change* class filter, rename map, spells from archive listings.
- `regime`, `ml`, `exogenous`: *Basis* c (`exogenous`: s); *Change* jump model beside HMM; `cusum` only for breaks;
  252 out of `ml`; two COT cadences.
- `signals/*`: *Basis* s; *Change* windows as durations; new horizons; `seasonal` last.
- `services`, `cli`, `api`: *Basis* s; *Change* grow per milestone; the API never sends a live order.

### 4.3 Do not port now

`curve_seasonality`, `deseasonalize`, `backfill`, `curves`, `spreads` (delivery-month logic; a perpetual has none; the
B3 study needs only `contracts` and `rolls`), `b3_mirror`, `providers/yahoo` (author decision 6).

### 4.4 New

- Data: `asof`, `quality`, `recorder`, `providers/` with `binance`, `bybit`, `deribit`, `hyperliquid`,
  `bitstamp`, `kraken` (USDT/USD and spot reference only), `okx`, `coinmetrics` (opt-in), `public` (Treasury, NY Fed,
  ECB, CFTC, event calendar), `synthetic`. For notebooks 12 and 13, local only until their terms are read: `b3`,
  `mercadobitcoin`, `upbit`, `bcb` (FX).
- Accounting: `ledger`, `funding`, `margin`, `stress`, `counterparty`, `simulator`.
- Research: `realized`, `vol_forecast`, `forecast_eval`, `index`, `characteristics`, `sorts`, `influence`, `study`,
  `premia`, `overlay`.
- Execution: `brokers/{base,journal,risk_gate,reconcile,sim,ccxt,ibkr,kyber}`, `planner`, `schedule`, `tca`,
  `monitor`.
- Self-custody: `chains` (Base, Polygon as TOML), `txguard`, `signing_page`.
- Later, markets: `microstructure`, `mm`, `defi/{amm,lvr,lending}`, `events`, `price_discovery`, `variance`.
- Later, signals and monitoring: `kalman`, `ou`, `gate`, `labels`, `sizing`, `liquidations`, `leverage`,
  `attention`, `connectedness`, `statarb`, `provenance`.

**Registries, so that adding a provider never touches the core (author decision).** Small protocols by capability, not
one large class: `BarSource`, `FundingSource`, `OpenInterestSource`, `OptionChainSource`, `SeriesSource`,
`InstrumentSource`; `Broker`; `Chain`; `SwapQuoter` (Kyber is the first). A provider registers a name, its
capabilities and its licence record `{storage: allowed|local|none, redistribute, allow_ml, allow_index, commercial}`.
Services enforce the record; a missing field means "no".

## 5. Recommendation

### 5.1 Scope cut

- **v1 (releases 0.1 and 0.2)**: foundations, recorders, data, ledger, validation, trend, carry, volatility, index,
  order safety, paper trading; Binance, OKX and an experimental IBKR adapter; Kyber on Base and then Polygon.
- **Later (0.3 and 0.4)**: Deribit options, market making and LVR, events and DeFi, exogenous mean reversion, regimes,
  labels, price discovery; adapters for Bybit, Deribit and Hyperliquid.
- **Leave out, agreed by all notes that touch them**: live market making, CEX-DEX arbitrage and private flow; RL and
  deep nets; LLM agents; CME gap; signed dealer gamma; copy-trading; unlock calendar as a product; wash-trading
  percentage; tax lots; multi-venue margin engine; prediction-market connectors; any transfer or withdraw call.

### 5.2 Milestones

- **M0**: skeleton, conventions 2.3 and 2.4, synthetic world, CI on Windows and Linux, `recorder`. *Needs*: decisions
  1, 2, 3, 10. *Done when*: recorder writes 7 days without a hole.
- **M1**: providers, storage, `as_of`, calendars, quality, universe. *Needs*: M0. *Done when*: PD fixtures pass; test
  6.2.8 (Binance disabled) names what is lost for each dataset.
- **M2**: ledger with a minimal event replay, funding, margin, panel engine, validation with CPCV, `study` protocol.
  *Needs*: M1. *Done when*: panel equals event replay to 1e-12 on linear legs; notebooks 2 to 5.
- **M3**: trend, carry, vol forecast, index, tail risk, factors. *Needs*: M2. *Done when*: notebooks 6 to 11 and 23;
  **release 0.1**.
- **M4**: broker protocol, journal, risk gate, reconciliation, full simulator and paper, `counterparty`, stop limits.
  *Needs*: M2. *Done when*: fault injection passes; notebook 14.
- **M5a**: ccxt Binance (testnet) and OKX (demo); IBKR adapter against a fake client, `experimental`. *Needs*: M4.
  *Done when*: golden payloads; one order cycle each on Binance and OKX.
- **M5b**: Kyber: guard and paper, then page, then a small live trade on Base, then Polygon. *Needs*: M4,
  decisions 7, 8. *Done when*: KY section 9 tests; **release 0.2**. If Kyber does not consent, 0.2 ships without this
  adapter; the `SwapQuoter` interface stays.
- **M5c**: Bybit, Deribit, then Hyperliquid. *Needs*: M5a. *Done when*: quirk record and golden test per venue.
- **M6**: options and variance; quoting models, LVR, queue replay. *Needs*: M1, M3, recorder data. *Done when*: FV 14,
  MM 5; **release 0.3**.
- **M7**: event-study engine, AMM and lending, venue notices. *Needs*: M2. *Done when*: closed-form rejection rates
  reproduced.
- **M8**: Kalman and OU, regimes, gate, labels, decay monitor, price discovery. *Needs*: M3, M6. *Done when*: planted
  worlds accepted and rejected; **0.4**.

- M3 and M4 are independent after M2 and can run in parallel. CLI, HTTP routes and docs ship with each milestone.
- **Gate for any real order, on any venue**: M4 complete, replay test green, `monitor.stop_limits` and `live_vs_sim`
  running, limits typed in by the author. AI plans the monitor with bet design; its two live checks move up to M4.
- **Recorder, in order of loss per day**: (1) Deribit option chain, live; (2) Binance `exchangeInfo`, `fundingInfo` and
  leverage tiers, daily; (3) liquidation streams of Binance, Bybit and OKX; (4) transfer status and system status;
  (5) on-chain vintages, if accepted. Back-fill once: Deribit trades since 2024-11-21, B3 daily files.
- **B3 files are already on disk but fragile [P].** The five sessions from 2025-06-10 to 2025-06-16 sit in
  `data/vendor/b3/`, which git ignores; `2025-06-05` has zero bytes. They prove the contract change: BITM25 gives 0.1000
  on 13 June and 0.0100 on 16 June. Keep a second copy; commit only the few fixture rows, once B3's terms are read (no
  note did).

### 5.3 One list of notebooks, merged from five

`From` names the note and its study number; where two notes propose the same study, one runs.

| Nb | Question | From | M |
|---|---|---|---|
| 1 | What do the raw data hide? Outages, units, bad prints | PD 2.4 | M1 |
| 2 | Does the panel equal the event ledger, funding included? | BT 2.2 | M2 |
| 3 | How good is the best of N on noise? | BR 5 | M2 |
| 4 | How much of momentum is the universe? | BR 1 = PD S6 | M2 |
| 5 | How much capital does a hedge need? | BR 3 | M2 |
| 6 | Does carry still beat a T-bill? | BR 2, FV open point 3 | M3 |
| 7 | Does trend pay after 2021? | BR 6 | M3 |
| 8 | Volatility target: booster or seat belt? | BR 17 | M3 |
| 9 | Index formula or coin list? | BR 24 | M3 |
| 10 | What forecasts volatility, and when does implied win? | VT S1, S2 = BR 11 | M3 |
| 11 | Which VaR survives crypto? | VT S4 = BR 13 | M3 |
| 12 | Is the BRL premium a bitcoin or a dollar premium? | PD S3 = BR 20 | M3 |
| 13 | Is the B3 bitcoin future fair in dollars? (needs 12) | BR 8 | M3 |
| 14 | Tour: life of an order, faults, a frozen venue | CX, 2.5 | M4 |
| 15 | Tour: quote, guard and paper swap from a wallet | KY | M5b |
| 16 | Which fill assumption makes a maker profitable? | BR 9, 19 | M6 |
| 17 | Are LPs paid for the variance they sell? | DF S4 | M7 |
| 18 | Tour: chain, smile, model-free variance against DVOL | FV 8 | M6 |
| 19 | Is the variance premium still there? (replication) | BR 12 | M6 |
| 20 | How much regime performance is look-ahead? | BR 10 | M8 |
| 21 | How often does a residual look mean-reverting by chance? | BR 15 | M8 |
| 22 | Does a macro gate help, or any slow gate? | BR 14 | M8 |
| 23 | Does one coin make the factor? | BR 4 | M3 |
| 24 | How many "significant" events does clustering make? | DF S7 | M7 |
| 25 | What is left after a delisting notice? | DF S1 | M7 |
| 26 | How long until you know a strategy has died? | AI 3 | M8 |
| 27 | At which time scale does the perp lead? | PD S1 | M8 |
| 28 | How much do liquidation feeds hide? | PD S2 | M8 |

**First eight**: 3, 4, 5, 6, 7, 8, 10, 1. This differs from BR's list, which has regimes, fills and B3: the first two
need later milestones. Notebooks 12 and 13 have the best new stories, but they wait for the terms of Mercado Bitcoin,
Upbit and B3, so they are in M3 without blocking the release. All others in the notes are backlog. Pilot samples are
burnt: label those studies replications (BR 2.7).

## 6. Tests with a known answer

The notes hold tests for nearly every method (BT 5, CX 5, KY 9, MD 5, IX 5, MR 5, OC 5, FV 14, MM 5, XS 5, VT 4, PD 4,
DF 4, AI 4, BR 4). This section adds what was missing.

### 6.1 New values, computed today [P]

- Connectedness (C6): generalised decomposition, rows scaled to sum 1: *Input* VAR(1), `A = [[.5, .3], [0, .5]]`,
  `Omega = I`, horizon 2; *Expected* row 1 = (0.932836, 0.067164), row 2 = (0, 1); total 3.3582 %.
- same, horizon 10: *Input* same; *Expected* row 1 = (0.833359, 0.166641); total 8.3321 %.
- same, no dynamics: *Input* `A = 0`, correlation 0.5; *Expected* rows (0.8, 0.2) and (0.2, 0.8); total 20 %.
- Funding forecast (A3): *Input* AR(1) with coefficient `phi`; *Expected* R2 against no-change = `(1 - phi)/2`: 0.25
  at 0.5, 0.05 at 0.9.

The second value by hand: `0.3^2 / (1 + 0.5^2 + 0.3^2) = 0.09/1.34`. On 200,000 simulated steps the fitted VAR gave
0.165 for horizon 10. "Horizon H" sums the steps 0 to H-1: state it, since packages differ.

**Planted trend and macro gate (C4), which MR 5.2 lists as not prototyped.** World: 2,920 days, volatility 3.5 % a day,
drift +-0.4 % a day; `z` is AR(1) with 0.99 and unit variance; signal = MR's long-only mean of tanh over 14, 28, 56,
112 days; gate `1/(1 + exp(-3 z))`; Sharpe before costs, first 200 days dropped. The gate is accepted if its Sharpe gain
exceeds the 95th percentile of 200 circular shifts of itself. 400 worlds each:

| World | Mean Sharpe, no gate (sd) | Gate accepted | Mean gain |
|---|---|---|---|
| No drift | -0.05 (0.36) | - | - |
| Drift flips at random, mean 90 days | 0.58 (0.42) | - | - |
| A: the sign of the drift is the sign of `z` | 0.58 (0.47) | **81 %** | +0.33 |
| B: drift flips at random, `z` irrelevant | 0.58 (0.42) | **6.5 %** | -0.12 |

So the placebo has about its nominal size (the standard error at 5 % is 1.1 points) and useful power only when the
macro state *is* the trend: a weaker real effect will be missed in eight years. Test bounds: A above 70 %, B below 10 %.

### 6.2 Cross-module tests that no single note owns

1. **Counterparty.** Long 1 spot at venue A bought at 100, short 1 perp at venue B with 25 of cash; price goes to 120.
   Then `E_A = 120`, `E_B = 5`, total 125. Freeze A with recovery 0: 5 is left, with a naked short of 1 unit. The same
   book with A off-exchange and settled: `E_A = 0`, custodian 120.
2. **Broker replay.** Random orders, fills and account events: replay from empty equals balances and positions. Drop one
   funding event: the run halts with `unexplained`, it does not absorb the difference.
3. **As-of.** A row with `available_at` one second after the decision is invisible; two vintages of one period return
   the older one between their stamps; a row older than `max_age` is NaN.
4. **Clock.** A signal that knows the 00:00 to 00:15 return must earn nothing in the panel with a 00:15 decision.
5. **Dated funding.** Hyperliquid BTC, 2023-05-12 to 2023-07-09: 81 intervals of 8 h, one hole of 2 h, nothing else.
6. **Dated size.** BITM25: `NtlFinVol / (contracts * average price)` = 0.1 on 2025-06-13 and 0.01 on 2025-06-16. ETRM25
   and SOLM25 on 2025-06-16: 1.3730 and 27.4601, ratio 20.000 (BR's test T2 on a second date) [P].
7. **Licence.** A provider without `allow_ml` raises when `ml` asks for it; the API refuses rows with
   `redistribute = false`; a provider without a licence record cannot register.
8. **Second source.** Each v1 dataset builds with Binance disabled; the report names what is lost.

### 6.3 Still without a known answer

The full MetaMask flow (needs the author at the PC); IBKR paper with crypto (needs a funded account); real venue
behaviour on duplicate ids; queue replay (true fills are never seen, so results are a range).

## 7. Decisions only the author can take

**Before the design text**

1. Personal or commercial use? It decides Coin Metrics (BY-NC), DefiLlama and several exchange terms.
2. Python floor: `>=3.11` (recommended), 3.12, or keep 3.10?
3. Where does the recorder run? It must be always on, in a place from which Binance, Bybit and Deribit answer.
4. Own event simulator (recommended by BT) or NautilusTrader as the engine?
5. Venue order: Binance, OKX, experimental IBKR and Kyber first; Bybit, Deribit and Hyperliquid after release 0.2. Is
   that acceptable, or must one of the last three come earlier?

**Before a milestone**

6. Yahoo as an opt-in for ES, NQ, gold (used by the sister project), or only IBKR and user files? (M1, M8)
7. Will you write to KyberSwap for consent? Its terms bar third-party apps and automated access without it, paper
   quotes included (KY 2.6). (before M5b)
8. Limits for the first real trades: per order, per day, per venue, total cost budget. No defaults are proposed. (M5)
9. Local use of Coin Metrics, and of DefiLlama at run time: accept their terms? Without Coin Metrics there is no
   survivorship-free cap index; notebook 9 then uses volume-ranked and equal weights only. (M3)
10. Deribit back-fill of two years of trades: accept the load and its terms? (M0)
11. An IBKR account with funds, and are CME crypto futures open to you there? (M5a)
12. Venue access by residence: a legal question that no note answers. (M5)
13. Is Alpaca acceptable as a throw-away test target? (M5a, optional)
14. B3 fixtures: may a few rows be committed? The Brazilian rules on stablecoin tax also decide a cost line of
    notebook 12. (M1, M3)
15. Paid data, if any: CME curve, option chains, unlocks. The design assumes none.

## 8. Sources

Read for this file: the 15 research notes above with their verification sections, `requirements-from-gemini`,
`scope-beyond-gemini`, and `README.md`, `docs/architecture.md`, `docs/future_features.md` of `commodities_quant`. Claims
cited by note code rest on that note, not on a new check.

- <https://www.binance.com/en/blog/vip/keep-your-institutional-assets-in-thirdparty-custody-when-trading-on-binance-with-mirrorx-7578047330993855911>:
  MirrorX eligibility, 1:1, T+1 [page].
- <https://crypto.news/how-off-exchange-settlement-works-in-crypto/> (2026-12-22): residual risks, ClearLoop cycle on
  Bitget [page].
- <https://copper.co/insights/research/clearloop-performance-during-the-bybit-incident>: vendor claim, 1.6 bn USD
  [page].
- `api.hyperliquid.xyz/info`, `fundingHistory` BTC: 8 h schedule to 2023-06-08 [P].
- `pypi.org/pypi/<name>/json`; `peps.python.org/api/release-cycle.json`: Python floors; end of life of 3.10 [P].
- `api.bitget.com/api/v2/spot/public/coins`, `api.kraken.com/0/public/Assets`, `api.exchange.coinbase.com/currencies`:
  keyless transfer or asset status [P].
- `www.bitstamp.net/api/v2/ticker/usdtusd`, `api.kraken.com/0/public/Ticker`: USDT/USD without Coinbase [P].
- ccxt 4.5.98, installed copy, `has` flags: account-event support declared per venue [P].
- `data/vendor/b3/*.csv` (local copies): contract size change [P].

Search snippets only: ClearLoop exchange lists. Not reachable: `copper.co/products/clearloop` (404) and a client's
account of the Bybit event (403), which is therefore not used.

Probe scripts (temporary): `C:/Users/process/AppData/Local/Temp/claude/s/923027978054/scratchpad/synth/scripts/`.

## 9. Open points

1. ccxt `has` flags are declarations. Whether each venue returns funding, liquidation and ADL records to a real account
   is untested, and Deribit's funding may only show up in its transaction log.
2. Current terms and eligibility of off-exchange settlement in 2026: ask the providers. It matters only if the author
   trades through a company.
3. Nobody checked the terms of B3 daily files, Upbit, Mercado Bitcoin, venue notices, or Kraken's API. Their data stays
   local until then.
4. The hub risk is named, not solved: Bybit lacks bars of closed contracts and Hyperliquid serves only the last 5,000
   bars, so a universe without survivorship bias depends on Binance's archive. Back up the parts the studies use.
5. The simulations in 6.1 use one parameter set and no costs. They test the code, not the market.
6. The line scan of 4.1 finds calendar constants, not other hidden daily assumptions. Read each file when copying it.
7. No effort estimates are given: no note measured any.

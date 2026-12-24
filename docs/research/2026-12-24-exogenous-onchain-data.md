# Free exogenous and on-chain data: what works, when it is known, what may be stored

Rows: A7, C1, C3 and C5 (data side), C9. Probed without a key on 2026-12-24 from this machine.
**[call]** = seen in a response today; **[page]** = read on the source page; **[snippet]** = search result only.
Lags marked [call] are one-day samples unless a size is given. Terms are quoted; this is not legal advice.

## 1. Verdict
- Clean, keyless and storable: Treasury (nominal, real), NY Fed (SOFR), ECB (FX, synthetic DXY), CFTC (COT), BLS, BEA,
  FOMC.
- FRED forbids caching and software training use; its HY spread keeps 3 years. Yahoo and CME terms bar scripts.
- COT is semiweekly since 2026-12-16, and CME crypto trades 24/7 since 2026-05-29: fixed lags and the gap signal break.
- Exchange flows are free (BTC, ETH) but **values were rewritten in April 2026**: 21 % of daily BTC netflow signs
  changed, 7.5 % on the days with above-median flow. Today's flows agree with the exchange supply; the old
  file did not.
- No clean free source: token unlocks, ETF flows, a historical CME curve, MOVE, gold, NQ / ES.
- On-chain adapters (Coin Metrics, DefiLlama) are conditional on the owner's reading of non-commercial, no-copy terms.

- Deribit's public open interest is 8 hours old since 2026-11-10 (see the market-data file): it affects C3 and C6.

## 2. Findings

### 2.1 Point-in-time rule (all series)
Each row carries `period_start`, `period_end`, `usable_at` (UTC) and `retrieved_at`.

    usable_at(obs) = release_timestamp(obs) + safety            # explicit release table first, rule second
    x(t)           = value of the latest period among rows with usable_at <= t
    stale(t)       = t - usable_at(selected row) > max_age      -> NaN, never a forward fill beyond max_age

- Release rules are written in the source's local zone (`America/New_York`, `Europe/Berlin`) and converted per date.
  15:30 ET is 20:30 UTC in winter and 19:30 UTC in summer; a fixed UTC hour is wrong for half the year.
- If a series is restated, `usable_at` protects the timing but not the value. Only an archive of vintages does.
- Daily crypto bars close at 00:00 UTC. US data of day D released after 00:00 UTC of D+1 enters the bar that closes on
  D+2.

### 2.2 Rates and credit
| Series | Endpoint tested | Depth [call] | Known at |
|---|---|---|---|
| Nominal par curve, 1M to 30Y | Treasury CSV (a) | 1990-01-02 | same day; file stamped 15:48 ET for 12-23 [call] |
| Real par curve, 5Y to 30Y | Treasury CSV (b) | 2003-01-02 | same day, same stamp [call] |
| SOFR | `markets.newyorkfed.org/api/rates/secured/sofr/...` | 2018-04-02 | next business day ~08:00 ET [page] |
| DGS2, DGS10, DFII5, DFII10 | FRED CSV (c) | 1976, 1962, 2003, 2003 | next business day ~16:16 ET [call] |
| T5YIE, T10YIE, T10Y2Y | FRED CSV | 2003, 2003, 1976 | same day ~17:03 ET [call] |
| HY OAS `BAMLH0A0HYM2` | FRED CSV | **2023-12-26 only** | next business day ~10:52 ET [call] |
| BAA10Y | FRED CSV | 1986-01-02 | next business day ~17:03 ET [call] |
| GZ spread and excess bond premium | Fed `ebp_csv.csv` | 1973-01, monthly | Nov value in a file stamped 12-11 [call] |

(a) `home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/<YYYY>/all`
`?type=daily_treasury_yield_curve&field_tdr_date_value=<YYYY>&page&_format=csv`; (b) same with
`daily_treasury_real_yield_curve`; one file per year; newest row first; dates are MM/DD/YYYY.
(c) `fred.stlouisfed.org/graph/fredgraph.csv?id=<ID>`; holidays are blank cells, not missing rows.

- **Treasury beats FRED by one business day** for the same number: on 12-23 the Treasury file already had 12-23, while
  DGS10 and the Fed's H.15 ended on 12-22. A backtest that uses DGS10 at its observation date looks ahead by a day.
- Quotes behind the Treasury curve are bid-side, taken around 15:30 ET, not transactions. The method changed on
  2021-12-06 (Hermite to monotone convex spline). Expect new columns: 4M starts 2022-10-19, 1.5M starts 2025-02-18
  [page].
- SOFR may be revised the same day at ~14:30 ET if the change exceeds 1 bp [page]. Use `usable_at` = 14:35 ET for a
  strict series, or 08:05 ET with that small risk.
- SOFR carry over calendar days d_i with rates r_i: `R = prod(1 + r_i * d_i / 360) - 1` (Act/360; the prior business
  day's rate covers weekends) [page, in words; the page shows the formulas as images].
- HY OAS: the series notes say "Starting in April 2026, this series will only include 3 years of observations" [page].
- Do not build on the Fed's Data Download Program: removal is announced for 2027-07-01 [page, H.15].

### 2.3 FRED: CSV versus API, and ALFRED
- API without a key: HTTP 400 "api_key is not set" [call]. CSV without a key: 200 for every id tried [call].
- **Silent look-ahead:** `fredgraph.csv?id=CPIAUCSL&vintage_date=2024-06-15` ignores the parameter and returns data to
  2026-11. `alfred.stlouisfed.org/graph/alfredgraph.csv` with the same query honours it, ends at 2024-05 and names the
  column `CPIAUCSL_20240615` [call]. Several vintages work with comma lists. Assert the column suffix.
- With a key, `series/observations` takes `realtime_start`, `realtime_end` and `vintage_dates` [page]; not called.
- Terms [page]: prohibited to "Store, cache, or archive any portion of the FRED Services or FRED Content" or to
  "incorporate any FRED Content in any database"; no use "in connection with the development or training of any software
  program or system or machine learning"; commercial use needs consent, with an exception for some copyright labels.
- Yields, spreads and slope come from Treasury with the same values, so FRED is needed only for HY OAS and BAA10Y.

### 2.4 FX and the dollar
- ECB: `data-api.ecb.europa.eu/service/data/EXR/D.USD+JPY+GBP+CAD+SEK+CHF+AUD.EUR.SP00.A?format=csvdata` [call]. First
  observation 1999-01-04 for AUD. Fixing around 14:10 CET, published around 16:00 CET on TARGET days [page]. Free use if
  reproduced accurately and the ECB is cited [page].
- Python's urllib failed certificate verification on ecb.europa.eu here, while curl (Windows store) succeeded. Use the
  OS trust store or a current CA bundle. Never disable verification.
- Crosses, with E_c = units of c per EUR: `AUDUSD = E_USD / E_AUD`, `USDJPY = E_JPY / E_USD`, `AUDJPY = E_JPY / E_AUD`.
- DXY from the ICE FAQ [page]:

      USDX = 50.14348112 * EURUSD^-0.576 * USDJPY^0.136 * GBPUSD^-0.119 * USDCAD^0.091 * USDSEK^0.042 * USDCHF^0.036

  ECB legs give 106.209 on 12-22; Yahoo's DX-Y.NYB closed 106.11. The difference is fixing time. Yahoo's own legs give
  106.119. Store the synthetic under its own name (`usdx_ecb`), never as "DXY".
- FRED `DTWEXBGS` is the Fed's broad trade-weighted index, **not DXY**. H.10 series are published weekly: the file of
  Monday 12-21 covers 12-14 to 12-18 [call], so a daily series of H.10 values is up to a week late.

### 2.5 Yahoo chart endpoint
`query1.finance.yahoo.com/v8/finance/chart/<symbol>?interval=1d&period1=..&period2=..`, no key, all [call].

| Symbol | First daily bar | Note |
|---|---|---|
| BTC=F / ETH=F | 2017-12-18 / 2021-02-05 | front contract by expiry, unadjusted, roll not documented |
| MBT=F, MET=F, MBTF27.CME | 1 row | `validRanges` = 1d, 5d: **no history** |
| GC=F, 6A=F, NQ=F, ES=F | 2000 | continuous, unadjusted |
| AUDUSD=X, AUDJPY=X, USDJPY=X | 2006, 2003, 1996 | bars in Europe/London time |
| DX-Y.NYB, ^VIX, ^MOVE | 1971, 1990, 2002-11-12 | nulls in 18 %, 3 % and 2 % of rows |
| BTCZ26, F27, G27, H27, M27 `.CME` | contract listing | M27 stale: 102 of 250 closes, last 80305 with volume 0 |
| BTCH24, H26, X26, Z27 `.CME` | 404 | **expired contracts vanish**; far months may not exist |

- The close is the CME settlement for finished days: on 12-22 Z26 (47005) and F27 (47235) match CME's settlement table.
  One date, two contracts. Volume lags a day: the 12-23 row repeated the 12-22 volume for both contracts.
- Settlement is a VWAP over 14:59 to 15:00 CT [snippet of a CME wiki], so 21:00 UTC in winter, 20:00 UTC in summer.
- The last row is the live bar (08:0x UTC today). Drop every bar whose session has not settled.
- **Roll error**: BTC=F was the expiring X26 on 11-27 (59672; inferred, since X26 itself returns 404) and Z26 on 11-30
  (58365). Its return is -2.19 %; Z26 itself went 59885 to 58365, -2.54 %. The 35 bp is the calendar spread, not a
  return. On 12-24 the live bar was already F27 while the name still said Dec-2026.
- `^MOVE` is labelled "Northern Trust iBoxx 5-Year Tar..." in the metadata. The data look like MOVE: maximum 264.6 on
  2008-10-10 and 182.6 on 2023-03-20 in the windows checked. Do not validate Yahoo series by name.
- Hourly bars work for recent ranges; a request for December 2024 returned 422.
- Terms [page]: no collection "using any automated means" without prior permission. `robots.txt` on the host is
  `Disallow: /` [call].

### 2.6 CFTC Commitments of Traders
- Use **Traders in Financial Futures, futures only** (`gpe5-46if`); futures and options combined is `yw9f-hn96`.
`publicreporting.cftc.gov/resource/gpe5-46if.json?cftc_contract_market_code=133741&$order=report_date_as_yyyy_mm_dd`.
  No key. Government information on the site is public domain, acknowledgement requested [page].

| Code | Contract | Unit | First report [call] |
|---|---|---|---|
| 133741 | CME Bitcoin | 5 BTC | 2018-04-10 |
| 133742 | CME Micro Bitcoin | 0.1 BTC | 2021-05-04 |
| 146021 | CME Ether | 50 (`contract_units`) | 2021-04-06 |
| 146022 | CME Micro Ether | 0.1 (`contract_units`) | 2021-12-14 |
| 133LM1, 133LM4 | Coinbase nano BTC, nano BTC perp style | 0.01 BTC | 2023-11-07, 2025-07-22 |
| 146LM1, 146LM3 | Coinbase nano ETH, nano ETH perp style | 0.1 ETH | 2023-11-14, 2025-07-22 |

- **Filter by code only.** `commodity_name` changes over time (ETHER, then ETHEREUM (ETHER), then a period as OTHER
  CRYPTO), and so does the exchange name (LMX LABS, then COINBASE DERIVATIVES). Filtering by name drops rows silently.
- Coin units: `OI_BTC = 5 * OI(133741) + 0.1 * OI(133742)`; the same weights for `LF_net = long - short` of leveraged
  funds. Adding contract counts of different sizes is wrong.
- **New schedule** [page, releases 9316-26 and 9336-26]: from 2026-12-16, Monday data is published Wednesday and
  Wednesday data Friday, both 15:30 ET. Before: Tuesday data on Friday 15:30 ET. The API was updated at 15:30:07 ET on
  12-23 [call].
- Of 456 BTC report dates, 448 are Tuesdays; the others are holiday shifts and the new schedule [call].
- **Exceptions need a table, not a rule.** Shutdown 2025, final CFTC table of 2025-12-09 [page]:

| Report date | Published | Report date | Published |
|---|---|---|---|
| 2025-09-30 | 2025-11-19 | 2025-11-10 | 2025-12-10 |
| 2025-10-07 | 2025-11-21 | 2025-11-18 | 2025-12-12 |
| 2025-10-14 | 2025-11-25 | 2025-11-25 | 2025-12-15 |
| 2025-10-21 | 2025-12-02 | 2025-12-02 | 2025-12-17 |
| 2025-10-28 | 2025-12-05 | 2025-12-09 | 2025-12-19 |
| 2025-11-04 | 2025-12-09 | 2025-12-16 | 2025-12-23 |

  With a 3-day rule, the 2025-09-30 report looks ahead by 47 days. Other breaks: the shutdown from 2018-12-22 and
  the ION
  incident in 2023 (the report due 02-03 came out on 02-24; catch-up ended on 03-21). The page lists these dates.
- The 2027 schedule is published but "tentative"; holidays delay by one or two days. No release is listed for
  2026-12-25.
- **Frequency break in features**: compute changes and z-scores over calendar time (value now minus value as known 7
  days ago), not over rows. A 52-row window now spans 26 weeks.
- Revisions: the CFTC has added positions to published reports (2019) and estimated OI (2023) [page]. Archive vintages.

### 2.7 CME settlements, OI and trading hours
- The site's JSON endpoints answered (settlements for five recent dates; volume and OI by month), but the CME Data Terms
  say scripts, robots, agents "to navigate, access, copy in bulk, retrieve ... any portion of the Website is strictly
  prohibited", and bar use for portfolio management, risk management or valuation services and for any machine learning
  [page]. **No adapter.** Curve data must come from the broker connector or a licensed vendor.
- No free source gives a **historical** CME curve: Yahoo drops expired contracts. Slope, basis and roll features for C3
  and C5 can only start from a forward archive, or from paid history.
- 24/7 trading "went live on Friday, May 29" 2026 [page: CME release on Finviz, and a Bitcoin Magazine report that adds
  "4:00 p.m. Central Time" and a two-hour weekend maintenance window; Schwab says 17:30 ET, snippet]. Holiday and
  weekend trades carry the next business day's trade date [page, CME release of 2025-10-02], so a Monday daily bar
  contains the weekend. A planned two-hour weekly pause remains. Treat 2026-05-29 as a structural break in every CME
  gap, volume and session statistic.

### 2.8 Spot ETF flows
`flow_t = (shares_t - shares_{t-1}) * NAV_t`, usable the next US morning.

| Source | Result | Usable automatically? |
|---|---|---|
| iShares IBIT page | 200; shares outstanding and basket as of 12-23 | No: terms bar "any robot, spider ..." [page] |
| Farside table | 200; daily by fund to 12-23, US$m | No licence found (terms URL 404); ask permission |
| DefiLlama ETF page | 200; cites Farside as source | No: site terms bar automated access; API route 404 |
| Coin Metrics institutions | 200; **Grayscale only**, `gbtc_*` to 12-23 | Yes, CC BY-NC; one issuer is not the market |
| Glassnode, CoinGlass, NewHedge | not called | key needed or tier unclear [snippet] |

Conclusion: a user-supplied CSV with a fixed schema (`date, fund, flow_usd`), no scraper. Coin Metrics' `btc_*`
Grayscale metrics end on 2025-06-25 and `gbtc_*` carries on: read `max_time` in the catalogue before trusting a name.

### 2.9 Macro calendar (for the event blackout)
- BLS `bls.gov/schedule/news_release/bls.ics`: 313 events, 2025-01-03 to 2026-12-30, file dated 2026-06-10: **no 2027
  yet**. The HTML pages `cpi.htm` and `empsit.htm` already list all of 2027 at 08:30 ET. Next: NFP 2027-01-08, CPI
  2027-01-13. Public domain [page].
- FOMC `federalreserve.gov/monetarypolicy/fomccalendars.htm` (HTML). 2027 decision days: 01-27, 03-17*, 04-28, 06-09*,
  07-28, 09-15*, 10-27 (listed next to a strategy meeting: check), 11-17* (* = projections). Dates are tentative until
  confirmed. The page has no release time; 14:00 ET is the customary time, not verified here.
- BEA `bea.gov/news/schedule/ics/online-calendar-subscription.ics`: UTC times, to 2027-12-22; covers GDP and PCE.
- Scheduled dates are knowable in advance, so a blackout is not look-ahead. A backtest needs the dates **as scheduled
  then**: the 2025 shutdown moved releases (September 2025 PCE came out on 2025-12-05).

### 2.10 VIX
Cboe `cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv`: from 1990-01-02, 12-23 present, stamped
02:21 UTC on
12-24 [call]. FRED `VIXCLS` ended a day earlier; 29 of the last 30 Cboe rows match it, the other being the missing
day.
Cboe's terms allow one personal, non-commercial copy and forbid storing in "an electronic retrieval system" [page].

### 2.11 Coin Metrics community API
`community-api.coinmetrics.io/v4/timeseries/asset-metrics?assets=btc,eth&metrics=...&frequency=1d`, no key, 10 requests
per 6 s per IP, CC BY-NC 4.0 [page]. The terms URL now redirects to Talos, so re-check the licence before release.
- 31 metrics for BTC, daily, from 2009 for most: `CapMVRVCur`, `AdrActCnt`, `SplyCur`, `CapMrktCurUSD`, `FeeTotNtv`,
  `HashRate`, `IssTotNtv`, `SplyExpFut10yr`, `ReferenceRateUSD` and others.
- **Exchange flows are free for BTC (2011-04-24) and ETH (2015-07-30 native, 2015-08-08 USD) only**: `FlowInExNtv/USD`,
  `FlowOutExNtv/USD`, `SplyExNtv/USD`. `netflow = FlowIn - FlowOut`. Per-exchange metrics returned 403.
- **On-chain** metrics are narrow: live `SplyCur` for 128 assets, `CapMrktCurUSD` for 104, `FeeTotNtv` for 27, with SOL
  and BNB absent from all three. **Estimated cap is wide**: `CapMrktEstUSD` covers 864 assets, 725 of them live, SOL
  (from 2020-04-11) and BNB included, from 2019-06-22 for BTC. So the free tier **is** enough for cap weights (B1) from
  mid 2019, on reported supply, not free float. It is not enough for a cap / fees value factor (B4) across the market.
- `time` D covers D 00:00 to D+1 00:00 UTC. Among the 247 BTC rows stamped within 48 h, the lag after the period end was
  1.0 h at least, 2.1 h median, 3.5 h at 95 %, and above 6 h for 7 rows (up to 41 h, late or recomputed); ETH was within
  2.7 h on 3 days. Use `usable_at = period_end + 6 h` for history and the real stamp when live.
- **Flow history was rewritten in April 2026** [call]. `-status-time` shows it: of 400 BTC days, 145 carry 2026-04-17/18
  more than 48 h late, and the ten days 12-11 to 12-20 all carry 12-21. Values moved too. Comparing the vendor's CSV of
  2026-03-26 with today's API for 984 days (2023-07-01 to 2026-03-10):

| Metric | Days changed > 0.1 % | Median change | 95th percentile | Max |
|---|---|---|---|---|
| FlowInExNtv | 91.5 % | 2.2 % | 18.1 % | 274 % (2024-07-16) |
| FlowOutExNtv | 93.0 % | 3.2 % | 18.4 % | 79 % |
| SplyExNtv | 94.7 % | 10.3 % | 16.9 % | 22 % |
| AdrActCnt, CapMVRVCur | 0 % | 0 | 0 | 0 |

- **Netflow changed sign on 205 of 984 days (21 %)**; old and new netflow correlate at 0.69. The CSV of 2026-05-24
  equals today's values on those days, so this was one event, not a drift. A flow backtest on today's download uses
  labels that did not exist then. Likely cause (inference): new exchange address tags applied to old blocks. Non-flow
  metrics are safe on this test, `CapMrktEstUSD` and `PriceUSD` too.
- **The sign flips sit on small days**: 7.5 % of the days with |old netflow| above its median flipped, against 21 % of
  all. A z-score rule with a high threshold is hit less than the headline suggests; a sign rule is hit in full.
- **Consistency test.** The identity `SplyEx_t - SplyEx_{t-1} = FlowIn_t - FlowOut_t` holds in today's data (median
  residual 1.4e-10 BTC, correlation 0.99997) and **failed in the old file (correlation 0.42)**. Run it at every load: it
  shows internal coherence, not that the tags are right. Allow for exceptions: 7 of 983 days are off by more than 1 BTC,
  the worst by 1271 BTC (2026-02-09).
- `github.com/coinmetrics/data` (CC BY-NC 4.0) holds daily CSVs, flows included, committed from 2026-03-26 to
  2026-05-24. Its git history is a free set of vintages for that window; it is no longer updated.

### 2.12 DefiLlama free API
31 endpoints are free without a key; a paid plan costs $300/month [page].

| Need | Endpoint | Status [call] |
|---|---|---|
| Stablecoin supply | `stablecoins.llama.fi/stablecoincharts/all`, `/stablecoin/{id}` | free, daily from 2017-11-29 |
| TVL | `api.llama.fi/v2/historicalChainTvl[/{chain}]` | free, daily from 2017-09-27 |
| Fees, revenue | `api.llama.fi/summary/fees/{slug}?dataType=dailyFees` or `dailyRevenue` | free, ETH from 2015-08-07 |
| Lending | `api.llama.fi/protocol/aave-v3` | free, 32 MB, from 2023-01-25 |
| Yields | `yields.llama.fi/pools`, `/chart/{pool}` | 200, but **deprecated on the free host** [page] |
| Borrow history | `yields.llama.fi/chartLendBorrow/{pool}` | 200, not in the free list: may vanish |
| Unlocks | `api.llama.fi/emissions`, `/emission/{x}` | **402, paid** |

- "Mint / burn" is not a feed. Net issuance is `dS_t = S_t - S_{t-1}` on `circulating.peggedUSD` (units, not USD value).
  USDT has a separate `unreleased` field (authorised, not issued): exclude it. Chain migrations cancel only in the
  total.
- DefiLlama TVL excludes borrowed funds: `utilisation = borrowed / (tvl + borrowed)`. Aave v3 Ethereum on 12-24 00:00:
  7.474 / (10.712 + 7.474) = 41.1 %. That mixes idle collateral with loan books; the WETH pool alone was at 81.6 %.
  Utilisation by asset is the economic signal, and only the unlisted endpoint serves it.
- The last row is provisional: USDT was 169.67bn in the chart and 169.47bn in the current list. Drop rows dated today.
  Whether the fee row dated D covers D or the 24 h before was not settled: treat it as known at D+1 00:00 plus 12 h.
- No vintage field. The adapters are open source and change, so assume backfills (inference). Archive forward. Three
  fetches over ten minutes were identical, which says nothing about later restatement.
- Terms [page]: "personal, non-commercial purposes"; do not copy, mirror or republish; official public API only.

### 2.13 Other chain sources
- mempool.space: fees, 3 years of daily hash rate, all difficulty changes since genesis: free, current [call]. Terms
  page is a JavaScript app and could not be read.
- blockchain.com charts: 200, but both series tried **end on 2026-12-08**, 16 days stale, with no error [call].
- Tracked wallets: no free labelled source found. Leave out.

### 2.14 Ether staking rate
- CESR: the CoinDesk page returned a bot check (429) and no free machine-readable source was found. The methodology is
  said to publish at 16:00 ET, observed at 13:05 ET [snippet]. beaconcha.in needs a key (401).
- Lido `eth-api.lido.fi/v1/protocol/steth/apr/last` and `/sma`: free, but only the last 7 values, after Lido's fee, with
  outliers: 9.271 between 2.325 and 2.433, which lifts the 7-day mean to 3.33 [call]. **Use the median.**
- Model-free check from the consensus spec [page]: `BASE_REWARD_FACTOR = 64`, 32 slots of 12 s per epoch. With full
  participation and S ETH staked:

      apr_issuance = 64 * epochs_per_year / sqrt(S * 1e9),   epochs_per_year = 365.25 * 86400 / 384 = 82181.25
                   = 166.32 / sqrt(S)                        S = 36e6 (illustrative) -> 2.77 %

  It excludes priority fees and MEV. Keep slot time a parameter: the mainnet config already names a 10 s value.

### 2.15 Is there evidence that on-chain flows predict returns?
- Chi, Chu and Hao (arXiv 2411.06327v2; abstract, data notes and conclusion read, tables not checked): sample December
  2017 to January 2023, horizons **1 to 6 hours**. USDT inflow to exchanges predicts BTC and ETH returns positively at 1
  and 2 h; ETH inflow predicts ETH returns negatively; BTC inflow has little power except at 4 h. They report
  out-of-sample tests.
- A text search found no trading-cost adjustment and no mention of data vintages. The 1 to 7 day horizon in row A7 is
  not supported by this paper, and free daily data cannot test the paper's hourly claim.

## 3. Requirement rows
| Row | Claim | Verdict | Basis |
|---|---|---|---|
| A7 | Stablecoin mint / burn is available | partly | supply is free; mint / burn is only its change (2.12) |
| A7 | Lending utilisation is available | partly | protocol level free; asset level on an unlisted endpoint |
| A7 | Exchange net flow is available | partly | free daily, BTC and ETH; values rewritten in April 2026 (2.11) |
| A7 | Tracked wallets | unverifiable | no free labelled source found |
| A7 | Works at a 1 to 7 day horizon | unverifiable | evidence read is for 1 to 6 hours (2.15) |
| B1 | Cap weights from free data | partly | `CapMrktEstUSD` from 2019-06, reported supply (2.11) |
| C1 | Real yields, 2Y, 2s10s, breakevens | confirmed | Treasury, storable, same day |
| C1 | DXY, AUDUSD, AUDJPY, USDJPY | confirmed | ECB fixings; DXY as a synthetic |
| C1 | HY spreads | partly | FRED 3 years only; monthly EBP as substitute |
| C1 | MOVE, VIX, gold, NQ / ES | partly | reachable, but terms restrict automation or storage |
| C1 | CME basis, slope, OI | partly | OI and positioning by COT; no free curve history |
| C3 | CME weekend gap | partly | existed until 2026-05-29; no weekend close since |
| C3 | COT read with ETF flows | partly | COT free; ETF flows need a user file |
| C9 | Release lags matter | confirmed | up to 47 days (COT 2025), 1 day (H.15 versus Treasury) |
| C9 | Strict as-of joins, no blind ffill | confirmed | frozen series seen in three sources (2.8, 2.13, 2.5) |

## 4. Recommendation

### 4.1 Build in v1
| Adapter | Series | Free | Store / redistribute |
|---|---|---|---|
| `treasury` | par and real curve; derived 2s10s and breakevens | yes | US government data; policy page not confirmed |
| `nyfed` | SOFR | yes | sharing allowed with conditions |
| `ecb` | six DXY legs and AUD; `usdx_ecb` | yes | yes, cite the ECB |
| `cftc` | TFF futures only, codes in 2.6, release table | yes | yes, public domain |
| `calendar` | BLS, BEA, FOMC as a versioned table | yes | yes, public domain (BEA policy not read) |
| `coinmetrics` (*) | flows, MVRV, supply, fees, hash rate, with status time | yes | local only, BY-NC |
| `defillama` (*) | stablecoin supply, TVL, fees, revenue | yes | terms bar copying; opt-in |
| `csv_drop` | ETF flows, unlocks, HY OAS, MOVE, vendor history | user file | user's licence |

(*) Opt-in, off by default, and built only after the owner accepts the terms (open point 2). DefiLlama's no-copy clause
is as strict as FRED's: without consent, fetch at run time and do not persist.

- Common to all: an append-only **vintage store** keyed by `(series, period_end, retrieved_at)`, started on day one. It
  is the only way to get honest history for restated and vanishing series.
- Each source declares `storage` (allowed, local, none) and `redistribute` (true, false) in metadata, and the store and
  the API enforce both. Only sources with `redistribute = true` may supply committed seed data.
- Gold, NQ, ES, VIX and CME futures: route through the broker connector. Its entitlements are another file's topic.

### 4.2 Later
`fred` (user key, no persistence, off by default); `alfred` vintages if CPI-type levels become inputs; `yahoo` as an
opt-in if the owner accepts the terms; `mempool`; Fed EBP as a slow credit regime input; a Lido staking archive.

### 4.3 Leave out
CME website, issuer ETF pages and Farside scraping (terms or no licence); DefiLlama yields (deprecated);
blockchain.com
(stale); tracked wallets; CESR until a licensed feed exists; the CME gap signal except as a pre-2026-05-29 study.

### 4.4 Release-lag table to encode
`rule` is the earliest safe `usable_at`, with the margin included. BD = business day of that calendar.

| Series | Period label | rule | tz | max_age | Restated? |
|---|---|---|---|---|---|
| treasury.par, treasury.real | trade date D | D 18:00 | New York | 5 d | rare; archive |
| nyfed.sofr | value date D | D + 1 BD 14:35 | New York | 5 d | same day only, > 1 bp |
| ecb.fx | D | D 16:30 | Berlin | 5 d | not checked |
| cftc.tff to 2026-12-08 | Tuesday | Friday 15:35, exceptions table first | New York | 21 d | yes, rare |
| cftc.tff from 2026-12-14 | Mon / Wed | Wed / Fri 15:35, schedule first | New York | 14 d | yes, rare |
| fed.ebp | month M | retrieval date only | New York | 60 d | assume yes |
| fred H.15 copies | D | D + 1 BD 16:30 | New York | 5 d | as Treasury |
| fred.hy_oas | D | D + 1 BD 11:30 | New York | 5 d | not checked |
| fred H.10, broad dollar | week to Friday | next Monday 16:30 (BD) | New York | 10 d | not checked |
| cboe.vix | D | D + 1 00:00 | New York | 5 d | not checked |
| cme settlement | trade date D | D 16:00 | Chicago | 5 d | volume lags a day |
| coinmetrics network, flows | day D (UTC) | D + 1 06:00 | UTC | 3 d | **yes, in place** |
| defillama.stables, tvl | snapshot D 00:00 | D + 1 00:00 | UTC | 3 d | assume yes |
| defillama.fees | day D | D + 1 12:00 | UTC | 3 d | assume yes |
| etf.flows (user file) | trade date D | D + 1 BD 09:00 | New York | 5 d | file dependent |

Margins above the observed stamps are design choices. A weekly job should log `retrieved_at` of first appearance and
replace each guess by an observed percentile after about 60 releases.

## 5. Tests with a planted answer
1. **Breakeven identity**: Treasury 10Y nominal minus 10Y real equals FRED T10YIE to 0.005. Held on all 245 rows of 2026
   compared. Example 2026-12-22: 5.02 - 2.86 = 2.16. Slope: 5.02 - 4.85 = 0.17.
2. **DXY**: ECB fixings of 2026-12-22 per EUR (USD 1.069, JPY 172.84, GBP 0.83609, CAD 1.5345, SEK 11.2555, CHF 0.9247,
   AUD 1.6458) give 106.209, AUDUSD 0.6495 and AUDJPY 105.019.
3. **ALFRED**: CPIAUCSL for 2024-05 is 313.225 in vintage 2024-06-15 and 313.140 in vintage 2025-06-15. A reader that
   returns any period after 2024-05 for the first vintage fails.
4. **COT accounting** (133741, 2026-12-21): longs 5182 + 3952 + 4237 + 245, plus spreads 626 + 1174 + 1201 + 3 = 16620 =
   total reportable; plus non-reportable 1013 = OI 17633. Coin OI with micros: 5 * 17633 + 0.1 * 50216 = 93186.6 BTC.
5. **COT timing**: as of 2025-11-18 the latest visible report is 2025-09-23; as of 2026-12-22 it is 2026-12-16; one
   minute after 15:35 ET on 2026-12-23 it is 2026-12-21.
6. **Look-ahead canary** (synthetic): let `x_D` be tomorrow's return, released with lag L. A correct join gives zero
   correlation with the next return for L >= 1 day; a join on the period label gives 1.
7. **Restatement** (synthetic): two vintages of one period; `as_of(t)` between them returns the first value. Flow and
   supply built from one tag set satisfy the identity in 2.11; moving 10 % of the flow to another tag set breaks it.
8. **DST**: the 15:30 ET release maps to 20:30 UTC on 2026-12-23 and to 19:30 UTC on a July date.
9. **Staleness**: a source frozen for 16 days yields NaN after `max_age`, not the last value.
10. **Frequency break**: a linear ramp sampled weekly, then twice weekly, has a constant 7-day change.
11. **Roll**: from the prices in 2.5, the held-contract return is -2.54 %, not -2.19 %.
12. **Staking**: S = 36e6 gives 2.772 %; quadrupling S halves the rate.
Tests run offline. Recorded fixtures come only from sources that allow redistribution; test 11 and the ALFRED figures of
test 3 are typed constants, and everything else is synthetic.

## 6. Sources
| URL | Supports |
|---|---|
| fred.stlouisfed.org/legal/ and /docs/api/terms_of_use.html | FRED prohibitions |
| fred.stlouisfed.org/series/BAMLH0A0HYM2 | 3-year limit, ICE copyright |
| fred.stlouisfed.org/docs/api/fred/series_observations.html | real-time parameters |
| home.treasury.gov ... TextView?type=daily_treasury_yield_curve | quote time, method change, new tenors |
| newyorkfed.org/markets/reference-rates/sofr and /additional-information-about-reference-rates | SOFR time, revisions |
| newyorkfed.org/privacy/termsofuse | sharing conditions |
| federalreserve.gov/releases/h15/ and /h10/current/ | release times, DDP retirement, weekly H.10 |
| federalreserve.gov/disclaimer.htm ; econres/notes/feds-notes/ebp_csv.csv | public domain; EBP data |
| federalreserve.gov/monetarypolicy/fomccalendars.htm | FOMC dates |
| ecb.europa.eu euro reference rates page; disclaimer page | fixing time; reuse terms |
| ice.com/publicdocs/futures_us/ICE_Dollar_Index_FAQ.pdf | USDX formula and weights |
| cftc.gov/PressRoom/PressReleases/9336-26 and /9316-26 | semiweekly COT |
| cftc.gov/MarketReports/CommitmentsofTraders/ReleaseSchedule/ and /HistoricalSpecialAnnouncements/ | schedule, delays |
| cftc.gov/WebPolicy/index.htm | public domain |
| cmegroup.com/trading/market-data-explanation-disclaimer.html | CME Data Terms of Use |
| finviz.com/news/358591/... ; prnewswire.com ... 302573425.html | 24/7 launch; weekend trade date (CME releases) |
| bitcoinmagazine.com/news/cme-group-goes-live-with-24-7-crypto | 24/7 start time, weekend maintenance |
| docs.coinmetrics.io ... /market/market-capitalization | estimated cap definition |
| legal.yahoo.com/us/en/yahoo/terms/otos/ ; query1.finance.yahoo.com/robots.txt | Yahoo restrictions |
| cboe.com/terms ; blackrock.com/corporate/compliance/terms-and-conditions | VIX and iShares restrictions |
| bls.gov/schedule/news_release/ ; bls.gov/bls/linksite.htm ; bea.gov ... .ics | calendars; BLS public domain |
| docs.coinmetrics.io/packages/coin-metrics-community-data ; /institution-metrics | licence, limits, Grayscale only |
| defillama.com/terms ; api-docs.defillama.com/llms.txt | terms; free endpoints, deprecations |
| github.com/coinmetrics/data (README, two CSV versions) | flow restatement, licence |
| github.com/ethereum/consensus-specs (phase0, altair, mainnet.yaml) | staking reward constants |
| arxiv.org/abs/2411.06327 | flow predictability |

Snippet only: CME settlement window, CESR times, Glassnode, CoinGlass and NewHedge access.

## 7. Open points
1. **Owner decision:** is Yahoo acceptable as an opt-in, given its terms? The sister repo uses it and commits seed data.
2. **Owner decision:** is own-account trading "non-commercial" under CC BY-NC and the DefiLlama terms, and is a private
   local archive allowed under DefiLlama's no-copy clause? If not, on-chain data needs a paid plan or consent, and only
   the government and ECB sources stay in v1.
3. Probe footprint: about 12 scripted requests went to cmegroup.com, 3 to ishares.com and about 60 to Yahoo **before**
   their terms were read; none after. Two DefiLlama site pages (`/etfs`, `/terms`) were fetched by script **after** its
   no-robots clause had been read; that was a mistake, the API itself is allowed. Only the few check values quoted above
   are in the repo.
4. Not verified: Treasury and BEA reuse policy pages, mempool.space terms, the FOMC release time, the CME maintenance
   window as implemented, ECB and EBP revision behaviour, and the exact daily cut-off of Yahoo's GC=F, NQ=F, ES=F, ^MOVE
   and `=X` bars.
5. SEC EDGAR filings (quarterly coin holdings of ETF trusts) were not tested; they could anchor a user's flow file.
6. Settled on one example: the CFTC's `change_in_*` fields compare with the **previous report**. For 133741 on
   2026-12-21 the reportable and non-reportable long changes, -3058 + 22 = -3036, equal 17633 - 20669 (report of
   2026-12-16). They were weekly changes before 2026-12-16 and cover two to five days now, so still compute changes over
   calendar time.
7. Coin Metrics is now part of Talos: check that the community tier and its licence survive before depending on it.

## 8. Verification (2026-12-24)
Second reader, asked to refute the file. Method: same requests again, pages downloaded and searched for the quoted text,
sums and formulas recomputed in a scratch script, the flow comparison rerun with new code on the first reader's copy of
the 2026-03-26 CSV (GitHub was rate-limited, so that file was not fetched again).

**Changed**
| Was | Now | Basis |
|---|---|---|
| Coin Metrics not enough for index weights; SOL, BNB absent | estimated cap has both; 725 live | catalogue, values |
| 21 % sign flips, no context | 7.5 % on above-median days; old vintage fails the supply identity | recomputed |
| CFTC `change_in_*` base unknown | previous report | two reports compared, one contract |
| 24/7 launch: one outlet | second outlet, same CME release; start time added, disputed | page opened |
| ETH flows from 2015-08-08 | native units from 2015-07-30 | API |

**Held**
- DXY 106.209, AUDUSD 0.6495, AUDJPY 105.019 from ECB values read again; ICE formula in the FAQ text.
- Treasury 2026-12-22: 5.02 - 2.86 = 2.16 and 5.02 - 4.85 = 0.17; the 12-23 row is there, FRED terms and the 3-year HY
  limit (first row 2023-12-26) as quoted; SOFR of 12-22 was the latest value.
- CFTC: both releases, every date of the 2025 shutdown table, all eight codes and first reports, 456 BTC reports, the
  accounting identity, 93186.6 BTC, the 47-day look-ahead (2025-10-03 to 2025-11-19), tentative 2027 schedule.
- FOMC 2027 dates; the strategy-meeting note is on the October row, as the file says. DefiLlama: 402 on unlocks, 31 free
  endpoints, yields deprecated, first stablecoin row 2017-11-29. Coin Metrics licence text and rate limit.
- Paper 2411.06327: sample 2017-12-16 to 2023-01-20, 1 to 6 hours, signs as stated, no cost adjustment found by text
  search. Staking 166.32 / sqrt(S), 2.772 %. Roll -2.19 % against -2.54 %, 35 bp.

**Not re-checked:** Yahoo, CME, iShares, Farside and DefiLlama web pages (their terms bar scripts, so only arithmetic
was redone); Cboe, BLS, BEA, ALFRED vintages, Lido, CESR, mempool, blockchain.com; release times seen once in file
stamps.

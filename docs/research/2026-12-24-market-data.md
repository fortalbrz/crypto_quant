# Free crypto market data: what the providers really return

Date: 2026-12-24. Method: unauthenticated GET / POST requests from one non-US machine, generic User-Agent, a few hundred
calls. "Observed" = seen in a response today. "Documented" = read in the provider's own page. Limits and terms change:
both Binance data terms quoted here date from December 2026.

## 1. Verdict
1. **Do not commit exchange data**: all terms read restrict redistribution or are ambiguous. Default seed: synthetic.
2. Coin Metrics community (docs say CC BY-NC 4.0) is the one candidate for a real seed, once its terms are read.
3. **Binance** (archive, REST for the tail) is primary for bars, funding and OI; **Bybit** is the derivatives fallback,
   **Bitstamp** the USD spot fallback, **Hyperliquid** the third funding venue.
4. **Deribit** for options: chain now, DVOL from 2021-03-24, trades with IV from 2024-11-21 on a host Deribit
   **will switch off**. Its public open interest is **8 hours old** since 2026-11-10. Free past chains exist for the
   **first day of each month** (Tardis, from 2019-04) and in Binance's 2023-05 to 2023-10 files. Record from day one.
5. **Coin Metrics** for the index panel: price, estimated cap (**wide only from 2019-06-22**), reported volume, dead
   coins. Free float is **not** free.
6. Coinbase (no ML, no indexes), CoinGecko (no lasting storage) and Yahoo (no automation) must not be core sources.

## 2. Findings

### 2.1 Coverage observed
Depth is for BTC. "Max" = rows per call. All timestamps are UTC unless noted. No key was used.

| Provider | Data | First row observed | Max | Note |
|---|---|---|---|---|
| Binance spot REST | bars 1m to 1M | 2017-08-17 | 1000 | delisted pairs served |
| Binance spot REST | trades, aggTrades | 2024-12-24 | 1000 | looks like a rolling two years |
| Binance USD-M REST | bars | 2019-09-08 | 1500 | also expired quarterlies, e.g. `BTCUSDT_240329` |
| Binance USD-M REST | funding | 2019-09-10 | 1000 | delisted served; `markPrice` empty in old rows |
| Binance USD-M REST | mark, index bars | 2019-12-23 | 1500 | premium index bars from 2019-12-24 |
| Binance USD-M REST | open interest history | last 30 days | 500 | older `startTime` gives error -1130 |
| Binance USD-M REST | aggTrades by time | last 2 days | 1000 | error -4166 beyond that |
| Binance COIN-M REST | bars, funding | 2020-08-11, 08-10 | - | inverse; volume in contracts |
| Binance options REST | chain, IV, greeks, OI | now only | all | 1818 symbols in one `/eapi/v1/mark` call |
| Binance archive | spot bars, trades | 2017-08 | file | `.CHECKSUM` (SHA-256) verified on 10 files |
| Binance archive | USD-M bars | 2020-01 (BTC 1d) | file | trades from 2019-09 |
| Binance archive | USD-M funding | 2020-01 | file | has `funding_interval_hours`; REST starts earlier |
| Binance archive | USD-M `metrics` (OI, 5 min) | 2020-09-01 | file | COIN-M from 2021-07-08 |
| Binance archive | `bookDepth` (+/-1..5 % bands) | 2023-01-01 | file | about every 30 s, not L2 |
| Binance archive | `bookTicker` (best bid/ask) | 2023-05-16 | file | **stops 2024-03-30** |
| Binance archive | options EOHSummary | 2023-05-18 | file | **stops 2023-10-23**; hourly IV and greeks |
| Binance archive | BVOL index (1 s) | 2023-06-20 | file | still updated |
| Bybit REST | linear bars, mark, index | 2020-03-25 | 1000 | inverse 2018-11-14, spot 2021-07-05 |
| Bybit REST | funding | 2020-03-25 | 200 | delisted served |
| Bybit REST | open interest 5 min to 1 d | 2020-08-05 | 200 | cursor; delisted served |
| Bybit REST | options chain, IV, greeks, OI | now only | all | 792 symbols in one call |
| Bybit file host | L2 book, linear BTCUSDT | 2023-01-18 | file | 500 levels, later 200; 190 to 270 MB a day |
| OKX REST | bars | spot 2018-01-11 | 300 | swaps from 2020-01-01; delisted: error 51001 |
| OKX REST | funding | 3 months | 400 | documented limit; 279 rows returned |
| OKX REST | open interest (`rubik`) | 2024-03-25 or older | 100 | contracts, base and USD |
| OKX REST | options IV and greeks | now only | all | no prices in `opt-summary`; join tickers |
| OKX archive | trades, 1m bars, funding, L2 | patchy, 2021-09 on | file | index call returns the links |
| Deribit REST | perpetual bars | 2018-08-14 | ~5000 | expired futures and options served too |
| Deribit REST | funding, hourly | 2019-04-30 | 744 | keeps the **latest** 744 of the range |
| Deribit REST | DVOL BTC, ETH | 2021-03-24 | 1000 | `continuation` gives the next end time |
| Deribit REST | option chain | now only | all | 1038 BTC options in one call, no greeks; **OI 8 h old** |
| Deribit `history.` host | public trades with IV | 2024-11-21 | 1000 | to be discontinued, see 2.6 |
| Tardis, no key | Deribit chain, IV, greeks, OI | 2019-04-01 | file | **1st of each month only**, see 2.6 |
| Hyperliquid | bars | 2023-02-26 (real) | 5000 | only the last 5000 bars of each interval |
| Hyperliquid | funding | 2023-05-12 | 500 | delisted coins served |
| dYdX v4 indexer | bars with starting OI | 2023-11 | 1000 | the only REST bar feed seen with OI inside |
| dYdX v4 indexer | funding, hourly | 2023-10-26 | 1000 | first rows are zero |
| Coinbase Exchange | bars | 2015-07-20 | 300 | more than 300 is an error; 350 delisted ids |
| Kraken spot | bars | last 720 | 720 | `since` does not reach further back |
| Kraken spot | trades | 2013-10-06 | 1000 | full history, slow; bulk files exist |
| Kraken futures | bars PF_XBTUSD | 2022-03-23 | >1700 | analytics endpoint: OI, 2023-11 or older |
| Kraken futures | funding | 2025-12-17 | all | about one year only |
| Bitstamp | daily bars | 2011-08-18 | 1000 | 1-minute from 2012-01-01 at least |
| Coin Metrics comm. | price, reported volume 1d | 2010-07-18 | 10000 | 1161 prices; reference rates: 7 days only |
| Coin Metrics comm. | `CapMrktEstUSD` 1d | **2019-06-22** | 10000 | 864 assets, 725 live; BTC, SOL, BNB included |
| Coin Metrics comm. | `CapMrktCurUSD` 1d | 2010-07-18 | 10000 | 135 assets, 104 live; **no SOL, BNB ends 2019** |
| Coin Metrics comm. | `SplyCur` 1d | 2009-01-03 | 10000 | 139 assets, 128 live; same two gaps |
| CoinGecko keyless | price, cap, volume | 365 days | - | `days=max` 401; inactive list 401; 429 quickly |
| CoinPaprika free | price, cap | 1 year daily | 1000 | OHLCV 1 day; older 402; lists 63 151 coins |
| CryptoCompare / CoinDesk | anything | - | - | **401, API key required** on all three calls |
| Yahoo | BTC-USD 1d, BTC=F 1d | 2014-09, 2017-12 | - | unofficial; 1h: 2 years |

- Order book snapshots (REST, now only): Binance, Bybit, OKX, Coinbase (full L2, 1 MB), Kraken, Bitstamp, Deribit,
  Hyperliquid (about 20 levels a side) and dYdX (100 a side).
- **Historical L2 is free in four places.** OKX archive: 400 levels, 317 to 551 MB a day for BTC-USDT-SWAP. **Bybit**:
  `quote-saver.bycsi.com/orderbook/linear/BTCUSDT/<date>_BTCUSDT_ob500.data.zip`, first file 2023-01-18, `ob200` by
  2026-12 (the change is dated 2025-08-21 in a search snippet); spot too. No document for this host was opened. Tardis:
  `book_snapshot_25`, first day of each month. Hyperliquid S3: "the requester of the data must pay for transfer costs".
- Coinbase International (`api.international.coinbase.com`) now answers with the Deribit web page. A search summary says
  derivatives moved to Deribit on 2026-10-01; the Coinbase FAQ page returned 403, so that date is snippet-only.
- `XBTUSD` inverse on Kraken (`PI_XBTUSD`): ticker gone, funding stops 2026-10-30, yet daily mark candles still arrive,
  the last ones flat at 77508.787. A delisted contract can look alive.

### 2.2 Rate limits
| Provider | Limit | Basis |
|---|---|---|
| Binance | spot 6000 weight/min, USD-M 2400 weight/min | `exchangeInfo`; header `x-mbx-used-weight-1m` |
| Bybit | 600 requests / 5 s per IP, then 403 and a 10 min wait | documented |
| OKX | bars 20 / 2 s, funding 10 / 2 s, archive index 5 / 2 s | documented |
| Deribit | default 20/s, burst 100; `get_instruments` 1/s, burst 50 | documented |
| Deribit | `ticker` and `get_order_book` **share 1/s, burst 5** | documented, since 2026-11-19 |
| Tardis, no key | an undisclosed transfer quota: 429, `retryAfterSeconds` 2 590 125 (30 days) | observed |
| Hyperliquid | 1200 weight/min per IP; most `info` calls weigh 20 | documented; more weight per 60 bars |
| Coinbase | 10/s per IP, burst 15 | documented |
| Bitstamp | 400/s and 10 000 per 10 min | documented |
| Coin Metrics | 10 requests / 6 s per IP | documented (headers show a higher figure; use the documented one) |
| CoinPaprika | 20 000 / month, 10/s | documented |
| dYdX | 100 per window, bars 1000 | headers only |
| CoinGecko keyless | 429 on the sixth quick call, `Retry-After: 60` | observed |

Consequence: with Deribit's 1/s on `ticker`, greeks for 1038 options take about 17 minutes, so the chain is not a
snapshot. Take `get_book_summary_by_currency` (one call: bid, ask, mark, `mark_iv`, OI, forward) and compute greeks
here.

### 2.3 Timestamp conventions (look-ahead traps)
A bar is known only at `ts_open + interval`. Every provider below stamps bars with the **open** time.

| Source | Trap |
|---|---|
| Binance spot archive | **microseconds from 2025-01-01**, milliseconds before; futures stay in ms |
| Binance archive | header: USD-M 2024-03 and 2026-11 yes, USD-M 2020-01 and spot 2024-12, 2025-01 no: detect it |
| Binance `metrics` | time as text; 2020 file has every row twice; 2026 file unsorted: sort and de-duplicate |
| Funding stamps | late: Binance 0-5 ms, Hyperliquid < 0.3 s, dYdX 1 s, OKX archive 2-13 s: snap to the hourly grid |
| OKX `1D` | **cut at 16:00 UTC** (midnight UTC+8). Use `1Dutc`. Archive day files are cut the same way |
| OKX | last field `confirm` = 0 while the bar is open |
| Deribit `1D` bars | **cut at 08:00 UTC** (perpetual). Build UTC days from 1h bars; DVOL `1D` is cut at 00:00 |
| Bybit, OKX, Coinbase | newest first |
| Coinbase | column order is time, **low, high, open, close**, volume; empty intervals are missing |
| Binance, Yahoo, Kraken | the last row is the running bar: drop it or mark it not final |
| Bitstamp | empty minutes are filled with volume 0 and a flat price; Coinbase and Kraken bulk files omit them |
| Deribit `open_interest` | value of **8 h ago**, on every futures and options method, since 2026-11-10 |
| Deribit block RFQ trades | may be published up to 8 h late **with the original timestamp** (2.6) |
| Coin Metrics daily | row dated D is the **close** of D, i.e. known after D+1 00:00 |
| CoinGecko daily | point stamped D 00:00 is the close of **D-1** |
| Yahoo `BTC=F` | daily stamp is 00:00 New York (05:00 UTC); the last row has the time of the last trade |

Check behind the Coin Metrics / CoinGecko rows: Coinbase closed 2026-12-22 at 47 976.4. Coin Metrics dates 48 090.3 as
2026-12-22; CoinGecko dates 48 022.3 as 2026-12-23. Joining both on the date label shifts one of them by a day.

Yahoo `range=max` silently returns coarser bars than `interval=1d`; pass `period1` and `period2`.

### 2.4 Identity, listing and survivorship
- **Ticker reuse inside one venue.** Binance spot `LUNAUSDT`: 0.00005 on 2022-05-13, no bars, then 1.00 on 2022-05-31.
  It is a different asset. A naive return is about +2 000 000 %.
- **Same ticker, different asset across venues.** Today Kraken `LUNAUSD` = 0.0000376 (the old chain), OKX
  `LUNA-USDT-SWAP` = 0.0280 (the new one). Coin Metrics `luna` is the old chain; `luna2` has no price there.
- So an instrument needs `asset_id` and validity dates; a symbol is not a key.
- **Dead symbols.** The Binance archive holds 1119 USD-M symbols (union of daily and monthly folders; the monthly one
  alone has 1094); 838 trade today and 281 of the archived ones do not.
  Spot: 3788 archived, 1389 trading. The archive listing gives a universe that keeps the dead, with
  dates from the files. That Binance never removes a symbol was not verified.
- Bybit returned no bars for closed contracts (`LUNAUSDT`, `10000000AIDOGEUSDT`) but did return their funding and OI.
  Raw trades of `LUNAUSDT` are in `public.bybit.com`. OKX returned error 51001 for `FTT` and `EOS` swaps; its `ANY`
  archive files are per day and do contain contracts of that day.
- Hyperliquid: 58 of 235 perpetuals are flagged `isDelisted`; `MATIC` bars are still served.
- **Coin Metrics keeps dead coins** (`luna`, `ftt`, `srm`). Assets with a price on a date: 186 (2020-01-01), 301 (2021),
  429 (2022), 568 (2024). 169 of 1161 price series have ended. `ust` has volume but no price.
- **Estimated cap is narrower and later than price.** Assets with `CapMrktEstUSD`: 8 on 2019-06-21, 136 on 2019-07-01,
  154 (2020-01-01), 255 (2021), 365 (2022), 483 (2024). A cap-weighted panel from this source starts in mid 2019.
- `CapMrktEstUSD` is "Circulating Supply * PriceUSD", with supply "sourced through third party APIs", mostly CoinGecko
  [documented]. It is a reported supply. Its history was stable: BTC on 984 days, 2026-03-26 file against today, equal.
  It also follows an event: implied LUNA supply goes from 3.5e8 (2022-05-10) to 6.9e12 (2022-05-14).
- **Synthetic back-history.** Hyperliquid daily BTC bars before 2023-02-26 have volume 0 and equal Binance USD-M bars:
  895 days compared, largest relative difference 4.7e-6. Drop rows with `v == 0 and n == 0` before the first real trade.

### 2.5 Units and signs
Open interest, one side, in base units:
```
Binance USD-M  oi_base = sumOpenInterest
Bybit linear   oi_base = singleOpenInterest       (openInterest = "the sum of both sides", i.e. 2x)
OKX swap       oi_base = oiCcy                    (oi is contracts; 0.01 BTC each for BTC-USDT-SWAP)
Deribit inverse perpetual  oi_base = open_interest / mark_price     (open_interest is USD)
Deribit option             oi_base = open_interest * contract_size  (BTC options: size 1)
Hyperliquid, dYdX          oi_base = openInterest
```
Read in documents: Bybit's two fields (single side added on 2026-06-11, filled back to 2021 at least),
Deribit's units (USD for perpetual and inverse futures, base coin for options and linear futures) and OKX's (`oi`
contracts, `oiCcy` coin). That Binance, OKX, Deribit, Hyperliquid and dYdX count **one side** is still inferred.

**Deribit open interest is stale by design** [documented, not measured]. Changelog, release of 2026-11-10: "Public
`open_interest` is the open interest as of 8 hours ago ... Real-time open interest is no longer available through the
API." Store the effective time `ts = observed_at - 8 h` and keep `observed_at`. A gamma or positioning study that pairs
this OI with the current mark mixes two times; `oi_base` of the inverse perpetual needs the mark at `ts`, not the
current one. Rows recorded before that date were real-time: treat it as a structural break.

Using Bybit `openInterest` next to Binance overstates Bybit by a factor of 2: 70 637 against 35 319 BTC today.

Funding. Let `r` be the rate paid at settlement `T` for an interval of `h` hours. Positive `r`: longs pay shorts.
```
r_8h       = r * 8 / h
apr_simple = r * 8760 / h
pnl_long(T)  = - q * P_ref(T) * r        q in base units, linear contract; shorts receive the opposite
realised over a holding period = sum of pnl over settlements with entry < T <= exit
```
- `P_ref` is taken as the mark price on Binance (inferred from the field `markPrice`; empty in old rows, so use mark
  bars) but the **oracle price** on Hyperliquid ("not the mark price").
- **`h` is data, not a constant.** Of 854 rows in Binance `fundingInfo`, 464 are 4 h, 385 are 8 h and 5 are 1 h.
  Hyperliquid paid every 8 h until 2023-06-08 00:00 UTC, then hourly. Infer `h` from the gaps when it is not given.
- Kraken returns `fundingRate` in USD per unit per hour and `relativeFundingRate` as a fraction; use the second.
- Deribit funding accrues continuously. Sum `interest_1h`. `interest_8h` overlaps from row to row: never sum it.
- A rate paid at `T` is not known before `T`. The value shown in advance is a prediction; store it as `kind=predicted`.

Options:
| Venue | IV unit | Price unit | Greeks |
|---|---|---|---|
| Deribit inverse | percent (`mark_iv` 58.08) | BTC (0.0555) | only in `ticker` |
| Binance | fraction | USDT | in `/mark` |
| Bybit | fraction (0.555) | USDT | in `/tickers` |
| OKX | fraction (`markVol` 0.530) | not in `opt-summary` | two sets: coin-based and `BS` |

Store IV as a fraction and price in its native unit with the unit named. Deribit's `underlying_price` is the expiry's
forward, sometimes synthetic (`SYN.BTC-15JAN27`). Binance uses -1 or 0 as "no IV": turn them into NaN. The model value
in USD is `price_btc * F`; the cash value of a BTC premium today is `price_btc * index_price`. Name which one is stored.

Deribit conventions, inferred by recomputing two live quotes (not read in the docs): Black-76 on `underlying_price`,
zero rate, `T` in years of 365 days, expiry at 08:00 UTC.
```
price_btc = black76(F, K, T, sigma) / F        (divide by the forward, not by the index)
delta = N(d1)                                  gamma = n(d1) / (F sigma sqrt(T))
vega  = F n(d1) sqrt(T) / 100                  theta = -F n(d1) sigma / (2 sqrt(T) 365)      (per vol point, per day)
```
Reference identities that held today:
- 24 hourly bars equal the daily bar for 2024-03-01 on Binance spot and USD-M (O, H, L, C and volume exact).
- Binance REST daily bar equals the archive row for the same day.
- Archive `metrics` OI equals REST OI at all 288 five-minute stamps of 2026-12-23.

### 2.6 Things that look available but are not
- Deribit public trades: `www` keeps about a day (20 h ago answers, 26 h ago is empty). `history.deribit.com` answers
  from **2024-11-21 00:00:01** on; earlier dates give HTTP 200 with an empty list. **Cause: policy.** Changelog of
  2026-12-08: public methods there "remain available for now, limited to the last 2 years of data, and will be
  discontinued at a later date." Today's start is 25 months back, so the cut is not applied daily, but it can move at
  any time and the host will go. Decide on a backfill early (terms: 2.8), and give the adapter a "source retired" state.
- **Free past chains do exist**, against the first draft of this file: Tardis serves "historical datasets for the first
  day of each month" without a key. `datasets.tardis.dev/v1/deribit/options_chain/<YYYY>/<MM>/01/OPTIONS.csv.gz` has
  tick-level bid, ask, `mark_iv`, OI, `underlying_price` and greeks. Files for 2019-04, 2020-03, 2023-06 and 2026-12
  exist; the second day of 2026-12 gives 401. Sizes: 0.27, 0.54, 1.2 and **12.6 GB**. The first 24 s of 2023-06-01
  already hold 1355 instruments, so read the head of the stream and stop. About 90 month-start chains are enough to test
  a surface fit, not to backtest daily. The anonymous quota is small: the 12.6 GB file was refused with 429.
- **Late prints.** Since 2026-11-10 large block RFQ trades can be published after `MIN(8 h, time to 08:00 UTC - 1 h)`.
  They keep their original `timestamp` and `trade_seq`, so "a query for a past time or sequence range can gain trades
  after publication". A tape downloaded later shows trades nobody saw at that time. Re-read the last 8 h before sealing
  a day.
- Since the same release, block trades no longer add to the volume of `get_tradingview_chart_data`: a volume break.
- What it does give is useful, though fitting a surface from it was not tested: each trade has `iv`, `mark_price`,
  `index_price` and size. 2025-06-01 had 7325 BTC option trades in 8 calls of 1000, so the two years are roughly 6000
  calls per currency. Before a backfill weigh the terms: personal use only, a ban on automated collection (2.8), and
  Deribit's policy that unauthenticated requests are "more likely to result in an IP ban".
- `history.deribit.com/.../get_instruments?expired=true` returns 128 028 BTC options in one **80 MB** answer. Useful
  once, for the list of strikes and expiries; cache it.
- Deribit expired option **bars** do work (`BTC-29MAR24-70000-C`: 137 daily rows). They are trade prices, sparse, no IV.
- `get_mark_price_history` was empty for the option tried; documented only for options in the volatility index.
- `get_last_settlements_by_currency` returns `method_switched_off_by_admin`, "temporarily" off since 2026-11-27.
  `get_delivery_prices` works (2709 days).
- An empty list with HTTP 200 is a common way to say "not covered" (Deribit, OKX, Bybit). Report it as a gap.
- OKX archive: funding files exist for 2021-09, 2022-03 and 2022-05, none came back for 2021-06, 2021-12, 2022-01. OKX
  documents that "historical data backfill is currently in progress".

### 2.7 Geo-blocks
- Bybit, documented: "IP addresses located in the US or Mainland China are restricted and will return a 403 Forbidden
  error for requests to Bybit API."
- Binance: HTTP 451 for US and some cloud addresses is widely reported in forums; no official page was opened that says
  so. Binance documents `data-api.binance.vision` for public data without a key; not tested from the US.
- dYdX terms exclude persons in the US, Canada and the UK from the perpetuals software; the API answered here.
- CI: GitHub documents that runners use cloud addresses, not the region. Treat Binance and Bybit as unreachable from CI.
  Tests are offline anyway; live tests need a marker and must be skipped, not failed, on 403 / 451.
- Do not work around a block. Binance's FAQ: "Do not circumvent rate limits, geographic restrictions, IP blocks".

### 2.8 Terms: storing and redistributing
This is a reading of the texts, not legal advice.

| Provider | Store locally | Commit to a public repo | ML / index use |
|---|---|---|---|
| Binance archive | yes, non-commercial or own-funds trading | **no** | internal yes; no sharing of models |
| Binance REST | yes, non-commercial | **no** | not addressed by name |
| Bybit | not addressed | **no** (no repackaging) | not addressed |
| Tardis, free files | yes, perpetual licence for "Permitted Use" | **no** | internal yes; AI ban on Coinbase data |
| OKX | personal use only | **no** | no models made available to others |
| Deribit | personal use only | **no** | "personal use only" |
| Coinbase | personal or research | **no**, derived works included | **both prohibited** |
| Kraken | "only for your own benefit" | **no** | not addressed |
| Bitstamp | site terms not retrieved | **unclear**, ask first | derived works mentioned as allowed |
| Coin Metrics community | yes (CC BY-NC) | **likely yes**, attribution; terms page not read | non-commercial |
| CoinGecko | cache, refresh within 24 h, encrypted | **no** | "derive from" prohibited |
| CoinPaprika free | personal | **no** (Enterprise only) | not checked |
| CoinDesk Data | internal use | **no** | not checked |
| Yahoo | **automated collection prohibited** | **no** | - |
| Hyperliquid, dYdX indexer | no data terms found | treat as **no** | not found |

Clauses, verbatim:
- **Binance Vision Dataset Terms v1.1, 2026-12-21.** 3.1: data are under "Creative Commons
  Attribution-NonCommercial-ShareAlike 4.0". 4.4: "You shall not license, sub-license, sell, rent, lease, host, or
  commercially exploit the Datasets". FAQ 15: "Hosting the datasets for others to download is not permitted, even if
  access requires authentication." Clause 3.3 also says the terms "shall not restrict any rights granted to you under
  the CC BY-NC-SA 4.0 license" and "the stricter obligation shall apply". The texts pull in two directions; the FAQ
  answers our exact case with no, so do not commit. Aggregate statistics and charts are allowed when free and ad-free.
- **Binance API Market Data Terms v1.0, 2026-12-04** (REST and WebSocket). Same licence and the same "host" ban (4.3).
  It has **no personal-trading permission**, which the archive terms gained on 2026-12-21. Prefer the archive.
- **OKX API Agreement 9.4**: you may not "resell, redistribute, publish, display, or otherwise make Market Data
  available to any third party, whether for commercial gain or otherwise". It applies to unauthenticated endpoints.
- **Deribit membership terms (Deribit FZE) 2.10**: "The use of market data and/or derived data is for personal use only.
  You are not allowed to aggregate, resell, publish, forward or in any other way process market data and/or derived data
  (except for personal use) without prior written approval". They also ban "systematic or automated data collection",
  although Deribit documents REST backfilling. The terms address members; use without an account is not settled.
- **Coinbase Market Data Terms, 2026-08-07**: no redistribution of data "or other works based on, referring to, or
  derived from the Market Data"; no "indexes, fixings, or other benchmarks", "whether for internal use or otherwise"; no
  use to "develop, train, fine-tune, teach, validate, benchmark" any "machine learning model, algorithm".
- **Bybit API terms 6.7**: no one shall "repackage or resell the services, or any part thereof, API or Service Data".
- **Kraken Global Terms 9**: no "distribute or otherwise commercially exploit or make available to any third party Our
  Content", and no scripts or data extraction on it. No API-specific licence was found (`/legal/api` is 404).
- **Bitstamp API page**: "Bitstamp allows the incorporation and redistribution of our exchange data for commercial
  purposes", placed under a paragraph that sends companies to sign a commercial Data License Agreement.
- **CoinGecko API terms**: "you are not allowed to duplicate, reproduce, copy, store, derive from or translate any Data"
  except as permitted; caches "should" be refreshed "at least every 24 hours" with "strong encryption".
- **CoinDesk Data 2.1**: "for your own internal use only and for no other purpose whatsoever".
- **Yahoo**: no collecting data "using any automated means ... for any purpose without our express, prior permission".
- **Coin Metrics**: the community API is "Available to the community under the Creative Commons license" (link: BY-NC
  4.0).

### 2.9 Unified schema
Long tables in Parquet. Times are `timestamp[us, UTC]`. Prices and sizes `float64`. Every table also has `venue`,
`instrument_id`, `source` (endpoint or file name) and `ingested_at`. Missing is NaN, never 0 or -1.

**instruments** (metadata with validity)
`instrument_id, venue, symbol, asset_id, quote, settle, kind {spot, perp, future, option}, linear, contract_size,
contract_unit, tick, lot, expiry, strike, option_type, valid_from, valid_to`. Unique on `(venue, symbol, valid_from)`.

**bars**, key `(instrument_id, price_type, interval, ts_open)`
`price_type {trade, mark, index, premium}, interval, ts_open, open, high, low, close, volume_base, volume_quote, trades,
taker_buy_base, is_final`. `ts_close = ts_open + interval` (exclusive); `available_at = ts_close`.

**funding**, key `(instrument_id, kind, ts)`
`kind {realised, predicted}, ts` (settlement, snapped to the nominal hourly grid)`, ts_raw,
rate, interval_h, ref_price, ref_kind {mark, oracle}`. For `predicted`, add `observed_at`; it is never used as the paid
rate.

**open_interest**, key `(instrument_id, ts)`
`oi_base, oi_quote, raw_value, raw_unit, sides_raw {1, 2}, observed_at`. `oi_base` is always one side. `ts` is the time
the value refers to, so for Deribit `ts = observed_at - 8 h`; joins use `observed_at`.

**book_snapshots**, key `(instrument_id, ts_exchange, side, level)`
`ts_exchange, ts_received, sequence, side, level, price, size_base, n_orders`. In memory: arrays `(T, L)` per field.

**option_quotes**, key `(instrument_id, snapshot_ts)`
`snapshot_ts` (one per chain call)`, ts_exchange, bid, ask, mark,
price_unit, bid_iv, ask_iv, mark_iv, forward, index_price, oi_base, oi_ts, volume_base_24h, delta, gamma, vega, theta,
greeks_source {venue, computed}, greeks_convention`.

**asset_daily**, key `(asset_id, date)`
`price_usd, cap_usd, cap_kind {current, estimated}, supply_current,
volume_reported_usd`. `available_at` = `date` + 1 day plus a configurable delay. Coin Metrics publishes completion times
(`AssetEODCompletionTime`): use them for the delay.

Storage rules:
- `data/vendor/<provider>/` is git-ignored, for every provider. A provider declares `redistributable: bool`; the API and
  the export commands refuse raw rows when it is false. The server binds 127.0.0.1.
- A provider also declares `allow_ml` and `allow_index`, so a Coinbase series cannot enter A5 or B5 code unnoticed.
- Keep a manifest per download: URL, date, checksum, terms version. Binance's FAQ asks for such records.

## 3. Claims checked
The requirement rows name topics more than numbers. The verdict is on whether **free data** supports the row.

| Row | Claim | Verdict | Basis |
|---|---|---|---|
| A1 | order-book data for market making | partly | live L2 free; history: OKX, Bybit files; Tardis monthly |
| A3 | funding and basis across venues | confirmed | Binance, Bybit, Deribit, Hyperliquid, dYdX history |
| A3 | (constraint, not a claim) rates need normalising | confirmed | intervals 1, 4, 8 h; reference price differs |
| A4 | Deribit for implied volatility | partly | chain now, DVOL, trade IV (host ends); chains 1 day a month |
| A5 | ML on L2 / L3 | partly | L2 as in A1; no L3 seen; Coinbase bans ML use |
| A7 | exchange net flow | partly | Coin Metrics community: BTC and ETH only |
| B1 | free-float cap weights | partly | `SplyFF` is 403; cap estimates free from 2019-06 |
| B4 | carry and positioning factors | confirmed | funding and OI since 2020, two venues; Deribit OI 8 h late |
| B5 | point-in-time universe | partly | dead symbols kept; backfill and removals not verified |
| B5 | MDVT filter | partly | only *reported* (unscreened) volume is free with history |
| B5 | multi-venue reference rate | partly | data exist; Coinbase terms prohibit building one |
| C1, C5 | CME futures | partly | Yahoo has continuous and dated prices; terms prohibit it |
| C3 | CME against Deribit implied vol | partly | Deribit side as in A4; CME side not probed here |
| C9 | strict as-of joins needed | confirmed | section 2.3: day cuts at 00, 05, 08 and 16 UTC |

## 4. Recommendation

### 4.1 Provider per data type
Criteria in order: terms, then history depth, then delisted coverage.

| Data | Primary | Fallback | Why |
|---|---|---|---|
| Spot bars | Binance archive, REST for the tail | Bitstamp (USD) | depth, dead symbols; Bitstamp from 2011 |
| Perp and future bars | Binance archive + REST | Bybit | same; Bybit lacks bars of closed contracts |
| Mark, index, premium | Binance | Bybit | both from 2019-12 / 2020-03 |
| Funding | Binance REST ∪ archive | Bybit, then Hyperliquid | REST is older, archive has the interval |
| Open interest | Binance `metrics` archive | Bybit REST | REST Binance keeps 30 days |
| Trades | Binance archive | Kraken REST (spot) | REST Binance keeps recent trades only |
| Book snapshots | own recorder: Binance | Bybit or OKX files | files are large; Bybit host undocumented |
| Option chain | own recorder: Deribit | Tardis month starts | liquidity not measured; longest record |
| Implied vol index | Deribit DVOL | Binance BVOL archive | 2021-03 against 2023-06 |
| Dated-future basis | Deribit 1h bars | Binance quarterlies | both serve expired contracts |
| Caps, supply, universe | Coin Metrics | none free with history | from 2019-06; CoinGecko, CoinPaprika: 1 year |

US users: Binance and Bybit are likely unreachable. Working set: Bitstamp, Deribit data API (not tested from the US),
Hyperliquid, Coin Metrics.

### 4.2 Build in v1
| Item | Method | Data | Free |
|---|---|---|---|
| `binance` | archive first, REST for the tail, checksum, union | bars, funding, OI | yes |
| `bybit` | REST with windows and cursor | bars, funding, OI, option chain | yes |
| `deribit` | one-call chain, DVOL, bars, funding, trade backfill with IV | options, vol index, futures | yes |
| `hyperliquid` | POST `info` | bars, funding | yes |
| `bitstamp` | REST | USD spot bars | yes |
| `coinmetrics` | REST with page token | daily asset panel | yes, CC BY-NC |
| `csv`, `synthetic` | local file; seeded generator | any table | - |
| `record` command | scheduled snapshots, append-only | chain, books | yes |
| licence flags | provider metadata enforced by the services | - | - |

### 4.3 Later
- `kraken` (spot trades, quarterly OHLCVT files, futures), `okx` (archive), `dydx` (bars with OI): same protocol.
- Bybit and OKX L2 files, and a reader for Tardis month-start chains that stops after the first full snapshot.
- WebSocket recorders for L2; Hyperliquid S3 (needs an AWS account, transfer paid by the requester).
- Multi-venue reference rate from Bitstamp, Kraken and one more USD venue, after a check of each venue's terms.

### 4.4 Leave out
- **Coinbase** as a default: index and ML prohibitions touch B1 to B5 and A5.
- **CoinGecko**: storage limits conflict with a Parquet store; one year of history; keyless calls throttle fast.
- **CryptoCompare / CoinDesk**: needs a key. **CoinPaprika**: one year, personal use, no redistribution.
- **Yahoo** as a core provider. If the owner accepts the terms risk for CME, keep it optional and off by default.
- Committing any exchange file, even a small one.

## 5. Tests with a planted answer
1. **Synthetic world.** Seeded generator writes every table; adapters parse frozen *hand-made* payloads that copy the
   shape of the real ones with invented numbers. No real exchange payload is
   committed; the few real numbers in tests 2, 5 and 12 are for live or manual checks.
2. **Aggregation identity**: 24 x 1h = 1d (O first, H max, L min, C last, V sum). Property test on synthetic bars; the
   live test uses 2024-03-01: spot close 62387.90, volume 47737.93473; USD-M close 62430.60, volume 299231.827.
3. **Day labels.** Synthetic close equal to the day number. The Coin Metrics and CoinGecko parsers must place it on the
   same `date`, and `available_at` must be the next midnight or later.
4. **Time units.** One file in ms (2024-12) and one in us (2025-01) must join with no gap and no overlap.
5. **Day cut.** An OKX `1D` stamp of 1798041600000 is 2026-12-23 16:00 UTC: reject it or ask for `1Dutc`. A Deribit `1D`
   bar starts at 08:00 UTC: its close on 2026-12-22 (47389.0) is the 1h close stamped 2026-12-23 07:00.
6. **Open interest.** Bybit payload with `openInterest` 200 and `singleOpenInterest` 100 gives `oi_base` 100.
7. **Funding.** Constant 0.0001 per 8 h and 0.0000125 per 1 h give the same `apr_simple` = 0.1095. A series that changes
   from 8 h to 1 h must give the right `interval_h` on each side.
8. **Funding P&L.** Long 1 BTC, mark 50 000, r = 0.0001: pnl -5.00. Settlement at the entry instant is excluded.
9. **Symbol reuse.** `LUNAUSDT`-like series with a gap and a price jump: two `instrument_id`s, no return across the gap.
10. **Synthetic back-history.** Zero-volume prefix is dropped; a zero-volume bar in the middle is kept.
11. **Pagination.** A fake server that truncates to N rows, newest first or oldest first, and returns an empty page: the
    client returns the full range once, sorted, without duplicates, and reports the gap.
12. **Options.** Deribit payload (percent, BTC) and Bybit payload (fraction, USD) of the same Black-76 option give the
    same IV and the same model value in USD (`price_btc * F`). Greeks equal the closed form and a finite difference.
    Published values to hit: BTC-26MAR27-82000-C at 2026-12-24 08:16:51.280 UTC, F = 48253.44, IV 59.70 %: venue delta
    0.05268, gamma 7.43e-6, vega 26.04237, theta -8.45056; recomputed 0.052681, 7.434e-6, 26.0438, -8.4511 (IV is
    rounded to 0.01).
13. **Licence flags.** Exporting raw rows of a provider with `redistributable = false` raises an error.
14. **Lagged open interest.** A synthetic Deribit OI ramp of +1 per hour observed at t must be stored at t - 8 h with
    value ramp(t - 8 h); an as-of join on `ts` instead of `observed_at` sees 8 h ahead and must fail the test.
    With a mark that doubles in between, `oi_base` must use the mark at `ts`.
15. **Late prints.** A synthetic trade stamped 09:00 and published at 17:00 must be invisible to an as-of read at 12:00.
16. **Supply shock.** Constant price, supply x 10 000 in three days: the implied-supply check flags the asset.
17. **Block handling.** 403 and 451 raise a geo error and trigger the fallback; 429 and 418 wait; an empty 200 is a gap.

## 6. Sources
Opened today unless marked. API responses are listed by base URL.

| Source | Supports |
|---|---|
| `api.binance.com`, `fapi.`, `dapi.`, `eapi.binance.com`, `data-api.binance.vision` | 2.1 to 2.5 |
| `data.binance.vision` and its S3 listing | archive coverage, checksums, symbol counts |
| https://github.com/binance/binance-public-data (README, TERMS_AND_CONDITIONS.md, FAQ.md) | archive terms, us stamps |
| Binance API Market Data Terms v1.0 (PDF, link below) | REST terms |
| https://developers.binance.com/docs/binance-spot-api-docs/faqs/market_data_only | keyless base URL |
| `api.bybit.com/v5`, `public.bybit.com` | 2.1, 2.4, 2.5 |
| https://bybit-exchange.github.io/docs/v5/guide | US and China block |
| https://bybit-exchange.github.io/docs/v5/rate-limit and `/v5/market/open-interest` | limits, both-side OI |
| Bybit API Terms (PDF, link below) | clause 6.7 |
| https://www.okx.com/docs-v5/en/ and `www.okx.com/api/v5` | limits, 3-month funding, archive modules |
| https://www.okx.com/en-us/help/okx-api-agreement | clause 9.4 |
| `www.deribit.com/api/v2`, `history.deribit.com/api/v2` | 2.1, 2.5, 2.6 |
| https://docs.deribit.com/articles/rate-limits.md | limits |
| https://docs.deribit.com/articles/market-data-collection-best-practices.md | backfill methods |
| https://docs.deribit.com/articles/accessing-historical-trades-orders.md | 24 h trade retention |
| https://docs.deribit.com/changelogs/jsonrpc.md | OI delay, late prints, history host, rate limit change |
| https://docs.deribit.com/articles/api-usage-policy.md | "more likely to result in an IP ban" |
| https://docs.tardis.dev/downloadable-csv-files/overview.md, `data-types.md` | free days, columns |
| https://docs.tardis.dev/legal/terms-of-service.md | clauses 9.1, 9.2, 9.4 |
| `datasets.tardis.dev`, `quote-saver.bycsi.com` (HEAD, and first bytes of two Tardis files) | 2.1, 2.6 |
| https://docs.coinmetrics.io/network-data/network-data-overview/market/market-capitalization | cap definition |
| Deribit membership terms (link below) | clause 2.10, automated collection |
| `api.hyperliquid.xyz/info`, https://hyperliquid.gitbook.io/hyperliquid-docs | bars, funding formula, limits, S3 |
| `indexer.dydx.trade/v4`, https://dydx.exchange/terms | 2.1, restricted persons |
| `api.exchange.coinbase.com`, https://docs.cdp.coinbase.com/exchange/rest-api/rate-limits | bars, limits |
| https://www.coinbase.com/legal/market_data | Coinbase terms |
| `api.kraken.com`, `futures.kraken.com`, https://www.kraken.com/gb/legal/global-terms | bars, terms |
| Kraken support article 360047124832 (read through a summariser) | bulk OHLCVT files |
| https://www.bitstamp.net/api/ | limits, redistribution sentence |
| `community-api.coinmetrics.io/v4` | asset panel |
| https://kb.talostrading.com/coinmetrics/packages/coin-metrics-community-data | CC BY-NC 4.0, limits |
| https://www.coingecko.com/en/api_terms | storage clause |
| https://docs.coinpaprika.com/api-plans.md and `/faq.md` | free plan limits, redistribution |
| https://data.coindesk.com/api-licence-agreement | clause 2.1 |
| https://legal.yahoo.com/us/en/yahoo/terms/otos/index.html | automated access clause |
| https://docs.github.com/en/actions/reference/runners/github-hosted-runners | runner addresses |

Long links:
- Binance API Market Data Terms:
  <https://bin.bnbstatic.com/static/cms/cg08ou2ak0tn7mcplvfg/file/357e770240217327e18cb0709bffb5012253c00efaa7b52eb96add4d2fdb99c9.pdf>
- Bybit API Terms: <https://www.bybit.com/common-static/compliance/legal/BYBIT/df1923006718fbba8ba70d7d762b9866.pdf>
- Deribit terms:
  <https://support.deribit.com/hc/en-us/articles/25944532191645-Deribit-Exchange-Membership-Terms-Deribit-FZE>

Search snippet only: Binance 451 reports, Coinbase International closing on 2026-10-01. The undated Bybit PDF was found
by search; the Bybit help page links to a "latest version" that was not reached.

## 7. Open points
1. **Is the use personal or commercial?** Almost every permission above depends on it. Owner to decide.
2. Read the current Coin Metrics terms of use, then decide whether BY-NC data may sit in a repo with another code
   licence. Until then ship synthetic data only.
3. Yahoo for CME: accept the terms risk, or leave CME to a paid or broker (IBKR) source? The sister repo commits Yahoo
   data.
4. Binance "FAQs for Use of Public API Endpoints" was not found; it may clarify storage and personal trading for REST.
5. Not verified: Bitstamp site terms (the page came back empty; it is the v1 spot fallback); data terms of Hyperliquid
   and of the dYdX indexer; Kraken API-specific terms; Coin Metrics' own terms page (`coinmetrics.io/api/terms` now
   redirects to a product page).
6. When Deribit retires the history host (no date given), and who documents Bybit's `quote-saver` host.
7. Nothing was tested from a US address or a CI runner.
8. `CapMrktEstUSD` was stable for BTC only (2.4). Revision of altcoin history was not tested; keep vintages.
9. Depth was measured on BTC. Altcoin start dates and gaps need a per-symbol inventory from the archive listing.

## 8. Verification (2026-12-24)
Second reader, asked to refute the file. Requests were repeated, terms were downloaded and searched for the quoted text,
and formulas were recomputed in a scratch script.

**Changed**
| Was | Now | Basis |
|---|---|---|
| no free archive of past option chains | Tardis serves the first day of each month from 2019-04 | files opened |
| historical L2 free only at OKX and S3 | Bybit files from 2023-01-18, Tardis month starts | HEAD requests |
| Deribit history start: cause unknown | two-year limit, host to be discontinued | Deribit changelog |
| (missing) Deribit OI timing | 8 h delay since 2026-11-10 | changelog and method pages |
| (missing) late block RFQ prints | original timestamp, published up to 8 h later | changelog |
| Deribit perpetual OI in USD: inferred | documented | `public/ticker` page |
| Coin Metrics cap from 2010 | wide estimated cap from 2019-06-22; on-chain cap lacks SOL, BNB | catalogue |
| cap estimate: method unknown | reported supply through third-party APIs, mostly CoinGecko | Coin Metrics docs |
| 1094 archived USD-M symbols | 1119 with the daily folder | bucket listing |

**Held**
- Requests: Bybit 2x open interest (70 775 against 35 388), Binance first bars, funding and the 30-day OI limit, 854
  `fundingInfo` rows (464 / 385 / 5), LUNA gap, microsecond stamps from 2025-01-01, `bookTicker`, `EOHSummary` and
  `metrics` end dates, OKX `1D` and Deribit `1D` cuts, DVOL start, 744-row funding cap, Hyperliquid 8 h to 1 h switch,
  58 of 235 delisted, zero-volume back-history, CoinGecko 365-day limit, Coin Metrics price counts per year.
- Texts, found verbatim: Binance Vision terms 1.1 and FAQ 15, Binance API terms 1.0 (no personal-trading clause),
  Coinbase index and ML bans, CoinGecko storage, OKX 9.4, Deribit 2.10 and automated collection, Bybit geo-block.
- Formulas: the option of test 12 gives 0.052681, 7.434e-6, 26.0438 and -8.4511; both funding series give 0.1095.

**Not re-checked:** Yahoo (its terms bar scripts), Kraken, Bitstamp, dYdX, CoinPaprika, CoinDesk and Bybit 6.7 texts,
OKX archive gaps, the 895-day Hyperliquid comparison, Coinbase effective date.

## Addendum: sizes, retention and paging for the recorder (2026-12-24, measured)

Public endpoints, no key, one call each; only names, counts and sizes were kept. One day, one place, so sizes are an estimate.

| Item | One call | Parquet, zstd | Per day |
|---|---|---|---|
| Deribit option chain, BTC and ETH, `get_book_summary_by_currency` | 1,044 + 810 rows, 1.0 MB of JSON, 0.3 s each | 122 kB with every field | 2.9 MB at one call an hour |
| Deribit option trades, BTC and ETH | 1,000 rows a page | 169 kB for 20 h (4,164 + 1,914 trades, 9 columns) | about 0.2 MB |
| Binance `exchangeInfo`, spot and USD-M, and `fundingInfo` | 18.3 MB, 1.2 MB, 0.1 MB | 0.3 MB for a full snapshot | less, because only changed rows are stored |

So about 3.5 MB a day, or 1.3 GB a year, before the small files of the bookkeeping. The two-year back-fill of trades is not in it.

- **`www` keeps option trades for about 25 hours**: the hour that began 24 h ago is complete, the one that began 26 h ago is empty.
  `history.deribit.com` has the same hours, the same trade ids and also the newest trades. A daily read that goes back 8 more hours
  needs 32 h, so it depends on the host that Deribit will switch off. **A read every 12 hours needs 20 h and works on `www` alone.**
- **Paging by time repeats rows**: the next page starts at the last stamp, and up to 10 trades share one millisecond. Drop
  duplicates by `trade_id`. 20 h took 5 pages for BTC and 2 for ETH.
- The chain answer has **no `bid_iv`, no `ask_iv` and no greeks**. Its rows carried 9 different `creation_timestamp` values.
  89 of 1,044 rows had no bid, 28 no ask. `contract_size` was 1 for every ETH option.
- Optional trade fields seen: `block_trade_id` (26 of 1,000 rows), `combo_id`, `block_rfq_id`. `liquidation` did not occur in 20 h.
- **Every trading perpetual of Binance is in `fundingInfo`.** Of 979 perpetuals, the 145 without a row were 144 in `SETTLING` and 1
  in `PENDING_TRADING`; 20 rows name symbols that `exchangeInfo` does not have. A trading symbol without a row is an anomaly to
  report, not a reason to assume 8 hours.
- Spot `exchangeInfo` gives no listing date (USD-M has `onboardDate`) and neither gives fees or margin tiers.
- 720 Parquet files of 1,050 rows and 16 columns, one month of hourly snapshots, were read in 2.7 s, two columns in 0.1 s. No
  compaction is needed at this size.

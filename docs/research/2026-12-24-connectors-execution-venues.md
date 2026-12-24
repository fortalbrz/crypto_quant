# Execution connectors: IBKR first, then ccxt venues, and the safety layer

Research date 2026-12-24. Design stage, no package code. Evidence tags used below: **[doc]** primary page opened,
**[code]** source read, **[probe]** measured here (public endpoint, or library run with a stubbed transport and dummy
keys, nothing sent), **[snippet]** only seen in a search result, **[design]** our choice.

## 1. Verdict
- One small synchronous `Broker` protocol, with `PaperBroker` (default), `IbkrBroker` and `CcxtBroker` behind it.
- IBKR: use `ib_async >= 3.1` (BSD-2, Python >= 3.11) for CME futures and spot crypto (USD 1.75 minimum fee).
- IBKR spot is long-only with LMT and MKT orders only; Brazil and US residents are on its eligibility list.
- Any real IBKR session, paper included, needs a funded account; offline tests can only use a fake client.
- ccxt covers the rest, but client order ids fail on create or lookup at 5 of 8 venues: keep a quirk record for each.
- Only Coinbase documents idempotent submit: journal first, send once, mark a timeout unresolved, never retry blind.
- CME crypto trades 24/7 since 2026-05-29 (one CME release, seen in two outlets, see 2.11): the weekend gap of row C3 is
  history.

## 2. Findings

### 2.1 IBKR: products
- **Spot crypto**. Contract: `secType=CRYPTO`, `exchange=PAXOS` or `ZEROHASH` (`ZEROHASHE` for IB-IE), `currency=USD`.
  Notes: conid differs per venue: BTC 479624278 on Paxos, 541686651 on Zero Hash. USD pairs only [doc].
- **CME bitcoin future**. Contract: `FUT`, symbol **`BRR`** (not BTC), `CME`, multiplier 5, trading class BTC. Notes:
  cash settled to the BRR [doc].
- **CME ether future**. Contract: `FUT`, symbol **`ETHUSDRR`**, `CME`. Notes: [doc] symbol only; multiplier to be read
  from `reqContractDetails`.
- **Micro bitcoin**. Contract: `FUT`, symbol `MBT`, 0.1 BTC, tick USD 5 per BTC = USD 0.50. Notes: [doc]; IBKR page
  still shows the old hours.
- **Micro ether, SOL and micro SOL; options on BTC, ETH, MBT, MET futures**. Contract: listed on the IBKR crypto page.
  Notes: [doc] existence only.
- **Coinbase Derivatives**. Contract: BIT, ET (dated), BIP, ETP (perp style) nano contracts. Notes: [doc].
- **ETPs**. Contract: IBKR lists GBTC, ETHE, BITCOINXB and others as `STK`. Notes: [doc]; the list is old and does not
  name the 2024 spot ETFs. Check by symbol.

21 spot tokens: Paxos and Zero Hash both AAVE APT AVAX BCH BTC CC DOGE ETH HYPE LTC LINK PAXG SOL SUI UNI XRP; Zero
Hash only ADA LDO MON NEAR XPL [doc]. Do not hard-code: resolve with `reqContractDetails` and store the conid.

Spot fee [doc]: 0.12% to 0.18% of value, minimum USD 1.75 per order, capped at 1% of value:
`fee(N) = min(max(r*N, 1.75), 0.01*N)`. At r = 0.18%: N=100 -> 1.00, N=500 -> 1.75, N=1000 -> 1.80. The minimum
binds below USD 972 at 0.18% and below USD 1,458 at 0.12%; under USD 175 the 1% cap binds. A rebalancer needs a no-trade
band.

### 2.2 IBKR: order types, eligibility, data, paper
**Order types and TIF for spot.** TIF matrix FAQ and the API limitation pages (TWS and Web) [doc]:

- **LMT buy / sell**. Size field: `quantity`. TIF: DAY, GTC, IOC; the TIF matrix also ticks `Minutes` (cancel after 5
  minutes).
- **MKT buy**. Size field: `cashQty` (USD). TIF: IOC only.
- **MKT sell**. Size field: `quantity`. TIF: IOC only.
- **STP / STP LMT**. TIF: conflict: API pages say "no other order types"; the matrix says "contract-dependent". Treat
  as absent.

No shorts on spot. An older FAQ still says LMT is IOC or Minutes only; the pages above supersede it. Consequence: a
market buy cannot be expressed in base units, so the protocol needs an explicit quote-quantity field, or the adapter
sends a marketable IOC limit (our recommendation, it also gives a price collar).

**Eligibility** [doc]. Residents of about 100 countries "might be eligible", including **United States and Brazil**.
Excluded even then: accounts at IB-AU, IB-CAN, IB-IN, IB-JP, IB-SG; tax residence or documents from an unsupported
country; IRA, ISA and SIPP accounts; added users. Final approval is by the crypto provider. The two IBKR FAQs disagree
on IB-IE: the product FAQ excludes it, the eligibility FAQ does not, and the contract page defines `ZEROHASHE` for it
(EEA launch is [snippet]). IBKR UK clients classed as non-professional cannot trade the CME crypto futures (FCA rule).
Brazilian eligibility for the futures: could not verify. The adapter must discover permissions at runtime, not encode
a country table.

**Market data** [doc]. API data is "off-platform": free in TWS does not mean free in the API. CME crypto futures need
"US Securities Snapshot and Futures Value Bundle" or "CME Real-Time" level 1. Delayed data (type 3) is free, 15 to 20
minutes late. Subscription for spot tokens: could not verify. Licence: own trading use only; no redistribution,
**including models trained on the data**, so never commit IBKR data. Use IBKR for execution, not as the history
source. Expired futures: two years only. Lines: `max(100, commissions/8, floor(equity/10000))`; request pacing = lines
/ 2 per second, so 50/s by default.

**Paper account** [doc]. Needs a funded live IBKR Pro account; starts at USD 1,000,000; same permissions and data as
live; fills simulated from the **top of the book only**; the unfilled part of a partially filled exchange-directed
market order is rejected. Whether spot crypto orders simulate on a paper account: **could not verify**. First thing to
check with an account.

### 2.3 IBKR: which API and which client
- **Needs**. TWS API (socket): TWS or IB Gateway running, Pro account. Web API / Client Portal: Java gateway plus
  daily browser login; OAuth for some users.
- **Limits**. TWS API (socket): 50 requests/s default. Web API / Client Portal: 10 requests/s; `/iserver/orders` and
  `/trades` 1 per 5 s; 10-minute IP penalty box.
- **Client id**. TWS API (socket): `orderRef` (free text, kept for the order's life), not unique. Web API / Client
  Portal: `cOID`, "must be unique for a 24 hour span", max 64.
- **Hazard**. TWS API (socket): auto-resubmission, see below. Web API / Client Portal: order warnings need a second
  `/reply` call; any other request in between voids the order.

Choose the **TWS API with IB Gateway**. The Web API login cannot be automated ("IBKR does not support"), which rules
it out. The gateway also needs a manual login weekly.

- **`ib_async`**. Version (PyPI): 3.1.0, 2026-12-07. Licence: BSD-2. Python: >= 3.11. Status: maintained; pure-Python
  wheel, installed and imported here on Windows [probe].
- **`ib_insync`**. Version (PyPI): 0.9.86, 2023-07-02. Licence: BSD. Python: >= 3.6. Status: no release since 2023.
- **`ibapi` (official)**. Version (PyPI): PyPI has 9.81.1 of 2020, **not IBKR's**. Licence: IBKR licence. Python: >=
  3.11. Status: IBKR: only its own MSI/ZIP is supported, not pip; current number not verified.
- **`ibind` (Web API)**. Version (PyPI): 0.2.3, 2026-11-08. Licence: not declared. Python: >= 3.10. Status:
  alternative only.

Protocol change: `ib_async` states that IBKR requires TWS / Gateway 10.50.1 from 2026-12-15 and that 3.x (protobuf,
server version 226+) is the only supported line; 2.2.0 speaks up to server 178 [doc]. A user-posted IBKR warning gives
the same date and build [doc, forum]. **Unsupported by a primary source**: no IBKR page found states it (its API
changelog and version-control pages do not), and we did not test whether 2.x still connects. Build number and API
release number differ: gateway build 10.50.1 already speaks server version 228, says the `ib_async` README.

**IBKR traps that shape the adapter** [doc]
- `orderId` is not unique per account; `permId` is. An order can be cancelled singly only from the same client id.
- `reqGlobalCancel` cancels **all** orders, including those typed in TWS. The kill switch must not use it by default.
- Executions are available only **since midnight** on the Gateway; completed orders only for the day. After a longer
  outage the local journal is the only fill record (Flex reports are the later cross-check).
- "Maintain and resubmit orders when connection is restored" is **on by default**: stale orders can go live after an
  outage. Turn it off and prefer short-lived TIF.
- A correction arrives as a new `execId` that differs only after the last dot. Deduplicate on the prefix, keep the
  last.
- `orderStatus` repeats, and has no "Rejected": a rejection shows as `Cancelled` or `Inactive` plus an error message.
  `ib_async` puts `Inactive` in its done states, while IBKR defines it as "not yet activated or transmitted".
- A fill can still arrive in `PendingCancel` and `PreCancelled`. `ib_async` 3.1 has no constant for `PreCancelled`
  [code]: map status strings with an explicit fallback to "unresolved", never with an enum that raises.
- A new order id lower than or equal to an earlier one is an error; reusing the id of an open order **modifies** it.

### 2.4 ccxt: coverage
4.5.98 of 2026-12-17, MIT, Python >= 3.10, 105 exchanges, Windows and Linux (winloop / uvloop chosen by marker). It
pins `typing_extensions==4.16.0` exactly, so keep it in its own extra. It resolves today together with ib_async 3.1
and the Hyperliquid SDK on 3.11 [probe]. Releases are very frequent: pin a tested range and re-run the golden payloads
on update.

- **binance**. funding (now / history): yes / yes. open interest (now / history): yes / yes. L2 book: yes. dead-man
  switch: not in ccxt. sandbox call: works; also `enable_demo_trading`.
- **bybit**. funding (now / history): emulated / yes. open interest (now / history): yes / yes. L2 book: yes. dead-man
  switch: yes. sandbox call: works; also demo.
- **okx**. funding (now / history): yes / yes. open interest (now / history): yes / yes. L2 book: yes. dead-man
  switch: yes. sandbox call: works (adds header `x-simulated-trading: 1`).
- **deribit**. funding (now / history): yes / yes. open interest (now / history): yes / no. L2 book: yes. dead-man
  switch: no. sandbox call: works.
- **hyperliquid**. funding (now / history): yes / yes. open interest (now / history): yes / no. L2 book: yes. dead-man
  switch: yes. sandbox call: works.
- **krakenfutures**. funding (now / history): emulated / yes. open interest (now / history): no / no. L2 book: yes.
  dead-man switch: yes. sandbox call: URL set, but the host redirects, see 2.6.
- **kraken spot, coinbase**. funding (now / history): no. open interest (now / history): no. L2 book: yes. dead-man
  switch: kraken yes. sandbox call: **raises `TypeError`**, not `NotSupported`.
- **alpaca**. funding (now / history): no. open interest (now / history): no. L2 book: yes. dead-man switch: no.
  sandbox call: works (paper-api host).

Errors: `NetworkError` (`RequestTimeout`, `ExchangeNotAvailable`, `RateLimitExceeded`, `DDoSProtection`) versus
`ExchangeError` (`InvalidOrder`, `InsufficientFunds`, `AuthenticationError`, ...). ccxt's own advice for a timed-out
`createOrder` is to query first, not to resend. `maxRetriesOnFailure` defaults to 0; keep it at 0 for orders.

### 2.5 ccxt: what is really sent [probe]
We ran `create_order` and `fetch_order` with the network function replaced by a recorder and the unified
`clientOrderId` parameter:

- **binance spot, USD-M**. Create: id reaches venue as: `newClientOrderId` ok. Lookup with the same unified param:
  `origClientOrderId` ok. Fix: none.
- **okx**. Create: id reaches venue as: `clOrdId` ok. Lookup with the same unified param: `clOrdId` ok. Fix: none.
- **hyperliquid**. Create: id reaches venue as: `c` (cloid) ok. Lookup with the same unified param: `oid` = cloid ok.
  Fix: none.
- **bybit**. Create: id reaches venue as: `orderLinkId` ok. Lookup with the same unified param: **sent as unknown
  `clientOrderId`, `orderId` empty**. Fix: pass `orderLinkId`.
- **kraken spot**. Create: id reaches venue as: `cl_ord_id` ok. Lookup with the same unified param: **sent as
  `userref`**, a different integer field. Fix: pass `cl_ord_id`.
- **coinbase**. Create: id reaches venue as: **dropped**; ccxt sends its own `ccxt-<uuid>`. Lookup with the same
  unified param: no lookup by client id. Fix: create with `client_order_id`; list and match.
- **deribit**. Create: id reaches venue as: **passed as unknown `clientOrderId`**. Lookup with the same unified param:
  same. Fix: create with `label`; `get_order_state_by_label`.
- **alpaca**. Create: id reaches venue as: `client_order_id` ok. Lookup with the same unified param: **unknown
  `clientOrderId` on the list endpoint**. Fix: list (`status=all`) and match.

Other observed behaviour:
- **Alpaca flags are not checked.** `postOnly` and `reduceOnly` go out as unknown JSON fields; the adapter must deny
  them.
- **Coinbase `reduceOnly=True` becomes another action.** With `clientOrderId` set, a limit sell went to
  `/orders/close_position` **without the limit price**; without it ccxt raises `ArgumentsRequired`.
- **Hyperliquid signs extra actions.** Before the first order ccxt posts `approveBuilderFee` (0.01%, address
  `0x6530...30a6`), then `setReferrer` code `CCXT1`, then attaches the builder to every order. `builderFee=False` still
  signs an approval, at 0%, and still attaches the builder. Same on testnet. Only overriding `initialize_client()` to do
  nothing left a clean single `order` call. Setting the options `approvedBuilderFee=True` and `refSet=True` stops both
  extra signatures but still attaches the builder, at 0.01% or, with `builderFee=False`, at 0%. Hyperliquid says the
  approval must be signed by the main wallet, not an agent wallet. If the venue refuses it, ccxt swallows the error and
  sends the order without a builder [code, and a simulated refusal]; `setReferrer` is still signed.
  The approval is **tried again before every order** while it is refused: one wasted signed action per submit.
- Broker or partner ids are attached by default on Binance (in generated ids), Bybit, OKX and Alpaca (partner header).
- Market orders on Hyperliquid are emulated as IOC limits with 5% default slippage. We send our own marketable limit
  instead.

### 2.6 Test environments, and whether an account is needed
- **Alpaca**. Environment: paper, spot crypto included. Needs: **email sign-up only, "anyone globally"**. Status
  today: [doc].
- **Binance**. Environment: spot testnet; demo (spot and futures). Needs: GitHub login; Binance account. Status today:
  time endpoints answered 200 [probe].
- **Bybit**. Environment: testnet; demo on mainnet data. Needs: demo needs a mainnet login. Status today: 200 [probe].
- **OKX**. Environment: demo trading, header plus demo key. Needs: OKX account. Status today: 200 [probe].
- **Deribit**. Environment: test.deribit.com. Needs: separate test account. Status today: 200 [probe].
- **Hyperliquid**. Environment: testnet. Needs: wallet; the faucet requires a **prior mainnet deposit**. Status today:
  200 [probe].
- **Coinbase Advanced**. Environment: **static mock**, no authentication, canned answers. Needs: nothing. Status
  today: 200 without a key [probe].
- **Kraken spot**. Environment: no sandbox in ccxt; `AddOrder` has `validate=true`. Needs: live key. Status today:
  [doc].
- **Kraken futures**. Environment: demo-futures.kraken.com. Needs: email sign-up per the support page. Status today:
  the API URL ccxt uses returned **301 to a marketing page** [probe]; do not rely on it.

Public data from the testnets needs no account, so instrument parsing can be probed; test prices are not real markets.

Alpaca paper is the cheapest true end-to-end test: LMT, MKT, STP LMT with GTC or IOC, no shorts, USD 200k per order.
It fills at the quote **without checking size** and gives random partials 10% of the time, so its P&L is optimistic.
Live crypto is limited by region; the region page returned 404. Fees 15/25 bps maker/taker at the first tier.

Other brokers with free crypto paper trading: none was checked beyond IBKR and Alpaca, so none is claimed.

### 2.7 Idempotency: what each venue promises
- **Binance spot**. Id rule: unique among **open** orders; the same id is accepted again **once the previous one is
  filled**. Consequence: a blind retry after a fast fill doubles the position.
- **Coinbase**. Id rule: a duplicate id returns the existing order, nothing new is created. Consequence: the only real
  idempotency found.
- **Kraken spot**. Id rule: "uniquely identifies an **open** order"; UUID, 32 hex, or free text up to 18 characters.
  Consequence: same hazard as Binance.
- **Bybit**. Id rule: "should be unique", max 36. Consequence: reuse window not stated.
- **OKX**. Id rule: alphanumeric, max 32. Consequence: duplicate rule for orders not verified (the 60 s rule on that
  page is for a loan endpoint).
- **Deribit**. Id rule: `label`, max 64, a **group tag, not unique**. Consequence: no protection at all.
- **Hyperliquid**. Id rule: `cloid`, `0x` + 32 hex; the signed nonce cannot be replayed. Consequence: duplicate-cloid
  rule not found.
- **IBKR TWS**. Id rule: `orderRef`, not unique. Consequence: no protection; `orderId` rejects only while the counter
  is honest.
- **Alpaca**. Id rule: `client_order_id` accepted. Consequence: length limit and duplicate rule not verified.

Canonical id [design]: **32 lowercase hex characters** (UUID4 without dashes), rendered per venue (`0x` prefix on
Hyperliquid). It fits every documented limit above. It carries no strategy name: the mapping lives in the journal.

Expiry fields limit late arrival: Hyperliquid `expiresAfter` (a stale cancel costs 5x rate weight), OKX `expTime`,
Kraken `deadline` (2 to 60 s). Use them when available. Binance futures documents that some 503 replies mean "status
unknown" [snippet].

### 2.8 Precision and limits
Use `Decimal` for price and size at the boundary, never float modulo. Rules [doc]:
- Binance: `price % tickSize == 0`, `qty % stepSize == 0`, min/max, and a minimum notional.
- Hyperliquid price: valid if integer; otherwise at most **5 significant figures** and at most `M - szDecimals`
  decimals, M = 6 for perps, 8 for spot. Size at most `szDecimals` decimals. Minimum order USD 10. There is **no fixed
  tick**, and the `price` precision of 1.0 that ccxt reports for BTC holds only near the current price. The instrument
  needs a price *rule*, not a tick number.
- IBKR: `minTick` is the smallest tick on any price; the true ladder is `reqMarketRule`.

Quantise toward safety [design]: size always floors to the step; a buy limit floors and a sell limit ceils to a valid
price; re-check the minimum notional **after** rounding; below the minimum returns DENIED, never rounds up.

Units differ: OKX BTC-USDT-SWAP counts contracts of 0.01 BTC; Deribit BTC-PERPETUAL is in USD, step 10; CME in
contracts of 5 or 0.1 BTC. `notional = qty * multiplier * price` (linear) or `qty * multiplier` (inverse, USD). A
wrong unit is a 100x error, so the unit is a required field of `InstrumentSpec`.

Snapshot of minimums on 2026-12-24 [probe]: Binance spot BTC 0.00001 and 5 USDT; Binance USD-M 0.001 and 50 USDT;
Bybit 0.001 and 5; Kraken 0.00006; Hyperliquid USD 10. Always load them; never store them in code.

Rate limits [doc]: Hyperliquid 1200 weight/min per IP, exchange weight `1 + floor(batch/40)`, **and per address 1
request per USDC traded** plus a 10,000 buffer, so a passive quoter with few fills runs dry. Kraken spot counter
thresholds 60 / 125 / 180 with decay 1 / 2.34 / 3.75 per second. Binance 429, then 418 ban; honour `Retry-After`.
Deribit uses credits per sub-account; since 2026-11-19 `ticker` and order book calls share 1 request per second, burst
5, so a price collar on Deribit needs a WebSocket mark or the one-call book summary.

Post-only is `LIMIT_MAKER` (Binance spot), `GTX` (USD-M), `post_only` (OKX), `PostOnly` (Bybit), `oflags=post`
(Kraken), `Alo` (Hyperliquid), `post_only` + `reject_post_only` (Deribit): ccxt mapped all of these from
`postOnly=True` [probe]. IBKR spot crypto: none found. `reduceOnly` was mapped on Binance USD-M, Bybit, OKX, Kraken
futures, Deribit, Hyperliquid.

### 2.9 Native SDKs
- **`hyperliquid-python-sdk`**. Version: 0.24.1, MIT, py >= 3.9. Use?: **yes, as the fallback** if the ccxt override
  breaks: cloid, `schedule_cancel`, `expires_after`, no builder by default. Also exposes withdrawals.
- **`coinbase-advanced-py` 1.8.4 / `python-kraken-sdk` 3.5.1**. Version: Apache-2.0. Use?: later. Latest versions
  conflict on `websockets`; uv resolves both only by dropping Kraken to 3.1.1 [probe].
- **`binance-sdk-*`, `pybit` 5.18.1, `python-okx` 0.4.5**. Version: MIT. Use?: no; ccxt covers create and lookup.
- **`deribit-api`**. Version: 2017. Use?: no, dead; use ccxt implicit methods.
- **`alpaca-py` 0.45.0**. Version: Apache-2.0. Use?: no; ccxt has the paper host.

### 2.10 How the others do it
**NautilusTrader** (LGPL-3.0, PyPI 1.231.0, Python >= 3.12) [doc, develop branch, may be ahead of the release]. The
best reference. Order states INITIALIZED, DENIED, SUBMITTED, ACCEPTED, REJECTED, PENDING_UPDATE, PENDING_CANCEL,
PARTIALLY_FILLED, FILLED, CANCELED, EXPIRED (plus emulation, trigger and void states). Local refusal (DENIED) is
distinct from venue refusal (REJECTED). Submits are sent once unless a repeat is provably safe, and its docs admit
Bybit and Kraken spot can still send twice. Default `RetainUnresolved`: **a timeout alone never closes an order**.
Startup reconciliation runs before strategies; an explicit position report wins; a missing report is not a flat
position. Trading state ACTIVE / REDUCING / HALTED. Pre-trade checks: precision, min/max, max notional per order,
balance, submit rate. Its own IBKR test tool needs two separate opt-ins, one to connect and one to send. It documents
that persistence is asynchronous, so a crash can lose the record of a sent order. We can do better cheaply with a
synchronous journal.

**freqtrade** (GPL-3.0) [doc]. `dry_run` defaults to true, needs no keys, uses a simulated wallet, and only read calls
reach the venue. A separate database for dry and live. Secrets in a second config file. Protections: stop-loss guard,
max drawdown, cooldown.

**hummingbot** (Apache-2.0, no Windows wheel) [code]. The kill switch is a profitability threshold polled every 10 s,
and an exception in the check is only logged, so it **fails open**. After more than 3 "not found" answers an order is
marked failed but kept in a "lost orders" list, still able to receive fills. Copy the lost list; do not copy the
fail-open switch.

GPL and LGPL projects are design references only: copy no code. None should be a dependency.

### 2.11 Traps for backtest, paper and live consistency
- **Fill look-ahead.** A decision made at the close of bar t may fill at the earliest from the open of t+1.
- **Touch is not a fill.** A paper limit order fills only when price trades *through* it. Touch fills inflate maker
  strategies.
- **Paper must pay**: fees by maker/taker, funding at each venue timestamp for perps, and the CME calendar.
- **Marks**: use mark or mid for limits; a last price from a thin venue can defeat a collar. Stale reference = refuse.
- **Legging risk** (row A3): cash-and-carry across IBKR and a CEX is two independent orders. No atomicity exists. Send
  the less liquid leg first, size the second from actual fills, cap the unhedged time and notional.
- **24/7 CME**: any calendar with a Friday to Sunday close must switch on 2026-05-29. The date rests on one CME release
  seen in two outlets, with no CME page opened; the second outlet gives a start at 16:00 CT and a two-hour maintenance
  window each weekend. Schwab gives 17:30 ET and a daily pause from 17:00 to 17:02 ET [snippet]. IBKR's micro bitcoin
  page still shows the old hours. The design does not depend on it: the calendar is versioned data either way, and it
  needs these pauses.
- **Deribit speed bump** (release of 2026-12-08): on some instruments an order is held before it enters the book; "a
  cancelled speed-bumped order can still trade". This is one more late fill after a cancel; 4.2 already allows it.

## 3. Requirement rows and claims covered
Rows of the requirements file. Most name topics, not facts, so the verdict is about what this layer can deliver.

- **A1 market making, cross-venue hedge: partly.** Post-only and L2 exist on the venues probed; the Hyperliquid
  address limit and REST latency bind a small quoter; the hedge is a second, non-atomic order. [S17]
- **A2 private order flow, "very high entry barrier": unverifiable here.** Not researched; needs no v1 connector.
- **A3 cash-and-carry, funding arbitrage: partly.** Every leg has a connector, no combination is atomic; IBKR spot has
  a USD 1.75 minimum and no shorts. [S1], [S9]
- **A4 volatility on Deribit: confirmed as reachable.** ccxt plus a public testnet; ids must go in `label`. [S15],
  [S19]
- **A8 counterparty risk, off-exchange custody: partly.** Key scopes and sub-accounts are in our control; custody
  products were not researched. [S18], [S19]
- **C1, C5 CME futures and options: confirmed** as tradable at IBKR with permission and a data subscription. [S5] to
  [S7]
- **C2 predict-only steps when TradFi is closed: partly.** Holds for equities and rates. By the release in S14, CME
  crypto has had no weekend close since 2026-05-29. [S14]
- **C3 conditioned CME gap: partly.** Weekend gaps end on that date; usable as history only. One CME release. [S14]
- **C8 execution layer with a no-trade zone: confirmed** as feasible; the fee formula in 2.1 gives a floor. [S9]
- **C9 24/7 versus session calendars: partly.** Right in general; CME crypto changed regime. One CME release. [S14]

Questions from the research brief (not claims of the requirements file):

- IBKR spot through Paxos and Zero Hash: confirmed, 21 tokens. [S3]
- Brazil and US residents eligible for IBKR spot: confirmed as "might be eligible". [S2]
- `ib_insync` still maintained: no, last release 2023-07-02. [S8], [S13]
- ccxt unifies client order ids and sandbox access: no, see 2.4 and 2.5. [S15]
- IBKR paper without a funded account: no. [S11]
- IBKR paper simulates spot crypto: unverifiable.

## 4. Recommendation

### 4.1 The broker protocol
Synchronous, because the core is batch pandas and signals are daily to hourly. Adapters may run an event loop inside.

```text
Broker (Protocol)
  capabilities() -> Capabilities          venue, environment (paper|testnet|live), order types, TIFs, flags, quote_qty,
                                          short, lookup_by_client_id, dead_man, id_uniqueness (none|open|always)
  instruments() -> Mapping[symbol, InstrumentSpec]
  submit(OrderRequest) -> OrderState      never raises for a venue refusal; returns REJECTED, or SUBMITTED+unresolved
  cancel(client_id) -> OrderState
  cancel_all(scope = own | account) -> list[OrderState]
  order(client_id) -> OrderState | None   None = the venue answered "no such order"; a failed query raises
  open_orders() -> list[OrderState]
  fills(since) -> list[Fill]              plus history_complete: bool
  positions() -> list[Position]           an absent symbol is "not reported", not zero
  balances() -> list[Balance]
```
- `OrderRequest` (frozen): `client_id, symbol, side, qty XOR quote_qty, type (LMT|MKT), limit_price, tif
  (GTC|IOC|DAY), post_only, reduce_only, expires_at, reason`. A flag the venue lacks is **DENIED locally, never
  dropped**.
- `InstrumentSpec` (frozen): `qty_unit (base|contract|quote), multiplier, inverse, qty_step, price_rule, min_qty,
  min_notional, expiry, calendar`.
- `Fill` (frozen): `venue_trade_id, client_id, venue_order_id, qty, price, fee, fee_currency, liquidity, ts`.
- MKT is sent as an IOC limit at `ref * (1 + s*collar)`, s = +1 buy, -1 sell, wherever the venue allows it. IBKR spot
  supports LMT IOC, so one path serves all three brokers and the `cashQty` asymmetry disappears.
- No amend in v1: cancel, confirm, submit. No withdraw or transfer method **anywhere** in the package.

### 4.2 Order state machine
```text
NEW --local check fails--> DENIED (terminal, never sent)
NEW --journaled, sent--> SUBMITTED --ack--> ACCEPTED --fill--> PARTIALLY_FILLED --> FILLED
SUBMITTED --venue refusal--> REJECTED        SUBMITTED --immediate fill--> PARTIALLY_FILLED | FILLED
ACCEPTED | PARTIALLY_FILLED --cancel sent--> PENDING_CANCEL --> CANCELED | FILLED | (cancel refused) previous state
ACCEPTED | PARTIALLY_FILLED --> CANCELED | EXPIRED (venue initiated)
```
- `unresolved: bool` is a flag on SUBMITTED and PENDING_CANCEL, set by a timeout or disconnect. **It is not a state
  and never becomes terminal by itself**: only venue evidence or a journaled operator decision clears it.
- Late fills are legal after CANCELED and EXPIRED: `filled_qty` updates; if it reaches `qty` the state becomes FILLED.
- Invariants: `0 <= filled <= qty` (an overfill raises an alarm and halts, and is recorded, not hidden); `filled`
  never decreases except by an explicit correction; fills are unique by `(venue, account, symbol, venue_trade_id)`.

| Ours | IBKR | ccxt `status` |
|---|---|---|
| SUBMITTED | ApiPending, PendingSubmit | none; from our own send |
| ACCEPTED | PreSubmitted, Submitted (filled = 0) | open, filled = 0 |
| PARTIALLY_FILLED | Submitted, filled > 0 | open, filled > 0 |
| PENDING_CANCEL | PendingCancel, PreCancelled | none; from our own send |
| FILLED | Filled | closed |
| CANCELED / EXPIRED | Cancelled, ApiCancelled | canceled / expired |
| REJECTED | Cancelled or Inactive **with an error and no fill** | rejected, or `ExchangeError` on create |

`Inactive` without an error is unresolved, not done.

### 4.3 Submit algorithm
1. Build and quantise; run the pre-trade checks; on failure write DENIED and stop.
2. Append the intent (`client_id`, full request, environment) to the journal and `fsync`. **If this fails, do not
   send.**
3. Send once, with library retries off.
4. Definite answer: journal it. `NetworkError`, timeout, 5xx or unparsable answer: set `unresolved` and look up by
   `client_id` with back-off.
5. Found: adopt. Not found: **stay unresolved**, because the request may still be in flight. Resend only the *same*
   id, and only where `id_uniqueness = always` (Coinbase), or after `expires_at` has passed on a venue that enforces
   it, with a complete lookup of open, closed and fills.
6. While an order is unresolved, no new risk in that symbol; its full quantity counts as filled in the worst direction
   for limits.

### 4.4 Safety layer (wraps any broker, so paper runs the same path)
Default numbers are design choices, not taken from a source; the user must set them for live.

- **Default**: `PaperBroker`; no key is read; `mode = "paper"` when the config is silent
- **Dry run**: real venue reads, full checks, writes the payload to the journal, never sends. Order endpoints are
  blocked at the transport
- **Live opt-in**: three independent facts: config `mode = "live"`; environment variable naming the **exact account
  id**; CLI flag `--live`. The API service never sends live in v1
- **Environment check**: on connect, compare the expected environment with the port or host **and** the account id
  returned. IBKR ports: paper 7497 / 4002, live 7496 / 4001. A mismatch is fatal
- **Limits**: `max_order_notional`, `max_position_notional` per symbol, `max_gross_notional`, `max_open_orders`,
  `max_orders_per_minute`, `max_daily_loss`. No default in live: a missing limit is a config error
- **Position check**: `abs(position + open buys or sells + unresolved + this order) * multiplier * mark <= limit`,
  worst side; inverse contracts drop `mark`
- **Price collar**: `abs(limit / ref - 1) <= collar`, and the age of `ref` below `max_ref_age`. A missing or stale ref
  denies
- **Rate**: token bucket below the venue limit; keep a reserve for cancels
- **Trading state**: ACTIVE, REDUCING (only orders that shrink a position), HALTED (cancels and queries only)
- **Kill switch**: a `HALT` file plus `halt` CLI command, checked before every send; journaled; survives restart;
  cleared only by hand. An error in the check means HALTED (**fail closed**). It cancels our own orders; it does not
  flatten unless asked, since flattening into a crash is itself a risk
- **Dead-man switch**: where the venue has one: Kraken (60 s timeout, refresh every 15 to 30 s), OKX (10 to 120 s),
  Hyperliquid (at least 5 s ahead, max 10 triggers a day). Deribit cancels on disconnect only over WebSocket. It
  cancels **every order of the account**, so use a dedicated sub-account
- **Keys**: read and trade scopes only, **withdraw off**, IP allowlist, one key per process and sub-account. OKX trade
  keys without an IP expire after 14 idle days. Deribit: request `wallet:none`. Hyperliquid: agent wallet only, never
  the main key
- **Secrets**: environment variables, optionally `keyring`; never in TOML; wrapped in a type whose `repr` is masked;
  ccxt `verbose` off, since it logs requests
- **Audit log**: append-only JSONL per day and environment: intent, request, answer, state change, fill, check result,
  config hash, library versions. Paper, testnet and live journals are separate paths

The IBKR key-scope equivalent: "Read-Only API" on in TWS for every non-trading use, and `readonly=True` in
`ib_async.connect`.

### 4.5 Restart reconciliation, before any new order
1. Load the journal; list non-terminal and unresolved orders. State stays HALTED until step 6.
2. Query open orders, then fills since the last journaled fill minus an overlap, then positions, then open orders
   again. If the two open-order lists differ, repeat.
3. Match by client id, then venue id. Unknown venue orders are **external**: reported, counted in limits, never
   cancelled automatically.
4. Apply unseen fills, deduplicated. A local open order that is missing gets a single lookup; a negative answer keeps
   it unresolved.
5. Compare `sum(journal fills) + opening position` with the venue position, tolerance half a step. An explicit report
   wins, and the difference is journaled as an adjustment with no P&L claim. An absent report is not zero. If fill
   history is incomplete (IBKR: only since midnight), say so.
6. No unresolved item: go to ACTIVE. Otherwise REDUCING, or stay HALTED until the operator acknowledges.

### 4.6 What to build
Admission rule for a trading venue: create, and lookup by client id (direct or by list and match), pass the golden
test, **and** a no-money environment is reachable without a deposit.

**v1**
- Protocol, state machine, journal, risk wrapper, reconciliation. Data: none. Free.
- `PaperBroker`: L2 walk, bar or trade-through fills, fees, funding, latency, fault injection. Data: public books or
  stored bars. Free.
- `CcxtBroker` for **Binance** (spot testnet, GitHub login), **OKX** (demo, OKX account) and **Alpaca paper** (email
  only, spot only, the cheapest end-to-end check). Free.
- `IbkrBroker` for CME futures, paper port by default. **Exception to the admission rule**, because IBKR is the first
  target: it needs a funded Pro account; delayed data is free, live data is paid. Until an account exists it is tested
  only against a fake client and must be labelled experimental.

**v1.1**
- IBKR spot crypto, LMT only, once open point 2 (does paper accept `CRYPTO`?) is answered.
- Bybit (testnet or demo) and Deribit (testnet, row A4) through quirk records.
- Hyperliquid with the `initialize_client` override: golden tests are free, but the testnet faucet needs a prior
  mainnet deposit, so it fails the admission rule until the user has funded a wallet.

**Later**
- Coinbase and Kraken spot (no usable sandbox); WebSocket order streams; amend; multi-leg executor; Flex cross-check;
  native Hyperliquid SDK.

**Leave out**
- IBKR Web API (manual daily login); `ib_insync`; PyPI `ibapi`; Kraken futures demo.
- NautilusTrader, freqtrade or hummingbot as dependencies (licence, Python >= 3.12, no Windows wheel, scope).
- MEV and private order flow execution (row A2); FIX; any withdraw or transfer call; live orders from the HTTP
  service.

Quirk record (TOML): `create_id_key, lookup_id_key, id_render, id_uniqueness, dead_man, sandbox_method,
reduce_only_ok, init_override`. Packaging: `ibkr = ["ib_async>=3.1,<4; python_version >= '3.11'"]`, with a clear
`DependencyError` on 3.10; `ccxt = ["ccxt>=4.5.98,<4.6"]`.

## 5. Tests with a planted answer (offline and without an account unless marked)
- **Golden payloads: recorded markets fixture plus stub transport, per venue**: tables in 2.5; exactly **one**
  state-changing call per submit (Bybit may add an account-type read); Hyperliquid shows no `approveBuilderFee`
- **Fake venue accepts, then drops the answer**: exactly one venue order, state ACCEPTED after lookup, one journal
  intent
- **Same, but fills before the lookup, on a venue with "unique among open" ids**: one order; a naive retry must
  produce two (proves the test can fail)
- **Crash injected between each pair of steps in 4.3**: after restart: no duplicate, position equals venue position
- **Journal write fails**: nothing sent
- **Duplicate, reordered and late fills; cancel racing a fill**: final quantity equals the sum of unique trade ids,
  for every permutation
- **State machine property test**: no transition out of a terminal state except by a late fill
- **Hyperliquid price rule (documented examples, perps)**: 1234.5 ok, 1234.56 no, 0.001234 ok, 0.0012345 no;
  szDecimals = 1: 0.01234 ok, 0.012345 no; 123456 ok; derived from the rule: 12345.6 no
- **Hyperliquid weight**: batch of 79 -> 2; single -> 1
- **Kraken counter**: 50 orders then 10 s at 2.34 -> 26.6
- **IBKR lines**: commissions 500, equity 1,245,000 -> 124; 16 and 950,000 -> 100
- **IBKR spot fee, r = 0.18%**: 100 -> 1.00; 500 -> 1.75; 1000 -> 1.80
- **Book walk**: asks (100, 1), (101, 2); buy 2 -> VWAP 100.5; an IOC with limit 100 fills 1 and cancels 1
- **Identity**: cash + position * mark - fees + funding = equity at every step; paper equals the backtest on the same
  bars and costs
- **Look-ahead**: shifting the future of the series leaves all earlier paper fills unchanged
- **Units**: the same USD 10,000 exposure as base, OKX contracts, Deribit USD and MBT gives the same notional within
  one step
- **Kill switch**: HALT file present, unreadable, or check raises: zero sends, cancels still pass
- **Live gate**: all 8 combinations of the three opt-ins: only one sends
- **Secret leak**: a sentinel secret never appears in logs, journal, `repr` or tracebacks
- **Coinbase static sandbox**: optional network test without an account: request and response shapes only

Optional suites, off by default behind markers: `testnet` (demo keys) and `ibkr_paper` (gateway running). Never in CI.

## 6. Sources
All opened for this study, over https. Paths that start with `/docs/` are on www.interactivebrokers.com.

- **S1** interactivebrokers.com/docs/tws-api/order-types/limitations.md and /docs/web-api/order-types/limitations.md:
  spot order types and TIF; paper caveats
- **S1b** interactivebrokers.com/support/faq/content/1687427595: TIF matrix, including `Minutes`
- **S2** interactivebrokers.com/support/faq/content/182858938: country list, exclusions
- **S3** interactivebrokers.com/support/faq/content/27273598: tokens per provider; IB-IE exclusion
- **S4** interactivebrokers.com/docs/tws-api/contracts/cryptocurrency.md: contract fields, conids, ZEROHASHE
- **S5** interactivebrokers.com/support/faq/content/cryptocurrency-products-offered-1163257141: futures symbols, ETPs,
  Coinbase nano
- **S6** interactivebrokers.com/support/faq/content/trade-cme-bitcoin-futures-options-150355478: BRR, multiplier 5,
  permissions, FCA limit
- **S7** interactivebrokers.com/support/faq/content/cryptocurrency-products-market-data-1112366729;
  /docs/market-data/faq.md, market-data-lines.md, tws-data-vs-api-data.md: subscriptions, licence, lines
- **S8** github.com/ib-api-reloaded/ib_async README.md, docs/changelog.rst: versions, protocol change
- **S8b** quantconnect.com/forum/discussion/21871: user-posted IBKR notice: 1039.1 ends 2026-12-15, minimum 1050.1
- **S9** interactivebrokers.com/crypto; /en/trading/cme-micro-bitcoin.php: spot fee; MBT specification
- **S10** /docs/tws-api/doc/: orders/place-order, orders/cancel-order, orders/modify-order,
  order-management/{order-status, open-orders, completed-orders, execution-details}, pacing-limitations,
  tws-settings/*, download-the-tws-api, notes-limitations/requirements: traps in 2.3, pacing, Python 3.11, pip not
  supported
- **S11** ibkrguides.com/clientportal/aboutpapertradingaccounts.htm: paper account rules
- **S12** /docs/web-api/: trading/usage-and-availability/pacing-limitations.md,
  trading/orders/order-reply-messages.md, v1/endpoints/orders/place-order-reply-confirmation.md,
  authentication/cpgw/client-portal-gateway-faq.md,
  api-reference/trading/trading-orders/submit-new-order.md: Web API limits, login, `cOID`
- **S13** pypi.org/pypi/{package}/json: versions, licences, Python floors
- **S14** finviz.com/news/358591/... (copy of the CME release of 2026-06-01): 24/7 live since Friday 29 May; the short
  URL without the title is a 404. bitcoinmagazine.com/news/cme-group-goes-live-with-24-7-crypto: start time,
  maintenance. cmegroup.com did not answer
- **S15** ccxt 4.5.98 package source; github.com/ccxt/ccxt wiki Manual (through Context7): coverage, payloads, error
  advice
- **S16** github.com/binance/binance-spot-api-docs: rest-api.md, filters.md, demo-mode/general-info.md: id reuse,
  filters, demo
- **S17** hyperliquid.gitbook.io/hyperliquid-docs: exchange-endpoint, tick-and-lot-size, nonces-and-api-wallets,
  rate-limits-and-user-limits, testnet-faucet, builder-codes: cloid, tick rule, limits, dead-man switch, faucet,
  builder approval
- **S18** okx.com/docs-v5/en: demo header, permissions, expTime, cancel-all-after
- **S19** docs.deribit.com/articles: order-management-best-practices, access-scope,
  connection-management-best-practices, deribit-quickstart; api-reference/trading/private-buy: label, scopes, cancel
  on disconnect, testnet
- **S19b** docs.deribit.com/changelogs/jsonrpc.md: speed bumps, 1 request per second on `ticker` and `get_order_book`
- **S20** docs.kraken.com/api/docs: rest-api/add-order, rest-api/cancel-all-orders-after, guides/spot-ratelimits;
  support.kraken.com/articles/360024809011: cl_ord_id, validate, timer, counter, futures demo
- **S21** bybit-exchange.github.io/docs/v5/order/create-order, /v5/demo: orderLinkId, demo
- **S22** docs.cdp.coinbase.com: advanced-trade-apis/sandbox, create-order: static sandbox, idempotent id
- **S23** docs.alpaca.markets/docs: crypto-trading, crypto-orders, paper-trading: paper rules, order types, fees
- **S24** github.com/nautechsystems/nautilus_trader docs/concepts (orders, execution, reconciliation) and
  docs/integrations/interactive_brokers.md, develop branch: state machine, policies, ports
- **S25** github.com/freqtrade/freqtrade docs/configuration.md, includes/protections.md: dry run, protections
- **S26** github.com/hummingbot/hummingbot kill_switch.py, client_order_tracker.py, in_flight_order.py: kill switch,
  lost orders

Seen only in search results: EEA launch, CME maintenance windows, IBKR futures commissions and margins, Binance
futures 503 meaning.

## 7. Open points
1. Python floor: raise the package to >= 3.11, or keep 3.10 with an IBKR extra that is unavailable there? We suggest
   3.11.
2. Does an IBKR **paper** account accept `CRYPTO` orders? Needs a funded account.
3. Which data subscription, if any, does IBKR spot crypto need through the API?
4. Does IBKR allow the CME crypto futures and options to residents of Brazil? Only the spot list was found.
5. Current official `ibapi` version and licence terms: the download page is rendered by script and was not read.
6. CME weekend trade-date and settlement rules under 24/7, which matter for basis and as-of joins. cmegroup.com timed
   out.
7. Duplicate-id behaviour on OKX, Bybit and Hyperliquid, and whether Binance USD-M follows the spot rule. Testable on
   demo accounts.
8. Settled in code: ccxt 4.5.98 handles a refused builder approval by dropping the builder (2.5). It repeats the refused
   call on every submit. Whether the venue refuses an agent key was not tested. The override stays the choice.
9. Kraken futures demo: retired, moved, or region-dependent redirect?
10. Venue access by residence (Binance, Bybit, OKX, Deribit, Hyperliquid) was not researched; it is a legal question
    for the user.

## 8. Verification (2026-12-24)
Second reader, asked to refute the file. Method: ccxt 4.5.98, ib_async 3.1.0 and the Hyperliquid SDK installed in a new
environment on 3.11; payload tests rewritten with a stubbed transport and dummy keys (nothing sent); pages downloaded
and searched for the quoted text; numbers recomputed.

**Changed**
| Was | Now | Basis |
|---|---|---|
| only the override stops ccxt's Hyperliquid extras | two options stop the signatures, not the tag | probe, source |
| agent key and builder approval: untested | refusal is swallowed, order goes without builder | source, simulation |
| Coinbase `reduceOnly` goes to `close_position` | only with a client id; otherwise it raises | probe |
| IBKR minimum binds "below about USD 1,000" | below 972 at 0.18%, below 1,458 at 0.12% | arithmetic |
| CME 24/7 date: one outlet | two outlets, same release; start times disagree (16:00 CT, 17:30 ET) | page opened |
| (missing) Deribit rate limit and speed bump | 1 per second on `ticker`; cancelled order can still fill | changelog |
| (missing) `PreCancelled` not known to `ib_async` | explicit fallback in the status map | code |

**Held**
- Client order ids: all eight venues behave as in 2.5 on create, six were also tried on lookup (not Hyperliquid,
  nor Coinbase, which has none); 5 of 8 fail on one or the other. `set_sandbox_mode` raises
  `TypeError` on Kraken spot and Coinbase. 105 exchanges. Exact pin `typing_extensions==4.16.0`.
- PyPI: versions, dates, licences and Python floors in 2.3, 2.4, 2.9 and 2.10; hummingbot has no Windows wheel.
- IBKR pages: conids, `ZEROHASHE`, TIF table and "no other order types", Brazil and US in the list, IB-IE exclusion,
  fee, paper rules, data lines (124 and 100), executions since midnight, `Inactive`, no automated login, Python 3.11.
- Venue pages: Binance id reuse, Coinbase duplicate id, Kraken `cl_ord_id`, deadline and timer, Hyperliquid tick rule,
  weights, `expiresAfter` and dead-man limits, OKX `expTime`, key expiry and timer, Alpaca paper rules.
- Minimums of Binance spot, USD-M and Bybit; Kraken futures demo still answers 301; four testnet or sandbox hosts 200.

**Not re-checked:** anything that needs an account (IBKR paper with `CRYPTO`, duplicate ids on demo venues), hummingbot,
freqtrade and NautilusTrader internals, IBKR market-data licence text, auto-resubmission default, Web API pacing.

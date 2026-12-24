# NautilusTrader for paper and unattended live trading

Date: 2026-12-24. Question: can NautilusTrader carry paper and live trading at Binance, OKX and IBKR, then Bybit,
Hyperliquid and Deribit, on Windows, without any order path around our limits and journal?

Marks: **[run]** executed for this note, **[code]** read in the source of that tag, **[doc]** documentation of that
tag, **[page]** web page or API, **[snippet]** search result only. Versions: **v1** = 1.231.0 on Python 3.12.10;
**v2** = 2.0.0rc11 on Python 3.13.14. A fact without a version holds for v2. No key, signature, account or order was
used: every experiment ran on a scripted fake venue or on public market data.

## 1. Verdict

1. **Usable, with one decision first: the Python floor.** The latest stable release, 1.231.0, is "intended to be the
   final 1.x release" [doc]. The maintained line is v2, a release candidate that needs **Python >= 3.13** [page]. The
   author has decided `>=3.12`. That floor can stay: Nautilus goes into an optional extra with the marker
   `python_version >= "3.13"` and one exact v2 version, and event backtest, paper and live run on 3.13. On 3.12 only the
   frozen line exists. The author has to confirm the second interpreter (open point 1).
2. **No real order in v2 until 2.0.0 is final or the author accepts a release candidate.** Breaking changes continue
   during the candidates [page]. Backtest, paper and demo can start now.
3. **The gate cannot sit inside Nautilus in v2.** Native clients are final Rust classes, the risk engine cannot be
   subclassed and the runtime message bus cannot be hooked [run, code]. The only position that covers every path with
   native adapters is structural: one executor class of ours is the only component that may send, user strategies
   return weights and never touch an order method, and a factory of ours is the only way to build a node. In v1 a gate
   in a client subclass or at the bus endpoint did see every order [run], but that line is frozen.
4. **The native defaults are good.** An unanswered order stays unresolved and is not declared rejected; a failed
   position report stops the start [run]. In v1 the same case ends in a false `REJECTED` [code]. **One default is not
   good: the periodic checks of open orders and positions are off** [run, doc]; switch them on (2.3).
5. **Our own journal stays necessary.** Nautilus persists asynchronously and promises no exactly-once sending [doc].
6. **A window without a stop exists** at Binance, OKX, Deribit and Hyperliquid, because their adapters send the stop
   after the entry fill. Bybit can attach it to the entry. Emulated orders give no protection after a crash.
7. **The limits exclude some instruments.** With 25 USD per order, BTC perpetuals at Binance USD-M (smallest valid
   order 0.002 BTC, about 96 USD) and at Bybit (0.001 BTC, about 48 USD) cannot be traded [run]. One CME micro bitcoin
   contract is 0.1 BTC, about 4,800 USD: **IBKR futures cannot trade live under these limits** and stay paper only.
8. **Paper is not complete.** The sandbox has no funding and no liquidation, and **a stop on the mark price is accepted
   but never triggers** [run]. Our ledger must book funding and liquidation; paper stops need another trigger.
9. **For a resident of Brazil, assume spot only.** Binance states that it does not offer derivatives to residents, OKX
   that it may restrict them, Bybit that it restricts what local rules do not permit [page, 2.2]. Perpetuals stay in
   backtest, paper and demo until the author's own account shows that they are allowed. Spot changes the stop, the exit
   and the restart (2.5).
10. **Never run a backtest on the thread of the live node.** It silently cuts the order path (2.4) [run].

## 2. Findings

### 2.1 Versions and licence

| | v1 | v2 |
|---|---|---|
| Latest on PyPI [page] | 1.231.0, 2026-08-02 | 2.0.0rc11, 2026-12-14 |
| Python [page] | >= 3.12, < 3.15 | >= 3.13, < 3.16 |
| Windows wheel [page] | cp312 to cp314, about 113 MB | cp313 to cp315, about 79 MB |
| Core | Cython and Rust | Rust with PyO3; Python is a surface |
| Future | critical security backports only | target of all work |

- The security branch `develop_v1` had no commit after 2026-08-02 when checked [page]. The cut-over to 2.0.0 depends
  on gates and has no date [page, RFC 4042]. After 2.0 a formal deprecation process is promised [page].
- Both import as `nautilus_trader`, so they can never share an environment [doc]. Names changed: `TradingNode` became
  `LiveNode`, cancel and modify take a `client_order_id` [doc].
- Licence LGPL-3.0. We import it as an optional dependency and copy no source. This is not legal advice. The trademark
  policy also requires a disclaimer in the README (backtest note, 2.9) [doc].

### 2.2 Adapter matrix (v2)

All six are native Rust clients configured from Python. The "Python config path" only fills in the config; there is no
Python execution client to extend, except one that we would write in full.

| Venue | Products | Test environment | Stop types at the venue | Trigger |
|---|---|---|---|---|
| Binance spot | spot | testnet, demo | stop market, stop limit [code] | last |
| Binance futures | USD-M, COIN-M | testnet, demo | stop market, stop limit, trailing | last or mark |
| OKX | spot, margin, swap, futures, option | demo | stop, touched, trailing (algo) | last, mark, index |
| IBKR | what the account allows | paper port | stop, stop limit, trailing | broker method |
| Bybit | spot, linear, inverse, option | testnet, demo | stop market, stop limit | last, mark, index |
| Hyperliquid | perpetual, spot, HIP-3, HIP-4 | testnet | stop market, stop limit | **mark only** |
| Deribit | perpetual, future, option, spot | testnet | stop market, stop limit | last, mark, index |

Sources: [doc] of each adapter and [code]. At OKX the mark and index triggers are refused for cash spot. The Binance
spot client never reads the requested trigger type [code], so a mark trigger on spot is our job to refuse. The matrix
was not checked for v1.

| Venue | Reduce-only | Post-only | Client id | Attached stop or bracket |
|---|---|---|---|---|
| Binance spot | no | yes | prefix added, see below | OCO only; bracket denied |
| Binance futures | yes, not in hedge mode | yes | prefix added | bracket denied; `close_position` stop |
| OKX | swaps; refused for spot, option | yes | 32 letters and digits, **no hyphen** | not submitted |
| IBKR | **denied** | **denied** | order reference | native parent and OCA |
| Bybit | not for spot | yes | yes | **stop attached to the entry** |
| Hyperliquid | yes | yes | hash of our id | children held locally until the first fill |
| Deribit | yes | yes, as reject | label | none |

**Account settings and extra signed actions**

- Binance and Bybit change leverage, margin type or position mode **only when the config asks for it** [code]. OKX,
  Hyperliquid and Deribit never do; leverage is set by hand at the venue [doc, code]. We leave those fields empty and
  refuse to start when the venue's settings differ.
- **Hyperliquid adds a builder attribution by default** (zero fee), and orders fail without a one-time
  `ApproveBuilderFee` signed by the master wallet [doc]. Set `include_builder_attribution=False`.
- Hyperliquid's scheduled cancel (dead man) needs 1,000,000 USD of traded volume and cancels the whole account, stops
  included [doc]. Do not use it.
- Binance ids get a broker prefix; ids that are too long go without it [code]. OKX and Bybit carry a broker tag
  [code].
- `query_account(params={"action": "borrow"})` at Bybit **borrows money**: a query that changes state [doc]. The
  executor blocks `query_account`, and the API key must not have the borrow permission.
- **Keys are read from the environment on their own** when the config is silent [run: Binance, OKX and Bybit all named
  the missing variable]. **OKX uses the same variable, `OKX_API_KEY`, for demo and live** [run, code]. Pass
  credentials explicitly, start the process with a cleaned environment, and never add a native execution client in
  paper mode.

**Funding.** No live adapter emits a funding settlement event; it exists only in the backtest and the model [code].
The payment shows up as a balance change. Our ledger must fetch income records (for example Binance `/fapi/v1/income`)
with a read-only key and book them as `AccountEvent(funding)`.

**Smallest valid order against the limits** [run, public endpoints, BTC about 48,100 to 48,300 USD]. For Binance and
Bybit the minimum notional is rounded up to the lot step; for BTC at Binance this turns 50 into 96 USD.

| Instrument | Smallest order | At 25 USD |
|---|---|---|
| Binance USD-M BTCUSDT, BTCUSDC | 96 USD | **no** |
| Binance USD-M ETHUSDT / SOL | 20.31 / 5.43 USD | yes |
| Binance spot BTC, ETH | 5 USD | yes |
| OKX BTC-USDT-SWAP / ETH / BTC spot | 4.83 / 1.57 / 0.48 USD | yes |
| Bybit BTCUSDT / ETHUSDT | 48.13 / 15.63 USD | **no** / yes |
| Deribit BTC-PERPETUAL / BTC_USDC | 10 / about 4.8 USD | yes |
| Hyperliquid BTC | step 0.48 USD; venue minimum of 10 USD not verified | probably |
| CME micro bitcoin (0.1 BTC [snippet]) | about 4,800 USD | **no** |

558 of 561 Binance USD-M perpetuals can be traded with 25 USD; the exceptions are three BTC pairs. For ETH the order
must lie between 20.31 and 25 USD, so a small change of weight cannot be traded at all, and `planner` must report the
error that remains. All 796 spot pairs in USDT or USDC at Binance accept an order of 25 USD and a `STOP_LOSS` [run].

**Access from Brazil decides the product.** Size is not permission. Pages opened again for this note:

- **Binance**: "não pode oferecer e não oferece serviços de derivativos (incluindo futuros) a residentes no Brasil".
  Futures exist only in a separate ADGM account opened "por iniciativa própria" [page]. Default: spot.
- **OKX**: may restrict services in Brazil, "especificamente em relação aos nossos serviços relacionados a derivativos e
  P2P" [page]. Default: spot.
- **Bybit**: "Access to products that are not permitted locally will be restricted", and on 2026-09-21 "any open
  positions will be force-liquidated". The notice does not list the products [page]. Default: spot.
- **Hyperliquid, Deribit**: Brazil is not named as restricted and no Brazilian authorisation was found (Brazil note, not
  opened again). Default: off, the author decides.

So `VenueEntry` needs a **product gate per account**, filled from the venue's answer at runtime: legal entity, country,
products. An unknown answer means spot only. Details: `2026-12-24-brazil-terms-operations.md`, 2.1.

### 2.3 Safety: what happens when things fail

| Event | Observed behaviour |
|---|---|
| No answer after submit | stays `SUBMITTED`, two status queries, then a warning; stop raises and lists the id [run] |
| Same, `RESOLVE_LOCALLY` | false `REJECTED` with reason `INFLIGHT_TIMEOUT` [run]. **Never select it** |
| Same in v1 | false `REJECTED` with reason `UNKNOWN`; a 5xx is rejected at once [code] |
| Restart, empty cache | venue orders keep their client id and go to strategy `EXTERNAL`; nothing is sent [run] |
| Restart with `external_order_instrument_ids` | our executor owns them **and all foreign orders of it** [run] |
| Position report fails at start | the node refuses to start [run] |
| Exception in `on_start` | the node does not start [run] |

- **Periodic checks are off.** `open_check_interval_secs` and `position_check_interval_secs` default to `None` [run,
  doc]; the documentation recommends 5 to 10 s and 30 to 60 s [doc]. Without them a private message lost at runtime is
  found only at the next start. Set both, keep `open_check_lookback_mins` at 60 or more, and let the factory refuse
  `None`.
- **Sent twice?** The project's own table says that Binance, Bybit and Hyperliquid send order commands once. OKX sends
  submissions, amendments and cancels of stop orders once, but **regular HTTP cancels can repeat**, and the table
  calls it "Unsafe" [doc]. Another page still names Bybit among the adapters that can send a command twice [doc]: the
  two pages disagree. Deribit sends orders through a function that writes once [code]. IBKR is missing from the table.
  HTTP/2 may resend a request that the venue reports as unprocessed [doc]. A repeated cancel is harmless; a repeated
  order is caught by the client id where ids are unique.
- With the claim switched on, `cancel_all` also cancelled a foreign order that the fake venue reported, as one placed
  by hand on the web would be [run]. With it off, `cancel_all` does not touch old orders of ours. So: claim the
  instrument, but cancel **by id from our journal**, and use a sub-account where nobody trades by hand.
- Binance omits cancelled orders without fills after three days [doc]. "Not found" is then no proof that an order was
  never sent.
- OKX can expire a request at the venue: `order_request_ttl_ms` sends `expTime` with each WebSocket order and
  amendment; it is off by default [code]. Switch it on (proposal: 5,000 ms), so that a late packet cannot become an
  order. It does not cover the algo orders, which go over HTTP.

**Crash between intent and sending** [run]. The gate writes the intent, calls `fsync`, then submits. The process was
killed at five points:

| Killed | Journal | Venue |
|---|---|---|
| before the journal | nothing | nothing |
| after the journal | intent | nothing |
| after `submit_order` returned | intent | **nothing** |
| after the send | intent | order, same id |
| not killed | intent | order, same id |

The venue never saw an order that was missing in the journal. `submit_order` returns before anything is sent, so its
return proves nothing. `fsync` took 0.28 ms in the median, 0.53 ms at p99, 7.8 ms at worst [run]: a synchronous
journal costs nothing for a strategy that decides per bar.

### 2.4 Where the gate can sit

Each path was fired at a fake venue. "Seen" means that the gate saw the order before the venue did.

| Order path | v2 strategy override | v1 strategy override | v1 client subclass | v1 bus endpoint |
|---|---|---|---|---|
| submit, limit and market | seen | seen | seen | seen |
| bracket list | seen | seen | seen | seen |
| modify | seen | seen | seen | seen |
| child of an execution algorithm | **missed** | **missed** | seen | seen |
| released emulated stop | **missed** | **missed** | seen | seen |
| `close_all_positions` | **missed** | seen | seen | seen |
| `market_exit` | **missed** | seen | seen | seen |
| cancel all | not gated | not gated | not gated | seen |

All cells [run]. Cancels were not overridden in the strategy and client gates, so "not gated" there is a choice, not a
limit.

| Candidate | v2 | Survives upgrades | Judgement |
|---|---|---|---|
| Wrapper of the execution client | impossible: factories are final [run] | v1 only | dead end |
| Subclass of the risk engine | impossible: not exposed [run] | no | dead end |
| Message-bus hook | runtime bus not reachable; a new `MessageBus` replaces it [run] | no | dead end, and a trap |
| Rust plugin | ABI in early alpha [doc] | no | not now |
| Our own Python execution client | works, sees everything [run] | public API | means writing every venue again |
| Strategy base class for users | misses four paths | public API | unsafe alone |
| **One sealed executor, built by our factory** | covers what we let exist [run] | public API | **chosen** |

**The sealed executor.** It is the only Nautilus `Strategy` in the process. It overrides and disables `submit_order`,
`submit_order_list`, `modify_order`, `modify_orders`, `close_position`, `close_all_positions`, `market_exit` and
`query_account`; the private `_send` does check, journal, `fsync`, submit. It should also disable `cancel_order`,
`cancel_orders` and `cancel_all_orders`: removing a protective stop raises the risk, so cancels need a private path
with the journal too. The factory adds no execution algorithm, controller, plugin or built-in strategy
(`add_builtin_strategy`), each of which can bring in code that sends orders without the executor [code], and refuses
`emulation_trigger`, `exec_algorithm_id`, `manage_gtd_expiry`, `manage_contingent_orders` and `manage_stop`. Five of
the eight were called and raised as intended (`submit_order`, `submit_order_list`, `close_all_positions`,
`market_exit`, `query_account`) [run], the other three by the second reader [run]; the factory's refusals are a
proposal.

**The order path can be cut without an error.** The runtime has one message bus per thread. Creating a `MessageBus` or
running a `BacktestEngine` on the thread of the node replaces it [run, code]. From then on `submit_order` returns as
usual, the order stays `INITIALIZED`, cancels do not leave either, and only an ERROR line in the log tells it. A
protective stop sent in this state never exists. Rules:

- simulation, replay and `live_vs_sim` run in another process;
- an order still `INITIALIZED`, or a cancel without any event, 5 seconds after the send (proposal) means that the path
  is cut: HALTED, alert, and a restart of the process, because in this state it can neither cancel nor protect;
- user strategies get no Nautilus object. Any `DataActor` can also stop the node with `shutdown_system` [run].

**Its limit, stated plainly:** `Strategy.submit_order(executor, order)` still reached the venue [run]. Python cannot
seal a class against code in the same process. The design protects against mistakes, not against hostile strategy
code. This is why the user's strategy receives a `Context` without any reference to the executor, and why the lines
below exist.

**Where each control of the design goes**

| Control | Place |
|---|---|
| Three opt-ins | in the factory, **before** a native execution client is built, because the build reads keys |
| Environment and account id | config before the build; account report before the first order |
| HALT file, trading state | gate, checked for each send, before the journal; also polled each second |
| Limits, price collar, data age | gate, before the journal; totals from the shared limit store |
| Journal and `fsync` | after the checks, directly before `submit_order`; cancels are journaled too |
| Dry run | no execution client exists; the gate writes the payload of our `OrderRequest`, not the venue's |

Design 11.3 blocks a dry run "at the transport". Native clients do not expose the transport, so that form is
impossible.

**Second line, native risk engine.** `max_notional_per_order` stopped a large order, the child of an algorithm and a
modification [run]. Two traps:

- It also **denied a reduce-only stop and `close_all_positions`** when the position was larger than the limit [run]. A
  value of 25 could block the exit of a 100 USD position. Set it to the position limit with a margin (proposal: 150
  USD) and keep 25 USD in our gate. For Binance add the venue to `full_position_exit_venues`, only for
  `close_position` stops [doc].
- Trading state exists (ACTIVE, REDUCING, HALTED), but **Python cannot set it in v2** [code]; v1 could [run]. HALTED
  also denies protective stops that leave the emulator [doc]. Our own state in the gate stays the authority.

**Third line, the venue.** A sub-account holding only the capital at risk (about 100 USD), a key without withdrawal,
transfer or borrow permission, an IP allowlist where the author has a fixed address, leverage 1x, isolated and one-way
set by hand. This is the only line that a bug in our process cannot cross.

**Daily loss, gross and cost** have no native counterpart. They need equity including unrealised P&L on mark, funding
and fees: our ledger computes them, and the gate denies when its input is older than a set age.

### 2.5 A protective stop at the venue for every position

| Venue | Method | Window without protection |
|---|---|---|
| Bybit linear | entry `params`: `stop_loss`, `sl_trigger_by=MarkPrice`, `tpsl_mode=Full` [doc] | none by design |
| Binance USD-M | after the first fill: `STOP_MARKET` on mark with `close_position` [doc] | fill to accept |
| OKX swap | after each fill: stop on mark, reduce-only; attached stops not in the adapter [doc] | fill to accept |
| Deribit | after each fill: stop on mark, reduce-only | fill to accept |
| Hyperliquid | bracket, but the adapter **holds the children in our process** until the first fill [doc] | same |
| IBKR | native parent with stop child; the exit cannot be reduce-only [doc] | none by design |
| Spot (Binance, OKX) | stop on the **last** price after the fill; no reduce-only | fill to accept, and each exit |

**Spot is the case that applies to the author first, and it differs in three ways:**

1. **The stop locks the coins.** With a resting stop for the whole holding, the exit order was denied before it left
   our process: `CUMULATIVE_NOTIONAL_EXCEEDS_FREE_BALANCE` [run, v2 backtest, CASH account]. The same happened when the
   exit followed the cancel in one callback. An exit is therefore: journal, cancel the stop, wait for the confirmed
   cancel, sell. This opens a window that perpetuals do not have. If the sale is not confirmed in 5 seconds (proposal),
   ask the venue for its state; place the stop again only when the sale is proven dead. How each venue locks coins was
   not tested.
2. **After a restart Nautilus may see no position.** The Binance spot client reports no positions [code], and "wallet
   balances do not establish ownership of individual positions" [doc]. In a test with coins on the account, a resting
   stop and an empty cache, the position was 0, `close_all_positions` sent nothing, and a manual sale made the position
   negative [run]. At OKX, `use_spot_position_reports` exists, off by default; the start stops when a balance has no
   fill that explains it [doc]. So on spot the holding is **our ledger checked against the wallet**, never the
   Nautilus position, and the missing-stop check compares the wallet with the resting stops.
3. **No trigger on mark.** The OKX adapter denies mark and index for cash spot [doc]; the Binance spot client ignores
   the requested type [code]. The protection plan for spot says `last`.

- `close_position` at Binance follows the position size, so **partial fills need no resizing**, and the venue cancels
  it when the position closes [doc]. Elsewhere the stop is resized on every fill; at OKX a stop cannot be modified
  after a restart [doc], so place the new one first and cancel the old one after it is accepted.
- On perpetuals, when reducing, keep the stop until the reducing order is filled; on spot this is impossible, see
  above. The first version of the experiment cancelled the stop before the exit, which opens a window for no reason.
- **Emulated orders never protect.** Nothing was at the venue until the trigger, and then a market order left our
  process [run].
- A stop market order is not a guarantee of price: a gap fills below it. The daily loss limit can be exceeded this
  way.
- **Crash inside the window**: the journal holds "entry sent, stop due". On start, before any new entry, the runner
  compares every position with the resting stops and places what is missing. If the process stays down, the position
  stays open without a stop.
- If a stop is rejected or not accepted within 5 seconds (proposal), close the position (reduce-only, on spot a plain
  sale) and go to REDUCING.
- If the venue reports a position without a stop at any reconciliation, that is an alert and a repair, never a silent
  state.

### 2.6 Unattended on Windows

| Topic | Finding | What to do |
|---|---|---|
| Stop signal | Ctrl+Break and process termination ended the node **at once, without `on_stop`** [run] | stop by file |
| Ctrl+C | documented handler for SIGINT [code]; my automated test was not valid | test by hand |
| Event loop | `run()` owns loop and signals; `run_async()` leaves both to us [doc] | `run_async()` |
| Processes | one `LiveNode` per process [doc] | one process per venue |
| Reconnect | clients reconnect; IBKR gives up after 20 attempts and shuts the client down [doc] | watchdog |
| Failure of the run | callback errors stop the node without closing positions [doc] | supervise the task |
| Logs | rotation by size and count; the tail can be lost at exit on Windows [doc] | journal is the evidence |
| Memory | 140 MB after 75 s of public data [run]; no long test | soak test, daily sample |
| Clock | `recv_window_ms` 1 to 60,000 at Binance; no offset handling found [code] | check |

- **Stopping.** Task Scheduler's "End" terminates the process, so nothing of ours runs. The supervisor writes a `STOP`
  or `HALT` file; the runner polls it each second and calls `node.handle().stop()`, which is safe from other threads
  [doc]. A Windows shutdown may give no time at all. **Every state must therefore be safe to kill**: stops at the
  venue, journal on disk.
- **The target PC is shut down and restarted regularly**, by hand and by Windows Update; I read its event log, power
  and clock state without a change [run]. Counts went to the author, not into this public note. Consequence: for hours
  at a time positions rest on the venue's stops alone, and a bar strategy misses decisions. The runner must define
  what a missed decision means; proposal: decide again on current data, never replay old targets.
- **Sleep and updates.** Windows Update can restart the PC. Before live: sleep off on mains power, active hours set,
  and a start trigger "at startup". I changed no setting. Task Scheduler and a real restart were **not tested**.
- **After a restart** the task starts the runner, which reconciles, repairs stops and then continues in the journaled
  state. HALTED and REDUCING survive. ACTIVE may resume by itself only when reconciliation is clean and every intent
  is settled.
- **Clock.** Measure the offset against each venue's public time endpoint. Above 500 ms: no new entries. Above the
  receive window: alert, because cancels fail too.
- **Alerts from the same PC cannot report that the PC is off.** A dead-man alert needs an outside service that expects
  a heartbeat; this needs an account, so it is the author's decision (open point 5).

### 2.7 The sandbox as paper trading

- Run on public Binance USD-M data without keys [run]: up after 4.1 s; in 75 s 40,845 quotes, 1,233 trades, 75 mark
  and 75 funding updates. A market buy of 0.002 filled with a commission; stops on mark and last and a post-only limit
  were accepted; the node stopped cleanly.
- **A stop on mark never triggers in the sandbox** [run]. It was accepted, the mark fell below it, later also the
  quotes, and it stayed `ACCEPTED`; a `BID_ASK` stop beside it filled. The sandbox client subscribes to quotes,
  trades, bars and books, not to marks [code]. Accepting such a stop, as in the run above, proves nothing. In paper
  use `BID_ASK` [run], or `LAST_PRICE` with trades subscribed (not run), or send the exit from our own watcher, and
  label the result.
- **Same matching core as the backtest** [code]: both use `OrderMatchingEngine`, but it is fed differently, see above.
  The settings (fee, fill, latency, margin) are separate and must come from one shared config of ours. The backtest
  refuses to run without an explicit fee model [run].
- **No funding and no liquidation in the sandbox** [code]. The backtest has both, liquidation off by default [code].
- The sandbox keeps no state over a restart as venue evidence. Our journal must rebuild the paper account.
- By default a limit order fills when touched (`prob_fill_on_limit = 1.0`, see the methodology note). Design 8.3 asks
  for trade-through, so the fill model has to be set in both.

### 2.8 IBKR

- v2 uses a Rust client of the TWS protocol and needs no Python extra; v1 needs `nautilus-ibapi` 10.45.1 [code]. v2
  needs a server protocol of at least 213, newer than Gateway 10.41 [code]. A running TWS or IB Gateway is always
  necessary.
- Ports: TWS 7497 paper and 7496 live; Gateway 4002 and 4001 [doc]. The environment check must use port **and**
  account id prefix.
- TWS and Gateway restart daily. IBC's guide names a daily automatic restart and one authentication a week, after the
  Sunday cut-off [page]. Whether the second factor can be automated is disputed in the search results [snippet] and
  IBKR's own page could not be read. Plan IBKR as **not fully unattended**: one manual login each week.
- Orders of an earlier session come back as external [doc]. An exit without reduce-only can open the opposite position
  when the position was closed another way [doc].
- Without an account: config and node construction for the client, and a fake client. Everything else needs at least a
  paper login.
- Availability of CME crypto futures for a resident of Brazil: **not verified**; IBKR's pages answered 403 and were
  left alone.

### 2.9 KyberSwap and MetaMask beside Nautilus

A swap that waits for a human does not fit the execution client contract: an order there is expected to be answered in
seconds, and recovery would report it as exhausted. It stays a separate runner, as decided, and shares three things:

1. the **journal format** (intent, approval, transaction hash, final state);
2. the **limit store**, so that 100 USD gross and 10 USD daily loss hold over all processes;
3. the **counterparty view**, which reads positions and balances of every runner.

One process per venue means that a limit held in memory is only a limit per venue. The limit store is one local SQLite
file. Each send runs in one transaction with an immediate lock: read totals, reserve notional, commit, then journal
and submit. A reservation is released only by venue evidence. If a peer has not reported for a set time, its exposure
counts in full, and no new entry is allowed. This part is a proposal and has not been tested.

## 3. Proposed architecture

```text
Strategy.on_bar(ctx) -> Targets          user code, pure, knows no broker
   |-- panel engine                      research, vectorised
   `-- Runner -> planner.plan -> OrderRequest
          |-- NautilusBroker             Binance, OKX, IBKR, Bybit, Hyperliquid, Deribit
          |     env = backtest | sandbox | demo | live
          |     Gate -> Journal(fsync) -> Executor (the only Nautilus Strategy) -> native client
          `-- KyberBroker                separate process, human approval
                Gate -> Journal(fsync) -> signer page
Shared: LimitStore (SQLite), HALT file, ledger, monitor, alerts
```

**Tested end to end** [run]. One function (closes to weight) gave the same ten decisions in a panel loop, in the
Nautilus backtest and in a live node with a fake venue. Backtest and live produced the same six orders, each journaled
before it was sent. The live run then showed a seventh, a stop: the executor protected the fill of my deliberate
bypass call (2.4). Such an order has no journal intent, so reconciliation must halt on **any venue order that the
journal does not know**. The panel part was a small loop, not the future panel engine.

| Type of design 11 | Decision |
|---|---|
| `OrderRequest`, `OrderState`, `Fill`, `Fee`, `AccountEvent`, `History` | keep: used by journal, KyberSwap and ledger |
| `Broker` protocol | keep as facade; it no longer implies a synchronous send |
| `Capabilities` | keep, extended; filled from the registry entry and checked by a test |
| Order state machine, in-flight tracking, reconciliation | Nautilus; we map its events to `OrderState` |
| Matching, event clock, market data clients | Nautilus |
| `SimBroker`, `PaperBroker` | replaced by `NautilusBroker`; paper adds our funding and liquidation |
| `CcxtBroker`, `IbkrBroker` (`ib_async`) | dropped for execution |

**Who drives.** In the backtest the Nautilus engine owns the clock, so the runner cannot poll. The runner becomes a
passive object, `Runner.on_decision(ctx) -> list[OrderRequest]`, and the executor calls it from its data and timer
callbacks in all four environments. For KyberSwap a small loop of ours calls the same object.

**Source of truth.** The venue decides about orders and positions; Nautilus reconciles them, except spot holdings
(2.5); our ledger, built from
fills and account events, decides about P&L, funding, fees and the daily loss. The gate compares the ledger's
positions with the Nautilus portfolio, and a difference halts. Research data providers of design 7 stay as they are;
Nautilus data clients serve only the running node. One mapping of instrument ids joins the two.

**Registry.** A venue is one entry; the core never names a venue:

```python
@dataclass(frozen=True)
class VenueEntry:
    name: str
    data_factory: Callable[[VenueSettings], tuple[Any, Any]]     # Nautilus factory and config
    exec_factory: Callable[[VenueSettings], tuple[Any, Any]] | None
    capabilities: Capabilities                                   # stop types, triggers, id format, reduce-only
    protect: ProtectionPlan                                      # attached, close_position, after_fill, parent_child
    account: AccountReader                                       # settings check, funding, server time; read-only key
    products: ProductGate                                        # what this account may trade; unknown means spot
    quirks: Mapping[str, object]                                 # e.g. builder attribution off, id without hyphen
```

A new venue with a Nautilus adapter is one entry with its tests. One without an adapter implements `Broker` directly,
as KyberSwap does. Entries are found through Python entry points, so a third party can add one without a change to the
core.

## 4. What this changes in the design

- **3 Constraints**: the floor stays at 3.12; the extra has the marker `python_version >= '3.13'` and one exact version
  (open point 1).
- **4 Approaches**: replace "own event engine" by "own panel engine, gate, journal and ledger around Nautilus".
- **5.1 Layout**: `brokers/nautilus/{node,executor,mapping,registry}.py`, `brokers/limits.py`,
  `brokers/protection.py`, `ops/{supervisor,heartbeat,alerts}.py`; remove `brokers/ccxt` and `brokers/ibkr`.
- **5.2 Extension points**: an exchange is a `VenueEntry`, not a table for `ccxt`.
- **8.3 Event simulator**: `BacktestEngine` with our fill, fee and latency settings; liquidation switched **off**
  and replaced by our watcher, because the native rule uses the entry price (backtest note, 2.5); keep the known answers
  of 8.3 as acceptance tests.
- **7 Providers**: unchanged for research; a Nautilus data client is a second, live-only source.
- **10 Monitor**: `live_vs_sim` in a separate process.
- **10 Runner**: passive `on_decision` in place of a polling loop. Delete "Live is attended in v1". One process per
  venue. `Targets` stay as they are. The breach action is: cancel entries **by id**, keep stops, REDUCING or HALTED,
  alert.
- **11.1 Types**: add `type` values `STP` and `STP_LMT`, `trigger_price`, `trigger_by` (`last`, `mark`, `index`),
  `protects` (id of the entry) and `close_position`. `Capabilities` gets `stop_types`, `trigger_by`, `attached_stop`,
  `id_pattern`, `min_notional`.
- **11.2 Order life**: `RETAIN_UNRESOLVED` is required and tested. New invariant: `submit` returning proves nothing.
  Hash ids of letters and digits, at most 28 characters (tested format `CQ` + 26 hexadecimal digits), fit OKX.
- **11.3 Safety layer**: sealed executor and factory; opt-ins gate the construction of the client; dry run redefined
  (2.4); halt on an order unknown to the journal; native notional limit above the position limit; cleaned environment;
  claim with cancel by id; shared limit store; stop invariant "no position without a resting stop", on spot measured
  against the wallet; periodic checks on; HALTED **must still allow** protective stops and reducing orders. The text
  "HALTED (cancel and query only)" would forbid the repair of a missing stop.
- **11.4 Adapters**: replace the table; IBKR is paper only under the present limits; Binance and OKX live on **spot**;
  perpetuals only in backtest, paper and demo until the product gate says yes.
- **12 Self-custody**: unchanged flow, plus the shared limit store.
- **13 Interfaces**: `trade run --venue X --env demo`, `trade status`, `trade halt`, `trade resume`; a `STOP` file.
- **14 Tests**: section 5 below.
- **17 Milestones**: M4 = Nautilus backtest and sandbox with the executor. M5a = spot demo at Binance and OKX with stop
  invariant, supervisor and a soak of at least 14 days (proposal), then live. IBKR paper. M5c = Bybit, Hyperliquid,
  Deribit, one entry each.

## 5. Tests with known answers

1. **Path coverage.** Fire every order method of Nautilus at the fake venue. Every id at the venue is in the journal,
   earlier than its arrival. Expected in v2 without the executor: algorithm child, emulated release,
   `close_all_positions` and `market_exit` are missed.
2. **Upgrade guard.** List the public methods of `Strategy` whose names begin with submit, modify, close, market or
   query. A new name fails the build until somebody classifies it.
3. **Static rule.** Only `executor.py` may import an order method; no `ExecutionAlgorithm`, controller or plugin in
   the package.
4. **Crash table** of 2.3: exactly the five rows.
5. **No answer.** One submission without an answer: status SUBMITTED, `unresolved=True`, no second send, full quantity
   counted.
6. **Native limit.** Limit 60: buy of 100 denied; stop of 90 denied. This documents the trap; with 150 the stop
   passes.
7. **Restart.** Venue with our stop, a foreign order and a long of 0.002: nothing sent, position 0.002, the foreign
   order survives a breach.
8. **Missing stop.** Same, without the stop: exactly one stop is sent before any entry.
9. **Partial fills.** Entry of 3 in fills of 1 and 2: resting protection is 1, then 3, or one `close_position` stop.
10. **Parity.** The strategy of section 3 gives equal weights in panel, backtest and sandbox.
11. **Shared limits.** Two processes ask for 60 USD each under a 100 USD limit: exactly one is accepted.
12. **Daily loss.** Realised -4, unrealised -4, funding -1, fees -1: total -10, breach; entries cancelled, stops still
    resting, three alerts.
13. **Paper funding.** Long of 1,000 USD at a rate of 0.0001: cash -0.10; short +0.10.
14. **Kill.** Terminate the process with a position open: the stop is still at the fake venue, the next start is
    clean.
15. **Spot exit.** Buy, resting stop, sell: denied. Cancel confirmed, then sell: filled. The stop comes back when the
    sale is not confirmed.
16. **Spot restart.** Coins on the wallet, our stop resting, empty cache: our holding equals the wallet although the
    Nautilus position is 0. Without the stop: exactly one stop is sent.
17. **Cut order path.** Create a `MessageBus` on the node's thread, then send: HALTED within the time limit.
18. **Product gate.** Account country Brazil, venue answer unknown: a perpetual is refused before the journal.
19. **Paper stop.** Each trigger type that `Capabilities` allows for the sandbox fires in the sandbox; mark is not one.
20. **Periodic checks.** The factory refuses a configuration with one of the two intervals at `None`.

Tests 1, 4, 5, 6 and 15 were run here in a simple form; 7 only for the restart, not for the breach; 10 without the
sandbox and with a small loop as panel; 16, 17 and 19 only for the behaviour of Nautilus, not for our reaction. The
others are proposals.

## 6. Not verified

- Any behaviour with a real or demo account: stops, fills, attached stops, funding records, rate limits, ids as seen
  by the venue.
- Whether Binance accepts a `close_position` stop **before** a position exists, which would remove the window. Test on
  demo.
- Long runs, memory growth, reconnects after a real outage, Windows sleep, Windows Update, Task Scheduler.
- The false rejection of v1: read in the code, not executed. The v1 sandbox was not run.
- CME contract size from CME itself (its server did not answer), the size of other CME contracts, IBKR eligibility for
  Brazil.
- Hyperliquid's minimum of 10 USD, and whether each venue accepts residents of Brazil for perpetuals.
- The shared limit store and the Rust path of the adapters under load.

## 7. Sources

- PyPI: https://pypi.org/project/nautilus_trader/ (files and `requires_python` of 1.231.0 and 2.0.0rc3 to rc11)
- Source: https://github.com/nautechsystems/nautilus_trader, tags `v1.231.0` and `v2.0.0rc11`, branch `develop_v1`
- Release and transition: `RELEASES.md`, `README.md`, `MIGRATION_V2.md`;
  https://github.com/nautechsystems/nautilus_trader/issues/4042
- v2 documentation in the tag, under `docs/`: `concepts/live.md`, `concepts/message_bus.md`, `concepts/logging.md`,
  `concepts/execution/{policies,reconciliation,reconciliation_startup}.md`, `how_to/configure_live_trading.md`,
  `developer_guide/adapters.md` (retry gate conformance),
  `integrations/{binance,okx,bybit,hyperliquid,deribit,interactive_brokers}.md`; published at
  https://nautilustrader.io/docs/
- v2 code: `crates/risk/src/engine/mod.rs`, `crates/live/src/python/node.rs`, `crates/live/src/node/mod.rs`,
  `crates/backtest/src/exchange.rs`, `crates/adapters/binance/src/{futures,spot}/execution.rs`,
  `crates/adapters/binance/src/common/encoder.rs`, `crates/adapters/okx/src/common/credential.rs`
- v1 code: `nautilus_trader/risk/engine.pyx`, `nautilus_trader/live/{execution_client,execution_engine,node}.py`,
  `adapters/binance`
- Public endpoints on 2026-12-24: Binance `exchangeInfo` (spot, USD-M), OKX `public/instruments`, Bybit
  `instruments-info`, Hyperliquid `meta`, Deribit `get_instruments`
- IBC user guide: https://github.com/IbcAlpha/IBC/blob/master/userguide.md
- CME micro bitcoin size [snippet]: https://futuresspecs.com/mbt/ ; not opened successfully:
  https://www.cmegroup.com/notices/ser/2021/03/SER-8746.pdf,
  https://www.interactivebrokers.com/en/trading/cme-micro-bitcoin.php

## 8. Open points for the author

1. **Python and version line.** The decided floor of 3.12 allows (b) core on 3.12 and only the Nautilus extra on 3.13,
   recommended. (a) Raising the whole floor to 3.13 is simpler but changes that decision. (c) 3.12 with the frozen
   1.231.0 is not recommended for unattended money. Is a second interpreter on the PC acceptable?
2. **Real money on a release candidate?** Recommendation: demo and paper on the candidate, live after 2.0.0 is final.
3. **IBKR**: accept paper only, or raise the limits for it? One micro bitcoin contract is about 48 times the gross
   limit.
4. **Perpetuals at all?** Do your accounts allow derivatives, and with which legal entity? Until you have checked:
   recommendation spot only, BTC included (5 USD at Binance, under 1 USD at OKX). If they are allowed, BTC fits the
   limits at OKX and Deribit, not at Binance (about 100 USD) or Bybit (about 50 USD).
5. **Heartbeat from outside the PC**: may the author open an account at a monitoring service? Without it, no alert
   says that the PC is off.
6. **The window without a stop** at Binance, OKX, Deribit and Hyperliquid: accept it with the repair on start, or
   trade only where the stop is attached?
7. **After a restart**: may the robot return to ACTIVE by itself when reconciliation is clean? Proposal: yes for
   ACTIVE, never from HALTED.
8. **HALTED**: confirm that placing a missing stop stays allowed in this state.
9. **A PC that is often off**: accept it with venue stops, restrict live to hours when the PC is on, or use a machine
   that stays on? Recommendation: start with slow strategies (daily decisions) and measure the uptime during the demo
   soak.
10. **Layout.** `brokers/nautilus/executor.py` here and `engine_nt/executor` in the backtest note are the same class;
    one place has to be chosen. This is for the design, not a preference of the author.

## 9. Verification (2026-12-24)

A second reader tried to refute this note: new environment with 2.0.0rc11 on Python 3.13.14, a new download of the tag,
own fake venue and scripts, venue pages opened again. No key, account or order was used. The body above is already
corrected.

**Changed**

| Was | Now | Basis |
|---|---|---|
| BTC perpetual at OKX, ETH perpetual at Binance, live | spot only until the account proves otherwise | [page] |
| backtest liquidation "switched on explicitly" | off, own watcher; the notes contradicted each other | [run] |
| native defaults "are good" | periodic checks of orders and positions are off | [run, doc] |
| message bus "not exposed" | `MessageBus` can be created and cuts the order path; so does a backtest | [run, code] |
| sandbox accepts a stop on mark | accepted, but it never triggers | [run, code] |
| keep the stop until the exit is filled | impossible on spot: the stop locks the coins | [run] |
| on start compare positions with stops | on spot the Nautilus position can be 0 with coins held | [run, code] |
| sealed list without cancels and built-in strategies | both added as a proposal | [code] |
| floor 3.13 recommended | core stays at 3.12 as decided, 3.13 only for the extra | [run] |

**Held**

| Claim | Result of the repeat |
|---|---|
| no answer after submit | `SUBMITTED`, two queries, the stop raises and lists the id [run] |
| `RESOLVE_LOCALLY` | false `REJECTED`, `INFLIGHT_TIMEOUT` [run] |
| default policy | `RETAIN_UNRESOLVED` [run] |
| crash table | five of five rows equal; nothing sent when `submit_order` has returned [run] |
| native limit of 60 | denies a buy of 100, a reduce-only stop of 90 and `close_all_positions` of 100 [run] |
| sealed executor | all eight methods refused, only `_send` reached the venue [run] |
| v2 column of the path table | equal: child, release, `close_all_positions`, `market_exit` pass the gate by [run] |
| clean stop | `handle().stop()` sent nothing; a resting stop stays at the venue [run] |
| native factories are final | "not an acceptable base type" for Binance and OKX [run] |
| sandbox without funding | balance unchanged by a funding update [run] |
| 558 of 561 perpetuals at 25 USD | equal, rounded up to the lot; the exceptions cost 53 to 96 USD [run] |
| OKX uses one key variable for demo and live | equal [code] |
| retry table against the policy page | the two pages disagree about Bybit [doc] |
| builder attribution at Hyperliquid on by default | equal [doc] |

**Not checked**

| Topic |
|---|
| any real or demo account; how Binance and OKX lock coins under a stop; fills of real stops |
| restart with a claim or a failing position report; order paths of v1 |
| whether the broker id in client ids can be switched off at Binance, OKX and Bybit |
| `LAST_PRICE` stops in the sandbox; liquidation in the sandbox |
| Ctrl+Break, process termination, Task Scheduler, long runs, reconnects |
| IBKR part (protocol version, weekly login, products for Brazil), CME contract size |
| Deribit and Hyperliquid pages about Brazil; the OKX terms on the legal entity of a new account |
| shared limit store, `fsync` times, panel to live parity |

## Addendum: the shared limit store in SQLite (tested 2026-12-24)

A throw-away script tested the proposal of section 2.9 on Windows (Python 3.12, SQLite 3.49.1, WAL, `synchronous=full`, each
reservation in one `BEGIN IMMEDIATE` transaction):

| Test | Result |
|---|---|
| two processes ask for 60 each under a limit of 100, 50 races | exactly one accepted in every race |
| six processes, up to 400 random reservations and releases each | the open sum never passed the limit (highest 9,997 of 10,000) |
| one process killed inside an open transaction | its row is gone, the others go on, integrity check is clean |
| time per reservation under that load | median 0.03 to 0.30 ms, 99 % below 0.6 ms, single waits up to 753 ms |

The rare long waits come from SQLite's own back-off when many processes write without a pause, far above the rate of a real run.
They are no danger for the limit, but the sender must set a busy timeout and treat its expiry as DENIED. Not tested: Linux, a power
cut, and a network drive, where SQLite locks are unreliable; the store must be on a local disk.

## Addendum: which stops fire in the sandbox (tested 2026-12-24)

2.0.0rc11 on public Binance USD-M data, no key, no real order. One buy and one sell stop per trigger, 8 USD from a price of about
48,522. All prices passed both levels within 63 seconds. Two runs at the same time, one with trades subscribed and one without:

| Trigger | Trades subscribed | Quotes only |
|---|---|---|
| `BID_ASK`, `DEFAULT` | both fired | both fired |
| `LAST_PRICE` | both fired | **accepted, never fired** |
| `MARK_PRICE` | **accepted, never fired** | **accepted, never fired** |

- A stop on the last price needs a subscription to trades; without it nothing warns. `bid_ask` works in both cases and stays the
  choice for paper.
- **Fill price.** With trades subscribed every stop filled exactly at its trigger. With quotes only, the sell stop at 48,514.00
  filled at 48,498.80, the first bid below it. In the same minute paper with trades showed no slippage where paper with quotes
  showed 15 USD, so paper fills of stops flatter the result when trades are subscribed. One observation, not a measurement.

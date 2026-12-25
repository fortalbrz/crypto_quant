# M5c: Bybit, Hyperliquid and Deribit (releases 0.2.1 to 0.2.3): design

Status: Approved by the author on 2026-12-25, with all its recommendations and the changes of section 9. Its code comes after M5b.

It continues the [approved design](2026-12-24-crypto-quant-design.md), called "the design" here; numbers such as 11.3 are its
sections. All its rules hold, and where this text is silent, the design speaks. The few places where it needs a change of the design
stand in section 9.

**[author]** marks what the author decided. **[default]**, and everything without a mark, is my call, approved with this text.

How sure a statement is, in tables: **doc** = read in the documentation of the venue or of NautilusTrader; **code** = read in the public source
of the adapter at tag `v2.0.0rc11`; **note** = our research notes; **open** = nobody has shown it yet, and a gate below must. **Nothing in this
document was run against a venue.** All pages were read on 2026-12-25.

## 1. Intent, and what it adds

After M5a a strategy can trade spot at Binance and OKX. M5c adds three venues, one release each [author]:

| Release | Venue | Live product [author] | What it adds for the trader |
|---|---|---|---|
| 0.2.1 | Bybit | spot | a third place for the same spot run, so that one venue can fail |
| 0.2.2 | Hyperliquid | linear perpetuals | the first real shorts and the first real funding payments |
| 0.2.3 | Deribit | linear USDC perpetuals | a second perpetual venue |

The venues do not bring a signal. They bring **three new ways to lose money by accident**: a stop that fires and does not fill, a key
that can do more than it should, and margin shared by positions that should be apart. Most of this document is about these three.

## 2. Goals and non-goals

**Goals**

1. One `VenueEntry` per venue. The planner, the gate, the journal, the runner and the ledger stay the same.
2. The same protective stop as before: an order that rests **at the venue** and covers the whole position.
3. An honest answer to the key of Hyperliquid (section 5.1).
4. All of it built and tested without a key, on invented payloads [author]. Each venue is labelled `experimental` until it passed its
   gate against the real service.
5. A written list of what nobody has shown yet, and the gate that shows it (section 8).

**Non-goals**

- Live perpetuals at Bybit. The design refuses them for every user, and this document does not change that.
- Hyperliquid spot, outcome markets, vaults, staking, and perpetuals of other builders (names with a prefix, such as `xyz:`).
- Deribit options, dated futures, spot, inverse perpetuals, block trades. M6 studies options and sends no order in them.
- Cross margin, portfolio margin, hedge mode, borrowing, sub-account management, transfers of any kind.
- Resting limit orders for market making, amend orders, the dead-man timers of the venues.
- New signals or studies. This milestone tests execution, so it has no trials to count and promises no profit.

## 3. Approaches considered

| | Approach | For | Against |
|---|---|---|---|
| **A** | the native adapters of NautilusTrader, one `VenueEntry` each, plus a small read-only `AccountReader` of ours | one sealed executor, one path, one recovery; the design was built for it | the adapters are release candidates; we inherit their faults (listed in section 5) |
| B | our own adapters over REST and WebSocket | full control of every field, such as the order filter and the deadline | about three times the code; for Hyperliquid **we would write the signing code**, which we do not want |
| C | `ccxt` for the three | one interface | replaced in version 2 of the design; no engine around it, so a second recovery logic |
| D | data, backtest and paper only | no key, no risk | not what the author asked for |

**Recommended: A**, with D as the state of each venue until its gate is passed. A fault of an adapter is handled in this order: a
setting; a check of ours that refuses; a report to the project (only the author decides whether to send one); waiting. We never copy or
patch the source of NautilusTrader.

## 4. The common part

### 4.1 Files

| File | Content |
|---|---|
| `engine_nt/venues/bybit.py`, `hyperliquid.py`, `deribit.py` | factory settings, `Capabilities`, `ProtectionPlan`, `AccountReader`, `quirks` |
| `engine_nt/venues/base.py` (exists after M5a) | the additions of 4.2 |
| `brokers/protection.py`, `brokers/risk_gate.py` (exist) | the two rules of 4.3 and 4.4 |
| `testing/loopback/` | a scripted server for each venue on `127.0.0.1` (section 7.1). M8-0, the recorder of liquidations, is built earlier and brings the common part of the server; part 0 adds these venues |
| `config/schema.py`, `config/doctor.py` | the tables and keys of 4.6 |

No new table in the store. Funding, fees and events go to the journal and the ledger that exist.

### 4.2 Types

The design names `AccountReader` without its methods, and M5a writes it first. If the names there differ, M5a wins and the content
below stays.

```python
@dataclass(frozen=True)
class KeyReport:                       # what the venue says about the key in use; None = the venue does not say
    account_id: str                    # compared with CRYPTO_QUANT_LIVE_ACCOUNT in live
    can_trade: bool | None; can_withdraw: bool | None; can_transfer: bool | None; can_borrow: bool | None
    products: tuple[str, ...] | None
    ip_bound: bool | None; expires_at: datetime | None

@dataclass(frozen=True)
class OrderEvidence:                   # one order as the venue tells it, however many ids it has there
    client_id: str; venue_order_ids: tuple[str, ...]
    status: OrderStatus; filled_qty: Decimal; avg_price: Decimal | None; ts: datetime

class AccountReader(Protocol):         # read-only; it can call only the addresses of its list, which is tested
    def server_time(self) -> datetime: ...
    def key(self) -> KeyReport: ...
    def config(self) -> AccountConfig: ...
    def events(self, since: datetime) -> History[AccountEvent]: ...
    def order(self, client_id: str) -> OrderEvidence | None: ...     # None: the venue said "no such order"
    def open_orders(self) -> tuple[OrderEvidence, ...]: ...
    def fills(self, since: datetime) -> History[Fill]: ...
    def margin(self) -> tuple[PositionMargin, ...]: ...              # empty on spot
```

`PositionMargin` holds instrument, signed quantity, mark, equity behind the position, maintenance rate, and `liquidation_price:
Decimal | None`: Hyperliquid reports it, Deribit always sends `null` [doc]. All of one answer belong to one moment.

**Why the reader also reads orders and fills.** The adapter of Hyperliquid can be deaf for 10 to 45 seconds after a reconnect (5.2). The rules of
11.3 wait only `answer_timeout_s` (5) and `stop_deadline_s` (20). With a second, independent way to ask, the executor learns of a fill in time
and protects it. The same fill later arrives through the adapter and is dropped by its `venue_trade_id` (11.2). The reader never sends an order.

**A stop for a fill that the engine has not seen.** The stop still leaves through the adapter, while Nautilus knows no position. Its risk
engine refuses a reduce-only order that names a position it does not know; without that name this check is skipped [code]. So the stop
is sent **without a position id**. If the stop then fills before the late entry fill arrives, the engine refuses that fill [code]: our
journal counts, no new entry goes out, and the run reconciles when the stream is back. That such a stop reaches the server is the first
loopback question of part 0. If it does not, live at Hyperliquid stays closed, and such a fill is reported as `position_unprotected`.

**Quirks** that all three use: `stop_has_worst_price`, `label_is_unique`, `cycle_environment`, `soak_environment`, `min_adapter`.

### 4.3 New rule: a stop that fired and did not fill

A stop-market order is not a promise. At Bybit the venue turns a market order into a limited one, and cancels what finds no counterparty
[doc]. At Hyperliquid the stop has a worst price [code]. So a stop can be **gone while the position is still there**.

1. The stop fired and the position is not zero: either the stop is final (filled in part, cancelled or expired), or it is still open `[orders]
   answer_timeout_s` (5) after the trigger. The documentation of Hyperliquid describes such a stop that rests in the book instead of filling. An
   open one is cancelled by id first, and the rest waits for the confirmed cancel, at most `stop_deadline_s` as in 11.3.
2. ACTIVE, REDUCING or flatten: the rest leaves as an `exit` by the path of 11.1 (limited order; plain market when the reference is missing or
   old). When that order is final and something is left, the next one goes out, with a new id, but not sooner than `[orders] exit_retry_s` (5)
   after the one before.
3. HALTED or not reconciled: no exit, as in 11.3. A new stop for the rest is placed by the rule of 10.1: the market is past the old
   trigger, so the distance is taken from the present reference. If the venue refuses it, `position_unprotected`.
4. In every case: one alert `stop_not_filled` with the quantity left. Entries of the instrument are cancelled and it is `stopped_out`.

### 4.4 New rule: the stop must come before the liquidation

A stop beyond the liquidation price protects nothing, and a stop may fill up to 10 % worse than its trigger (5.2). Before each entry on a
perpetual, the gate computes the account as if **every** stop had filled at its worst price `F`, not at its trigger `S`:

```text
e = stop_slippage_bps / 10000        F = S * (1 - e) for a long, S * (1 + e) for a short        (shipped: 1000, so 0.90 and 1.10)
left = W + sum_i q_i * (F_i - M_i)                   needed = liquidation_margin_factor * sum_i mm_i * |q_i| * F_i        (shipped: 2)
refuse with `stop_beyond_liquidation` when left < needed
```

- `q` is signed: plus for a long, minus for a short. `M` is the mark **of the same moment as `W`**, not the entry
  price: `W` already contains the gain or loss that is not yet realised, and counting from the entry price would count it twice.
- `W` is the equity behind the position. At Deribit: the equity of the sub-account. At Hyperliquid: the isolated margin that the venue
  reports for the position, plus, for the part being bought now, its notional divided by the leverage set at the venue.
- The part being bought now uses its limit price as `M`. Unresolved entries count as filled, at their limit price.
- `mm` is the maintenance rate that the **venue** gives for that size (5.4, 5.5). None: the entry is refused with `margin_rate_unknown`.
- `stop_slippage_bps` and `liquidation_margin_factor` are keys of `[guards]` (4.6), the same for all venues. A larger value refuses more entries,
  so the shipped one is the lower bound [default]. At Deribit the 10 % is an assumption, not a limit: its market stop has none of ours. At
  Hyperliquid each position is tested alone; at Deribit all of the sub-account together.

A new position of one coin at 48,000 with `mm = 1.25 %` and the shipped values:

| Leverage, stop distance | Trigger | Worst price | Liquidation price | Left | Needed | Result |
|---|---|---|---|---|---|---|
| 1, 10 % | 43,200 | 38,880 | none | 38,880 | 972 | allowed |
| 3, 10 % | 43,200 | 38,880 | 32,405.06 | 6,880 | 972 | allowed |
| 3, 20 % | 38,400 | 34,560 | 32,405.06 | 2,560 | 864 | allowed |
| 5, 10 % | 43,200 | 38,880 | 38,886.08 | 480 | 972 | **refused**: the trigger alone would look safe |

This never replaces `max_leverage`; the stricter one decides. The recommended setting at the venue is leverage 1.

### 4.5 Keys that end

All three venues can end a key by date. A dead key cannot send an exit. So the reader reads the end where the venue tells it: an alert from
`key_warn_days` (14) before, repeated every `key_end_repeat_hours` (24), and no new entry in the last `key_block_days` (3); exits and stops go
on. Where the venue does not tell the date, the start says so and names the rule of the venue. A Bybit key bound to an IP address has no end; the
venue then sends the date 1970-01-01 and a negative number of days [doc], which means "none" and not "ended".

### 4.6 Configuration

Added by `doctor`, the venues switched off, each with its release; the keys of the first block come with 0.2.1. Every release raises
`config_version` by one. Nothing here loosens a guard. "At least" and "at most" are safety bounds (13.1): the shipped value is the loosest one
that the schema accepts. In `live-guarded.toml` the four keys of `[guards]` are `"unset"`, like the others there.

```toml
[guards]                                 # four more keys
stop_slippage_bps = 1000                 # basis points that a stop may fill beyond its trigger (4.4, 5.4); at least 1000, up to 2000
liquidation_margin_factor = 2            # times the maintenance margin that must be left when every stop fills badly; at least 2, up to 10
key_warn_days = 14                       # days before the end of a key from which alerts are sent; at least 14, up to 90
key_block_days = 3                       # days before the end of a key without new entries; at least 3, below key_warn_days

[orders]
exit_retry_s = 5                         # seconds between two exits for what a fired stop left (4.3); 1, at most 5

[alerts]
key_end_repeat_hours = 24                # hours until the alert on the end of a key is sent again; 1, at most 24

[monitor]
reader_silent_s = 60                     # seconds without an answer of the AccountReader before an alert; 10, at most 60

[execution.bybit]                        # 0.2.1
enabled = false
products = ["spot"]
api_key_env = "BYBIT_API_KEY"            # the NAME of the variable, never the key
api_secret_env = "BYBIT_API_SECRET"
demo_environment = "testnet"             # testnet | demo; read only when mode = "demo"

[execution.hyperliquid]                  # 0.2.2
enabled = false
accept_terms = ""                        # typed by the user, with the date
products = []                            # "perp" is typed by the user
agent_key_env = "HYPERLIQUID_AGENT_KEY"  # an AGENT key; the key of a wallet that holds funds is refused
account_address_env = "HYPERLIQUID_MASTER_ADDRESS"
reader_poll_s = 1                        # seconds between two questions while an order has no answer (5.2); 0.5, at most 1
funding_read_delay_s = 120               # seconds after the hour until the funding is read; 60 to 240
funding_wait_min = 10                    # minutes after the hour, then missing funding is unexplained and halts; 5, at most 10

[execution.deribit]                      # 0.2.3
enabled = false
accept_terms = ""
products = []
api_key_env = "DERIBIT_CLIENT_ID"
api_secret_env = "DERIBIT_CLIENT_SECRET"
```

- `accept_terms` at Hyperliquid and Deribit records two things, and `init` says both: the user read the terms of the venue, and the user
  knows that no Brazilian authorisation of it was found. No tool fills it.
- The variable of the agent key does **not** use the name that the adapter looks for. If one of `HYPERLIQUID_PK`,
  `HYPERLIQUID_TESTNET_PK`, `HYPERLIQUID_VAULT`, `HYPERLIQUID_TESTNET_VAULT` or `HYPERLIQUID_ACCOUNT_ADDRESS` is set, the start refuses
  and names it: the native client would read it on its own, and people put wallet keys there. At Bybit and Deribit there is no such
  refusal: the keys are handed over explicitly and removed from the environment, as in 11.3.
- `2 * reader_poll_s` must be below `[orders] answer_timeout_s`; else the file is refused and both keys are named (5.4, budget).
- `stop_slippage_bps` is also what the stop at Hyperliquid carries. A larger value also lets that stop fill further away. Whether the venue takes
  more than 1000 is **open**; the cycle of section 8 runs with the value of the file.
- `[accounts.<name>]` as in 13.1. `products_allowed` must also name the product (check 7).
- No new command. `test execution bybit | hyperliquid | deribit`, `providers test`, `doctor` and `trade ...` learn the names.
  `test execution` gains `--environment testnet|demo`, for Bybit only.

## 5. The venues

### 5.1 The key of Hyperliquid: can this venue be served at all?

**The problem.** Our rule: the package never asks for, stores or logs the private key of a wallet that holds funds. At Hyperliquid
there is no API key and secret; every order carries a wallet signature. The venue offers **agent wallets** (it calls them API wallets):
a second key, approved once by the owner, which signs orders for the owner's account [doc].

**An agent key is a private key.** Calling it something else would be dishonest. It differs in what it can do:

| | Key of the wallet (master) | Agent key |
|---|---|---|
| sign orders, cancel, change leverage | yes | yes [doc] |
| withdraw to a chain, send USDC to another person, approve other agents | yes | no: these need a signature of the master [doc; the public SDK of the venue says "does not have permission to transfer or withdraw funds"] |
| move money between the perpetual and the spot part of the **same** account, deposit into staking | yes | **yes** [doc] |
| move money into a vault or a sub-account of the owner | yes | **assume yes**: the public SDK signs both like an order, not like a withdrawal; never tried |
| change the account mode, up to portfolio margin | yes | **yes** [doc] |
| hold money | yes | it does not need to; ours must be empty |
| end | never | by date, at most 180 days; revoked by the owner at any time; removed when the account of the owner has no funds [doc] |
| bound to an IP address | no | **no**: this protection does not exist here |

**So: a thief with the agent key cannot withdraw, but can lose the whole account**, for example by trading against themselves at a bad
price. The only real limit is the money in that account.

**Options**

| | Option | Judgement |
|---|---|---|
| **a** | agent key from the environment, proved to be an agent before its first use, on a wallet made for this and nothing else | **chosen** [author] |
| b | a separate signer (hardware wallet, browser wallet, own process) that the package only asks | not possible now: the adapter takes a key and has no place for a foreign signer [code]; a click per order would also end unattended stops |
| c | data, backtest and paper only | the fallback, and the state while no agent key is there |

The design already allows option a in one sentence (section 2: "One exception, from 0.2.2: a Hyperliquid agent key"). This document
fills it with conditions, and the author confirmed it knowingly on 2026-12-25.

**Conditions of option a.** All are checked at each start, before the execution client exists and before anything is signed. The questions
go to the public address `/info`, which needs no key. Tests use random bytes made inside the test, never a stored key.

1. The key comes from the variable named in `agent_key_env`. In live it must stand in the **real environment**: a value from `.env` is
   refused. It is wrapped in the masked type, handed over explicitly, and removed from the environment of the process.
2. Its address is derived by the public HTTP client class of the adapter (`get_user_address`), built for this and then dropped. The package
   holds no signing code.
3. `userRole` of that address must say `agent`, and its `data.user` must be the typed master address. `user` means that this is the key of
   a normal wallet: refused with `not_an_agent_key`, and the text says to take that key out of the machine. `missing`, `vault`,
   `subAccount` or another master: refused as well.
4. The agent address itself must hold nothing (perpetual and spot part are zero).
5. `userRole` of the master address must say `user`. Sub-accounts are not served in this release: the venue opens them only after
   100,000 USD of traded volume [doc].
6. The agent must appear in the list of **named** agents of the master, with its end date (`extraAgents`, seen in the public SDK). An
   unnamed agent is refused: approving another unnamed one anywhere, for example on the web page, silently ends it [doc].
7. One agent per run and per process, because nonces are counted per signer [doc]. An ended agent address is never used again.

The user creates the wallet, funds it, and approves the agent on the page of the venue. The guide says it in that order: *new wallet; only
money you can lose; named agent with an end date; copy the agent key only*. **No command asks for, creates or approves a key.** Condition
3 cannot undo that a wrong key was typed: it was in the memory of the process for a moment. The message says so.

### 5.2 What each adapter gives and lacks

| | Bybit spot | Hyperliquid perpetual | Deribit linear perpetual |
|---|---|---|---|
| settings we force | `product_types=[SPOT]` (the default is linear); no leverage; no automatic loan or repayment | `product_types=[PERP]`; `include_builder_attribution=False`; no scheduled cancel | `product_types=[FUTURE]`, then a list of allowed instruments |
| order types used | limit, IOC limit, stop-market | the same | the same |
| `reduce_only` | **no** on spot [doc] | yes | yes |
| `trigger_by` | last | mark, the only one [doc] | mark (last and index exist) |
| times in force | GTC, IOC, FOK; `DAY` refused | GTC, IOC | GTC, IOC, FOK, day |
| attached stop | the adapter can send one through `params` [doc]; **not used**: it would lock the coins and carry no id of ours | not in the adapter | exists at the venue, not in the adapter |
| orders sent once | yes: only reads are repeated [code]; another page of the same documentation still says that Bybit may get one twice, so 7.3 decides | yes [doc] | yes [code] |
| `client_id` at the venue | `orderLinkId`, at most 36 characters, unique [doc] | `cloid` of 16 bytes, a hash [code] | `label`, at most 64; **not unique** [doc] |
| `id_uniqueness` | `open`, the careful value (whether ended ids stay blocked: to be shown) | none, until the testnet shows more | none |
| rate limits that matter | 600 requests in 5 s per IP; 30 conditional orders per symbol | 1,200 weight a minute per IP; 10,000 actions, then one more per USDC traded; 1,000 open orders | orders 5 a second, burst 20; log 1 a second; too many: disconnected |
| `min_notional` | from the instrument (`minOrderAmt`) | 10 USD | smallest size 0.0001 BTC; no amount |
| fees on a buy | taken from the **coin bought** | USDC | USDC |

A broker tag that the adapter of Bybit sends with its orders cannot be switched off in its Python settings [code]. It costs the user
nothing that I could find, and our docs name it.

**Faults of the adapters that we handle**

| Venue | Fault | What we do |
|---|---|---|
| Bybit | live and testnet send orders by WebSocket, **the demo account by REST** [doc]. A pass in demo says nothing about the live path | the demo cycle runs on the **testnet**; the long run in demo (section 8) |
| Bybit | a spot stop is sent without the field `orderFilter`, and with two trigger fields that the venue documents only for contracts [code]. The venue says that a trigger price alone makes it a conditional order [doc] | first question of the gate: it must rest as `StopOrder`. If not, no live |
| Hyperliquid | **the stop has a worst price**: trigger less 0.5 % by default [code]. A larger gap can leave the position open after its stop fired | every stop goes out with `market_order_slippage_bps` = `[guards] stop_slippage_bps`, shipped as 1000, that is 10 %, the value that the venue's own page uses for its stops [doc] |
| Hyperliquid | after a reconnect the stream of orders stands still for 10 to 45 seconds; on the testnet a reconnect comes every 10 to 12 minutes (issue 5980, open) | the reader of 4.2 asks every `reader_poll_s` (1) while an entry, an exit or a stop has no answer |
| Hyperliquid | an order that ended is found again under its hash, not under our id (issue 5981, open); with the other policy the engine would declare it cancelled | `RETAIN_UNRESOLVED` as in 11.2 keeps it open in the engine; the reader maps the hash back to our id and its answer closes it in the journal |
| Hyperliquid | margin rates are missing in the instrument (issue 5642, open) | 4.4 uses the rates of the venue, never those of the engine |
| Deribit | no `isolated` field on orders, and isolated orders are not read [code] | one sub-account per run (5.5, change 1) |
| Deribit | requests carry no deadline: `valid_until` stays empty [code] | entries and exits are limited in price, so a late order cannot fill far away. A late one still counts: 11.2, step 6 |
| Deribit | the venue knows the state `triggered` for a stop that fired [doc]. The adapter does not: it drops the event, and a report shows that stop as still resting [code] | the reader decides: a stop in this state protects nothing, and 4.3 starts to count |
| all | funding is not reported as an event of the account | `AccountReader.events` |

### 5.3 Bybit, spot (0.2.1)

- **Capabilities**: buy and sell own coins only; `short`, `reduce_only`, `quote_qty` = no; stop on the last price; lookup by
  `client_id` = yes.
- **Stop**: one stop for the whole holding, `after_fill`. The stop does **not** lock the coins before its trigger [doc], as at OKX. So the
  rule of 11.3 holds without change: cancel, confirm, then sell. A stop left behind could sell coins of a later entry.
- **Size**: the buy fee is taken from the coin. The stop covers the coins after the fee, rounded down. The entry is refused when stop price
  times that quantity is below the minimum of the venue.
- **`AccountReader`**: signed GET requests to `user/query-api`, `account/info`, `account/wallet-balance`, `account/query-dcp-info`,
  `account/transaction-log`, `order/realtime`, `order/history`, `execution/list`, `market/time`. Nothing else is in its list.
- **The key** is refused when it is read-only, or when any list of permissions other than `Spot` has an entry (withdraw, transfer,
  derivatives, options, convert, Earn and every name we do not know); and in live when it is not bound to an IP address.
- **The account** is refused when any coin shows a loan, or when a disconnect rule for spot (DCP) is on: it would cancel the stops. The
  venue offers that rule to institutions only. The demo account cannot answer this question [doc]: the run notes it and goes on.
- **Events**: the log keeps two years and answers at most 7 days per question. `TRANSFER_IN` and `TRANSFER_OUT` become `transfer`,
  `INTEREST` becomes `interest`, `FEE_REFUND` and `AIRDROP` become `adjustment` with their cause. Every type that is not in our list is
  `unexplained` and halts, `BORROW` and `LIQUIDATION` above all.
- **Clock**: the venue accepts a time stamp from `recv_window` before until 1,000 ms after its own clock. As at OKX (11.2), `recv_window` is
  `answer_timeout_s` in milliseconds (5,000); that the adapter lets us set it is **open**.
- **Memory of the venue**: a cancelled order without a fill stays in the history for only 24 hours [doc], and demo orders for 7 days. After
  a longer stop of our process, "no such order" is therefore no proof; the balance and the fills decide, and a doubt halts.
- **Funding, margin, liquidation**: none on spot without a loan.
- **Brazil** [note]: Bybit moves residents to a local entity since 2026-09. The press lists bots, derivatives and margin as closed there.
  The guide of the API names an address for the "Brazil international account" and says nothing about API keys of the local entity.
  Whether "bots" covers trading by API is **open**. The author asks the support of the venue in writing; no live there before the
  answer [author].

### 5.4 Hyperliquid, perpetuals (0.2.2)

- **Instruments**: only those of the venue itself, quoted in USDC. BTC and ETH in the examples.
- **Margin settings**, read with `activeAssetData` for each instrument: `isolated`, and an integer leverage not above `max_leverage`. If they
  differ, the start refuses and says where the user changes them; the agent could change them, and our code never does.
- **Account mode** (`userAbstraction`): only `disabled`, which we read as the "standard" mode that the venue recommends for automated users
  [open: no page says that the two names are one; nor what `default` means, so the user sets the mode once]. There the cash of the perpetual part
  stands in `clearinghouseState`. In the unified mode it stands in the spot state, so a reader of the wrong place would see zero. All other
  values are refused with `account_mode_refused` [default]. It is read again at each reconciliation.
- **Entry and exit**: IOC limit at reference and collar. The reference is mark from the stream, not older than `[guards] reference_max_age_s`
  (10). The adapter needs a quote for a plain market order; without one it refuses [code], and the rule of 11.3 for an exit without an answer
  takes over.
- **Stop**: reduce-only, on mark, for the whole position. New one accepted before the old one is cancelled. The worst price is the `F` of 4.4,
  shipped as `trigger * 0.90` for a long and `trigger * 1.10` for a short, then rounded by the adapter to the nearest price of 5 significant
  figures [code]. The documentation gives market stops a tolerance of 10 % and does not say how it reads this field for them [open, first
  question of the gate].
- **Minimum**: 10 USD per order. Until the testnet shows which price the venue multiplies, our check uses the smaller one: `qty * F >= 10` for a
  long. With a stop at 10 % and the shipped values, an entry below 12.35 USD is therefore refused.
- **Our id and theirs**: the venue sees `hyperliquid_cloid_from_client_order_id(client_id)`, a public function of the adapter. The journal
  keeps both. After a restart the reader matches open orders, history and fills by this hash.
- **Funding**: every hour, on the **oracle** price times size times rate; one eighth of the 8-hour rate, at most 0.5 % an hour. The reader takes
  `userFunding` `funding_read_delay_s` (120) after the hour, and at each reconciliation **before** it compares cash. Each row is booked as
  `funding`. A comparison between the hour and that read waits for the row; `funding_wait_min` (10) after the hour the difference is unexplained.
- **Liquidation**: on mark. Maintenance is half of the initial margin at the largest leverage: 1.25 % for a coin with 40x. The reader takes it
  from the margin table in `meta`, at the step that holds the size after the entry. The formulas of 8.3 give the same price as the formula in the
  venue's documentation. Below two thirds of the maintenance margin a backstop takes the position. Liquidation and automatic deleveraging arrive
  in the fills; they become `liquidation` and `adl`, alert and halt the run.
- **History for tests**: the venue serves only the last 5,000 bars of each interval: 17 days of 5-minute bars, 208 days of hourly bars. So the
  event backtest of a run here uses hourly bars, or 5-minute bars of another venue as a stated assumption, never a mix (13.1).
- **Budget of requests** (1,200 a minute, shared with the adapter and everything else on that IP address). Start: `userRole` twice 120; `meta`,
  `extraAgents`, `userAbstraction`, open orders, order history, fills and funding 7 * 20 = 140; `activeAssetData` for two coins 40; both states
  of the master and of the agent 4 * 2 = 8. Together **308**, and up to 225 more for long lists (one per 20 rows: 2,000 orders, 2,000 fills, 500
  fundings): **533**. The worst minute after it, with the shipped values: `orderStatus` once a second 120, both states 4, open orders, fills and
  funding 60: **184**. The question each second is always `orderStatus` (weight 2), never the list of fills (20). Several waiting orders take
  turns. A new entry goes out only when `(waiting + 2) * reader_poll_s` is below `answer_timeout_s`, the 2 for the entry and its stop; so each is
  asked in time. With the shipped values: not while three wait.
- **No deadline**: the adapter does not set `expiresAfter` [code]. As at Deribit, the limit price bounds a late order.

### 5.5 Deribit, linear USDC perpetuals (0.2.3)

- **Instruments**: `BTC_USDC-PERPETUAL` and `ETH_USDC-PERPETUAL`. The start refuses any other open position in the account.
- **Margin: the rule of the design cannot hold here as written.** The venue has an isolated margin: an order with the field `isolated` goes into
  a hidden sub-account that the venue manages [doc: guide of Coinbase for the same API]. **The adapter cannot use it**: it never sends the field
  and does not read those orders [code]; the order page of Deribit does not list the field either. The older way is an own **sub-account** for
  the position and its margin [doc, through a search result; the page itself refused to open]. So, at Deribit, "isolated" means here: one
  sub-account per run, `margin_model = segregated_sm`, no other position, only the money of that run. If a position goes wrong, the most it can
  take is that sub-account. This bounds a loss by **margin**, not a stolen key: the venue has a call that turns the login of one sub-account into
  that of another [doc], and whether a key made inside a sub-account may use it is **open**. Accepted [author]: change 1 of section 9.
- The start refuses `cross_sm`, `cross_pm`, `segregated_pm`, a true `cross_collateral_enabled`, and an account of type `main`.
- **Leverage** cannot be set through the adapter. The gate bounds it: the sum of notional divided by the equity of the sub-account stays at or
  below `max_leverage`. Then the rule of 4.4 with **all** positions of the sub-account.
- **Liquidation** is one test for the account: equity below the sum of maintenance. With one position the formulas of 8.3 hold with `W` = equity.
  With two there is no single price; the ledger uses the test of 8.3 for cross margin. The venue changed its margin rates in 2026-08, and the
  adapter does not carry them. In supervision, `mm` is `maintenance_margin` of `get_position` divided by size times mark. For an entry
  that number does not exist or belongs to the old size, and the fields of `get_margins` hold only the **initial** margin, though its text
  promises both [doc]. So an entry uses the initial margin divided by the notional, or the first number if larger: it only refuses more.
- **The label is not unique.** The venue will accept the same label twice. At this venue only our journal stops a double order. So the sealed
  path has one more check: an id that stands in the journal as sent is refused by the executor itself, at every venue.
- **A stop has two lives.** The stop is one order with its own number; when it fires, the venue creates a second order **with the same label**
  [doc]. Both are one intent: `OrderEvidence.venue_order_ids` holds two numbers, linked by `trigger_order_id`, and the fills of the second belong
  to the stop. Two *live* orders with one label and no such link halt the run.
- **Finding an order**: by label the venue answers only for orders that are open or ended in the last 30 minutes. For older ones the reader asks
  the order history and the history of triggers. "No such label" is evidence that an order is dead only after all three say so.
- **Late fills**: since 2026-12-08 the venue delays some orders, and a cancelled order can still fill. The rule of 11.2 covers it.
- **Collar**: the quote calls of REST share 1 request a second, so the reference is mark from the stream, never a REST call. Prices beyond the
  band of the venue are refused by one page of its documentation and moved to the edge by another; both are handled, and 4.3 covers what is left.
- **Funding** runs without a break and reaches the cash at a trade and at the daily settlement. The log gives it as `interest_pl`, "since the
  previous trade or position change" [doc]. The ledger books it when the row appears. Between two rows the run compares **equity**, not cash, and
  shows the unbooked part.
- **Events** from `get_transaction_log`, by the field `type` of the row, not by the search words of the question, which differ [doc]: `trade` is
  a fill (side `liquidation buy` or `liquidation sell`: `liquidation`); `settlement`; `liquidation transfer`: `liquidation`; `ADL transfer` and
  `ADL commission`: `adl`; `transfer`, `deposit`, `withdrawal`: `transfer`; `correction`, `reward`, `socialized fund` and `socialized refund`:
  `adjustment` with their cause and an alert. The venue may add types at any time [doc]: an unknown one is unexplained and halts.
- **The key** needs `trade:read_write`, `account:read` and `wallet:none`. The answer to the login lists what the key really has [doc]. The start
  refuses any other scope that can write. The guide of the adapter names `wallet:read`, but its code calls no method of the wallet [code]; if the
  gate shows that it is needed, `wallet:read` is accepted, never more. The login uses the signed form, so the secret does not travel.
- **IP address and end of the key**: the method that lists keys asks for the second factor [doc], so the reader does not call it and both values
  are `None`. Keys end after 6 months, unless the user made one without an end, which the venue allows only with an IP list [doc]. The start says
  that the venue did not confirm it, as in check 7. A login with an ended key gives error 14071; it can be renewed for 14 days.
- **Cancel on disconnect** is off by default. If the user switched it on for the account, each lost connection would remove our stops. The start
  reads it (`get_cancel_on_disconnect`, scope `account`) and refuses when it is on. We never switch it.
- **Brazil** [note]: not named in the restricted list of 2026-10-06; eligible retail clients go through its company in Panama; no Brazilian
  authorisation found. The author accepts this risk [author]; every other user decides alone through `accept_terms`.

## 6. Errors and safety

All rules of 11.3 hold. New refusals, each with a stable name and one sentence that says what to do:

| Name | When |
|---|---|
| `not_an_agent_key` | conditions 3 to 6 of 5.1 fail |
| `foreign_key_variable` | Hyperliquid: one of the five variables of 4.6 is set |
| `key_can_withdraw`, `key_too_wide`, `key_not_ip_bound` | the venue says so |
| `key_ends_soon` | new entry in the last `key_block_days` |
| `margin_mode_refused`, `leverage_refused`, `account_mode_refused` | settings differ |
| `account_not_dedicated` | Deribit: main account, or a position that is not of this run |
| `venue_cancels_on_disconnect` | the venue would remove the stops |
| `stop_beyond_liquidation` | 4.4 |
| `margin_rate_unknown` | the venue gives no maintenance rate |
| `terms_not_accepted` | `accept_terms` is empty |
| `id_already_sent` | an id stands in the journal as sent |

What a trader should know, and what the README and `init` say in these words:

- **The stop is not a promise.** At Hyperliquid, as we read its rules, it does not sell below 90 % of its trigger (`stop_slippage_bps` as
  shipped). With a stop at 10 % that is 81 % of the entry price. Below that the position stays open and the package sends exits; with leverage,
  the next thing below is the liquidation.
- **While our process is down**, a stop that already rests at the venue still works. Nothing else does: no exit, no new stop, no alert
  except the missing heartbeat.
- **The agent key can lose the account.** Put only that money there.
- **Funding is a cost of time.** At the cap of Hyperliquid a position pays 0.5 % of its value per hour.
- **Two venues are not twice as safe** when one strategy trades both. `max_gross_notional` and the daily loss count them together (11.3).

A failure of the reader is never "all is well". No answer from the reader: no new entry at that venue; after `[monitor] reader_silent_s` (60) an
alert `reader_silent`; stops and exits go on through the adapter.

## 7. Tests with known answers

Markers as in section 14 of the design: no key and no network in CI.

### 7.1 The loopback venue

The adapters accept another address for each of their connections, and their own tests use unencrypted local ones [code; for Deribit over HTTP:
doc]. So `testing/loopback/` runs a small server on `127.0.0.1` that speaks the messages of each venue with **invented** values, and the real
native adapter talks to it. This tests what a scripted venue inside Nautilus cannot: the fields that really leave the machine. The first task of
part 0 checks this from Python. If one adapter does not accept it, that venue keeps the scripted venue of M5a, and its rows below marked **L**
wait for the testnet; the report says so.

Each server can: lose an answer, answer late, close the connection, refuse, fill in part, fire a stop and leave a rest, send a fill twice, and go
silent for 45 seconds. It does **not** prove that a signature is right: rows 15 and 16 do that for two venues, and for Hyperliquid only the
testnet does.

### 7.2 Known answers (computed by me with the shipped values; the numbers are invented unless noted)

| # | Test | Expected |
|---|---|---|
| 1 | cloid of `CQ0123456789abcdef0123456789` | `0x78886597f58b9025c3c3976b34e5d1f5` (computed without the adapter). With SHA3-256 it would be `0xb09b97e5...`: a wrong hash fails |
| 2 | Hyperliquid, long at 48,000, stop 10 %, trigger 43,200 | worst price 38,880 with 1,000 bps; 42,984 with the default, and the test proves that the default is not used **L** |
| 3 | the same for a short: trigger 52,800 | 58,080 **L** |
| 4 | rounding of the worst price to 5 figures: trigger 1,567.1 | sell 1,410.4 (from 1,410.39); buy 1,723.8 (from 1,723.81), to the nearest **L** |
| 5 | smallest entry at Hyperliquid, stop 10 % and 20 % | 12.3457 and 13.8889 USD; one cent less is refused with `position_below_stop_minimum` |
| 6 | liquidation, long, 5x, `P0 = 48,000`, `mm = 0.0125` | 38,886.0759 by 8.3 **and** by the formula of the venue; short 56,888.8889 |
| 7 | liquidation, 1x | long none; short 94,814.8148 |
| 8 | example in the venue's documentation: `rawUsd = -95.059824`, `szi = 0.0335`, largest leverage 50 | 2,866.2694, equal to the printed 2,866.26936529 to 1e-3 |
| 9 | table of 4.4 | all four rows, refused only at 5x |
| 9a | long 1 from 48,000 at 5x, mark now 52,000, `W = 13,600`, stop 43,200 | left 480, needed 972: refused. Counted from the entry price it would be 4,480 and allowed: fails |
| 9b | short 1 from 48,000, stop 52,800, worst price 58,080 | at 3x left 5,920, needed 1,452: allowed; at 5x left -480: refused |
| 10 | funding, long 2 BTC, rate 0.0000125, mark 50,000, oracle 50,100 | -1.2525; the value on mark, -1.2500, fails |
| 11 | funding rate with a premium of 1 % | 0.95 % for 8 hours, 0.11875 % an hour. On 100,000 USD: 118.75 an hour. 950 would mean that the hour was taken for 8 hours |
| 12 | row of the documentation: `szi = 49.1477`, rate 0.0000417, `usdc = -3.625312` | a long pays; the oracle price behind it is 1,768.91 |
| 13 | Bybit: buy 0.001 BTC at 48,000, fee 0.1 % in the coin, step 0.000001 | stop for 0.000999, worth 43.16 at 43,200; a stop for 0.001 fails |
| 14 | Bybit: minimum 5, fee 0.1 %, stop 10 % | smallest entry 5.5612 |
| 15 | signature Bybit: secret `demo-secret`, text `1766620800000` + `demo-key` + `5000` + `accountType=UNIFIED` | `e1c3910d...4ec48bae` (HMAC-SHA256) |
| 16 | signature Deribit: secret `demo-secret`, text `1766620800000\nabcd1234\n` | `ee3b8c74...8456e8b7` |
| 17 | Deribit, equity 100, short 0.002 BTC at 48,000, `mm = 0.01` | leverage 0.96; liquidation 97,029.7030 |
| 18 | Deribit, equity 100, long 0.002 BTC, stop 10 % | worst price 38,880, left 81.76, needed 1.5552: allowed. A second position is added to **both** sums |
| 19 | Deribit, long 0.002 BTC, index 48,000, 24 hourly rates of 0.00001 | funding -0.02304 USDC, equal to `interest_pl` of the invented row |
| 20 | Deribit, daily row `cashflow = 298.80`, `interest_pl = -1.20`, `commission = 0`, `change = 298.80` | price 300, funding -1.20, cash +298.80. The cash always comes from `change`; that `change` of this row contains the funding is our reading and **open** |
| 20a | Deribit, trade row with `profit_as_cashflow = true`, `cashflow = 50`, `commission = 0.02`, `change = -0.02` | cash -0.02; the 50 stay unsettled in the equity. Booking 50 as cash fails |
| 21 | budget at Hyperliquid, two coins | start 308, with full lists 533, minute 184; start and minute together below 1,200 |

### 7.3 Behaviour

| Test | Must hold |
|---|---|
| each venue: every order method of the engine is fired | each order at the server is in the journal, earlier (as in section 14) |
| each venue: first answer lost, connection closed, 45 s of silence | exactly one request per id reaches the server **L** |
| 45 s of silence after a fill at Hyperliquid | the reader sees the fill, the stop leaves through the adapter without a position id and is at the server within 5 s; the late fill is booked once **L** |
| the same, and the stop fills before the late entry fill | our journal and ledger are flat; no new entry until reconciled **L** |
| stop fires, 40 % is filled, the rest is cancelled, or stays open for 5 s | ACTIVE: exits until zero, one alert. HALTED: one new stop for 60 %, no exit |
| Deribit: stop fires (state `triggered`), second number with the same label | the stop no longer counts as protection; one intent, one fill; the same label twice without a link: HALTED |
| Deribit: restart after 31 minutes | the order is found in the history, not declared dead |
| the key is that of a wallet, of another master, unnamed, ended, not empty | each refused before the execution client exists; the key is in no log, error, journal or `repr` |
| key with one more permission, for every permission of each venue | refused; a permission with an unknown name is refused too |
| the reader calls an address outside its list | impossible: the list is checked in the client. No listed one changes anything |
| unknown event type | `unexplained`, HALTED |
| two processes, one agent | the second refuses |
| Bybit: 31st conditional order of a symbol | not sent: we hold one stop per symbol; foreign ones are counted |
| each key of 4.6: another value, then one step beyond its bound | the edge moves with the value; `ConfigError` with file, line and key |
| paper, backtest, demo of one strategy on the loopback | same targets, same ids, same journal without the fields of the venue |

Contract suites of `crypto_quant.testing` cover the three entries, so a user can run them on an own adapter. The coverage gate stays at 90 %.

## 8. The gate from demo to live

Nothing here changes the eight checks of 11.3. It says what "passed" means at each venue. **All rows are acts of the user or need the user's
account; no agent makes one.**

| Step | Bybit | Hyperliquid | Deribit |
|---|---|---|---|
| test account | testnet (own account; new users may wait 48 hours for a key [guide of the adapter]) and demo (inside the real account) | testnet. The free test money needs an **earlier real deposit** with the same wallet [doc]; the author makes it when part 2 is finished [author] | test site: a separate account, and a sub-account in it |
| demo cycle of 11.3 | testnet, because it uses the live path | testnet | testnet |
| 14 days of 17 | demo, with real prices, if it takes spot stops [open]; else testnet | testnet | testnet |
| questions that the cycle must answer and record | rests the stop as `StopOrder`? does it lock coins? is an ended id refused again? does the venue enforce `recv_window` on the WebSocket path (the adapter sends it)? | does the stop use the worst price as we think? which price counts for the 10 USD? are ended ids found? can a user set the standard mode on the page? | does the adapter follow the second number of a stop? is `wallet:none` enough? how does a log row split cash and funding? is a stop beyond the price band refused or moved? can a key of a sub-account reach another one? |
| before live | written answer of the venue on API trading for this kind of account | the seven conditions of 5.1 hold, on the new wallet that holds only the money of this run | sub-account made, `accept_terms` typed |

Then, for each venue on its own: a final 2.x of NautilusTrader through the upgrade gate and the cycle repeated on it (17); the author's file with
all limits; **the first live pass is attended** (`trade run --live` without `unattended`) and is the author's act. An attended pass may happen
while the label is `experimental`; an unattended one may not (check 6).

- Testnet prices are not real prices. `max_live_vs_sim`, slippage and fill quality of a testnet run are written down as "not comparable" and are
  never used to judge a strategy. The run proves the machine, not the money.
- A question answered against us ("no") closes live at that venue. The answer is written into the capabilities with its date, and the venue goes
  on in backtest, paper and demo. It is not worked around.
- A failure restarts only the count of that venue.
- A new version of the adapter repeats the cycle, not the 14 days, unless the changelog touches orders, stops or reconciliation.

## 9. What changes in the approved design

The author accepted all of them on 2026-12-25 (section 18 of the design). Each is built with its part; until then the design holds as written.

| # | Section | Change | Why |
|---|---|---|---|
| 1 | 11.3, margin settings | "isolated margin" at **Deribit** means one dedicated sub-account per run with `segregated_sm`, and leverage is bounded by the gate | the adapter cannot send the isolated orders of the venue. Without this, Deribit perpetuals could not trade until it can |
| 2 | 2, exception for the agent key | the seven conditions of 5.1 are part of the exception; in live the key comes only from the real environment | the exception was one sentence |
| 3 | 11.3, keys | "IP allowlist" does not apply to a Hyperliquid agent, which cannot be bound; a wallet of its own takes its place | does not exist at the venue |
| 4 | 11.3, after a stop fires; 11.2 | the rule of 4.3 for a stop that fired and did not fill; the executor refuses an id that stands in the journal as sent (`id_already_sent`, 5.5) | the design did not say it. Both hold at **every** venue, Binance and OKX too |
| 5 | 11.3, before an entry on a perpetual | the check of 4.4 | same; it only refuses more |
| 6 | 11.4, `AccountReader`; 11.3, stops | also reads orders, fills, margin and the key; quirks of 4.2; a stop may follow a fill that only the reader saw, sent without a position id | faults of the adapters |
| 7 | 11.3, check 6 | at Bybit the cycle is valid only from the testnet | other order path in demo |
| 8 | 13.1, 13.4; 11.3, check 7 | the tables and keys of 4.6, nine of them with a safety bound; `products` of a perpetual venue starts empty, not with `["spot"]`; option `test execution --environment` | new venues; every number has a key |
| 9 | 11.3, keys | alert and refusal near the end of a key (4.5) | a dead key cannot sell |
| 10 | 10.1, alerts | event codes `stop_not_filled`, `key_ends_soon`, `reader_silent` | new events |

## 10. Notebooks, docs and order of work

**Notebooks.** No new number. Notebook 14 ("Life of an order") gains one part: the same entry, stop, gap and restart at the three loopback
venues, side by side, with the fields that leave the machine. It is **open**: all values are invented. Rows of Bybit, Hyperliquid and Deribit
are class local, so no real price, order, balance or address of a testnet or demo run enters a notebook, a test, a chart or the README. The
result of a cycle is shown as passed or not, with date and versions.

**Docs.** One page per venue: what it can do, how to create the key, what it refuses and why, the list of open questions with its state. The
README table of venues says `experimental` until the gate is passed.

**Order.** M5c follows M5b [author]. M5a must be complete: it writes `base.py`, the first readers and the fake venue. The code of the three venues can then be written at
the same time in separate worktrees; the releases come one after another.

| Part | Content | Gate |
|---|---|---|
| 0 | loopback server; do the adapters accept it?; does a stop leave without a known position?; `KeyReport`, `OrderEvidence`; rules 4.3, 4.4, 4.5; check `id_already_sent` | tests 9, 9a and 9b; behaviour tests green for Binance and OKX as well; no change in their known answers |
| 1 | Bybit | tests 13 to 15 and its rows of 7.3; `make check`; **0.2.1**, `experimental` |
| 2 | Hyperliquid, first the proof of the key, then the rest | the proof of the key refuses every wrong key of 7.3; tests 1 to 8, 10 to 12, 21, and its rows of 7.3; **0.2.2**, `experimental` |
| 3 | Deribit | tests 16 to 20a and its rows of 7.3; **0.2.3**, `experimental` |
| 4 | per venue, when the user has the account: cycle, 14 days, then the label goes | section 8 |

Parts 0 to 3 need no key. Part 4 can start for one venue while another is still being built. Each part is one pull request.

**What would refute this design**: a stop at Bybit that does not rest at the venue; a stop at Hyperliquid that fills worse than our reading of
its price; an adapter that sends an order twice; a second number of a Deribit stop that the engine books as a foreign order. Each one closes live
at that venue until it is solved.

## 11. Answered on 2026-12-25

1. **Hyperliquid, key**: the package may read an agent key, under the seven conditions of 5.1 and with a new wallet that holds only the
   money of that run.
2. **Deribit, margin**: one sub-account per run, with its own money, takes the place of isolated margin (change 1).
3. **Hyperliquid, testnet**: the author makes the real deposit that it asks for, with the new wallet, when part 2 is finished.
4. **Bybit**: the author asks its support in writing which kind of account they have, whether it can create API keys, and whether the closure of
   "bots" covers trading by API. No live at Bybit before the answer.

**What waits for an act of the author, and what works meanwhile.** The package makes none of these steps, and none of them stops parts 0 to 3.

| Act | Opens | Meanwhile |
|---|---|---|
| the letter to the support of Bybit, and its answer; best sent early, since Bybit is the first release | live at Bybit | code, testnet and demo |
| a new wallet and its agent key, the date in `accept_terms`, then the deposit | demo cycle and 14 days at Hyperliquid, later live | data, backtest and paper; the venue stays `experimental` |
| the sub-account at Deribit, and the date in its `accept_terms` | demo cycle and 14 days at Deribit, later live | data, backtest and paper; the venue stays `experimental` |

## 12. Sources

Read on 2026-12-25 unless noted. **NautilusTrader** at tag `v2.0.0rc11`, the newest 2.x on PyPI that day:
`github.com/nautechsystems/nautilus_trader`, files `docs/integrations/bybit.md`, `hyperliquid.md`, `deribit.md`,
`docs/developer_guide/adapters.md`, `docs/concepts/execution/policies.md` and the folders `crates/adapters/bybit`, `hyperliquid`,
`deribit`, `crates/risk`, `crates/execution`; issues 5980, 5981 and 5642.

**Bybit**, `bybit-exchange.github.io/docs/v5/`: `order/create-order`, `order/open-order`, `order/dcp`, `account/account-info`,
`account/dcp-info`, `account/transaction-log`, `market/instrument`, `user/apikey-info`, `rate-limit`, `demo`, `guide`, `enum`.

**Hyperliquid**, `hyperliquid.gitbook.io/hyperliquid-docs/`: `for-developers/api/nonces-and-api-wallets`, `exchange-endpoint`, `info-endpoint`,
`info-endpoint/perpetuals`, `rate-limits-and-user-limits`, `tick-and-lot-size`, `error-responses`;
`trading/take-profit-and-stop-loss-orders-tp-sl`, `margining`, `margin-tiers`, `liquidations`, `funding`, `fees`, `order-types`, `sub-accounts`,
`account-abstraction-modes`; public SDK `github.com/hyperliquid-dex/hyperliquid-python-sdk`.

**Deribit**, `docs.deribit.com`: `articles/access-scope`, `creating-api-key`, `rate-limits`, `order-management-best-practices`, `authentication`,
the changelog, and the OpenAPI description (`private/get_account_summary`, `get_transaction_log`, `get_order_state_by_label`,
`get_cancel_on_disconnect`, `get_margins`, `get_position`, `get_trigger_order_history`, `list_api_keys`, `public/auth`, `public/get_instrument`).
`support.deribit.com` refused to open (403). Isolated margin: `docs.cdp.coinbase.com`, guide `derivatives/isolated-positions`, and the channel
`user.isolated.liquidation` at `docs.deribit.com`.

**Research notes** of 2026-12-24, in [research](../../research/): [nautilus-live](../../research/2026-12-24-nautilus-live.md),
[brazil-terms-operations](../../research/2026-12-24-brazil-terms-operations.md) (terms and rules for Brazil),
[market-data](../../research/2026-12-24-market-data.md) (length of the history),
[connectors-execution-venues](../../research/2026-12-24-connectors-execution-venues.md).

**Not verified**: everything marked **open**; the shipped values and bounds of 4.6, which are my choice and no measurement; the maintenance rate
of `BTC_USDC-PERPETUAL`; whether Bybit's demo takes spot stops; whether an agent can really move money to a vault; the advice of Deribit on
sub-accounts at its source. No venue was called and no account was used.

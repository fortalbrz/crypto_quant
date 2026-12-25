# M7: events, pools and lending (release 0.3.1): design

Status: Approved by the author on 2026-12-25, with all its recommendations and the changes of section 11. Its code comes after M6; only M7-0, the recorder of
notices, is built right after M0c.

It continues the [approved design](2026-12-24-crypto-quant-design.md), called "the design" here; "design 11.3" is its section 11.3. Same words, types, tables
and safety rules. What needs a change of it stands in section 11, nowhere else.

Marks: **[author]** the author decided it; **[default]** my call, and so is everything without a mark. Evidence: **[note]** our research notes; **[page]** opened on
2026-12-25; **[snippet]** seen only in a search result that day; **[calc]** computed for this spec. The numbers of section 8 are [calc].

## 1. Intent, and the answers first

M7 answers two kinds of question. *Something happened to a coin: is anything left for a person who reads the news and then acts?* And *I put coins into a pool
or a loan: what am I really paid for, and how close is the accident?* It adds a test for events that share dates, the first venue notices with a known time, a
dated list of hacks, the mathematics of pools and loans, and six notebooks. It trades nothing, and every read of a chain is only a read.

**What can be said before any study**
- **Many published event results are probably weaker than they look.** If 100 coins share one notice and their returns correlate by only 0.1, a common test
  finds a false "effect" in 57 % of the cases, not in 5 % [calc]. With windows spread over a year it is still 14 %. Our own test stays near 5 %. (In our
  delisting study the 38 notices are spread over almost five years; once each notice counts as one, the correction hardly matters there.)
- **For past events nobody can prove the minute of publication.** A venue's stamp is a claim of the venue. Only our own recorder can give proof, and only from
  the day it starts. So the recorder of notices is the first part of M7.
- **The samples are small.** Binance published 38 notices of full token delistings since 2022-02 [note]. With a spread of 10 % between notices, we can tell
  "falls by more than 1 %" from nothing only when the true fall is about 7 % [calc].
- **Token unlocks have no honest free history.** The study runs only on a file of the user and is labelled "not point in time" [author]. It gives numbers and no
  verdict: a calendar of today leaves out the coins that died.
- **Impermanent loss and LVR are two different things.** If the price goes from 100 to 121 and back to 100, impermanent loss is 0 and LVR is 0.95 % of the pool
  value [calc]. LVR is the loss against somebody who holds the same coins and trades at the outside price.
- **A leveraged staking loop is thin.** At 10 times, 3.77 years of data gave about 6.8 % a year in ETH before gas and exit [note]. In 2023 that was the most the
  rules allowed, and a fall of 3.2 % of the lending oracle would have closed it [note, calc].

## 2. Goals and non-goals

**Goals**
1. A small engine for event studies: one clock, matched control coins, a test that holds when events overlap, placebo dates.
2. Venue notices of OKX and Bybit behind a protocol, recorded every `notices_every_min` (5), every version kept.
3. Four event studies, each with one main number fixed before the result: delistings, listings, faster funding, hacks. Unlocks and depegs are described, without
   a verdict.
4. Pools: amounts, value, impermanent loss, fees and LVR for version 2 and version 3, tested against known values; one study on two real pools.
5. Loans: health factor, liquidation price, probability of liquidation, loss when it happens, loops.

**Non-goals**
- Trading on notices, unattended or not. A signal enters a strategy only by the road of design section 10, after a study that supports it.
- Any transaction on a chain, any wallet, any approval. Section 12 of the design stays the only place for that.
- Looking up the address of a person, ranking wallets, copying traders, or hunting for positions near liquidation. [note: ethics rules]
- The Hyperliquid vault reader, the Pendle study and the staking discount of the note: backlog.
- News feeds, social-media search, language models, notices of other venues; an "optimal range" or "best fee" function.
- Aave version 4, Uniswap version 4, stable-swap curves, lending on other chains; the halving (four cases) and airdrop farming.

## 3. Approaches considered

**Where event times come from**

| | Approach | Gains | Costs |
|---|---|---|---|
| A | buy or fetch an event calendar (DefiLlama, CoinGecko, Messari, Tokenomist) | many rows at once | terms forbid copying or publishing, or cost money; no version of the time; dates were edited later |
| B | read every venue's website | Binance included | undocumented addresses, terms not read, and still only the venue's word |
| **C**, recommended [default] | **documented notice feeds, recorded from now on, plus facts that prices and chains carry themselves, plus one small hand-written list with sources** | each row says how its time is known; no licence problem in the core | small samples; Binance history is typed by hand |

**How to test**: the usual t, Patell or BMP tests are wrong as soon as events share days (14 to 57 % false alarms [calc]). A bootstrap of date blocks is a right
idea, but a year of 30-day windows has only 12 blocks. **Recommended**: one observation per notice, a t-test with a correction for overlap, and placebo dates as
the check of the test itself. It had the right size in our simulation, also with staggered dates and fat tails. [default]

**Reading a chain**: `web3` as in design 12.1, a hosted index, or plain JSON-RPC calls. **Recommended**: plain calls through our own `Http`. We need five read
methods and numbers of 32 bytes; no new dependency, and no library that also signs is loaded. [default]

## 4. Parts and types

```text
src/crypto_quant/
  notices.py                  notice titles -> typed events; nothing is guessed                     new
  events/ clock peers returns inference study                                                       new
  events.toml                 our hand-written, dated list, with sources                            new
  providers/okx.py            notices, with M7-0; M4b adds the rest                                 new
  providers/bybit.py          gets notices                                                          changed
  providers/evm.py            reads contract state at a past block                                  new
  evm_contracts.toml          which contracts and calls may be read; data only                      new
  defi/amm.py  defi/lending.py                                                                      new
  defi/lvr.py                 from M6b, used here, not changed
  services/ events.py pools.py lending.py     cli/ events_cmds.py defi_cmds.py                      new
```

All but `providers/`, `services/` and `cli/` are pure (design section 5).

```python
# every class here is a frozen dataclass, except the protocols
# providers/base.py, added
class NoticeSource(Source, Protocol):
    def notices(self, start, end) -> Batch: ...                      # table notices
class ChainStateSource(Source, Protocol):
    def chain_state(self, reads: Sequence[ChainRead], at: Sequence[datetime]) -> Batch: ...      # table chain_state
class ChainRead: chain: str; contract: str; call: str                # names of evm_contracts.toml, never a free address

# notices.py
def parse(notices: pd.DataFrame, assets: AssetMap) -> Parsed         # .events and .unparsed: every notice is in exactly one
# events/clock.py
def link(events: pd.DataFrame, within: timedelta) -> pd.DataFrame     # fills prior_event_id; drops repeats of one type
def funding_events(funding: pd.DataFrame) -> pd.DataFrame            # from the table funding
def depeg_events(bars: pd.DataFrame, rules: DepegRules) -> pd.DataFrame
def post_time(url: str) -> datetime                                  # the time inside the number of an X post; opens nothing
# events/peers.py
class Match: peers: Mapping[str, tuple[str, ...]]; balance: pd.DataFrame; dropped: Mapping[str, str]; ok: bool
def match(events, bars, members, rules: PeerRules) -> Match          # members: dated universe of M1, dead coins included
# events/returns.py
class Abnormal: jump: pd.Series; tradable: pd.Series; net: pd.Series; past: pd.DataFrame; windows: pd.DataFrame
def abnormal(events, match, bars, *, delay: timedelta, horizon: timedelta, costs) -> Abnormal
# events/inference.py
class EventTest:
    n: int; mean: float; median: float; low: float; high: float; t: float; p: float
    rho: float; overlap: float; r: float; smallest_visible: float
def overlap_test(values, past, windows, *, level: float) -> EventTest
def placebo(run: Callable[[pd.DataFrame], EventTest], events, *, draws, seed) -> Placebo   # .drift .percentile .false_alarms

# defi/amm.py: P is token1 per token0 in human units; L is liquidity
def amounts(l, p, a, b) -> tuple[Array, Array]          def value(l, p, a, b) -> Array
def impermanent_loss(p0, p1, a=0.0, b=inf) -> Array     def rebalancing_gap(prices, l, a=0.0, b=inf) -> Array   # LVR on a path
def fee_growth(new: int, old: int) -> int               # modulo 2**256
def fees_full_range(l_raw: int, g0: Sequence[int], g1: Sequence[int]) -> tuple[Array, Array]
def price_at_tick(tick, dec0, dec1, *, invert: bool) -> Array
# defi/lending.py
class Position: collateral: tuple[Leg, ...]; debt: tuple[Leg, ...]   # Leg: asset_id, amount, price, threshold, bonus
def health(p: Position) -> float                        def liquidation_price(p: Position, asset_id: str) -> float | None
def liquidate(p: Position) -> Liquidation                # AaveV3 rules only
def hit_probability(distance, sigma, days, *, model: Literal["normal", "filtered"], bars: pd.DataFrame | None, seed: int) -> float
def loop(ltv: float, rounds: int) -> float
```

No function has a number as its default, 0 and infinity for "full range" excepted: a service passes the value of the file (7.5) or of the registered study.

## 5. Event data
### 5.1 One clock
The design (6.1) allows six time names and no more. They are enough (`first_seen_at` and `retrieved_at` as in the design):

| Column | In `notices` | In `events` |
|---|---|---|
| `ts_raw` | the venue's stamp of first publication | when the news became public, as the source says |
| `period_end` | the same | when the thing happens: end of trading, unlock, first attack transaction; may be missing |
| `available_at` | our receive time (`seen`), or `ts_raw` plus the lag of the source (`rule`) | the same rule; an unlock from a file: the day we got the file |

- **Reference price**: the close of the last 1-minute bar that ended at or before the **first sign**: `ts_raw`, or the earlier event it is linked to, or the
  attack itself for a hack. What happens between it and our entry is the **jump**. Nobody who waits for the news gets it.
- **Entry**: the open of the first bar at or after `max(ts_raw + delay, available_at)`. The delay is `delay_minutes` (5); 60 minutes is the second look. There
  is no result for 1 minute: OKX itself says that its answer may come about 5 minutes late [page].
- **What moved the price, and what the trader knew, are two things.** On 2026-12-15 Binance announced the end of PNUT margin at 11:45 and of PNUT spot at 17:13
  [note]. The jump is measured from before 11:45. The entry of a "full delisting" comes after 17:13: at 11:45 nobody knew that the coin belongs in that sample,
  and an entry then would book the second fall as a gain. `link` joins events of one coin within `link_days` (30), over all products and venues, by
  `prior_event_id`. A second event of the **same** type in that time is a repeat and leaves the sample.
- **Everything announced stays in the sample**, also when it was postponed or cancelled later. `status` says so.

### 5.2 How we know the time
Each event carries `proof` and `width_s`, the width of the interval in which it became readable at that source.

| `proof` | Means | Width | Used for |
|---|---|---|---|
| `seen` | our recorder saw no such notice at one poll and saw it at the next | time between the polls, `notices_every_min` | notices from the start of the recorder |
| `chain` | time of the block that holds the transaction or the state | seconds | attacks, pool and loan state |
| `data` | a public rule makes the data itself the news | one bar; 15 minutes for funding | faster funding, depegs |
| `post` | the number of an X post holds its time of creation; the writer cannot choose it | seconds | first statement on a hack |
| `stated` | the venue's stamp and nothing else | unknown | history of OKX and Bybit; pages typed by hand |
| `none` | no time of publication known | - | unlocks |

- `seen` rows have `pit = "seen"`, all others `pit = "rule"`. Every result prints the share of each `proof`. More than half `stated`: the title of the result
  says "time as stated by the venue, not proven".
- **What `seen` proves.** `coverage` keeps the polls, `downloads` the hash of each answer. It proves to **us** when the notice entered the feed, not to a third
  party, and the web page may have shown it some minutes earlier. A gap in the polls widens the interval; it is never filled.
- **Measured lag.** After `lag_learn_days` (30) of recording, the `lag_quantile` (0.95) of `first_seen_at - ts_raw` per venue replaces the assumed lag of
  `assumed_lag_minutes` (5) for `rule` rows. A lag above `max_lag_minutes` (60) marks the stamp of that venue as unusable, and its history leaves the main
  result.
- **Stamp check on history.** For each `stated` event we show the minute with the largest move from one hour before to one hour after `ts_raw`. Many large moves
  before the stamp mean a late stamp or a leak. We cannot tell which, and the text says so.
- Terms that clearly let a program use a web archive or a time-stamp service were not found, so there is none. A person may add an archive link to a row.

### 5.3 Sources, one per type
| Event | Source | Time | Licence class of the rows (design 15.1) |
|---|---|---|---|
| listing, delisting at **OKX** | `GET /api/v5/support/announcements`, no key. `pTime` is "the actual time the announcement was first published" [page]. Off until your date stands in `[providers.okx]`; off for good if its terms forbid automated access [author] | `seen`; history `stated` | local: no publishing [note] |
| listing, delisting at **Bybit** | `GET /v5/announcements/index`. `publishTime` is in the table of the page but not in its example; `dateTimestamp` is the time "that author fills" [page] | `seen`; history only with `publishTime`, else out of minute results | local |
| delisting at **Binance** | typed by hand from the public notice pages into `events.toml`: coin, product, time, address, our words. Later its documented stream, which needs a key and a signature; its page names no history [page] | `stated`, to the minute; the page shows no time zone [page] | our own list, typed by the author at M7 [author] |
| **faster funding** at Binance | our `funding` table, from the archive | `data` | chart-only |
| **depeg** | 5-minute bars of the Binance archive | `data` | chart-only |
| **hack** | `events.toml`: attack transaction (`chain`), first public statement (`post` or `stated`) | as named | our own list |
| **unlock** | a file of the user through the `csv` profile `unlocks` | `none` | local |

**Traps, each with its rule**
- OKX answers by the country of the request [page]. The server's place becomes part of the sample, so `coverage.detail` stores the region and two regions are
  never joined.
- OKX and Bybit give the notice, but not the prices of coins they dropped: OKX refuses them, Bybit has no bars of closed contracts [note]. The price comes from
  the **Binance archive**, which keeps dead coins. An event with fewer than `min_history_days` (60) of Binance bars before it is dropped and counted.
- So "listing" here means: *OKX or Bybit opens its first spot market of a coin that already trades at Binance*. A first listing anywhere has no price before it
  and no abnormal return.
- **Completeness.** The archive tells which symbols ended. Every Binance spot symbol that ended since 2022-02 and has no event is listed by name. This is the
  guard against a list of only the famous cases.
- `event_type` is one of `listing`, `delisting` (all spot pairs of the coin end), `pair_removal`, `margin_end`, `perp_listing`, `perp_end`, `faster_funding`,
  `depeg`, `hack`, `unlock`. Types are never pooled. For delistings against pair removals, a vendor saw -26 % and +0.1 % within a day [note, not verified].
- `asset_id` comes from the ticker in brackets in the title. `instruments.toml` gets a hand-kept list of tickers that two coins use; those, and titles that no
  rule reads, go to `unparsed` with their text. The share is printed; above `max_unparsed` (10 %) of the titles of a venue, its study stops.

**Hacks.** An open data set of the *Journal of Cybersecurity* (CC BY 4.0) lists about 1,100 DeFi crime events from 2017 to 2022, by day of occurrence [page]. We
use it as the **list to choose from**, not as a source of times; `NOTICE` names it. The rule, fixed now: the actor is the target; at least 10 million USD; the
project has a coin with 60 days of Binance bars before that day. For each event that passes, a person looks up the attack transaction and the first public
statement. Events after 2022 are added by hand, shown apart, and are not called complete. The loss is the final figure, often not known at the first statement;
the text says so. SlowMist and DefiLlama are not copied. (The data set itself was built from three public lists, SlowMist among them.)

**Unlocks.** Columns: `asset_id`, `unlock_at`, `share_of_supply`, `kind`, `source_url`, `schedule_known_on`. Only cliffs of at least 1 % of supply. A vesting
contract on a chain can prove that its schedule was fixed before the unlock; most large allocations do not sit in one, so this stays a note in the guide. E5
enters before the unlock and so must ignore `available_at`: that is what the label "not point in time" means. It stands in the title and in the file name of
every chart. The number of dead Binance coins without a row in the file is printed beside the result.

### 5.4 Two events that the data themselves announce
**Faster funding.** Since 2025-05-02 08:00 UTC Binance moves a perpetual from 8 or 4 hours to hourly funding when a payment reaches the cap or floor. It
publishes no notice, needs about 15 minutes (a fact of the venue, no key), and does not go back by itself [page]. `funding_events` reads the change from
`interval_h`. `ts_raw` is the last stamp of the old interval; `available_at` is 15 minutes later, when `fundingInfo` shows the change to everybody. An entry at
the stamp itself would need the cap of that day, which our history does not hold. The page names three contracts with their own rule (FLM, VOXEL, ALPACA): left
out. The change is caused by an extreme rate, so its peers must have one too: contracts with the nearest rate **per day** at that stamp that had not changed
within `link_days` before. Most will be hourly already, and the text says so. Changes by notice (before May 2025, and all slower ones) are another type. That
the rate was at its cap is assumed. A second look checks it against the caps that our recorder kept; those are REST rows, so it stays local.

**Depeg.** `price(X)` is X/USDT. The numbers are the shipped values of `[depeg]`. An event starts at the end of the first hour in which every 5-minute close is
below 0.99, and ends after 24 hours in a row at or above 0.998. When at least two thirds of the dollar coins leave the band from 0.99 to 1.01 on the same side
in that hour, the event belongs to USDT, and the others get none. One coin at one venue may break alone, as USDe did at Binance on 2025-10-10 [note], so every
row says "at Binance". A depeg is chosen by its own price. A test on the same price would only find that rule again. So there is no CAR and no p-value: only
depth, hours below, and the share back at 0.998 after 1, 7 and 30 days, with the coins that never came back in the denominator.

### 5.5 Tables
| Table | Key | Other columns |
|---|---|---|
| `notices` | venue, notice_id | ts_raw, period_end, shown_at_text, title, kind_raw, tags, url, region |
| `events` | event_id | event_type, asset_id, group_id (rule in 6.3), prior_event_id, venue_ref, period_end, ts_raw, width_s, proof, status, size, size_unit, url |
| `chain_state` | venue, contract, call, block_number | period_end (block time), block_hash, value (exact integers as text) |

All three have the common columns of design 6.3 without `instrument_id`; `notices` and `events` keep every version, and the first one keeps its times. A poll
that finds nothing new stores no row, only its `coverage` and `downloads`; those are roughly 600 to 1,200 small files a day at a poll every 5 minutes, joined by
the monthly merge of design 6.3. `events` is stored by `available_at`, because its two other times may be missing; its `venue` is the venue of the notice, else
`own`. For `chain_state`, `venue` is the name of the chain. A number of 32 bytes does not fit `float64`, therefore the text. `notice_id` is the last part of the
address, or its hash.

## 6. Event methods
### 6.1 Control group
For event coin `i`, **peers** `j`, as many as the key `peers` says (5): the nearest ones in the dated universe of M1 on the day before `ts_raw`, same price
venue, quote and kind.
- Distance: the sum of squares of standardised differences in log age, log median daily volume (30 days), return (30 days) and volatility (30 days). All four
  use only data before `ts_raw`. For faster funding, the rate per day replaces the return. No market cap is needed, so it works without Coin Metrics.
- A coin with an event of its own, known at the entry, within the last `link_days` cannot be a peer. A later event does not remove it: that would use the
  future. A peer that dies in the window stays, with the spot return of design 8.2. How many peers had a later event is printed.
- Stable, wrapped and TradFi coins are never peers. A coin with fewer candidates than `peers` is dropped and counted.
- **The match can fail.** If the mean difference between events and peers in one of the four is above `max_imbalance` (0.25) standard deviations, the study is
  "inconclusive: no comparable coins", whatever the return says. The balance table is printed first.

### 6.2 Return
```text
AR(i,s)  = r(i,s) - mean of r(j,s) over the peers         simple returns per bar; no constant is fitted, a fitted one would carry the run-up on
CAR(i)   = product over s of (1 + r(i,s)) - 1 - mean over j of the same product          from entry to horizon: buy and hold, not a sum
net(i)   = side * CAR(i) - 2 (taker fee + half spread + impact) - funding of a perpetual                E3: v = side * CAR + funding received
```

The main number of a study is `CAR` **before** costs, called `v` below, and the band in its rule stands for the cost. In E3, `side` is the side that receives,
and the funding is that of the coin less the mean of its peers. `net` is printed beside it. **Its spread is an assumption** (`news_half_spread_bps`): bars hold
no quotes, and after bad news the spread is far wider than the half tick that `[backtest] half_spread_ticks` assumes for a calm market. Fees follow `[backtest]
fees`. Impact follows design 8.3 for `order_usd`.

A window ends at the last traded price when trading stops, so no haircut is ever credited to a seller (design 8.2); the holder's view shows 0, -50 and -100 %.
Results are given for one coin in the ordinary sense **and** as "what a holder saves by selling after 5 minutes", because many delisted coins have no perpetual
to sell short, and a resident of Brazil has none at Binance (design 11.4).

### 6.3 Test for events that share days
1. **One observation per notice.** The coins of one `group_id` form one equal-weight portfolio: 38 notices with 160 coins are 38 observations. Without a notice
   the group is the venue and the stamp for faster funding, and the event itself for a hack.
2. `past` holds the same difference on up to `past_days` (120) before the event, at least `min_history_days` (60); its standard deviation is `s(i)` and `u(i,d)
   = AR(i,d) / s(i)`.
3. Average correlation on common days: `rho = sum over d of [ (sum_i u)^2 - sum_i u^2 ] / sum over d of n_d (n_d - 1)`; `n_d`: events with a value on `d`.
4. Average overlap of windows: `w(i,d)` is 1 inside the window and 0 elsewhere, `|w|` the root of its sum of squares; `overlap = mean over i != j of sum_d
   w(i,d) w(j,d) / (|w(i)| |w(j)|)`. For equal windows it is the common share of the window. For windows of hours, `d` in this step counts 5-minute bars, not
   days.
5. `r = max(0, rho * overlap)`, and `r = 0` when no windows overlap. Without the floor an estimate below zero would make the test too kind, and below `-1/(N-1)`
   there is no root. Windows that overlap without a common past day: no verdict.

```text
t = sqrt(N) mean(v) / sd(v) * sqrt( (1 - r) / (1 + (N-1) r) )            compared with Student t, N - 1 degrees
interval = mean(v) +- t_c * sd(v) / sqrt(N) * sqrt( (1 + (N-1) r) / (1 - r) )
```

Same day for all: this is the correction of Kolari and Pynnonen for the BMP test [note]. No common day: it is the plain test. Student's t comes from SciPy in
the extra `stats`; without it, `DependencyError`. The idea of scaling the correlation by the common share of the window is that of Kolari, Pape and Pynnonen
[snippet], used for ranks in Pynnonen 2022 [page]. This exact form is a derivation of ours; its only evidence are two separate simulations with one common
factor.

Share of false alarms at 5 %, coin volatility 3 to 12 % a day, 120 past days, 10,000 runs [calc]:

| Events, window, dates | Correlation | BMP test | with step 5 |
|---|---|---|---|
| 100, 30 days, all on one day | 0.1 | 57.0 % | 5.4 % |
| 100, 30 days, within a quarter | 0.3 | 54.3 % | 5.4 % |
| 100, 30 days, within a year | 0.3 | 28.6 % | 5.5 % |
| 100, 30 days, within a year | 0.1 | 14.3 % | 5.5 % |
| the same, Student tails with 3 degrees | 0.1 | 14.4 % | 4.6 % |
| 38, 10 days, within a year | 0.3 | 8.3 % | 4.9 % |

This table standardises each event. The raw form used for the interval is a little cautious: 3.8 to 4.9 % in 5,000 runs. [calc] The correction costs power: an
effect of 0.3 standard deviations over a year of 100 events is found in about 60 % of the runs, where the wrong test claims 77 %.

**Beside it, never instead of it**: the median, the 10 % trimmed mean, and the result without the largest event. A calendar-time portfolio is left out: it had
the same size in the same runs and would be a second answer to one question.

### 6.4 Placebo
`placebo_draws` (1,000) times, all notices get new random dates; coins, notice groups, peers rule, delay and costs stay. Dates lie in the life of the coin,
after `min_history_days` of bars, and at least one horizon away from any of its events. For a delisted coin they all lie before the notice. Such coins drift on
ordinary days too: we picked them because of what happened later. So the mean of the draws is not 0. Three readings:

- that mean, printed as "drift of these coins on ordinary days", and the real mean less that drift as a second look;
- where the real mean lies among the 1,000: printed as a percentile;
- how often the test of 6.3 rejects at 5 % **after the mean of all draws is taken off**. Above 6.4 % the test does not fit these data, and the study is
  "inconclusive: test not valid here". Far below 5 % it is only cautious. It checks real tails and correlation, but not real clustering of dates: `overlap` of
  the real dates and of the draws are printed. With the drift left in, a drift of -0.3 % a day would fail 95 % of sound 7-day studies; with it taken off, at
  most 1 % failed (150 invented worlds each) [calc].

For E3 a random date has no extreme rate, so there the placebo treats one peer of each event as if it had changed.

### 6.5 Many questions
- **One main number per study**, written with `study.register` before the first result (design section 9). Everything else is printed as "second look", without
  p-values and with its place in the placebo.
- **The family is the five studies with a verdict**: E1 to E4 and P1. Each uses an interval of level `1 - 0.05/5` = 99 %. The number stays 5 when a study is
  never run, or when it fails its checks. Holm's p-values are printed beside it, and decide nothing.
- **Trials**, declared at the start: E1 to E4 10 each (2 delays, 5 horizons); P1 4 (2 pools, 2 step sizes). Without a verdict, but listed: E5 13 (3 more
  benchmarks: none, ETH, two factors), P2 12 (2 models, 2 horizons, 3 falls). Looks of the pilots are added by name. One more look raises the number.
- **Holdout**: events from the day of approval, 2026-12-25, on. They are looked at once, a year later or after 20 new notices, whichever is later.
- What we could see, with an assumed spread of 10 % between notices and 80 % power [calc]:

| Notices | Half width of the 99 % interval | Smallest effect visible against 0 | True fall needed to support "below -1 %" |
|---|---|---|---|
| 20 | 6.4 % | 8.4 % | 9.4 % |
| 38 | 4.4 % | 5.8 % | 6.8 % |
| 60 | 3.4 % | 4.5 % | 5.5 % |
| 200 | 1.8 % | 2.4 % | 3.4 % |

## 7. Pools and loans
### 7.1 Pool mathematics
`P`: token1 per token0; `L`: liquidity; range `[a, b]`; `s = sqrt(min(max(P, a), b))`. Version 2 is the range from 0 to infinity.

```text
x = L (1/s - 1/sqrt b)     y = L (s - sqrt a)     V = x P + y
IL  = V(P1) / (x0 P1 + y0) - 1                    full range: 2 sqrt k / (1 + k) - 1,  k = P1 / P0
LVR = sum over steps of x(P_n) (P_n+1 - P_n)  -  (V_end - V_start)                    never negative in any step
LVR rate, small steps = L sigma^2 sqrt(P) / 4 inside the range, 0 outside             full range: sigma^2 / 8 of V
fees per token = L (g_end - g_start mod 2^256) / 2^128                                full range only
result against holding = V_end + fees - gas - (x0 P1 + y0)          result against rebalancing = fees - LVR - gas
```

- **Both results are reported and never added.** The first contains a bet on the price. The second is the pay for quoting.
- **All fees stand against all of LVR.** Fees against what arbitrageurs keep (`ARB` of M6) would count twice.
- `LVR` uses the price of a **large exchange** in 5-minute steps, not the pool price: Binance ETHUSDT divided by USDCUSDT. The same with 1-hour steps is
  printed; a gap above 10 % between the two means that noise in the price counts as volatility.
- **Traps**: in the pool USDC/WETH token0 is USDC, so the raw price is WETH per USDC and the decimals are 6 and 18; `g` wraps at 2^256; `g` is already net of
  the protocol's own share, so nothing is taken off again [page, source of the pool]; fees of version 3 do not compound. For this pool the study swaps the two
  tokens, so that `P` is USD per ETH and all values are in USD; `L` is the same.
- The code follows the whitepaper and our derivation. The Uniswap contracts are under a restricted licence that turned into GPL: read, never copied.

### 7.2 Real pools
- Two pools on Ethereum: USDC/WETH with a fee of 5 bp and of 30 bp, version 3. Daily, from 2024-01-01 to 2026-11-30.
- **A full-range position of one unit, on paper.** For a full range the global counter `g` gives the fees exactly. A narrow range would need every swap of the
  pool or an estimate. The ratio of fees to LVR per unit of liquidity is the same inside any range [note], so nothing is lost for the question. The width
  changes the size of both, and the time outside.
- **The sample has a break.** Uniswap's governance turned on a protocol fee for version 2 and for the largest version 3 pools of Ethereum in late December 2025
  [page: vote executed 2025-12-29]. From then on a part of each fee no longer reaches the LP. The forum text gives 1/4 (5 bp pool) and 1/6 (30 bp pool), its
  code other values, and no page I read names our two pools. So we trust neither: `slot0` holds `feeProtocol`, and P1 prints day, share and result before and
  after.
- Per day three calls: `slot0`, `feeGrowthGlobal0X128`, `feeGrowthGlobal1X128`, at the last block at or before 00:00 UTC. With the search for the block about
  9,600 requests, 80 minutes at 2 a second [calc]. The loader stops at a refusal and goes on the next day.
- P1 is the sum of the fees over the sum of LVR; months are drawn in pairs of both. The position is small against the pool; a large one would thin out its own
  fees. Gas of one entry and exit is shown for 1,000, 10,000 and 100,000 USD.

### 7.3 A loan
Rules of **Aave version 3** only, from its source, commit `86f4239` of 2026-12-17 [page]. Version 4 runs on Ethereum since March 2026 [snippet] and seems to
liquidate by other rules [page, not read further]. The result names the version, and a position of version 4 is refused.

```text
HF = sum (amount_i * price_i * threshold_i) / debt                      liquidation possible when HF < 1
price of asset k at which HF = 1:  (debt - sum over i != k of ...) / (amount_k * threshold_k)
repaid: all, if HF <= 0.95 or the collateral or the debt of the pair is below 2,000 USD; else at most half of the total debt;
        never more than collateral / (1 + bonus); what then stays unpaid is bad debt
coins taken = repaid * (1 + bonus) / price                              loss of the owner = repaid * bonus
loop: m = (1 - l^(n+1)) / (1 - l);   yield on own money = m * stake - (m - 1) * borrow;   HF = threshold * m / (m - 1)
P(hit) = N((B-uT)/s) + exp(2uB/v^2) N((B+uT)/s),   B = ln(1-d), T = H/365, drift u = -v^2/2, s = v sqrt T
```

- **Probability of liquidation** within `H` days, for a fall by `d` of a collateral with volatility `v` a year, by two models. *Normal*: the last formula above.
  *Filtered*: `paths` (10,000) of `H` days, drawn as blocks of `block_days` (5) real days; each day gives close and **low** against the close before, in logs,
  divided by its own volatility forecast (`ewma_variance` of M3a with `[volatility] ewma_decay`, made the day before) and multiplied by today's. A path is hit
  when a low reaches the limit: liquidation does not wait for the close. The larger number is printed first. Neither holds a frozen oracle or a jammed chain,
  and the output says so.
- **Interest moves it too.** With HF 1.02 and a debt that grows 4 points a year faster than the collateral, HF is 1 after 181 days at a flat price [calc].
- **The oracle decides, not the market.** For wstETH the oracle may follow the redemption rate. The user names the price that the market uses; the tool warns
  that a market price can differ.
- **Stress**: the nine windows of design 8.4, and for a staking loop an exit at 0.936 ETH per stETH, the quote of 2022-06-18 [note].
- The user **types** the position and its parameters, with the date on which they were read. No address is asked for or looked up.

### 7.4 Reading a chain
- `[providers.evm]` needs the user's own endpoint, in an environment variable, because the address often contains a key. Off as shipped, with `accept_terms`,
  which only the user fills [author]. There is no default address. The author chose dRPC, with an account that they open at M7, all caps 0 [author]. dRPC answered for
  old blocks without a key in the research [note], but its terms of 2025-01-14 ask for an **account** (1.3), limit use to personal use (1.3), and forbid automated collection from, and publishing of, its *website* (1.8, 6)
  [page]; whether that covers answers of the endpoint is not said. So rows are **local**, and `redistribute` is `False`.
- `evm_contracts.toml` holds chain, address, call, its selector and what it returns. The provider can read nothing else. It holds contracts of protocols only.
  First entries: the two pools, `wstETH.stEthPerToken`, and the WETH debt index of Aave.
- Five RPC methods exist in the code: `eth_chainId`, `eth_blockNumber`, `eth_getBlockByNumber`, `eth_call`, `eth_getTransactionReceipt`. A static test fails on
  any other method name in `providers/evm`, above all on one that sends or signs.
- Every run checks the chain id first, reads finalized blocks only and stores the block hash. With a second endpoint, one day in every `compare_every_days` (50)
  is read twice; a difference stops the load. `available_at` is the block time plus `final_lag_minutes` (15).
- **An endpoint can cost money.** A plan with a fixed price is bought by you outside the package and has no cap here (design 7.2). For a plan that charges per
  request the three caps of design 7.2 hold: you type its highest price, one `data fetch` counts as one request, and its whole price is checked and booked
  before the first call. Such a request is sent once. Until the price is typed, nothing is read.

### 7.5 Configuration and commands
```toml
[recorder]                              # `items` also accepts "notices"
notices_every_min = 5                   # minutes between two polls, about 4 requests each; a divisor of 60; a longer one widens every interval

[providers.evm]
enabled = false
accept_terms = ""                       # your date: the terms of the endpoint that YOU chose
rpc_url_env = "EVM_ARCHIVE_RPC_URL"     # the NAME of the variable
second_rpc_url_env = ""                 # the same for a second endpoint; "" = none
endpoint_per_second = 2                 # requests per second that your plan allows; [http] requests_per_second still holds; 0.1 to 20
usd_per_million_requests = "unset"      # USD, highest price of your plan; 0 = no charge per request; "unset": nothing is read
max_cost_usd = 0                        # USD for one `data fetch`; 0 = spend nothing
max_month_usd = 0                       # USD in a calendar month (UTC); 0 = spend nothing
compare_every_days = 50                 # one day in so many is read from both endpoints; 1 to 365
final_lag_minutes = 15                  # minutes after a block until its state counts as known; at least 15, up to 1440

[events]
file = ""                               # your own events, joined to the shipped list; same columns
delay_minutes = 5                       # minutes from the news to the entry; 5 to 1440
link_days = 30                          # days in which events of one coin belong together; 1 to 365
peers = 5                               # control coins for each event; 3 to 50
max_imbalance = 0.25                    # standard deviations, 6.1; above 0, up to 1
min_history_days = 60                   # days of bars before an event; at least 60, not above past_days
past_days = 120                         # days that give deviation and correlation, 6.3; 60 to 1000
min_notices = 20                        # below it: no verdict; at least 20
max_unparsed = 0.10                     # share of titles that no rule reads, then the study stops; 0 to 0.5
placebo_draws = 1000                    # 100 to 100000
assumed_lag_minutes = 5                 # minutes from the stamp to the feed, until lag_learn_days of our own records exist; 0 to 1440
lag_learn_days = 30                     # days of our own records that replace the assumed lag; 7 to 365
lag_quantile = 0.95                     # the quantile of these lags that counts; 0.5 to 0.999
max_lag_minutes = 60                    # above it the stamps of that venue are not used; 1 to 1440
order_usd = 1000                        # USD, for the impact; above 0
news_half_spread_bps = 20               # basis points paid on each side after news, assumed, not measured; 0 to 1000

[depeg]
enter = 0.99                            # price below which every close of an hour starts an event; 0.5 to 0.999; 2 - enter is the upper band
leave = 0.998                           # price at which it is over; above enter, up to 1
leave_hours = 24                        # hours in a row at or above it; 1 to 720
common_share = 0.667                    # share of the dollar coins that move together, then the event is one of USDT; above 0.5, up to 1

[lending]
horizon_days = [7, 30, 90]              # days, rising; 1 to 365
paths = 10000                           # drawn paths; 1000 to 1000000
block_days = 5                          # days in a block of real days; 1 to 60
```

Every number a user may change has a key (design 13.1); shipped values and bounds are mine [default]. **What is registered with a study is no key**: its sample,
delays, horizons, bands and level (6.5, section 9). A registered study keeps the values that it was registered with, for E1 to E4 the shipped ones; a changed
one is a new trial. The file serves `events list` and a study of your own, which also needs `--horizon`. `usd_per_million_requests` follows the rule of other
unset keys: in live, write 0 or leave the table out.

M7-0 is built before M4b, so it brings the file `providers/okx.py` and the table `[providers.okx]`, with notices only; M4b adds the rest. File and table of
`bybit` come with M1 or with M7-0, whichever is merged first. With `notices` in `items`, the timer runs every `notices_every_min`; the slower items stay on
their slots, from `start_minute` on. `config_version` rises by one from what the part merged before left, and `doctor` gets the step.

| Command | Does |
|---|---|
| `data fetch --table notices` or `chain_state`, with `--source`, `--start` | history as far as the source goes; stops, resumes, prints the gaps |
| `events list` with `--type`, `--asset`, `--start`, `--unparsed` | events with proof, width and source |
| `events study <type>` with `--delay`, `--horizon`, `--placebo` | balance, jump, tradable part, interval, placebo, verdict. A changed option counts as a trial and removes the verdict |
| `defi pool` with `--p0`, `--p1`, `--range`, `--vol-day`, `--fees` | value, impermanent loss, LVR, what the fees must be |
| `defi loan` with `--collateral ETH=10`, `--debt USDC=12000`, `--threshold ETH=0.83`, `--bonus ETH=0.05`, `--read-on DATE` | health, liquidation price, probability, loss |

Exit codes as in design 13.4: "inconclusive" is a result and gives 0; events lost to missing data give 4. The HTTP API gets `/v1/defi/pool` and `/v1/defi/loan`,
formulas only.

### 7.6 Errors and safety
| Situation | Behaviour |
|---|---|
| poll fails or OKX answers with another region | gap in `coverage`; events of that time get a wider interval |
| too few notices; match, placebo or parse check fails | numbers and chart; "inconclusive", with the reason in the title |
| price of the plan `"unset"`, or a load above a cap | refused before the first call |
| endpoint on another chain, block not final, block hash that changed | batch refused, nothing stored; the address never appears in a log, an error or a result (`_redact.clean`) |

- No result says "buy", "sell" or "safe". `defi loan` ends with the sentence that a model cannot see an oracle error, and that the numbers are the user's.
- Nothing here can reach a broker: a static test forbids `brokers` and `engine_nt` as imports of `events`, `defi` and `providers/evm`.
- Notices are text of strangers. They are parsed by fixed rules, shown as plain text and never given to a model or a shell.
- **Built without keys** [author]: OKX notices, Bybit notices and `evm` are tested on invented payloads and are called `experimental` until their live test has
  passed once.

## 8. Tests with known answers

| Test | Expected |
|---|---|
| BMP false alarms by formula `2 T(-t_c/k)`, `k = sqrt((1+(N-1)r)/(1-r))`: (N, r) = (30, 0.1), (100, 0.1), (100, 0.3) | 33.4 %, 57.0 %, 76.5 % |
| three events, windows of 10 days that start on days 0, 5 and 20, `rho = 0.2`, standardised values 1.2, 0.8, 1.6 | overlap 0.16667, r 0.03333, BMP 5.1962, corrected 4.9466 |
| simulation of 6.3, 2,000 runs with a fixed seed, one day and one year | corrected test within 1.5 points of the table, BMP within 3.5 |
| `rho = -0.1` with 38 events on one day; no windows that overlap | `r = 0`, the plain test in both |
| an effect of 5 % planted after the entry; the same planted between notice and entry | in `tradable`, without bias; in `jump`, and `tradable` is 0 |
| price 1.00 before the notice, 0.80 at the entry, 0.72 at the end; peers flat, then +2 % | jump -20 %, tradable -12 % before costs |
| end of margin at 11:45, full delisting at 17:13, a second full delisting elsewhere 3 days later | sample of E1: one event; reference before 11:45, first bar from 17:18 |
| 7 p-values 0.004, 0.01, 0.03, 0.2, 0.5, 0.6, 0.9, Holm | 0.028, 0.06, 0.15, 0.8, 1, 1, 1 |
| all prices after `ts_raw` changed; a later event added | peers, `s(i)` and all earlier events unchanged |
| a candidate with an event the week before; a peer with one after the entry; one that dies; peers with a prior return 1 sd higher | not chosen; stays and is counted; stays, with -50 %; "no comparable coins" |
| parser: ten invented titles per venue, one with two tickers, one with none | each in `events` or in `unparsed`, sum equal to the input |
| poll at 10:00 without, at 10:05 with a notice stamped 10:01; the poll of 10:05 missing, seen at 10:10 | `seen`, width 300 s; width 600 s |
| address with the post number 1634391442191286272 | 2023-03-11 03:11:00 UTC, no request |
| funding intervals 8, 8, 1, 1; 8, 4; 1, 8 | one event, `ts_raw` the last 8-hour stamp, entry 15 minutes later; none; none |
| X/USDT at 0.985 for 55 minutes; for 65 minutes that hold a full hour; four of five coins at 1.02 | no event; one, known at the end of that hour; an event of USDT only |
| each key of 7.5: another value, then one step beyond its bound | the result moves with it; `ConfigError` with file, line and key |
| price of the plan 10 USD per million, a load of 9,600 requests, `max_cost_usd` 0.10; 0.09; the same after a restart; two loads at once with room for one | 0.096 USD booked before the first call; refused, no call; the sum is still there; one runs |
| `n_jobs` 1 and 4, chunks of any size; CuPy | equal; within 1e-10 of the CPU |
| **Pools.** Full range, price times 4 or divided by 4; times 2 | IL -20 % exactly; -5.7191 % |
| range 1,600 to 2,500, entry at 2,000: IL at 1,200; 1,600; 2,500; 3,000. Liquidity per value against full range | -20.5737 %; -5.8652 %; -5.8652 %; -15.2786 %. 9.472136 |
| full range `L = 1`, path 100, 121; path 100, 121, 100 | LVR 0.100000, IL -0.4525 %; LVR 0.190909 on a value of 20, IL 0 |
| volatility 5 % a day, full range, 5-minute steps | LVR 3.125 bp a day by formula; 2,000 simulated months 3.125 ± 0.05 |
| tick 200,311, decimals 6 and 18, inverted; counter from `2^256 - 3 * 2^128` to `2 * 2^128` | 2,000.04 USD per ETH; growth `5 * 2^128` |
| 10,000 USD full range at 2,000 in USDC/WETH | raw `L` 1.118034e14; `g0` + `1e-6 * 2^128` pays 111.80 USDC |
| **Loans.** 10 ETH at 2,000, debt 12,000, threshold 0.83; 5 ETH and 10,000 USDC (0.78), the same debt | HF 1.38333; liquidation at 1,445.78, a fall of 27.71 %; HF 1.34167, ETH at 1,012.05 |
| the first loan, bonus 5 %, at 1,440; at 1,350 | HF 0.996, 6,000 repaid, 4.375 ETH taken, HF 1.1205, owner loses 300; HF 0.93375, 12,000 repaid, 9.3333 ETH taken, owner keeps 900 of 1,500 |
| 10,000 USD of collateral against 11,000 of debt, 0.83, bonus 5 % | HF 0.7545; 9,523.81 repaid, all collateral taken, 1,476.19 unpaid |
| placebo on an invented world with a drift of -0.3 % a day and no effect, 7 days | drift printed; false alarms at most 6.4 % after it is taken off, about 12 % before |
| fall of 27.71 %, volatility 70 % a year, normal model: 7, 30, 90 days; filtered model on 3,000 invented normal days with bridge lows, 30 days | 0.10 %, 12.4 %, 40.9 %; filtered 14.5 % ± 2 as the mean of 30 worlds: the noise of its own volatility forecast adds about 2 points |
| loop, `l = 0.9`: 5 rounds; the limit; 10 times, threshold 0.93; 0.95; stake 3.161 %, borrow 2.755 % | 4.68559; 10; HF 1.0333, fall 3.23 %; HF 1.0556, fall 5.26 %; 6.815 % a year |
| a call that is not in `evm_contracts.toml`; a sixth RPC method in `providers/evm` | refused; the build fails |

The contract suites of `crypto_quant.testing` get checks for `NoticeSource` and `ChainStateSource`. The synthetic world gets notices, a planted reaction, a
control group with and without balance, a pool whose fees are 0.8 of LVR, and a coin that breaks its peg and never returns.

## 9. Studies and notebooks

Rules fixed now, before any result, on returns before costs. Each study is registered with the settings it used, as `m7-e1` to `m7-p2`. "Refuted" and
"supported" as in the design; neither: inconclusive.

| # | Question | Sample and main number | Supported if the 99 % interval | Refuted if it |
|---|---|---|---|---|
| E1 | After the notice of a **full delisting**, does the coin go on falling? | Binance notices from 2022-02 to 2026-12-25, the day of approval, our own list; 5 minutes to 24 hours, against peers. OKX and Bybit: second look, local | lies below -1 % | lies above -1 % |
| E2 | Does a **listing at OKX or Bybit** move a coin that Binance already has? | all spot listings that the OKX feed gives from 2022-01-01 to 2026-12-25, the day of approval, Bybit's with `publishTime`; 5 minutes to 7 days | lies outside ±1 % | lies inside ±1 % |
| E3 | After **funding turned hourly**, does the side that receives it earn? | 2025-05-02 to 2026-11-30; price and funding over 24 hours from 15 minutes after the stamp, against contracts with a like rate | lies above +0.5 % | lies below +0.5 % |
| E4 | After a **hack is public**, does the coin go on falling? | rule of 5.3, 2020 to 2022, later ones apart; 5 minutes to 7 days | lies below -1 % | lies above -1 % |
| E5 | Do **unlocks** hurt more than being a young coin does? | user file; 7 days before to 7 after | no verdict: not point in time | no verdict |
| P1 | Were **LPs paid** less than the variance they sold? | two pools, 2024-01 to 2026-11; fees / LVR, bootstrap of months | lies below 1 in both pools | lies above 1 in both |
| P2 | Does the **liquidation probability** mean what it says? | BTC, ETH, SOL, 2021-01-01 to 2026-11-30; 7 and 30 days; falls of 10, 15 and 25 %; share that happened beside the mean forecast | no verdict: a table | no verdict |

- **Why P2 has no verdict.** In an invented market of six years with changing volatility, the 99 % interval for "25 % in 30 days" was ±8 points around a share
  of 12 % [calc]. No honest band can be decided with that. The table shows the interval, and the user sees how little it settles.
- The bands of ±1 % and 0.5 % are my estimate of a round trip with taker fees and spread on small coins and on perpetuals. Nothing in our data measures it.
- **What will likely come out.** With 38 to 60 notices, E1 and E4 can support a large effect only, and can refute only if the coins **rise** by several percent.
  A small effect, or none, will end as inconclusive. P1 has 35 months and a break inside, and may well end the same way. We publish that at full size.
- Older samples (2021 to 2023) went against passive LPs [note]. Second looks: 1, 6 and 24 hours, 7 and 30 days, a delay of 60 minutes. E3 needs perpetuals,
  which a resident of Brazil does not get at Binance (design 11.4).

| Nb | Question | Committed | Local part |
|---|---|---|---|
| 22 | How many "significant" events does clustering make? | invented data, interactive: the table of 6.3, by hand and by chart | the placebo of 6.4 on real coins |
| 23 | What is left after a delisting notice? | invented notices with a planted effect; E1 on our own list, once the author has typed it, static | OKX and Bybit notices; E2 |
| 24 | What happens when funding hits its limit, and when a dollar coin breaks? | Binance archive, static: E3 and the table of depegs | the check of the caps |
| 25 | Is anything left once a hack is public? | our own list and Binance archive, static: E4, with every source | none |
| 26 | Are LPs paid for the variance they sell? | invented pool, interactive: IL, LVR and fees on one path | P1 on real pools |
| 27 | How close is a loan to liquidation? | Binance archive, static: P2, and one worked loan | the staking loop on real indices (a replication) |

Each chart of an event shows the jump and the tradable part in two colours, the placebo band and the number of notices. Title, class and stamp as in design 15.1
and 15.2. E5 has no notebook until somebody brings a file whose terms allow a chart.

**Findings that ship as text, not as a signal**: "90 % of unlocks are negative" comes from 40 coins, overlapping windows and no control; a vendor's own matched
test finds -2.6 % (p = 0.42) for established coins [note]. A drift before a listing notice cannot be traded on public news. Pool "APY" is not the return of an
LP. The halving has four cases.

## 10. Order of work

| Part | Content | Needs | Gate |
|---|---|---|---|
| **M7-0** Recorder, right after M0c and beside M1 [author] | tables `notices` and `events`, `NoticeSource`, OKX and Bybit, item `notices`, parser | M0c | contract suite; 7 days on the server without an unexplained gap; first lags, files and bytes per day printed |
| **M7a** Engine | clock, peers, returns, test, placebo; nb 22 | M2 | the table of 6.3; placebo of the synthetic world at most 6.4 %; planted effect found, planted imbalance refused |
| **M7b** Event data and studies | funding events, depegs, `events.toml` with its sources and the check against the archive; E1 to E4; `unlocks` profile and E5; nb 23 to 25 | M7-0, M7a | every ended Binance symbol explained or listed; studies registered before results; all sources of `events.toml` opened by a second reader |
| **M7c** Pools | `amm`, `evm`, `defi pool`; P1; nb 26 | M7a, M6b (`defi/lvr`) | known answers; no other RPC method in the package; one real day read from two endpoints, or the label `experimental` |
| **M7d** Loans | `lending`, `defi loan`; P2; nb 27 | M3a (`ewma_variance`) | known answers; the constants compared with the source of the **deployed** contract |

M7-0 starts long before the rest, because **a notice that nobody recorded has no proven time, ever**. M0c (options in USDC), M7-0 and M8-0 (liquidations) all
change `[recorder]` and `schedule`, so they are built one after the other, in this order. M7a to M7d follow M6 [author] and do not touch orders. M7c can go before
M7b. No part waits for a key. The release is 0.3.1; it needs M7a and at least two of the other three. [default]

## 11. What changes in the approved design

| Section | Change |
|---|---|
| 5.1 | the files of section 4; `events` and `defi/{amm, lending}` |
| 5.2 | one row: "contract to read" = one table in `evm_contracts.toml`, data only |
| 6.1 | no new time name. `ts_raw` also means "the stamp of publication as the source gives it"; an event's `period_end` may lie before or after `available_at` |
| 6.2, 6.3 | `instruments.toml` gets the list of tickers that two coins use; tables `notices`, `events`, `chain_state`, without `instrument_id`; `events` is stored by `available_at` |
| 7.1 | protocols `NoticeSource`, `ChainStateSource`. JSON-RPC uses `Http.post_json`, which the plan of M1 brings |
| 7.2 | rows for notices (OKX, Bybit), chain state (own endpoint, terms, the two caps), unlocks (`csv`); M7-0 brings the provider OKX for the notices, M4b adds the rest |
| 7.3 | recorder item `notices`, every `notices_every_min` (5); `schedule` then prints a timer of that length, where it prints an hourly one today. Slower items stay on their slots |
| 9 | a study states the level of its interval (99 % here; the plan of M2 assumes 95 %); two more reasons for "inconclusive": no comparable coins, test not valid here |
| 12.1 | none. Ethereum is **not** added to `chains.toml`: that file lists chains on which a swap is possible |
| 13.1, 13.4, 13.5 | the tables and keys of 7.5: `[recorder] notices_every_min`, `[providers.evm]`, `[events]`, `[depeg]`, `[lending]`; SciPy comes from the extra `stats`, as in M6; commands `events list`, `events study`, `defi pool`, `defi loan`; two API routes |
| 15.1 | a new source name `own:events` for our hand-written list: class open, because it holds facts, addresses and our own words; it is registered as provider `own` without network. A test refuses copied text over 100 characters. `NOTICE` names the hacks data set |
| 15.3, 17 | notebooks 22 to 27 (M6 has 18 to 21, M8 has 28 to 34); M7 in five parts; release 0.3.1 |

The author accepted these changes with this document on 2026-12-25 (design section 18). None loosens a guard.

## 12. Answered on 2026-12-25

1. **Notices of OKX and Bybit**: recorded as early as possible, in M7-0, right after M0c. Rows and results stay local, because both venues forbid passing their
   data on.
2. **Binance delistings**: about 38 notices, and earlier ones on the same coins, typed by hand by the author at M7, after reading the terms of the site. The
   result is published as a static chart. The undocumented address of the website is not used.
3. **Endpoint for the chain**: dRPC, with an account of the author. All caps stay 0. The real part of notebook 26 stays local.
4. **Hacks**: our list stands in the public repository: project names, amounts, transactions and links, in our own words; projects only, no persons.
5. **Unlock data**: nothing is bought. The profile `unlocks` is there if a file comes.

**What waits for an act of the author, and what works meanwhile**

| Act | Opens | Meanwhile |
|---|---|---|
| read the terms of Bybit and OKX (nobody has read a clause about notices yet); update the recorder on the server, with its timer of 5 minutes; add `notices` to `items` | notices of Bybit | nothing is recorded, and no notice of that time will ever have a proven minute |
| type the date in `[providers.okx]`, the same one that paper at OKX (M4b) needs | notices of OKX, unless its terms forbid automated access | Bybit is recorded alone |
| type the Binance notices into `events.toml` | study E1 | E1 does not run; the other studies do not need it |
| open the account at dRPC, accept its terms, type `accept_terms` and the price of the plan (I did not check whether a free plan exists) | study P1 on the two real pools | P1 runs on the invented pool |
| a file of unlocks | study E5 | E5 does not run |

## 13. Not verified

- That Bybit returns `publishTime`; that both feeds answer without a key as in the research, and cover all notices or years; Bybit's page size and request
  limit; how long both take from page to feed (5 minutes at Bybit are assumed). Bybit's own hourly rule is not studied.
- The terms of the Binance website and of notices at OKX and Bybit were not read. dRPC's were searched by keyword, not read whole.
- The time zone of a Binance notice page: check it against one notice whose UTC time is known.
- The shipped values of 7.5, but for the few that the text gives a source; the spread after bad news, the spread of 10 % between notices, the number of hacks
  that pass the rule; the 1,100 events (that file has shifted rows). Whether, from when and how much our two pools pay to the protocol: the chain will tell. How
  an endpoint takes 9,600 requests. Pool addresses and selectors: checked when the file is written.
- The layout of an X post number: the documentation confirms that it holds the time [page]; the start value (1288834974657 ms) and the shift of 22 bits are from
  general knowledge and get a check against one known post.
- That the deployed Aave pools run the constants of the commit we read; the rules of version 4. Thresholds and bonus in our examples are invented.

## 14. Sources

Research notes of 2026-12-24, in [research](../../research/): synthesis, ext-defi-token-events, market-making-microstructure (2.8), market-data (2.8), paid-data
(2.7), ext-breadth-and-studies (2.7), crosssection-statarb-ml-onchain-signals, backtest-execution-methodology.

Read on 2026-12-25:
- OKX, notices: <https://www.okx.com/docs-v5/en/#announcement-get-announcements>. Bybit: <https://bybit-exchange.github.io/docs/v5/announcement>.
- Binance, stream of notices: <https://developers.binance.com/en/docs/products/announcements/announcement> and its page `general-info`.
- Binance, hourly funding after a cap: <https://www.binance.com/en/support/announcement/3243c81a35bd4f0c86a37315c3dc96cc>.
- Pynnonen 2022, "Non-Parametric Statistic for Testing Cumulative Abnormal Stock Returns", section 4, text without its formula signs:
  <https://doi.org/10.3390/jrfm15040149>. Kolari and Pynnonen 2010 and Kolari, Pape and Pynnonen 2018 only as cited there and in the note.
- "Mapping the DeFi Crime Landscape", data, version 2, CC BY 4.0: <https://zenodo.org/records/14706760>.
- Aave version 3, `LiquidationLogic.sol`, commit `86f4239f`: <https://github.com/aave-dao/aave-v3-origin>. Liquidation page:
  <https://aave.com/docs/aave-v3/concepts/liquidations>. Launch of version 4: search result, The Block, 2026-03-30.
- Uniswap version 3, `UniswapV3Pool.sol` and its licence, lines on fee growth: <https://github.com/Uniswap/v3-core>.
- Uniswap, protocol fee: <https://gov.uniswap.org/t/unification-proposal/25881/1>.
- dRPC, terms of 2025-01-14, searched by keyword, not read whole: <https://drpc.org/terms-of-use>. X, its ids: <https://docs.x.com/fundamentals/x-ids>.

# Every operational value has a key: what the builders do

Order of the author, 2026-12-25. The rule stands in design 13.1, with the extract of the file. "M0c", "M2a" and so on are the plans; M7-0 and M8-0 are the early parts of the specs of M7 and M8. The answers of the third round, of the same day, are worked in.

## (a) New keys

`number` is the kind `float` (a whole number passes). `Key` of M0 has the kinds `str`, `int`, `float`, `bool`, `date` and `list[str]` and only inclusive bounds. So M2 adds the kinds `list[int]` and `list[float]`, whose bounds hold for each element (`schema.py`: `Key.kind`, `_TYPES`, `_WORDS`, `_has_kind`, `_is_allowed`; `reference.py`: `_KINDS`; `registry.py`: `_KINDS`). "Above", "rising", "different" and every relation of two keys are functions in `Schema.rules`, which skip `"unset"`; "a divisor of 24" is `choices`. A bound in bold is a safety bound: the key is `protected`, and nobody makes it looser. "a, **b**": from a, never beyond b. "At most" alone means above 0 too. Defaults are those of the shipped profile.

| Key | Type | Unit | Default | Bound | Section | Milestone |
|---|---|---|---|---|---|---|
| `http.requests_per_second` | number | requests/s, to one provider | `5` | 0.1 to 20 | 7.1 | M0c |
| `http.connect_timeout_s` | number | s | `5` | 1 to 60 | 7.1 | M0c |
| `http.read_timeout_s` | number | s | `60` | 1 to 300 | 7.1 | M0c |
| `http.request_max_s` | number | s, one try | `300` | above read_timeout_s, to 3600 | 7.1 | M0c |
| `http.max_body_mb` | int | MiB | `256` | 1 to 2048 | 7.1 | M0c |
| `http.retries` | int | tries | `3` | 0 to 10 | 7.1 | M0c |
| `http.backoff_s` | number | s, doubles up to max_wait_s | `1` | 0.1 to 60 | 7.1 | M0c |
| `http.rate_limit_wait_s` | number | s | `10` | 1 to 600, not above max_wait_s | 7.1 | M0c |
| `http.rate_limit_tries` | int | calls | `5` | 1 to 10 | 7.1 | M0c |
| `http.max_wait_s` | number | s | `120` | 1 to 3600 | 7.1 | M0c |
| `http.max_hold_s` | number | s | `86400` | not below max_wait_s, to 604800 | 7.1 | M0c |
| `http.clock_warn_s` | number | s | `60` | 1 to 3600 | 7.1 | M0c |
| `recorder.option_settlements` | list[str] | how the options settle | `["coin", "usdc"]` | coin, usdc; one or both | 7.3 | M0c |
| `recorder.option_chain_every_h` | int | h | `1` | a divisor of 24 | 7.3 | M0c |
| `recorder.option_trades_every_h` | int | h | `12` | a divisor of 24, at most 12 | 7.3 | M0c |
| `recorder.instruments_every_h` | int | h | `24` | a divisor of 24 | 7.3 | M0c |
| `recorder.status_every_h` | int | h | `1` | a divisor of 24 | 7.3 | M0c |
| `recorder.margin_tiers_every_h` | int | h | `24` | a divisor of 24 | 7.3 | M5a |
| `recorder.read_back_days` | int | days | `7` | at least 1 | 7.3 | M0c |
| `recorder.first_read_h` | int | h | `24` | 1 to 24 | 7.3 | M0c |
| `recorder.estimate_days` | int | days | `7` | at least 1 | 7.3 | M0c |
| `recorder.max_failed_days` | int | days in a row without an answer after which `data fetch` stops | `3` | at least 1 | 7.3 | M0c |
| `recorder.start_minute` | int | minute | `2` | 0 to 59 | 7.3 | M0c |
| `quality.funding_offset_s` | number | s | `60` | 0 to 3600 | 6.3 | M1 |
| `quality.reference_venues` | int | venues | `2` | at least 2 | 6.4 | M1 |
| `providers.bybit.forbidden_wait_minutes` | number | min | `10` | at least 10, as long as Bybit blocks; a longer wait is the user's choice | 7.1 | M1 |
| `backtest.impact_coefficient` | number | c of the formula | `0.9` | 0 to 10 | 8.3 | M2 |
| `stress.adl_shares` | list[float] | fraction | `[0.25, 0.5, 1.0]` | above 0, to 1 | 8.3 | M2 |
| `stress.outage_hours` | list[float] | h | `[1, 4, 14]` | above 0 | 8.4 | M2 |
| `validation.cpcv_groups` | int | groups | `10` | 3 to 50 | 9 | M2 |
| `validation.cpcv_test_groups` | int | groups | `2` | 1, below cpcv_groups | 9 | M2 |
| `validation.block_days` | int | days | `1` | at least 1 | 9 | M2 |
| `trend.horizons_days` | list[int] | days | `[14, 28, 56, 112]` | 2 to 1000, rising | 9 | M3a |
| `trend.half_life_days` | number | days | `20` | 1 to 1000 | 9 | M3a |
| `trend.long_only` | bool | - | `true` | - | 9 | M3a |
| `carry.forecast_lags` | int | intervals | `3` | 1 to 20 | 9 | M3a |
| `volatility.bar` | str | interval | `"5m"` | one that a provider serves | 9 | M3a |
| `volatility.target_decays` | list[float] | - | `[0.94, 0.97]` | above 0, below 1 | 9 | M3a |
| `volatility.target_band` | number | exposure | `0.05` | 0 to 1 | 9 | M3a |
| `volatility.target_lag_days` | int | days | `1` | at least 1 | 9 | M3a |
| `data.max_paid_month_usd` | number | USD, UTC month, all providers | `0` | at least 0; 0 = nothing | 7.2 | M3b |
| `providers.databento.max_month_usd` | number | USD, UTC month | `0` | at least 0; 0 = nothing | 7.2 | M3b |
| `index.members` | int | coins | `20` | at least 1 | 9 | M3b |
| `index.enter_rank` | int | rank | `15` | 1 to members | 9 | M3b |
| `index.leave_rank` | int | rank | `25` | at least members | 9 | M3b |
| `factors.momentum_weeks` | list[int] | weeks | `[1, 2, 3, 4]` | 1 to 52 | 9 | M3b |
| `portfolio.band_points` | number | weight | `0.05` | 0 to 1 | 9 | M3b |
| `portfolio.band_relative` | number | share of the weight | `0.1` | 0 to 1 | 9 | M3b |
| `api.port` | int | port | `8766` | 1024 to 65535 | 13.5 | M3b |
| `guards.price_collar` | number | fraction of the reference | `0.01` | **at most 0.01** | 11.1, 11.3 | M4 |
| `guards.reference_max_age_s` | number | s | `10` | **at most 10** | 11.3 | M4 |
| `guards.clock_warn_ms` | number | ms of offset | `250` | **at most 250**, not above clock_block_ms | 10.1 | M4 |
| `guards.clock_block_ms` | number | ms of offset | `500` | **at most 500** | 10.1 | M4 |
| `guards.clock_max_age_min` | number | min | `15` | **at most 15** | 10.1 | M4 |
| `guards.peer_max_age_s` | number | s | `60` | **at most 60** | 11.3 | M4 |
| `guards.live_vs_sim_max_age_h` | number | h | `24` | **at most 24** | 10 | M4 |
| `orders.answer_timeout_s` | number | s | `5` | 1, **at most 5** | 11.2 | M4 |
| `orders.stop_recheck_s` | number | s | `2` | **at least 2**, to 5 | 11.2 | M4 |
| `orders.stop_deadline_s` | number | s | `20` | **at most 20**, above the sum of the two before | 11.2, 11.3 | M4 |
| `orders.halt_poll_s` | number | s | `1` | 0.1, **at most 1** | 11.3 | M4 |
| `orders.halt_wait_s` | number | s | `5` | 5 to 60 | 11.3 | M4 |
| `alerts.repeat_minutes` | number | min | `15` | 1, **at most 15** | 10.1 | M4 |
| `alerts.halted_repeat_hours` | number | h | `24` | 1, **at most 24** | 10.1 | M4 |
| `records.warn_share` | number | fraction | `0.8` | above 0, to 1 | 13.5 | M4 |
| `data.swap_price_sources` | list[str] | names | `["binance", "okx", "bybit"]` | **two or more different names** | 12.2 | M5b |
| `providers.chainlink.max_age_s` | number | s | `60` | **at most 60** | 12.2 | M5b |
| `guards.max_usdc_gap_bps` | number | bps | `100` | **at most 100** | 7.2, 12.2 | M5b |
| `execution.kyberswap.max_shortfall_bps` | number | bps | `100` | **at most 100** | 12.3 | M5b |
| `execution.kyberswap.max_source_gap_bps` | number | bps | `50` | **at most 50** | 12.2 | M5b |
| `execution.kyberswap.min_price_sources` | int | sources | `2` | **at least 2**, not above the number of names | 12.2 | M5b |
| `providers.bitstamp.max_age_s` | number | s | `10` | **at most 10** | 12.2 | M5b |
| `execution.kyberswap.price_max_age_s` | number | s | `10` | **at most 10** | 12.2 | M5b |
| `execution.kyberswap.quote_max_age_s` | number | s | `15` | **at most 15** | 12.2 | M5b |
| `execution.kyberswap.deadline_s` | int | s | `180` | **at most 180** | 12.2 | M5b |
| `execution.kyberswap.gas_limit_factor` | number | times the estimate | `1.2` | 1, **at most 1.2** | 12.3 | M5b |
| `execution.kyberswap.max_gas_usd` | number or "unset" | USD, one transaction | `"unset"` | at least 0; 0 = nothing | 12.3 | M5b |
| `execution.kyberswap.link_max_age_s` | number | s | `60` | **at most 60** | 12.4 | M5b |
| `execution.kyberswap.session_max_minutes` | number | min | `10` | **at most 10** | 12.4 | M5b |
| `chains.polygon.max_notional_usd` | number | USD, one swap | `100000` | 0 = none, **at most 100000** | 12.3 | M5b |
| `chains.base.max_notional_usd` | number or "unset" | USD, one swap | `"unset"` | at least 0; 0 = none; the design approves no maximum | 12.3 | M5b |

**Six guards that the design already had** (`price_collar` to `peer_max_age_s` above) are bounded at the shipped value since the third round: stricter is allowed, looser is refused, because a very large number would have switched them off. Their reader is M4a; the bound comes with the key. The other keys that the design already had follow the rule in their comment. Relations, as rules: `stop_distance` above 0 and not above `max_stop_distance`, itself **at most 0.20**; `clock_warn_ms` not above `clock_block_ms`; `slippage_bps` above 0 and not above `max_slippage_bps`, itself **at most 100**; `protective_stop = false` only in paper. `[providers.databento] max_cost_usd` and `[limits] max_daily_cost` are at least 0.

In `live-guarded.toml` every key of `[limits]` and `[guards]` is `"unset"`, as 13.1 says, and `capital`, `max_gas_usd` and the maximum on Base too; so all these keys have `unset="paper"`. `[orders]`, `[alerts]` and the checks of a swap have their values there. In live a key that is `"unset"` is an error also in a table that is switched off: who does not swap writes 0 or leaves the table out.

**Named in the design without a number.** The plan of the milestone sets key, default and bound; the number in brackets is what a draft uses, not an approved one. For M1 to M4 the plans have done it: (e).

| Milestone | Values |
|---|---|
| M1 | age at which a figure is stale, per release rule (3 to 21 days); `[quality]`: `k` (10), floor (0.10), window (1440), tail (1 day), age of a "fresh" venue; days without a file until a symbol is dead (3) |
| M2 | `[decision]`: no-trade band; `[backtest]`: half-spread (half a tick), mode, leverage, margin rule, cash kept back (1 %), own fees of the user (published lowest tier), memory above which `simulate` asks (9 GB); replicates of the bootstrap (2000) |
| M3a, M3b | target volatility (0.40), largest exposure (1.0), levels and windows of `risk`, hurdle and margin of `carry`; weights and caps of the index, designs of `factors`; default folders of new strategies and of pipeline results |
| M4 | checks of orders (10 s), positions (60 s, look-back 60 min), loss (10 s), clock (5 min), `live_vs_sim` (6 h), heartbeat (5 min), stale quotes (60 s); wait of `trade stop`; method and pace of `schedule`; recovery and caps of `counterparty`; memory of the unit (1G) |
| M5b | delay of the second paper quote, reserve of native coin, `rpc_urls` (two) and `confirm_s` of each chain (a safety value: it gets a lower bound). An RPC address with a key in it is a secret: the file names its variable |

## (b) Task for a builder: the code of M0 that exists

On the branch `feat/m0c-recorder` (worktree `m0`), **after** the last fix of `Http` there, **before** Task 2 of M0c. One commit: `feat: take the limits of the HTTP client from the configuration`.
**Files**, below `src/crypto_quant/`: `config/schema.py`, `config/reference.py`, `cli/config_cmds.py`, `profiles/paper-free.toml`, `providers/base.py`, `providers/_http.py`, `providers/registry.py`. Documents: `docs/configuration.md` (`make docs`), `docs/sdk.md` (`ProviderEntry`, its examples), `docs/cli.md` and `docs/quickstart.md` (they print the file and `config show`), `llms-full.txt` (list of keys, `ProviderEntry`), `CHANGELOG.md`.
**Tests that must follow:** `tests/config_samples.py` (`SAMPLE_TEXT` gets `[http]` at its end, so that the line numbers of the tests stay, since `SAMPLE` takes the tables of `SCHEMA`); `tests/test_registry.py` (`settings_with` builds `Settings` by hand and needs `http`; its factories take three arguments), `tests/test_plugins_unusable.py`, `tests/test_cli_providers.py` and `tests/test_secrets_leak.py` (factories); `tests/test_http.py` and `tests/test_http_limit.py` (every `Http(...)` gets `SHIPPED`, `per_second=2` becomes `venue_per_second=2`, and the test of a pace that is not positive moves to it). `SHIPPED = HttpLimits.of(tomllib.loads(profile_text())["http"])` stands in `tests/config_samples.py`. Not tried: run `uv run pytest` once before the change, to know what fails for another reason.

1. `[http]` in `SCHEMA.tables` and in the profile, with the first ten keys of (a) and the comments of 13.1 (`clock_warn_s` comes with its reader, Task 3 of M0c). Two entries of `Schema.rules`: `request_max_s` is above `read_timeout_s`; `rate_limit_wait_s` is not above `max_wait_s`. `CONFIG_VERSION` stays 1, since nothing is released.
2. `providers/base.py`: `HttpLimits`, a frozen dataclass with those keys as fields and **no default**, and `HttpLimits.of(table)`. `Http` keeps it as `limits`.
3. `Http(clock, limits: HttpLimits, *, venue_per_second: float | None = None, session, sleep, terms_version, timer)`. `per_second` goes. The pace is the smaller of `limits.requests_per_second` and `venue_per_second`, a fact that a connector knows (Deribit `get_instruments`: 1); one not above 0 is a `ValueError`, as today.
4. What replaces what in `_http.py`: `_TIMEOUT` -> connect and read; `_BACKOFF` -> `min(backoff_s * 2**i, max_wait_s)`, `retries` times; `_WAIT` -> `rate_limit_wait_s`; `_LONGEST` -> `max_wait_s`; `_LIMITED` -> `rate_limit_tries`; `_TRY` -> `request_max_s`; `_CUT` -> `request_max_s - read_timeout_s`; `_LARGEST` -> `max_body_mb * 1024 * 1024`. The docstrings name the keys, not "five minutes" and "256 MB". `_limit.py` does not change: `Watch` gets its limit already.
5. `ProviderEntry.factory` becomes `Callable[[Mapping[str, Any], Env, HttpLimits], Source]`: a factory sees only its own table, and `build` hands over `HttpLimits.of(settings.table("http"))`. This changes the contract of plugins, before any release. `_synthetic` takes the third argument and does not use it; the examples and the signature in `docs/sdk.md` follow.
6. `reference.py`: the page prints the bound already, inside `_describe`. That part becomes a function of its own, `bounds(key: Key) -> str` ("at least 0.1, at most 20", or ""), in `__all__`; `_describe` calls it, and `config show` prints it in a third column `bound`. `show` finds the `Key` of a path with `split_path` in `schema_for(settings.values)`, so that the keys of a plugin show theirs. `--json` keeps its form.
7. Stay in code, each with its reason in the list of the last but one test: `_REDIRECTS` and "same host only" (a rule), `_MOVED`, `_GEO`, `_RATE` (HTTP), `_PIECE`, `_limit._POLL` (internal), `storage._DELAYS` (0.38 s in all while another program locks a file: internal), `GIT_TIMEOUT_SECONDS` (only whether `doctor` can answer), `_ui.PIPE_WIDTH`, `CLOSE_MATCH`, the bounds in `SCHEMA` (they are the check, not a default), the numbers of `special.py` (formulas), `_redact.py` (what is searched for secrets: never the user's choice), `models._YEARS` and the epochs (format), the file mode in `create_file`, `synthetic.py` with the seed and dates of its world, and `testing/data.py` (tests). `_machine.MIN_FREE_BYTES` goes with Task 5 of M0c and stands in the list until then.

Tests, first and failing:

```text
no_limit_has_a_default: HttpLimits() is a TypeError; the keys of `[http]` in the schema are the fields of HttpLimits, by name
each_key_acts: one changed value at a time (retries 0: one call after a 500; backoff_s 3: sleeps 3, 6, 12; rate_limit_tries 2; max_wait_s 5 and rate_limit_wait_s 5 with Retry-After 7: a gap at once; max_wait_s 5, rate_limit_wait_s 5 and backoff_s 3: sleeps 3, 5, 5; rate_limit_wait_s; max_body_mb 1 with a larger body; request_max_s with a slow body; both time-outs seen by the session; the pace)
the_venue_wins_when_slower: 5 in the file and 1 from the connector: 1; 0.5 in the file and 1: 0.5
bounds: each key one step outside: ConfigError with file, line and key; request_max_s equal to read_timeout_s, rate_limit_wait_s above max_wait_s: the rule names both keys
the_factory_gets_the_limits: a plugin records its third argument; it holds the values of the file, not those of the profile
shipped_values: the profile gives 5, 5, 60, 300, 256, 3, 1, 10, 5, 120, so the old tests of `Http` pass with `limits=SHIPPED`
no_hidden_defaults: an AST scan of src/: a module-level assignment, a class attribute or a default of a parameter whose expression holds a number other than 0 and 1 (also in a tuple, a product or a `timedelta`) stands in a list in the test, with its reason; the list starts with those of 7 and holds nothing that is gone
config_show: a bounded key shows its bound
```

## (c) What changes in the plan of M0c

| Task | Change |
|---|---|
| constraints | "at most 5 per second" is `[http] requests_per_second`, and holds for one provider (13.1). A connector with two hosts has one `Http` for each and never asks both at the same time or in turns; one that did would share the pace between them. The venue limits stay as facts |
| 1 | built; (b) follows as Task 1b. In its Step 3 and `Interfaces` the numbers become key names |
| 2, 3 | factories take `(table, env, limits)`. In Task 3, 24 h (host) and 8 h (block trades) stay facts of Deribit; the 60 s of `usOut` are `[http] clock_warn_s`, the twelfth key of the table and field of `HttpLimits`, added in Task 3 with its line in `SAMPLE_TEXT` |
| 3 and 5, options in USDC | `[recorder] option_settlements`, `["coin", "usdc"]` as shipped, decides which options `option_chain` asks for. With `usdc`, the connector also asks for `currency=USDC` and keeps the rows of the asset that was asked, two calls more in a slot for two coins; `parse_option` learns `BTC_USDC-5JAN27-100000-C`, which `test_option_name` refuses today. A factory sees only `[providers.deribit]`, so the recorder reads the key and gives it to the connector. A half that fails is a gap with a scope of its own, and the other half is stored. `option_chain(asset_id)` keeps its signature (spec of M6, 5.1). Tests: `["coin"]` makes no call for USDC; both; `["usdc"]` alone; an empty list and an unknown word are refused; one half fails |
| 3, 4 and 5, trades in USDC | `option_settlements` decides also which trades are fetched, by the recorder and by `data fetch`. With `usdc`, one more pass with `currency=USDC`, `kind=option`; the rows of coins that are not in `option_assets` are left out without a warning for each. `trades(scope, start, end)` keeps its signature, and each half has one scope for each coin in `coverage` (in USDC: `BTC_USDC`, `ETH_USDC`), so that one done half never hides a missing one and a coin added later is asked for. To check while building: that the history host answers for `currency=USDC`, and from which day. If it does not, that half is a gap with its reason, and the user is told. Tests: both halves; one half fails and only that one is asked again; paging in the USDC half; a USDC option of another coin |
| 4, the back-fill of two years | the user starts it once, as soon as the date stands in `[providers.deribit]`: the oldest day is lost every day. No agent types the date. The guide says so in its first lines, and Task 8 lists it among the steps of the user |
| 4 | `estimate_days` replaces "a week" in `fetch_trades` (argument without default) and in its tests; `[recorder]` gets `estimate_days` |
| 5 | `Item` loses `every`: `slot(now, every)` gets it from `<item>_every_h`; `settle` stays (it follows from the 8 h). `MAX_BACK` goes: `window(last_end, now, read_back, first_read)`. New keys: four `..._every_h`, `read_back_days`, `first_read_h`. Tests: another value of each key changes the slot or the window; `option_trades_every_h = 24` and `option_chain_every_h = 5` are refused. `ping` uses the time-outs of `[http]`. `doctor` reads `min_free_gb`, `MIN_FREE_BYTES` goes |
| 5, change of a cadence | old slots in `coverage` have another length: a slot is done when it overlaps a covered interval (one that begins in it is not enough: after 4 h, three of four hourly slots would look missed). Test: from 1 h to 4 h and back, no false gap |
| 6 | `render(..., minute)` from `start_minute`; the timer stays hourly, because slots are decided in `record`: a failed item is tried again in its slot, and a new cadence needs no new timer. A changed minute does: `schedule` says so. `check_sources` uses `[http]` |
| 7 | nothing: width and colours are arguments and look, not operation |
| 8 | `docs/recorder.md` names each key of `[recorder]`; `tests/test_docs.py` checks that none is missing |

## (d) Rules for every later plan and spec

1. A number for money, risk, pace, time, size, retention or place is a key in the plan that brings its reader: name, unit, default, bound, comment, migration. A plan that writes "constant", "fixed" or "ours" for such a number is wrong. Before it is built, each plan is checked against (a) and (e); those of M1 to M4 take their numbers from the file by now. M4a bounds the six guards of (a). Its `cost_today` counts only fees and gas: the shortfall of a swap (11.3) comes in with M5b.
2. Pure functions take the value as an argument without a default; the service reads the file; the result records what was used, an option of the command included.
3. A safety value is `protected`, bounded at the approved value, and tested one step beyond it, from the file and from the option.
4. Anything that costs money has a cap for one act and one for a period, 0 or `"unset"` when shipped, booked in the limit store **before** the money is spent; tests: at the cap, one cent above, lost answer, restart, two processes, unreadable store. Data spending counts in every `mode` and is sent once, without the tries of `[http]`; `ProviderEntry` gets a field that says that a provider charges, and the registry refuses such an entry without both caps. M3b needs `[paths] state` and the store of M4, which comes first (16.1).
5. One key for one decision; no key for what follows from another, for a fact of a venue, a contract or a law (the wait of 8 h for block trades, the mean over 30 minutes at a delisting, 35,000 BRL), or for an internal; the bound may never depend on an option or a variable.
6. **One form for a unit in the name of a new key**: `_ms`, `_s`, `_minutes`, `_h` or `_hours`, `_days`, `_weeks`. Five names of the approved documents end in `_min` and stay as they are: `clock_max_age_min` (13.1), `funding_wait_min` (M5c), `delivery_lag_min` (M6), `notices_every_min` (M7) and `stream_roll_min` (M8). `start_minute` is a minute of the hour.

## (e) Keys that the plans add

Checked over the plans of M1, M2a, M2b, M3a (both parts), M4a and M4b on 2026-12-25, after the third round. Columns, `number` and bold as in (a). The keys that 13.1 or (a) already has are not repeated: the plans keep their names, defaults and bounds. Names, defaults and bounds below are those of the plans, not approved one by one. Where a plan does not say `int` or `number`, the type is the one that fits its default and its reader. For what M1 to M4 bring, this table replaces the list "Named in the design without a number".

| Key | Type | Unit | Default | Bound | Section | Milestone |
|---|---|---|---|---|---|---|
| `data.rows_per_file` | int | rows in one file | `5000000` | 100000 to 50000000 | 6.3 | M1 |
| `data.merge_after_days` | int | days after the end of a month (UTC) | `10` | 1 to 365 | 6.3 | M1 |
| `data.merge_min_files` | int | small files in one folder | `10` | 2 to 100000 | 6.3 | M1 |
| `data.merge_files_per_run` | int | small files that one call of `record` joins | `2000` | 100 to 100000 | 6.3 | M1 |
| `freshness.treasury_days` | int | days since its publication | `5` | 1 to 90 | 6.1 | M1 |
| `freshness.nyfed_sofr_days` | int | as above | `5` | 1 to 90 | 6.1 | M1 |
| `freshness.ecb_fx_days` | int | as above | `6` | 1 to 90 | 6.1 | M1 |
| `freshness.cftc_tff_weekly_days` | int | as above, reports up to 2026-12-08 | `21` | 1 to 90 | 6.1 | M1 |
| `freshness.cftc_tff_days` | int | as above, later reports | `14` | 1 to 90 | 6.1 | M1 |
| `freshness.coinmetrics_days` | int | as above | `3` | 1 to 90 | 6.1 | M1 |
| `freshness.bcb_sgs_days` | int | as above | `6` | 1 to 90 | 6.1 | M1 |
| `freshness.b3_file_days` | int | as above | `6` | 1 to 90 | 6.1 | M1 |
| `quality.fresh_minutes` | number | min since the last traded bar | `5` | 0 to 1440 | 6.4 | M1 |
| `quality.outlier_k` | number | median absolute deviations | `10` | 1 to 100 | 6.4 | M1 |
| `quality.outlier_floor` | number | log price | `0.10` | 0.001 to 1 | 6.4 | M1 |
| `quality.outlier_window_bars` | int | bars | `1440` | 10 to 100000 | 6.4 | M1 |
| `quality.flat_tail_days` | int | days | `1` | 1 to 365 | 6.4 | M1 |
| `quality.unit_tolerance` | number | fraction | `0.01` | 0.0001 to 1 | 6.4 | M1 |
| `providers.binance.dead_after_days` | int | days without a file | `3` | 1 to 30 | 7.2 | M1 |
| `providers.coinmetrics.enabled` | bool | - | `false` | - | 7.2 | M1 |
| `providers.coinmetrics.accept_terms` | date | typed by the user | `""` | not later than today | 7.2 | M1 |
| `providers.coinmetrics.supply_jump_factor` | number | times the day before | `10` | 1.1 to 1000000 | 7.2 | M1 |
| `compute.batch_mb` | int | MiB | `256` | 16 to 65536 | 8.2, 9 | M2 |
| `data.usd_max_age_h` | number | h | `24` | above 0, to 168 | 8.1 | M2 |
| `decision.band` | number | weight | `0.0` | 0 to 1 | 10 | M2 |
| `backtest.mode` | str | - | `"compound"` | compound, fixed_notional, scan | 8.2 | M2 |
| `backtest.half_spread_ticks` | number | ticks, one side | `0.5` | 0 to 1000 | 8.2 | M2 |
| `backtest.impact_days` | int | days | `30` | 1 to 365 | 8.3 | M2 |
| `backtest.fees` | str | - | `"published"` | published, own | 8.2 | M2 |
| `backtest.leverage` | number | times the equity, and the margin of each position | `1` | 1 to 125 | 8.3 | M2 |
| `backtest.margin_rule` | str | - | `"isolated"` | isolated, cross (only `simulate`), none | 8.3 | M2 |
| `backtest.maintenance_rate` | number | fraction of the notional | `0.025` | above 0, to 0.5 | 8.3 | M2 |
| `backtest.cash_buffer` | number | share of the cash | `0.01` | 0 to 0.5 | 10 | M2 |
| `backtest.memory_ask_gb` | number | GB | `9` | above 0, to 4096 | 8.3 | M2 |
| `fees.<venue>.spot_maker_bps` | number | bps; below 0 the venue pays | none, the table is not shipped | -10 to 1000 | 8.2 | M2 |
| `fees.<venue>.spot_taker_bps` | number | bps | none | -10 to 1000 | 8.2 | M2 |
| `fees.<venue>.perp_maker_bps` | number | bps | none | -10 to 1000 | 8.2 | M2 |
| `fees.<venue>.perp_taker_bps` | number | bps | none | -10 to 1000 | 8.2 | M2 |
| `universe.instruments` | list[str] | venue:kind:SYMBOL | `["binance:perp:*USDT"]` | `*` in the symbol only; not empty | 7.2 | M2 |
| `universe.classes` | list[str] | class of 6.2 | `["crypto"]` | the six classes; not empty | 6.2 | M2 |
| `universe.min_age_days` | int | days | `30` | 0 to 3650 | 7.2 | M2 |
| `universe.window_days` | int | days | `30` | 1 to 365 | 7.2 | M2 |
| `universe.min_volume` | number | quote currency, a day | `1000000` | 0 to 1000000000000 | 7.2 | M2 |
| `validation.embargo_days` | int | days | `1` | 0 to 365 | 9 | M2 |
| `validation.replicates` | int | resamples | `2000` | 100 to 1000000 | 9 | M2 |
| `validation.pbo_blocks` | int | parts of the sample | `16` | even, 4 to 20 | 9 | M2 |
| `paths.strategies` | str | folder | `"strategies"` | not empty | 13.4 | M3a |
| `paths.results` | str | folder | `"data/results"` | not empty | 13.4 | M3a |
| `carry.forecast_burn_in` | int | funding intervals | `1000` | 100 to 10000 | 9 | M3a |
| `carry.margin_fraction` | number | share of the notional | `0.25` | above 0, to 1 | 9 | M3a |
| `carry.hurdle` | str | series, percent a year | `"treasury.par.3M"` | - (`carry` refuses a series without a rule in `[freshness]`) | 9 | M3a |
| `carry.basis_min_days` | int | days to expiry | `7` | 1 to 60 | 9 | M3a |
| `carry.basis_maturities_days` | list[int] | days | `[30, 90]` | 1 to 1000, rising | 9 | M3a |
| `carry.stress_days` | int | days | `30` | 1 to 365 | 9 | M3a |
| `carry.stress_move` | number | fraction | `-0.20` | -1 to 0 | 9 | M3a |
| `carry.block_days` | int | days | `30` | 1 to 365 | 9 | M3a |
| `volatility.horizons_days` | list[int] | days | `[1, 7, 30]` | 1 to 365, rising | 9 | M3a |
| `volatility.window_days` | int | days | `1000` | 250 to 5000 | 9 | M3a |
| `volatility.min_history_days` | int | days | `250` | 100 to 5000, not above window_days | 9 | M3a |
| `volatility.refit_days` | int | days | `30` | 1 to 365 | 9 | M3a |
| `volatility.min_coverage` | number | fraction | `0.90` | 0.5 to 1 | 9 | M3a |
| `volatility.ewma_decay` | number | - | `0.94` | above 0, below 1 | 9 | M3a |
| `volatility.set_level` | number | error level | `0.10` | 0.01 to 0.5 | 9 | M3a |
| `volatility.set_replicates` | int | resamples | `10000` | 100 to 100000 | 9 | M3a |
| `volatility.target_volatility` | number | a year, fraction | `0.40` | above 0, to 3 | 9 | M3a |
| `volatility.target_max_exposure` | number | exposure | `1.0` | above 0, to 5 | 9 | M3a |
| `risk.levels` | list[float] | coverage | `[0.975, 0.99]` | 0.9 to 0.999, rising | 9 | M3a |
| `risk.window_days` | int | days | `1000` | 250 to 5000 | 9 | M3a |
| `risk.refit_days` | int | days | `30` | 1 to 365 | 9 | M3a |
| `risk.ewma_decay` | number | - | `0.94` | above 0, below 1 | 9 | M3a |
| `risk.tail_threshold` | number | quantile | `0.90` | 0.8 to 0.99, below every level | 9 | M3a |
| `risk.simulations` | int | draws | `10000` | 1000 to 1000000 | 9 | M3a |
| `risk.loss_days` | list[int] | days | `[1, 7, 30]` | 1 to 365, rising | 9 | M3a |
| `risk.block_days` | int | days | `20` | 1 to 365 | 9 | M3a |
| `paths.records` | str | folder | `"data/records"` | - | 13.5 | M4 |
| `decision.data_retry_s` | number | s | `60` | 10 to 3600 | 10 | M4 |
| `orders.command_wait_s` | number | s | `60` | 5 to 600 | 10.1 | M4 |
| `monitor.loss_every_s` | number | s | `10` | 1, **at most 10**, below `[guards] peer_max_age_s` | 11.3 | M4 |
| `monitor.open_orders_every_s` | number | s | `10` | 5, **at most 10** | 11.3 | M4 |
| `monitor.positions_every_s` | number | s | `60` | 30, **at most 60** | 11.3 | M4 |
| `monitor.look_back_minutes` | int | min | `60` | **at least 60**, to 1440 | 11.3 | M4 |
| `monitor.inflight_queries` | int | queries | `5` | 1 to 20 | 11.2 | M4 |
| `monitor.quotes_stale_s` | number | s | `60` | 10, **at most 60** | 10.1 | M4 |
| `monitor.mark_every_minutes` | number | min | `1` | 1, **at most 5** | 11.3 | M4 |
| `monitor.clock_every_minutes` | number | min | `5` | 1, **at most 15**, below `[guards] clock_max_age_min` | 10.1 | M4 |
| `monitor.clock_samples` | int | requests | `5` | 1 to 20 | 10.1 | M4 |
| `monitor.clock_round_trip_ms` | number | ms | `1000` | 100, **at most 1000** | 10.1 | M4 |
| `monitor.live_vs_sim_every_h` | int | h | `6` | 1, 2, 3, 4, 6, 8 or 12, below `[guards] live_vs_sim_max_age_h` | 10 | M4 |
| `monitor.live_vs_sim_first_h` | int | hour, UTC | `1` | 0 to 23 | 10 | M4 |
| `runner.strategy_warn_s` | number | s | `1` | 0.1 to 60 | 10 | M4 |
| `alerts.merge_minutes` | number | min | `15` | 0 to 60 | 10.1 | M4 |
| `alerts.queue` | int | alerts, one channel | `1000` | 100 to 100000 | 10.1 | M4 |
| `alerts.close_wait_s` | number | s | `10` | 0 to 60 | 10.1 | M4 |
| `alerts.telegram_token_env` | str | name of a variable | `"TELEGRAM_BOT_TOKEN"` | - | 10.1 | M4 |
| `alerts.telegram_chat_id_env` | str | name of a variable | `"TELEGRAM_CHAT_ID"` | - | 10.1 | M4 |
| `alerts.ntfy_url_env` | str | name of a variable | `"NTFY_URL"` | - | 10.1 | M4 |
| `alerts.email_host` | str | host | `""` | not empty when `email` stands in `channels` | 10.1 | M4 |
| `alerts.email_port` | int | port | `587` | 1 to 65535 | 10.1 | M4 |
| `alerts.email_user_env` | str | name of a variable | `"ALERT_EMAIL_USER"` | - | 10.1 | M4 |
| `alerts.email_password_env` | str | name of a variable | `"ALERT_EMAIL_PASSWORD"` | - | 10.1 | M4 |
| `alerts.email_to_env` | str | name of a variable | `"ALERT_EMAIL_TO"` | - | 10.1 | M4 |
| `heartbeat.every_minutes` | number | min | `5` | 1 to 60 | 10.1 | M4 |
| `schedule.method` | str | - | `"none"` | none, twap, pov | 10 | M4 |
| `schedule.duration_minutes` | number | min | `60` | 1 to 1440 | 10 | M4 |
| `schedule.slices` | int | children, at least | `4` | 2 to 100 | 10 | M4 |
| `schedule.jitter` | number | share of the time between two | `0.0` | 0 to 0.5 | 10 | M4 |
| `schedule.pov_rate` | number | share of the volume of a bar | `0.05` | above 0, to 0.2 | 10 | M4 |
| `counterparty.recovery` | number | fraction | `0.0` | 0 to 1 | 8.4 | M4 |
| `counterparty.max_share` | number | share of the equity | `1.0` | above 0, to 1 | 8.4 | M4 |
| `service.memory_min_gb` | number | GB | `1` | 0 to 64 | 10.1 | M4 |
| `service.oom_score_adjust` | int | Linux score | `-500` | -1000 to 0 | 10.1 | M4 |
| `service.restart_after_s` | int | s | `30` | 1 to 600 | 10.1 | M4 |
| `service.windows_restarts` | int | restarts | `3` | 1 to 100 | 10.1 | M4 |
| `service.check_every_minutes` | int | min | `5` | 1 to 60 | 10.1 | M4 |
| `providers.okx.enabled` | bool | - | `false` | - | 7.2 | M7-0 |
| `providers.okx.accept_terms` | date | typed by the user | `""` | not later than today | 7.2 | M7-0 |
| `recorder.notices_every_min` | int | min | `5` | a divisor of 60 | 7.3 | M7-0 |

**Bounds that the plans add to keys of 13.1** which stand in neither table: `[paper] capital`, `[data] usdc_usd`, `capital` of a run: above 0; `[backtest] fill_bar`: 1m, 5m, 1h, 1d (`simulate` and a paper run refuse 1d); `[decision] time`: HH:MM, UTC; `max_late_hours`: 0 to 23. `[limits]`: amounts and `max_leverage` above 0, `max_daily_cost` from 0, counts from 1. The six guards: above 0 and at most the shipped value, as in (a). `[guards] max_live_vs_sim`: above 0. A breach of it halts in live, and only alerts in paper and demo.

**Who brings them.** One task for each part owns the schema, the profiles and the version, in the order of work: M1 Task 0 (2), M7-0 (3), M8-0 (4), M2a Task 2 (5, also for M2b), M3a part a Task 1 (6, also for part b), M4a Task 1 (7, also for M4b). M3b starts from 7. M1 and M7-0 are built side by side: who is merged into `main` second takes the higher of 2 and 3 and renames its step of `MIGRATIONS` and its test. Nothing after them moves.

**The two early parts.** M7-0 brings `[providers.okx]` and `recorder.notices_every_min`, because it reads notices of OKX before M4b exists. `[providers.bybit]` comes with M1 or M7-0, whichever is merged first. M8-0 brings `[paths] stream` and the keys of `[recorder]` that begin with `stream`, with the defaults and bounds of its spec (7.2 there). Every source stays off until the user has read its terms.

**Names that look alike and are two decisions.** `[decision] band` is a change of weight in the planner, `[volatility] target_band` one of exposure, `[portfolio]` the two of a rebalance. `block_days` of `[validation]`, `[carry]` and `[risk]` follow the memory of what is judged. `[backtest] leverage` holds for backtests and paper, `[carry] margin_fraction` for the book of that study, `[limits] max_leverage` for every run. `[data] usd_max_age_h` is the age of a stored price, `[monitor] quotes_stale_s` that of a live one, `[guards] reference_max_age_s` that of the reference of an order. `[orders] halt_wait_s` is for `trade halt`, `command_wait_s` for every other command.

**One value, several readers.** `[quality]` acts in the flags of M1 and in the fills of a backtest; its `funding_offset_s` is also the limit from which a payment is called late (M2a). `[freshness]` gives the largest age of the bill in `carry`. `[backtest] fees = "own"` never lowers the fee that counts against `[limits] max_daily_cost` beforehand: there the higher of the published and the own rate counts (M4a, Task 5).

**Narrower than (a):** `[volatility] bar` takes only `1m`, `5m` or `1h`, because longer bars cannot measure a day. `[fees.<venue>]` is a named table, accepted by the author on 2026-12-25; no profile ships it.

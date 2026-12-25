# Architecture

One page on how the parts fit. The contract is the [design](superpowers/specs/2026-12-24-crypto-quant-design.md), sections 5 and 10
to 13; where this page differs, the design wins. Only what the table marks **exists** can be run today.

## Layers

```text
config.toml --> settings --> everything below
providers --> storage + asof --> research modules (pure) --> services --> cli | api | notebooks
(fetch only)  (Parquet, dated)   arrays in, arrays out       (wiring)
                                        |
                                 Strategy -> Targets -> Runner -> planner -> OrderRequest
                                                                                  |
                              gate -> journal (fsync) -> executor -> NautilusTrader: backtest | paper | demo | live
                              gate -> journal (fsync) -> SwapDesk -> the user's MetaMask -> KyberSwap
```

## Packages

All under `src/crypto_quant/`.

| Layer | Packages and modules | State |
|---|---|---|
| Base | `errors`, `backend` (NumPy or CuPy), `special`, `_ui` | exists |
| Base, further | `stats`, `units` | planned |
| Configuration | `config/`, `profiles/` | exists for the tables of today |
| Command line | `cli/` | `init`, `config`, `doctor`, `providers`, `test providers`, `data` exist |
| Data | `models`, `instruments`, `licence`, `storage`, `coverage`, `fetch`, `providers/` | exists: the time vocabulary, the table schemas, dated specifications of instruments, licences and sources of values, the append-only store, the record of what was fetched and what is missing, long downloads of option trades, the protocols and the registry of providers, an invented market, the public data of Binance and of Deribit, the HTTP client of the providers |
| Data, further | `asof`, `calendars`, `quality`, `recorder`, further providers of data | planned (M0c to M1) |
| Accounting and research | `ledger`, `funding`, `margin`, `panel`, `validation`, `study`, `signals/`, `portfolio` | planned (M2, M3) |
| Event engine | `engine_nt/` | planned (M2) |
| Execution | `strategy`, `planner`, `runner`, `brokers/`, `ops/` | planned (M2 to M5) |
| Wiring and output | `services`, `pipeline`, `charts`, `api` | planned |
| Tests for users | `testing/` | the contract suite of data providers exists; of brokers planned (M4) |

## How a value flows (planned)

1. A **provider** fetches rows and returns them with their gaps. It only fetches.
2. The **store** appends them, each with the time at which it could first be known.
3. A **study** reads them through `as_of`, so that nothing after the decision time reaches it. It takes arrays and returns results.
4. A **strategy** turns what it may see into targets; the planner turns targets into order requests.
5. An **order** goes through the gate (limits and state), then the journal, written to disk, then one executor.

## What each layer must not do or import

- Research modules: no input or output, no clock, no configuration file.
- Only `providers/`, `storage`, `recorder`, `brokers/`, `engine_nt/` and `ops/` touch the outside world. Today `config/` and `cli/`
  also read and write the configuration files, and `doctor` looks at the machine.
- Only `engine_nt/` imports NautilusTrader, and only `engine_nt/executor.py` sends an order to it.
- Planned rule: `cli`, `api` and notebooks call `services` and hold no logic. Today there is no `services`, and `cli` calls
  `config` directly.
- Optional libraries are imported when they are used. `import crypto_quant` loads neither the command line nor CuPy.
- GPL and AGPL code is never copied or imported.

## What runs today

`config.toml` is read, checked against the schema and turned into `Settings`. `init` writes the file, `doctor` repairs it and checks
the machine, and `config` shows it. `data fetch` loads the past trades of the options of Deribit into the store, and `data status`, `gaps`
and `licences` show what is there. Nothing downstream of the store exists. See the [roadmap](roadmap.md).

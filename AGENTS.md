# AGENTS.md

Guidelines for any agent (human or AI) contributing to **crypto-quant**.
Overview for LLMs: [`llms.txt`](llms.txt) · full reference: [`llms-full.txt`](llms-full.txt) · people: [`README.md`](README.md).

## State of the project

**Design approved on 2026-12-24; milestones M0a and M0b are complete, M0c is next.** What exists today is the package skeleton (version and
errors), the compute backend, the normal distribution functions, the configuration (schema, loading, `.env`), the commands
`--version`, `init`, `config show | diff | profile`, `doctor` (the repair of the file and the checks of the machine),
`providers list | test`, `test providers` and `data fetch | status | gaps | licences`, the time
vocabulary and the table schemas (`models.py`), the dated specifications of instruments (`instruments.py`), the licences of sources
(`licence.py`), the append-only store of the tables (`storage.py`), the record of what was fetched and what is missing (`coverage.py`), long
downloads of option trades (`fetch.py`), the
protocols, the registry, an invented market, the instruments and status of Binance and the option chain and trades of Deribit
among the data providers (`providers/`), their contract suite (`testing/`),
internal helpers, the tooling and the tests; everything else is planned. Package code follows the plan of the
current milestone. When this changes, change this section, `llms.txt`, `llms-full.txt` and `README.md` in the same commit.

## Read first (in this order)

1. [`llms-full.txt`](llms-full.txt): the whole system on a few pages, each block marked implemented or planned.
2. [The design](docs/superpowers/specs/2026-12-24-crypto-quant-design.md): the contract. Where another document differs, the design
   wins; inside it, the table "What each state may send" (11.3) wins over any sentence about trading states.
3. [`docs/superpowers/plans/`](docs/superpowers/plans): the plan of the current milestone.
4. [`docs/research/`](docs/research): the evidence. In a note, its Verification section wins over its body.

## Workflow

Non-trivial change = **brainstorm → spec → plan → test first → implement → verify**, with the superpowers skills where the tool has
them. A change to sections 2, 6, 8, 11, 12 or 13 of the design goes back to the author. One branch per feature and one pull request
per milestone. The author merges it, or an agent whom the author allowed to, and only when tests, CI and an independent review have
passed. The sister project `commodities_quant` is the model for structure and tooling: generic modules
are copied and adapted, never imported.

## Hard rules

- **Money.** An agent never sends a real order, starts live trading, resumes a halted run, loosens a limit or guard, or signs, approves
  or sends a transaction. The author makes the first real trade.
- **Secrets.** Never ask for, store, print or log a private key, a seed phrase or an API secret. Secrets live in environment
  variables or `.env`; the TOML holds only the name of the variable.
- **This repository is public.** No personal data, machine names, addresses or account ids. No real exchange payload and nothing from
  `data/vendor/` or `data/store/`: fixtures copy the shape of a payload with invented names and numbers.
- **Terms.** Nobody but the user accepts the terms of a data source or venue. No tool fills in `accept_terms`.
- **Time.** A value at `t` uses only what was known at `t`. Stamps are UTC and carry a time zone. Every signal, index and join has a
  test that changes everything after `t` and finds the outputs up to `t` unchanged.
- **Accounting.** Funding, borrow, fees, slippage, liquidation and the currency of the collateral are booked, never ignored. A year has
  365 days. A gap in the data is reported, never filled with zero.
- **No hidden default.** Every default is a line of a shipped TOML profile. A missing key and an unknown key are errors.
- **One order path.** Check, journal, `fsync`, send. No other code calls an order method of NautilusTrader.
- **Non-stop batch.** A failing symbol, date or provider is logged and returned as a gap; the run goes on. Exceptions are for
  programming and configuration errors, and derive from `CryptoQuantError`.
- **Determinism.** Pure functions, immutable values, a random generator per worker from `SeedSequence`; results do not depend on
  `n_jobs`. Each GPU path has a CPU parity test with a stated tolerance.
- **Honest results.** Report an interval, the number of trials and the costs. A refuted study is published at the same size as the
  others. Nothing in the docs or charts suggests a profit that the validation does not support.
- **Licences of code.** GPL and AGPL code is never copied or imported. LGPL may be imported, not copied.
- **Docs in sync.** A change of a public name, command, configuration key or environment variable changes `llms-full.txt` in the same
  commit, and `llms.txt`, `README.md` and the changelog when it matters there. It also changes the guides, for people:
  [`docs/cli.md`](docs/cli.md) for a command, [`docs/sdk.md`](docs/sdk.md) for a public name,
  [`docs/quickstart.md`](docs/quickstart.md) for the first steps and the accounts. What arrives moves there from "Planned" to "Works
  today", with an example that was run.

## Quality gates (from M0a on)

`make check` = `uv run ruff format .` → `uv run ruff check . --fix` → `uv run pyrefly check` → `uv run pytest -x`, with 90 % branch
coverage, on Windows and Linux. Use `uv` only. A dependency is added in the change that first imports it.

## Writing for people and for LLMs

- English in code and documents, short sentences, one fact in one place, links instead of repetition.
- Say what is planned and what works. Never describe a planned command as if it could be run.
- Give a number its unit, its date and its source.

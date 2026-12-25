# Roadmap

The milestones of the [design](superpowers/specs/2026-12-24-crypto-quant-design.md), section 17, which also says when M0 as a whole
and each later milestone are done. For M0a, M0b and M0c see their plans:
[M0a](superpowers/plans/2026-12-24-m0a-skeleton-and-configuration.md),
[M0b](superpowers/plans/2026-12-24-m0b-time-storage-and-contracts.md),
[M0c](superpowers/plans/2026-12-24-m0c-recorder-and-charts.md). Each milestone gets its own plan, built test first. There are no dates; the table is in the
order of the work. What exists today is listed in the
[README](../README.md).

| Milestone | What it brings | State |
|---|---|---|
| M0a | package skeleton, tooling, CI, errors, the TOML configuration, `.env`, `init`, `doctor` | done |
| M0b | time and instrument model, store, licences, synthetic market, contract tests | done |
| M0c | Binance and Deribit providers, recorder, timers, charts | next |
| M1 | free data providers, point-in-time reads, data quality, universe | planned |
| M2 | ledger, funding and margin, two backtest engines that agree, validation, study protocol | planned |
| M3a | trend, carry, volatility and tail risk studies, pipelines: release 0.1 | planned |
| M4 | order safety, recovery, paper trading on live public data, alerts | planned |
| M3b | index, factors, portfolio, dated futures, paid connectors, API: release 0.1.1 | planned |
| M5a | exchanges in their demo systems | planned |
| M5b | swaps from your own wallet: release 0.2 | planned |
| M5c to M8 | more venues, options and quoting, events and DeFi, statistical arbitrage; the recorders of notices and of liquidations are built early, beside and after M1 | design approved |

Live trading at exchanges stays locked until NautilusTrader 2.0.0 is final and the safety steps of the design are passed. No real
order is possible before M4 is complete.

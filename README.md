# crypto-quant

A Python SDK and a set of studies for crypto trading: free data, honest accounting, backtests, and one guarded path from paper
trading to exchanges and your own wallet.

> **In development.** The repository holds the research, the design, the plans and a package skeleton. There is nothing to use yet.

**What it will do**

- Store free market data with the time at which each value could be known, so that a backtest cannot look ahead.
- Book price, funding, borrow, fees, slippage and liquidation in one ledger that both backtest engines must match.
- Study trend, carry, volatility, indices, factors and tail risk, each with an interval and the number of trials behind it.
- Run the same strategy in backtest, on paper, on exchanges through NautilusTrader, and as swaps from your own MetaMask wallet through
  KyberSwap. Paper is the default; real orders need explicit steps by you.
- Keep every setting in one TOML file, with `init` to write it and `doctor` to repair it.

**Read more**

- [Design](docs/superpowers/specs/2026-12-24-crypto-quant-design.md) and [plans](docs/superpowers/plans)
- [Research notes](docs/research), starting with the [synthesis](docs/research/2026-12-24-synthesis.md)
- For LLMs and agents: [llms.txt](llms.txt), [llms-full.txt](llms-full.txt), [AGENTS.md](AGENTS.md)

Nothing here is financial or legal advice. Check what your own country allows before you trade.

crypto-quant has no relation to the company CryptoQuant. It builds on NautilusTrader. It is not affiliated with, endorsed by or
supported by Nautech Systems Pty Ltd.

License: [MIT](LICENSE)

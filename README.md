# crypto-quant

A Python SDK and a set of studies for crypto trading: free data, honest accounting, backtests, and one guarded path from paper
trading to exchanges and your own wallet.

> **In development.** The first milestone, the configuration, is complete. One command stores data, the past trades of the options of
> Deribit; no backtest or trading code exists, and there is no release.

**What it will do** (all of this is planned)

- Store free market data with the time at which each value could be known, so that a backtest cannot look ahead.
- Book price, funding, borrow, fees, slippage and liquidation in one ledger that both backtest engines must match.
- Study trend, carry, volatility, indices, factors and tail risk, each with an interval and the number of trials behind it.
- Run the same strategy in backtest, on paper, on exchanges through NautilusTrader, and as swaps from your own MetaMask wallet through
  KyberSwap. Paper is the default; real orders need explicit steps by you.

## Install from the source checkout

You need git, [uv](https://docs.astral.sh/uv/) and Python 3.13 or later, on Windows or Linux.

```bash
git clone https://github.com/fortalbrz/crypto_quant
cd crypto_quant
uv sync
uv run crypto-quant init      # asks a few questions, shows the file and writes ./config.toml
uv run crypto-quant doctor    # repairs the file if it can, and checks the machine
```

The messages of the commands say `crypto-quant ...`: in the checkout, put `uv run` in front. The
[quickstart](docs/quickstart.md) explains each step, from git and uv to the first Python script.

For an NVIDIA GPU, add the extra with `uv sync --inexact --extra gpu`; a later plain `uv sync` removes it again.

The package is not on PyPI. Do not install a package from an index under this name.

## What works today

Every setting is in one TOML file, `config.toml`. No default is hidden in the code, and git ignores the file in this repository.

```bash
uv run crypto-quant --version
uv run crypto-quant config show       # the values of your file
uv run crypto-quant config diff       # where they differ from the shipped profile
uv run crypto-quant config profile    # the shipped profile, which holds the defaults
uv run crypto-quant doctor --check    # change nothing; exit code 1 or 3 for a problem
uv run crypto-quant providers list    # the data providers and what your file says about them
uv run crypto-quant providers test    # the contract checks of every provider that is allowed
uv run crypto-quant data status       # what is stored: rows, days and bytes of each table
uv run crypto-quant data gaps         # what did not come, with the reason
uv run crypto-quant data licences     # what each source allows
```

`init --defaults` writes the shipped profile without questions. Every key is explained in the
[configuration reference](docs/configuration.md).

Once you have read and accepted the terms of Deribit, start
[`data fetch`](docs/quickstart.md#load-the-past-of-the-options) as soon as you can: it stores the past trades of its options, and the
oldest day is lost every day.

From Python, you can also [store dated tables](docs/sdk.md#crypto_quantstorage) on your disk and
[record what was fetched and what is missing](docs/sdk.md#crypto_quantcoverage). You can
[write a data provider of your own](docs/sdk.md#write-a-provider-of-your-own); three providers ship: the public
[instruments and status of Binance](docs/sdk.md#crypto_quantprovidersbinance), without a key;
[option chains and option trades of Deribit](docs/sdk.md#crypto_quantprovidersderibit), off until you have read its terms and typed
the date; and an [invented market](docs/sdk.md#crypto_quantproviderssynthetic) to test with. The
[contract checks](docs/sdk.md#crypto_quanttesting) say whether a provider of yours keeps the rules.

**What does not work yet:** other market data, backtests, studies, charts, the API, paper trading and every kind of order.
Only the mode `paper` is accepted, and this version cannot send any order.

## Read more

Guides, each with what works today and, apart from it, what is planned:

- [Quickstart](docs/quickstart.md): installation, first configuration, basic commands, and the accounts at the providers
- [Python SDK](docs/sdk.md): every service of the package; those that exist have code examples that a test runs
- [Command line](docs/cli.md): every command, its options and exit codes, with examples for bash

The project:

- [Design](docs/superpowers/specs/2026-12-24-crypto-quant-design.md): the contract for what is planned
- [Roadmap](docs/roadmap.md): the milestones, what is done and what is next
- [Architecture](docs/architecture.md): layers, packages and how a value flows
- [Plans](docs/superpowers/plans) and [research notes](docs/research), starting with the
  [synthesis](docs/research/2026-12-24-synthesis.md)
- For LLMs and agents: [llms.txt](llms.txt), [llms-full.txt](llms-full.txt), [AGENTS.md](AGENTS.md)

Nothing here is financial or legal advice. Check what your own country allows before you trade.

crypto-quant has no relation to the company CryptoQuant. It is planned to build on NautilusTrader, which is not a dependency
yet. It is not affiliated with, endorsed by or supported by Nautech Systems Pty Ltd.

License: [MIT](LICENSE)

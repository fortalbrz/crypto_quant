# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [0.1.0.dev0] — Unreleased

### Added

- **Long downloads** (`crypto_quant.fetch`) and the commands `data fetch | status | gaps | licences`: the past trades of the options
  of Deribit, day by day, with what is missing recorded, an estimate of the size before the disk is filled, and `--resume`.
  `Store.summary` and `Store.free_bytes`; `option_scopes` and `BLOCK_DELAY` of `crypto_quant.providers.deribit`.
  **Your file needs the new table `[recorder]`**: run `crypto-quant doctor`, which adds it with the shipped values. `doctor` now
  warns below `[recorder] min_free_gb` instead of a fixed 5 GB.
- **Deribit** (`crypto_quant.providers.deribit`): the option chain and the option trades of BTC and ETH, settled in the coin
  or in USDC. `[providers.deribit]` ships off; only you type the date on which you accepted the terms. New key
  `[http] clock_warn_s`.
- **Binance** (`crypto_quant.providers.binance`), the first provider of real data: instruments of spot and USD-M futures and
  the status of the venue, without a key. `[providers.binance]` ships switched on; `init` shows the terms of the venue.
- **Package skeleton** (`crypto_quant`, distribution `PyCryptoQuant`): the version, the error hierarchy under
  `CryptoQuantError`, the tooling (uv, ruff, pyrefly, pytest with a 90 % branch coverage gate) and the CI and release
  workflows.
- **Compute backend**: NumPy on the CPU or CuPy on an NVIDIA GPU (extra `gpu`), and normal distribution functions on both.
- **One TOML file for every setting**: schema, strict loading with all errors at once and their lines, the shipped profile
  `paper-free.toml`, secrets from the environment or `.env`, and the generated [configuration reference](docs/configuration.md).
- **Commands**: `crypto-quant --version`, `init [--defaults]`, `config show | diff | profile`, and `doctor [--check] [--json]`,
  which repairs the file (it shows the changes, asks and keeps a backup) and checks the machine. An optional table of the
  profile that a file lacks, such as `[providers.<name>]`, is offered with `enabled = false`; the file is valid without it.
- **Remote GPU runs**: `tools/gpu_remote.py`.
- **Time vocabulary and table schemas** (`crypto_quant.models`): UTC stamps, one schema per table, `conform`, and
  `Gap`, `Download` and `Batch`. `pyarrow` is now a dependency.
- **Instruments** (`crypto_quant.instruments`): dated specifications (`InstrumentSpec`, `to_rows`, `changes`,
  `Specs`), the classes of assets and the standard fees of Binance and Deribit in `instruments.toml`, and
  `AmbiguousSpecError`.
- **Licences** (`crypto_quant.licence`): the record of what a source allows (`Licence`), values that keep their
  sources (`Sourced`, `from_frame`, `derive`) and `output_class`, where the strictest source wins; and
  `DataArgumentError`.
- **Store** (`crypto_quant.storage`): the tables as Parquet files that are only added, read with read-only copies
  (`paths.extra_stores`), each row once; damaged files are skipped and reported, and what cannot be read now is a
  `StorageError`; a venue is `[a-z0-9][a-z0-9_]*`, no Windows device name and not `none`. `Settings.paths` reads a list of paths; `Settings.path` refuses an empty one. `conform` refuses stamps
  outside the years 1 to 9999 and ids of another venue, and `venue` is part of the key of `series` and `asset_daily`.
- **Coverage** (`crypto_quant.coverage`): what was asked for and what came back (`Coverage`, `subtract`), so that a
  hole in the data is known and never looks like a zero.
- **Providers** (`crypto_quant.providers`): the protocols of every kind of data, and a registry that builds a provider
  only when the user allows it, with plugins of the entry-point group `crypto_quant.providers`; `load_settings` and
  `doctor` accept the table of a plugin that the file names (a plugin that cannot be used leaves the file valid: its table
  is kept and not checked, and only its use is refused); and `ProviderDisabledError`.
- **Synthetic market** (`crypto_quant.providers.synthetic`): an invented market (`World`, `SyntheticProvider`), the
  provider `synthetic`, to test everything with and without the network.
- **HTTP client of the providers** (private): a failed request is a reason and never an exception; a limited pace,
  further tries, `Retry-After` (429, 418 and 503), a venue's wait held for all calls as soon as its headers are there, a
  time limit for each try (the TLS socket keeps it, whatever is read; the name look-up, one connect, handshake or
  sending and the answer of a proxy to CONNECT can pass it, and through a proxy that itself speaks TLS each read has only
  its own time-out) and a size limit for each body, redirects to the same host only, and no `.netrc` password or cookie sent.
  `requests` and `urllib3` are now dependencies.
- **Limits of the HTTP client in the file**: the table `[http]` with the pace, the time-outs, the tries, the waits and the size
  of a body. `doctor` adds it to an older file. A provider gets it as `HttpLimits`, the third argument of its factory, and
  `config show` prints the bounds of each value.
- **Contract suite of data providers** (`crypto_quant.testing`): `data_checks` and `run_checks`, without pytest, and the
  commands `providers list`, `providers test [NAME]` and `test providers [NAME]`. Error text of a provider is shown without
  the secrets of its URLs and without the values of `.env` (`Env.redact`), however they are escaped, and only its first
  4,000 characters.
- **Documents**: README, architecture and roadmap, and tests that keep the documents in step with the code.
- **Guides**: [quickstart](docs/quickstart.md), [Python SDK](docs/sdk.md) and [command line](docs/cli.md). Each keeps what works
  today apart from what is planned, and tests run their examples and compare output, options, exit codes and signatures.

# Quickstart

Install `crypto-quant`, write the first configuration, use the commands that exist, and learn which accounts you will need later.
The guide has two parts:

- [Works today](#works-today): what you can do now. Every example of this part was run, and the output is real.
- [Planned](#planned): the accounts at the providers, and what later milestones will add. Nothing of that part can be used yet.

Other guides: [every command](cli.md), [the Python SDK](sdk.md), [every configuration key](configuration.md).

**How to read the examples**

- A `bash` block holds only commands that work today, in bash and in PowerShell. The block after it is their output, from Windows.
- `...` replaces a part that was cut: the folder in a path, the free disk space, or lines. Paths are written with `/`; on Windows the
  program prints `\`.
- Tables are shown as they come through a pipe. In a terminal, the program draws them with lines instead.
- A `text` block that starts with `planned:` cannot be run yet.

## Contents

- [Works today](#works-today)
  - [What you need](#what-you-need)
  - [Install](#install), [update later](#update-later)
  - [First configuration](#first-configuration)
  - [Basic use of the command line](#basic-use-of-the-command-line)
  - [Test the data providers](#test-the-data-providers)
  - [Load the past of the options](#load-the-past-of-the-options)
  - [A first Python script](#a-first-python-script)
  - [Problems and solutions](#problems-and-solutions)
- [Planned](#planned)
  - [Accounts at the providers](#accounts-at-the-providers): [which service, and when](#which-service-and-when)
  - [Services without an account](#services-without-an-account)
  - [optionsDX](#optionsdx)
  - [Alerts](#alerts-healthchecksio-telegram-ntfy-e-mail)
  - [Paid data](#paid-data-databento-and-tardisdev)
  - [Exchanges in demo](#exchanges-in-demo)
  - [Your own wallet](#your-own-wallet)
  - [What comes next](#what-comes-next), by milestone

## Works today

### What you need

You need:

- a computer with Windows or Linux;
- [git](https://git-scm.com/downloads);
- [uv](https://docs.astral.sh/uv/), which installs the package and, when it is missing, Python 3.13;
- internet access for the installation.

You need **no account, no key and no money**.

| You can today | You cannot yet |
|---|---|
| write, show, compare and repair the configuration file | download and store market data with a command |
| check your machine with `doctor` | run a backtest or a study |
| use the instrument, fee, table, store and configuration functions from Python | trade on paper, in a demo system or for real |

**Real orders are impossible today.** This version accepts only the mode `paper`, and it holds no code that sends an order.

### Install

#### Step 1: git and uv

Install git from its [download page](https://git-scm.com/downloads). For uv, the
[uv installation page](https://docs.astral.sh/uv/getting-started/installation/) (read on 2026-12-24) gives these commands. Follow
the page if it differs.

| System | Command for uv |
|---|---|
| Windows, with WinGet | `winget install --id=astral-sh.uv -e` |
| Windows, PowerShell | `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 \| iex"` |
| Linux | `curl -LsSf https://astral.sh/uv/install.sh \| sh` |

The last two run a script from the internet. The page also shows how to read the script first.

Open a new terminal, then check both programs:

```bash
git --version
uv --version
```

```
git version 2.56.1.windows.2
uv 0.11.21 (5aa65dd7a 2026-06-11 x86_64-pc-windows-msvc)
```

Your version numbers can differ.

#### Step 2: Python

You do not have to install Python. uv [downloads a missing version](https://docs.astral.sh/uv/guides/install-python/) when it
needs one. The package needs Python 3.13 or later.

#### Step 3: the package

The package is not on PyPI. Do not install a package from an index under this name. Get the source code with git:

```bash
git clone https://github.com/fortalbrz/crypto_quant
cd crypto_quant
uv sync
uv run crypto-quant --version
```

The last command prints:

```
crypto-quant 0.1.0.dev0
```

The folder `crypto_quant` is now your **checkout**. `uv sync` puts the libraries into the folder `.venv` inside it and changes no
other Python on your computer.

The messages of the program say `crypto-quant ...`. In the checkout, always put `uv run` in front.

#### Update later

In the checkout:

```bash
git pull
uv sync
uv run crypto-quant doctor
```

If you installed the GPU extra, run `uv sync --inexact --extra gpu` in place of `uv sync`: the plain command removes the extra.

Git ignores your `config.toml` and `.env`, so an update does not touch them. `doctor` tells you when the file no longer fits the
new version.

### First configuration

All settings are in **one TOML file**, `config.toml`. It holds every default, so nothing is hidden in the code.

#### Step 1: run `init`

In the checkout:

```bash
uv run crypto-quant init
```

`init` asks four questions. An empty answer takes the value in brackets. A wrong answer is explained and asked again.

| Question | What to answer |
|---|---|
| `What do you want to do (study, paper or live) [paper]` | `study` for research, `paper` for trading without money. Both write the same file in this version. `live` and `demo` are refused, because this version cannot send an order. |
| `Folder of the stored data; a relative path starts at the folder of this file [data/store]` | Where market data is kept. Press Enter, or type a folder on a disk with much free space. The folder is not created now. |
| `Where arrays are computed: cpu or cuda (NVIDIA GPU) [cpu]` | `cpu` works everywhere. `cuda` needs an NVIDIA card and one more installation step, which `init` prints. |
| `Number of parallel workers; the results do not depend on it [1]` | How many tasks may run at the same time. `1` is fine. |

Then `init` shows the addresses of the terms of Binance, whose public data the file switches on: read them, because to use that
data is to accept them. It also shows the address of the terms of Deribit, which stays off until you accept them. Next it shows the whole file and asks `Write this file? [y/N]`. Type `y`. With `n` or an empty line nothing is written. After a `y`:

```
written: .../crypto_quant/config.toml
next: crypto-quant doctor
```

To skip the questions and take every default:

```bash
uv run crypto-quant init --defaults
```

```
file: .../crypto_quant/config.toml
Binance is on in this file. Using its data means accepting its terms; read them:
  https://bin.bnbstatic.com/static/cms/cg08ou2ak0tn7mcplvfg/file/357e770240217327e18cb0709bffb5012253c00efaa7b52eb96add4d2fdb99c9.pdf
  https://github.com/binance/binance-public-data/blob/master/TERMS_AND_CONDITIONS.md
Deribit is off. To use it, read its terms and type the date in [providers.deribit] yourself:
  https://support.deribit.com/hc/en-us/articles/25944532191645-Deribit-Exchange-Membership-Terms-Deribit-FZE
written: .../crypto_quant/config.toml
next: crypto-quant doctor
```

`init` never overwrites a file. If you ran the first command, the second one stops with an error, and your file stays as it is.

#### Step 2: look at the file

With every default, `config.toml` is:

```toml
# crypto-quant, profile paper-free: paper trading with free data, no key and no account.
# Every value here is a default you may change. A missing key and an unknown key are errors.
config_version = 1
mode = "paper"                          # paper | demo | live

[paths]
store = "data/store"                    # a relative path starts at the folder of this file
extra_stores = []                       # read-only copies, for example from the recording machine

[compute]
device = "cpu"                          # cpu | cuda
n_jobs = 1
seed = 20260101

[http]                                  # every request that we send ourselves; a venue that allows less gets less
requests_per_second = 5                 # to one provider; 0.1 to 20
connect_timeout_s = 5                   # seconds, also for the TLS handshake and for each sending; 1 to 60
read_timeout_s = 60                     # seconds without a byte; 1 to 300
request_max_s = 300                     # seconds for one try in all; longer than read_timeout_s, up to 3600
max_body_mb = 256                       # MiB of one answer; 1 to 2048
retries = 3                             # further tries after a server error or a broken connection; 0 to 10
backoff_s = 1                           # seconds before the first of them, doubled for each next one, up to max_wait_s; 0.1 to 60
rate_limit_wait_s = 10                  # seconds after a 429 or 418 that does not say how long; 1 to 600, not above max_wait_s
rate_limit_tries = 5                    # calls that end in a 429 or 418; 1 to 10
max_wait_s = 120                        # seconds; when a venue asks for a longer wait, it is a gap at once; 1 to 3600
max_hold_s = 86400                      # seconds; the longest time that such a wait is held; not below max_wait_s, up to 604800
clock_warn_s = 60                       # seconds that our clock may differ from that of an answer before a warning; 1 to 3600

[recorder]                              # what is loaded and kept of the options; each source stays off until you allow it
option_assets = ["BTC", "ETH"]          # coins whose options are recorded and fetched
option_settlements = ["coin", "usdc"]   # coin, usdc; one or both: which of these options; what is not recorded is lost
min_free_gb = 5                         # GB; below it nothing is recorded or fetched; at least 0
estimate_days = 7                       # whole days with data that `data fetch` loads before it says how much the rest needs; at least 1
max_failed_days = 3                     # whole days in a row without an answer for one scope after which `data fetch` stops; at least 1

[providers.binance]                     # public data, no key; using it means accepting the terms of Binance
enabled = true

[providers.deribit]                     # public data, no key; off until you have read its terms and typed the date
enabled = false
accept_terms = ""                       # "YYYY-MM-DD": the day on which you accepted the terms of Deribit
```

You can change it with any text editor. The [configuration reference](configuration.md) explains each key.

#### Step 3: the `.env` file, not needed today

Later versions will need secrets, such as the key of a demo account. Put a secret into an environment variable, or into a file named
`.env` beside `config.toml`, as a line `NAME=value`. The TOML file holds only the **name** of the variable. Never write a key into the
TOML file, a chat or an issue. On Linux, let only yourself read the file: `chmod 600 .env`.

**No key of this version names a variable**, so you can skip this step. The [command line guide](cli.md#environment-variables-and-env)
has the exact rules.

#### Step 4: run `doctor`

```bash
uv run crypto-quant doctor
```

```
file: .../crypto_quant/config.toml
nothing to repair
checks of the machine:
  ok       compute: device cpu works
  ok       store: paths.store can be written
  ok       disk: ... GB free for paths.store
  ok       git: git tracks neither config.toml nor .env
```

`doctor` first checks the file, then the machine. `ok` is fine, `warn` is worth reading, `problem` must be solved. The line `git`
makes sure that your settings and secrets cannot go into a commit by mistake.

You are ready.

### Basic use of the command line

The first commands work on the configuration. The [command line guide](cli.md) has every command and option, the exit codes and the
use in scripts.

#### See your settings

```bash
uv run crypto-quant config show
```

```
file: .../crypto_quant/config.toml

| key                            | value            | bound                    |
|--------------------------------|------------------|--------------------------|
| config_version                 | 1                |                          |
| mode                           | "paper"          |                          |
| paths.store                    | "data/store"     |                          |
| paths.extra_stores             | []               |                          |
| compute.device                 | "cpu"            |                          |
| compute.n_jobs                 | 1                | at least 1               |
| compute.seed                   | 20260101         | at least 0               |
| http.requests_per_second       | 5                | at least 0.1, at most 20 |
| http.connect_timeout_s         | 5                | at least 1, at most 60   |
| http.read_timeout_s            | 60               | at least 1, at most 300  |
| http.request_max_s             | 300              | at most 3600             |
| http.max_body_mb               | 256              | at least 1, at most 2048 |
| http.retries                   | 3                | at least 0, at most 10   |
| http.backoff_s                 | 1                | at least 0.1, at most 60 |
| http.rate_limit_wait_s         | 10               | at least 1, at most 600  |
| http.rate_limit_tries          | 5                | at least 1, at most 10   |
| http.max_wait_s                | 120              | at least 1, at most 3600 |
| http.max_hold_s                | 86400            | at most 604800           |
| http.clock_warn_s              | 60               | at least 1, at most 3600 |
| recorder.option_assets         | ["BTC", "ETH"]   |                          |
| recorder.option_settlements    | ["coin", "usdc"] |                          |
| recorder.min_free_gb           | 5                | at least 0               |
| recorder.estimate_days         | 7                | at least 1               |
| recorder.max_failed_days       | 3                | at least 1               |
| providers.binance.enabled      | true             |                          |
| providers.deribit.enabled      | false            |                          |
| providers.deribit.accept_terms | ""               |                          |
```

`bound` says between which numbers a value must lie. The table `[http]` limits how the package asks for data.

#### See what you changed

Open `config.toml`, write `n_jobs = 4` and save it. Then compare your file with the shipped one:

```bash
uv run crypto-quant config diff
```

```
| key            | yours | shipped |
|----------------|-------|---------|
| compute.n_jobs | 4     | 1       |
```

`uv run crypto-quant config profile` prints the whole shipped file, so you can always look up a default.

#### Repair a mistake

Suppose that you wrote `n_job = "4"`: a wrong name, and a number in quotes. `--check` tells you what is wrong and changes nothing:

```bash
uv run crypto-quant doctor --check
```

```
file: .../crypto_quant/config.toml
doctor can repair:
  line 12: renamed n_job to n_jobs
  line 12: wrote compute.n_jobs without quotes
the checks of the machine are skipped: they need a valid file
```

Now let `doctor` repair it:

```bash
uv run crypto-quant doctor
```

It prints the same list, then the exact difference, and asks. Type `y`:

```
--- .../crypto_quant/config.toml
+++ repaired
@@ -9,7 +9,7 @@
 
 [compute]
 device = "cpu"                          # cpu | cuda
-n_job = "4"
+n_jobs = 4
 seed = 20260101
 
 [http]                                  # every request that we send ourselves; a venue that allows less gets less
Write these changes? [y/N]: y
written; the old file is .../crypto_quant/config.toml.bak-20261224-215940
the file and its backup take the access rights of the folder, not those of the old file
checks of the machine:
  ok       compute: device cpu works
  ok       store: paths.store can be written
  ok       disk: ... GB free for paths.store
  ok       git: git tracks neither config.toml nor .env
```

The line about access rights appears only on Windows. The old file is kept as a backup. `doctor` never switches on live trading,
never accepts terms for you and never invents a limit.

#### Use a second configuration

`--config` names another file. It works with `init`, `config show`, `config diff` and `doctor`:

```bash
uv run crypto-quant init --defaults --config research.toml
uv run crypto-quant doctor --config research.toml
```

Git ignores `config.toml`, but not a file with another name. Keep such a file outside the checkout, or do not commit it.

### Test the data providers

Three providers ship: `synthetic`, an invented market that needs no network and no account; `binance`, the public instruments
and status of Binance, without a key; and `deribit`, option chains and option trades, off until you accept its terms
([how](#deribit)). Only the option trades of Deribit are stored by a command: see the [next section](#load-the-past-of-the-options).

```bash
uv run crypto-quant providers list
```

```
| name      | tables                                                                                 | enabled | terms        | network |
|-----------|----------------------------------------------------------------------------------------|---------|--------------|---------|
| synthetic | instruments, bars, funding, open_interest, option_quotes, trades, series, venue_status | yes     | not needed   | no      |
| binance   | instruments, venue_status                                                              | yes     | not needed   | yes     |
| deribit   | option_quotes, trades                                                                  | no      | not accepted | yes     |
```

This runs the checks that every provider has to pass, and ends with exit code 0 when all pass:

```bash
uv run crypto-quant providers test synthetic
```

`providers test` without a name also asks Binance over the network.

More: [`providers test`](cli.md#providers-test), [check a provider of your own](sdk.md#test-your-own-provider).

### Load the past of the options

**Do this once, as soon as you have accepted the terms of Deribit** ([how](#deribit)): the venue keeps only a certain past, so the oldest day
is lost every day. How long the first run takes is not known before it. You can stop it with Ctrl+C and go on with `--resume`, and it may
run beside the recorder, when that comes.

First see what would be loaded; this asks the venue for nothing, and works before you accept the terms:

```bash
uv run crypto-quant data fetch --source deribit --table trades --start 2026-01-05 --dry-run
```

Then load it. The venue keeps about two years, so a start before that only adds empty days. The output here comes from an invented source:

```bash
uv run crypto-quant data fetch --source deribit --table trades --start 2026-01-05
```

```
deribit is asked over the network
stored: 26 rows, 124706 bytes
days: 16 asked, 0 left; a day counts once for each scope
ETH_USDC: the data begins on 2026-01-07; the venue gave no trade before it
gaps: 3; `crypto-quant data gaps` lists them, those that touch as one
```

After the first 7 days that were loaded whole and have data, the program says how much the whole needs, and stops when the disk would have
less than 5 GB free. Both numbers are in `[recorder]` of your file, with the coins to load.

A part that did not come is a gap, and the exit code is then 4. The same command with `--resume` asks for the gaps again.

```bash
uv run crypto-quant data status
uv run crypto-quant data gaps
```

The first shows what is stored:

```
| table     | rows | first day  | last day   | bytes | unreadable footers |
|-----------|------|------------|------------|-------|--------------------|
| trades    |   26 | 2026-01-05 | 2026-01-08 | 85347 |                  0 |
| downloads |   16 | 2026-01-08 | 2026-01-08 | 39359 |                  0 |
| coverage  |   16 | 2026-01-05 | 2026-01-08 | 52839 |                  0 |

rows: a row that was stored twice counts twice; when it is read, it comes once
unreadable footers: only the end of each file was read; other damage shows when the rows are read
```

More: [`data fetch`](cli.md#data-fetch), [`data status`](cli.md#data-status), [`data gaps`](cli.md#data-gaps), and
[`data licences`](cli.md#data-licences), which lists what each source allows.

### A first Python script

Save this as `quickstart.py` in the checkout:

```python
from pathlib import Path

from crypto_quant import load_settings
from crypto_quant.config.loader import profile_text
from crypto_quant.instruments import load_asset_map, make_id, standard_fees

file = Path("config.toml")
if not file.exists():  # `crypto-quant init` wrote it; without it, take the shipped profile
    file.write_text(profile_text(), encoding="utf-8")

settings = load_settings(file)
print(settings.values["mode"], settings.table("compute")["device"])

name = make_id("binance", "spot", "BTCUSDT")
fees = standard_fees("binance", "spot")
print(name, "taker fee", fees.taker, "read on", fees.read_on)
print("USDC has the class", load_asset_map().asset_class("USDC"))
```

```bash
uv run python quickstart.py
```

```
paper cpu
binance:spot:BTCUSDT taker fee 0.001 read on 2026-12-24
USDC has the class stable
```

- The script uses the same file as the commands.
- `binance:spot:BTCUSDT` is how the package names an instrument: venue, kind, symbol.
- The fee is a fraction: `0.001` is 0.1 %. It is the published standard rate on that date, not the fee of your account.
- Nothing here uses the network.

The [SDK guide](sdk.md) shows every function with an example.

### Problems and solutions

**Start with `uv run crypto-quant doctor`.** It names most problems and how to solve them. The messages about the file are explained in
[Common problems](cli.md#common-problems) of the command line guide. The others:

| What you see | Why | What to do |
|---|---|---|
| the terminal does not know `uv` or `git` | it was open before the installation | close it and open a new one |
| ``Failed to spawn: `crypto-quant` `` ... `program not found` | you are not in the checkout | `cd` into the checkout, or call it [from another folder](cli.md#from-another-folder) |
| `there is already a file at ...; init never overwrites` | you ran `init` before | change the file, or rename it and run `init` again |
| `no part of the path of paths.store exists` | the drive of the store is not there | connect the drive, or change `paths.store` |
| `device 'cuda' needs CuPy, which is not installed` | the GPU part is an extra | run `uv sync --inexact --extra gpu`, or write `device = "cpu"` |
| `[providers] is not a known table` | the table belongs to a later version | remove the table |
| `No such command 'record'` | the command is planned | see [What comes next](#what-comes-next) |
| `The table [recorder] is missing` after an update | this version has new keys | run `uv run crypto-quant doctor`, which adds them |

**A secret got out** (into a chat, a commit, a screenshot)? Delete it at the provider first and create a new one. Removing the text is
not enough.

**Still stuck?** Open an [issue](https://github.com/fortalbrz/crypto_quant/issues) with the command, the message and the output of
`uv run crypto-quant --version`. The messages can hold the path of your folder, and so your user name: remove it. Never post a key,
an account number, your `.env` or your `config.toml`.

## Planned

**Nothing below can be used today.** The [roadmap](roadmap.md) gives the state of each milestone; there are no dates.

### Accounts at the providers

**Nothing today needs an account.** Of the services below, this version connects only to the public data of Binance and, after
you accept its terms, of Deribit. Read this section to know what is
coming. Open an account only when the version that uses it is there.

Three rules hold for every service:

- **Only you accept terms.** Read them yourself. No command, script or assistant may do it for you. Some sources stay off until you
  type the date on which you accepted their terms (`accept_terms`).
- **Give a key the smallest rights. Never let it withdraw, transfer or borrow.** The package has no function that does. Where the
  service offers it, allow only your own IP address.
- **Check your own country.** What a service may offer you depends on where you live. This is not legal advice.

The services were read on 2026-12-24. Prices, menus and terms change: when a page differs from this guide, the page is right.

#### Which service, and when

| Service | Used for | Needed from | Account | Cost |
|---|---|---|---|---|
| [Binance public data](#services-without-an-account) | instruments and venue status, later bars and funding | M0c | no | free |
| [Deribit public data](#deribit) | option chains and option trades | M0c, only if you record options | no | no price stated |
| [Healthchecks.io](#healthchecksio) | alarm when a machine goes silent | M0c for the recorder, M4 for a trading run; optional | yes | free plan with 20 checks |
| [Bybit public data](#services-without-an-account) | second source for bars and funding | M1 | no | no price stated |
| [Hyperliquid public data](#services-without-an-account) | another source for funding | M1 | no | no price stated |
| [Open Crypto Pricing](#services-without-an-account) | returns of factors and portfolios | M1 | no | free |
| [Official statistics](#services-without-an-account) | interest rates, exchange rates, futures positioning | M1 | no | free, or no price stated |
| [Coin Metrics](#coin-metrics) | market value and supply of coins | M1, optional | no | free for non-commercial use |
| [optionsDX](#optionsdx) | past option prices, as files | M1, optional | yes | 0 USD for the end-of-day files |
| [OKX public data](#services-without-an-account) | live prices for paper trading | M4 | no | no price stated |
| [Telegram](#telegram) | alerts | M4, optional | yes | free |
| [ntfy](#ntfy) | alerts | M4, optional | no | free, with limits |
| [E-mail](#e-mail) | alerts | M4, optional | yes | no price stated (Gmail) |
| [Databento](#databento) | CME futures | M3b, optional | yes | **paid** by use |
| [Tardis.dev](#tardisdev) | past trades, order books, option quotes | M3b, optional | yes, except for the first day of each month | **paid** |
| [Binance demo](#binance-demo) | test orders without money | M5a | yes | virtual funds |
| [OKX demo](#okx-demo) | test orders without money | M5a | yes | virtual funds |
| [Interactive Brokers paper login](#interactive-brokers-paper-login) | test orders for CME crypto futures | M5a, optional | yes | simulated trading; live quotes are paid |
| [MetaMask](#metamask) | your own wallet, only for real swaps | M5b | no | free; each transaction costs a network fee |
| [KyberSwap](#kyberswap) | quotes and swaps | M5b | no, but see the note on the API key | no fee of its own on swaps; network fees apply |
| [Bitstamp, Chainlink, public chain nodes](#prices-and-chain-data) | price check before a swap | M5b | no | no price stated; the chain nodes are free with limits |

**For research with free data you never need an account**, except for the optional optionsDX files. The
[alert accounts](#alerts-healthchecksio-telegram-ntfy-e-mail) are for runs without a person: you choose which ones you want.

**Where the variable goes.** Every secret goes into the environment or into `.env`, under a name. The design has fixed only these
names so far: `HEALTHCHECKS_URL`, `BINANCE_API_KEY`, `BINANCE_API_SECRET` and `DATABENTO_API_KEY`. Where this guide says "the name
comes with the milestone", do not guess one: keep the secret in a password manager until then.

### Services without an account

You do nothing to use these, except to read the terms. Read on 2026-12-24.

| Service | From | What to know | Pages |
|---|---|---|---|
| Binance public data | M0c (instruments and status work today) | Needs no key. The terms of the data archive allow non-commercial use and personal trading on your own account. They count access as agreement, so read them before you use it: the shipped file switches this source on. | [data](https://github.com/binance/binance-public-data), [terms](https://github.com/binance/binance-public-data/blob/master/TERMS_AND_CONDITIONS.md) |
| Deribit public data | M0c (option chains and trades work today) | Needs no key. Off until you accept its terms, which allow personal use only ([how](#deribit)). | [API](https://docs.deribit.com/), [terms](https://support.deribit.com/hc/en-us/articles/25944532191645-Deribit-Exchange-Membership-Terms-Deribit-FZE) |
| Bybit public data | M1 | Answered without a key. Requests from the United States and Mainland China are refused. | [API guide](https://bybit-exchange.github.io/docs/v5/guide), [excluded countries](https://www.bybit.com/en/help-center/article/Service-Restricted-Countries) |
| Hyperliquid public data | M1 | The guide of the interface names no key. The plan ships this source switched on, for funding. The [terms](https://app.hyperliquid.xyz/terms) could not be read for this guide: open them in your browser first. | [API](https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/info-endpoint/perpetuals) |
| Open Crypto Pricing | M1 | Files with factor returns, for download without a key. Licence CC BY 4.0: name the source. The plan ships this source switched on. | [data and licence](https://opencryptopricing.com/download.html) |
| New York Fed: SOFR | M1 | Asks for a fixed notice when you publish the data again. | [API](https://markets.newyorkfed.org/static/docs/markets-api.html), [terms](https://www.newyorkfed.org/privacy/termsofuse) |
| US Treasury: yields | M1 | Free. | [feed](https://home.treasury.gov/treasury-daily-interest-rate-xml-feed) |
| ECB: exchange rates | M1 | Free; quote the source and do not change the values. | [API](https://data.ecb.europa.eu/help/api/overview), [conditions](https://www.ecb.europa.eu/stats/ecb_statistics/governance_and_quality_framework/html/usage_policy.en.html) |
| CFTC: futures positioning | M1 | Works without a token; asks to be named as the source. | [reports](https://www.cftc.gov/MarketReports/CommitmentsofTraders/index.htm) |
| Central Bank of Brazil: USD/BRL and Selic | M1 | Open licence (ODbL). The pages are in Portuguese. | [exchange rate](https://dadosabertos.bcb.gov.br/dataset/1-taxa-de-cambio---livre---dolar-americano-venda---diario), [Selic](https://dadosabertos.bcb.gov.br/dataset/11-taxa-de-juros---selic) |
| OKX public data | M4 | Paper trading reads its live prices without a key. The terms count use of the program interface as agreement, and some countries are excluded: read both pages first. They differ by country: open the OKX site of your own country. | [terms](https://www.okx.com/en-us/help/terms-of-service), [excluded countries](https://www.okx.com/en-us/help/risk-compliance-disclosure) |

The next two also need no account, but they stay off until you have read their terms and typed your date.

#### Deribit

[Past option trades](#load-the-past-of-the-options) work today, and option chains from Python; you need this only if you want them. Read on 2026-12-24.

1. Read the [membership terms](https://support.deribit.com/hc/en-us/articles/25944532191645-Deribit-Exchange-Membership-Terms-Deribit-FZE).
   They allow market data "for personal use only", and they forbid "any systematic or automated data collection activities".
2. Read the [guide on data collection](https://docs.deribit.com/articles/market-data-collection-best-practices). It has a section on
   filling in past data through the public API. The two texts point in different directions.
3. Read the list of [restricted countries](https://support.deribit.com/hc/en-us/articles/25944487427741-Restricted-Jurisdictions).
4. Decide for yourself. If you do not accept, leave the source off: the other sources do not depend on it.
5. If you accept, write `enabled = true` and the date of your decision, as `"YYYY-MM-DD"` in `accept_terms`, in
   `[providers.deribit]` of your file. No tool writes that date for you.

There is no key and no variable. Requests without a login are
[more likely to be blocked](https://docs.deribit.com/articles/api-usage-policy) than requests with one.

#### Coin Metrics

Needed from M1, optional. Read on 2026-12-24.

1. Read the page of the [community data](https://kb.talostrading.com/coinmetrics/packages/coin-metrics-community-data). No key is
   needed. The licence is [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/): non-commercial use, with the source named.
2. If you accept, you will type the date in the table of this provider, once M1 is there.

The general terms of use could not be read and are not verified. Without this source, the index will rank coins by volume.

### optionsDX

Past end-of-day prices of Bitcoin options at Deribit, from 2021-06 to 2024-09. Needed from M1, optional. Read on 2026-12-24.

1. Open [My account](https://www.optionsdx.com/my-account/). Under "Register", type your e-mail address and press "Register". You
   get a link to set a password.
2. Open [BTC Option Chains](https://www.optionsdx.com/product/btc-option-chains/). Choose a "Period" (one month) and, as "Quote
   Frequency", "End of Day". Press "Add to cart".
3. **Check that the price is $0.00.** Other frequencies cost money, and the shop does not take back a sale.
4. Finish the order. For free data the shop asks for [no billing information](https://www.optionsdx.com/faq/). The checkout page
   itself is not verified: follow the page.
5. Download the files from the orders page of your account, and repeat for each month.

There is no key and no variable. The files will enter the package through the provider `csv`. The
[terms](https://www.optionsdx.com/terms/) state no licence for the data, so keep the files on your own machine.

### Alerts: Healthchecks.io, Telegram, ntfy, e-mail

A program that trades without a person has to call you when something is wrong. Before you let a paper run work without a person (M4),
we advise **two** alert channels of your choice, because one can fail, and Healthchecks.io, which notices when the machine itself is
dead. You do not need all of them. A live run without a person, in a later version, will demand at least one tested channel and such a
signal of life.

#### Healthchecks.io

Optional: for the recorder from M0c on, and advised in M4 for a run without a person. Read on 2026-12-24.

1. Open the [prices page](https://healthchecks.io/pricing/) and choose "Sign Up" under "Hobbyist", the free plan. Type your e-mail
   address, click "Email Me a Link" and open the link in the message.
2. Set a password in the account settings, and switch on two-factor authentication, if you like.
3. Create one check for each program: one for the recorder, one for the trading run. With one check for both, the first would hide
   the silence of the second. The names of the buttons are not verified: follow
   [the page on checks](https://healthchecks.io/docs/configuring_checks/).
4. Give each check a "Period" (how often a signal is expected) and a "Grace Time" (how long to wait before the alarm).
5. Set up [two ways to be told](https://healthchecks.io/docs/configuring_notifications/), so that one can fail.
6. Copy the ping address of the check. It looks like `https://hc-ping.com/<uuid>`. Treat it as a secret: whoever has it can send
   false signals.

Variable: `HEALTHCHECKS_URL` for the trading run, in the environment or `.env`. For the recorder, the key `heartbeat_url_env` will
hold a name that you choose, with another address.

#### Telegram

Needed from M4, if you choose this channel. Read on 2026-12-24.

1. Install Telegram and log in with your phone number ([questions and answers](https://telegram.org/faq)).
2. Open [@BotFather](https://t.me/botfather), the official bot that makes bots, and send `/newbot`.
3. Type a name, and a username that ends in `bot`. You get a **token**.
4. Treat the token like a password: whoever has it controls the bot. The command `/token` makes a new one if it leaks.
5. Smallest rights: send `/setjoingroups` and switch groups off. Alerts need only your private chat.
6. Open the chat with your new bot and press "Start".
7. The package will also need the id of this chat. Telegram shows it in the answer of the method
   [getUpdates](https://core.telegram.org/bots/api#getupdates), in the field `message.chat.id`. No official page describes this as a
   recipe, so it is not verified. The token is part of that web address and stays in the history of the browser: never share it.

The names of the variables for token and chat id come with M4. More: [bot features](https://core.telegram.org/bots/features).

#### ntfy

Needed from M4, if you choose this channel, and **never as the only one**: its [terms](https://docs.ntfy.sh/terms/) forbid it as
the sole or primary alert where a missed message could cost much money. Read on 2026-12-24.

1. Install the app from Google Play, the App Store or F-Droid ([overview](https://docs.ntfy.sh/)).
2. Choose a long random topic name: letters, numbers, `_` and `-`, up to 64 characters. The
   [publishing page](https://docs.ntfy.sh/publish/) has a generator.
3. Type the topic in the app and tap "Subscribe". No account is needed.
4. Treat the topic like a password: whoever knows it can read your alerts and send false ones.

Messages stay on the server for 12 hours by default, and in backups for up to 14 days. The log of the server keeps the topic name for
up to 60 days ([privacy](https://docs.ntfy.sh/privacy/)). The name of the variable comes with M4.

#### E-mail

Needed from M4, if you choose this channel. The steps are for Gmail; another provider with SMTP can work too. Read on 2026-12-24.

1. [Create a separate account](https://support.google.com/accounts/answer/27441?hl=en) that only sends the alerts. An app password
   opens the whole account, so do not use your main one.
2. Turn on [2-Step Verification](https://support.google.com/accounts/answer/185839?hl=en).
3. Create an [app password](https://support.google.com/accounts/answer/185833?hl=en) at
   [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords). It is shown only once. Google itself does not
   recommend app passwords, and hides the option for some accounts.
4. Note the [settings for sending](https://support.google.com/mail/answer/7104828?hl=en): server `smtp.gmail.com`, port 587 with
   TLS, user name = the address of the new account, password = the app password.
5. Remember that a new account password deletes every app password. The alerts then stop.

The names of the variables come with M4.

### Paid data: Databento and Tardis.dev

Both are optional and off by default. The free sources are enough to start. A provider that charges by the request will ask for the
price first and refuse it above `max_cost_usd`, which ships as 0. The package never buys anything for you.

#### Databento

CME futures. Needed from M3b, only if you want CME data. Read on 2026-12-24.

1. Read the [user agreement](https://databento.com/legal/user-agreement) and the
   [terms of use](https://databento.com/legal/terms-of-use): creating an account accepts both.
2. Open the [sign-up page](https://databento.com/signup), type e-mail address and password, press "Create account". When a payment
   card is asked for is not verified: follow the page.
3. **Set a spending limit before the first request.** In the portal, on the billing page, click "Manage" in the section for
   usage-based access. Turn on "Enable pay as you go", which allows charges, then "Set a monthly limit", and type an amount
   ([billing guide](https://databento.com/docs/portal/billing)). Without a limit, the use of past data is unlimited.
4. In the portal, on the page for API keys, click "Create a new key", give it a name for this package only, click "Create" and copy it
   ([guide to the keys](https://databento.com/docs/portal/api-keys)).

Rights: the guide describes no limited key. **The monthly limit stops past data only. Live data has no limit**, so a leaked key can still
cost you money. If a key leaks, delete it at once: Databento holds you liable for its use.
Variable: `DATABENTO_API_KEY`, in the environment or `.env`. Cost: by the amount of data; see [prices](https://databento.com/pricing).
New accounts get 125 USD of credit, which ends after 6 months.

#### Tardis.dev

Past trades, order books and option quotes. Needed from M3b, only if you want this data. Read on 2026-12-24.

1. Try it without an account first: the first day of each month is
   [free for every exchange](https://docs.tardis.dev/faq/billing-and-subscriptions).
2. For other days, read the [terms](https://docs.tardis.dev/legal/terms-of-service), then sign in at
   [tardis.dev/account](https://tardis.dev/account) with your e-mail address.
3. Optional: start the free trial. It asks for no payment data and does not turn into a subscription.
4. Look at the [price](https://tardis.dev/) before you subscribe. For options it was 700 to 3,000 USD a month, by plan. The plan for 350
   USD is only for academic users with a verified university address, billed by the quarter or year. A monthly plan reaches back only
   4 months.
5. Choose "Create Data API key" and copy the key. It is shown only once. It reaches only the data of your plan.

The name of the variable comes with M3b.

### Exchanges in demo

These systems use virtual money. They come in M5a. Paper trading in M4 needs **none** of them, because it reads public data only.
Use only keys that you made inside the demo system. A live key has no place here.

#### Binance demo

Needed from M5a. Read on 2026-12-24. The help pages could be read only in part: where a menu differs, follow the page.

1. Create an account, by the page [How to register](https://www.binance.com/en/support/faq/how-to-register-on-binance-app-360042718372).
   Read the [terms of use](https://www.binance.com/en/terms) first. Their rules on age and countries are not verified here.
2. Read the page on [demo trading](https://www.binance.com/en/support/faq/detail/9be58f73e5e14338809e3b705b9687dd). It is offered in
   some countries only. The page says that a completed identity check is not needed, "subject to eligibility requirements" that it does
   not list. The registration may still ask for one.
3. Log in and open [demo.binance.com](https://demo.binance.com/).
4. **Inside the demo**, open "API Management" from the account icon and choose "Create API". Do not use the API page of the live
   account.
5. Smallest rights: reading and spot trading, never withdrawal. Which rights a demo key offers is not verified: follow the page.

Variables: `BINANCE_API_KEY` and `BINANCE_API_SECRET`, in the environment or `.env`. The design also allows the
[Spot Test Network](https://testnet.binance.vision/), which uses a GitHub login. M5a will say which of the two the package uses, so
wait for it.

#### OKX demo

Needed from M5a. Read on 2026-12-24.

1. Read the [list of restricted countries](https://www.okx.com/en-us/help/risk-compliance-disclosure) and the
   [terms](https://www.okx.com/en-us/help/terms-of-service). You must be at least 18. The links lead to the site for the United States,
   and other terms can apply where you live: open these pages on the OKX site of your own country.
2. Create an account, by the [registration guide](https://www.okx.com/en-us/help/okx-account-registration-guide). OKX then asks for an
   [identity check](https://www.okx.com/en-us/help/how-do-i-verify-an-individual-account). If the demo works before it is complete is
   not verified.
3. Open the demo: "Trade", then ["Demo trading"](https://www.okx.com/en-gb/help/how-to-use-demo-trading).
4. Create a key **for demo trading** in the menu of your profile. The pages of OKX name the menu differently: follow the
   [API questions and answers](https://www.okx.com/en-us/help/api-faq). They also speak of a balance of at least 100 USD for a key, "in
   certain areas". If this holds for a demo key is not verified. Do not pay money in only for the demo.
5. Smallest rights: "Read" and "Trade". **Do not select "Withdraw".** Leave "Transfer", "Loan" and "Earn" off, if the page shows them.
6. Keep three values: API key, secret key and passphrase. OKX cannot recover a lost passphrase.

The names of the variables come with M5a.

#### Interactive Brokers paper login

For CME crypto futures, only in simulation: the design refuses live trading here. Needed from M5a, optional. Read on 2026-12-24.

1. Check if you can have an account: [individual accounts](https://www.interactivebrokers.com/en/accounts/individual.php),
   [countries](https://www.interactivebrokers.com/en/accounts/open-account-country-list.php).
   **The next step needs a real account with money in it. Do not open or fund one only for this test: this part is optional.**
2. Open an IBKR Pro account. The program interface needs [a funded and opened one](https://www.interactivebrokers.com/docs/tws-api/doc/notes-limitations/requirements.md),
   and the page of step 3 says that the paper login comes only after the account has money in it.
3. In the Client Portal open the user menu, "Settings", ["Paper Trading Account"](https://www.interactivebrokers.com/support/faq/content/open-paper-trading-account-37128282).
   Follow the page. An e-mail tells you when the login is ready.
4. Install [IB Gateway](https://www.interactivebrokers.com/en/trading/ibgateway-latest.php) or TWS and choose the **paper** login.
5. In the [settings for the program interface](https://www.interactivebrokers.com/campus/trading-lessons/installing-configuring-tws-for-the-api/),
   check the port: 4002 (IB Gateway) or 7497 (TWS) for paper. 4001 and 7496 are **live**: do not use them. These are only the default
   ports: **a port does not prove that the session is paper.** Check at each start that you logged in to the paper account.
6. Smallest rights: "Read-Only API" is on by default and blocks orders. Leave it on. Switch it off only in the paper session that must
   send test orders, after you checked the login.

A [free trial login](https://www.interactivebrokers.com/support/faq/content/open-free-trial-account-35803518) without a live account
exists too. If it works with the program interface is not verified. The names of the keys come with M5a.

### Your own wallet

Real swaps come in M5b, not before. The package will never hold the key of your wallet: you confirm each approval and each swap by
hand in MetaMask.

**Swaps on paper need no wallet.** Create one only when you want to make a real swap.

#### MetaMask

Needed from M5b, only for real swaps. Read on 2026-12-24.

1. Make a [new browser profile](https://metamask.com/news/how-to-manage-multiple-wallets-with-metamask) that holds only this wallet.
2. In that profile open [metamask.com](https://metamask.com/), click "Get MetaMask" and
   [install the extension](https://support.metamask.com/start/getting-started-with-metamask/). Install it from no other place.
3. Choose ["Create a new wallet"](https://support.metamask.com/start/creating-a-new-wallet/) and follow the page. Do not use a wallet
   that holds your savings.
4. Check that the networks Base (id 8453) and Polygon (id 137) are there. If not,
   [add them](https://support.metamask.com/configure/networks/how-to-add-a-custom-network-rpc/).
5. Keep in it only the money that you want to trade.

**Never type or share your seed phrase.**

#### KyberSwap

Needed from M5b, for quotes on paper too: they fall under the same terms. Off by default. Read on 2026-12-24.

1. Read the [terms of use](https://kyberswap.com/files/KyberSwap%20-%20Terms%20of%20Use%20-%2001%20September%202026.pdf) of
   1 September 2026. One clause forbids third-party applications without written consent. Another forbids access by automated means that
   KyberSwap did not provide. A third one describes public interfaces that need no separate agreement. **They do not fit together.**
2. Read [which countries are excluded](https://docs.kyberswap.com/getting-started/quickstart/faq).
3. Decide for yourself. If you do not accept, leave it off.
4. If you accept, you will write `enabled = true` and your date in `[execution.kyberswap]`, once M5b is there.

KyberSwap takes no fee of its own on such a swap, but it keeps what a swap gives above the estimate
([fees](https://docs.kyberswap.com/getting-started/fee-schedule)).

The design plans the public address without a key. The
[page on limits](https://docs.kyberswap.com/developer-guide/start-here/rate-limits-and-client-id) now sends new projects to a key that
the KyberSwap team gives by e-mail. M5b will say what the package needs. Do not ask for a key before that.

#### Prices and chain data

A swap will compare its price with independent sources. Needed from M5b. None of them needs an account. Read on 2026-12-24.

| Source | What you do | Pages |
|---|---|---|
| Bitstamp: USDC price in dollars | Open the terms on bitstamp.net in your browser, read them, type your date. The text could not be read for this guide: not verified. | [API](https://www.bitstamp.net/api/) |
| Chainlink: USDC price in dollars | Read the terms, type your date. The text could not be read for this guide: not verified. | [terms](https://chain.link/terms), [data feeds](https://docs.chain.link/data-feeds/using-data-feeds) |
| Public nodes of Base and Polygon | Nothing. They are free, have limits and promise no service. | [Base](https://docs.base.org/get-started/connect-to-base), [Polygon](https://docs.polygon.technology/pos/reference/rpc-endpoints) |

### What comes next

The milestones are in the order of the work. Names and options can still change. Each heading below has the same name in the
[command line guide](cli.md#planned), which explains the commands, and in the [SDK guide](sdk.md#planned), which shows the Python side.

Do not add the tables of a later milestone to your file now: this version refuses them. Each version brings its own tables, and
`doctor` will bring your file up to date.

#### M0c: recorder and first real data

Instruments and status from Binance and options from Deribit work today from Python, and the past trades of the options with
[`data fetch`](#load-the-past-of-the-options). A recorder for data that nobody can download later is planned. A timer calls `record` every hour. `schedule` prints the timer, and you install it yourself.

```text
planned: M0c - not available yet
crypto-quant record
crypto-quant schedule
```

#### M1: free market data

Bars, funding, open interest and official statistics. Each read will use only what was known at that time, so that a backtest
cannot look into the future. There is no new command: `data` and `providers` will cover more sources.
The example loads what the first published notebook needs; the [command line guide](cli.md#m1-free-market-data) says why it is here.

```text
planned: M1 - not available yet
crypto-quant data fetch --for nb-02
```

#### M2: backtests and validation

Two engines that must agree, with fees, funding, slippage and liquidation in one ledger. `backtest` is the fast one, `simulate`
follows each event and has stops. `validate` measures how much of a result can be luck. A strategy is a small class: see
[its example](sdk.md#strategy).

```text
planned: M2 - not available yet
crypto-quant backtest
crypto-quant simulate
crypto-quant validate
```

#### M3a: studies and pipelines

Trend, carry, volatility and tail risk, each with an interval and the number of trials. They are measurements, not advice, and the
research found no signal with a proven profit after costs. A pipeline runs several steps in a row. This is release 0.1.

```text
planned: M3a - not available yet
crypto-quant trend
crypto-quant carry --forecast
crypto-quant vol --target
crypto-quant risk
crypto-quant strategy new
crypto-quant run daily
```

#### M4: paper trading

The same strategy on live public data, with simulated fills, limits, stops and alerts. It reads no key. Before you let it run
without a person, we advise [alerts](#alerts-healthchecksio-telegram-ntfy-e-mail).

```text
planned: M4 - not available yet
crypto-quant test alerts
crypto-quant trade plan
crypto-quant trade run trend
crypto-quant trade status
crypto-quant trade halt
```

#### M3b: index, factors, portfolio and API

More research, the optional paid sources, and an HTTP interface on your own computer, without a route for orders. This is release
0.1.1.

```text
planned: M3b - not available yet
crypto-quant index
crypto-quant factors
crypto-quant portfolio
crypto-quant serve
```

#### M5a: exchanges in their demo systems

Test orders with virtual money, with the [demo accounts](#exchanges-in-demo) of Binance, OKX and Interactive Brokers.

```text
planned: M5a - not available yet
crypto-quant test execution binance
```

#### M5b: swaps from your own wallet

Quotes and swaps on Base and Polygon. On paper they need no wallet. You confirm each real swap in MetaMask. This is release 0.2.

```text
planned: M5b - not available yet
crypto-quant wallet quote
crypto-quant wallet swap
crypto-quant wallet allowance
```

**Real orders at an exchange** stay locked after all of this. The [roadmap](roadmap.md) says until when, and design
[11.3](superpowers/specs/2026-12-24-crypto-quant-design.md#113-safety-layer) lists the conditions. No assistant or script may take
those steps for you.

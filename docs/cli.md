# Command line guide

Every command of `crypto-quant`, with examples for bash. The guide has two parts:

- [Works today](#works-today): the commands that exist. They write and check one configuration file, and they list and test the
  data providers. Every example of this part was run, and the output is real.
- [Planned](#planned): what later milestones will add. Nothing of that part can be run yet.

Other guides: [the quickstart](quickstart.md), with the installation, the first configuration and the accounts;
[the Python SDK](sdk.md); [every configuration key](configuration.md).

**How to read the examples**

- A `bash` block holds only commands that work today. The block after it is their output, from Windows.
- `...` replaces a part that was cut: the folder in a path, the free disk space, or lines. Paths are written with `/`; on Windows the
  program prints `\`.
- A `text` block that starts with `planned:` cannot be run yet.
- The output comes from a folder that is not a git repository, so `doctor` says so. In the checkout, that line is different.
- Some examples use a second file, `study.toml`. `uv run crypto-quant init --config study.toml` writes one.

## Contents

- [Works today](#works-today)
  - [Call the program](#call-the-program), [from another folder](#from-another-folder)
  - [Which configuration file is used](#which-configuration-file-is-used)
  - [Environment variables and .env](#environment-variables-and-env)
  - [Exit codes](#exit-codes)
  - [In a terminal and in a script](#in-a-terminal-and-in-a-script)
  - [JSON output](#json-output)
  - Commands: [`--version` and `--help`](#--version-and---help), [`init`](#init), [`init --defaults`](#init---defaults),
    [`config show`](#config-show), [`config diff`](#config-diff), [`config profile`](#config-profile), [`doctor`](#doctor),
    [`doctor --check`](#doctor---check), [`doctor --json`](#doctor---json),
    [`providers list`](#providers-list), [`providers test`](#providers-test), [`test providers`](#test-providers)
  - [Common problems](#common-problems)
  - [Use in a shell script](#use-in-a-shell-script), [use in CI](#use-in-ci)
- [Planned](#planned): [M0c](#m0c-recorder-and-first-real-data),
  [M1](#m1-free-market-data),
  [M2](#m2-backtests-and-validation), [M3a](#m3a-studies-and-pipelines), [M4](#m4-paper-trading),
  [M3b](#m3b-index-factors-portfolio-and-api), [M5a](#m5a-exchanges-in-their-demo-systems), [M5b](#m5b-swaps-from-your-own-wallet),
  [without a milestone, and later](#without-a-milestone-and-later)

## Works today

| Command | What it does | Writes | Asks |
|---|---|---|---|
| `--version` | prints the version | no | no |
| `init` | writes a first configuration file | yes, a new file only | yes |
| `init --defaults` | writes the shipped profile | yes, a new file only | no |
| `config show` | shows the values of your file | no (1) | no (1) |
| `config diff` | shows where your file differs from the shipped profile | no (1) | no (1) |
| `config profile` | prints the shipped profile | no | no |
| `doctor` | repairs the file, then checks the machine | yes, after a yes, with a backup | yes |
| `doctor --check` | the same checks, without a repair | no | no |
| `doctor --json` | like `--check`, as one JSON document | no | no |
| `providers list` | lists the data providers and what your file says about them | no (1) | no (1) |
| `providers test [NAME]` | runs the contract checks of the data providers | no (1) | no (1) |
| `test providers [NAME]` | the same command under another name | no (1) | no (1) |

(1) In a terminal, and only when the file is missing, they offer to run `init`. See
[In a terminal and in a script](#in-a-terminal-and-in-a-script).

### Call the program

The program runs from a source checkout: see [Install](quickstart.md#install). In the folder of the checkout:

```bash
uv run crypto-quant --version
```

```
crypto-quant 0.1.0.dev0
```

The messages of the program say `crypto-quant ...`. Put `uv run` in front when you follow them.

#### From another folder

Outside the checkout, plain `uv run crypto-quant` does not find the program. Name the checkout with `--project`:

```bash
CHECKOUT=/path/to/crypto_quant
uv run --project "$CHECKOUT" crypto-quant --version
```

In PowerShell only the variable is written in another way:

```powershell
$CHECKOUT = 'C:\path\to\crypto_quant'
uv run --project $CHECKOUT crypto-quant --version
```

Use `--project`, not `--directory`. With `--project` you stay in your folder, so `./config.toml` is the file in your folder.
With `--directory`, uv first goes to the checkout, and `./config.toml` is then the file there.

### Which configuration file is used

`init`, `config show`, `config diff`, `doctor` and the commands for providers work with one TOML file. The first of these that is given names it:

1. the option `--config PATH`;
2. the environment variable `CRYPTO_QUANT_CONFIG`, when it is not empty;
3. `./config.toml`, in the current folder.

```bash
uv run crypto-quant config show --config study.toml
```

```bash
export CRYPTO_QUANT_CONFIG=study.toml
uv run crypto-quant config show
uv run crypto-quant config show --config config.toml   # the option wins over the variable
unset CRYPTO_QUANT_CONFIG
```

In PowerShell:

```powershell
$env:CRYPTO_QUANT_CONFIG = 'study.toml'
uv run crypto-quant config show
Remove-Item Env:CRYPTO_QUANT_CONFIG
```

- A wrong name is an error. The program never falls back to the next place in the list.
- A relative name starts at the current folder. A leading `~` is your home folder.
- Relative paths **inside** the file, such as `paths.store`, start at the folder of the file, not at the current folder.
- `--config` belongs to the command: write it after `doctor`, not before. `crypto-quant --config study.toml doctor` ends with
  "No such option" and exit code 2.

The keys of the file are explained in the [configuration reference](configuration.md).

### Environment variables and .env

| Variable | Meaning today |
|---|---|
| `CRYPTO_QUANT_CONFIG` | path of the configuration file; read only from the real environment, never from `.env` |
| `CRYPTO_QUANT_LIVE_ACCOUNT` | reserved for live trading, which does not exist yet; it unlocks nothing; in `.env` it is ignored, with a warning |

A `.env` file is optional. It holds lines `NAME=value` and is read only from the folder of the configuration file. A variable
that is set in the real environment wins over the file.

**This version needs no key and no other variable.** Later milestones add keys such as `api_key_env` to the TOML file. They hold
the **name** of a variable. The secret itself goes into the environment or into `.env`, never into the TOML file and never into
a chat. No command prints the value of a variable.

### Exit codes

| Code | Meaning | Returned today by |
|---|---|---|
| 0 | done | every command |
| 1 | not done, or a problem found | `init`: you did not agree, or the input ended. `doctor`: a check of the machine found a problem. `providers test`: a check failed, or a provider could not be built. Any command: an unexpected error |
| 2 | wrong use | an unknown command or option; a group such as `crypto-quant config` without a command, which prints the help; `providers test`: no provider of that name |
| 3 | configuration | the file is missing, unreadable or wrong, or its `.env` cannot be read; `doctor` left the file wrong; `init`: the folder does not exist; `providers test NAME`: your file does not allow that provider |
| 5 | something is in the way | `init`: a file, folder or link is already at the path |

- Code 4 is reserved for planned commands. No command returns it today.
- `config diff` returns 0 also when it finds differences.
- `doctor` returns 0 also with a line `warn`. Only a line `problem` gives code 1.
- When uv itself cannot start the program, it returns its own code: 2 for a program that it does not find.

To see the code of the last command:

```bash
uv run crypto-quant doctor --check
echo $?
```

In PowerShell, write `$LASTEXITCODE` instead of `echo $?`.

### In a terminal and in a script

| | In a terminal | In a pipe, a script or CI |
|---|---|---|
| `init` | asks | asks too, and reads the answers from standard input; when the input ends, it writes nothing (exit code 1) |
| `doctor` with a wrong file | shows the change and asks | lists what it can repair, writes nothing (exit code 3) |
| `doctor` with a right file that lacks an optional table of the profile | offers to add it, switched off, and asks | lists it, writes nothing (exit code 0) |
| `config show`, `config diff`, `doctor` and the commands for providers, without a file | offer to run `init`, then go on | error, exit code 3 |
| tables | drawn with lines | Markdown |
| colour | yes | no |

"In a terminal" means that the input **and** the output are a terminal. The options `--json` and `--check` never ask, not
even in a terminal.

The offer for a missing file, in a terminal:

```bash
uv run crypto-quant config show
```

```
There is no file .../config.toml. Run `init` to write it now? [y/N]: n
error: no configuration file .../config.toml. Run `crypto-quant init` to write one.
```

The default of every yes-or-no question is "no".

Results, the reports of `doctor` and the notes of `init` go to standard output. Lines that start with `error:`, the messages about
wrong use and the warning about `CRYPTO_QUANT_LIVE_ACCOUNT` in `.env` go to standard error, so `2>/dev/null` hides them.

### JSON output

`config show`, `config diff`, `doctor` and the commands for providers have the option `--json`. They then print one JSON document to standard output, with
two spaces of indent and only ASCII characters.

| Command | Document |
|---|---|
| `config show --json` | `{"source": path, "values": {...}}` |
| `config diff --json` | `[{"key": ..., "yours": ..., "shipped": ...}]`; `null` for a key that one side does not have |
| `doctor --json` | `{"issues": [...], "findings": [...]}`; see [`doctor --json`](#doctor---json) |
| `providers list --json` | `{name: {"tables": [...], "enabled": true, "terms": ..., "network": false}}` |
| `providers test --json` | `{name: [{"name": check, "passed": true, "detail": ""}]}` |

**Look at the exit code before you read the document.** With exit code 3, `config show --json` and `config diff --json` print
no document: standard output is empty and the message is on standard error. `doctor --json` does print a document for a file that
is wrong, but not for one that is missing or unreadable, nor for a `.env` that it cannot read.

One value for a script, without other tools:

```bash
uv run crypto-quant config show --json |
  uv run python -c 'import json, sys; print(json.load(sys.stdin)["values"]["paths"]["store"])'
```

```
data/store
```

In PowerShell:

```powershell
$settings = uv run crypto-quant config show --json | ConvertFrom-Json
$settings.values.paths.store
```

### --version and --help

`--version` prints the version. `--help` prints the help of the program, of a group or of a command. Neither needs a
configuration file. The exit code is 0.

```bash
uv run crypto-quant --version
uv run crypto-quant --help
uv run crypto-quant config --help
uv run crypto-quant doctor --help
```

The help of `doctor`, shortened:

```
 Usage: crypto-quant doctor [OPTIONS]

 Repair the configuration file and check the machine. It shows the changes and
 asks before it writes.

...
| --config        <path>  Configuration file; without it CRYPTO_QUANT_CONFIG, |
|                         then ./config.toml.                                 |
| --check         <bool>  Change nothing; exit code 3 for a wrong file, 1 for |
|                         a problem of the machine.                           |
| --json          <bool>  Like --check, as one JSON document.                 |
...
```

`<bool>` marks a switch: write `--check`, without a value.

### init

Writes a first configuration file. It asks four questions, shows the file, and writes it only after you type `y`.

| Option | Meaning |
|---|---|
| `--config PATH` | where to write; without it `CRYPTO_QUANT_CONFIG`, then `./config.toml` |
| `--defaults` | ask nothing; see [`init --defaults`](#init---defaults) |
| `--help` | show the help |

```bash
uv run crypto-quant init
```

```
file: .../config.toml
study and paper write the same file in this version: mode = "paper".
What do you want to do (study, paper or live) [paper]:
Folder of the stored data; a relative path starts at the folder of this file [data/store]:
Where arrays are computed: cpu or cuda (NVIDIA GPU) [cpu]:
Number of parallel workers; the results do not depend on it [1]:
Binance is on in this file. Using its data means accepting its terms; read them:
  https://bin.bnbstatic.com/static/cms/cg08ou2ak0tn7mcplvfg/file/357e770240217327e18cb0709bffb5012253c00efaa7b52eb96add4d2fdb99c9.pdf
  https://github.com/binance/binance-public-data/blob/master/TERMS_AND_CONDITIONS.md
Deribit is off. To use it, read its terms and type the date in [providers.deribit] yourself:
  https://support.deribit.com/hc/en-us/articles/25944532191645-Deribit-Exchange-Membership-Terms-Deribit-FZE
the file:
# crypto-quant, profile paper-free: paper trading with free data, no key and no account.
...
Write this file? [y/N]: y
written: .../config.toml
next: crypto-quant doctor
```

- An empty answer takes the value in square brackets.
- A wrong answer is explained and asked again. For the workers, `x` gives
  `compute.n_jobs must be a whole number of at least 1.`
- `live` is explained and not accepted: this version cannot send any order.
- With the answer `cuda`, the last lines name the extra to install:
  ``this setup needs the extra gpu: in the source checkout, run `uv sync --inexact --extra gpu` ``.
- Before it writes, `init` shows the addresses of the terms of Binance, whose public data the file switches on. To use it is to
  accept them. It shows the address of the terms of Deribit too, which ships off: only you type the date.
- It never overwrites a file and creates no folder. The folder of the data is not created either.
- With `n`, with Ctrl+C or when the input ends, it says `nothing was written`.

Write to another file. The last line then names that file:

```bash
uv run crypto-quant init --config study.toml
```

The answers can come from a pipe, one line for each question:

```bash
printf 'study\nother/store\ncpu\n4\ny\n' | uv run crypto-quant init --config piped.toml
```

Prefer `init --defaults` in a script: the questions will change when later milestones add some.

From the code, not shown here because no key of this version names a variable: when the new file names variables and there is no
`.env` beside it, `init` offers to create one with empty names. You type the values yourself.

**Exit codes:** 0 written; 1 nothing was written; 3 the folder does not exist or the file cannot be written; 5 something is
already there.

### init --defaults

Writes the shipped profile `paper-free.toml` and asks nothing, not even in a terminal. Everything else is as for `init`.

```bash
uv run crypto-quant init --defaults
```

```
file: .../config.toml
Binance is on in this file. Using its data means accepting its terms; read them:
  https://bin.bnbstatic.com/static/cms/cg08ou2ak0tn7mcplvfg/file/357e770240217327e18cb0709bffb5012253c00efaa7b52eb96add4d2fdb99c9.pdf
  https://github.com/binance/binance-public-data/blob/master/TERMS_AND_CONDITIONS.md
Deribit is off. To use it, read its terms and type the date in [providers.deribit] yourself:
  https://support.deribit.com/hc/en-us/articles/25944532191645-Deribit-Exchange-Membership-Terms-Deribit-FZE
written: .../config.toml
next: crypto-quant doctor
```

A second call changes nothing and returns exit code 5:

```
error: there is already a file at .../config.toml; init never overwrites. `crypto-quant doctor` checks and repairs a configuration file that is there.
```

For a folder that does not exist, the exit code is 3:

```bash
uv run crypto-quant init --defaults --config nofolder/config.toml
```

```
error: there is no folder .../nofolder; init creates none. Create it first.
```

### config show

Shows every value of your file, and between which numbers it must lie. The file must be valid.

| Option | Meaning |
|---|---|
| `--config PATH` | the file to read; without it `CRYPTO_QUANT_CONFIG`, then `./config.toml` |
| `--json` | print one JSON document |
| `--help` | show the help |

```bash
uv run crypto-quant config show
```

```
file: .../config.toml

| key                            | value        | bound                    |
|--------------------------------|--------------|--------------------------|
| config_version                 | 1            |                          |
| mode                           | "paper"      |                          |
| paths.store                    | "data/store" |                          |
| paths.extra_stores             | []           |                          |
| compute.device                 | "cpu"        |                          |
| compute.n_jobs                 | 1            | at least 1               |
| compute.seed                   | 20260101     | at least 0               |
| http.requests_per_second       | 5            | at least 0.1, at most 20 |
| http.connect_timeout_s         | 5            | at least 1, at most 60   |
| http.read_timeout_s            | 60           | at least 1, at most 300  |
| http.request_max_s             | 300          | at most 3600             |
| http.max_body_mb               | 256          | at least 1, at most 2048 |
| http.retries                   | 3            | at least 0, at most 10   |
| http.backoff_s                 | 1            | at least 0.1, at most 60 |
| http.rate_limit_wait_s         | 10           | at least 1, at most 600  |
| http.rate_limit_tries          | 5            | at least 1, at most 10   |
| http.max_wait_s                | 120          | at least 1, at most 3600 |
| http.max_hold_s                | 86400        | at most 604800           |
| http.clock_warn_s              | 60           | at least 1, at most 3600 |
| providers.binance.enabled      | true         |                          |
| providers.deribit.enabled      | false        |                          |
| providers.deribit.accept_terms | ""           |                          |
```

```bash
uv run crypto-quant config show --json
```

```json
{
  "source": ".../config.toml",
  "values": {
    "config_version": 1,
    "mode": "paper",
    "paths": {
      "store": "data/store",
      "extra_stores": []
    },
    "compute": {
      "device": "cpu",
      "n_jobs": 1,
      "seed": 20260101
    },
    "http": {
      "requests_per_second": 5,
      "connect_timeout_s": 5,
      "read_timeout_s": 60,
      "request_max_s": 300,
      "max_body_mb": 256,
      "retries": 3,
      "backoff_s": 1,
      "rate_limit_wait_s": 10,
      "rate_limit_tries": 5,
      "max_wait_s": 120,
      "max_hold_s": 86400,
      "clock_warn_s": 60
    },
    "providers": {
      "binance": {
        "enabled": true
      },
      "deribit": {
        "enabled": false,
        "accept_terms": ""
      }
    }
  }
}
```

The column `bound` is empty for a key that takes no number or any number. A rule between two keys, such as `http.request_max_s` above
`http.read_timeout_s`, is not in it: the comments of the file and the [configuration reference](configuration.md) say it. The keys of an
installed plugin show their bounds too. `--json` has no bounds.

The values are those of the TOML file. Variables of the environment and of `.env` are not shown.

**Exit codes:** 0 shown; 3 the file is missing, unreadable or wrong.

### config diff

Shows only the keys whose value differs from the shipped profile. It has the same options as `config show`.

Here `study.toml` has another folder for the data and two workers:

```bash
uv run crypto-quant config diff --config study.toml
uv run crypto-quant config diff --config study.toml --json
```

```
| key            | yours      | shipped      |
|----------------|------------|--------------|
| paths.store    | "my-store" | "data/store" |
| compute.n_jobs | 2          | 1            |
```

```json
[
  {
    "key": "paths.store",
    "yours": "my-store",
    "shipped": "data/store"
  },
  {
    "key": "compute.n_jobs",
    "yours": 2,
    "shipped": 1
  }
]
```

Without a difference it prints `no differences from the shipped profile`, or `[]` with `--json`.

**Exit codes:** 0, with or without differences; 3 the file is missing, unreadable or wrong. A script that has to know whether
there are differences compares the document:

```bash
if [ "$(uv run crypto-quant config diff --json)" = "[]" ]; then
  echo "the file holds the shipped values"
fi
```

### config profile

Prints the shipped profile, with its comments. It reads no configuration file, so it works before `init`. Its only option is
`--help`.

```bash
uv run crypto-quant config profile
```

```toml
# crypto-quant, profile paper-free: paper trading with free data, no key and no account.
# Every value here is a default you may change. A missing key and an unknown key are errors.
config_version = 1
mode = "paper"                          # paper | demo | live
...
```

The [quickstart](quickstart.md#step-2-look-at-the-file) shows the whole file. `demo` and `live` in the comment are for later versions: today only `mode = "paper"` is accepted.

**Exit code:** 0.

### doctor

Does two things, in this order:

1. It repairs the configuration file. It lists the changes, shows them as a difference, and asks before it writes.
2. When the file is valid, it checks the machine.

A table `[providers.<name>]` of an installed [provider plugin](sdk.md#crypto_quantprovidersregistry) is checked like the others, so
`doctor` loads the code of a plugin that the file names. It has no value of its own for a key of a plugin: a missing one is yours
to add.

A plugin that is installed but cannot be used (it cannot be loaded, or it is broken) leaves the file valid. `doctor` leaves its table
exactly as it is, and the checks of the machine say in a line `warn  providers.<name>` why. Every other command works; only the use
of that provider is refused.

| Option | Meaning |
|---|---|
| `--config PATH` | the file to repair; without it `CRYPTO_QUANT_CONFIG`, then `./config.toml` |
| `--check` | change nothing and ask nothing; see [`doctor --check`](#doctor---check) |
| `--json` | like `--check`, as one JSON document; see [`doctor --json`](#doctor---json) |
| `--help` | show the help |

With a valid file:

```bash
uv run crypto-quant doctor
```

```
file: .../config.toml
nothing to repair
checks of the machine:
  ok       compute: device cpu works
  ok       store: paths.store can be written
  ok       disk: ... GB free for paths.store
  ok       git: not in a git repository
```

With `sede` in place of `seed`, in a terminal:

```
file: .../config.toml
doctor can repair:
  line 13: renamed sede to seed
--- .../config.toml
+++ repaired
@@ -10,7 +10,7 @@
 [compute]
 device = "cpu"                          # cpu | cuda
 n_jobs = 1
-sede = 20260101
+seed = 20260101
 
 [http]                                  # every request that we send ourselves; a venue that allows less gets less
 requests_per_second = 5                 # to one provider; 0.1 to 20
Write these changes? [y/N]: y
written; the old file is .../config.toml.bak-20261224-215128
the file and its backup take the access rights of the folder, not those of the old file
checks of the machine:
...
```

The line about access rights appears only on Windows. The time in the name of the backup is UTC. `doctor` never deletes a
backup.

**What it repairs:** a misspelled key with one clear match; a number in quotes; a missing key or table, with the value of the
profile. Comments and order stay.

**What it offers:** an optional table of the profile that your file lacks, such as `[providers.<name>]`, with `enabled = false`.
A file without it is valid: when nothing else is wrong, a no, `--check` or a script leaves the exit code 0.

**What it leaves to you**, under `you have to decide:`: a name that it does not know, a value that is not allowed, and the key
`mode`, whose value it never changes. It cannot repair a file that is not valid TOML.

**What it checks on the machine:**

| Name | Question | Bad result |
|---|---|---|
| `compute` | does the device of `compute.device` work? | `problem` |
| `store` | can a file be written where `paths.store` is or will be? | `problem` |
| `disk` | is there at least 5 GB free there? | `warn` |
| `git` | does git track the configuration file or the `.env` beside it? | `problem`; `warn` when git gives no answer |
| `.env` (not on Windows) | can other users read the file? | `warn` |
| name of a variable | is each variable set that the file names? No key of this version names one | `problem` |

The last two rows come from the code: they were not run for this guide.

The check writes one small temporary file for `store` and removes it at once. It creates no folder and uses no network.

**Exit codes:** 0 no problem; 1 a check of the machine found a problem; 3 the file is missing, or is still wrong because you
said no, did not answer, or have to decide something. With code 3, the checks of the machine are skipped.

### doctor --check

The same report without a repair: it changes nothing and asks nothing. This is the form for scripts and CI.

```bash
uv run crypto-quant doctor --check
uv run crypto-quant doctor --check --config study.toml
```

With a valid file, the output is that of `doctor`. With the misspelled key, it says what `doctor` would do and returns exit
code 3:

```
file: .../config.toml
doctor can repair:
  line 13: renamed sede to seed
the checks of the machine are skipped: they need a valid file
```

With `device = "cuda"` and no GPU library, the file is valid and the machine has a problem. The exit code is 1:

```
file: .../config.toml
nothing to repair
checks of the machine:
  problem  compute: device 'cuda' needs CuPy, which is not installed: in the source checkout, run `uv sync --inexact --extra gpu`
  ok       store: paths.store can be written
  ok       disk: ... GB free for paths.store
  ok       git: not in a git repository
```

**Exit codes:** 0 no problem; 1 a problem of the machine; 3 a file that is wrong, also when `doctor` could repair it.

### doctor --json

Like `doctor --check`, as one JSON document. You may write `--check` too; it changes nothing.

```bash
uv run crypto-quant doctor --json
```

```json
{
  "issues": [],
  "findings": [
    {
      "name": "compute",
      "status": "ok",
      "detail": "device cpu works"
    },
    ...
  ]
}
```

With the misspelled key:

```json
{
  "issues": [
    ...
    {
      "code": "unknown_key",
      "path": "compute.sede",
      "line": 13,
      "message": "compute.sede is not a known key. Did you mean seed? Write that name instead, or remove the line.",
      "suggestion": "seed"
    }
  ],
  "findings": []
}
```

- `issues` says what is wrong with the file. `line` and `suggestion` can be `null`. `code` is one of `syntax`, `missing_key`,
  `missing_table`, `unknown_key`, `unknown_table`, `wrong_type`, `bad_value`, `unset`, `old_version` and `new_version`.
- `findings` are the checks of the machine. `status` is `ok`, `warn` or `problem`. The list is empty when the file is wrong.
- It lists the issues, not the repairs: `doctor --check` says which ones `doctor` can repair.

Print only the problems of the machine:

```bash
uv run crypto-quant doctor --json > report.json || true
uv run python -c 'import json, sys; [print(f["name"], f["detail"]) for f in json.load(sys.stdin)["findings"] if f["status"] == "problem"]' < report.json
```

**Exit codes:** those of `doctor --check`. A missing or unreadable file gives code 3, a message on standard error, and no
document.

### providers list

Lists the data providers: the built-in ones and those of the installed [plugins](sdk.md#crypto_quantprovidersregistry). It loads a
plugin to read what it says about itself, and it builds no provider.

| Option | Meaning |
|---|---|
| `--config PATH` | the configuration file |
| `--json` | print one JSON document |
| `--help` | show the help |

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

- `enabled`: `yes` for a provider that needs no table, or whose table says `enabled = true`.
- `terms`: `not needed`, `accepted` or `not accepted`. A provider is allowed when it is enabled and its terms are not
  `not accepted`. Only you write the date in `accept_terms`.
- `network`: whether it uses the network.
- `synthetic` is an invented market. It needs no network and no table in your file.
- `binance` gives the public instruments and status of Binance, without a key. The shipped file switches it on.
- `deribit` gives option chains and option trades, without a key. It ships off: read its terms, then write `enabled = true` and the
  date in `accept_terms` yourself.
- A broken plugin is listed with `enabled` `no`, and standard error says why, also when your file names it. The others are not affected. When nothing is known of
  it, its terms count as `not accepted` and it counts as using the network.

```bash
uv run crypto-quant providers list --json
```

```
{
  "synthetic": {
    "tables": [
      "instruments",
      "bars",
      "funding",
      "open_interest",
      "option_quotes",
      "trades",
      "series",
      "venue_status"
    ],
    "enabled": true,
    "terms": "not needed",
    "network": false
  },
  "binance": {
    "tables": [
      "instruments",
      "venue_status"
    ],
    "enabled": true,
    "terms": "not needed",
    "network": true
  },
  "deribit": {
    "tables": [
      "option_quotes",
      "trades"
    ],
    "enabled": false,
    "terms": "not accepted",
    "network": true
  }
}
```

**Exit codes:** 0 done; 3 the configuration file is missing or wrong.

### providers test

Runs the [contract checks](sdk.md#crypto_quanttestingdata) that every data provider has to pass. Without a name it tests each
provider that your file allows, and names the others with the reason. With the shipped file that includes `binance`, which is
asked over the network.

| Option | Meaning |
|---|---|
| `--config PATH` | the configuration file |
| `--json` | print one JSON document |
| `--help` | show the help |

```bash
uv run crypto-quant providers test synthetic
```

```
  ok       instruments.schema
  ok       instruments.has_rows
  ok       instruments.order_of_times
  ok       instruments.gap_is_reported
  ok       instruments.source_named
  ok       bars.schema
  ok       bars.has_rows
  ok       bars.as_asked
  ok       bars.order_of_times
  ok       bars.inside_window
  ok       bars.split_equals_whole
  ok       bars.gap_is_reported
  ok       bars.source_named
  ok       bars.empty_is_not_an_error
  ok       bars.naive_time_refused
  ok       funding.schema
  ok       funding.has_rows
  ok       funding.as_asked
  ok       funding.order_of_times
  ok       funding.inside_window
  ok       funding.split_equals_whole
  ok       funding.gap_is_reported
  ok       funding.source_named
  ok       funding.empty_is_not_an_error
  ok       funding.naive_time_refused
  ok       open_interest.schema
  ok       open_interest.has_rows
  ok       open_interest.as_asked
  ok       open_interest.order_of_times
  ok       open_interest.inside_window
  ok       open_interest.split_equals_whole
  ok       open_interest.gap_is_reported
  ok       open_interest.source_named
  ok       open_interest.empty_is_not_an_error
  ok       open_interest.naive_time_refused
  ok       trades.schema
  ok       trades.has_rows
  ok       trades.as_asked
  ok       trades.order_of_times
  ok       trades.inside_window
  ok       trades.split_equals_whole
  ok       trades.source_named
  ok       trades.empty_is_not_an_error
  ok       trades.naive_time_refused
  ok       option_quotes.schema
  ok       option_quotes.has_rows
  ok       option_quotes.order_of_times
  ok       option_quotes.gap_is_reported
  ok       option_quotes.source_named
  ok       series.schema
  ok       series.has_rows
  ok       series.as_asked
  ok       series.order_of_times
  ok       series.inside_window
  ok       series.split_equals_whole
  ok       series.source_named
  ok       series.empty_is_not_an_error
  ok       series.naive_time_refused
  ok       venue_status.schema
  ok       venue_status.has_rows
  ok       venue_status.order_of_times
  ok       venue_status.gap_is_reported
  ok       venue_status.source_named
  ok       source.licence_record
synthetic: all 64 checks passed
```

- A check is named `<table>.<check>`. A line `problem` says what was asked, what was found and what is expected.
- A provider that cannot be built fails with the check `source.build`, and the run goes on.
- A table that the entry of a provider declares and no check asked for, such as `bars` when its probe has no instrument, fails with
  the check `source.tables`.
- The text of an error of a provider is shown without the user, password, query and fragment of its URLs, and with `***` for each
  value of `.env`, of each variable that the provider asked for and of each variable with the name of a secret
  ([the rules and their limits](sdk.md#crypto_quanttesting)). Of a long text the first 4,000 characters are shown.
- A provider that uses the network is asked over the network, and the output says so before the first request; a provider that cannot be built is not announced. With `--json` these notes, and the providers
  that were left out, go to standard error, so that standard output holds one JSON document and nothing else.

A name that no provider has:

```bash
uv run crypto-quant providers test binanse
```

```
error: there is no provider 'binanse'; known: binance, deribit, synthetic.
```

**Exit codes:** 0 every check passed; 1 a check failed or a provider could not be built; 2 no provider of that name; 3 the
configuration file is missing or wrong, or it does not allow the provider that you name.

### test providers

The same command as `providers test`, under the group `test`, with the same options as `providers test`.

```bash
uv run crypto-quant test providers synthetic --json
```

**Exit codes:** 0 every check passed; 1 a check failed or a provider could not be built; 2 no provider of that name; 3 the
configuration file is missing or wrong, or it does not allow the provider that you name.

### Common problems

Each message below was produced by this version. `config show` and `config diff` print them for every wrong file, between two lines:
`error: .../config.toml is not a valid configuration:` and ``Run `crypto-quant doctor` to repair the file.`` `doctor` prints them only
for what it cannot repair, sometimes with other advice; for the rest it says what it would change.

#### The file is missing

```
error: no configuration file .../config.toml. Run `crypto-quant init` to write one.
```

You are in another folder, or there is no file yet. Go to the folder, name the file with `--config`, or run `init`. When the name
came from the variable, the message says so:

```
error: CRYPTO_QUANT_CONFIG names .../nope.toml, which is not a file. Run `crypto-quant init` to write one.
```

#### A misspelled key

```toml
sede = 20260101
```

```
  line 10: compute.seed is missing. Add a line `seed = ...` in the table [compute]; the value is a whole number of at least 0.
  line 13: compute.sede is not a known key. Did you mean seed? Write that name instead, or remove the line.
```

One mistake gives two lines: the right name is missing, and the wrong one is not known. `doctor` renames the key.

A misspelled table, such as `[compue]`, is left to you. `config show` and `config diff` print:

```
  line 10: [compue] is not a known table. Did you mean compute? Write that name instead, or remove the table.
  The table [compute] is missing. Add the line [compute] and below it the keys: device, n_jobs, seed.
```

Do not add a second table: correct the name. `doctor` says so:

```
file: .../config.toml
you have to decide:
  line 10: [compue] is not a known table. Did you mean compute? Write that name instead, or remove the table.
  [compute] is missing, and [compue] looks like a misspelling of it: correct that name instead of adding another one.
the checks of the machine are skipped: they need a valid file
```

#### A value of the wrong type

```toml
n_jobs = "4"
```

```
  line 12: compute.n_jobs has the wrong type. Write a whole number of at least 1.
```

`doctor` takes the quotes away. It cannot repair `n_jobs = "many"`, because it does not guess a number.

#### A value that is not allowed

```toml
device = "gpu"
n_jobs = 0
```

```
  line 11: compute.device must be one of "cpu" or "cuda".
  line 12: compute.n_jobs must be a whole number of at least 1.
```

With `mode = "live"`:

```
  line 4: mode: "demo" and "live" are not available in this version. Write mode = "paper".
```

`doctor` never changes `mode`, and says it:

```
file: .../config.toml
you have to decide:
  line 4: mode: "demo" and "live" are not available in this version. Write mode = "paper". This key is protected: doctor never changes it, the choice is yours.
the checks of the machine are skipped: they need a valid file
```

#### An unknown key or table

```toml
colour = "blue"

[broker]
name = "x"
```

```
  line 16: [broker] is not a known table. Remove the table, or check how the name is spelled.
  line 14: compute.colour is not a known key. Remove the line, or check how the name is spelled.
```

A key of a planned version is unknown too. Take keys only from the [configuration reference](configuration.md) or from
`config profile`, never from the design.

#### A missing key

```
  line 10: compute.seed is missing. Add a line `seed = ...` in the table [compute]; the value is a whole number of at least 0.
```

`doctor` adds the key with the value of the profile. The line in the message is that of the table.

#### A Windows path in double quotes

```toml
store = "D:\data"
```

```
  line 7: Not valid TOML: check the quotes, the brackets and the value. In double quotes a backslash starts a special character: write a Windows path in single quotes, such as 'D:\data', or with forward slashes.
```

`doctor` cannot repair a file that is not valid TOML. Correct the line yourself.

#### A file of another version

```
  line 3: config_version is 2 and this release reads 1. Update the package: this release cannot read a newer file.
```

#### A .env file that cannot be read

```
error: .../.env is not a UTF-8 text. Save it as UTF-8 (`>` in Windows PowerShell writes UTF-16).
```

#### Git tracks the configuration file

```
  problem  git: git tracks "config.toml": in the folder of the configuration file, run `git rm --cached -- "config.toml"` and add it to .gitignore. What was committed stays in the history: replace every key that was in it.
```

In the checkout of this package, git already ignores `config.toml`, its backups and `.env`. A file with another name, such as
`study.toml`, is not ignored.

#### The program is not found

```
error: Failed to spawn: `crypto-quant`
  Caused by: program not found
```

This message comes from uv: you are outside the checkout. See [From another folder](#from-another-folder).

### Use in a shell script

Save this as `check.sh`. It stops a script when the file or the machine is not ready:

```bash
#!/usr/bin/env bash
CHECKOUT=/path/to/crypto_quant
code=0
uv run --project "$CHECKOUT" crypto-quant doctor --check || code=$?
case "$code" in
  0) echo "ready" ;;
  1) echo "the machine has a problem" ;;
  3) echo "the file is wrong or missing" ;;
  *) echo "unexpected exit code $code" ;;
esac
exit "$code"
```

- Use `doctor --check` or `doctor --json`, not plain `doctor`. Plain `doctor` asks when the script runs in a terminal.
- `|| code=$?` keeps the exit code also under `set -e`.
- A timer or a service often starts in another folder. [`--project`](#from-another-folder) names the checkout. Name the file too, with
  `--config` or `CRYPTO_QUANT_CONFIG`.

The same in PowerShell:

```powershell
$CHECKOUT = 'C:\path\to\crypto_quant'
uv run --project $CHECKOUT crypto-quant doctor --check
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
```

### Use in CI

Run these lines in the checkout, after `uv sync`. They need no key and ask nothing:

```bash
set -euo pipefail
export CRYPTO_QUANT_CONFIG=ci.toml
uv run crypto-quant init --defaults
uv run crypto-quant doctor --check
```

- A new CI machine has no `ci.toml`. Where the folder is kept between runs, `init` ends the job with exit code 5: write
  `[ -e ci.toml ] || uv run crypto-quant init --defaults` instead.
- To check a file that is part of your own repository, leave `init` out and name the file. `doctor` reports a tracked
  configuration file as a problem of the machine, exit code 1. Use `config show` when you want to check only the file:

```bash
uv run crypto-quant config show --config study.toml > /dev/null
```

## Planned

**Nothing below can be run today.** It is the plan of design
[13.4](superpowers/specs/2026-12-24-crypto-quant-design.md#134-command-line). Names and options can still change. The
[roadmap](roadmap.md) gives the state of each milestone; there are no dates.

Where a command stands without arguments, the design does not name them yet.

**Common options**, on the commands where they make sense: `--config`, `--dry-run`, `--resume` and `--json`.

**Exit codes** will be the same for all commands: 0 done, 1 failed, 2 wrong use, 3 configuration, 4 done with gaps, 5 refused by
a guard. "Done with gaps" means that a part of the data could not be read: the run went on and reported it.

**The commands of today will grow.** Each milestone adds its tables to the configuration file. `init` will then ask about sources,
venues, limits and alerts, and `doctor` will bring an older file up to date. `doctor` will also check the access to each source
(M0c) and the clock (M4). No command will ever accept terms, choose a limit or switch on live trading for you.

### M0c: recorder and first real data

| Command | What it will do |
|---|---|
| `record` | take one snapshot of each item of `[recorder]` that is due, store it, and end; a timer calls it every hour |
| `schedule [--kind ...]` | print the timer for `systemd`, `cron` or `windows`; it installs nothing |
| `data fetch` | download the past of one table |
| `data status` | show rows, first and last day, bytes and unreadable files of each table |
| `data gaps` | list what is missing, with the reason |
| `data licences` | list what you must delete when an account is closed |

Options of `data fetch`: `--source`, `--table`, `--start`; `--resume` continues an earlier start; `--dry-run` prints the missing
days and asks for nothing.

```text
planned: M0c - not available yet
crypto-quant record
crypto-quant schedule --kind systemd
crypto-quant data fetch --source deribit --table trades --start 2025-01-01 --dry-run
crypto-quant data fetch --source deribit --table trades --start 2025-01-01
crypto-quant data fetch --source deribit --table trades --start 2025-01-01 --resume
crypto-quant data status
crypto-quant data gaps --json
crypto-quant data licences
```

- The recorder has no item in the shipped file: you choose them.
- [Deribit](quickstart.md#deribit) stays off until **you** accept its terms.
- `data fetch` first loads one week, prints the expected size, and refuses (exit code 5) when the disk would become too full.
- Exit codes of `record` in the plan: 0 all due items done, 4 some failed or were missed, 1 nothing done or no room on the disk,
  3 configuration.

More: [design 7.3](superpowers/specs/2026-12-24-crypto-quant-design.md#73-recorder).

### M1: free market data

M1 brings no new command. The `providers` and `data` commands will cover the other free sources, such as Bybit, the ECB and the
US Treasury.

`data fetch --for` will load what one published notebook needs. The plans tie it to the first published notebook, which the
design puts in M1.

```text
planned: M1 - not available yet
crypto-quant data fetch --for nb-02
```

### M2: backtests and validation

| Command | What it will do |
|---|---|
| `backtest` | run a strategy on the fast engine, which works on whole tables; it has no stops |
| `simulate` | run it on the event engine of NautilusTrader, with simulated stops |
| `sweep` | the design does not describe it yet |
| `validate` | test a result: deflated Sharpe ratio, reality check, probability of overfitting, walk-forward and others |

```text
planned: M2 - not available yet
crypto-quant backtest
crypto-quant simulate
crypto-quant sweep
crypto-quant validate
```

The results will show costs, an interval and the number of trials. A backtest is no promise of a profit.

### M3a: studies and pipelines

| Command | What it will do |
|---|---|
| `trend` | measure trend over 14 to 112 days, beside a hold of equal volatility |
| `carry [--forecast]` | measure funding and basis on the capital of both legs; `--forecast` adds the funding forecast |
| `vol [--target]` | forecast volatility; `--target` adds volatility targeting |
| `risk` | measure tail risk and test the estimates |
| `strategy new` | write a small strategy with its test |
| `strategy list` | the design gives only the name |
| `strategy check` | test a strategy for look-ahead and for hidden state |
| `test strategy NAME`, `test pipeline NAME` | tests for users, for one strategy or one pipeline; not described further |
| `run NAME` | run the pipeline `[pipelines.NAME]` of the file, step by step; `--resume` goes on after the last finished step |
| `status` | belongs to the pipelines; the design does not say what it prints |

```text
planned: M3a - not available yet
crypto-quant trend
crypto-quant carry --forecast
crypto-quant vol --target
crypto-quant risk
crypto-quant strategy new
crypto-quant strategy list
crypto-quant strategy check
crypto-quant test strategy trend
crypto-quant test pipeline daily
crypto-quant run daily
crypto-quant run daily --resume
crypto-quant status
```

No step of a pipeline can switch on live trading. The studies are measurements, not advice: the
[design](superpowers/specs/2026-12-24-crypto-quant-design.md#9-research-services-in-v1) says how to read each one, also where the
effect is weak.

### M4: paper trading

Paper trading uses live public data and simulated fills. It reads no key. A run is a table `[runs.NAME]` of the file: one
strategy, one venue, one account.

| Command | What it will do |
|---|---|
| `paper` | paper trading; the design does not yet say how it differs from `trade run NAME` with `mode = "paper"` |
| `trade plan` | show the orders that would be sent |
| `trade run NAME` | start a run, in the mode of the file |
| `trade stop NAME` | stop one run: cancel its entries, keep positions and their stops |
| `trade status` | show the state of the runs, also holdings that are too small for a stop |
| `trade reconcile` | ask the venue again and list each order without a final answer, with the evidence |
| `trade reconcile --close ID` | record your decision that such an order is dead; it never records a fill |
| `trade reconcile --accept-opening` | accept the balances found at the first connection |
| `trade halt` | stop every run of the machine: cancel entries, keep positions and stops |
| `trade halt --flatten` | also close the positions at exchanges, after a typed confirmation; coins in a wallet are only listed |
| `trade halt --run NAME` | with `--flatten`: only for one run |
| `trade resume NAME` | let one stopped run go on |
| `trade resume NAME --instrument ID` | allow entries again in one instrument whose stop was hit |
| `trade resume --all` | end a halt of the whole machine, after a typed confirmation |
| `test alerts` | send a test message to your alert channels; it asks first |
| `records export --month YYYY-MM` | write the fills, fees and values of one month for your own records; it computes no tax |

```text
planned: M4 - not available yet
crypto-quant paper
crypto-quant trade plan
crypto-quant trade run trend
crypto-quant trade status
crypto-quant trade stop trend
crypto-quant trade reconcile
crypto-quant trade reconcile --close <client_id>
crypto-quant trade halt
crypto-quant trade halt --flatten --run trend
crypto-quant trade resume trend
crypto-quant trade resume trend --instrument binance:spot:BTCUSDT
crypto-quant trade resume --all
crypto-quant test alerts
crypto-quant records export --month 2027-01
```

**Real orders are impossible today, and M4 does not unlock them.** `trade run NAME --live` is in the design, but it stays locked: the
[roadmap](roadmap.md) says until when, and design [11.3](superpowers/specs/2026-12-24-crypto-quant-design.md#113-safety-layer) lists
the conditions. A stop is not a guaranteed price.

### M3b: index, factors, portfolio and API

| Command | What it will do |
|---|---|
| `index` | build an index from rules in a TOML file |
| `factors` | sort coins by a property and measure the spread, over many designs |
| `portfolio` | weights by inverse volatility, equal risk or HRP, with bands without trading |
| `serve` | start the HTTP API on `127.0.0.1:8766`: research and read-only data, with no route for orders |

```text
planned: M3b - not available yet
crypto-quant index
crypto-quant factors
crypto-quant portfolio
crypto-quant serve
```

### M5a: exchanges in their demo systems

| Command | What it will do |
|---|---|
| `test execution VENUE` | run the full life of an order in the demo system of a venue, and record that it passed; it never works on a real account |

With `mode = "demo"`, `trade run NAME` will send orders to the demo system of the exchange. You create the
[demo account and its keys](quickstart.md#exchanges-in-demo).

```text
planned: M5a - not available yet
crypto-quant test execution binance
crypto-quant test execution okx
```

### M5b: swaps from your own wallet

Swaps from your own MetaMask wallet through KyberSwap, on Base and Polygon.

| Command | What it will do |
|---|---|
| `wallet quote` | the design gives only the name |
| `wallet swap` | run a swap through all checks; `--live` is one of the conditions for a real one |
| `wallet allowance` | about the amount of a token that the KyberSwap contract may spend; not described further |
| `wallet allowance --acknowledge ID` | record that you know about an approval without a final answer; it needs a terminal and the typed id |
| `wallet revoke` | take an approval back; not described further |

```text
planned: M5b - not available yet
crypto-quant wallet quote
crypto-quant wallet swap
crypto-quant wallet swap --live
crypto-quant wallet allowance
crypto-quant wallet allowance --acknowledge <client_id>
crypto-quant wallet revoke
```

- Every approval and every swap needs your own click in MetaMask. The package never holds a key. Never type or share your seed
  phrase.
- [KyberSwap](quickstart.md#kyberswap) is off by default: its terms contradict each other. Only you can read them and decide.
- A coin that you buy with a swap has no stop.

### Without a milestone, and later

The design lists these commands and gives them no milestone:

| Command | What it will do |
|---|---|
| `report` | a step of the pipeline `daily` in the design; not described further |
| `notebook run` | run a notebook; not described further |
| `test self` | listed under the tests for users; not described further |

```text
planned: milestone not set - not available yet
crypto-quant report
crypto-quant notebook run
crypto-quant test self
```

`record --stream`, which keeps a connection open to record liquidations, is planned for M8.

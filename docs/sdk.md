# Python SDK guide

Every service of the Python package `crypto_quant`: those that exist, each with an example, and those that are planned. The guide has
two parts:

- [Works today](#works-today): what you can import and run now. Every example of this part was run, and the output is real.
- [Planned](#planned): what later milestones will add. Nothing of that part can be run or imported yet.

Other guides: [the quickstart](quickstart.md), with the installation, the first configuration and the accounts;
[every command](cli.md); [every configuration key](configuration.md).

**How to read the examples**

- A `python` block runs today, unless its first line starts with `# planned:`. An `assert` line holds what is true; a comment after
  a `print` holds the output.
- A `text` block that starts with `planned:` cannot be run yet.

## Start

The package runs from a source checkout: see [Install](quickstart.md#install).

Save this as `first.py` in the checkout:

```python
from crypto_quant.config.loader import parse_text, profile_text

shipped = parse_text(profile_text())  # the profile that ships with the package
print(shipped["mode"])  # paper
```

Run it with the Python of the checkout:

```bash
uv run python first.py
```

To run a script from another folder, [name the checkout](cli.md#from-another-folder): `uv run --project <checkout> python first.py`.

### The import

`import crypto_quant` gives the function `load_settings`, the class `Settings` and the error classes. Import everything else from
its own module, as the examples do. The import reads no configuration, no environment variable and no network, and it does not
load the GPU library. A name that is not in the `__all__` of its module is private and can change without notice.

### Results

- A result is a new value. A function never changes the table or the text that you pass to it.
- The dataclasses are frozen: assigning to a field is an error. Use `dataclasses.replace` to get a changed copy.
- A table is a pandas `DataFrame`. Money and sizes in a specification are `Decimal`, never `float`.
- Every stamp has a time zone and is held in UTC. A stamp without a zone is an error, not a guess.
- A function that needs the time takes it as an argument, so that you can test it with a fixed time.
- Warnings go to the standard `logging` module, under names that start with `crypto_quant`.

### Errors

Every error that the package raises on purpose derives from `CryptoQuantError`. Catch that class to catch them all, or one of
its [subclasses](#crypto_quanterrors). Python errors such as `TypeError` mean that a call was wrong.

```python
from crypto_quant import BackendError, CryptoQuantError
from crypto_quant.backend import array_module

try:
    array_module("tpu")
except CryptoQuantError as error:
    caught = error

assert isinstance(caught, BackendError)
assert str(caught) == "unknown device 'tpu'; expected one of cpu, cuda"
```

Missing market data is not an error. A provider returns the rows that it has, and a list of [gaps](#crypto_quantmodels).

## Contents

| Service | Module | State |
|---|---|---|
| [Package](#crypto_quant): load the settings, catch errors | `crypto_quant` | works today |
| [Errors](#crypto_quanterrors) | `errors` | works today |
| [Settings](#crypto_quantconfigloader): find, read and check the TOML file | `config.loader` | works today |
| [Secrets](#crypto_quantconfigsecrets): `.env` and the environment | `config.secrets` | works today |
| [Schema](#crypto_quantconfigschema): what the file may hold | `config.schema` | works today |
| [Comparison](#crypto_quantconfigreference): your file and the profile | `config.reference` | works today |
| [First file](#crypto_quantconfigwizard): build a configuration from answers | `config.wizard` | works today |
| [Doctor](#crypto_quantconfigdoctor): repair the file, check the machine | `config.doctor` | works today |
| [Compute](#crypto_quantbackend): NumPy or an NVIDIA GPU | `backend` | works today |
| [Normal distribution](#crypto_quantspecial) | `special` | works today |
| [Time and tables](#crypto_quantmodels) | `models` | works today |
| [Instruments](#crypto_quantinstruments): dated specifications, assets, fees | `instruments` | works today |
| [Licences](#crypto_quantlicence): what a source allows, values that keep their sources | `licence` | works today |
| [Store](#crypto_quantstorage): append and read the dated tables | `storage` | works today |
| [Coverage](#crypto_quantcoverage): what was fetched and what is missing | `coverage` | works today |
| [Long downloads](#crypto_quantfetch): the past of the options, day by day | `fetch` | works today |
| [Profiles](#crypto_quantprofiles) | `profiles` | works today |
| [Providers](#crypto_quantproviders): protocols, registry, synthetic market, Binance, Deribit | `providers` | works today |
| [Tests for a data provider](#crypto_quanttesting): contract checks | `testing` | works today |
| [Recorder](#recorder) | `recorder` | planned, M0c |
| [Charts](#charts) | `charts` | planned, M0c |
| [Free data](#free-data) | `providers` | planned, M1 |
| [Point-in-time reads](#point-in-time-reads) | `asof` | planned, M1 |
| [Data quality](#data-quality) | `quality` | planned, M1 |
| [Calendars and universe](#calendars-and-universe) | `calendars`, `universe` | planned, M1 |
| [Ledger](#ledger) | `ledger` | planned, M2 |
| [Funding](#funding) | `funding` | planned, M2 |
| [Margin and liquidation](#margin-and-liquidation) | `margin` | planned, M2 |
| [Strategy](#strategy) | `strategy` | planned, M2 |
| [Planner and orders](#planner-and-orders) | `planner`, `brokers` | planned, M2 |
| [Runner](#runner) | `runner` | planned, M2 |
| [Backtest](#backtest) | `panel`, `backtest`, `sweep`, `performance` | planned, M2 |
| [Simulate](#simulate) | `engine_nt` | planned, M2 |
| [Validation](#validation) | `validation` | planned, M2 |
| [Study protocol](#study-protocol) | `study` | planned, M2 |
| [Trend](#trend) | `signals` | planned, M3a |
| [Carry](#carry) | `carry` | planned, M3a |
| [Volatility](#volatility) | `vol_forecast`, `realized`, `overlay` | planned, M3a |
| [Tail risk](#tail-risk) | not named yet | planned, M3a |
| [Pipelines](#pipelines) | `pipeline` | planned, M3a |
| [Paper trading](#paper-trading) | `engine_nt`, `brokers` | planned, M4 |
| [Trade](#trade) | `brokers`, `monitor` | planned, M4 |
| [Alerts and records](#alerts-and-records) | `ops` | planned, M4 |
| [Index](#index) | `index` | planned, M3b |
| [Factors](#factors) | `characteristics`, `sorts`, `influence` | planned, M3b |
| [Portfolio](#portfolio) | `portfolio` | planned, M3b |
| [Dated futures and paid data](#dated-futures-and-paid-data) | `rolls`, `providers` | planned, M3b |
| [HTTP API](#http-api) | `api` | planned, M3b |
| [Exchanges in demo](#exchanges-in-demo) | `engine_nt`, `brokers` | planned, M5a |
| [Wallet](#wallet) | `brokers` | planned, M5b |

## Works today

Run the examples in this order, in one Python process and in a new, empty folder: later examples use names and files of earlier
ones. They need no network. `AAA` and `BBB` are invented coins, and every number is invented too.

This first block writes the configuration file that the others read. It is the shipped profile, unchanged. For real use, let
`crypto-quant init` write your file.

```python
from pathlib import Path

from crypto_quant.config.doctor import create_file
from crypto_quant.config.loader import profile_text

create_file(Path("config.toml"), profile_text().encode())
```

### crypto_quant

The package itself holds the names that most scripts need. Both `load_settings` and `Settings` are described under
[crypto_quant.config.loader](#crypto_quantconfigloader), and the errors under [crypto_quant.errors](#crypto_quanterrors):
`AmbiguousSpecError`, `BackendError`, `ConfigError`, `ConfigExistsError`, `ConfigMissingError`, `CryptoQuantError`,
`DataArgumentError`, `DataNotFoundError`, `DependencyError`, `ProviderDisabledError`, `SchemaError`, `StorageError`. `__version__` is the version as a text.

```python
import crypto_quant
from crypto_quant import Settings, load_settings

settings = load_settings("config.toml")

assert isinstance(settings, Settings)
assert settings.table("compute")["device"] == "cpu"
print(crypto_quant.__version__)  # 0.1.0.dev0
```

### crypto_quant.errors

The error classes. They take a message, like every Python exception.

| Class | Derives from | Meaning |
|---|---|---|
| `CryptoQuantError` | `Exception` | the base of all the others |
| `BackendError` | `CryptoQuantError` | an unknown compute device, or a GPU that cannot be used |
| `ConfigError` | `CryptoQuantError` | the configuration cannot be read or is wrong |
| `ConfigMissingError` | `ConfigError` | there is no configuration file |
| `ConfigExistsError` | `ConfigError` | something is already where a new file would go; it is never overwritten |
| `ProviderDisabledError` | `ConfigError` | the file does not allow a [data provider](#crypto_quantprovidersregistry): no table, off, or terms not accepted |
| `DependencyError` | `CryptoQuantError`, `ImportError` | an optional library is not installed; the message has the command that adds it |
| `DataArgumentError` | `CryptoQuantError`, `TypeError` | data whose sources cannot be kept, see [licences](#crypto_quantlicence) |
| `DataNotFoundError` | `CryptoQuantError` | the data that you named does not exist |
| `SchemaError` | `CryptoQuantError` | a row, an id, a stamp or a record has the wrong form |
| `StorageError` | `CryptoQuantError` | the disk refused the [store](#crypto_quantstorage): a failed write, a file, folder or extra store that cannot be read now |
| `AmbiguousSpecError` | `CryptoQuantError` | an instrument has several specifications and you gave no date |

One more class lives beside the loader: [`ConfigInvalidError`](#crypto_quantconfigloader), a `ConfigError` with the list of what is wrong.

```python
from crypto_quant.errors import (
    AmbiguousSpecError,
    ConfigError,
    ConfigExistsError,
    ConfigMissingError,
    CryptoQuantError,
    DataNotFoundError,
    DependencyError,
    SchemaError,
    StorageError,
)

try:
    load_settings("missing.toml")
except ConfigMissingError as error:
    message = str(error)

assert "Run `crypto-quant init` to write one." in message
assert issubclass(ConfigMissingError, ConfigError) and issubclass(ConfigExistsError, ConfigError)
assert issubclass(DependencyError, ImportError)
assert all(issubclass(kind, CryptoQuantError) for kind in (AmbiguousSpecError, DataNotFoundError, SchemaError, StorageError))
```

### crypto_quant.config

The package of the configuration modules. It exports nothing itself: its `__all__` is empty. Import from the six modules below.
The [configuration reference](configuration.md) explains each key of the file.

```python
import crypto_quant.config

assert crypto_quant.config.__all__ == []
```

### crypto_quant.config.loader

Finds the TOML file, reads it, checks it and freezes its values.

**`load_settings(path: str | Path | None = None, *, schema: Schema = SCHEMA) -> Settings`**

Loads the file and the `.env` file beside it. Without a `path` it takes the file that the variable `CRYPTO_QUANT_CONFIG` names,
else `config.toml` in the current folder. A wrong name never falls back to another file. Raises `ConfigMissingError` when there
is no file, `ConfigInvalidError` when it is not valid, and `ConfigError` when it cannot be read.

**`Settings(source: Path, values: Mapping[str, Any], env: Env, digest: str, unchecked: tuple[tuple[str, str], ...] = ())`**

The checked configuration. You get it from `load_settings` and do not build it yourself.

- `source` is the path of the file. `values` holds the tables, read-only, with lists as tuples.
- `env` is an [`Env`](#crypto_quantconfigsecrets). `digest` is the SHA-256 of the values. A comment does not change it.
- `unchecked` holds the name and the reason of each [provider plugin](#crypto_quantprovidersregistry) of the file that cannot be
  used. Its table is in `values` as written, but nothing has checked it, and `build` refuses that provider. `load_settings` logs one
  warning for each.
- `.table(name: str) -> Mapping[str, Any]` returns one table. A table that is absent is a `ConfigError`.
- `.path(name: str) -> Path` returns a path of the file as an absolute path. A relative path starts at the folder of the TOML file,
  not at the working folder. An absent key, a value that is not a text, or an empty text is a `ConfigError`.
- `.paths(name: str) -> tuple[Path, ...]` returns a list of paths, such as `paths.extra_stores`, each with the rule of `.path`.
  An absent key, a value that is no list of texts, or an empty text is a `ConfigError`.

```python
compute = settings.table("compute")
assert (compute["device"], compute["n_jobs"]) == ("cpu", 1)

store = settings.path("paths.store")  # "data/store" in the file
assert store.is_absolute() and store.parts[-2:] == ("data", "store")
assert settings.values["paths"]["extra_stores"] == ()  # a list of the file is a tuple here
assert len(settings.digest) == 64

try:
    settings.table("providers.aaa")
except ConfigError as error:
    message = str(error)
assert "has no table [providers.aaa]" in message

try:
    compute["n_jobs"] = 8
except TypeError as error:  # nothing in the settings can be changed
    message = str(error)
assert "does not support item assignment" in message
```

**`ConfigInvalidError(source: Path, issues: tuple[Issue, ...])`**

Raised for a file that was read and is wrong. It is a `ConfigError`. `issues` holds every [`Issue`](#crypto_quantconfigschema) at once,
and the text of the error lists each one with its line. No message quotes a value of the file.

```python
from crypto_quant.config.loader import ConfigInvalidError

wrong = profile_text().replace("n_jobs = 1", "n_jobs = 0").replace("seed =", "sede =")
create_file(Path("wrong.toml"), wrong.encode())

try:
    load_settings("wrong.toml")
except ConfigInvalidError as error:
    invalid = error

assert invalid.source.name == "wrong.toml"
assert [(issue.code, issue.path) for issue in invalid.issues] == [
    ("bad_value", "compute.n_jobs"),
    ("missing_key", "compute.seed"),
    ("unknown_key", "compute.sede"),
]
assert invalid.issues[2].suggestion == "seed"
```

**`target(path: str | Path | None, environ: Mapping[str, str], cwd: Path) -> Path`**

Names the file that is meant, whether it exists or not: the argument, else `CRYPTO_QUANT_CONFIG` of `environ`, else `config.toml` in
`cwd`. A `~` is replaced by the home folder. When no home folder is known, it raises `ConfigError`.

**`locate(path: str | Path | None, environ: Mapping[str, str], cwd: Path) -> Path`**

The same choice, for a file that must exist. Raises `ConfigMissingError` when it does not, and `ConfigError` when the system
refuses to look.

```python
from crypto_quant.config.loader import locate, target

here = Path.cwd()
assert target(None, {}, here) == here / "config.toml"
assert target(None, {"CRYPTO_QUANT_CONFIG": "other.toml"}, here) == here / "other.toml"
assert target("mine.toml", {"CRYPTO_QUANT_CONFIG": "other.toml"}, here) == here / "mine.toml"
assert locate(None, {}, here) == here / "config.toml"

try:
    locate(None, {"CRYPTO_QUANT_CONFIG": "other.toml"}, here)
except ConfigMissingError as error:
    message = str(error)
assert message.startswith("CRYPTO_QUANT_CONFIG names ")
```

**`read_document(source: Path) -> tuple[str, dict[str, Any]]`**

Returns the text of a TOML file and its data, without a check against the schema. Raises `ConfigMissingError`, `ConfigError` when the
file cannot be read, and `ConfigInvalidError` when it is not a UTF-8 TOML text.

**`parse_text(text: str) -> dict[str, Any] | Issue`**

The same for a text. It does not raise: a syntax error comes back as one `Issue` with the code `syntax`.

**`profile_text(name: str = "paper-free") -> str`**

Returns the text of a shipped profile. Another name is a `ConfigError`, which lists the profiles that exist.

```python
from crypto_quant.config.loader import parse_text, read_document

text, data = read_document(Path("config.toml"))
assert text == profile_text()
assert data["mode"] == "paper"
assert parse_text("depth = 5") == {"depth": 5}

broken = parse_text("depth = ")
assert (broken.code, broken.line) == ("syntax", 1)

try:
    profile_text("aaa")
except ConfigError as error:
    message = str(error)
assert message == "there is no profile 'aaa'; the package ships: paper-free."
```

### crypto_quant.config.secrets

Hands out the variables of the environment and of the `.env` file without showing a value by accident. Where a secret belongs:
[Environment variables and .env](cli.md#environment-variables-and-env).

**`read_env(folder: Path, environ: Mapping[str, str]) -> Env`**

Reads `.env` in that folder, if there is one, beside `environ`. It searches no other folder and does not change `os.environ`. It does
not expand `$`. Raises `ConfigError` when the file cannot be read or is not UTF-8. `load_settings` calls it for you: use
`settings.env`.

**`Env(environ: Mapping[str, str], file: Mapping[str, str])`**

The variables of both places. The real environment wins. An empty variable counts as not set.

- `.get(name: str) -> Secret | None` returns the value, wrapped.
- `.origin(name: str)` returns `"environment"`, `"file"` or `None`.
- `.names() -> tuple[str, ...]` returns the names in the file, never a value.
- `.redact(text: str) -> str` returns the text with `***` for every value of the file, every value that `.get` has handed out and
  every variable of the environment with the name of a secret, however often it is percent-encoded or escaped as `repr`, JSON or
  HTML do, in any mix. A value shorter than 6 characters is left alone. Of a longer text only the first 4,000 characters come back,
  with a note of how many are missing. It never raises: a text that cannot be searched is replaced by a sentence that says so. The
  commands and the registry clean the error text of a provider of these values, so read a key with `settings.env.get`, not from
  `os.environ`.

**`Secret(value: str)`**

One value. Its text form is `Secret(***)`, also in an f-string. `.reveal() -> str` returns the value: call it only where the value is
used, and do not print it.

```python
from crypto_quant.config.secrets import Env, Secret, read_env

folder = Path("env-demo")
folder.mkdir()
create_file(folder / ".env", b"AAA_API_KEY=invented-value\nBBB_API_KEY=\n")

env = read_env(folder, {"CCC_API_KEY": "also-invented"})
key = env.get("AAA_API_KEY")

assert isinstance(env, Env) and isinstance(key, Secret)
assert f"{key}" == "Secret(***)"
assert key.reveal() == "invented-value"
assert env.get("BBB_API_KEY") is None  # empty: not set
assert (env.origin("AAA_API_KEY"), env.origin("CCC_API_KEY")) == ("file", "environment")
assert env.names() == ("AAA_API_KEY", "BBB_API_KEY")
```

### crypto_quant.config.schema

What a configuration file may contain, as data, and the check of a file against it. You need this module to check a file without loading
it, or to use the loader for a file of your own.

**`Key(kind, doc, choices=(), minimum=None, maximum=None, unset="never", protected=False)`**

What one key may hold. `kind` is `"str"`, `"int"`, `"float"`, `"bool"`, `"date"` or `"list[str]"`. `doc` is one line of help. With
`unset="paper"` the text `"unset"` is allowed while the mode is paper. The repair never changes a `protected` key.

**`Schema(version, root, tables, named, rules=())`**

The keys at the top (`root`), the tables that must be there (`tables`), and the tables that may be there (`named`: group, then name,
then keys; the name `"*"` allows any; None instead of the keys leaves that table unchecked). `rules` are checks across tables.
`SCHEMA` is the schema of this release.

**`Issue(code, path, line, message, suggestion=None)`**

One thing that is wrong. `path` is such as `paths.store`, `line` counts from 1 or is `None`, and `suggestion` is a known name that looks
alike. The codes are `syntax`, `missing_key`, `missing_table`, `unknown_key`, `unknown_table`, `wrong_type`, `bad_value`, `unset`,
`old_version` and `new_version`.

**`validate(data: Mapping[str, Any], text: str, schema: Schema = SCHEMA, *, today: date | None = None) -> tuple[Issue, ...]`**

Checks parsed data and returns every issue at once, or an empty tuple. It raises nothing for a wrong file. `text` is the file itself and
serves only to find the lines. `today` is the latest date that a key of the kind `date` accepts.

```python
from crypto_quant.config.schema import SCHEMA, Issue, Key, Schema, validate

assert validate(data, text) == ()
assert SCHEMA.version == 1

own = Schema(
    version=1,
    root={"config_version": Key("int", "Version of this file")},
    tables={
        "study": {
            "coin": Key("str", "Coin of the study", choices=("AAA", "BBB")),
            "days": Key("int", "Length of the study", minimum=1),
        }
    },
    named={},
)
study = 'config_version = 1\n\n[study]\ncoin = "AAA"\ndays = 0\n'
issues = validate(parse_text(study), study, own)

assert isinstance(issues[0], Issue)
assert [(issue.code, issue.path, issue.line) for issue in issues] == [("bad_value", "study.days", 5)]
assert issues[0].message == "study.days must be a whole number of at least 1."

create_file(Path("study.toml"), study.replace("days = 0", "days = 30").encode())
assert load_settings("study.toml", schema=own).table("study")["days"] == 30
```

**`join_path(parts: tuple[str, ...]) -> str`**

Joins names with dots and quotes those that TOML wants in quotes.

**`split_path(path: str) -> tuple[str, ...]`**

The way back. A text that is not a path gives an empty tuple.

**`statements(lines: Sequence[str]) -> Iterator[tuple[int, int, dict[str, Any]]]`**

Cuts the lines of a valid TOML text into statements. Each item has the first line, the line after the last (both from 0), and the
data of the text up to there. A blank line or a comment is a statement of its own.

`CLOSE_MATCH` is the likeness, from 0 to 1, from which one name is suggested for another. None of these raises for a wrong text.

```python
from difflib import get_close_matches

from crypto_quant.config.schema import CLOSE_MATCH, join_path, split_path, statements

assert join_path(("runs", "my run", "venue")) == 'runs."my run".venue'
assert split_path('runs."my run".venue') == ("runs", "my run", "venue")
assert split_path("not a path") == ()

cut = [(start, end) for start, end, _ in statements(["# coins", "coins = [", '  "AAA",', "]"])]
assert cut == [(0, 1), (1, 4)]

assert get_close_matches("sede", ["device", "seed"], cutoff=CLOSE_MATCH) == ["seed"]
```

### crypto_quant.config.reference

Compares a configuration with a profile. The command `config diff` shows the same result.

**`differences(settings_values: Mapping[str, Any], profile_values: Mapping[str, Any]) -> tuple[tuple[str, Any, Any], ...]`**

Returns `(path, yours, shipped)` for each key whose value differs. A side that does not have the key is `None`. `10` and `10.0` are the
same; `true` and `1` are not.

**`plain(value: Any) -> Any`**

Turns read-only tables and tuples into dicts and lists, so that `json` can write them.

**`bounds(key: Key) -> str`**

Says between which numbers a value must lie, both included: `at least 0.1, at most 20`. The text is empty for a key without bounds. A
rule between two keys is not part of it. None of these functions raises an error of the package.

```python
import json

from crypto_quant.config.reference import bounds, differences, plain
from crypto_quant.config.schema import SCHEMA

yours = {"compute": {"n_jobs": 4, "seed": 7}}
shipped = {"compute": {"n_jobs": 1, "seed": 7}, "paths": {"store": "data/store"}}
assert differences(yours, shipped) == (("compute.n_jobs", 4, 1), ("paths.store", None, "data/store"))
assert differences(settings.values, data) == ()

assert plain(settings.values)["paths"] == {"store": "data/store", "extra_stores": []}
assert json.loads(json.dumps(plain(settings.values))) == data

assert bounds(SCHEMA.tables["http"]["retries"]) == "at least 0, at most 10"
```

### crypto_quant.config.wizard

What `crypto-quant init` writes, from the answers to its questions. The functions ask nothing, print nothing and write no file.
None raises an error of the package for a valid configuration text; pass them only such a text.

**`Answers(goal: Literal["study", "paper"], store: str, device: Literal["cpu", "cuda"], n_jobs: int)`**

The choices of the user. Both goals give the same file in this version.

**`default_answers() -> Answers`**

The values of the shipped profile.

**`build_config(answers: Answers) -> str`**

The shipped profile with the answers in it. Comments and order stay, and the mode stays `paper`.

**`problem_with(answers: Answers, path: str) -> str | None`**

Says in one line what is wrong with the answer for one key. `None` means that it is fine. It knows only the keys that `init` asks for:
`paths.store`, `compute.device` and `compute.n_jobs`. Another key is a wrong call and ends in an `AttributeError`.

**`extras_for(answers: Answers) -> tuple[str, ...]`**

The optional extras that the choices need: `("gpu",)` for the device `cuda`, else empty.

```python
from dataclasses import replace

from crypto_quant.config.wizard import Answers, build_config, default_answers, extras_for, problem_with

answers = Answers(goal="study", store="data/aaa", device="cpu", n_jobs=2)
built = parse_text(build_config(answers))

assert built["paths"]["store"] == "data/aaa"
assert (built["mode"], built["compute"]["n_jobs"]) == ("paper", 2)
assert default_answers() == Answers(goal="paper", store="data/store", device="cpu", n_jobs=1)

assert problem_with(answers, "compute.n_jobs") is None
assert problem_with(replace(answers, n_jobs=0), "compute.n_jobs") == "compute.n_jobs must be a whole number of at least 1."

assert extras_for(answers) == ()
assert extras_for(replace(answers, device="cuda")) == ("gpu",)
```

**`env_template(text: str) -> str`**

Writes a `.env` file with an empty line for each variable that the configuration names. It takes the keys that end in `_env`, but none
of a table with `enabled = false`. No key of this release ends in `_env`; the first ones come with M0c.

**`unusable_names(text: str) -> tuple[str, ...]`**

Finds the `_env` keys whose value cannot be the name of a variable. That often means that somebody pasted the secret itself. It returns
the paths of the keys, never the values.

```python
from crypto_quant.config.wizard import env_template, unusable_names

named = '[providers.aaa]\nenabled = true\napi_key_env = "AAA_API_KEY"\n'
assert env_template(named) == "# providers.aaa.api_key_env\nAAA_API_KEY=\n"
assert unusable_names(named) == ()

pasted = named.replace("AAA_API_KEY", "x1-invented-secret")
assert env_template(pasted) == ""
assert unusable_names(pasted) == ("providers.aaa.api_key_env",)
```

### crypto_quant.config.doctor

What `crypto-quant doctor` does: repair a file, write a file safely, and check the machine.

**`repair(text: str, schema: Schema, profile: str) -> Repair`**

Proposes a repaired text and writes nothing. It renames a misspelled key, takes the quotes from a number, and adds what is
missing from the profile. An optional table of the profile that is absent, such as `[providers.<name>]`, is added with
`enabled = false`; a file without it is valid. It never renames or converts a protected key, such as `mode`. It does not raise for a
bad file.

**`Repair(text: str, changes: tuple[Change, ...], left: tuple[Issue, ...])`**

The result: the new text, what was changed, and what you have to decide.

**`Change(path: str, line: int | None, what: str)`**

One edit, such as `renamed sede to seed`. It names keys, never values. `line` is `None` for something that was added.

`MIGRATIONS` maps a version of the file to the step that brings it to the next one. It is empty, because there is only one version.

```python
from crypto_quant.config.doctor import MIGRATIONS, Change, Repair, repair

faulty = profile_text().replace("seed =", "sede =").replace("n_jobs = 1", 'n_jobs = "1"')
repaired = repair(faulty, SCHEMA, profile_text())

assert isinstance(repaired, Repair) and isinstance(repaired.changes[0], Change)
assert [change.what for change in repaired.changes] == ["renamed sede to seed", "wrote compute.n_jobs without quotes"]
assert repaired.left == ()
assert repaired.text == profile_text()
assert dict(MIGRATIONS) == {}

live = repair(profile_text().replace('mode = "paper"', 'mode = "live"'), SCHEMA, profile_text())
assert live.changes == ()  # the mode is yours to decide
assert [issue.path for issue in live.left] == ["mode"]
```

**`check_free(path: Path) -> None`**

Makes sure that a new file can be written. Raises `ConfigExistsError` when anything is there, and `ConfigError` when the folder does not
exist.

**`create_file(path: Path, data: bytes, mode: int = 0o666) -> None`**

Writes a new file. Raises `ConfigExistsError` when something is there, and `ConfigError` when the system refuses. `mode` is the
rights of the file on Linux.

**`read_bytes(source: Path) -> bytes`**

Reads a file as it is. Raises `ConfigMissingError` or `ConfigError`.

**`write_atomic(path: Path, data: bytes) -> None`**

Replaces the content of a file. The file holds the old content or the new one, never a part. Raises `ConfigError`, and then the old
file stays.

**`write_with_backup(source: Path, text: str, now: datetime) -> Path`**

Copies the file beside itself, writes the new text and returns the path of the copy. Raises `ConfigMissingError` or `ConfigError`.

```python
from datetime import UTC, datetime

from crypto_quant.config.doctor import check_free, read_bytes, write_atomic, write_with_backup

note = Path("note.toml")
check_free(note)  # returns nothing: the place is free
create_file(note, b"depth = 5\n")
write_atomic(note, b"depth = 6\n")

backup = write_with_backup(note, "depth = 7\n", datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC))
assert backup.name == "note.toml.bak-20260102-030405"
assert (read_bytes(backup), read_bytes(note)) == (b"depth = 6\n", b"depth = 7\n")

try:
    create_file(note, b"depth = 8\n")
except ConfigExistsError as error:
    message = str(error)
assert "init never overwrites" in message
```

**`check_machine(settings: Settings, checks: Iterable[Check] = CHECKS) -> tuple[Finding, ...]`**

Runs the checks and returns what they found. It does not raise for a check that fails: that gives a finding with the status
`problem`, and the others still run.

**`Finding(name: str, status: Literal["ok", "warn", "problem"], detail: str)`**

What a check found. It never holds the value of a variable.

**`check_compute(settings: Settings) -> Iterator[Finding]`**

Tries the device of `[compute]`.

`Check` is the type of a check: a function that takes `Settings` and gives findings. `CHECKS` holds the checks that `doctor` runs:
the provider plugins that cannot be used, variables, compute device, store and free disk space, git, and on Linux the rights of
`.env`. You can pass checks of your own.

```python
from crypto_quant.config.doctor import CHECKS, Check, Finding, check_compute, check_machine


def check_jobs(settings):
    jobs = settings.table("compute")["n_jobs"]
    yield Finding("jobs", "ok" if jobs <= 4 else "warn", f"{jobs} parallel workers")


mine: tuple[Check, ...] = (check_compute, check_jobs)
assert check_machine(settings, mine) == (
    Finding("compute", "ok", "device cpu works"),
    Finding("jobs", "ok", "1 parallel workers"),
)
assert check_compute in CHECKS
```

### crypto_quant.backend

Chooses where arrays are computed: with NumPy on the processor, or with CuPy on an NVIDIA GPU. NumPy is the reference. Code that takes
the module as an argument runs on both. `DEVICES` holds the two names, `("cpu", "cuda")`.

**`array_module(device: str) -> ModuleType`**

Returns the module `numpy` or `cupy`. Raises `BackendError` for another name, or when the card or the driver cannot be used. Raises
`DependencyError` when CuPy is not installed; its message has the command that adds it.

**`gpu_available() -> bool`**

Says whether `"cuda"` would work. It never raises.

**`to_numpy(array: Any) -> np.ndarray`**

Returns a NumPy array, copied from the card if needed. It also takes a list.

```python
from crypto_quant.backend import DEVICES, array_module, gpu_available, to_numpy

assert DEVICES == ("cpu", "cuda")
usable = gpu_available()  # True when "cuda" works on this machine
assert isinstance(usable, bool)
xp = array_module("cpu")  # with "cuda", the lines below run on the GPU

prices = xp.asarray([100.0, 102.0, 101.0])
steps = to_numpy(xp.diff(xp.log(prices)))
assert steps.shape == (2,)
print(steps.round(4))  # [ 0.0198 -0.0099]
```

### crypto_quant.special

The normal distribution, without SciPy. Each function takes an array and the array module, and returns `float64` values of the same
shape. A missing input gives a missing output. The functions raise no error of the package.

**`norm_cdf(x: Any, xp: ModuleType) -> Any`**

The probability of a value below `x`.

**`norm_pdf(x: Any, xp: ModuleType) -> Any`**

The density at `x`.

**`norm_ppf(p: Any, xp: ModuleType) -> Any`**

The value that has the probability `p` below it. NaN when `p` is not between 0 and 1, or is 0 or 1.

**`erfc(x: Any, xp: ModuleType) -> Any`**

The complementary error function.

```python
import numpy as np

from crypto_quant.special import erfc, norm_cdf, norm_pdf, norm_ppf

cpu = array_module("cpu")
assert np.allclose(norm_cdf([0.0, 1.96], cpu), [0.5, 0.9750021])
assert np.allclose(norm_pdf([0.0], cpu), [0.3989423])
assert np.allclose(norm_ppf([0.01, 0.975], cpu), [-2.3263479, 1.9599640])
assert np.isnan(norm_ppf([0.0, 1.0], cpu)).all()
assert np.allclose(erfc([0.0, 1.0], cpu), [1.0, 0.1572992])
```

### crypto_quant.models

The time vocabulary, the columns of each table, and the values that providers return. The design lists
[the time columns](superpowers/specs/2026-12-24-crypto-quant-design.md#61-time-vocabulary) and
[every table](superpowers/specs/2026-12-24-crypto-quant-design.md#63-tables). The [store](#crypto_quantstorage) keeps them.

**`utc(value: datetime) -> datetime`**

Converts a stamp to UTC. Raises `SchemaError` for a stamp without a time zone, one finer than a microsecond, or one out of range.

**`SystemClock()`**

The clock of the machine. `.now() -> datetime` returns the time in UTC.

**`Clock`**

The protocol behind it: any object with such a `now()`. Pass a fixed clock in a test.

```python
from datetime import timedelta, timezone

from crypto_quant.models import Clock, SystemClock, utc

noon = datetime(2026, 1, 1, 12, tzinfo=timezone(timedelta(hours=2)))
assert utc(noon) == datetime(2026, 1, 1, 10, tzinfo=UTC)

try:
    utc(datetime(2026, 1, 1))
except SchemaError as error:
    message = str(error)
assert message.startswith("not a stamp with a time zone")


class FixedClock:
    def now(self):
        return datetime(2026, 1, 1, tzinfo=UTC)


def age(stamp: datetime, clock: Clock) -> timedelta:
    return clock.now() - stamp


assert age(datetime(2025, 12, 31, tzinfo=UTC), FixedClock()) == timedelta(days=1)
assert age(datetime(2025, 12, 31, tzinfo=UTC), SystemClock()) > timedelta(0)
```

**`TableSchema(name, key, columns, time_column, versioned)`**

Describes one table. `key` names the columns that tell rows apart, and `columns` maps each column to its type. `versioned` is true
when every version of a row is kept.

`TABLES` maps each name to its schema: `instruments`, `bars`, `funding`, `open_interest`, `option_quotes`, `trades`, `series`,
`asset_daily`, `venue_status`, `book_snapshots`, `downloads` and `coverage`. It is read-only.

**`empty_frame(table: str) -> pd.DataFrame`**

A table without rows, with the right columns and types. An unknown name is a `SchemaError`.

**`conform(table: str, frame: pd.DataFrame) -> pd.DataFrame`**

Checks rows and returns them with the types of the table, sorted by the key. It converts a value only when that is exact. Everything
else is a `SchemaError` that names the table, the column and the first wrong row: a missing or unknown column, a wrong type, a stamp
without a zone or outside the years 1 to 9999, a missing value in the key, an `instrument_id` that does not begin with the
venue of its row and `:`, a duplicate key.

```python
import pandas as pd

from crypto_quant.models import TABLES, TableSchema, conform, empty_frame

bars = TABLES["bars"]
assert isinstance(bars, TableSchema)
assert bars.key == ("instrument_id", "price_type", "interval", "period_start")
assert empty_frame("bars").empty and list(empty_frame("bars").columns) == list(bars.columns)

start = datetime(2026, 1, 1, tzinfo=UTC)
hour = timedelta(hours=1)
row = {
    "venue": "demo",
    "instrument_id": "demo:spot:AAAUSDX",
    "source": "demo:invented",
    "available_at": start + hour,  # a bar is known when it ends
    "first_seen_at": start + 2 * hour,
    "retrieved_at": start + 2 * hour,
    "pit": "rule",  # downloaded later; "seen" is for rows recorded live
    "price_type": "trade",
    "interval": "1h",
    "period_start": start,
    "period_end": start + hour,
    "open": 100,
    "high": 102,
    "low": 99,
    "close": 101,
    "volume_base": 3.5,
    "volume_quote": 351.0,
    "trades": 7,
    "taker_buy_base": 1.5,
    "is_final": True,
}
rows = conform("bars", pd.DataFrame([row]))
assert str(rows["close"].dtype) == "float64" and str(rows["period_start"].dtype) == "datetime64[us, UTC]"

try:
    conform("bars", rows.drop(columns="close"))
except SchemaError as error:
    message = str(error)
assert message == "table bars: missing column 'close'"
```

**`Batch(frame: pd.DataFrame, gaps: tuple[Gap, ...] = (), downloads: tuple[Download, ...] = ())`**

What a provider returns: the rows, what is missing and what was downloaded. The rows are not checked: pass them to `conform`.

**`Gap(start: datetime, end: datetime, reason: GapReason, detail: str = "")`**

A stretch of time without the rows that were asked for. Raises `SchemaError` for a stamp without a zone, or an end before the start.
`GapReason` is the type of `reason`: `empty`, `geo`, `rate_limit`, `error`, `terms`, `retired`, `missed` or `disk`.

**`Download(url: str, retrieved_at: datetime, bytes: int, sha256: str, terms_version: str, rows: int)`**

One file or answer that was fetched. Raises `SchemaError` for a stamp without a zone.

```python
from typing import get_args

from crypto_quant.models import Batch, Download, Gap, GapReason

gap = Gap(start + hour, start + 3 * hour, "rate_limit", "the venue asked us to wait")
download = Download("https://example.invalid/AAA.zip", start + 2 * hour, 1024, "0" * 64, "2026-01-01", 1)
batch = Batch(rows, (gap,), (download,))

assert len(batch.frame) == 1
assert batch.gaps[0].end - batch.gaps[0].start == timedelta(hours=2)
assert batch.downloads[0].bytes == 1024
assert gap.reason in get_args(GapReason)

try:
    Gap(start + hour, start, "error")
except SchemaError as error:
    message = str(error)
assert "before it starts" in message
```

In the table `funding`, `period_end` is the nominal stamp of the schedule, `ts_raw` the stamp of the venue, and `interval_h` the
interval that ends at `period_end`.

### crypto_quant.instruments

What an instrument was on a date: its tick size, its contract size and its fees. No provider of real data fills it yet; the
[synthetic market](#crypto_quantproviderssynthetic) does. For another instrument you write the
specifications yourself.

**`make_id(venue: str, kind: Kind, symbol: str, listing: int = 1) -> str`**

Builds an `instrument_id`: venue, kind and symbol. A second listing of the same symbol for another coin gets `#2`. Raises `SchemaError`
for a part that an id cannot hold. The venue is one that the [store](#crypto_quantstorage) accepts: lower-case letters, digits
and `_`, not starting with `_`, not `none` and no Windows device name.

**`parse_id(instrument_id: str) -> tuple[str, Kind, str, int]`**

Splits an id into venue, kind, symbol and listing. Raises `SchemaError` for anything else.

**`canonical(value: Decimal) -> str`**

The one text of a number, without an exponent and without zeros at the end. Raises `SchemaError` for anything but a finite `Decimal`.

`Kind` is the type of a kind: `spot`, `perp`, `future`, `option` or `token`. `AssetClass` is the type of a class: `crypto`, `stable`,
`wrapped`, `tradfi`, `index` or `premarket`.

```python
from decimal import Decimal

from crypto_quant.instruments import AssetClass, Kind, canonical, make_id, parse_id

assert make_id("demo", "perp", "AAAUSDX") == "demo:perp:AAAUSDX"
assert make_id("demo", "spot", "BBBUSDX", listing=2) == "demo:spot:BBBUSDX#2"
assert parse_id("demo:spot:BBBUSDX#2") == ("demo", "spot", "BBBUSDX", 2)
assert canonical(Decimal("0.01000")) == "0.01"
assert "perp" in get_args(Kind) and "stable" in get_args(AssetClass)

try:
    parse_id("AAAUSDX")
except SchemaError as error:
    message = str(error)
assert message == "not an instrument id: 'AAAUSDX'"
```

**`Tick(size: Decimal)`**

A price rule: prices are multiples of `size`.

**`SignificantFigures(n: int, max_decimals: int)`**

The other price rule: at most `n` figures and `max_decimals` decimals. `PriceRule` is the type that covers both.

**`FundingSchedule(interval_h: int, cap: Decimal | None, floor: Decimal | None, interest: Decimal | None, payment_price: Literal["mark", "oracle"])`**

How a perpetual pays funding: the interval in hours, and the limits and the interest as fractions.

**`FeeSchedule(maker: Decimal, taker: Decimal, read_on: date)`**

The fees as fractions of the traded value, and the day on which somebody read them.

**`Tier(up_to: Decimal | None, rate: Decimal, amount: Decimal)`**

A margin tier: the maintenance rate and the deducted amount up to a position value. `None` means no limit.

**`InstrumentSpec(instrument_id, venue, symbol, kind, asset_id, asset_class, base, quote, settle, inverse, multiplier, qty_unit, qty_step, min_qty, min_notional, price_rule, calendar, expiry, strike, option_type, funding_schedule, fee_schedule, maintenance_tiers, valid_from, valid_to)`**

The whole specification, valid from `valid_from` (included) to `valid_to` (excluded, or `None`). `asset_id` joins the same coin across
venues. `qty_unit` is `base`, `contract` or `quote`.

All six check their values and raise `SchemaError` for a wrong one, such as a `float` in place of a `Decimal`, a stamp without a time
zone, or an id that does not fit the venue, kind and symbol.

```python
from datetime import date

from crypto_quant.instruments import FeeSchedule, FundingSchedule, InstrumentSpec, PriceRule, SignificantFigures, Tick, Tier

seen = datetime(2026, 1, 1, tzinfo=UTC)
aaa = InstrumentSpec(
    instrument_id="demo:perp:AAAUSDX",
    venue="demo",
    symbol="AAAUSDX",
    kind="perp",
    asset_id="aaa",
    asset_class="crypto",
    base="AAA",
    quote="USDX",
    settle="USDX",
    inverse=False,
    multiplier=Decimal(1),
    qty_unit="base",
    qty_step=Decimal("0.001"),
    min_qty=Decimal("0.001"),
    min_notional=Decimal(5),
    price_rule=Tick(Decimal("0.01")),
    calendar="24x7",
    expiry=None,
    strike=None,
    option_type=None,
    funding_schedule=FundingSchedule(8, Decimal("0.003"), Decimal("-0.003"), Decimal("0.0001"), "mark"),
    fee_schedule=FeeSchedule(maker=Decimal("0.0002"), taker=Decimal("0.0005"), read_on=date(2026, 1, 1)),
    maintenance_tiers=(Tier(Decimal(50000), Decimal("0.005"), Decimal(0)), Tier(None, Decimal("0.01"), Decimal(250))),
    valid_from=seen,
    valid_to=None,
)
figures = replace(aaa, price_rule=SignificantFigures(n=5, max_decimals=6))
assert isinstance(aaa.price_rule, PriceRule) and isinstance(figures.price_rule, PriceRule)

try:
    Tick(0.01)
except SchemaError as error:
    message = str(error)
assert message == "not a finite Decimal: 0.01"
```

**`to_rows(specs: Iterable[InstrumentSpec], *, source: str, basis: str, now: datetime) -> pd.DataFrame`**

Turns the specifications that you saw at `now` into rows of the table `instruments`. `basis` is `"venue"` when `valid_from` is the listing
date that the venue gives, or `"first_seen"` when it is only the time at which you first saw the instrument. Raises `SchemaError` for
another basis, a time without a zone, or two rows with the same key.

**`changes(stored: pd.DataFrame, snapshot: pd.DataFrame) -> pd.DataFrame`**

Compares a new snapshot with the stored rows and returns only the rows to add. A new instrument is added as it is. One that did not
change adds nothing. A changed value adds a version that starts now. An instrument that is absent from the snapshot is left alone.
Raises `SchemaError` for rows that do not fit the table, or for two rows of one instrument in the snapshot.

```python
from crypto_quant.instruments import changes, to_rows

stored = to_rows([aaa], source="demo:invented", basis="first_seen", now=seen)
assert stored["price_rule"].tolist() == ['{"size":"0.01"}']

later = seen + timedelta(days=10)
same = to_rows([replace(aaa, valid_from=later)], source="demo:invented", basis="first_seen", now=later)
assert changes(stored, same).empty

finer = replace(aaa, valid_from=later, price_rule=Tick(Decimal("0.001")))
added = changes(stored, to_rows([finer], source="demo:invented", basis="first_seen", now=later))
assert len(added) == 1
stored = pd.concat([stored, added], ignore_index=True)
```

**`Specs(rows: pd.DataFrame)`**

Answers questions about rows of the table `instruments`. Rows that do not fit the table are a `SchemaError`.

- `.at(instrument_id: str, t: datetime) -> SpecAt` returns the specification at `t`. Raises `DataNotFoundError` for an unknown
  instrument, or one that was not listed at `t`. Raises `SchemaError` for a time without a zone or a row that cannot be read.
- `.only(instrument_id: str) -> InstrumentSpec` returns the specification of an instrument that never changed. Raises
  `AmbiguousSpecError` when there are several: use `.at`. Raises `DataNotFoundError` for an unknown instrument.

**`SpecAt(spec: InstrumentSpec, assumed: bool)`**

The answer of `.at`. `assumed` is true when nobody had seen such a specification by `t`. The result of a study must then say so.

```python
from crypto_quant.instruments import SpecAt, Specs

specs = Specs(stored)
before = specs.at("demo:perp:AAAUSDX", seen + timedelta(days=5))
after = specs.at("demo:perp:AAAUSDX", seen + timedelta(days=15))

assert isinstance(before, SpecAt) and not before.assumed
assert before.spec.price_rule == Tick(Decimal("0.01"))
assert after.spec.price_rule == Tick(Decimal("0.001"))

try:
    specs.only("demo:perp:AAAUSDX")
except AmbiguousSpecError as error:  # there are two: ask for one at a time
    caught = error
assert isinstance(caught, AmbiguousSpecError)

try:
    specs.at("demo:perp:BBBUSDX", seen)
except DataNotFoundError as error:
    caught = error
assert isinstance(caught, DataNotFoundError)
```

**`load_asset_map() -> AssetMap`**

The map of assets that ships with the package, written by hand.

**`AssetMap(reviewed_on: date, stables: frozenset[str], wrapped: Mapping[str, str], tradfi: frozenset[str], reused: tuple[Reuse, ...])`**

Which assets are not plain coins, and which symbols a venue used twice.

- `.asset_class(asset: str) -> AssetClass` returns the class of a ticker in capitals. A ticker of no list counts as `crypto`.
- `.listing(venue: str, symbol: str, t: datetime) -> int` says which listing a symbol meant at `t`, for `make_id`. Raises `SchemaError`
  for a time without a zone.

**`Reuse(venue: str, symbol: str, start: datetime, listing: int)`**

From `start` on, the symbol names another coin.

**`standard_fees(venue: str, kind: Kind) -> FeeSchedule`**

The public fees of the lowest tier at Binance or Deribit, for `spot`, `perp` and `future`, with the day on which they were read. They
are not the fees of your account. Raises `DataNotFoundError` for another pair.

```python
from crypto_quant.instruments import AssetMap, Reuse, load_asset_map, standard_fees

names = AssetMap(
    reviewed_on=date(2026, 1, 1),
    stables=frozenset({"USDX"}),
    wrapped={"WAAA": "AAA"},
    tradfi=frozenset(),
    reused=(Reuse("demo", "BBBUSDX", datetime(2026, 1, 1, tzinfo=UTC), 2),),
)
assert [names.asset_class(asset) for asset in ("AAA", "USDX", "WAAA")] == ["crypto", "stable", "wrapped"]
assert names.listing("demo", "BBBUSDX", datetime(2025, 6, 1, tzinfo=UTC)) == 1
assert names.listing("demo", "BBBUSDX", datetime(2026, 6, 1, tzinfo=UTC)) == 2
assert load_asset_map().asset_class("USDC") == "stable"

fees = standard_fees("binance", "spot")
print(fees.taker, fees.read_on)  # 0.001 2026-12-24

try:
    standard_fees("demo", "spot")
except DataNotFoundError as error:
    message = str(error)
assert message == "no standard fees are known for 'demo', 'spot'"
```

### crypto_quant.licence

What you may do with the rows of a source, and values that remember which sources they came from. A source is named by provider and
endpoint family, such as `demo:archive`. A permission that nobody stated counts as no, and a value whose sources are not known counts
as private. Only the [synthetic market](#crypto_quantproviderssynthetic), [Binance](#crypto_quantprovidersbinance) and
[Deribit](#crypto_quantprovidersderibit) have licence records yet,
so you write those of other sources yourself. From M1 on the services will enforce them.

**`Licence(*, storage: str, redistribute: bool = False, publish_charts: bool = False, allow_ml: bool = False, allow_index: bool = False, commercial: bool = False, share_models: bool = False, automated: bool = False, retention: str = "unknown", terms_url: str, read_on: date)`**

What the terms of one source allow, as somebody read them on `read_on` at `terms_url`. It is frozen and takes names only. `storage` is
`allowed`, `local` or `none`; `retention` is `perpetual`, `while_account_open`, `delete_on_cancel` or `unknown`. Raises `SchemaError`
for a permission that is not a `bool`, another `storage` or `retention`, an empty `terms_url`, or a `read_on` that is no plain date.

**`Sourced(value: T, sources: frozenset[str])`**

A value and the sources it came from; the empty set means that they are unknown. It is frozen. Two of them that hold frames cannot be
compared with `==`, and one that holds a frame cannot be hashed. Raises `SchemaError` for sources that are no set of names, and for a
value that is or holds a `Sourced`.

**`from_frame(frame: pd.DataFrame) -> Sourced[pd.DataFrame]`**

Takes the sources of rows from their column `source`. The result holds a shallow copy of the frame: what you assign to your frame
afterwards does not reach it, but a write through `frame[column].array` does. Without exactly one column `source`, without a row, or
with a value that is missing, blank or no text, the sources are unknown. Raises `SchemaError` for anything but a `DataFrame`, and
`DataArgumentError` for a cell that cannot be copied. Use it on rows as read, before any other operation, and not on the value of a
derived result: it cannot see that values of another source were put into rows that kept their own name.

**`derive(function: Callable[..., T], /, *inputs: object, **options: Any) -> Sourced[T]`**

Calls `function` on the values of the inputs, then the options, and returns the result with the union of the sources. Give all data as
inputs, each a `Sourced`; several frames go one by one: `derive(lambda *frames: pd.concat(frames), a, b)`. The function gets a copy of
each value, so that what it changes in place stays in the result. The sources are unknown without an input, or when one input has
none. What the function raises passes through. Raises `DataArgumentError`, without calling the function, when an option is or holds
data (a frame, a series, an array, a `Sourced`), when a bound method or a `partial` given as the function carries data, or when an
input cannot be copied. Raises `SchemaError` when the function returns a container that holds a `Sourced`.

`derive` cannot see:

- data that the function reaches by itself: a closure, a global, a file, a fitted model;
- a method of an object that holds data, such as `frame.a.str.upper`;
- data inside an object of another kind that you give as an option;
- a number that you computed from private data and give as an option.

**`output_class(sources: frozenset[str], licences: Mapping[str, Licence]) -> OutputClass`**

Says what of a result may be committed; the strictest source wins. `OutputClass` is `open` (every source may be redistributed and its
charts published: interactive charts), `chart-only` (every source allows charts: pictures and aggregates) or `local` (anything else:
nothing). A source without a licence or with `storage="none"`, and the empty set, are `local`. Raises `SchemaError` when `sources` is
no set, or `licences` is no mapping.

```python
import pandas as pd

from crypto_quant import DataArgumentError
from crypto_quant.licence import Licence, Sourced, derive, from_frame, output_class

record = {"storage": "local", "terms_url": "https://example.org/terms", "read_on": date(2026, 1, 1)}
licences = {
    "demo:archive": Licence(**record, publish_charts=True),
    "demo:rest": Licence(**record),
}
closes = from_frame(pd.DataFrame({"t": [1, 2], "close": [100.0, 101.0], "source": ["demo:archive"] * 2}))
volumes = from_frame(pd.DataFrame({"t": [1, 2], "volume": [5.0, 7.0], "source": ["demo:rest"] * 2}))
print(output_class(closes.sources, licences))  # chart-only

joined = derive(pd.merge, closes, volumes, on="t")
assert joined.sources == {"demo:archive", "demo:rest"}
print(output_class(joined.sources, licences))  # local

total = derive(lambda frame: frame["close"].sum(), closes)
assert total == Sourced(201.0, frozenset({"demo:archive"}))

try:
    derive(pd.merge, closes, right=volumes.value, on="t")
except DataArgumentError as error:
    message = str(error)
assert message == "option 'right' holds data, whose sources would be lost: pass it as an input"
```

### crypto_quant.storage

The tables of [models](#crypto_quantmodels) as Parquet files on your disk. The store only adds files and never rewrites one.
[`data fetch`](cli.md#data-fetch) fills it with option trades; you append other rows yourself.

**`Store(root: Path, extra: Iterable[Path] = ())`**

The store of the folder `root`, which the first `append` makes; until then it reads as empty. `extra` are copies, for example from a
recording machine: they are read with it and never written. Raises `ConfigError` for a `root` that is something else than a
folder, and for a folder of `extra` that does not exist. An extra store without any table folder is logged as a warning.

- `.append(table: str, frame: pd.DataFrame) -> tuple[Path, ...]` checks the rows with `conform` and writes one file for each venue
  and month. Each file is there complete or not at all, but the call as a whole is not atomic. Rows appended twice are read once,
  so calling again after a failure is safe. A frame without rows writes nothing. Raises `SchemaError` for rows that do not fit or a
  venue that cannot name a folder (lower-case letters, digits and `_`, not starting with `_`; not `none` or a Windows device name), and
  `StorageError` when the disk refuses. Outside Windows the folders are synced too; if that fails, the files are there, the call
  raises `StorageError`, and calling again is safe. A file system that cannot sync a folder gives one warning and no error.
- `.append_batch(table: str, batch: Batch) -> tuple[Path, ...]` appends the frame of a [`Batch`](#crypto_quantmodels) and then its
  downloads, also when the frame is empty. Errors as `append`.
- `.read(table: str, *, venue: str | None = None, start: datetime | None = None, end: datetime | None = None, columns: Sequence[str] | None = None) -> pd.DataFrame`
  returns the rows with the types and order of `conform`, from `start` (included) to `end` (excluded) on the time column of the
  table. Duplicates of a key are resolved: a final bar first, then `pit = "seen"`, then the latest download; in `coverage`, done
  before a gap, then `reason` and `detail` in the order of text. `first_seen_at` is the
  earliest. It says since when the key is known, not the value: an earlier value of a row that changed stays on disk and is not
  returned. The tables `instruments`, `series` and `asset_daily` keep every version. In `trades` only the rows inside the range
  compete. `columns` changes no row. Raises `SchemaError` for an unknown table or column, a wrong venue, `venue` on a table
  without one, `columns` given as one text, or a stamp without a time zone. Raises `StorageError` for a file or folder that
  cannot be read now (no permission, held by another program, too many open files, gone) and for an extra store that is gone:
  the same call can give the rows later.
- `.unreadable() -> tuple[Path, ...]` lists the damaged files that the reads of this object skipped. Each is logged once, and the
  other files are read. A file that reads well again leaves the list. A file is decoded whole before its first use, and again
  after it changed, so the choice of `columns` never decides whether it counts. A file that was deleted leaves the list. A folder that does not fit the layout of the
  store but holds `.parquet` files is logged too.
- `.size(table: str | None = None) -> int` gives the bytes of the files under `root`, without the extra stores. Raises
  `SchemaError` for an unknown table and `StorageError` for a folder that cannot be read.
- `.summary(table: str) -> Summary` says what is stored of a table, with the extra stores, from the end of each file and without reading
  the rows. A sound end does not say that the rows before it are sound: `read` finds that. Raises `SchemaError` for an unknown table
  and `StorageError` for what cannot be read now.
- `.free_bytes() -> int` gives the free space of the disk of `root`, also before that folder exists. Raises `StorageError` when the disk
  does not say it.

**`Summary(rows: int, first: datetime | None, last: datetime | None, bytes: int, unreadable: tuple[Path, ...], venues: tuple[str, ...])`**

`rows` counts a row that was stored twice twice. `first` and `last` are of the time column of the table. `unreadable` are the files whose
end is damaged or does not fit the table: they count in `bytes` and `venues` only.

**`open_store(settings: Settings) -> Store`**

The store of `paths.store`, read with `paths.extra_stores`. Raises `ConfigError` for an extra store that does not exist.

```python
from crypto_quant.storage import Store, open_store

store = open_store(settings)
paths = store.append("bars", rows)
assert paths[0].parent.name == "month=2026-01" and paths[0].parents[1].name == "venue=demo"

store.append("bars", rows)  # the same rows again
closes = store.read("bars", venue="demo", start=start, end=start + hour, columns=["period_start", "close"])
assert closes["close"].tolist() == [101.0]
assert store.read("bars", end=start).empty
assert store.unreadable() == () and store.size("bars") > 0
stored = store.summary("bars")
assert (stored.rows, stored.first, stored.venues) == (2, start, ("demo",))  # the row was stored twice

later = store.append_batch("bars", batch)  # the rows of the example of Batch, and their download
assert store.read("downloads")["bytes"].tolist() == [1024]

copy = Store(Path("copy"))
copy.append("bars", rows)
assert len(Store(store.root, [copy.root]).read("bars")) == 1
```

### crypto_quant.coverage

What was asked for and what came back, kept in the table `coverage` of the [store](#crypto_quantstorage), so that a hole in the data
is known and never looks like a zero. A stretch of time is half open, `[start, end)`; `Interval` is such a pair of stamps.
[`fetch`](#crypto_quantfetch) fills it.

**`subtract(whole: tuple[T, T], parts: Iterable[tuple[T, T]]) -> tuple[tuple[T, T], ...]`**

The stretches of `whole` that no part covers, sorted; `T` is an integer or a stamp with a time zone. Parts may overlap, come in any
order, be empty or lie outside. A `whole` without length is returned as it is, unless a part holds it (`start <= t < end`).
Raises `SchemaError` for a reversed interval or a stamp without a time zone.

**`Coverage(store: Store)`**

The record in `store`; rows of its extra stores count too. It reads no clock: `now` is the `retrieved_at` of the rows.

- `.mark(item: str, venue: str, scope: str, interval: Interval, *, rows: int, bytes: int, now: datetime) -> None` records a
  stretch as done. Zero `rows` is an answer. Raises `SchemaError` for a count that is no integer or below zero, an interval
  without length or reversed, or a stamp without a time zone.
- `.mark_gaps(item: str, venue: str, scope: str, gaps: Iterable[Gap], *, now: datetime) -> None` records the
  [`Gap`](#crypto_quantmodels) values of an answer. Gaps of one interval become one row, with the first reason and a `detail` that
  lists each. No gap, no write.
- `.missing(item: str, venue: str, scope: str, interval: Interval) -> tuple[Interval, ...]` gives what is not done; a gap is
  missing too. It reads only the months that the interval touches.
- `.gaps(item: str | None = None, *, since: datetime | None = None) -> pd.DataFrame` gives what did not come and is not done since, with the columns item, venue,
  scope, start, end, reason, detail and retrieved_at. Done wins over a gap, whatever was written first. Where gaps lie over each
  other, the latest `now` gives reason and detail. A gap that is an instant has its own row, unless a done stretch holds it.
  Neighbouring gaps with the same reason, detail and `now` are shown as one stretch, also when they were given as several.
  With `since`, only rows that start in or after its month are read, so a joined gap is cut at the edge of that month.
- `.last_end(item: str, venue: str, scope: str, *, since: datetime | None = None) -> datetime | None` gives the greatest end of
  what is done, or None. With `since`, only rows from that month on are read, and None means nothing done since that month, which
  can also be "done, but earlier": ask again without `since`. It does not see holes before that end: `missing` finds them.

In `mark`, `mark_gaps`, `missing` and `last_end`, a blank `item` or `scope`, or one that is no text, raises `SchemaError`; `gaps` takes any `item`.
One of two rows with the same interval and `now` is read: a done one before a gap, then the first reason and detail in the order
of text. So mark the gaps of one stretch in one call: of two calls with one `now`, the reason that comes first in that order is
read, whichever call came first.

```python
from crypto_quant.coverage import Coverage, subtract
from crypto_quant.models import Gap

assert subtract((0, 10), [(2, 4), (8, 12)]) == ((0, 2), (4, 8))

record = Coverage(store)
day = (start, start + 24 * hour)
record.mark_gaps("bars", "demo", "AAA", [Gap(start, start + 4 * hour, "error", "no answer")], now=start + 25 * hour)
record.mark("bars", "demo", "AAA", (start, start + 3 * hour), rows=3, bytes=256, now=start + 26 * hour)

assert record.missing("bars", "demo", "AAA", day) == ((start + 3 * hour, start + 24 * hour),)
(gap,) = record.gaps("bars").itertuples()
assert (gap.start, gap.end, gap.detail) == (start + 3 * hour, start + 4 * hour, "error: no answer")
assert record.last_end("bars", "demo", "AAA") == start + 3 * hour
```

### crypto_quant.fetch

Loads the trades of options over a long time, one UTC day after the other, and goes on after a stop. The command
[`data fetch`](cli.md#data-fetch) is this module with the values of your file. The rows go to the table `trades`, and `coverage` has them
under the item `OPTION_TRADES`, which is `"option_trades"`.

**`fetch_trades(source: TradeSource, store: Store, *, scopes: Sequence[str], start: datetime, end: datetime, now: datetime, settle: timedelta, estimate_days: int, max_failed_days: int, min_free_gb: float, confirm: Callable[[Estimate], bool], free_bytes: Callable[[], int], progress: Callable[[int, int], None]) -> FetchReport`**

Asks for what `coverage` does not call done, up to `now`: all scopes of a day before the next day, the oldest day first. Each day is
stored before the next one is asked. No value has a default: the shipped ones are in `[recorder]`.

- `scopes`: what is asked of the source; [`option_scopes`](#crypto_quantprovidersderibit) makes those of Deribit.
- `settle`: how long after a trade the venue may still publish it, `BLOCK_DELAY` for Deribit. What lies between `now - settle` and `now` is
  stored and never recorded as done, so the next run asks for it again.
- `free_bytes` is asked before each day. Below `min_free_gb` (in 10^9 bytes) nothing is asked of the source, and what is left of each
  scope is recorded as a gap `disk`.
- `confirm` gets one `Estimate`, after the first `estimate_days` days on which a scope that was asked for the whole day gave a row, when days
  are left. False ends the run. Parts of days never measure.
- After `max_failed_days` failed days in a row of one scope, the run ends. A failed day was asked whole, gave no row and has a gap other
  than `empty`. A day of which only a part is missing is never one, so an old gap that cannot be healed does not keep a run from the new days.
  Days are in a row when they are neighbours in the calendar. Days that were not asked for stay missing.
- `progress` gets the days that are done and the days in all.

An exception of the source passes; the days before it are stored. Raises `ValueError` when `estimate_days` or `max_failed_days` is below
1, and what `Store` and `Coverage` raise.

**`FetchReport(rows: int, bytes: int, gaps: tuple[Gap, ...], days_done: int, days_left: int, stopped: Literal["", "estimate", "disk", "failures"], first_rows: Mapping[str, datetime], failed_days: Mapping[str, tuple[datetime, datetime]])`**

A day is one UTC day of one scope. `days_done` were asked and recorded, as done or as a gap; `days_left` were not asked and are still
missing. `bytes` are those of the files. `first_rows` has the earliest `period_end` of each scope that gave a row in this run.
After `"failures"`, `failed_days` has the scope that did not answer, with its first and its last failed day; else it is empty.

**`store_window(store: Store, venue: str, scope: str, window: Interval, batch: Batch, *, settled: datetime, now: datetime) -> Stored`**

The step for one window: writes the rows and the downloads, then the gaps, then what is done, in this order. So a stop between two of
them never leaves something called done that was not stored. A gap is cut to the window; one without a length there counts for the whole
window. What lies after `settled` is stored and not recorded.

**`Stored(rows: int, bytes: int, gaps: tuple[Gap, ...])`**

What it wrote. After `settled`, only gaps other than `empty` are in `gaps`. An `empty` one that begins less than an hour before `settled` and
goes on to the end of the window is recorded and not in `gaps`: it can still fill.

**`estimate(parts: Iterable[tuple[int, int, timedelta]], stored: int, free: int, min_free: int) -> Estimate`**

How much a download needs, from the days that it has loaded whole. `parts` has for each scope the bytes of its whole days, how many these
are and the time that is still missing, parts of days included. Each scope goes on at its own rate, bytes for a day; one without a whole day
takes the largest rate of the others. `stored` is what the download took so far. Raises `ValueError` when no scope has a whole day.

**`Estimate(bytes_expected: int, bytes_free_after: int, allowed: bool)`**

`bytes_expected` is for the whole, `stored` included, rounded up. `allowed` says whether `min_free` stays free.

```python
from crypto_quant.fetch import OPTION_TRADES, estimate, fetch_trades, store_window
from crypto_quant.providers.synthetic import SyntheticProvider, World

week = timedelta(days=7)
size = estimate([(7, 7, 9 * week)], stored=7, free=100, min_free=30)
assert (size.bytes_expected, size.bytes_free_after, size.allowed) == (70, 37, True)


class At:
    def now(self):
        return start + 48 * hour


invented = Store(Path("invented"))
market = SyntheticProvider(World(7, start=start, days=30), At())
report = fetch_trades(
    market,
    invented,
    scopes=["AAA"],
    start=start,
    end=start + 48 * hour,
    now=At().now(),
    settle=8 * hour,
    estimate_days=7,
    max_failed_days=3,
    min_free_gb=0,
    confirm=lambda size: size.allowed,
    free_bytes=invented.free_bytes,
    progress=lambda done, total: None,
)
assert (report.days_done, report.days_left, report.stopped) == (2, 0, "")
assert report.rows == invented.summary("trades").rows > 0
left = Coverage(invented).missing(OPTION_TRADES, "synthetic", "AAA", (start, start + 48 * hour))
assert left == ((start + 40 * hour, start + 48 * hour),)  # what may still change
again = store_window(
    invented, "synthetic", "AAA", left[0], market.trades("AAA", *left[0]), settled=start + 48 * hour, now=start + 56 * hour
)
assert again.gaps == ()
```

### crypto_quant.profiles

The folder of the shipped TOML files. It exports nothing: its `__all__` is empty. Today it holds one profile, `paper-free`. Read it with
[`profile_text`](#crypto_quantconfigloader).

```python
import crypto_quant.profiles

assert crypto_quant.profiles.__all__ == []
assert 'mode = "paper"' in profile_text("paper-free")
```

### crypto_quant.providers

The sources of data. The package exports nothing itself: its `__all__` is empty. Import from `base`, `binance`, `deribit`, `registry` and `synthetic`.
Three providers ship: [Binance](#crypto_quantprovidersbinance), [Deribit](#crypto_quantprovidersderibit) and an
[invented market](#crypto_quantproviderssynthetic). You can
[write one](#write-a-provider-of-your-own).

```python
import crypto_quant.providers

assert crypto_quant.providers.__all__ == []
```

### crypto_quant.providers.base

What a provider is. It fetches and does nothing else. Each kind of data is a small protocol, and each method returns a
[`Batch`](#crypto_quantmodels): the rows, the gaps and the downloads. A refused request or a missing day is a gap in the batch and a
line of the log, not an exception. A window is `[start, end)`.

Every provider has `name` and `licences`, one [`Licence`](#crypto_quantlicence) for each family of endpoints: that is the protocol
`Source`. The others add one method each. They are `runtime_checkable`: `isinstance(source, BarSource)` says whether an object has the
method, without a look at its signature.

| Protocol | Method | Table |
|---|---|---|
| `InstrumentSource` | `instruments()` | `instruments` |
| `BarSource` | `bars(spec, price_type, interval, start, end)` | `bars` |
| `FundingSource` | `funding(spec, start, end)` | `funding` |
| `OpenInterestSource` | `open_interest(spec, start, end)` | `open_interest` |
| `OptionChainSource` | `option_chain(asset_id)`, a live snapshot | `option_quotes` |
| `OptionHistorySource` | `option_history(asset_id, start, end)` | `option_quotes` |
| `TradeSource` | `trades(scope, start, end)`; scope is a specification, or an asset id for all its options | `trades` |
| `SeriesSource` | `series(series_id, start, end)` | `series` |
| `AssetSource` | `asset_daily(asset_id, start, end)` | `asset_daily` |
| `BookSource` | `book(spec, depth)`, a live snapshot | `book_snapshots` |
| `BookHistorySource` | `book_history(spec, depth, start, end)` | `book_snapshots` |
| `StatusSource` | `status()` | `venue_status` |

A protocol for live quotes and one for liquidations come with their first implementation.

**`Probe(start: datetime, end: datetime, interval: str, spec: InstrumentSpec | None, asset_id: str | None, series_id: str | None, open_interest_interval: timedelta | None)`**

What the [contract suite](#crypto_quanttestingdata) asks a provider for: a window, the interval of the bars, and one
instrument, asset and series. None means that the provider has none. It is frozen.

**`HttpLimits(requests_per_second: float, connect_timeout_s: float, read_timeout_s: float, request_max_s: float, max_body_mb: int, retries: int, backoff_s: float, rate_limit_wait_s: float, rate_limit_tries: int, max_wait_s: float, max_hold_s: float, clock_warn_s: float)`**

The table `[http]` of the file: how a provider asks. The [configuration reference](configuration.md) says what each key means. No field
has a default, since the file holds them. The registry gives it to the factory of a provider; one that sends requests keeps to it, and
goes slower where the venue allows less. The pace is that to one provider: one with two hosts asks them one after the other, or shares
the pace between them. It is frozen.

- `.of(table: Mapping[str, Any]) -> HttpLimits` takes the values of a checked table. It checks none of them: a missing or an unknown
  key is a `TypeError`.

```python
from crypto_quant.providers.base import HttpLimits

limits = HttpLimits.of(settings.table("http"))
assert (limits.requests_per_second, limits.retries) == (5, 3)
```

### crypto_quant.providers.registry

Providers by name. The registry builds one only when you allow it, and it keeps nothing between calls.

**`ProviderEntry(factory: Callable[[Mapping[str, Any], Env, HttpLimits], Source], licences: Mapping[str, Licence], needs_terms: bool, tables: tuple[str, ...], keys: Mapping[str, Key], probe: Callable[[Source], Probe], network: bool = True)`**

What the registry knows of a provider without building it.

- `factory` makes the provider from its TOML table, the [`Env`](#crypto_quantconfigsecrets) and the
  [`HttpLimits`](#crypto_quantprovidersbase) of the file. It sees no other table. A factory takes `(table, env, limits)`; one
  with other arguments is a `TypeError`.
- `licences` has one [`Licence`](#crypto_quantlicence) for each family of endpoints. An empty mapping is refused.
- `needs_terms` says that you have to accept terms. `tables` names the tables that it fills.
- `keys` are the [`Key`](#crypto_quantconfigschema) entries of its table `[providers.<name>]`, named by texts. Their fields must
  have the types of `Key`, and `enabled` and `accept_terms` take no `choices`. A provider that uses the network,
  has terms or has keys needs `enabled` (bool) and, with terms, `accept_terms` (date), both protected. Empty keys fit only a provider
  without network and without terms: it needs no table.
- `probe` gives the [`Probe`](#crypto_quantprovidersbase) of a built provider.

**`providers() -> Mapping[str, ProviderEntry]`**

The built-in providers (`synthetic`, `binance`, `deribit`) and those of the installed plugins. A plugin that cannot be loaded, gives no `ProviderEntry` or takes
a name that is taken is skipped with a warning.

**`build(name: str, settings: Settings, entries: Mapping[str, ProviderEntry] | None = None, *, today: date | None = None) -> Source`**

Makes a provider by name. Without `entries` it looks in the built-in providers first, then loads the code of the plugin of that
name only: building one provider runs no other plugin. An unknown name lists the installed names without loading them.
A plugin that `settings.unchecked` names is refused with a `ConfigError` that says why, before anything else.
The reasons and warnings about a plugin hold no user, password or query of a URL, and no value of the `Env`. What a factory raises
passes through `build` as it is.

It checks, in this order:

1. the table `[providers.<name>]` is there;
2. it says `enabled = true`;
3. where there are terms, `accept_terms` holds a date, written `YYYY-MM-DD`, that is not later than `today` (None means the local
   date, as for the check of a file);
4. every family of the provider has a licence.

A failure of 1, 2 or 3 raises `ProviderDisabledError`, whose message says what to write. Only you may accept terms: no tool writes
that date for you. An unknown name, a missing licence and keys that break the rule above raise `ConfigError`.

**`schema_for(data: Mapping[str, Any], schema: Schema = SCHEMA) -> Schema`**

The schema with the tables of the plugins that the data of a file names. `load_settings`, `doctor` and `config show` call it, and only when
the file has a table `[providers.<name>]` that the schema does not know, so plugin code is not imported at every start. A name that no plugin has
is an unknown table.

A plugin that is installed but cannot be used (it cannot be loaded, also when loading it ends in `SystemExit`, gives no `ProviderEntry`, or has keys that break the rule above)
does not make the file invalid, so one broken plugin does not stop the others or any command. Its keys in the schema are None: the
table is not checked, `load_settings` logs one warning with the reason, `doctor` reports it and leaves the table as it is, and only
`build` of that provider refuses. `doctor` has no value of its own for a key of a plugin: a missing one is left to you.

**`all_licences() -> Mapping[str, Licence]`**

The licence of every family of every provider, by `"provider:family"`, as [`output_class`](#crypto_quantlicence) takes it.

#### Write a provider of your own

A class with `name`, `licences` and the methods of one or more protocols, and a `ProviderEntry` that describes it. `AAA-INDEX` is an
invented series.

```python
from datetime import UTC, date, datetime

import pandas as pd

from crypto_quant import ProviderDisabledError
from crypto_quant.config.schema import Key
from crypto_quant.licence import Licence
from crypto_quant.models import Batch, Gap, conform, empty_frame, utc
from crypto_quant.providers.base import Probe, SeriesSource
from crypto_quant.providers.registry import ProviderEntry, build

LICENCE = Licence(storage="local", terms_url="https://example.invalid/terms", read_on=date(2026, 12, 25))


class Mine:
    name = "mine"
    licences = {"rest": LICENCE}

    def series(self, series_id, start, end):
        start, end = utc(start), utc(end)  # a time without a zone is refused
        if series_id != "AAA-INDEX":
            return Batch(empty_frame("series"), (Gap(start, end, "empty"),))
        stamp, after = datetime(2026, 1, 1, tzinfo=UTC), datetime(2026, 1, 2, tzinfo=UTC)  # one daily value
        outside = ((start, min(end, stamp)), (max(start, after), end))
        gaps = tuple(Gap(first, last, "empty") for first, last in outside if first < last)
        if not start <= stamp < end:
            return Batch(empty_frame("series"), gaps)
        row = {
            "venue": "mine", "source": "mine:rest", "series_id": series_id, "period_start": stamp, "period_end": stamp,
            "value": 1.0, "unit": "USD", "available_at": stamp, "first_seen_at": stamp, "retrieved_at": stamp, "pit": "rule",
        }
        return Batch(conform("series", pd.DataFrame([row])), gaps)


def probe(source):
    start, end = datetime(2026, 1, 1, tzinfo=UTC), datetime(2026, 1, 2, tzinfo=UTC)
    return Probe(start, end, "1d", None, None, "AAA-INDEX", None)


local = ProviderEntry(lambda table, env, limits: Mine(), Mine.licences, False, ("series",), {}, probe, network=False)
source = build("mine", load_settings("config.toml"), {"mine": local})
assert isinstance(source, SeriesSource)
window = probe(source)
assert len(source.series("AAA-INDEX", window.start, window.end).frame) == 1

# A provider that uses the network stays off until you allow it in the file.
keys = {"enabled": Key("bool", "Use this source", protected=True)}
online = ProviderEntry(lambda table, env, limits: Mine(), Mine.licences, False, ("series",), keys, probe)
try:
    build("mine", load_settings("config.toml"), {"mine": online})
except ProviderDisabledError as error:
    message = str(error)
assert "add the table [providers.mine]" in message
```

To make it known by name to `build`, the file and `doctor`, install it in a package that names the entry as an entry point of the
group `crypto_quant.providers`. The package itself is not changed.

```toml
[project.entry-points."crypto_quant.providers"]
mine = "my_package.provider:ENTRY"
```

A plugin is code that runs on your machine, with your rights and with the variables of your `.env`. Install only one that you trust.

### crypto_quant.providers.binance

The public data of Binance, without a key or an account: spot and USD-M futures. The registry holds it as `binance`, and builds it
when `[providers.binance]` says `enabled = true`, as the shipped file does. Using the data means accepting the
[terms](quickstart.md#services-without-an-account) of Binance. `build("binance", settings)` gives the provider; its two methods ask
the venue over the network, so this guide runs no example of them.

**`BinanceProvider(spot: Http, futures: Http)`**

Takes one HTTP client for each host of the venue; the client is private, so build the provider through the registry. It keeps
nothing between calls. `licences` holds `rest` (local use only) and `archive` (for the files that come with M1).

- `.instruments() -> Batch`: the spot pairs that trade and the contracts of USD-M futures. `valid_from` of a contract is its listing
  date, that of a spot pair the time of the snapshot. Left out without a word: what is not trading yet, and a spot pair in a break.
  Left out with a warning: a type or a state that the package does not know, and a symbol that no id can hold. A symbol that cannot
  be read is left out and is a gap. Without the funding information the perpetuals are left out, with a gap; a row of it that
  names no symbol is a gap too. A perpetual that the funding information misses is left out with a warning, and no gap, until its
  delivery has passed by the clock; then it is kept without a schedule, so that `changes` closes the stored version and keeps its
  schedule. `maintenance_tiers` is empty, and the fees are the standard ones.
- `.status() -> Batch`: one row of `venue_status`, item `system`, state `normal` or `maintenance`.

**`SPOT_PER_SECOND`**

The requests in a second to the spot host at most, a limit of the venue; `[http] requests_per_second` can only be lower in effect.

### crypto_quant.providers.deribit

Option chains and option trades of BTC and ETH, without a key. The registry holds it as `deribit`, and builds it only when
`[providers.deribit]` says `enabled = true` and `accept_terms` holds the day on which **you** read and accepted the
[terms](https://support.deribit.com/hc/en-us/articles/25944532191645-Deribit-Exchange-Membership-Terms-Deribit-FZE), which allow personal use only. The shipped file keeps it off. Its methods ask the venue over the network, so this
guide runs no example of them.

**`DeribitProvider(http: Http, history: Http)`**

Takes one HTTP client for `www.deribit.com` and one for `history.deribit.com`; the client is private, so build the provider through
the registry. `licences` holds `rest`: local use and automated fetching only. It asks for the options settled in the coin and in
USDC.

- `.settling_in(settlements: Iterable[str]) -> DeribitProvider`: one with the same clients whose chain holds `"coin"`, `"usdc"` or
  both. Anything else is a `ValueError`.
- `.option_chain(asset_id: str) -> Batch`: `"BTC"` or `"ETH"`. Rows of `option_quotes` as of the answer. The premium is in the coin,
  or in USDC for USDC-settled options; volatility is a fraction; `oi_base` is in coins and is 8 hours old. The venue gives no bid or
  ask volatility and no greeks here. A half that fails is a gap that names it (`BTC` or `BTC_USDC`) and the other half is kept;
  without the index, `index_price` is empty and a gap that begins `index btc_usd` or `index eth_usd` says so.
- `.trades(scope: str, start: datetime, end: datetime) -> Batch`: all options of one coin and settlement: `"BTC"`, `"ETH"`,
  `"BTC_USDC"` or `"ETH_USDC"`. Rows of `trades`; a block trade is available 8 hours after it happened. A window that starts more
  than 24 hours ago is read from the history host. What that host does not give does not cost the last day: the older part is a gap
  (`retired` when the venue has switched the host off, `empty` when it has no trade, else the reason of the failure) and the last day
  is read from the main host. After a refusal (`geo`, `rate_limit`) nothing else is asked. Pages that stop short leave one gap from
  the last stamp read to the end. Rows that cannot be read leave a gap for each stretch in which they may lie. The part of a
  window after the clock is a gap `empty` and is not asked for. When the time in the answer is more than `[http] clock_warn_s` behind our
  clock, the part from 8 hours before the time of the venue on is a gap `empty` too, because later trades can still come. Its rows are kept, and a failure in it stays a gap of its own. A window that was read less than 8 hours after its end can gain
  block trades later; read it again before you call it final.

Whether the history host answers for USDC, and from which day, is not known yet: an empty answer is a gap `empty` and a failure a
gap with its reason, for that half only; the last day comes from the main host either way.

**`parse_option(name: str) -> OptionName`**

Reads `BTC-5JAN27-100000-C`, or `BTC_USDC-5JAN27-100000-C` for one settled in USDC. Another text is a `SchemaError`.

**`OptionName(coin: str, expiry: datetime, strike: Decimal, option_type: Literal["C", "P"], settlement: Literal["coin", "usdc"])`**

What a name says; the expiry is at 08:00 UTC. It is a named tuple.

```python
from crypto_quant.providers.deribit import parse_option

named = parse_option("BTC_USDC-5JAN27-100000-C")
assert (named.coin, named.strike, named.option_type, named.settlement) == ("BTC", 100000, "C", "usdc")
assert named.expiry == datetime(2027, 1, 5, 8, tzinfo=UTC)
```

**`option_scopes(assets: Iterable[str], settlements: Iterable[str]) -> tuple[str, ...]`**

The scopes of `trades` for coins (`"BTC"`, `"ETH"`) and settlements (`"coin"`, `"usdc"`), such as the two lists of `[recorder]`. Something
else is a `ValueError`.

```python
from crypto_quant.providers.deribit import BLOCK_DELAY, option_scopes

assert option_scopes(["BTC", "ETH"], ["coin", "usdc"]) == ("BTC", "BTC_USDC", "ETH", "ETH_USDC")
assert BLOCK_DELAY == timedelta(hours=8)
```

**`BLOCK_DELAY`**

How late the venue may publish a block trade, which has the stamp of the trade itself.

**`PER_SECOND`**

The requests in a second that the venue allows. The pace to each host is `[http] requests_per_second` (5 as shipped), or this when
the file asks for more.

A test of these two methods against the venue runs with `pytest -m live` when the variable `CRYPTO_QUANT_TEST_CONFIG` names a file
in which you accepted the terms.

### crypto_quant.providers.synthetic

An invented market to test with: no network, no account, and the same numbers for the same seed. The registry holds it as `synthetic`,
with the seed 20260101 and a clock that stands at the end of day 80, so that it needs no table in your file.

```python
from crypto_quant.instruments import Specs
from crypto_quant.providers.registry import build
from crypto_quant.providers.synthetic import SyntheticProvider, World

source = build("synthetic", load_settings("config.toml"))
specs = Specs(source.instruments().frame)
day = datetime(2024, 1, 11, tzinfo=UTC)  # day 10
spec = specs.at("synthetic:spot:AAAUSDX", day).spec
batch = source.bars(spec, "trade", "1h", day, datetime(2024, 1, 12, tzinfo=UTC))
print(len(batch.frame))  # 21
print([(gap.start.hour, gap.end.hour, gap.reason) for gap in batch.gaps])  # [(5, 8, 'empty')]
```

**`World`**: `World(seed, start=2024-01-01 UTC, days=90)` draws every path once, over its whole length, and nothing in it changes
afterwards. `start` is a midnight in UTC. `end`, `seed`, `start` and `days` are attributes. A seed, start or length that no world can
have is a `SchemaError`.

**`SyntheticProvider(world: World, clock: Clock)`**

The world as a provider of the venue `synthetic`, with the source `synthetic:world`, whose licence allows everything. It serves only
what was available at `clock.now()`; give it a clock of your own. It has the methods of `InstrumentSource`, `BarSource`,
`FundingSource`, `OpenInterestSource`, `OptionChainSource`, `TradeSource`, `SeriesSource` and `StatusSource`.

`instruments()` gives every specification known at the clock, so after day 30 the perpetual of `BBB` has two rows. Read them with
[`Specs`](#crypto_quantinstruments). [`changes`](#crypto_quantinstruments) takes one row for each instrument and refuses such a
frame.

What the world holds. Days are counted from the start, from 0, and every number is invented.

| Thing | Content |
|---|---|
| Instruments | spot and perpetual of `AAA` and `BBB` against the stable coin `USDX`; a future of `AAA` that expires on day 90; 54 options of `AAA` (days 60, 90 and 120, 9 strikes), ids such as `synthetic:option:AAA-240301-60-C` |
| Ends and reuse | the perpetual of `CCC` ends on day 60; the spot of `DDD` ends on day 20 and its symbol is another coin from day 35 (`#2`) |
| Events | `USDX` falls to 0.90 dollars on day 45, so every price in `USDX` jumps; `BBB` pays funding every 4 h from day 30 instead of 8 h; the venue is down from 05:00 to 08:00 on day 10 |
| Bars | `1h` only; "trade", and for perpetuals and the future also "mark" and "index" |
| Funding, open interest | one rate at the end of each interval; open interest every hour, of perpetuals and the future |
| Trades | quiet hours are no gap; a block trade is known 8 hours late; `trades("AAA", ...)` gives those of all options |
| Series | `USDX-USD`, the dollar price of `USDX` |
| Options | `option_chain("AAA")` quotes the options that are alive, with prices in coin, Black-76 with a smile and its Greeks |

A window is `[start, end)` on `period_start` of bars and `period_end` of the other tables. A window without a time zone or reversed is
a `SchemaError`; an instrument, asset or series that the world does not have is a `DataNotFoundError`. Stretches without rows are
gaps: `empty` before the listing, after the clock and during the outage, `retired` after the end of an instrument. A call for something
that an instrument does not have, such as the funding of a spot, gives no row and a gap `empty`.

A block trade of the last 8 hours before the clock is not served yet, and no gap says so: ask for those hours again later.

The prices of the options (`bid`, `ask`, `mark`) are in coin. The Greeks are those of the value in `USDX`, without discounting:
`delta` per 1 `USDX` of the forward, `gamma` the change of `delta` per 1 `USDX`, `vega` per 1.0 of volatility (not per 1 %), and
`theta` per day, with a year of 365 days.

### crypto_quant.testing

Checks that a part of your own has to pass. Today there is one suite, for data providers. It needs no pytest. The package exports
the names of [`data`](#crypto_quanttestingdata): `Check`, `CheckResult`, `ContractFailure`, `data_checks` and `run_checks`.

```python
from datetime import UTC, datetime

from crypto_quant.providers.registry import build, providers
from crypto_quant.testing import data_checks, run_checks

source = build("synthetic", load_settings("config.toml"))
asked = providers()["synthetic"].probe(source)  # an instrument, an asset, a series and a window to ask for
results = run_checks(data_checks(source, asked, now=datetime(2026, 12, 25, tzinfo=UTC), entry="synthetic"))
print(len(results), all(result.passed for result in results))  # 65 True
```

### crypto_quant.testing.data

The contract suite of data providers.

**`data_checks(source: Source, probe: Probe, *, now: datetime, entry: str | None = None) -> tuple[Check, ...]`**

The checks of the [protocols](#crypto_quantprovidersbase) that the source follows. It asks the source for nothing; a check does when
it runs. The answer for the whole window is asked once per method and shared by the checks, because a real venue limits requests.
A `None` in the probe leaves out what needs it. Bars are asked with price type `trade`, funding only for a perpetual, open interest
not for a spot, trades for the instrument and for the asset, a book with a depth of 10. `now` is the time of the check: it decides only whether a licence is dated in
the future, that is, after the date in the time zone UTC+14.

A check is named `<table>.<check>`:

| Check | What a source has to do | Tables |
|---|---|---|
| `schema` | answer with a `Batch` whose rows pass [`conform`](#crypto_quantmodels): columns, types, time zones, unique keys | all |
| `has_rows` | give at least one row for the window of the probe: a source that gave no data was not tested | all |
| `as_asked` | give rows of the `instrument_id`, `price_type`, `interval`, `series_id` and `asset_id` that were asked, and bars with `period_end = period_start + interval` | where the question names one |
| `order_of_times` | `period_end <= available_at` for bars and for rows with `pit = "rule"`; `available_at <= retrieved_at` where `pit = "seen"` | all |
| `inside_window` | keep to `start <= time < end`, with `period_start` for bars and `period_end` else | asked by a window |
| `split_equals_whole` | give the same rows for two parts of the window as for the whole, and call missing in the parts what the whole calls missing | asked by a window |
| `gap_is_reported` | put each stretch without rows that is longer than one interval in a `Gap` | `bars`, `funding`, `open_interest` |
| `gap_is_reported` | answer a snapshot without rows with a gap | `instruments`, `option_quotes`, `venue_status`, `book_snapshots` |
| `source_named` | name in `source` a family that has a licence, as `"provider:family"` | all |
| `empty_is_not_an_error` | answer a window before the listing with no row, a gap and no exception | asked by a window |
| `naive_time_refused` | refuse a time without a zone with a `CryptoQuantError` or `ValueError` | asked by a window |

And two for the source. `source.licence_record`: each family has a `Licence`, with the URL of the terms and a date that is not in the
future. `source.name`: the `name` of the source is `entry`, the name under which it is registered. It stands in the store as the venue of what
was asked, so [`data fetch`](cli.md#data-fetch) refuses a source with another name. Without `entry` this check is left out;
`crypto-quant providers test` always has it.

- `split_equals_whole` leaves out `retrieved_at` and `first_seen_at`, and `available_at` where `pit = "seen"`: they belong to the
  call. Rows are compared exactly. Of the gaps it asks one direction only: each stretch that the whole answer calls missing, the parts
  have to call missing too, with the same reason. A part may name more, and may leave out a stretch that is shorter than one
  interval (one hour for a table without one). So one gap for each missing row passes, and so does one long gap.
- The interval of the stretches is `probe.interval` for bars, `probe.open_interest_interval` for open interest (None: not checked)
  and `interval_h` for funding. **`interval_h` of a funding row is the interval that ends at its `period_end`**, so a stretch is
  measured by the later of its two rows; where the interval changes, a gap for the row of the switch may use either interval. The funding interval that still runs at the clock of the source needs no gap.
- A gap for a missing bar reaches to the end of that bar, `period_start + interval`, or to the end of the window. A gap without
  length covers no missing row; it is enough only for a snapshot without rows.
- `period_end` of funding is the nominal stamp of the schedule, and the stamps are compared exactly; the late stamp of a venue
  belongs in `ts_raw`.
- "Before the listing" is the day before `valid_from` of the instrument when the venue gave that date; else, and for an asset or a
  series, a day of the year 1900.

**`run_checks(checks: Iterable[Check]) -> tuple[CheckResult, ...]`**

Runs every check. It never raises for what a check or the source raises: that becomes a failed result with its type and text.

**`Check(name: str, run: Callable[[], None])`**

`run()` returns when the source passes, and raises `ContractFailure` when not. `ContractFailure` is a `CryptoQuantError` and an
`AssertionError`; its message says what was asked, what was found and what is expected. An error of the source can name a key in
a URL, so the message of a check of `data_checks` holds no user, password, query or fragment of any URL, and the failure has no
chain to the original error, which pytest would print. Where an `@` could end a password or stand in the query, the host
goes too and the URL shows as `scheme://***`. A URL in quotes `'` ends at the closing quote, so the text after it stays,
unless an `@` follows before the next blank: then the quote may stand in a password. Of a long
message only the first 4,000 characters are shown, with a note of how many are missing.

Two rules say what else counts as a value of the `Env`:

- **A value that is a URL** (`scheme://...`) counts with its parts: the user, the password, each segment of the path and each
  value of the query, and the fragment, of at least 6 characters. Never the scheme or the host, so a message still says where it
  failed. **A list** counts with each of its items, between blanks, commas, semicolons or quotes `"`, and with the parts of each of
  its URLs. **A value of several lines**, such as a PEM key, counts with each line, also when it stands in one line with a literal
  `\n` between; its `-----BEGIN ...-----` and `-----END ...-----` lines stay.
- **A variable of the real environment whose name is that of a secret** is known from the start, asked for or not: a part of the
  name between underscores is or ends in `KEY`, `SECRET`, `TOKEN`, `PASSWORD`, `PASSWD`, `PASSPHRASE`, `CREDENTIAL`,
  `MNEMONIC`, `PRIVATE` or `AUTH`, also in the plural and with digits after it, in any case (`API_KEY`, `APIKEY`, `API_KEYS`,
  `API_KEY2`). The path in a variable such as `SSH_AUTH_SOCK` is hidden too: no value is looked up as a file. A value shorter than
  6 characters stays.

What the filter cannot do:

- Without an `Env`, as with `data_checks` and `run_checks` in your own tests, a key in the path of a URL is not found, nor what
  follows a blank in a query that is not percent-encoded, nor, when the URL stands in quotes `'`, what follows a `'` in the query
  that has one of `, : ; ) ] }` after it.
- A value of the `Env` shorter than 6 characters is left alone.
- A secret of the real environment under another name that nobody asked for with `get` is not known.
- Every other value of `.env` is hidden wherever it stands, also an ordinary word or a host name. A value is found by its letters
  and digits, whatever signs stand between them: the value `100000` also hides `10:00:00`.
- Beyond the two rules only a value as a whole is found: a message that holds another part of a key shows that part.
- A value that stands directly after a bare `%`, begins with two hexadecimal digits and is itself escaped can stay.
- In a value that is a URL, a user name in small letters with a dot, whose password begins with `/`, can be taken for the host.
- A secret in another coding, such as the base64 of `user:password` or a hash, is not found.

**`CheckResult(name: str, passed: bool, detail: str)`**

What `run_checks` gives for each check.

#### Test your own provider

With pytest, each check is one case. Put this in a test file of your package, such as `tests/test_contract.py`, and import your
own provider and probe there. Here they are `Mine` and `probe` of the [example above](#write-a-provider-of-your-own).

```python
from datetime import UTC, datetime

import pytest

from crypto_quant.testing import data_checks

NOW = datetime(2026, 12, 25, tzinfo=UTC)  # or datetime.now(UTC)


@pytest.mark.parametrize("check", data_checks(Mine(), probe(Mine()), now=NOW, entry="mine"), ids=lambda check: check.name)
def test_the_contract(check):
    check.run()
```

Without pytest:

```python
results = run_checks(data_checks(Mine(), probe(Mine()), now=NOW, entry="mine"))
print([f"{result.name}: {result.detail}" for result in results if not result.passed])  # []
```

Once a provider is installed and allowed in your file, `crypto-quant providers test NAME` runs the same checks on it.

## Planned

**Nothing below this line can be run or imported today.** It is taken from the
[design](superpowers/specs/2026-12-24-crypto-quant-design.md) and [llms-full.txt](../llms-full.txt), in the order of the
[roadmap](roadmap.md). Names can still change until the code exists.

- A Python example appears only where these two documents give the call. Where they do not, the text says what the service will do and shows
  the planned command, or a worked number. The [command line guide](cli.md#planned) explains each planned command and its options.
- **Real orders are impossible today.** The [roadmap](roadmap.md) says what has to come first.
- [Only you accept the terms](quickstart.md#accounts-at-the-providers) of a source or a venue.
- The studies are measurements, each with an interval and the number of trials. None of them promises a gain.

### M0c: recorder and first real data

#### Recorder

Some data cannot be fetched later, such as the option chain of this hour. The recorder will take one snapshot of each item in
`[recorder] items` and exit. A timer of your system calls it every hour. `schedule` prints that timer, and you install it. A
missed hour is stored as a gap. The design gives no Python call for one pass, so the example is the command.

```text
planned: M0c - not available yet
crypto-quant record
crypto-quant schedule
```

#### Charts

One chart template, light and dark, and two functions for notebooks. Both read the sources of the data and pick the form that the
licences allow: an interactive chart, a picture, or only a text that says how to see it at home. They need the extra `viz`. The functions
that draw a chart will take a table and return a plotly `Figure`; their names are not in the design.

```python
# planned: M0c - does not run yet
from crypto_quant.charts import show, show_table

show(fig)  # fig: a chart that knows its sources
show_table(aggregate)  # aggregate: a summary table, never raw rows
```

### M1: free market data

#### Free data

Providers of spot and perpetual bars, funding, open interest, volatility indices, interest rates, exchange rates and coin supply. Design
[7.2](superpowers/specs/2026-12-24-crypto-quant-design.md#72-providers-in-v1) lists them, and says which need your consent to their terms.
The provider `csv` will read files that you downloaded yourself. From M1 on the services also enforce the licences: an index
refuses a source that does not allow one.

```python
# planned: M1 - does not run yet
from crypto_quant.providers.registry import build

binance = build("binance", settings)
bars = binance.bars(spec, "trade", "1h", start, end)
funding = binance.funding(spec, start, end)
interest = binance.open_interest(spec, start, end)
```

#### Point-in-time reads

Every join of the package will go through `as_of`. It takes only rows that could be known at `t`, picks the latest period and then the
latest version, and returns the value and its age. A value older than `max_age` becomes missing.

```python
# planned: M1 - does not run yet
from crypto_quant.asof import as_of

found = as_of(rows, t, latency, max_age)  # the value and its age
```

#### Data quality

Compares bars with a reference, the median of at least two other venues, and returns flags: `outage`, `flat_tail`, `outlier`, `unit`,
`duplicate` and `crossed`. It never changes the data. A study says what it left out.

```python
# planned: M1 - does not run yet
from crypto_quant import quality

flags = quality.check(bars, reference)
```

#### Calendars and universe

Calendars will know when an instrument trades. The universe will choose the instruments of a study for each date, from what was known on
that date, dead coins included. A list made today holds only the survivors and makes a study look too good. The design gives no
Python call and no command for these two.

```text
planned: M1 - not available yet
example: AAA is listed all year, BBB ends on 2025-06-30
         universe on 2025-05-31: AAA, BBB
         universe on 2025-07-31: AAA
```

### M2: backtests and validation

#### Ledger

The one book of the truth. Both backtest engines and live trading must agree with it. It will keep one wallet for each currency, and store
every part of a change: price, funding, borrow, fees, slippage, currency of the collateral, liquidation and forced reduction. The design
gives the formulas and no Python call. For a linear contract:

```text
planned: M2 - not available yet
fill of dn at p      cash change = dn * m * (mark - p) - fee * |dn| * m * p
mark moves           cash change = n * m * (mark_new - mark_old)

example: buy 2 AAA at 50,000 with a mark of 50,000 and a fee of 0.0005
         cash change = 2 * (50,000 - 50,000) - 0.0005 * 2 * 50,000 = -50
```

#### Funding

Books the funding payments of perpetuals at the times and prices of each venue, on the position held just before the stamp. A rate above
zero means that longs pay. A missing payment is a gap, never a zero.

```text
planned: M2 - not available yet
linear contract      cash change = -n * m * price * rate

example: long 2 AAA, mark price 50,100, rate 0.0001
         cash change = -2 * 50,100 * 0.0001 = -10.02
```

#### Margin and liquidation

Computes the price at which a position is liquidated, for isolated and for cross margin, always from the mark price. For a linear contract
with isolated margin, `q` is the size, `P0` the entry price, `W` the margin and `mm` the maintenance rate:

```text
planned: M2 - not available yet
long    (q * P0 - W) / (q * (1 - mm))
short   (W + q * P0) / (q * (1 + mm))

example: q = 2, P0 = 50,000, W = 10,000, mm = 0.005
         long 45,226.13   short 54,726.37
```

#### Strategy

A strategy is a class with a name, a lookback and one method. The method gets what was known at that time and returns targets. It reads no
clock and no file, and takes random numbers only from `ctx.rng`. How a strategy reads its data from the context is not specified yet, so the
example does not show it.

```python
# planned: M2 - does not run yet
from datetime import timedelta

from crypto_quant.strategy import Context, Targets


class HalfAndHalf:
    name = "half_and_half"
    lookback = timedelta(days=30)

    def on_bar(self, ctx: Context) -> Targets:
        return Targets(
            decided_at=ctx.now,
            weights={"demo:spot:AAAUSDX": 0.5, "demo:spot:BBBUSDX": 0.5},  # share of equity; absent = keep, 0 = close
            stops={"demo:spot:AAAUSDX": 0.10},  # distance of the stop as a fraction; absent = the value of [guards]
        )
```

#### Planner and orders

The planner turns targets into order requests. It applies the lot, the tick, the minimum size and a band in which nothing is traded.

```python
# planned: M2 - does not run yet
from crypto_quant import planner

requests = planner.plan(targets, positions, equity, prices, specs, band)  # a list of OrderRequest
```

An `OrderRequest` is plain data with exact numbers. Making one sends nothing.

```python
# planned: M2 - does not run yet
from decimal import Decimal

from crypto_quant.brokers.types import OrderRequest

request = OrderRequest(
    client_id="CQ" + "0" * 26,
    instrument_id="demo:spot:AAAUSDX",
    side=side,  # the values of Side are not in the design
    qty=Decimal("0.5"),
    quote_qty=None,
    type="LMT",
    limit_price=Decimal("100.00"),
    trigger_price=None,
    trigger_by=None,
    role="entry",
    protects=None,
    close_position=False,
    tif="GTC",
    post_only=False,
    reduce_only=False,
    expires_at=None,
    reason="example",
)
```

#### Runner

Connects a strategy, the planner and the ledger. It is passive: the clock of the engine calls it, and the same code decides in a
backtest, on paper and live. You start a run by its name in the TOML file; you do not call the runner in a study.

```python
# planned: M2 - does not run yet
requests = runner.on_decision(ctx)  # runner: a Runner; the result is a list of OrderRequest
```

#### Backtest

The fast engine. It will take a matrix of target weights, or call your strategy row by row, and compute every asset at once on the
processor or the GPU. It decides on one bar and fills on a later one. The result holds funding, fees, slippage and delistings. The documents give
no Python call.

Two more modules belong to M2: `sweep` and `performance`. The documents give only their names and do not describe them yet.

```text
planned: M2 - not available yet
crypto-quant backtest
crypto-quant sweep
```

#### Simulate

The event engine. It runs the same strategy order by order on NautilusTrader, with stops, latency and a limit on the traded volume. It will
need the extra `trade`. Its result must agree with the ledger, and with the fast engine within a stated tolerance. The documents give no
Python call.

```text
planned: M2 - not available yet
crypto-quant simulate
```

#### Validation

Asks whether a result could be luck: deflated Sharpe ratio, Reality Check, SPA test, probability of overfitting, block bootstrap,
walk-forward with a purge, and combinatorial cross-validation. It needs the number of configurations that you tried. The documents give no
Python call.

```text
planned: M2 - not available yet
crypto-quant validate
```

#### Study protocol

`study.Study` will hold the plan of a study before its result exists. The plan is hashed, so that a later change shows. The verdict is
supported, refuted or inconclusive. The design lists what the plan holds, but not the names in Python:

```text
planned: M2 - not available yet
question             does a trend rule on AAA beat holding AAA?
null                 it does not
main metric          difference in Sharpe ratio
sample, holdout      2022 to 2024, 2025
universe             AAA only
number of trials     12
costs                fees, slippage, funding
refuted when         the interval of the metric includes zero
placebo              the same rule on shuffled days
data                 the list of the rows used
```

### M3a: studies and pipelines

The research services are pure: tables or arrays in, results out. Each one also gets a command. The documents give no Python call for them
yet. Design [9](superpowers/specs/2026-12-24-crypto-quant-design.md#9-research-services-in-v1) has the methods and what the research
found.

#### Trend

Measures the trend of a price over 14, 28, 56 and 112 days, each divided by its volatility, and averages them. It holds no short
position by default. The result is always shown beside simply holding the coin at equal volatility. The research found no significant
advantage over that after 2023.

```text
planned: M3a - not available yet
crypto-quant trend
```

#### Carry

Measures what a hedged position earns from funding, or from the distance between a future and the spot price. The return counts the
capital of both legs and is compared with a treasury bill. `--forecast` compares a forecast of the funding with "no change".

```text
planned: M3a - not available yet
crypto-quant carry
crypto-quant carry --forecast
```

#### Volatility

Measures volatility from 5-minute bars and forecasts it for the next day, beside a simple baseline. `--target` computes the exposure that
holds a chosen volatility. That controls risk; the research found no better Sharpe ratio from it.

```text
planned: M3a - not available yet
crypto-quant vol
crypto-quant vol --target
```

#### Tail risk

Estimates large losses with filtered historical simulation and extreme value theory, tests the estimates, and replays the stress periods of
crypto from 2020 on.

```text
planned: M3a - not available yet
crypto-quant risk
```

#### Pipelines

A list of steps in the TOML file, run by name. Each finished step is remembered, and `--resume` continues after it. No step can turn on
live trading. The same milestone adds commands that write, list and check a strategy of your own.

```text
planned: M3a - not available yet
[pipelines.daily]
steps = ["data fetch", "data gaps", "backtest", "report"]
strategy = "trend"
on_error = "continue"
```

```text
planned: M3a - not available yet
crypto-quant run daily
crypto-quant run daily --resume
crypto-quant status
crypto-quant strategy new
crypto-quant strategy check
```

### M4: paper trading

#### Paper trading

Runs a strategy on the live public data of Binance and OKX with invented money. It reads no key and builds no client that could send a real
order. Paper uses the same path as every later mode: check, write to the journal, then send. The documents give no Python call.

```text
planned: M4 - not available yet
crypto-quant paper
```

#### Trade

Runs, watches and stops a run. `trade plan` will show the orders without sending them. Limits, a daily loss limit and a `HALT` file stop new
risk. After a crash the run first compares its journal with the venue. In M4 only paper runs exist.

```text
planned: M4 - not available yet
crypto-quant trade plan
crypto-quant trade run trend
crypto-quant trade status
crypto-quant trade halt
```

Behind it is the protocol `Broker`, the same for every venue. It has no method to withdraw, transfer or borrow. A refused order comes
back as a state, not as an error. These methods only read:

```python
# planned: M4 - does not run yet
def report(broker):  # broker: an object with the protocol Broker
    print(broker.capabilities())
    print(broker.positions())
    print(broker.balances())
    print(broker.open_orders())
```

M4 also brings three modules without a Python call in the documents. `schedule` splits a large order into small ones; it is not the
command of the same name, which prints a timer. `tca` measures what the execution cost. `counterparty` shows how much you would lose if
a venue froze. `testing` gets a suite for brokers: lost answers, late fills and stops that must be placed again.

#### Alerts and records

Alerts go to Telegram, e-mail or ntfy. A message holds no key, no account and no balance, and nobody can trade by answering it. The
TOML file holds only the names of the variables with the tokens. A heartbeat tells an outside service that the machine is alive.
`records export` will write the trades of a month for your tax report; it computes no tax.

```text
planned: M4 - not available yet
crypto-quant test alerts
crypto-quant records export --month 2027-01
```

### M3b: index, factors, portfolio and API

#### Index

Builds an index from rules in a TOML file: which coins may enter, how they are ranked and weighted, and the largest share of one coin. It
returns the level with and without costs. The documents give no Python call.

```text
planned: M3b - not available yet
crypto-quant index
```

#### Factors

Sorts coins by momentum, size, volatility, largest daily return, illiquidity or carry, and measures the difference between the ends. It
shows the range over many ways to sort, and how much depends on one coin or one month. The documents give no Python call.

```text
planned: M3b - not available yet
crypto-quant factors
```

#### Portfolio

Computes weights: inverse volatility, equal risk contribution, or hierarchical risk parity, with a band in which nothing is traded. The
research found that no rule wins. The documents give no Python call.

```text
planned: M3b - not available yet
crypto-quant portfolio
```

#### Dated futures and paid data

Joins dated futures without counting a roll as a return, and adds the basis of the CME futures. Two paid sources are optional and off:
Databento and Tardis. You buy the data, never the package. A source that charges for each request refuses above your `max_cost_usd`.

```text
planned: M3b - not available yet
[providers.databento]
enabled = false
accept_terms = ""                       # the date on which you accepted them
api_key_env = "DATABENTO_API_KEY"       # the name of the variable, never the key
max_cost_usd = 0
```

#### HTTP API

Serves the research services and read-only data to programs on your own machine, at `127.0.0.1:8766`, under `/v1/`. It has no route for
orders, for the wallet, or for raw rows that may not be shared. It will need the extra `api`. The single routes are not in the documents
yet.

```text
planned: M3b - not available yet
crypto-quant serve
```

### M5a: exchanges in their demo systems

#### Exchanges in demo

Runs a strategy on a simulated account at a venue: spot at Binance and OKX, and CME crypto futures at Interactive Brokers. The
[quickstart](quickstart.md#exchanges-in-demo) shows how to make the demo accounts. `test execution` runs the whole life of an
order in the demo account: entry, stop, restart, exit. It works in demo only.

```text
planned: M5a - not available yet
[execution.binance]
enabled = false
products = ["spot"]
api_key_env = "BINANCE_API_KEY"
api_secret_env = "BINANCE_API_SECRET"
```

```text
planned: M5a - not available yet
crypto-quant test execution binance
```

### M5b: swaps from your own wallet

#### Wallet

Prepares a swap on Base or Polygon through KyberSwap. A guard compares it with your intent and with an independent price, and a page on your
own machine shows it. You confirm every approval and every swap in MetaMask. A coin that you buy this way has no stop.

- The package never asks for a private key. Never type or share your seed phrase.
- [KyberSwap](quickstart.md#kyberswap) is off by default: its terms contradict each other. Only you can read them and decide.

```text
planned: M5b - not available yet
crypto-quant wallet quote
crypto-quant wallet swap
crypto-quant wallet allowance
crypto-quant wallet revoke
```

Another swap service will be a class with the protocol `SwapQuoter`, and another wallet a class with the protocol `Signer`. A wallet
only shows and passes on; every check stays in the package.

```python
# planned: M5b - does not run yet
def ask(quoter, chain, sell, buy, amount: int):  # quoter: an object with the protocol SwapQuoter
    return quoter.quote(chain, sell, buy, amount)  # a SwapQuote; nothing is signed or sent


class MyWallet:  # the protocol Signer
    def run(self, desk) -> None:  # desk: a SwapDesk; it makes every check
        ...
```

M5b also adds the live price of USDC in dollars from Bitstamp and Chainlink, used at once and not stored. Both stay off until you
accept their terms.

```python
# planned: M5b - does not run yet
from crypto_quant.providers.registry import build

price = build("bitstamp", settings).quote("USDC", "USD")  # a Quote
```

What follows M5b has an approved spec for each milestone, listed in design [17](superpowers/specs/2026-12-24-crypto-quant-design.md#17-milestones).

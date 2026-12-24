# M0a: Skeleton and Configuration Implementation Plan

> The design was approved on 2026-12-24. A change of the design changes this plan first.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** An installable `crypto_quant` package with its tooling, and a configuration that a user can create, check and repair from the command line.

**Architecture:** One strict schema, held as data, drives everything: validation, the shipped profile, `doctor`, `init` and the reference page in the docs. Every function takes the schema as an argument, so later milestones add tables without touching the machinery. The loader returns an immutable `Settings`; secrets come from the environment or `.env` and never enter it.

**Tech Stack:** Python 3.13, uv, hatchling, typer, rich, tomllib (reading), tomlkit (editing), python-dotenv, pytest, ruff, pyrefly.

**Spec:** [`docs/superpowers/specs/2026-12-24-crypto-quant-design.md`](../specs/2026-12-24-crypto-quant-design.md), sections 3, 4 (Packaging), 5.1, 13, 14 and 17 (row M0).

**Milestone M0 is three plans.** M0a (this one): skeleton, configuration, `init`, `doctor`. M0b: time and instrument model, storage, synthetic world, licences, contract suites. M0c: Binance and Deribit providers, `record`, `schedule`, charts. M0b and M0c start from the interfaces below. One pull request closes all three.

## Global Constraints

- `requires-python = ">=3.13"`; CI on Windows and Linux with Python 3.13 and 3.14; MIT licence.
- Core dependencies: `numpy, pandas, pyarrow, requests, typer, rich, tomlkit, python-dotenv`. A dependency enters `pyproject.toml` in the task that first imports it.
- Distribution `PyCryptoQuant`, import `crypto_quant`, command `crypto-quant`, repository `https://github.com/fortalbrz/crypto_quant`.
- Generic modules are copied from the local checkout of the sister project `commodities_quant` and adapted; no dependency on that package. Read each file before copying it. That checkout is read-only here.
- pytest with 90 % branch coverage; `make check` runs format, lint, types, tests in that order.
- "No default is hidden in code": a default exists only in a shipped profile. A missing key and an unknown key are errors.
- Every exception derives from `CryptoQuantError`.
- Exit codes: 0 done, 1 failed, 2 wrong use, 3 configuration, 4 done with gaps, 5 refused by a guard.
- Configuration files are read with `read_bytes().decode("utf-8-sig")` and written as encoded bytes, never in text mode: Windows would turn `\r\n` into `\r\r\n`.
- Secrets never appear in the TOML, a log, an exception text, a `repr` or a digest.
- `doctor` "**never** enables live, raises or invents a limit, loosens a guard or accepts terms".
- English in code and docs. No name, e-mail, private path or machine name of the author in any committed file. The only exception is the name, without an e-mail, in `LICENSE` and in the author field of `pyproject.toml`, as in the sister project.

## Review Focus

1. A file saved by PowerShell starts with a byte order mark: it must load, not fail at "line 1, column 1" (Task 5).
2. A Windows path in double quotes: `"D:\data"` and `"C:\Users\me"` are invalid TOML, while `"D:\temp"` loads silently with a tab in it. Each must give a message that says to use single quotes or `/`, with file and line (Task 5).
3. `CRYPTO_QUANT_CONFIG` names a file that does not exist: an error that names the variable, never a silent fall to `./config.toml` (Task 5).
4. A misspelled protected key such as `acept_terms = "2026-12-01"`: `doctor` must explain it and must not rename it, because that would accept terms by a typo fix (Task 7).
5. `doctor` or `init` interrupted, or refused at the prompt: the user's file is unchanged, byte for byte (Tasks 7 and 9).

## File Structure

| File | Responsibility |
|---|---|
| `pyproject.toml`, `ruff.toml`, `Makefile`, `dist.cmd`, `.python-version`, `.github/workflows/ci.yml`, `release.yml` | tooling, copied and adapted |
| `src/crypto_quant/__init__.py`, `errors.py` | version, public errors |
| `src/crypto_quant/backend.py`, `special.py`, `_ui.py` | copied modules |
| `src/crypto_quant/config/schema.py` | `Key`, `Schema` with its cross-table `rules`, `SCHEMA`, `validate`: what a file may contain |
| `src/crypto_quant/config/secrets.py` | `Secret`, `Env`, `read_env`: environment and `.env` |
| `src/crypto_quant/config/loader.py` | `locate`, `read_document`, `load_settings`, `Settings` |
| `src/crypto_quant/config/doctor.py` | `repair` (text in, text out), `check_machine` |
| `src/crypto_quant/config/wizard.py` | `Answers`, `build_config`, `env_template` |
| `src/crypto_quant/config/reference.py` | `render_reference`: the schema as Markdown |
| `src/crypto_quant/profiles/paper-free.toml` | the shipped defaults |
| `src/crypto_quant/cli/__init__.py`, `cli/_app.py`, `cli/config_cmds.py` | the shell around them, no logic |
| `docs/configuration.md` | generated by `reference.py`, checked by a test |

`config/secrets.py` replaces the name `dotenv` of design 5.1, so that no module of ours carries the name of the library.

---

### Task 1: Skeleton, tooling and errors

**Files:**
- Create: `pyproject.toml`, `ruff.toml`, `Makefile`, `dist.cmd`, `.python-version` (`3.13`), `CHANGELOG.md`, `.github/workflows/ci.yml`, `.github/workflows/release.yml`, `src/crypto_quant/__init__.py`, `src/crypto_quant/errors.py`, `src/crypto_quant/py.typed`
- Modify: `.gitignore`
- Test: `tests/__init__.py`, `tests/conftest.py`, `tests/test_errors.py`, `tests/test_imports.py`, `tests/test_release.py`

**Interfaces:**
- Produces: `crypto_quant.__version__ = "0.1.0.dev0"`; `CryptoQuantError(Exception)`; `BackendError`, `ConfigError`, `DependencyError(CryptoQuantError, ImportError)`, `DataNotFoundError` (all `CryptoQuantError`); `ConfigMissingError(ConfigError)`.

- [ ] **Step 1: Copy the tooling files** from the sister project and change only this:
  - `pyproject.toml`: `name = "PyCryptoQuant"`, classifiers for Python 3.13 and 3.14, URLs of the new repository, `[project.scripts] crypto-quant = "crypto_quant.cli:main"`, no `cli` extra, no `tomli`; extras `stats`, `api`, `viz` (`plotly`), `gpu`, and `all = ["PyCryptoQuant[stats,api,viz]"]`; markers `live`, `demo`, `paid`, `ibkr_paper`, `fork`, `gpu`, all six excluded in `addopts`; `dependencies = []` for now.
  - `ruff.toml`: `target-version = "py313"`, `known-first-party = ["crypto_quant"]`; per-file ignore `"tools/*.py" = ["INP001"]` (implicit namespace package), because `tools/` is no package.
  - `Makefile`: `sync fmt lint typecheck test check cov live gpu gpu-remote build dist-check clean`; `gpu-remote` runs `$(RUN) python tools/gpu_remote.py`; no notebook targets yet.
  - `ci.yml`: Python 3.13 and 3.14 on both systems, the type check once, as in the sister workflow; `uv sync --extra stats --extra api --extra viz`; the variable `COMMODITIES_QUANT_DEVICE` goes.
  - `dist.cmd`: the wheel pattern is `pycryptoquant-*.whl` (named after the distribution, not the import), the command `crypto-quant`.
  - `release.yml`: package name and version path.
  - `.gitignore`: add `config.toml`, `config.toml.bak-*`, `data/store/`, `data/journal/`.

  - `src/crypto_quant/__init__.py` with `__version__`: hatchling reads the version there, so `uv sync` fails without it.

- [ ] **Step 2: Write the failing tests.** `tests/conftest.py` has two autouse fixtures, as in the sister project: one removes `CRYPTO_QUANT_CONFIG` and `CRYPTO_QUANT_LIVE_ACCOUNT` from the environment (a developer who has them set must not have the real file read or repaired by a test), one removes the variables that force colour.

```python
# tests/test_errors.py
@pytest.mark.parametrize("name", ["BackendError", "ConfigError", "ConfigMissingError", "DataNotFoundError", "DependencyError"])
def test_every_error_derives_from_the_base(name):
    assert issubclass(getattr(errors, name), errors.CryptoQuantError)

def test_a_missing_file_is_a_configuration_error():
    assert issubclass(errors.ConfigMissingError, errors.ConfigError)

# tests/test_release.py
def test_version_is_the_same_everywhere():
    assert importlib.metadata.version("PyCryptoQuant") == crypto_quant.__version__

def test_private_files_are_ignored():
    for name in ("config.toml", "config.toml.bak-20270101-000000", ".env", "data/store/x.parquet"):
        assert subprocess.run(["git", "check-ignore", "-q", name], cwd=ROOT).returncode == 0
```

`tests/test_imports.py` is the sister project's test with the package renamed and the floor of 15 modules set to 1; Task 10 raises it to 12.

- [ ] **Step 3: Run them to make sure they fail**

Run: `uv sync --all-extras; uv run pytest -x --no-cov`
Expected: FAIL, `crypto_quant.errors` does not exist

- [ ] **Step 4: Write `errors.py`** with the classes above, one docstring each

- [ ] **Step 5: Run the gate**

Run: `make check`
Expected: ruff, pyrefly and pytest pass; coverage at least 90 %

- [ ] **Step 6: Commit** with `build: add package skeleton and tooling`

### Task 2: Copied modules `backend`, `special`, `_ui`

**Files:**
- Create: `src/crypto_quant/backend.py`, `src/crypto_quant/special.py`, `src/crypto_quant/_ui.py`
- Test: `tests/test_backend.py`, `tests/test_special.py`, `tests/test_ui.py` (from the sister project where they exist)

**Interfaces:**
- Produces: `DEVICES = ("cpu", "cuda")`; `array_module(device: str) -> ModuleType`; `gpu_available() -> bool`; `to_numpy(array) -> np.ndarray`; `_ui.table`, `kv_table`, `show`, `ok`, `warn`, `problem`, `info`, `error`, `console`.

- [ ] **Step 1: Copy the tests first and change them.** The device is always an argument that comes from `[compute] device`; the environment variable and the value `auto` of the sister project are gone. The tests that need a real card (parity with the CPU) get `@pytest.mark.gpu` and keep their skip; the sister project marks none, and the remote runner selects by that marker. Add:

```python
def test_there_is_no_hidden_device_choice(monkeypatch):
    monkeypatch.setenv("CRYPTO_QUANT_DEVICE", "cuda")
    assert array_module("cpu") is np

def test_unknown_device_names_the_valid_ones():
    with pytest.raises(BackendError, match="cpu, cuda"):
        array_module("auto")

def test_cuda_without_cupy_names_the_extra(monkeypatch):
    monkeypatch.setitem(sys.modules, "cupy", None)
    with pytest.raises(DependencyError, match=r"PyCryptoQuant\[gpu\]"):
        array_module("cuda")
```

`BackendError` stays for an unknown device and for cupy without a usable card.

- [ ] **Step 2: Run** `uv run pytest tests/test_backend.py tests/test_special.py tests/test_ui.py --no-cov`. Expected: FAIL, modules missing
- [ ] **Step 3: Copy the three modules** with those changes; `uv add numpy pandas rich`
- [ ] **Step 4: Run** `make check`. Expected: PASS
- [ ] **Step 5: Commit** with `feat: add backend, special functions and console helpers`

### Task 3: Tests of the remote GPU runner

**Files:**
- Create: `tests/test_gpu_remote.py` (from the private project that `tools/gpu_remote.py` came from; its path is given with the task), `docs/gpu-remote.md`
- Modify: `tools/gpu_remote.py` only if a test shows a fault

- [ ] **Step 1: Copy the test file** and replace the names of the other project: its package by `crypto_quant`, its command by `crypto-quant`, its remote folder by the one that `tools/gpu_remote.py` uses. The document describes the host only by its SSH alias `gpu`.
- [ ] **Step 2: Run** `uv run pytest tests/test_gpu_remote.py --no-cov`. Expected: no failure; tests that need a POSIX shell skip on Windows. (An earlier trial of the adapted file gave 89 passed and 7 skipped.)
- [ ] **Step 3: Check for leftovers**: `git grep -n -i` with the names of the other project over `tests`, `tools` and `docs/gpu-remote.md` prints nothing
- [ ] **Step 4: Commit** with `test: cover the remote GPU runner`

The first real run on the server belongs to M0c.

### Task 4: Schema and validation

**Files:**
- Create: `src/crypto_quant/config/__init__.py`, `src/crypto_quant/config/schema.py`, `tests/config_samples.py`
- Test: `tests/test_config_schema.py`

**Interfaces:**
- Produces:

```python
UNSET = "unset"
CONFIG_VERSION = 1

@dataclass(frozen=True)
class Key:
    kind: Literal["str", "int", "float", "bool", "date", "list[str]"]
    doc: str                                   # one line, shown by init and the reference page
    choices: tuple[str | int, ...] = ()        # for "list[str]": the allowed elements
    minimum: float | None = None
    maximum: float | None = None
    unset: Literal["never", "paper"] = "never" # "paper": the text "unset" is valid while mode = "paper"
    protected: bool = False                    # doctor explains it and never changes it

@dataclass(frozen=True)
class Schema:
    version: int
    root: Mapping[str, Key]
    tables: Mapping[str, Mapping[str, Key]]                  # must be present, and complete
    named: Mapping[str, Mapping[str, Mapping[str, Key]]]     # "providers" -> name -> keys; "*" = any name; may be absent
    rules: tuple[Callable[[Mapping[str, Any]], Iterable[Issue]], ...] = ()   # checks across tables, run when all else is valid

@dataclass(frozen=True)
class Issue:
    code: Literal["syntax", "missing_key", "missing_table", "unknown_key", "unknown_table", "wrong_type", "bad_value", "unset", "old_version", "new_version"]
    path: str                 # "paths.store"
    line: int | None          # 1-based
    message: str
    suggestion: str | None = None

SCHEMA: Schema
def validate(data: Mapping[str, Any], text: str, schema: Schema = SCHEMA) -> tuple[Issue, ...]
def find_line(text: str, path: str) -> int | None
```

- `SCHEMA` of M0a: root `config_version` (int), `mode` (choices `paper`, `demo`, `live`; protected); `[paths]` `store` (str), `extra_stores` (list[str]); `[compute]` `device` (choices `cpu`, `cuda`), `n_jobs` (int, minimum 1), `seed` (int, minimum 0).
- `tests/config_samples.py` holds `SAMPLE: Schema`, a larger schema for the tests of Tasks 4 to 9, with `[limits] max_daily_loss` (float, minimum 0, `unset="paper"`, protected), `[guards] protective_stop` (bool, protected), and `named["providers"]["deribit"]` with `enabled` (bool, protected), `accept_terms` (date, protected) and `api_key_env` (str, empty in the text); and `SAMPLE_TEXT`, a valid file for it with comments.

- [ ] **Step 1: Write the failing tests**

```python
def codes(text, schema=SAMPLE):
    return [(i.code, i.path) for i in validate(tomllib.loads(text), text, schema)]

def test_valid_file_has_no_issue():
    assert codes(SAMPLE_TEXT) == []

def test_missing_unknown_and_wrong_type_are_errors():
    assert codes(SAMPLE_TEXT.replace('store = "data/store"\n', "")) == [("missing_key", "paths.store")]
    assert codes(SAMPLE_TEXT.replace("n_jobs = 1", 'n_jobs = "1"')) == [("wrong_type", "compute.n_jobs")]
    assert codes(SAMPLE_TEXT.replace("n_jobs = 1", "n_jobs = true")) == [("wrong_type", "compute.n_jobs")]

def test_unknown_key_names_the_closest_one_and_its_line():
    text = SAMPLE_TEXT.replace("seed = ", "sede = ")
    unknown = next(i for i in validate(tomllib.loads(text), text, SAMPLE) if i.code == "unknown_key")
    assert unknown.suggestion == "seed" and unknown.line is not None
    assert text.splitlines()[unknown.line - 1].startswith("sede")

def test_named_table_may_be_absent_but_not_incomplete():
    without = tomlkit.parse(SAMPLE_TEXT); del without["providers"]
    assert codes(tomlkit.dumps(without)) == []
    assert ("missing_key", "providers.deribit.accept_terms") in codes(SAMPLE_TEXT.replace('accept_terms = ""\n', ""))

@pytest.mark.parametrize(("mode", "expected"), [("paper", []), ("demo", [("unset", "limits.max_daily_loss")]), ("live", [("unset", "limits.max_daily_loss")])])
def test_unset_is_valid_only_in_paper(mode, expected):
    assert codes(SAMPLE_TEXT.replace('mode = "paper"', f'mode = "{mode}"')) == expected

def test_the_text_unset_is_refused_where_it_is_not_allowed():
    assert codes(SAMPLE_TEXT.replace('store = "data/store"', 'store = "unset"')) == [("unset", "paths.store")]

def test_versions():
    assert codes(SAMPLE_TEXT.replace("config_version = 1", "config_version = 0")) == [("old_version", "config_version")]
    assert codes(SAMPLE_TEXT.replace("config_version = 1", "config_version = 99")) == [("new_version", "config_version")]

@pytest.mark.parametrize("value", ["nan", "inf", "-1.0"])
def test_a_limit_is_a_finite_number_from_its_minimum_up(value):
    assert codes(SAMPLE_TEXT.replace('max_daily_loss = "unset"', f"max_daily_loss = {value}")) == [("bad_value", "limits.max_daily_loss")]
```

`SCHEMA.rules` holds one rule of this release: a `mode` outside `AVAILABLE_MODES = ("paper",)` is a `bad_value` that says "not available in this version". So the loader, `validate` and `doctor` agree, and M5a changes one constant. `SAMPLE` has no such rule. A text value with a control character is a `bad_value` whose message explains the backslash (`"D:\temp"` holds a tab). Two tests: `mode = "demo"` with `SCHEMA`, and a `store` with a tab.

A date is the text `""` or `YYYY-MM-DD`, not later than today; add one test for each of the three cases.

- [ ] **Step 2: Run** `uv run pytest tests/test_config_schema.py --no-cov`. Expected: FAIL, module missing
- [ ] **Step 3: Implement `schema.py`.** An int is valid where a float is asked; a bool is never an int. `find_line` scans the text for the table header and the key, since `tomllib` gives no positions. Suggestions come from `difflib.get_close_matches(cutoff=0.7)`. A version that differs stops the other checks. A `mode` that is not one of the choices is one issue, and the check of `unset` is then skipped, because nobody knows which rule applies. `uv add tomlkit`
- [ ] **Step 4: Run** `make check`. Expected: PASS
- [ ] **Step 5: Commit** with `feat: add the configuration schema and its validation`

### Task 5: Environment, `.env` and the loader

**Files:**
- Create: `src/crypto_quant/config/secrets.py`, `src/crypto_quant/config/loader.py`, `src/crypto_quant/profiles/__init__.py`, `src/crypto_quant/profiles/paper-free.toml`
- Modify: `src/crypto_quant/__init__.py` (export `Settings`, `load_settings`)
- Test: `tests/test_config_secrets.py`, `tests/test_config_loader.py`

**Interfaces:**
- Consumes: `validate`, `Issue`, `SCHEMA`, `Schema` (Task 4).
- Produces:

```python
# secrets.py
LIVE_ACCOUNT = "CRYPTO_QUANT_LIVE_ACCOUNT"
class Secret:                                   # repr and str give "Secret(***)"; no equality with str
    def reveal(self) -> str: ...
class Env:                                      # repr shows names only
    def get(self, name: str) -> Secret | None: ...       # an empty value counts as not set
    def origin(self, name: str) -> Literal["environment", "file"] | None: ...
    def names(self) -> tuple[str, ...]: ...              # names found in the file
def read_env(folder: Path, environ: Mapping[str, str]) -> Env

# loader.py
CONFIG_ENV = "CRYPTO_QUANT_CONFIG"
class ConfigInvalidError(ConfigError):  issues: tuple[Issue, ...]
@dataclass(frozen=True)
class Settings:
    source: Path
    values: Mapping[str, Any]                   # read-only at every level
    env: Env
    digest: str                                 # sha256 of the values as canonical JSON; no secret in it
    def table(self, name: str) -> Mapping[str, Any]: ...  # "paths", "providers.deribit"; absent named table -> ConfigError
    def path(self, name: str) -> Path: ...                # "paths.store" -> absolute
def locate(path: str | Path | None, environ: Mapping[str, str], cwd: Path) -> Path
def read_document(source: Path) -> tuple[str, dict[str, Any]]           # text and data
def load_settings(path: str | Path | None = None, *, schema: Schema = SCHEMA) -> Settings
def profile_text(name: str = "paper-free") -> str
```

- [ ] **Step 1: Write the failing tests for `.env`**

```python
def test_no_file_is_silent(tmp_path, caplog):
    assert read_env(tmp_path, {}).names() == () and caplog.records == []

def test_the_real_environment_wins_and_is_not_changed(tmp_path):
    (tmp_path / ".env").write_text("A=file\nB=file\n")
    environ = {"A": "real"}
    env = read_env(tmp_path, environ)
    assert (value(env, "A"), env.origin("A"), value(env, "B"), env.origin("B")) == ("real", "environment", "file", "file")
    assert environ == {"A": "real"}

def test_a_dollar_in_a_secret_is_kept(tmp_path):
    (tmp_path / ".env").write_text("K=pa$HOME${A}\n")
    assert value(read_env(tmp_path, {"HOME": "x", "A": "y"}), "K") == "pa$HOME${A}"

def test_only_the_given_folder_is_read(tmp_path):
    (tmp_path / ".env").write_text("A=parent\n"); child = tmp_path / "child"; child.mkdir()
    assert read_env(child, {}).get("A") is None

def test_live_account_in_the_file_is_ignored_with_a_warning(tmp_path, caplog):
    (tmp_path / ".env").write_text("CRYPTO_QUANT_LIVE_ACCOUNT=acc-77\n")
    env = read_env(tmp_path, {})
    assert env.get(LIVE_ACCOUNT) is None and "ignored" in caplog.text and "acc-77" not in caplog.text

def test_secrets_do_not_leak(tmp_path):
    (tmp_path / ".env").write_text("K=hunter2\n"); env = read_env(tmp_path, {})
    assert "hunter2" not in f"{env!r} {env.get('K')!r} {env.get('K')} {vars(Secret('hunter2')) if hasattr(Secret('hunter2'), '__dict__') else ''}"
```

`value(env, name) -> str` is a helper of the test file that asserts that the `Secret` is there and reveals it; pyrefly checks the tests too.

A `.env` that is not UTF-8 (`>` in Windows PowerShell 5.1 writes UTF-16) raises `ConfigError` that names the file and says to save it as UTF-8. It is raised after the `except` block, not inside it: a `UnicodeDecodeError` left on `__context__` shows the bytes of the file. The test asserts `caught.value.__context__ is None`.

A file with a byte order mark, and a line without `=`, get one test each: the first reads normally, the second counts as not set.

- [ ] **Step 2: Write the failing tests for the loader**

```python
def test_search_order(tmp_path):
    a, b = write(tmp_path / "a.toml"), write(tmp_path / "config.toml")
    assert locate(a, {CONFIG_ENV: str(b)}, tmp_path) == a
    assert locate(None, {CONFIG_ENV: str(a)}, tmp_path) == a
    assert locate(None, {}, tmp_path) == b

def test_a_wrong_variable_does_not_fall_back(tmp_path):
    write(tmp_path / "config.toml")
    with pytest.raises(ConfigMissingError, match=CONFIG_ENV):
        locate(None, {CONFIG_ENV: str(tmp_path / "gone.toml")}, tmp_path)

def test_no_file_names_the_command(tmp_path):
    with pytest.raises(ConfigMissingError, match="crypto-quant init"):
        locate(None, {}, tmp_path)

def test_the_shipped_profile_is_valid(tmp_path):
    assert "\r" not in profile_text()             # also from a checkout with CRLF: only the file of the user keeps its own line ends
    (tmp_path / "config.toml").write_text(profile_text(), encoding="utf-8")
    settings = load_settings(tmp_path / "config.toml")
    assert settings.values["mode"] == "paper"
    assert settings.path("paths.store") == tmp_path / "data" / "store"

def test_relative_paths_start_at_the_file(tmp_path, monkeypatch):
    source = write(tmp_path / "config.toml"); other = tmp_path / "other"; other.mkdir(); monkeypatch.chdir(other)
    assert load_settings(source).path("paths.store") == tmp_path / "data" / "store"

def test_byte_order_mark(tmp_path):
    source = tmp_path / "config.toml"; source.write_bytes(b"\xef\xbb\xbf" + profile_text().encode())
    assert load_settings(source).values["mode"] == "paper"

@pytest.mark.parametrize("path", ["D:\\data", "C:\\Users\\me", "D:\\temp", "D:\\bars", "D:\\data\\"])
def test_backslash_path_explains_itself(tmp_path, path):
    text = profile_text().replace('"data/store"', f'"{path}"')
    source = tmp_path / "config.toml"; source.write_text(text, encoding="utf-8")
    with pytest.raises(ConfigInvalidError, match=r"single quotes") as caught:
        load_settings(source)
    assert caught.value.issues[0].line == next(n for n, line in enumerate(text.splitlines(), 1) if line.startswith("store"))

def test_a_file_that_is_not_utf8_is_a_configuration_error(tmp_path):
    source = tmp_path / "config.toml"; source.write_bytes(profile_text().encode("utf-16"))
    with pytest.raises(ConfigInvalidError, match="UTF-8"): load_settings(source)

def test_all_issues_are_reported_at_once(tmp_path):
    text = profile_text().replace("seed", "sede").replace("n_jobs = 1", 'n_jobs = "x"')
    with pytest.raises(ConfigInvalidError) as caught:
        load_settings(write(tmp_path / "config.toml", text))
    assert {i.path for i in caught.value.issues} == {"compute.sede", "compute.seed", "compute.n_jobs"}
    assert "crypto-quant doctor" in str(caught.value)

def test_settings_are_read_only_and_the_digest_ignores_comments_and_secrets(tmp_path, monkeypatch):
    source = write(tmp_path / "config.toml"); first = load_settings(source)
    with pytest.raises(TypeError): first.values["compute"]["seed"] = 1
    source.write_text("# note\n" + profile_text(), encoding="utf-8"); (tmp_path / ".env").write_text("K=v\n")
    assert load_settings(source).digest == first.digest

@pytest.mark.parametrize("mode", ["demo", "live"])
def test_modes_without_an_execution_layer_are_refused(tmp_path, mode):
    with pytest.raises(ConfigInvalidError, match="not available in this version"):
        load_settings(write(tmp_path / "config.toml", profile_text().replace('mode = "paper"', f'mode = "{mode}"')))

def test_importing_the_package_reads_no_file(tmp_path):
    (tmp_path / "config.toml").write_text("not toml ["); (tmp_path / ".env").write_text("A=1\n")
    code = "import os, crypto_quant; assert 'A' not in os.environ"
    assert subprocess.run([sys.executable, "-c", code], cwd=tmp_path).returncode == 0
```

`write(path, text=profile_text())` is a helper of the test file that returns the path.

- [ ] **Step 3: Run both files.** Expected: FAIL, modules missing
- [ ] **Step 4: Implement.** `read_env` calls `dotenv_values(folder / ".env", interpolate=False, encoding="utf-8-sig")`. `read_document` decodes with `utf-8-sig`; when the line that `tomllib` reports holds a backslash inside double quotes, whatever the text of its message, the message adds: use single quotes, `'D:\data'`, or forward slashes (a path that ends in a backslash is reported on the same line). A text that is not UTF-8 is an issue `syntax`. `~` is expanded. `uv add python-dotenv`
- [ ] **Step 5: Write `profiles/paper-free.toml`** with the keys of `SCHEMA` and the values and comments of design 13.1: `config_version = 1`, `mode = "paper"`, `store = "data/store"`, `extra_stores = []`, `device = "cpu"`, `n_jobs = 1`, `seed = 20260101`
- [ ] **Step 6: Run** `make check`. Expected: PASS
- [ ] **Step 7: Commit** with `feat: load the configuration and the .env file`

### Task 6: Reference page and `config show`, `config diff`

**Files:**
- Create: `src/crypto_quant/config/reference.py`, `src/crypto_quant/cli/__init__.py`, `src/crypto_quant/cli/_app.py`, `src/crypto_quant/cli/config_cmds.py`, `docs/configuration.md`
- Test: `tests/test_config_reference.py`, `tests/test_cli_config.py`

**Interfaces:**
- Consumes: `load_settings`, `profile_text`, `ConfigInvalidError`, `SCHEMA`.
- Produces: `render_reference(schema: Schema, profile: str) -> str`; `differences(settings_values, profile_values) -> tuple[tuple[str, Any, Any], ...]` (path, yours, shipped); `crypto_quant.cli.main() -> None`; `cli._app.app: typer.Typer`; `cli._app.guard()`, a context manager that turns `ConfigError` into exit code 3 and any other `CryptoQuantError` into 1, message on stderr, no traceback; the option type `ConfigOption` for `--config`.

- [ ] **Step 1: Write the failing tests**

```python
def test_reference_names_every_key_with_its_default():
    page = render_reference(SCHEMA, profile_text())
    for path in ("mode", "paths.store", "compute.seed"):
        assert f"`{path}`" in page
    assert "20260101" in page

def test_the_committed_page_is_current():
    assert (ROOT / "docs/configuration.md").read_text(encoding="utf-8") == render_reference(SCHEMA, profile_text())

def test_version():
    assert run("--version").output.strip() == f"crypto-quant {crypto_quant.__version__}"

def test_show_json_has_values_and_source_but_no_secret(project):
    (project / ".env").write_text("K=hunter2\n")
    result = run("config", "show", "--json")
    assert json.loads(result.output)["values"]["mode"] == "paper" and "hunter2" not in result.output

def test_diff_lists_only_changes(project):
    edit(project, "seed = 20260101", "seed = 7")
    assert json.loads(run("config", "diff", "--json").output) == [{"key": "compute.seed", "yours": 7, "shipped": 20260101}]

def test_exit_code_3_without_a_traceback(project):
    edit(project, "seed", "sede")
    result = run("config", "show")
    assert result.exit_code == 3 and "Traceback" not in result.output and "compute.sede" in result.output

def test_missing_file_in_a_script(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    result = run("config", "show")
    assert result.exit_code == 3 and "crypto-quant init" in result.output
```

The helpers of all CLI tests go into `tests/conftest.py`: the fixture `project` (a temporary folder with the shipped profile as `config.toml`, set as working folder), the fixture `empty_folder` (the same without the file), `run`, which wraps `typer.testing.CliRunner`, and `edit(folder, old, new)`, which asserts that `old` was there. `cli._app.interactive() -> bool` says whether a person can answer; `doctor` and the offer to run `init` use it, and tests patch it, because standard input is never a terminal inside `CliRunner`.

- [ ] **Step 2: Run.** Expected: FAIL, modules missing
- [ ] **Step 3: Implement**; `pretty_exceptions_show_locals=False`; `config profile` prints the shipped file; `make docs` writes the reference page; `uv add typer`
- [ ] **Step 4: Run** `make check`. Expected: PASS
- [ ] **Step 5: Commit** with `feat: add the command line with config show, diff and profile`

### Task 7: `doctor`, the repair of the file

**Files:**
- Create: `src/crypto_quant/config/doctor.py`
- Modify: `src/crypto_quant/cli/config_cmds.py`
- Test: `tests/test_config_doctor.py`, `tests/test_cli_doctor.py`

**Interfaces:**
- Consumes: `validate`, `Schema`, `read_document`, `profile_text`.
- Produces:

```python
@dataclass(frozen=True)
class Change:  path: str; line: int | None; what: str          # "renamed sede to seed"
@dataclass(frozen=True)
class Repair:
    text: str                       # the new text; equal to the old one when there is nothing to do
    changes: tuple[Change, ...]
    left: tuple[Issue, ...]         # what the user has to decide
def repair(text: str, schema: Schema, profile: str) -> Repair     # pure, no I/O
def write_with_backup(source: Path, text: str, now: datetime) -> Path   # returns config.toml.bak-YYYYMMDD-HHMMSS
```

Rules of `repair`, applied and listed in this order: rename an unknown key when exactly one close match exists **and** that key is missing; convert a text that is exactly an int, float or bool; add a missing key or table with the value and comment of the profile; bring an old version up through `MIGRATIONS: Mapping[int, Callable[[TOMLDocument], None]]`, empty today. A **protected** key is never renamed, converted or changed; a missing one is added with its inactive value: `false` for `enabled`, `""` for a date, `"unset"` for a limit, `"paper"` for `mode`, `true` for `protective_stop`. The inactive value is the one in the profile, and a test proves that for each protected key.

- [ ] **Step 1: Write the failing tests**

```python
def test_typo_and_missing_key_are_fixed_and_comments_stay():
    broken = SAMPLE_TEXT.replace("seed = ", "sede = ").replace('store = "data/store"', "")
    fixed = repair(broken, SAMPLE, SAMPLE_TEXT)
    assert validate(tomllib.loads(fixed.text), fixed.text, SAMPLE) == ()
    assert [c.path for c in fixed.changes] == ["compute.seed", "paths.store"]
    assert [l for l in broken.splitlines() if l.startswith("#")] == [l for l in fixed.text.splitlines() if l.startswith("#")]

def test_repair_is_idempotent_and_leaves_a_good_file_alone():
    assert repair(SAMPLE_TEXT, SAMPLE, SAMPLE_TEXT) == Repair(SAMPLE_TEXT, (), ())

def test_a_typo_in_a_protected_key_is_explained_not_fixed():
    broken = SAMPLE_TEXT.replace('accept_terms = ""', 'acept_terms = "2026-12-01"')
    fixed = repair(broken, SAMPLE, SAMPLE_TEXT)
    data = tomllib.loads(fixed.text)["providers"]["deribit"]
    assert data["accept_terms"] == "" and data["acept_terms"] == "2026-12-01"
    assert [i.path for i in fixed.left] == ["providers.deribit.acept_terms"]

@pytest.mark.parametrize(("old", "new"), [
    ('mode = "paper"', 'mode = "Live"'), ("protective_stop = true", 'protective_stop = "false"'),
    ('max_daily_loss = "unset"', 'max_daily_loss = "10"'), ("enabled = false", 'enabled = "true"')])
def test_doctor_never_touches_a_protected_value(old, new):
    broken = SAMPLE_TEXT.replace(old, new); fixed = repair(broken, SAMPLE, SAMPLE_TEXT)
    assert fixed.text == broken and len(fixed.left) == 1

def test_a_limit_missing_in_live_becomes_unset_and_stays_an_error():
    broken = SAMPLE_TEXT.replace('mode = "paper"', 'mode = "live"').replace('max_daily_loss = "unset"\n', "")
    fixed = repair(broken, SAMPLE, SAMPLE_TEXT)
    assert 'max_daily_loss = "unset"' in fixed.text and [i.code for i in fixed.left] == ["unset"]

def test_a_missing_key_goes_below_the_last_key_of_its_table():
    broken = SAMPLE_TEXT.replace('store = "data/store"\n', "")          # a comment stands above the header of the next table
    lines = repair(broken, SAMPLE, SAMPLE_TEXT).text.splitlines()
    header = lines.index("[compute]"); assert lines[header - 1].startswith("#") and lines.index('store = "data/store"') < header - 1

def test_line_endings_are_kept():
    crlf = SAMPLE_TEXT.replace("\n", "\r\n").replace('store = "data/store"\r\n', "")
    assert "\n" not in repair(crlf, SAMPLE, SAMPLE_TEXT).text.replace("\r\n", "")

def test_syntax_errors_are_left_to_the_user():
    fixed = repair("mode = [", SAMPLE, SAMPLE_TEXT)
    assert fixed.text == "mode = [" and [i.code for i in fixed.left] == ["syntax"]
```

CLI tests, on real files: `doctor` answered "n" leaves the bytes of the file equal and writes no backup; answered "y" writes the backup with the old bytes and the repaired file; `doctor --check` on a broken file exits 3 and changes nothing, on a good file exits 0; without a terminal `doctor` acts as `--check`; a file with `\r\n` is repaired on the disk, holds no `\r\r\n` and loads; an exception raised by a patched `os.replace` leaves the original intact.

- [ ] **Step 2: Run.** Expected: FAIL, module missing
- [ ] **Step 3: Implement.** Edit with `tomlkit`; rename by replacing the key at the start of its own line, since tomlkit has no public rename. A missing key is inserted as text too: from the next table header (or the end of the file) go up over blank lines and comments, and insert there; tomlkit would put it below the comment of the next table. New lines are written with `\n`, so the result is brought to the line ending that the file uses most. Writing is a temporary file in the same folder, then `os.replace`. The CLI shows a unified diff, then asks.
- [ ] **Step 4: Run** `make check`. Expected: PASS
- [ ] **Step 5: Commit** with `feat: add doctor, which repairs the configuration file`

### Task 8: `doctor`, the checks of the machine

**Files:**
- Modify: `src/crypto_quant/config/doctor.py`, `src/crypto_quant/cli/config_cmds.py`
- Test: `tests/test_config_doctor_machine.py`

**Interfaces:**
- Consumes: `Settings`, `Env`.
- Produces:

```python
@dataclass(frozen=True)
class Finding:  name: str; status: Literal["ok", "warn", "problem"]; detail: str
Check = Callable[[Settings], Iterable[Finding]]
CHECKS: tuple[Check, ...]                       # M0c adds source access, M4 the clock and the extra `trade`
def check_machine(settings: Settings, checks: Iterable[Check] = CHECKS) -> tuple[Finding, ...]
```

Checks of M0a: every key ending in `_env` names a variable that is set, with its origin (environment or file) and never its value (an empty name means not used, and a table with `enabled = false` is skipped: neither is a finding); the nearest existing parent of the store can be written (a temporary file, removed at once; `os.access` is wrong on Windows) and has free space, and no folder is created, because `--check` changes nothing; `check_compute`: `array_module(device)` works, else a `problem` with its text, which names the extra; free disk space below 5 GB is a warning (M0c reads `[recorder] min_free_gb` instead); `git ls-files` lists `config.toml` or `.env` as tracked: problem (no git, or no repository: `ok`); on Linux `.env` readable by group or others: warning. A check that raises becomes a `problem` with the class of the error and the others still run.

- [ ] **Step 1: Write the failing tests**, one per check, and:

```python
def test_a_failing_check_does_not_stop_the_others(settings):
    def broken(_): raise OSError("secret detail")
    found = check_machine(settings, (broken, lambda s: [Finding("x", "ok", "")]))
    assert [(f.name, f.status) for f in found] == [("broken", "problem"), ("x", "ok")] and "secret detail" not in found[0].detail

def test_values_of_variables_never_appear(settings_with_env):      # .env holds K=hunter2, a key api_key_env = "K"
    assert all("hunter2" not in f.detail for f in check_machine(settings_with_env))

def test_unused_variables_are_not_a_problem(settings_of):          # sets the table `providers.deribit` of SAMPLE
    assert not problems(settings_of(enabled=True, api_key_env=""))  # empty name: not used
    assert not problems(settings_of(enabled=False, api_key_env="K"))
    assert problems(settings_of(enabled=True, api_key_env="K")) == ["K"]

def test_a_fresh_folder_is_healthy_and_stays_as_it_was(empty_folder):   # outside any git repository
    run("init", "--defaults"); before = sorted(empty_folder.rglob("*"))
    assert run("doctor", "--check").exit_code == 0 and sorted(empty_folder.rglob("*")) == before

def test_tracked_secret_file_is_a_problem(git_project):            # a git repository where .env is committed
    assert ("git", "problem") in {(f.name, f.status) for f in check_machine(git_project)}
```

- [ ] **Step 2: Run.** Expected: FAIL
- [ ] **Step 3: Implement.** `doctor --check` exits 3 when the file has issues, 1 when only a machine check is a `problem`, else 0; `--json` prints both lists. While the file has issues there is no `Settings`: the machine checks are skipped, the text says so and their list is empty (one test). The test of a fresh folder needs `init` and is added with Task 9.
- [ ] **Step 4: Run** `make check`. Expected: PASS
- [ ] **Step 5: Commit** with `feat: doctor also checks the machine`

### Task 9: `init`

**Files:**
- Create: `src/crypto_quant/config/wizard.py`
- Modify: `src/crypto_quant/cli/config_cmds.py`, `src/crypto_quant/cli/_app.py`
- Test: `tests/test_config_wizard.py`, `tests/test_cli_init.py`

**Interfaces:**
- Consumes: `profile_text`, `validate`, `write_with_backup`, `SCHEMA`.
- Produces: `@dataclass(frozen=True) class Answers: goal: Literal["study", "paper"]; store: str; device: Literal["cpu", "cuda"]; n_jobs: int`; `build_config(answers: Answers) -> str`; `env_template(text: str) -> str` (one empty `NAME=` per `*_env` key, with a comment); `extras_for(answers: Answers) -> tuple[str, ...]`.

- [ ] **Step 1: Write the failing tests**

```python
def test_defaults_write_the_profile_byte_for_byte(empty_folder):
    assert run("init", "--defaults").exit_code == 0
    assert (empty_folder / "config.toml").read_bytes() == profile_text().encode()

def test_the_result_is_always_valid():
    text = build_config(Answers("study", "D:\\data\\store", "cuda", 4))
    data = tomllib.loads(text)
    assert validate(data, text) == () and data["paths"]["store"] == "D:\\data\\store"

def test_an_existing_file_is_never_overwritten(project):
    before = (project / "config.toml").read_bytes()
    result = run("init", "--defaults")
    assert result.exit_code == 5 and (project / "config.toml").read_bytes() == before and "doctor" in result.output

def test_live_is_explained_and_not_offered(empty_folder):          # "live" alone proves nothing: it is in a comment of the file
    output = run("init", input="live\nstudy\n\n\n\nn\n").output
    assert LIVE_EXPLAINED in output and output.count(FIRST_QUESTION) == 2 and "max_daily_loss" not in output
```

Three more, with these assertions:
  - `test_the_file_is_shown_before_it_is_written`: the whole text is in the output, the answer `n` at the last prompt writes nothing and exits with code 1.
  - `test_env_file_gets_names_only_and_is_private`: for a text with `api_key_env = "K"` the new `.env` holds the line `K=`; on Linux its mode is 600; an existing `.env` keeps its bytes.
  - `test_a_command_without_a_file_offers_init_in_a_terminal`: with a terminal `config show` asks whether to run `init`; without one it exits with code 3 and asks nothing.

- [ ] **Step 2: Run.** Expected: FAIL
- [ ] **Step 3: Implement.** Each question shows the `doc` line of its key. The questions read standard input whether or not it is a terminal; the end of the input aborts with exit code 1 and writes nothing. The last lines name the extras to install (`cuda` needs `PyCryptoQuant[gpu]`) and the next command, `crypto-quant doctor`. Questions about sources, venues and alerts come with the milestones that add their tables.
- [ ] **Step 4: Run** `make check`. Expected: PASS
- [ ] **Step 5: Commit** with `feat: add init, the assisted configuration`

### Task 10: Documents and the check of the wheel

**Files:**
- Create: `docs/architecture.md`, `docs/roadmap.md`
- Modify: `llms.txt`, `llms-full.txt`, `AGENTS.md` ("State of the project"), `README.md`, `CHANGELOG.md`, `Makefile`, `tests/test_imports.py`
- Test: `tests/test_docs.py`

- [ ] **Step 1: Write the failing test**: every command in a `bash` block of `README.md` that starts with `crypto-quant` exists in the typer app; every relative link in the Markdown files outside `docs/research/` points to a file; `README.md` holds the sentence "It is not affiliated with, endorsed by or supported by Nautech Systems Pty Ltd" and says that it has no relation to the company CryptoQuant.

The files for LLMs must not drift, so the same test file holds:

```python
def test_public_names_are_in_the_reference():
    assert [n for n in public_names() if n not in FULL] == []          # __all__ of crypto_quant and of each public module

def test_commands_keys_and_variables_are_in_the_reference():
    assert [c for c in command_paths(app) if c not in COMMANDS_IN_FULL] == []      # "config show", "init", ...
    assert [k for k in schema_paths(SCHEMA) if k.split(".")[-1] not in CONFIG_BLOCK] == []
    assert [v for v in ("CRYPTO_QUANT_CONFIG", "CRYPTO_QUANT_LIVE_ACCOUNT") if v not in FULL] == []

def test_marks_tell_the_truth():
    for name in public_names():
        assert mark_of(name, FULL) == "implemented", name             # nothing that exists is still called planned
    for name in re.findall(r"^([a-z_]+)\(", implemented_blocks(FULL), re.MULTILINE):
        assert name in public_names(), name                           # and nothing is called implemented that is not there

def test_llms_txt_follows_the_format():                               # one H1, a quote below it, then H2 lists of links
    assert re.match(r"# crypto-quant\n\n> ", INDEX) and all(line.startswith("- [") for line in list_lines(INDEX))
```

In `llms-full.txt` a mark `[implemented]` or `[planned: Mx]` on a `# --- ... ---` line holds for the block below it. The status sentences of `llms.txt`, `llms-full.txt`, `AGENTS.md` and `README.md` ("design and plans only") are replaced here by what works.
- [ ] **Step 2: Run.** Expected: FAIL
- [ ] **Step 3: Write the documents.** `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `llms.txt` and `llms-full.txt` exist since the design phase: update the marks and signatures of what M0a built. `README.md` is short: what it will be, that it is in development, install from source, `init`, `doctor`, link to the design. The full README is M3a.
- [ ] **Step 4: Adapt `dist-check`**: it installs the plain wheel and runs `--version`, `init --defaults` and `doctor --check` in a new empty folder outside the checkout (the copied recipe runs `serve`, which comes in M3b). Then run `make check` and `make dist-check`. Expected: PASS; the wheel installed in a clean environment runs `crypto-quant init --defaults` and `crypto-quant doctor --check` with exit code 0
- [ ] **Step 5: Commit** with `docs: add the first README, architecture and rules for agents`

## Coverage of the spec

| Design | Task |
|---|---|
| 3, tooling, Python 3.13 and 3.14, MIT, two systems | 1 |
| 13.1 file always exists, strict keys, tables, relative paths, version, digest | 4, 5 |
| 13.1 `config show`, `diff`, `profile`, generated reference | 6 |
| 13.2 `init`; `doctor` for the file and the machine | 9; 7, 8 |
| 13.3 `.env` | 5, 8, 9 |
| 13.4 exit codes, `--json`, `--config` | 6 to 9 |
| 13.5 name, errors | 1, 10 |
| 14 rows on TOML, `ConfigMissingError`, `doctor`, `.env` | 4, 5, 7 |

Left out on purpose, by the rule "each milestone adds the tables of its own features": `research-paid.toml` (M3b), `live-guarded.toml` and the tables `limits`, `guards`, `runner`, `alerts`, `heartbeat` (M4), `providers`, `recorder` (M0c), `data` (M1), and the keys `journal` (M2) and `state` (M4) of `[paths]`. "A present table is complete" therefore means complete for the schema of that release. Their rules are already tested here through `SAMPLE`. The constants "shown by `config show` as fixed" come with M4.

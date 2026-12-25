"""The error text of a provider can hold a key: it leaves the package without it. The keys here are invented."""

from __future__ import annotations

import json
import logging
import os
import random
import subprocess
import sys
from collections.abc import Mapping
from datetime import UTC, date, datetime, timedelta
from types import MappingProxyType
from urllib.parse import quote, quote_plus

import pytest

from crypto_quant._redact import clean as clean_text
from crypto_quant.config.loader import load_settings, profile_text
from crypto_quant.config.schema import Key
from crypto_quant.config.secrets import Env
from crypto_quant.errors import ConfigError
from crypto_quant.licence import Licence
from crypto_quant.models import Batch, Gap
from crypto_quant.providers import registry
from crypto_quant.providers.base import Probe
from crypto_quant.providers.registry import ProviderEntry, build
from crypto_quant.providers.synthetic import SyntheticProvider
from crypto_quant.testing import ContractFailure, data_checks, run_checks
from tests.conftest import run

SECRET = "Inv3nted/Key+4815162342"
NOW = datetime(2026, 12, 25, tzinfo=UTC)
LICENCE = Licence(storage="allowed", terms_url="https://example.invalid/terms", read_on=date(2026, 12, 1))
DAY = datetime(2024, 1, 10, tzinfo=UTC)
SOURCE = registry._BUILT_IN["synthetic"].factory({}, None)  # pyrefly: ignore[bad-argument-type]
assert isinstance(SOURCE, SyntheticProvider)
WORLD, CLOCK = SOURCE.world, SOURCE.clock
FORMS = (SECRET, quote(SECRET, safe=""), quote(SECRET), quote_plus(SECRET), "Inv3nted", "4815162342")


def clean(text):
    for form in FORMS:
        assert form not in text, text


# Errors of real clients name their URL in these ways.
URLS = {
    "query": f"GET https://api.example.invalid/v1/klines?symbol=X&apikey={SECRET} failed",
    "user and password": f"cannot reach https://me:{SECRET}@api.example.invalid/v1",
    "password with a mark": f"cannot reach wss://me:pa?{SECRET}@api.example.invalid/v1",
    "fragment": f"see http://api.example.invalid/page#token={SECRET}",
    "percent-encoded": f"GET https://api.example.invalid/v1?signature={quote(SECRET, safe='')}",
    "a password without a mark": "cannot reach https://me:pw-4815162342@api.example.invalid/v1",
    "a password that starts like a port": "cannot reach https://me:12/Xy4815162342@api.example.invalid/v1",
    "a password with at and slash": "cannot reach https://me:pa@Qz4815162342/more@api.example.invalid/v1",
    "no scheme": f"Max retries exceeded with url: /v1/klines?apikey={SECRET} (Caused by X)",
}


class Raising(SyntheticProvider):
    def __init__(self, message):
        super().__init__(WORLD, CLOCK)
        self.message = message

    def bars(self, spec, price_type, interval, start, end):
        raise OSError(self.message)


def checks(source):
    probe = registry._BUILT_IN["synthetic"].probe(source)
    return data_checks(source, probe, now=NOW)


def named(source, name):
    return next(check for check in checks(source) if check.name == name)


@pytest.mark.parametrize("message", URLS.values(), ids=URLS)
def test_a_failing_check_shows_no_key_of_a_url(message):
    check = named(Raising(message), "bars.schema")
    with pytest.raises(ContractFailure) as caught:
        check.run()
    clean(str(caught.value))
    clean(repr(caught.value))
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None
    assert "api.example.invalid" in message or "url: /v1/klines" in str(caught.value)
    (result,) = run_checks([check])
    clean(result.detail)
    assert "OSError" in result.detail


def test_the_path_and_the_host_of_a_url_stay():
    message = f"see https://me:{SECRET}@docs.example.invalid/legal/terms-of-use?key={SECRET}"
    (result,) = run_checks([named(Raising(message), "bars.schema")])
    assert "https://docs.example.invalid/legal/terms-of-use" in result.detail


@pytest.mark.parametrize("where", ["gap", "rows", "gaps that are no tuple"])
def test_foreign_text_beside_the_error_is_cleaned_too(where):
    url = f"https://api.example.invalid/v1?apikey={SECRET}"

    class Telling(SyntheticProvider):
        def series(self, series_id, start, end):
            batch = super().series(series_id, start, end)
            if where != "rows":
                return batch
            return Batch(batch.frame.assign(series_id=url), batch.gaps)

        def status(self):
            empty = super().status().frame.iloc[:0]
            if where == "gap":
                return Batch(empty, (Gap(NOW, NOW, "error", url),))
            if where == "gaps that are no tuple":
                return Batch(empty, [f"https://me:{'p' * 150}{SECRET}@host.invalid"])  # pyrefly: ignore[bad-argument-type]
            return super().status()

    failed = [r for r in run_checks(checks(Telling(WORLD, CLOCK))) if not r.passed]
    assert failed
    for result in failed:
        clean(result.detail)
        assert "p" * 20 not in result.detail


def test_a_reason_that_comes_from_foreign_keys_is_cleaned(empty_folder, monkeypatch, caplog):
    class Keys(Mapping):
        def __getitem__(self, name):
            raise OSError(f"https://me:pw-4815162342@host.invalid/x?k={SECRET}")

        def __iter__(self):
            return iter(["enabled"])

        def __len__(self):
            return 1

    made = entry(raising_factory)
    install(monkeypatch, ProviderEntry(made.factory, made.licences, False, (), Keys(), made.probe))
    text = profile_text() + "\n[providers.bad]\nenabled = true\n"
    (empty_folder / "config.toml").write_text(text, encoding="utf-8")
    with caplog.at_level(logging.WARNING):
        settings = load_settings(empty_folder / "config.toml")
    assert "host.invalid" in caplog.text
    for said in (caplog.text, str(settings.unchecked)):
        clean(said)
        assert "4815" not in said


def test_the_env_replaces_its_values_and_those_that_were_asked_for():
    env = Env({"ASKED": SECRET, "OTHER": "not-asked-for-value"}, {"IN_FILE": "File/Value+99", "SHORT": "abc12"})
    text = f"{SECRET} not-asked-for-value File/Value+99 abc12"
    assert env.redact(text) == f"{SECRET} not-asked-for-value *** abc12"
    env.get("ASKED")
    forms = [SECRET, quote(SECRET, safe=""), quote(SECRET), quote_plus(SECRET), "Inv3nted%2fKey%2b4815162342"]
    clean(env.redact(" ".join(forms)))
    assert "not-asked-for-value" in env.redact(text)
    clean(repr(env))


# The commands and the registry, with keys that only the Env can find: in the path of a URL.


class Point:
    def __init__(self, name, found):
        self.name, self._found = name, found

    def load(self):
        if isinstance(self._found, Exception):
            raise self._found
        return self._found


IN_PATH = f"cannot reach https://api.example.invalid/{SECRET}/klines and /{quote(SECRET, safe='')}/x"
ENABLED = Key("bool", "Use this source", protected=True)


@pytest.fixture(params=["file", "environment"])
def project(request, empty_folder, monkeypatch):
    table = "\n[providers.bad]\nenabled = true\n"
    (empty_folder / "config.toml").write_text(profile_text() + table, encoding="utf-8")
    if request.param == "file":
        (empty_folder / ".env").write_text(f"MY_KEY={SECRET}\n", encoding="utf-8")
    else:
        monkeypatch.setenv("MY_KEY", SECRET)
    return empty_folder


def install(monkeypatch, found):
    monkeypatch.setattr(registry, "entry_points", lambda *, group: [Point("bad", found)])


def entry(factory):
    probe = Probe(DAY, DAY + timedelta(days=1), "1h", None, None, None, None)
    licences = MappingProxyType({"rest": LICENCE})
    return ProviderEntry(factory, licences, False, (), {"enabled": ENABLED}, lambda source: probe)


def raising_factory(table, env):
    env.get("MY_KEY")
    raise OSError(IN_PATH)


@pytest.mark.parametrize("flags", [(), ("--json",)])
def test_a_factory_that_raises_shows_no_key(flags, project, monkeypatch):
    install(monkeypatch, entry(raising_factory))
    result = run("providers", "test", "bad", *flags)
    assert result.exit_code == 1
    clean(result.output)
    assert "api.example.invalid" in result.output


@pytest.mark.parametrize(
    "command",
    [
        ("providers", "list"),
        ("providers", "list", "--json"),
        ("providers", "test"),
        ("providers", "test", "--json"),
        ("doctor", "--check"),
        ("doctor", "--json"),
    ],
)
def test_a_plugin_that_fails_to_import_shows_no_key(command, empty_folder, monkeypatch, caplog):
    text = profile_text() + "\n[providers.bad]\nenabled = true\n"
    (empty_folder / "config.toml").write_text(text, encoding="utf-8")
    (empty_folder / ".env").write_text(f"MY_KEY={SECRET}\n", encoding="utf-8")
    install(monkeypatch, ImportError(IN_PATH + f" https://me:{SECRET}@host.invalid"))
    with caplog.at_level(logging.WARNING):
        result = run(*command)
    clean(result.output)
    clean(caplog.text)
    assert "api.example.invalid" in result.output + caplog.text
    settings = load_settings(empty_folder / "config.toml")
    clean(repr(settings))
    with pytest.raises(ConfigError) as caught:
        build("bad", settings)
    clean(str(caught.value))


def test_a_broken_plugin_without_a_table_shows_no_key(project, monkeypatch, caplog):
    (project / "config.toml").write_text(profile_text(), encoding="utf-8")
    install(monkeypatch, ImportError(f"https://me:{SECRET}@host.invalid/x?k={SECRET}"))
    settings = load_settings(project / "config.toml")
    with caplog.at_level(logging.WARNING):
        registry.providers()
        with pytest.raises(ConfigError):
            build("bad", settings)
    assert "host.invalid" in caplog.text
    clean(caplog.text)
    for command in (("providers", "list"), ("providers", "test", "--json")):
        clean(run(*command).output)


def test_a_plugin_without_a_table_shows_no_value_of_the_env(empty_folder, monkeypatch, caplog):
    (empty_folder / "config.toml").write_text(profile_text(), encoding="utf-8")
    (empty_folder / ".env").write_text(f"MY_KEY={SECRET}\n", encoding="utf-8")
    install(monkeypatch, ImportError(IN_PATH))
    settings = load_settings(empty_folder / "config.toml")
    with caplog.at_level(logging.WARNING), pytest.raises(ConfigError):
        build("bad", settings)
    assert "api.example.invalid" in caplog.text
    clean(caplog.text)
    for command in (("providers", "list"), ("providers", "test", "--json")):
        result = run(*command)
        assert "api.example.invalid" in result.output
        clean(result.output)


@pytest.mark.parametrize("flags", [(), ("--json",)])
def test_a_check_of_a_plugin_shows_no_key(flags, project, monkeypatch):
    class Probed(Raising):
        pass

    def factory(table, env):
        env.get("MY_KEY")
        return Probed(IN_PATH)

    made = entry(factory)
    install(
        monkeypatch, ProviderEntry(factory, made.licences, False, (), made.keys, registry._BUILT_IN["synthetic"].probe)
    )
    result = run("providers", "test", "bad", *flags)
    assert result.exit_code == 1
    clean(result.output)
    assert "OSError" in result.output


def test_the_output_of_pytest_shows_no_key(tmp_path):
    (tmp_path / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    (tmp_path / "test_source.py").write_text(
        """import os
from collections.abc import Mapping
from datetime import UTC, datetime

from crypto_quant.providers import registry
from crypto_quant.providers.synthetic import SyntheticProvider
from crypto_quant.testing import data_checks


class Failing(SyntheticProvider):
    def bars(self, spec, price_type, interval, start, end):
        key = os.environ["MY_KEY"]
        raise OSError(f"https://me:{key}@api.example.invalid/v1?apikey={key}")


def test_bars():
    built = registry._BUILT_IN["synthetic"].factory({}, None)
    source = Failing(built.world, built.clock)
    probe = registry._BUILT_IN["synthetic"].probe(source)
    checks = data_checks(source, probe, now=datetime(2026, 12, 25, tzinfo=UTC))
    next(check for check in checks if check.name == "bars.schema").run()
""",
        encoding="utf-8",
    )
    done = subprocess.run(
        [sys.executable, "-m", "pytest", "-c", "pytest.ini", "-p", "no:cacheprovider", "-vv", "-l", "--tb=long"],
        cwd=tmp_path,
        env=os.environ | {"MY_KEY": SECRET},
        capture_output=True,
        text=True,
        check=False,
    )
    output = done.stdout + done.stderr
    assert "1 failed" in output, output
    assert "api.example.invalid" in output
    clean(output)


# The values of the Env go first, on the text as it is; the URLs are cut after.

SHORT_PARTS = "ab1/cd2?ef3gh4ij"  # no part of it has 6 characters, and a cut leaves 7 of them


@pytest.mark.parametrize("how", ["a factory", "a plugin that fails to import"])
def test_the_values_are_replaced_before_the_urls_are_cut(how, empty_folder, monkeypatch, caplog):
    table = "\n[providers.bad]\nenabled = true\n"
    (empty_folder / "config.toml").write_text(profile_text() + table, encoding="utf-8")
    (empty_folder / ".env").write_text(f'MY_KEY="{SHORT_PARTS}"\n', encoding="utf-8")
    message = f"cannot reach https://api.example.invalid/{SHORT_PARTS}/klines"

    def factory(table, env):
        raise OSError(message)

    install(monkeypatch, entry(factory) if how == "a factory" else ImportError(message))
    with caplog.at_level(logging.WARNING):
        result = run("providers", "test", "bad")
    said = result.output + caplog.text
    assert "api.example.invalid/***/klines" in said, said
    assert "ab1/cd2" not in said


def test_a_part_of_a_value_that_a_cut_leaves_is_replaced():
    env = Env({}, {"KEY": "first-part-481?second-part-516@third-part-234/x\nsecond-line-108"})
    text = env.redact("first-part-481 second-part-516 third-part-234 second-line-108")
    assert text == "*** *** *** ***"


@pytest.mark.parametrize("gaps", ["a tuple of texts", "a list"])
def test_what_is_no_gap_is_named_by_its_type(gaps):
    text = "x" * 170 + SECRET

    class Telling(SyntheticProvider):
        def status(self):
            found = (text,) if gaps == "a tuple of texts" else [text]
            return Batch(super().status().frame, found)  # pyrefly: ignore[bad-argument-type]

    (result, *_) = run_checks([named(Telling(WORLD, CLOCK), "venue_status.schema")])
    assert "a tuple of Gap" in result.detail
    assert "str" in result.detail or "list" in result.detail
    assert "xxxx" not in result.detail


ESCAPED = 'Qa7\\wd-K\u00e9y"19\nZu4'


@pytest.mark.parametrize(
    "written",
    [
        repr(ESCAPED),
        repr(OSError(ESCAPED)),
        repr(ESCAPED + "'"),
        json.dumps(ESCAPED),
        json.dumps(ESCAPED, ensure_ascii=False),
        repr(repr(ESCAPED)),
        json.dumps(json.dumps(ESCAPED)),
        repr(json.dumps(ESCAPED)),
    ],
    ids=["repr", "repr of an error", "repr with a quote", "json", "json as text", "twice", "json twice", "both"],
)
def test_a_value_in_an_escaped_form_is_replaced(written):
    said = Env({}, {"KEY": ESCAPED}).redact(written)
    assert "***" in said
    for part in ("Qa7", "Zu4", "wd-K"):
        assert part not in said, said


AWKWARD = "?#@/:%&=\"'\\\n\u00e9"


def invented(count):
    """Values of awkward characters between a few plain ones; the same every time."""
    chance = random.Random(20261225)  # ruff: ignore[suspicious-non-cryptographic-random-usage] - seeded, not a key
    for _ in range(count):
        signs = chance.choices(AWKWARD * 3 + "abcdefgh0123456789", k=chance.randint(6, 24))
        yield "K" + "".join(signs) + "Z"  # an .env value has no quote and no blank at its ends


def test_no_run_of_a_value_is_left_in_any_form():
    for value in invented(400):
        env = Env({"KEY": value}, {})
        assert env.get("KEY") is not None
        urls = [
            f"https://{value}@host.invalid/p",
            f"https://me:{value}@host.invalid/p",
            f"https://host.invalid/{value}/p",
            f"https://host.invalid/p?key={value}&n=1",
        ]
        texts = [text for url in urls for text in (url, repr(url), repr(OSError(url)), json.dumps({"detail": url}))]
        runs = {value[at : at + 6] for at in range(len(value) - 5)}
        for text in texts:
            said = clean_text(text, env)  # as the commands and the registry do it
            assert not [run for run in runs if run in said], (value, text, said)

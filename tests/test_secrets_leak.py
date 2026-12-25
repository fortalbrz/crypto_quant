"""The error text of a provider can hold a key: it leaves the package without it. The keys here are invented."""

from __future__ import annotations

import errno
import html
import itertools
import json
import logging
import os
import random
import re
import string
import subprocess
import sys
import time
from collections.abc import Mapping
from datetime import UTC, date, datetime, timedelta
from types import MappingProxyType
from urllib.parse import quote, quote_plus, unquote, unquote_plus

import pytest

from crypto_quant import _redact
from crypto_quant._redact import clean as clean_text
from crypto_quant.cli.provider_cmds import _failed_build
from crypto_quant.config import loader
from crypto_quant.config.loader import load_settings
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
from crypto_quant.testing.data import _data_checks, _run_checks
from tests.config_samples import SHIPPED
from tests.conftest import run

SECRET = "Inv3nted/Key+4815162342"
NOW = datetime(2026, 12, 25, tzinfo=UTC)
LICENCE = Licence(storage="allowed", terms_url="https://example.invalid/terms", read_on=date(2026, 12, 1))
DAY = datetime(2024, 1, 10, tzinfo=UTC)
SOURCE = registry._BUILT_IN["synthetic"].factory({}, None, SHIPPED)  # pyrefly: ignore[bad-argument-type]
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


def profile_text():
    """The shipped file without Binance, which `providers test` would ask over the network."""
    return loader.profile_text().split("\n[providers.binance]")[0]


def install(monkeypatch, found):
    monkeypatch.setattr(registry, "entry_points", lambda *, group: [Point("bad", found)])


def entry(factory):
    probe = Probe(DAY, DAY + timedelta(days=1), "1h", None, None, None, None)
    licences = MappingProxyType({"rest": LICENCE})
    return ProviderEntry(factory, licences, False, (), {"enabled": ENABLED}, lambda source: probe)


def raising_factory(table, env, limits):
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

    def factory(table, env, limits):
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
    built = registry._BUILT_IN["synthetic"].factory({}, None, None)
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

    def factory(table, env, limits):
        raise OSError(message)

    install(monkeypatch, entry(factory) if how == "a factory" else ImportError(message))
    with caplog.at_level(logging.WARNING):
        result = run("providers", "test", "bad")
    said = result.output + caplog.text
    assert "api.example.invalid/***" in said, said
    assert "ab1/cd2" not in said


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


# Through every real way out, the values and the secrets of the URLs are found in the text as it was raised.


def installed(folder, monkeypatch, dotenv, message=None, factory=None, **env):
    """A project with the plugin "bad" of which the bars raise ``message``, and these variables."""
    table = "\n[providers.bad]\nenabled = true\n"
    (folder / "config.toml").write_text(profile_text() + table, encoding="utf-8")
    (folder / ".env").write_text(dotenv, encoding="utf-8", newline="")
    for name, value in env.items():
        monkeypatch.setenv(name, value)

    def made(table, env, limits):
        key = env.get("MY_KEY")
        assert message is not None
        return Raising(message(key.reveal() if key else ""))

    built = entry(factory or made)
    probe = registry._BUILT_IN["synthetic"].probe
    install(monkeypatch, ProviderEntry(built.factory, built.licences, False, (), built.keys, probe))


def told(folder, monkeypatch, flags, dotenv, message):
    """What ``providers test bad`` says, as text; with ``--json`` the decoded details too."""
    installed(folder, monkeypatch, dotenv, message)
    result = run("providers", "test", "bad", *flags)
    assert result.exit_code == 1, result.output
    said = result.output
    if flags:
        said += "\n".join(found["detail"] for found in json.loads(result.stdout)["bad"])
    assert "OSError" in said, said
    return said


FLAGS = pytest.mark.parametrize("flags", [(), ("--json",)], ids=["text", "json"])


@FLAGS
@pytest.mark.parametrize("sign", ["'", "<", " ", "`"], ids=["quote", "less than", "blank", "backtick"])
def test_a_key_in_a_query_is_gone_whatever_stands_in_it(sign, flags, empty_folder, monkeypatch):
    def message(key):
        return f"401 for https://api.example.invalid/v1/klines?symbol=X&apikey={key}&n=1"

    said = told(empty_folder, monkeypatch, flags, f'MY_KEY="Zk9{sign}QwErTy481516"\n', message)
    assert "https://api.example.invalid/v1/klines" in said
    assert "QwErTy" not in said, said


@FLAGS
def test_a_url_of_the_env_file_leaves_the_other_urls_recognised(flags, empty_folder, monkeypatch):
    def message(key):
        return "GET https://me:pw12345678@host.example/x?signature=abcdef123456"

    said = told(empty_folder, monkeypatch, flags, "RPC_URL=https://node.example/v2\n", message)
    assert "https://host.example/x" in said, said
    assert "pw12345678" not in said
    assert "abcdef123456" not in said


def test_the_suite_alone_cuts_a_password_with_a_quote():
    message = "proxy https://me:pa'Ss4815162342@proxy.invalid:8080 failed"
    (result,) = run_checks([named(Raising(message), "bars.schema")])
    assert "https://proxy.invalid:8080 failed" in result.detail
    assert "Ss4815162342" not in result.detail


@FLAGS
def test_a_value_that_a_client_escapes_only_in_part_is_found(flags, empty_folder, monkeypatch):
    def message(key):
        written = quote(key, safe="'[]")  # as requests leaves a quote and brackets
        return f"cannot reach https://api.example.invalid/{written}/klines"

    said = told(empty_folder, monkeypatch, flags, 'MY_KEY="Qw|Er\'Ty[481516]"\n', message)
    assert "https://api.example.invalid/***/klines" in said, said
    assert "481516" not in said


@FLAGS
def test_a_url_in_which_a_value_was_found_loses_its_query(flags, empty_folder, monkeypatch):
    def message(key):
        return f"cannot reach https://api.example.invalid/{key}/p?token=abcdef123456"

    said = told(empty_folder, monkeypatch, flags, 'MY_KEY="Ab cd 481516"\n', message)
    assert "abcdef123456" not in said, said
    assert "481516" not in said


UNCHANGED = [
    "cannot read C:\\Users\\somebody\\data\\store\\bars.parquet",
    "no such file: /home/somebody/data/store/bars.parquet",
    "no bar between 05:00 and 06:00 of 2024-01-09T00:00:00+00:00",
    "no specification of synthetic:perp:AAAUSDX",
    "cannot reach https://api.example.invalid:8443/v1/klines",
    "tried 'https://a.example:8080/x', 'https://b.example' and \"https://c.example/y\"",
]


@pytest.mark.parametrize("text", UNCHANGED)
def test_a_text_without_a_secret_stays_as_it_is(text):
    env = Env({}, {"RPC_URL": "https://node.example/v2", "MY_KEY": SECRET})
    assert clean_text(text, env) == text
    assert clean_text(text) == text


# Many values of awkward characters, through each way out.

SIGNS = "?#@/:%&=+\"'\\<>|[]{};,` \n\t\u00e9\u20ac\U0001f600"
RPC_URL = "https://node.example/v2"
PASSWORD, SIGNATURE = "pw12345678", "abcdef123456"


def invented(count):
    """Values of letters, digits and awkward signs, from few signs to many; the same every time."""
    chance = random.Random(20261225)  # ruff: ignore[suspicious-non-cryptographic-random-usage] - seeded, not a key
    for number in range(count):
        plain = string.ascii_letters + string.digits
        signs = plain + SIGNS * (number % 4 * 2)
        yield "".join(chance.choices(signs, k=chance.choice([chance.randint(6, 12), chance.randint(6, 80)])))


ESCAPES = {
    "repr": lambda text: repr(text)[1:-1],
    "ascii": lambda text: ascii(text)[1:-1],
    "json": lambda text: json.dumps(text)[1:-1],
    "json as text": lambda text: json.dumps(text, ensure_ascii=False)[1:-1],
}
ENCODINGS = [
    lambda text: quote(text, safe=""),
    lambda text: quote(text, safe="'[]"),  # as requests leaves a quote and brackets
    quote_plus,
]


def coded(value, chance):
    """A value as it can stand in a text: encoded for a URL, for HTML, sign by sign in different ways, and escaped."""
    how = chance.randrange(5)
    text = value
    if how in {1, 2}:
        for _ in range(how):
            text = chance.choice(ENCODINGS)(text)
    elif how == 3:
        text = html.escape(text)
    elif how == 4:
        text = "".join(chance.choice([sign, quote(sign, safe=""), html.escape(sign)]) for sign in text)
    for _ in range(chance.randint(0, 4)):
        text = chance.choice(list(ESCAPES.values()))(text)
    return text


def messages(value):
    """An error that names a value in each part of a URL and in a cell, in different ways, beside other URLs."""
    chance = random.Random(value)  # ruff: ignore[suspicious-non-cryptographic-random-usage] - seeded, not a key

    def part():
        return coded(value, chance)

    urls = [
        f"https://{part()}@host.invalid/p",
        f"https://me:{part()}@host.invalid/p",
        f"https://host.invalid/{part()}/p",
        f"https://host.invalid/p?key={part()}&n=1",
        f"'https://host.invalid/{part()}/p?key={part()}'",
        f"https://host.invalid/{value}/p?key={value}",
    ]
    cells = f"cell '{part()}', {{'a':'{part()}','b':1}}"
    other = f"GET https://me:{PASSWORD}@host.example/x?signature={SIGNATURE} of {RPC_URL}/block"
    chance.shuffle(urls)
    plain = " then ".join([*urls, cells, other])
    return [plain, repr(plain), repr(OSError(*urls)), json.dumps({"detail": urls, "other": other})]


def decoded(text):
    """What can be read out of a text by decoding it again and again, one coding at a time."""
    escape = re.compile(r"\\(?:x([0-9a-f]{2})|u([0-9a-f]{4})|U([0-9a-f]{8})|(.))", re.DOTALL)

    def sign(found):
        code = found[1] or found[2] or found[3]
        return chr(int(code, 16)) if code else {"n": "\n", "t": "\t"}.get(found[4], found[4])

    yield text
    for _ in range(4):
        for step in (lambda text: escape.sub(sign, text), unquote, unquote_plus, html.unescape):
            text = step(text)
            yield text


def nothing_left(value, said):
    for text in {*decoded(said)}:
        for secret in (value, PASSWORD, SIGNATURE):
            left = [secret[at : at + 6] for at in range(len(secret) - 5) if secret[at : at + 6] in text]
            assert not left, (value, left, said)


def held(value):
    env = Env({"KEY": value}, {"RPC_URL": RPC_URL})
    key = env.get("KEY")
    assert key is not None
    assert key.reveal() == value
    return env


def test_a_failing_check_leaves_no_run_of_any_value():
    probe = registry._BUILT_IN["synthetic"].probe(SOURCE)
    for value in invented(400):
        env = held(value)
        for message in messages(value):
            checks_of = _data_checks(Raising(message), probe, NOW, env)
            (result,) = _run_checks([next(c for c in checks_of if c.name == "bars.schema")], env)
            nothing_left(value, result.detail)


def test_a_factory_that_raises_leaves_no_run_of_any_value():
    for value in invented(400):
        env = held(value)
        for message in messages(value):
            (result,) = _failed_build(f"OSError: {message}", env)
            nothing_left(value, result.detail)


def written_to_env(value):
    return value.replace("\\", "\\\\").replace("'", "\\'")


def test_a_plugin_that_fails_to_import_leaves_no_run_of_any_value(empty_folder, monkeypatch, caplog):
    for value in invented(400):
        caplog.clear()
        dotenv = f"KEY='{written_to_env(value)}'\nRPC_URL={RPC_URL}\n"
        installed(empty_folder, monkeypatch, dotenv)
        install(monkeypatch, ImportError(" ".join(messages(value))))
        settings = load_settings(empty_folder / "config.toml")
        key = settings.env.get("KEY")
        assert key is not None
        assert key.reveal() == value
        ((_, why),) = settings.unchecked
        nothing_left(value, why)
        nothing_left(value, caplog.text)


@pytest.mark.parametrize("value", list(invented(12)))
def test_the_commands_leave_no_run_of_a_value(value, empty_folder, monkeypatch, caplog):
    dotenv = f"MY_KEY='{written_to_env(value)}'\nRPC_URL={RPC_URL}\n"
    for flags in ((), ("--json",)):
        nothing_left(value, told(empty_folder, monkeypatch, flags, dotenv, lambda key: messages(key)[0]))
    install(monkeypatch, ImportError(" ".join(messages(value))))
    for command in (("providers", "list"), ("providers", "test", "--json"), ("doctor", "--check")):
        caplog.clear()
        result = run(*command)
        nothing_left(value, result.output + caplog.text)


# The parts of a value that is a URL, the lines of a key, and the variables that have the name of a secret.

PATH_KEY = "Ab12Cd34Ef56"
URLLIB = (
    f"HTTPSConnectionPool(host='node.example', port=443): Max retries exceeded with url: /v2/{PATH_KEY} (Caused by X)"
)


@FLAGS
@pytest.mark.parametrize("where", ["bars", "factory"])
def test_the_key_in_the_path_of_a_url_of_the_env_is_found(where, flags, empty_folder, monkeypatch):
    def raising(table, env, limits):
        raise OSError(URLLIB)

    dotenv = f"RPC_URL=https://node.example/v2/{PATH_KEY}\n"
    installed(empty_folder, monkeypatch, dotenv, lambda key: URLLIB, raising if where == "factory" else None)
    result = run("providers", "test", "bad", *flags)
    assert "node.example" in result.output, result.output
    assert "/v2/***" in result.output
    assert PATH_KEY not in result.output


URL_VALUE = "wss://user-481516:pass%40word-23@rpc.example.invalid:8546/v3/seg+ment-4242/xy?apikey=q%2Fvalue-99&n=1"


@pytest.mark.parametrize(
    "part",
    ["user-481516", "pass%40word-23", "pass@word-23", "seg+ment-4242", "q%2Fvalue-99", "q/value-99"],
)
def test_each_part_of_a_url_value_is_a_value(part):
    env = Env({}, {"RPC_URL": URL_VALUE})
    assert env.redact(f"got {part} back") == "got *** back"


def test_the_scheme_and_the_host_of_a_url_value_stay():
    env = Env({}, {"RPC_URL": URL_VALUE, "OTHER_URL": "https://node.example.invalid/v2"})
    text = "wss and https to rpc.example.invalid:8546 and node.example.invalid, path v3 and v2"
    assert env.redact(text) == text


PEM = "-----BEGIN PRIVATE KEY-----\nMIIinvented0001abc\nq8Zinvented0002def\n-----END PRIVATE KEY-----"


def test_each_line_of_a_key_is_a_value():
    env = Env({}, {"SIGNING": PEM})
    text = "bad line MIIinvented0001abc, then q8Zinvented0002def"
    assert env.redact(text) == "bad line ***, then ***"
    armour = "expected -----BEGIN PRIVATE KEY----- and -----END PRIVATE KEY-----"
    assert env.redact(armour) == armour


@pytest.mark.parametrize(
    "name",
    [
        "API_KEY",
        "APIKEY",
        "x_secret_y",
        "Token",
        "GH_TOKEN",
        "PASSWORD",
        "DB_PASSWD",
        "PASSPHRASE_A",
        "CREDENTIAL",
        "AWS_CREDENTIALS",
        "WALLET_MNEMONIC",
        "PRIVATE",
        "BASIC_AUTH",
        "API_KEYS",
        "TOKENS",
        "API_KEY2",
        "BINANCE_KEY1",
        "KEYS2_OLD",
        "DB_PASSWORDS",
    ],
)
def test_a_variable_with_the_name_of_a_secret_is_known_from_the_start(name):
    env = Env({name: "env-value-481516"}, {})
    assert env.redact("got env-value-481516") == "got ***"
    assert name not in repr(env)
    assert "481516" not in repr(env)


@pytest.mark.parametrize("name", ["KEYBOARD_LAYOUT", "AUTHOR", "TOKENIZER", "HOME", "SECRETARY", "KEYSTONE", "KEY1ST"])
def test_a_variable_with_another_name_is_not_known_unasked(name):
    env = Env({name: "env-value-481516"}, {})
    assert env.redact("got env-value-481516") == "got env-value-481516"


# No value ever reaches a function that opens files: the error of such a function holds the value.

FILE_FUNCTIONS = ("stat", "lstat", "open", "scandir", "listdir", "readlink", "access")
LONG_TOKEN = "Lt4815162342" * 25  # more characters than Linux allows in the name of a file


@pytest.fixture
def no_file_for_a_value(monkeypatch):
    """Let a function of ``os`` raise as Linux does when a value reaches it, before the system sees the value."""

    def refusing(real):
        def called(path, *args, **kwargs):
            if "4815162342" in str(path):
                raise OSError(errno.ENAMETOOLONG, "File name too long", str(path))
            return real(path, *args, **kwargs)

        return called

    for name in FILE_FUNCTIONS:
        monkeypatch.setattr(os, name, refusing(getattr(os, name)))


@pytest.mark.usefixtures("no_file_for_a_value")
@pytest.mark.parametrize(
    "token", [LONG_TOKEN, "//Lt4815162342/share", "\\\\Lt4815162342\\share"], ids=["long", "//", "\\\\"]
)
@pytest.mark.parametrize(
    "command",
    [
        ("providers", "list"),
        ("providers", "test"),
        ("providers", "test", "--json"),
        ("config", "show"),
        ("config", "diff"),
        ("doctor", "--check"),
    ],
    ids=" ".join,
)
def test_no_value_of_the_environment_reaches_a_file_function(command, token, empty_folder, monkeypatch, caplog):
    installed(empty_folder, monkeypatch, "", BAD_TOKEN=token)
    install(monkeypatch, ImportError(f"the key {token} was refused"))
    result = run(*command)
    said = result.output + caplog.text
    assert not isinstance(result.exception, OSError)
    assert "was refused" in said, said
    assert "4815162342" not in said


@pytest.mark.usefixtures("no_file_for_a_value")
def test_a_path_in_a_variable_with_the_name_of_a_secret_is_hidden():
    env = Env({"SSH_AUTH_SOCK": "/tmp/agent-4815162342", "PIN_KEY": "12345"}, {})
    assert env.redact("cannot open /tmp/agent-4815162342, code 12345") == "cannot open ***, code 12345"


@pytest.mark.parametrize("command", [("providers", "list"), ("providers", "test", "--json"), ("doctor", "--json")])
def test_a_plugin_that_shows_an_unasked_secret_of_the_environment(command, empty_folder, monkeypatch, caplog):
    text = profile_text() + "\n[providers.bad]\nenabled = true\n"
    (empty_folder / "config.toml").write_text(text, encoding="utf-8")
    monkeypatch.setenv("BAD_API_KEY", "env-value-481516")
    install(monkeypatch, ImportError(f"the key {os.environ['BAD_API_KEY']} was refused"))
    with caplog.at_level(logging.WARNING):
        load_settings(empty_folder / "config.toml")
        result = run(*command)
    assert "was refused" in caplog.text
    for said in (caplog.text, result.output):
        assert "481516" not in said, said
        assert "BAD_API_KEY" not in said


# What is found is found however it is written: a cell that holds JSON in JSON, a sign that belongs to another escape.


@FLAGS
@pytest.mark.parametrize("cell", ["series_id", "source"])
def test_a_cell_that_holds_json_in_json_shows_no_key(cell, flags, empty_folder, monkeypatch):
    class Telling(SyntheticProvider):
        def series(self, series_id, start, end):
            batch = super().series(series_id, start, end)
            inner = json.dumps({"key": ESCAPED})
            return Batch(batch.frame.assign(**{cell: json.dumps({"body": inner})}), batch.gaps)

    dotenv = f"MY_KEY='{written_to_env(ESCAPED)}'\n"
    installed(empty_folder, monkeypatch, dotenv, factory=lambda table, env, limits: Telling(WORLD, CLOCK))
    result = run("providers", "test", "bad", *flags)
    said = result.output
    if flags:
        said += "\n".join(found["detail"] for found in json.loads(result.stdout)["bad"])
    assert f"the {cell}" in said, said
    for part in ("Qa7", "wd-K", "Zu4"):
        assert part not in said, said


@pytest.mark.parametrize(
    ("value", "text"),
    [
        ("token481516ab", "no file C:\\keys\\token481516ab"),
        ("nd'ab481516", "no file C:\\keys\\nd\\'ab481516"),
        ("ab12cd34ef", "done 100%ab12cd34ef"),
        ("ab12cd34ef", "done 100%%61%62%31%32%63%64%33%34%65%66"),
        ("ab&amp;cd\\x41481516", "%2561b%26amp%3Bcd%5Cx41481516"),
        ("abc de fgh ij", "'abc de '\n  'fgh ij"),
        ("abc de fgh ij", "'abc de '\\n  'fgh ij"),
        ("ab\\ncd481516", "ab%5Cncd481516"),
        ("ab\\u00e9cd481516", "ab%255Cu00e9cd481516"),
        ("ab&cd481516", "ab%26amp%3Bcd481516"),
        ("ab'cd481516", "ab&amp;#39;cd481516"),
        ("ab&lt;cd481516", "ab%26lt%3Bcd481516"),
        ("ab%41cd481516", "ab%252541cd481516"),
        ("ab cd+48/1516", "ab+cd%2B48%2F1516"),
        ("ab\ncd481516", "ab\\\\\\\\ncd481516"),
        ("\U0001f600ab-cd", "\\\\ud83d\\\\ude00ab-cd"),
        ("\u043f\u0430\u0440\u043e\u043b\u044c", quote(quote("\u043f\u0430\u0440\u043e\u043b\u044c"))),
        ("ab\\c?d", "ab\\\\\\\\c%3Fd"),
        ("?#@/:%", "%3F%23%40%2F%3A%25"),
        ("=}&[%,", "%3D%7D%26%5B%25%2C"),
    ],
)
def test_a_value_is_found_whatever_was_escaped_around_it_and_in_it(value, text):
    said = clean_text(text, Env({}, {"KEY": value}))
    assert said.endswith("***"), said
    assert "abc" not in said
    assert "481516" not in said


@pytest.mark.parametrize("text", ['got "Ab1""2Cd%E934"', "got Ab1 2Cd34", "got Ab1''2C\nd-34"])
def test_a_value_is_found_when_its_signs_are_lost_or_written_in_an_unknown_way(text):
    said = clean_text(text, Env({}, {"KEY": 'Ab1"2Cd\u00e934'}))
    assert said.strip('"') in {"got ***", 'got "***'}


def test_the_signs_around_a_value_go_with_it_and_no_others():
    env = Env({}, {"KEY": "?#Ab12Cd34=="})
    assert env.redact("got '?#Ab12Cd34==' (%3F%23Ab12Cd34%3D%3D), [?#Ab12Cd34==]") == "got '***' (***), [***]"


# A long text of somebody else: a part is shown, and the time does not depend on the rest.

SHOWN = 4000


@pytest.mark.parametrize("env", [None, Env({}, {"KEY": SECRET})], ids=["alone", "with an Env"])
def test_of_a_long_text_only_the_start_is_shown(env):
    text = "word " * 1000
    assert clean_text(text[:SHOWN], env) == text[:SHOWN]
    assert clean_text(text, env) == text[:SHOWN] + " [1,000 more characters are not shown]"


@pytest.mark.parametrize("value", [SECRET, "Ab1/" * 100, "Ab1/" * 3000], ids=["short", "long", "longer than the start"])
@pytest.mark.parametrize("before", [0, 3990, 3999])
@pytest.mark.parametrize("coded", [str, lambda value: quote(quote(value, safe=""))], ids=["plain", "percent twice"])
def test_a_value_on_the_border_is_found_whole(value, before, coded):
    env = Env({}, {"KEY": value})
    text = "-" * before + coded(value) + " and more" * 1000
    for said in (clean_text(text, env), env.redact(text)):
        assert said.startswith("-" * before + "***"), said
        assert "b1" not in said
        assert "Inv3" not in said


def test_a_user_that_is_longer_than_what_is_read_is_not_shown():
    for text in (f"at https://{'Ab1c' * 3000}@host.invalid/x", f"at https://me:{'Ab/1' * 3000}@host.invalid/x"):
        said = clean_text(text)
        assert said.startswith("at https://*** ["), said


SLOW = {
    "names with dots": "a." * 500_000,
    "brackets": "(/" * 500_000,
    "backslashes": "\\" * 1_000_000,
    "one letter": "a" * 1_000_000,
    "percent signs": "%25" * 330_000,
    "percent in entities": "%26amp%3B" * 110_000,
    "ampersands": "&amp;" * 200_000,
    "urls": "a://" * 250_000,
    "quoted urls": "'a://b'," * 125_000,
    "quotes": "'x" * 500_000,
    "colons": ":\\/" * 330_000,
    "queries": "/?" * 500_000,
}
KEYS = {f"KEY_{number}": f"Inv/{number * 7919:08x}\\n+{number:08x}" for number in range(600)}


def fastest(call):
    """The time of the best of three runs, so that a busy machine does not count."""

    def once():
        start = time.perf_counter()
        call()
        return time.perf_counter() - start

    return min(once() for _ in range(3))


@pytest.mark.parametrize("text", SLOW.values(), ids=SLOW)
def test_no_text_takes_long(text):
    env = Env({}, KEYS | {"LETTERS": "a" * 300})
    assert fastest(lambda: clean_text(text)) < 1
    assert fastest(lambda: clean_text(text, env)) < 1
    assert fastest(lambda: env.redact(text)) < 1


def test_many_texts_with_many_values_do_not_take_long():
    env = Env({}, KEYS)
    text = f"GET https://me:pw@host.invalid/v1?k={KEYS['KEY_7']} failed"
    assert fastest(lambda: [clean_text(f"{text} {number}", env) for number in range(64)]) < 1


# When the filter itself fails, nothing of the text is shown.


@pytest.mark.parametrize("flags", [(), ("--json",)], ids=["text", "json"])
def test_a_filter_that_fails_hides_the_message(flags, empty_folder, monkeypatch, caplog):
    def failing(text):
        raise ValueError(f"cannot read {text}")

    installed(empty_folder, monkeypatch, f"MY_KEY={SECRET}\n", lambda key: f"the key {key}")
    monkeypatch.setattr(_redact, "_rounds", failing)
    result = run("providers", "test", "bad", *flags)
    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit)
    assert "message is hidden" in result.output
    clean(result.output)
    install(monkeypatch, ImportError(IN_PATH))
    result = run("providers", "test", "bad", *flags)
    assert "message is hidden" in result.output + caplog.text
    clean(result.output + caplog.text)


# A URL in quotes ends at its quote.


@FLAGS
def test_what_follows_a_quoted_url_stays(flags, empty_folder, monkeypatch):
    def message(key):
        return "{'url':'https://a.invalid/x?k=1','path':'/v1/y?k=2','status':429,'msg':'too many'}"

    said = told(empty_folder, monkeypatch, flags, "", message)
    assert "{'url':'https://a.invalid/x','path':'/v1/y','status':429,'msg':'too many'}" in said, said


QUOTED = {
    "a list": (
        "['https://a.example/x?k=1', 'https://me:pw@b.example/y']",
        "['https://a.example/x', 'https://b.example/y']",
    ),
    "brackets": ("open('https://a.example/x?k=1')", "open('https://a.example/x')"),
    "a blank": ("GET 'https://a.example/x?k=1' failed", "GET 'https://a.example/x' failed"),
    "the end": ("GET 'https://a.example/x#k'", "GET 'https://a.example/x'"),
    "a quote inside": ("GET 'https://a.example/x?k=it's&n=1' failed", "GET 'https://a.example/x' failed"),
    "no quote before": ("GET https://a.example/x?k='a','b' failed", "GET https://a.example/x failed"),
    "a password": ("GET 'https://me:pa':Ss48@a.example/x' failed", "GET 'https://a.example/x' failed"),
    "an address after it": (
        "['https://a.invalid/x','mail me@b.invalid']",
        "['https://a.invalid/x','mail me@b.invalid']",
    ),
    "slashes escaped": ('{"u":"https:\\/\\/me:pw@a.example\\/x?k=1"}', '{"u":"https:\\/\\/a.example\\/x"}'),
}


@pytest.mark.parametrize(("text", "expected"), QUOTED.values(), ids=QUOTED)
def test_where_a_url_ends(text, expected):
    assert clean_text(text) == expected


HIDDEN_HOST, SHOWN_HOST = "GET 'https://*** failed", "GET 'https://a.example/x' failed"


@pytest.mark.parametrize(
    ("user", "expected"),
    [
        ("me:p/a',Ss48", SHOWN_HOST),
        ("me:p?a',Ss48", HIDDEN_HOST),
        ("me:p#a',Ss48", HIDDEN_HOST),
        ("me:pa',S/s48", SHOWN_HOST),
        ("me:p/a')S/s48", SHOWN_HOST),
        ("Ab12',Ss48", SHOWN_HOST),
    ],
)
def test_a_quote_before_an_at_does_not_end_a_url(user, expected):
    assert clean_text(f"GET 'https://{user}@a.example/x' failed") == expected


def test_a_value_that_crosses_the_quote_goes_whole_and_so_does_the_query():
    env = Env({}, {"KEY": "AB12',CD34"})
    said = clean_text("{'url':'https://a.invalid/x?t=Zz481516&k=AB12',CD34&n=Yy481516','status':429}", env)
    assert "'https://a.invalid/x" in said
    assert "'status':429}" in said
    for part in ("481516", "AB12", "CD34"):
        assert part not in said, said


# What of a value shows alone: each URL and each key of a list, the parts of a URL whatever they hold, the lines of a key.

NODES = (
    "wss://a.example/v3/Qa4815162342zx,https://b.example:8545/v2/Wb4815162342cv\thttps://me:Er4815162342df@c.example/x"
)
PASSWORD_URL = "https://user4815162342:Pa?ss#4815162342/w@node.example/v3/Key4815162342#Frag&4815162342?ment"
KEY_LINE = "MIIinvented4815162342abc"
IN_ONE_LINE = "-----BEGIN PRIVATE KEY-----{0}" + KEY_LINE + "{0}q8Zinvented4815162342de{0}-----END PRIVATE KEY-----{0}"
SHOWN_ALONE = {
    "a line break at the end": ("Tk4815162342ab\n", ["Tk4815162342ab"]),
    "a list of URLs": (NODES, ["Qa4815162342zx", "Wb4815162342cv", "Er4815162342df"]),
    "a password with marks": (
        PASSWORD_URL,
        ["user4815162342", "Pa?ss#4815162342/w", "Key4815162342", "Frag&4815162342?ment", "Pa%3Fss%234815162342%2Fw"],
    ),
    "a password like a port": (
        "https://user4815162342:80?4815162342@node.example",
        ["user4815162342", "80?4815162342"],
    ),
    "a list of keys": ("Ka4815162342,Kb4815162342; Kc4815162342", ["Ka4815162342", "Kb4815162342", "Kc4815162342"]),
    "a list as JSON": (json.dumps(["Ka4815162342", "Kb4815162342"]), ["Ka4815162342", "Kb4815162342"]),
    "lines of short words": ("ab12 cd34 ef56\ngh78 ij90 kl12", ["ab12 cd34 ef56", "gh78 ij90 kl12"]),
    "short words in one line": ("ab12 cd34\\r\\ngh78 ij90", ["ab12 cd34", "gh78 ij90"]),
    "a password with a comma in a list": (
        "https://me:Pa,481,52@a.example/x,https://b.example:8545/y ; https://c.example",
        ["Pa,481,52"],
    ),
    "a query with marks": ("https://a.example/x?k=ab1?cd2#ef3&n=1", ["ab1?cd2#ef3", "ab1?cd2", "ef3&n=1"]),
    "a segment with marks": ("https://a.example/v2/ab1&cd2;ef3/x", ["ab1&cd2;ef3"]),
    "an at in every part": (
        "https://user48:P@4?815@a.example/a@bc12/x?k=d@ef34",
        ["user48", "P@4?815", "a@bc12", "d@ef34"],
    ),
    "a token as user": ("https://eyJh48.eyJz15.Sf_l16:/23@a.example/x", ["eyJh48.eyJz15.Sf_l16"]),
    "a list of URLs as JSON": (json.dumps(["https://a.example/x", "https://b.example/p#a?b;1&?"]), ["a?b;1&?"]),
    "a list of padded keys": ("=3lW/1,=4mX/2", ["=3lW/1", "=4mX/2"]),
    "a padded key": ("==Pk4815162342,4", ["Pk4815162342,4"]),
    "a key in one line": (IN_ONE_LINE.format("\\n"), [KEY_LINE, "q8Zinvented4815162342de"]),
    "a key in one line of Windows": (IN_ONE_LINE.format("\\r\\n"), [KEY_LINE, "q8Zinvented4815162342de"]),
    "a key with blanks": (IN_ONE_LINE.format(" "), [KEY_LINE, "q8Zinvented4815162342de"]),
}


@FLAGS
@pytest.mark.parametrize(("value", "parts"), SHOWN_ALONE.values(), ids=SHOWN_ALONE)
def test_what_of_a_value_can_show_alone_is_found(value, parts, flags, empty_folder, monkeypatch):
    installed(empty_folder, monkeypatch, "", lambda key: f"refused {' and '.join(parts)}.", BAD_KEY=value)
    result = run("providers", "test", "bad", *flags)
    assert f"refused {' and '.join(['***'] * len(parts))}." in result.output, result.output


@pytest.mark.parametrize("value", [value for value, _ in SHOWN_ALONE.values()], ids=SHOWN_ALONE)
def test_the_hosts_of_a_value_and_the_frame_of_a_key_stay(value):
    text = "a.example, b.example:8545, c.example, node.example; -----BEGIN PRIVATE KEY----- is missing"
    assert clean_text(text, Env({"BAD_KEY": value}, {})) == text


@pytest.mark.parametrize(
    "value",
    [
        "https://node.example:8545/v2/x?mail=me@home.example",
        "https://node.example/@scope/x",
        "https://node.example?mail=me@home.example",
        "https://me:pa?@node.example",
        "http://localhost:8545/x?t=a:b@c",
        "http://10.11.12.13:8545/?t=a:b@c",
        "https://node.example/ https://localhost:8545/,wss://10.11.12.13:8545",
        "https://node.example:8545,https://me:pw@localhost:8545",
    ],
)
def test_the_host_of_a_url_with_an_at_elsewhere_stays(value):
    text = "cannot reach node.example or node.example:8545, localhost:8545, 10.11.12.13:8545 by https: or wss:"
    assert clean_text(text, Env({}, {"RPC_URL": value})) == text


def test_the_parts_of_a_url_value_leave_no_run():
    for user, password, segment, asked, mark in itertools.batched(invented(1000), 5, strict=True):
        parts = (user, password, segment, asked, mark)
        url = f"https://{quote(user, safe='')}:{password}@node.example/v2/{quote(segment, safe='')}/x"
        env = Env({}, {"RPC_URL": f"{url}?n=1&key={quote(asked, safe='')}#{quote(mark, safe='')}"})
        for part in parts:
            for message in messages(part):
                nothing_left(part, clean_text(message, env))
        assert "node.example" in clean_text("cannot reach node.example", env)

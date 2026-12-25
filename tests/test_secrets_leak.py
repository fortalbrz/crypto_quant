"""The error text of a provider can hold a key: it leaves the package without it. The keys here are invented."""

from __future__ import annotations

import errno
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
from crypto_quant.cli.provider_cmds import _failed_build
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
from crypto_quant.testing.data import _data_checks, _run_checks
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

    def made(table, env):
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

AWKWARD = "?#@/:%&=\"'\\\n\u00e9 <>|[`"
RPC_URL = "https://node.example/v2"
PASSWORD, SIGNATURE = "pw12345678", "abcdef123456"


def invented(count):
    """Values of awkward characters between a few plain ones; the same every time."""
    chance = random.Random(20261225)  # ruff: ignore[suspicious-non-cryptographic-random-usage] - seeded, not a key
    for _ in range(count):
        signs = chance.choices(AWKWARD * 3 + "abcdefgh0123456789", k=chance.randint(6, 24))
        yield "K" + "".join(signs) + "Z"


def messages(value):
    """An error that names a value in each part of a URL, plain and as clients write it, beside other URLs."""
    part = quote(value, safe="'[]")
    urls = [
        f"https://{value}@host.invalid/p",
        f"https://me:{value}@host.invalid/p",
        f"https://host.invalid/{value}/p",
        f"https://host.invalid/p?key={value}&n=1",
        f"https://host.invalid/{part}/p?key={part}",
    ]
    other = f"GET https://me:{PASSWORD}@host.example/x?signature={SIGNATURE} of {RPC_URL}/block"
    plain = " then ".join([*urls, other])
    return [plain, repr(plain), repr(OSError(*urls)), json.dumps({"detail": urls, "other": other})]


def nothing_left(value, said):
    written = (value, quote(value, safe="'[]"), repr(value)[1:-1], json.dumps(value)[1:-1])
    for form in (*written, PASSWORD, SIGNATURE):
        left = [form[at : at + 6] for at in range(len(form) - 5) if form[at : at + 6] in said]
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
    def raising(table, env):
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
    ],
)
def test_a_variable_with_the_name_of_a_secret_is_known_from_the_start(name):
    env = Env({name: "env-value-481516"}, {})
    assert env.redact("got env-value-481516") == "got ***"
    assert name not in repr(env)
    assert "481516" not in repr(env)


@pytest.mark.parametrize("name", ["KEYBOARD_LAYOUT", "AUTHOR", "TOKENIZER", "HOME", "SECRETARY"])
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

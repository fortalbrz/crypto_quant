"""The registry of providers: nothing is built before the user allows it, and a plugin cannot harm the others."""

from __future__ import annotations

import subprocess
import sys
from collections.abc import Mapping
from dataclasses import asdict, replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from types import MappingProxyType
from typing import cast

import pytest

import crypto_quant
from crypto_quant.config.loader import ConfigInvalidError, Settings, load_settings, profile_text
from crypto_quant.config.schema import SCHEMA, Key
from crypto_quant.config.secrets import Env
from crypto_quant.errors import ConfigError, ProviderDisabledError
from crypto_quant.licence import Licence
from crypto_quant.providers import base, registry
from crypto_quant.providers.base import HttpLimits
from crypto_quant.providers.registry import ProviderEntry, all_licences, build, providers, schema_for
from tests.config_samples import SHIPPED, offline_profile
from tests.conftest import edit, run

LICENCE = Licence(storage="allowed", terms_url="https://example.invalid/terms", read_on=date(2026, 12, 25))
ENABLED = Key("bool", "Use this source", protected=True)
TERMS = Key("date", "The day you accepted the terms", protected=True)
GOOD_KEYS = {"enabled": ENABLED, "depth": Key("int", "Levels of the book", minimum=1)}
TERMS_KEYS = {"enabled": ENABLED, "accept_terms": TERMS}
ON = {"enabled": True, "accept_terms": "2026-12-01"}


class Made:
    name = "made"
    licences: Mapping[str, Licence] = MappingProxyType({"rest": LICENCE})

    def __init__(
        self, table: Mapping[str, object] | None = None, env: Env | None = None, limits: HttpLimits | None = None
    ):
        self.table, self.env, self.limits = table or {}, env, limits


def probe(source):
    raise NotImplementedError


def made(*args):
    """``build``, typed as the stand-in that the factories of these tests make."""
    return cast("Made", build(*args))


def entry(*, keys=GOOD_KEYS, licences=None, needs_terms=False, network=True, factory=Made):
    held = {"rest": LICENCE} if licences is None else licences
    return ProviderEntry(factory, held, needs_terms, ("bars",), keys, probe, network)


class Point:
    def __init__(self, name, found, loaded):
        self.name, self._found, self._loaded = name, found, loaded

    def load(self):
        self._loaded.append(self.name)
        return self._found() if callable(self._found) else self._found


def plugins(monkeypatch, *pairs, **found):
    """Stand in for the installed entry points; returns the names whose code was loaded."""
    loaded: list[str] = []
    points = [Point(name, value, loaded) for name, value in (*pairs, *found.items())]

    def entry_points(*, group):
        assert group == "crypto_quant.providers"
        return points

    monkeypatch.setattr(registry, "entry_points", entry_points)
    return loaded


def raise_importerror():
    raise ImportError("no such module")


def settings_with(table, name="priv"):
    values: dict[str, Mapping[str, object]] = {"http": MappingProxyType(asdict(SHIPPED))}
    if table is not None:
        values["providers"] = MappingProxyType({name: MappingProxyType(table)})
    return Settings(Path("config.toml"), MappingProxyType(values), Env({}, {}), "")


def write(path, text):
    path.write_text(text, encoding="utf-8")
    return path


@pytest.fixture
def built():
    return []


@pytest.fixture
def entries(built):
    def factory(table, env, limits):
        built.append(table)
        return Made(table, env, limits)

    return {"priv": entry(keys=TERMS_KEYS, needs_terms=True, factory=factory)}


@pytest.mark.parametrize(
    ("table", "error"),
    [
        (None, "providers.priv"),
        ({"enabled": False, "accept_terms": "2026-12-01"}, "enabled"),
        ({"enabled": True, "accept_terms": ""}, "accept_terms"),
    ],
)
def test_nothing_is_built_before_the_user_allows_it(table, error, built, entries):
    with pytest.raises(ProviderDisabledError, match=error) as found:
        build("priv", settings_with(table), entries)
    assert "Only you may accept terms" in str(found.value)
    assert built == []  # the factory was never called


@pytest.mark.parametrize("accept", [None, "unset", "soon", "2026-02-30", 20261201])
def test_what_is_no_date_accepts_no_terms(accept, built, entries):
    table = {"enabled": True} if accept is None else {"enabled": True, "accept_terms": accept}
    with pytest.raises(ProviderDisabledError, match=r'accept_terms = "YYYY-MM-DD"'):
        build("priv", settings_with(table), entries)
    assert built == []


@pytest.mark.parametrize("enabled", ["unset", "true", 1])
def test_only_true_enables(enabled, entries):
    with pytest.raises(ProviderDisabledError, match="enabled = true"):
        build("priv", settings_with({"enabled": enabled, "accept_terms": "2026-12-01"}), entries)


def test_the_switch_is_asked_for_before_the_licences():
    with pytest.raises(ProviderDisabledError, match="enabled"):
        build("bare", settings_with({"enabled": False}, "bare"), {"bare": entry(licences={})})


@pytest.mark.parametrize("licences", [{}, {"rest": "MIT"}, {"rest": LICENCE, "archive": None}])
def test_no_registration_without_a_licence(licences):
    with pytest.raises(ConfigError, match="licence"):
        build("bare", settings_with(ON, "bare"), {"bare": entry(licences=licences)})


def test_the_factory_gets_its_table_and_the_environment(entries):
    settings = settings_with(ON)
    source = made("priv", settings, entries)
    assert dict(source.table) == ON
    assert source.env is settings.env


def test_the_factory_gets_the_limits_of_the_file(project, monkeypatch):
    plugins(monkeypatch, good=entry())
    edit(project, "retries = 3 ", "retries = 7 ")
    edit(project, "requests_per_second = 5 ", "requests_per_second = 0.5 ")
    path = project / "config.toml"
    write(path, path.read_text(encoding="utf-8") + "\n[providers.good]\nenabled = true\ndepth = 5\n")
    assert made("good", load_settings(path)).limits == replace(SHIPPED, retries=7, requests_per_second=0.5)


def test_without_network_and_keys_no_table_is_needed():
    source = made("local", settings_with(None), {"local": entry(keys={}, network=False)})
    assert dict(source.table) == {}


@pytest.mark.parametrize("network", [True, False])
def test_any_key_asks_for_the_table(network):
    with pytest.raises(ProviderDisabledError, match=r"\[providers.keyed\]"):
        build("keyed", settings_with(None), {"keyed": entry(network=network)})


def test_an_unknown_name_lists_the_known_ones(entries):
    with pytest.raises(ConfigError, match=r"'other'.*priv"):
        build("other", settings_with(None), entries)


def test_without_entries_build_knows_the_plugins(monkeypatch):
    plugins(monkeypatch, good=entry())
    assert made("good", settings_with(ON, "good")).table["enabled"] is True


@pytest.mark.parametrize(
    "broken",
    [
        {"keys": {}},
        {"keys": {}, "network": False, "needs_terms": True},
        {"keys": {"depth": GOOD_KEYS["depth"]}, "network": False},
        {"keys": {"enabled": Key("str", "text", protected=True)}},
        {"keys": {"enabled": Key("bool", "open")}},
        {"keys": {"enabled": ENABLED}, "needs_terms": True},
        {"keys": {"enabled": ENABLED, "accept_terms": Key("str", "text", protected=True)}, "needs_terms": True},
        {"keys": {"enabled": ENABLED, "accept_terms": Key("date", "open")}},
        {"keys": None},
    ],
)
def test_keys_that_do_not_let_the_user_decide_are_refused(broken, monkeypatch):
    plugins(monkeypatch, wrong=entry(**broken))
    assert "wrong" in providers()  # listed; refused where it would be used
    with pytest.raises(ConfigError, match="wrong"):
        build("wrong", settings_with(ON, "wrong"))
    # A file that names it stays valid: its table is left unchecked.
    assert schema_for({"providers": {"wrong": {}}}).named["providers"]["wrong"] is None


def test_a_broken_plugin_does_not_hide_the_others(monkeypatch, caplog):
    plugins(monkeypatch, bad=raise_importerror, odd="not an entry", good=entry())
    found = providers()
    assert "good" in found
    assert not {"bad", "odd"} & set(found)
    assert "bad" in caplog.text
    assert "odd" in caplog.text


def test_the_first_plugin_of_a_name_stays_and_a_wildcard_is_no_name(monkeypatch, caplog):
    first = entry()
    plugins(monkeypatch, ("twice", first), ("twice", entry()), ("*", entry()))
    found = providers()
    assert found["twice"] is first
    assert "*" not in found
    assert "twice" in caplog.text


def test_all_licences_are_named_by_provider_and_family(monkeypatch):
    other = Licence(storage="local", terms_url="https://example.invalid/other", read_on=date(2026, 12, 25))
    plugins(monkeypatch, good=entry(licences={"rest": LICENCE, "archive": other}), bare=entry(licences={"x": 1}))
    found = all_licences()
    assert found["good:rest"] is LICENCE
    assert found["good:archive"] is other
    assert "bare:x" not in found


@pytest.mark.parametrize("data", [{}, {"providers": 5}, {"providers": []}, {"providers": "good"}])
def test_data_of_any_shape_leaves_the_schema(data, monkeypatch):
    plugins(monkeypatch, good=entry())
    assert schema_for(data) == SCHEMA


def test_the_schema_is_not_changed_and_only_named_plugins_are_loaded(monkeypatch):
    loaded = plugins(monkeypatch, good=entry(), other=entry())
    named = SCHEMA.named
    found = schema_for({"providers": {"good": 1, "goood": {}}})
    assert dict(found.named["providers"]) == {**SCHEMA.named["providers"], "good": GOOD_KEYS}
    assert SCHEMA.named is named
    assert list(SCHEMA.named["providers"]) == ["binance", "deribit"]
    assert loaded == ["good"]


def with_table(folder, table):
    return write(folder / "config.toml", profile_text() + table)


def test_a_plugin_brings_its_own_table(tmp_path, monkeypatch):  # a real file, through load_settings
    plugins(monkeypatch, good=entry())
    source = with_table(tmp_path, "\n[providers.good]\nenabled = true\ndepth = 5\n")
    assert made("good", load_settings(source)).table["depth"] == 5
    write(source, source.read_text(encoding="utf-8").replace(".good]", ".goood]"))
    with pytest.raises(ConfigInvalidError, match=r"providers\.goood"):
        load_settings(source)


@pytest.mark.parametrize("name", ["a.b", 'say "so"'])
def test_a_name_that_needs_quotes(name, tmp_path, monkeypatch):
    plugins(monkeypatch, (name, entry()))
    quoted = "'" + name + "'"
    source = with_table(tmp_path, f"\n[providers.{quoted}]\nenabled = false\ndepth = 5\n")
    with pytest.raises(ProviderDisabledError, match=r"providers\."):
        build(name, load_settings(source))


@pytest.mark.parametrize("name", ["good", "a.b"])
def test_show_prints_the_bound_of_a_key_of_a_plugin(name, project, monkeypatch):
    plugins(monkeypatch, (name, entry()))
    with_table(project, f"\n[providers.'{name}']\nenabled = false\ndepth = 5\n")
    lines = run("config", "show").stdout.splitlines()
    assert [line.split("|")[3].strip() for line in lines if ".depth " in line] == ["at least 1"]


@pytest.mark.parametrize("table", ["providers = 5\n", "[providers]\ngood = 1\n", "[providers.good]\nnew = 1\n"])
def test_a_wrong_table_is_reported_not_crashed_on(table, tmp_path, monkeypatch):
    plugins(monkeypatch, good=entry())
    bare = offline_profile(tables=False)  # "providers = 5" cannot stand beside that table
    text = bare.replace("[paths]", table + "[paths]") if table.startswith("providers") else None
    source = write(tmp_path / "config.toml", text or bare + "\n" + table)
    with pytest.raises(ConfigInvalidError, match="providers"):
        load_settings(source)


def test_plugin_code_is_loaded_only_for_a_table_that_is_not_known(tmp_path, monkeypatch):
    loaded = plugins(monkeypatch, good=entry())
    load_settings(with_table(tmp_path, ""))
    assert loaded == []
    known = schema_for({"providers": {"good": {}}})
    loaded.clear()
    load_settings(with_table(tmp_path, "\n[providers.good]\nenabled = true\ndepth = 5\n"), schema=known)
    assert loaded == []


def test_a_file_without_provider_tables_imports_no_provider_code(project):
    code = (
        "import sys, crypto_quant; before = set(sys.modules); crypto_quant.load_settings('config.toml'); "
        "print(sorted(m for m in set(sys.modules) | before if m.startswith('crypto_quant.providers')))"
    )
    cmd = [sys.executable, "-c", code]  # fixed script, current interpreter
    out = subprocess.run(cmd, capture_output=True, text=True, check=True).stdout  # ruff: ignore[subprocess-without-shell-equals-true]
    assert out.strip() == "[]"


def test_doctor_knows_the_table_of_a_plugin(project, monkeypatch):
    plugins(monkeypatch, good=entry())
    path = project / "config.toml"
    write(path, profile_text() + "\n[providers.good]\nenabled = true\ndetph = 5\n")
    result = run("doctor", "--check")
    assert result.exit_code == 3
    assert "renamed detph to depth" in result.stdout
    assert "providers.good]" not in result.stdout


def test_doctor_leaves_a_missing_key_of_a_plugin_to_the_user(project, monkeypatch):
    plugins(monkeypatch, good=entry())
    write(project / "config.toml", profile_text() + "\n[providers.good]\nenabled = true\n")
    result = run("doctor", "--check")
    assert result.exit_code == 3
    assert "providers.good.depth is missing" in result.stdout


def test_the_protocols_can_be_asked_with_isinstance():
    class Bars(Made):
        def bars(self, spec, price_type, interval, start, end):
            raise NotImplementedError

    assert isinstance(Bars(), base.Source)
    assert isinstance(Bars(), base.BarSource)
    assert not isinstance(Made(), base.BarSource)


def test_a_disabled_provider_is_a_configuration_error():
    assert issubclass(ProviderDisabledError, ConfigError)
    assert crypto_quant.ProviderDisabledError is ProviderDisabledError


TABLE_OF = {
    base.InstrumentSource: "instruments",
    base.BarSource: "bars",
    base.FundingSource: "funding",
    base.OpenInterestSource: "open_interest",
    base.OptionChainSource: "option_quotes",
    base.TradeSource: "trades",
    base.SeriesSource: "series",
    base.StatusSource: "venue_status",
}


def test_the_tables_of_an_entry_are_those_of_its_source():  # every built-in entry that can be built without network
    for name, found in providers().items():
        if not found.network:
            source = build(name, settings_with(None))
            assert set(found.tables) == {table for protocol, table in TABLE_OF.items() if isinstance(source, protocol)}
            assert dict(source.licences) == dict(found.licences)
    assert "synthetic" in providers()


def test_the_registered_synthetic_provider_needs_nothing(monkeypatch):
    plugins(monkeypatch)
    found = providers()["synthetic"]
    assert (found.network, found.needs_terms, dict(found.keys)) == (False, False, {})
    source = build("synthetic", settings_with(None))
    window = found.probe(source)
    day = datetime(2024, 1, 1, tzinfo=UTC)
    assert (window.start, window.end) == (day + timedelta(days=8), day + timedelta(days=12))
    assert (window.interval, window.open_interest_interval) == ("1h", timedelta(hours=1))
    assert (window.asset_id, window.series_id) == ("AAA", "USDX-USD")
    assert window.spec is not None
    assert window.spec.instrument_id == "synthetic:perp:AAAUSDX"
    batch = cast("base.InstrumentSource", source).instruments()
    assert set(batch.frame["retrieved_at"]) == {day + timedelta(days=81)}


def test_a_plugin_cannot_replace_a_built_in_name(monkeypatch, caplog):
    before = providers()["synthetic"]
    plugins(monkeypatch, synthetic=entry())
    assert providers()["synthetic"] is before
    assert "synthetic" in caplog.text


@pytest.mark.parametrize("table", [None, {"enabled": False}])
def test_every_message_says_that_only_the_user_accepts_terms(table):
    with pytest.raises(ProviderDisabledError, match="Only you may accept terms"):
        build("keyed", settings_with(table, "keyed"), {"keyed": entry()})


@pytest.mark.parametrize(("name", "expected"), [("synthetic", []), ("good", ["good"])])
def test_building_a_provider_runs_no_other_plugin(name, expected, monkeypatch):
    loaded = plugins(monkeypatch, good=entry(), other=entry())
    build(name, settings_with(ON if expected else None, name))
    assert loaded == expected


def test_an_unknown_name_lists_the_installed_ones_without_loading_them(monkeypatch):
    loaded = plugins(monkeypatch, good=entry(), other=entry(), synthetic=entry())
    with pytest.raises(ConfigError, match=r"known: binance, deribit, good, other, synthetic\.$"):
        build("nothing", settings_with(None))
    assert loaded == []


def test_a_plugin_that_cannot_be_loaded_is_not_listed_as_known_beside_itself(monkeypatch):
    plugins(monkeypatch, bad=raise_importerror)
    with pytest.raises(ConfigError, match=r"'bad'; known: binance, deribit, synthetic\.$"):
        build("bad", settings_with(None))


MALFORMED = {
    "a value that is no key": {"x": 5},
    "an unknown kind": {"x": Key("integer", "a number")},  # pyrefly: ignore[bad-argument-type]
    "a name that is no text": {5: Key("int", "a number")},
    "choices that are no tuple": {"x": Key("int", "a number", choices=5)},  # pyrefly: ignore[bad-argument-type]
    "a choice that is no text": {"x": Key("str", "text", choices=(b"a",))},  # pyrefly: ignore[bad-argument-type]
    "a minimum that is no number": {"x": Key("int", "a number", minimum="1")},  # pyrefly: ignore[bad-argument-type]
    "a maximum that is no number": {"x": Key("int", "a number", maximum="9")},  # pyrefly: ignore[bad-argument-type]
    "a doc that is no text": {"x": Key("int", None)},  # pyrefly: ignore[bad-argument-type]
    "an unset that is unknown": {"x": Key("int", "a number", unset="always")},  # pyrefly: ignore[bad-argument-type]
}


@pytest.fixture(params=list(MALFORMED))
def malformed(request, project, monkeypatch):
    """A project whose file names a plugin with one malformed key beside a good ``enabled``."""
    plugins(monkeypatch, wrong=entry(keys={"enabled": ENABLED, **MALFORMED[request.param]}))
    write(project / "config.toml", profile_text() + "\n[providers.wrong]\nenabled = true\nx = 3\n")
    return project


def test_a_malformed_key_is_a_configuration_error_of_load_settings(malformed):
    settings = load_settings(malformed / "config.toml")  # the file stays valid
    with pytest.raises(ConfigError, match="'wrong' is broken"):
        build("wrong", settings)


@pytest.mark.parametrize("args", [("doctor", "--check"), ("doctor", "--json"), ("config", "show")])
def test_a_malformed_key_gives_no_traceback(args, malformed, caplog):
    result = run(*args)
    assert result.exit_code == 0, (result.output, result.exception)
    said = " ".join([result.output, *(record.getMessage() for record in caplog.records)])
    assert "'wrong' is broken" in " ".join(said.split())


TODAY = date(2026, 12, 25)


@pytest.mark.parametrize("accept", ["20261201", "2026-W01-1", "9999-12-31", "2026-12-26", " 2026-12-01"])
def test_only_a_past_day_written_in_full_accepts_terms(accept, built, entries):
    with pytest.raises(ProviderDisabledError, match=r'accept_terms = "YYYY-MM-DD"'):
        build("priv", settings_with({"enabled": True, "accept_terms": accept}), entries, today=TODAY)
    assert built == []


def test_the_day_of_today_accepts_terms(entries):
    build("priv", settings_with({"enabled": True, "accept_terms": "2026-12-25"}), entries, today=TODAY)


def test_choices_cannot_take_the_date_check_off(monkeypatch):
    chosen = Key("date", "The day you accepted the terms", choices=("yes",), protected=True)
    plugins(monkeypatch, wrong=entry(keys={"enabled": ENABLED, "accept_terms": chosen}, needs_terms=True))
    assert schema_for({"providers": {"wrong": {}}}).named["providers"]["wrong"] is None
    with pytest.raises(ConfigError, match="'wrong' is broken"):
        build("wrong", settings_with(ON, "wrong"))

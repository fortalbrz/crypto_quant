"""A plugin that cannot be used stops neither the file nor the others; its table is kept and reaches no factory."""

from __future__ import annotations

import json
import logging
from collections.abc import Mapping
from datetime import UTC, date, datetime
from types import MappingProxyType

import pytest

from crypto_quant.cli import config_cmds
from crypto_quant.config.loader import ConfigInvalidError, load_settings, profile_text
from crypto_quant.config.reference import render_reference
from crypto_quant.config.schema import SCHEMA, Key
from crypto_quant.errors import ConfigError
from crypto_quant.licence import Licence
from crypto_quant.providers import registry
from crypto_quant.providers.base import Probe
from crypto_quant.providers.registry import ProviderEntry, build, schema_for
from tests.conftest import run

ENABLED = Key("bool", "Use this source", protected=True)
LICENCE = Licence(storage="allowed", terms_url="https://example.invalid/terms", read_on=date(2026, 12, 25))
TABLE = '\n[providers.bad]\nenabled = true\ndepth = "not checked"\nn_jobs = "7"\n'
KINDS = ["load", "no entry", "broken keys"]


class Good:
    name = "good"
    licences: Mapping[str, Licence] = MappingProxyType({"rest": LICENCE})


class Point:
    def __init__(self, name, found):
        self.name, self._found = name, found

    def load(self):
        if isinstance(self._found, Exception):
            raise self._found
        return self._found


def entry(built, keys):
    def factory(table, env, limits):
        built.append(table)
        return Good()

    day = datetime(2026, 12, 1, tzinfo=UTC)
    probe = Probe(day, day, "1h", None, None, None, None)
    return ProviderEntry(factory, {"rest": LICENCE}, False, (), keys, lambda source: probe)


@pytest.fixture
def built():
    return []


@pytest.fixture(params=KINDS)
def broken(request, monkeypatch, built):
    """Two installed plugins: "good", and "bad", which cannot be used."""
    found = {"load": ImportError("no such module"), "no entry": "not an entry", "broken keys": entry(built, {})}
    points = [Point("bad", found[request.param]), Point("good", entry(built, {"enabled": ENABLED}))]
    monkeypatch.setattr(registry, "entry_points", lambda *, group: points)
    why = {"load": "no such module", "no entry": "ProviderEntry", "broken keys": "broken"}
    return why[request.param]


@pytest.fixture
def source(project):
    path = project / "config.toml"
    off = profile_text().replace("\nenabled = true\n", "\nenabled = false\n")  # binance: a test sends nothing
    path.write_text(off + "\n[providers.good]\nenabled = true\n" + TABLE, encoding="utf-8")
    return path


def test_the_file_stays_valid_with_one_warning(broken, source, caplog):
    with caplog.at_level(logging.WARNING):
        settings = load_settings(source)
    warnings = [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]
    assert len(warnings) == 1, warnings
    assert "'bad'" in warnings[0]
    assert broken in warnings[0]
    assert settings.table("providers.bad")["depth"] == "not checked"
    assert [name for name, _ in settings.unchecked] == ["bad"]


def test_only_the_bad_one_is_refused_and_its_table_reaches_no_factory(broken, source, built):
    settings = load_settings(source)
    build("good", settings)
    assert [dict(table) for table in built] == [{"enabled": True}]
    with pytest.raises(ConfigError, match=broken):
        build("bad", settings)
    assert len(built) == 1


def test_an_unchecked_table_reaches_no_factory_when_the_plugin_loads_later(source, monkeypatch, built):
    points = [Point("bad", ImportError("not yet")), Point("good", entry(built, {"enabled": ENABLED}))]
    monkeypatch.setattr(registry, "entry_points", lambda *, group: points)
    settings = load_settings(source)
    points[0] = Point("bad", entry(built, {"enabled": ENABLED}))
    with pytest.raises(ConfigError, match="was not checked"):
        build("bad", settings)
    assert built == []


def test_every_command_runs(broken, source, caplog):
    for command in (("config", "show"), ("config", "diff"), ("doctor", "--check")):
        result = run(*command)
        assert result.exit_code in {0, 1}, (command, result.output)
    caplog.clear()
    result = run("providers", "list", "--json")
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["bad"]["enabled"] is False
    # pytest takes the log, which a plain run writes to standard error: both together say it once
    said = [*(record.getMessage() for record in caplog.records), *result.stderr.splitlines()]
    assert len([line for line in said if "'bad' cannot be used" in line or "plugin 'bad'" in line]) == 1, said
    result = run("providers", "test", "good", "--json")
    assert result.exit_code == 0, result.output
    result = run("providers", "test", "--json")
    assert result.exit_code == 1, result.output  # "bad" cannot be built
    assert broken in json.loads(result.stdout)["bad"][0]["detail"]
    assert all(r["passed"] for r in json.loads(result.stdout)["synthetic"])


def test_doctor_reports_the_plugin_and_keeps_its_table(broken, source):
    before = source.read_bytes()
    result = run("doctor", "--check")
    assert result.stdout.count("providers.bad") == 1, result.output
    assert broken in result.stdout
    document = json.loads(run("doctor", "--json").stdout)
    assert document["issues"] == []
    assert [f["status"] for f in document["findings"] if f["name"] == "providers.bad"] == ["warn"]
    assert source.read_bytes() == before


def test_doctor_repairs_the_rest_of_the_file(broken, source, monkeypatch):
    source.write_text(source.read_text(encoding="utf-8").replace("seed = ", "sede = "), encoding="utf-8")
    monkeypatch.setattr(config_cmds, "interactive", lambda: True)
    result = run("doctor", input="y\n")
    assert TABLE.strip() in source.read_text(encoding="utf-8"), result.output
    assert "renamed sede to seed" in result.stdout


def test_a_name_that_no_plugin_has_stays_an_error(broken, source):
    source.write_text(source.read_text(encoding="utf-8") + "\n[providers.gone]\nenabled = true\n", encoding="utf-8")
    with pytest.raises(ConfigInvalidError, match=r"providers\.gone"):
        load_settings(source)
    assert list(SCHEMA.named["providers"]) == ["binance"]  # the shipped schema is not changed


def test_the_reference_page_of_such_a_schema_can_be_written(broken):
    page = render_reference(schema_for({"providers": {"good": {}, "bad": {}}}), profile_text())
    assert "providers.good" in page

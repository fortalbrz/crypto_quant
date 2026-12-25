"""``providers list`` and ``providers test``: nothing is built before it is allowed, and one bad plugin hides nothing."""

from __future__ import annotations

import json
import sys
from collections.abc import Mapping
from datetime import date
from types import MappingProxyType

import pytest

from crypto_quant.cli import config_cmds, provider_cmds
from crypto_quant.config.loader import profile_text
from crypto_quant.config.schema import Key
from crypto_quant.licence import Licence
from crypto_quant.providers import registry
from crypto_quant.providers.base import Probe
from crypto_quant.providers.registry import ProviderEntry
from crypto_quant.providers.synthetic import SyntheticProvider
from tests.conftest import run

SYNTHETIC_TABLES = [
    "instruments",
    "bars",
    "funding",
    "open_interest",
    "option_quotes",
    "trades",
    "series",
    "venue_status",
]
ENABLED = Key("bool", "Use this source", protected=True)
TERMS = Key("date", "The day you accepted the terms", protected=True)
LICENCE = Licence(storage="allowed", terms_url="https://example.invalid/terms", read_on=date(2026, 12, 25))


class Bare:
    """A source without a protocol: only its licences are checked."""

    name = "good"
    licences: Mapping[str, Licence] = MappingProxyType({"rest": LICENCE})


class Recorded:
    """An entry and the names of what was built."""

    def __init__(self):
        self.built: list[str] = []

    def entry(self, *, factory=None, needs_terms=False, network=True, keys=None, licences=None, tables=()):
        def build(table, env, limits):
            self.built.append("built")
            sys.stdout.write("a plugin that talks\n")
            return Bare()

        probe = Probe(SyntheticProvider.__new__, None, "1h", None, None, None, None)  # pyrefly: ignore[bad-argument-type]
        held = {"rest": LICENCE} if licences is None else licences
        default = {"enabled": ENABLED, "accept_terms": TERMS} if needs_terms else {"enabled": ENABLED}
        return ProviderEntry(
            factory or build, held, needs_terms, tables, default if keys is None else keys, lambda s: probe, network
        )


class Point:
    def __init__(self, name, found):
        self.name, self._found = name, found

    def load(self):
        if isinstance(self._found, Exception):
            raise self._found
        sys.stdout.write("a plugin that talks while it is loaded\n")
        return self._found


# The shipped file with the source that uses the network off: a test sends nothing.
OFF = profile_text().replace("\nenabled = true\n", "\nenabled = false\n")


@pytest.fixture
def project(project):
    (project / "config.toml").write_text(OFF, encoding="utf-8")
    return project


@pytest.fixture
def plugins(monkeypatch):
    def install(**found):
        points = [Point(name, value) for name, value in found.items()]
        monkeypatch.setattr(registry, "entry_points", lambda *, group: points)

    return install


@pytest.fixture
def made():
    return Recorded()


def allow(folder, name, extra=""):
    path = folder / "config.toml"
    path.write_text(OFF + f"\n[providers.{name}]\nenabled = true\n{extra}", encoding="utf-8")


@pytest.mark.parametrize("command", [("providers", "test"), ("test", "providers")])
def test_cli(command, project):
    result = run(*command, "synthetic", "--json")
    assert result.exit_code == 0, result.output
    results = json.loads(result.stdout)["synthetic"]
    assert all(r["passed"] for r in results)
    assert {"name", "passed", "detail"} == set(results[0])


def test_cli_text(project):
    result = run("providers", "test", "synthetic")
    assert result.exit_code == 0
    assert "  ok       bars.schema" in result.stdout.splitlines()
    assert "synthetic: all " in result.stdout
    assert "network" not in result.stdout


def test_cli_list_shows_state_and_terms(project, plugins, made):
    plugins(other=made.entry(needs_terms=True, tables=("bars",)))
    result = run("providers", "list", "--json")
    assert result.exit_code == 0, result.output
    document = json.loads(result.stdout)
    row = document["synthetic"]
    assert row == {"tables": SYNTHETIC_TABLES, "enabled": True, "terms": "not needed", "network": False}
    assert document["other"] == {"tables": ["bars"], "enabled": False, "terms": "not accepted", "network": True}
    assert made.built == []


@pytest.mark.parametrize(
    ("extra", "enabled", "terms"),
    [('accept_terms = "2026-12-01"\n', True, "accepted"), ('accept_terms = ""\n', True, "not accepted")],
)
def test_cli_list_reads_the_file(extra, enabled, terms, project, plugins, made):
    plugins(other=made.entry(needs_terms=True))
    allow(project, "other", extra)
    result = run("providers", "list", "--json")
    row = json.loads(result.stdout)["other"]
    assert (row["enabled"], row["terms"]) == (enabled, terms)
    assert made.built == []


def test_cli_list_as_a_table(project):
    result = run("providers", "list")
    assert result.exit_code == 0
    assert "synthetic" in result.stdout
    assert "not needed" in result.stdout


@pytest.mark.parametrize(
    ("broken", "why"),
    [
        (ImportError("no such module"), "no such module"),
        ("not an entry", "ProviderEntry"),
        ("keys", "broken"),
    ],
)
def test_a_broken_plugin_is_listed_and_explained(broken, why, project, plugins, made):
    bad = made.entry(keys={}) if broken == "keys" else broken
    plugins(bad=bad, good=made.entry())
    result = run("providers", "list", "--json")
    assert result.exit_code == 0, result.output
    document = json.loads(result.stdout)
    assert document["bad"]["enabled"] is False
    assert document["bad"]["terms"] == "not accepted"
    assert {"good", "synthetic"} <= set(document)
    assert why in result.stderr


@pytest.mark.parametrize("command", [("providers", "test"), ("test", "providers")])
def test_an_unknown_name(command, project):
    result = run(*command, "binanse")
    assert result.exit_code == 2
    assert "binanse" in result.stderr
    assert "synthetic" in result.stderr
    assert result.stdout == ""


def test_a_named_provider_that_is_not_allowed(project, plugins, made):
    plugins(other=made.entry(needs_terms=True))
    result = run("providers", "test", "other", "--json")
    assert result.exit_code == 3
    assert "[providers.other]" in result.stderr
    assert "Only you may accept terms" in result.stderr
    assert result.stdout == ""
    assert made.built == []


def test_without_a_name_the_others_are_left_out_with_the_reason(project, plugins, made):
    plugins(other=made.entry(needs_terms=True))
    result = run("providers", "test")
    assert result.exit_code == 0, result.output
    assert "synthetic: all " in result.stdout
    assert "left out: other is not allowed" in result.stdout
    assert made.built == []
    result = run("test", "providers", "--json")
    assert list(json.loads(result.stdout)) == ["synthetic"]
    assert "left out: other" in result.stderr


def test_a_provider_over_the_network_is_named_as_such(project, plugins, made):
    plugins(good=made.entry())
    allow(project, "good")
    result = run("providers", "test", "good")
    assert result.exit_code == 0, result.output
    assert "good is asked over the network" in result.stdout
    result = run("providers", "test", "good", "--json")
    assert list(json.loads(result.stdout)) == ["good"]  # what the plugin prints does not reach the document
    assert "good is asked over the network" in result.stderr


def refuses(table, env, limits):
    raise OSError("no key file")


@pytest.mark.parametrize(
    ("kind", "why"),
    [
        ({"factory": refuses}, "no key file"),
        ({"licences": {}}, "no licence"),
        ({"keys": {}, "network": True}, "broken"),
    ],
)
def test_one_that_cannot_be_built_fails_and_the_run_goes_on(kind, why, project, plugins, made):
    plugins(aaa=made.entry(**{"network": False, **kind}))
    if "keys" not in kind:  # a table of broken keys would make the whole file wrong
        allow(project, "aaa")
    result = run("providers", "test", "--json")
    assert result.exit_code == 1, result.output
    document = json.loads(result.stdout)
    assert [r["passed"] for r in document["aaa"]] == [False]
    assert why in document["aaa"][0]["detail"]
    assert all(r["passed"] for r in document["synthetic"])


@pytest.mark.parametrize("name", [(), ("bad",)])
def test_a_plugin_that_cannot_be_loaded_fails(name, project, plugins):
    plugins(bad=ImportError("no such module"))
    result = run("providers", "test", *name)
    assert result.exit_code == 1
    assert "no such module" in result.stdout
    assert "source.build" in result.stdout


def test_a_failed_check_gives_exit_code_1(project, plugins, made):
    class Old(Bare):
        licences: Mapping[str, Licence] = MappingProxyType(
            {"rest": Licence(storage="allowed", terms_url="https://example.invalid/t", read_on=date(2999, 1, 1))}
        )

    plugins(good=made.entry(factory=lambda table, env, limits: Old(), network=False))
    allow(project, "good")
    result = run("providers", "test", "good")
    assert result.exit_code == 1
    assert "  problem  source.licence_record: " in result.stdout
    assert "good: 1 of 1 checks failed" in result.stdout


def test_without_a_file_the_exit_code_is_3(empty_folder):
    for command in (("providers", "list"), ("providers", "test")):
        assert run(*command).exit_code == 3


@pytest.mark.parametrize("command", [("providers", "list"), ("providers", "test")])
def test_the_offer_to_write_a_file_sees_the_real_standard_output(command, empty_folder, monkeypatch):
    redirected = []
    monkeypatch.setattr(config_cmds, "interactive", lambda: redirected.append(sys.stdout is sys.stderr) or False)
    assert run(*command).exit_code == 3
    assert redirected == [False]  # a pipe on standard output is not a terminal


def test_a_table_that_the_entry_declares_and_no_check_asked_fails(project, plugins, made):
    plugins(good=made.entry(network=False, tables=("bars",)))  # it declares bars, and its source has no protocol
    allow(project, "good")
    result = run("providers", "test", "good", "--json")
    assert result.exit_code == 1
    failed = [r for r in json.loads(result.stdout)["good"] if not r["passed"]]
    assert [r["name"] for r in failed] == ["source.tables"]
    assert "bars" in failed[0]["detail"]


@pytest.mark.parametrize("flags", [(), ("--json",)])
def test_the_network_note_goes_out_before_the_first_request(flags, project, plugins, made, monkeypatch):
    events = []
    info, echo = provider_cmds._ui.info, provider_cmds.typer.echo

    def noted(write):
        def written(text, *args, **kwargs):
            events.append(text)
            write(text, *args, **kwargs)

        return written

    def asks(table, env, limits):
        events.append("the first request")
        return Bare()

    monkeypatch.setattr(provider_cmds._ui, "info", noted(info))
    monkeypatch.setattr(provider_cmds.typer, "echo", noted(echo))
    plugins(good=made.entry(factory=asks))
    allow(project, "good")
    result = run("providers", "test", "good", *flags)
    note = "good is asked over the network"
    assert events.index(note) < events.index("the first request")
    assert (note in result.stderr, note in result.stdout) == (bool(flags), not flags)


@pytest.mark.parametrize("flags", [(), ("--json",)], ids=["text", "json"])
def test_no_network_note_for_a_provider_without_a_licence(flags, project, plugins, made):
    plugins(good=made.entry(licences={}))
    allow(project, "good")
    result = run("providers", "test", "good", *flags)
    assert "no licence" in result.stdout
    assert "over the network" not in result.output


@pytest.mark.parametrize("flags", [(), ("--json",)], ids=["text", "json"])
def test_no_network_note_for_a_provider_whose_table_was_not_checked(flags, project, plugins, made):
    plugins(good=made.entry(keys={"other": Key("str", "text")}))
    allow(project, "good")
    result = run("providers", "test", "good", *flags)
    assert result.exit_code == 1, result.output
    assert "over the network" not in result.output


class Exits:
    name = "leaves"

    def __init__(self, raised):
        self.raised = raised

    def load(self):
        raise self.raised


@pytest.mark.parametrize(
    "command", [("providers", "list"), ("providers", "test"), ("config", "show"), ("doctor", "--check")]
)
def test_a_plugin_that_exits_when_it_is_loaded_ends_no_command(command, project, monkeypatch):
    monkeypatch.setattr(registry, "entry_points", lambda *, group: [Exits(SystemExit("bye now"))])
    allow(project, "leaves")
    result = run(*command)
    assert result.exit_code in {0, 1}, result.output
    assert "bye now" not in str(result.exception)
    if command[0] == "providers":
        assert "leaves" in result.output


def test_an_interrupt_while_a_plugin_is_loaded_still_passes(monkeypatch):
    monkeypatch.setattr(registry, "entry_points", lambda *, group: [Exits(KeyboardInterrupt())])
    with pytest.raises(KeyboardInterrupt):
        registry.providers()

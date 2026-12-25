"""``crypto-quant providers list | test`` and ``test providers``: what is there, and whether it keeps the contract."""

from __future__ import annotations

import sys
from collections.abc import Mapping
from contextlib import redirect_stdout
from dataclasses import asdict
from datetime import date
from pathlib import Path
from typing import IO, Annotated, Any

import pandas as pd
import typer

from crypto_quant import _ui
from crypto_quant._redact import clean
from crypto_quant.cli import config_cmds
from crypto_quant.cli._app import ConfigOption, JsonOption, app, guard, print_json
from crypto_quant.config.loader import Settings, load_settings
from crypto_quant.config.secrets import Env
from crypto_quant.errors import ConfigError
from crypto_quant.models import SystemClock
from crypto_quant.providers import registry
from crypto_quant.testing import Check, CheckResult
from crypto_quant.testing.data import _data_checks, _run_checks

providers_app = typer.Typer(help="Look at the data providers.", no_args_is_help=True)
test_app = typer.Typer(help="Tests for users.", no_args_is_help=True)
app.add_typer(providers_app, name="providers")
app.add_typer(test_app, name="test")

NameArgument = Annotated[
    str | None, typer.Argument(help="One provider; without it every allowed one.", show_default=False)
]


@providers_app.command("list")
def list_providers(config: ConfigOption = None, as_json: JsonOption = False) -> None:
    """List the data providers and what your file says about them. It builds none of them."""
    with guard():
        source = config_cmds._located(config, may_offer=not as_json)  # it may ask: standard output is still its own
        with redirect_stdout(sys.stderr):  # the code of a plugin may print
            settings, today = load_settings(source), SystemClock().now().astimezone().date()
            unchecked = dict(settings.unchecked)  # loading the settings has said why
            failed = dict(unchecked)
            entries = {**registry._BUILT_IN, **registry._plugins(failed=failed)}
            rows = {
                name: _row(name, entry, settings, today, failed)
                for name, entry in entries.items()
                if name not in unchecked
            }
    # Nothing is known of a plugin that gives no entry, and the unknown counts as closed.
    unknown = {"tables": [], "enabled": False, "terms": "not accepted", "network": True}
    rows |= {name: unknown for name in failed if name not in rows}
    for name, why in failed.items():
        if name not in unchecked:
            _ui.error(f"plugin {name!r}: {clean(why, settings.env)}")
    if as_json:
        print_json(rows)
        return
    shown = [
        (name, ", ".join(row["tables"]), _yes(row["enabled"]), row["terms"], _yes(row["network"]))
        for name, row in rows.items()
    ]
    _ui.show(_ui.table(pd.DataFrame(shown, columns=["name", "tables", "enabled", "terms", "network"])))


def run_provider_tests(name: NameArgument = None, config: ConfigOption = None, as_json: JsonOption = False) -> None:
    """Run the contract suite of one provider; without a name, of every one that your file allows."""
    with guard():
        results, left_out = _test(name, config, as_json)
    for reason in left_out:
        _note(f"left out: {reason}", as_json)
    if as_json:
        print_json({provider: [asdict(result) for result in found] for provider, found in results.items()})
    else:
        for provider, found in results.items():
            _report(provider, found)
    if not all(result.passed for found in results.values() for result in found):
        raise typer.Exit(1)


providers_app.command("test")(run_provider_tests)
test_app.command("providers")(run_provider_tests)


def _note(text: str, as_json: bool) -> None:
    """A line beside the results; with ``--json`` standard output holds the document only."""
    if as_json:
        typer.echo(text, err=True)
    else:
        _ui.info(text)


def _announce(provider: str, as_json: bool, stdout: IO[str]) -> None:
    """Say who is asked over the network, on the stream of the command: the code of the providers has another."""
    with redirect_stdout(sys.stderr if as_json else stdout):
        _note(f"{provider} is asked over the network", as_json)


def _yes(value: bool) -> str:
    return "yes" if value else "no"


def _row(
    name: str, entry: registry.ProviderEntry, settings: Settings, today: date, failed: dict[str, str]
) -> Mapping[str, Any]:
    """What ``list`` says of an entry; what is wrong with a broken one goes to ``failed``."""
    try:
        standing = registry._standing(name, entry, settings, today)
        return {
            "tables": list(entry.tables),
            "enabled": standing.enabled,
            "terms": standing.terms,
            "network": entry.network,
        }
    except Exception as error:  # whatever an entry of somebody else holds
        failed[name] = str(error)
        return {"tables": [], "enabled": False, "terms": "not accepted", "network": True}


def _test(name: str | None, config: Path | None, as_json: bool) -> tuple[dict[str, tuple[CheckResult, ...]], list[str]]:
    """The results by provider, and why the others were left out; says who is asked over the network, before it is."""
    stdout = sys.stdout  # the code of a provider is given another one
    now = SystemClock().now()
    today = now.astimezone().date()
    path = config_cmds._located(config, may_offer=not as_json)  # it may ask: standard output is still its own
    with redirect_stdout(sys.stderr):  # the code of a plugin may print
        settings = load_settings(path)
        known = sorted(registry._installed_names())
        if name is not None and name not in known:
            _ui.error(f"there is no provider {name!r}; known: {', '.join(known)}.")
            raise typer.Exit(2)
        failed: dict[str, str] = {}
        wanted = None if name is None else {name} - set(registry._BUILT_IN)
        entries = {**registry._BUILT_IN, **registry._plugins(wanted, failed)}
        results: dict[str, tuple[CheckResult, ...]] = {
            broken: _failed_build(why, settings.env) for broken, why in failed.items()
        }
        unchecked = dict(settings.unchecked)  # their reasons are cleaned: `load_settings` did it
        results |= {
            broken: (CheckResult("source.build", False, why),)
            for broken, why in unchecked.items()
            if name in {None, broken}
        }
        left_out: list[str] = []
        for provider, entry in entries.items():
            if name not in {None, provider} or provider in unchecked:
                continue
            try:
                refusal = registry._standing(provider, entry, settings, today).refusal
                if not refusal:
                    registry._table_for_factory(provider, entry, settings, today)  # no note for what `build` refuses
                    if entry.network:  # before the factory: it may already ask
                        _announce(provider, as_json, stdout)
                    source = registry.build(provider, settings, {provider: entry}, today=today)
                    checks = _data_checks(source, entry.probe(source), now, settings.env, provider)
                    results[provider] = (*_run_checks(checks, settings.env), *_unasked(entry, checks))
                    continue
            except Exception as error:  # whatever the code of a provider raises
                results[provider] = _failed_build(f"{type(error).__name__}: {error}", settings.env)
                continue
            if name is not None:
                raise ConfigError(refusal)  # the message of `build`
            left_out.append(refusal)
    return results, left_out


def _failed_build(said: str, env: Env) -> tuple[CheckResult, ...]:
    """The result of a provider that cannot be built; ``said`` is the text of somebody else, not yet cleaned."""
    return (CheckResult("source.build", False, clean(said, env)),)


def _unasked(entry: registry.ProviderEntry, checks: tuple[Check, ...]) -> tuple[CheckResult, ...]:
    """A failed result when the entry declares a table that no check asked, so that nothing passes unseen."""
    missing = sorted(set(entry.tables) - {check.name.split(".")[0] for check in checks})
    if not missing:
        return ()
    detail = f"the entry declares {', '.join(missing)} and no check asked for it: see its probe and its protocols"
    return (CheckResult("source.tables", False, detail),)


def _report(provider: str, results: tuple[CheckResult, ...]) -> None:
    failed = [result for result in results if not result.passed]
    for result in results:
        if result.passed:
            _ui.ok(f"  {'ok':<7}  {result.name}")
        else:
            _ui.problem(f"  {'problem':<7}  {result.name}: {result.detail}")
    if failed:
        _ui.problem(f"{provider}: {len(failed)} of {len(results)} checks failed")
    else:
        _ui.ok(f"{provider}: all {len(results)} checks passed")

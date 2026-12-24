"""``crypto-quant config``: show the file, compare it with the shipped profile, print that profile (private)."""

from __future__ import annotations

import json
import tomllib
from typing import Annotated, Any

import pandas as pd
import typer

from crypto_quant import _ui
from crypto_quant.cli._app import ConfigOption, app, guard
from crypto_quant.config.loader import load_settings, profile_text
from crypto_quant.config.reference import differences, plain

config_app = typer.Typer(help="Look at the configuration.", no_args_is_help=True)
app.add_typer(config_app, name="config")

JsonOption = Annotated[bool, typer.Option("--json", help="Print one JSON document.")]


@config_app.command()
def show(config: ConfigOption = None, as_json: JsonOption = False) -> None:
    """Show the values of your configuration file."""
    with guard():
        settings = load_settings(config)
    if as_json:
        _print_json({"source": str(settings.source), "values": plain(settings.values)})
        return
    rows = [(path, _literal(value)) for path, value, _ in differences(settings.values, {})]
    _ui.info(f"file: {settings.source}")
    _ui.show(_ui.table(pd.DataFrame(rows, columns=["key", "value"])))


@config_app.command()
def diff(config: ConfigOption = None, as_json: JsonOption = False) -> None:
    """Show where your configuration differs from the shipped profile."""
    with guard():
        settings = load_settings(config)
        found = differences(settings.values, tomllib.loads(profile_text()))
    if as_json:
        _print_json([{"key": path, "yours": yours, "shipped": shipped} for path, yours, shipped in found])
    elif not found:
        _ui.info("no differences from the shipped profile")
    else:
        rows = [(path, _literal(yours), _literal(shipped)) for path, yours, shipped in found]
        _ui.show(_ui.table(pd.DataFrame(rows, columns=["key", "yours", "shipped"])))


@config_app.command()
def profile() -> None:
    """Print the shipped profile, which holds the defaults."""
    with guard():
        typer.echo(profile_text(), nl=False)


def _print_json(document: Any) -> None:
    typer.echo(json.dumps(document, indent=2))  # plain ASCII, so that every pipe can hold it


def _literal(value: Any) -> str:
    """Write a value as the file would; None is a key that this side does not have."""
    return "(absent)" if value is None else json.dumps(value, ensure_ascii=False)

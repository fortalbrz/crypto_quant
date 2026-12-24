"""The typer app and what its commands share (private).

Each module of commands registers itself on :data:`app`; the import at the end of this file loads them.
"""

from __future__ import annotations

import sys
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated

import typer

from crypto_quant import __version__, _ui
from crypto_quant.errors import ConfigError, CryptoQuantError

app = typer.Typer(
    name="crypto-quant",
    help="Crypto quant toolkit.",
    no_args_is_help=True,
    add_completion=False,
    pretty_exceptions_show_locals=False,  # locals can hold the environment, and so the keys
)

ConfigOption = Annotated[
    Path | None,
    typer.Option(
        "--config",
        help="Configuration file; without it CRYPTO_QUANT_CONFIG, then ./config.toml.",
        show_default=False,
    ),
]


@contextmanager
def guard() -> Generator[None]:
    """Turn an error of the package into a message on stderr and an exit code.

    Yields:
        Nothing. Other exceptions pass.

    Raises:
        typer.Exit: With code 3 for a ``ConfigError``, with code 1 for any other ``CryptoQuantError``.
    """
    try:
        yield
    except CryptoQuantError as error:
        _ui.error(str(error))
        raise typer.Exit(3 if isinstance(error, ConfigError) else 1) from None


def interactive() -> bool:
    """Say whether a person can answer: standard input and output are both a terminal."""
    return all(stream is not None and stream.isatty() for stream in (sys.stdin, sys.stdout))


def _print_version(wanted: bool) -> None:
    if wanted:
        typer.echo(f"crypto-quant {__version__}")
        raise typer.Exit


@app.callback()
def _root(
    version: Annotated[
        bool,
        typer.Option("--version", callback=_print_version, is_eager=True, help="Print the version and exit."),
    ] = False,
) -> None:
    pass


from crypto_quant.cli import config_cmds  # ruff: ignore[module-import-not-at-top-of-file, unused-import]

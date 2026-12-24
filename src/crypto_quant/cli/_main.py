"""The entry point of the command line (private)."""

from __future__ import annotations

import io
import sys


def main() -> None:
    """Run the command line; the entry point of the package."""
    from crypto_quant.cli._app import app

    # A character that the pipe cannot hold (cp1252 on Windows) is escaped instead of ending the command.
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(errors="backslashreplace")
    app()

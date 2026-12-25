"""What the connectors do alike with the answers of a venue (private)."""

from __future__ import annotations

from dataclasses import replace

from crypto_quant._redact import clean
from crypto_quant.models import Download
from crypto_quant.providers._http import Fetched

_NAMED = 10  # entries of a list that are written out


def download(fetched: Fetched, rows: int) -> tuple[Download, ...]:
    """The record of an answer that had a body, with the rows that were taken from it."""
    return () if fetched.download is None else (replace(fetched.download, rows=rows),)


def is_text(value: object) -> bool:
    """Whether a value can be a column of a key: a text that is not empty and can be printed and stored."""
    return isinstance(value, str) and bool(value) and value.isprintable()


def listed(names: list[str]) -> str:
    """Names of a venue as they may be shown; of a long list the first ones and the count of the others."""
    shown = clean(", ".join(map(repr, names[:_NAMED])))
    more = len(names) - _NAMED
    return f"{shown} and {more} more" if more > 0 else shown

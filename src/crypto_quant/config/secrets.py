"""The ``.env`` file and the variables of the environment, handed out so that no value is shown by accident.

``os.environ`` is never changed: the values go to whoever asks this object for them.
"""

from __future__ import annotations

import json
import logging
import os
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Literal
from urllib.parse import quote, quote_plus

from dotenv import dotenv_values

from crypto_quant.errors import ConfigError

__all__ = [
    "Env",
    "Secret",
    "read_env",
]

LIVE_ACCOUNT = "CRYPTO_QUANT_LIVE_ACCOUNT"  # one of the opt-ins for live: only the real environment may set it
_LOGGER = logging.getLogger(__name__)
_CUTS = re.compile(r"[?#@/\r\n]+")
_SHORTEST = 6  # a shorter value would take ordinary words out of a text, and is no key


class Secret:
    """A value that shows only when :meth:`reveal` is called."""

    __slots__ = ("_value",)

    def __init__(self, value: str) -> None:
        self._value = value

    def __repr__(self) -> str:
        """Hide the value; ``str`` and f-strings use this too."""
        return "Secret(***)"

    def reveal(self) -> str:
        """Return the value itself."""
        return self._value


class Env:
    """The variables of the real environment and of one ``.env`` file; the real environment wins."""

    __slots__ = ("_asked", "_environ", "_file")

    def __init__(self, environ: Mapping[str, str], file: Mapping[str, str]) -> None:
        self._environ = dict(environ)
        self._file = dict(file)
        self._asked: set[str] = set()  # what `get` handed out

    def __repr__(self) -> str:
        """Show names, never a value; a name with an empty value is left out too, as it may be a pasted key."""
        return f"Env(file names={tuple(name for name in self.names() if self._file[name])})"

    def get(self, name: str) -> Secret | None:
        """Return the value of a variable; None when it is not set or empty."""
        found = self._find(name)
        if found:
            self._asked.add(found[0])
        return Secret(found[0]) if found else None

    def redact(self, text: str) -> str:
        """Replace in a text every value of the ``.env`` file and every value that ``get`` has handed out.

        A value is also found percent-encoded and as ``repr`` or JSON write it, once or twice. So is each part of it
        between "?", "#", "@", "/" and line breaks, where a URL can be cut. What is shorter than 6 characters stays.
        """
        forms: set[str] = set()
        for value in {*self._file.values(), *self._asked}:
            value_as_written = value.lstrip("=")  # a padded key
            for part in (value_as_written, *_CUTS.split(value_as_written)):
                if len(part) >= _SHORTEST:
                    forms |= _forms(part)
        for form in sorted(forms, key=len, reverse=True):  # a value may hold another
            text = text.replace(form, "***")
        return text

    def origin(self, name: str) -> Literal["environment", "file"] | None:
        """Say where the value of a variable comes from; None when it is not set or empty."""
        found = self._find(name)
        return found[1] if found else None

    def names(self) -> tuple[str, ...]:
        """Return the file's ``NAME=`` names, but none whose value starts with ``=``: that is a padded key."""
        return tuple(name for name, value in self._file.items() if not value.startswith("="))

    def _find(self, name: str) -> tuple[str, Literal["environment", "file"]] | None:
        real = self._environ.get(name)
        if real is None and os.name == "nt":  # Windows ignores the case, and the copy of os.environ is in capitals
            real = self._environ.get(name.upper())
        if real:
            return real, "environment"
        value = self._file.get(name)
        return (value, "file") if value else None


def _escaped(text: str) -> set[str]:
    """A text as it stands inside ``repr`` and JSON."""
    return {
        repr(text)[1:-1],
        repr(text + "'\"")[1:-4],  # with both quotes in the whole text, repr escapes "'"
        json.dumps(text)[1:-1],
        json.dumps(text, ensure_ascii=False)[1:-1],
    }


def _forms(value: str) -> set[str]:
    once = _escaped(value)
    forms = {value, *once, *(form for inner in once for form in _escaped(inner))}
    for quoted in (
        quote(value, errors="replace"),
        quote(value, safe="", errors="replace"),
        quote_plus(value, errors="replace"),
    ):
        forms |= {quoted, re.sub(r"%[0-9A-F]{2}", lambda code: code[0].lower(), quoted)}
    return forms


def read_env(folder: Path, environ: Mapping[str, str]) -> Env:
    """Read ``folder/.env``, if there is one, beside the variables of the environment.

    Args:
        folder: The folder of the configuration file; no other folder is searched.
        environ: The real environment.

    Returns:
        Both, with variable expansion off, so that a ``$`` in a secret is kept.

    Raises:
        ConfigError: The file cannot be read or is not UTF-8, or the system refuses the name of the folder.
    """
    path = folder / ".env"
    failure = None
    found: Mapping[str, str | None] = {}
    try:
        found = dotenv_values(path, interpolate=False, encoding="utf-8-sig")
    except UnicodeDecodeError:  # raised below: this error holds the bytes of the file
        failure = f"{path} is not a UTF-8 text. Save it as UTF-8 (`>` in Windows PowerShell writes UTF-16)."
    except OSError as error:
        failure = f"cannot read {path}: {error.strerror}"
    except ValueError:  # a null character, or on Windows a name that is too long
        failure = f"cannot read {str(path)!r}: the system refuses this name."
    if failure:
        raise ConfigError(failure)
    # A name without "=" is dropped: it may be a key that was pasted alone, and names are shown.
    values = {name: value for name, value in found.items() if value is not None}
    ignored = [name for name in values if name.upper() == LIVE_ACCOUNT]
    for name in ignored:
        del values[name]
        _LOGGER.warning("%s in %s is ignored: only the real environment may set it", LIVE_ACCOUNT, path)
    return Env(environ, values)

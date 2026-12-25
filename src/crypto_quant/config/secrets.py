"""The ``.env`` file and the variables of the environment, handed out so that no value is shown by accident.

``os.environ`` is never changed: the values go to whoever asks this object for them.
"""

from __future__ import annotations

import logging
import os
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Literal

from dotenv import dotenv_values

from crypto_quant._redact import Needles, clean, needles
from crypto_quant.errors import ConfigError

__all__ = [
    "Env",
    "Secret",
    "read_env",
]

LIVE_ACCOUNT = "CRYPTO_QUANT_LIVE_ACCOUNT"  # one of the opt-ins for live: only the real environment may set it
_LOGGER = logging.getLogger(__name__)
_URL_VALUE = re.compile(r"[a-z][a-z0-9+.-]*://(.*)", re.IGNORECASE | re.DOTALL)
_HOST = re.compile(r"(localhost|[\w-]+(?:\.[\w-]+)+)(:\d*)?")
_ARMOUR = re.compile(r"-----(BEGIN|END) [^-]*-----")  # the first and the last line of a PEM key, which are no secret
_BETWEEN = re.compile(
    r"""(?:[\s,;"]|\\[rn])+"""
)  # the items of a list and the lines of a key, also written in one line
# A word of a secret at the end of a part of a name between underscores, as in API_KEY, APIKEY, API_KEYS and API_KEY2.
_SECRET_NAME = re.compile(
    r"(KEY|SECRET|TOKEN|PASSWORD|PASSWD|PASSPHRASE|CREDENTIAL|MNEMONIC|PRIVATE|AUTH)S?\d*(_|$)", re.IGNORECASE
)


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

    __slots__ = ("_asked", "_environ", "_file", "_known")

    def __init__(self, environ: Mapping[str, str], file: Mapping[str, str]) -> None:
        self._environ = dict(environ)
        self._file = dict(file)
        self._asked: set[str] = set()  # what `get` handed out
        self._known: tuple[int, Needles] | None = None  # how many were asked for, and what to search then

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
        """Replace in a text by "***" every value that it must not show.

        These are the values of the ``.env`` file, those that ``get`` has handed out and those of the variables of the
        environment with the name of a secret; of a URL also its parts, and of several lines each line.

        A value is found as a whole, however often it is percent-encoded or escaped as ``repr``, JSON or HTML do. One
        shorter than 6 characters stays. Of a long text only the first 4,000 characters are given back.
        """
        return clean(text, self, urls=False)

    def _needles(self) -> Needles:
        """What to search for the values, made again only when `get` has handed out one more."""
        asked = len(self._asked)
        if self._known is None or self._known[0] != asked:
            self._known = asked, needles(self._values())
        return self._known[1]

    def _values(self) -> set[str]:
        """What a text of somebody else must not show."""
        named = (value for name, value in self._environ.items() if _SECRET_NAME.search(name))
        return set().union(*map(_parts, (*self._file.values(), *self._asked, *named)))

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


def _parts(value: str) -> set[str]:
    """A value and what of it can show alone: the items of a list, the lines of a key, and the parts of each URL."""
    items = set(_BETWEEN.split(_ARMOUR.sub(" ", value)))
    if value.count("://") == 1:
        items.add(value)  # one URL, of which a password can hold what stands between the items of a list
    urls = [url[1] for url in map(_URL_VALUE.match, items) if url]
    # A line "KEY==" gives the value "=...": the name was a padded key.
    return {value, value.strip(), value.lstrip("=")}.union(items, *map(_url_parts, urls))


def _url_parts(url: str) -> set[str]:
    """What of a URL, given without its scheme, may be a key; never the host: an error has to say where it happened."""
    parts: set[str] = set()
    hosts: set[str] = set()
    # A user or a password that is not encoded can hold "/", "?" and "#", and a path or a query can hold "@". So each
    # "@" that may end the password is tried: the last one before the path, before the query, and of all.
    for text in (re.split(r"[/?#]", url)[0], re.split(r"[?#]", url)[0], url):
        at = text.rfind("@")
        user, _, password = url[: max(at, 0)].partition(":")
        address, *asked = re.split(r"[?#&]", url[at + 1 :])
        host, *segments = address.split("/")
        parts |= {user, password, *segments, *(pair.partition("=")[2] or pair for pair in asked)}
        parts.add(url[at + 1 :].partition("#")[2])
        if name := _HOST.fullmatch(host):
            hosts |= {_plain(name[1]), _plain(host)}
    return {part for part in parts if _plain(part) not in hosts}


def _plain(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9]", "", text)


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

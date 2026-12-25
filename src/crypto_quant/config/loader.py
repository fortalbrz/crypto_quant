"""Find the TOML file, read it, check it and freeze what it holds.

Nothing here runs on import: only :func:`load_settings` looks at the environment and the current folder.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path
from types import MappingProxyType
from typing import Any

from crypto_quant._redact import clean
from crypto_quant.config.schema import SCHEMA, Issue, Schema, validate
from crypto_quant.config.secrets import Env, read_env
from crypto_quant.errors import ConfigError, ConfigMissingError

__all__ = [
    "ConfigInvalidError",
    "Settings",
    "load_settings",
    "locate",
    "parse_text",
    "profile_text",
    "read_document",
    "target",
]

logger = logging.getLogger(__name__)
CONFIG_ENV = "CRYPTO_QUANT_CONFIG"
_AT_LINE = re.compile(r"\(at line (\d+), column \d+\)$")
_BACKSLASH_IN_DOUBLE_QUOTES = re.compile(r'"[^"]*\\')


class ConfigInvalidError(ConfigError):
    """The file was read and is wrong; ``issues`` holds everything that is wrong with it."""

    def __init__(self, source: Path, issues: tuple[Issue, ...]) -> None:
        super().__init__(source, issues)  # both in args, so that the error can be pickled
        self.source = source
        self.issues = issues

    def __str__(self) -> str:
        """Name the file, list every issue with its line and point to ``doctor``."""
        lines = [f"  line {i.line}: {i.message}" if i.line else f"  {i.message}" for i in self.issues]
        advice = "Run `crypto-quant doctor` to repair the file."
        return "\n".join([f"{self.source} is not a valid configuration:", *lines, advice])


@dataclass(frozen=True)
class Settings:
    """A checked configuration. Nothing in it can be changed."""

    source: Path
    values: Mapping[str, Any] = field(repr=False)  # not shown: a secret could have been pasted into the file
    env: Env
    digest: str  # sha256 of the values as canonical JSON; comments and variables are not part of it
    # (name, why) of each provider plugin that cannot be used: its table was not checked. Not shown: foreign text.
    unchecked: tuple[tuple[str, str], ...] = field(default=(), repr=False)

    def table(self, name: str) -> Mapping[str, Any]:
        """Return a table, such as ``paths`` or ``providers.deribit``.

        Raises:
            ConfigError: The file has no such table.
        """
        node: Any = self.values
        for part in name.split("."):
            node = node.get(part) if isinstance(node, Mapping) else None
        if not isinstance(node, Mapping):
            raise ConfigError(f"{self.source} has no table [{name}]. `crypto-quant doctor` offers to add it.")
        return node

    def path(self, name: str) -> Path:
        """Return a path of the file, such as ``paths.store``, as an absolute path.

        A relative path starts at the folder of the file, never at the working folder; ``~`` is the home folder.

        Raises:
            ConfigError: The file has no such key, or its value is not a text or is empty.
        """
        value = self._value(name)
        if not isinstance(value, str) or not value:
            raise ConfigError(f"{self.source} has no path {name}.")
        return self._absolute(value, name)

    def paths(self, name: str) -> tuple[Path, ...]:
        """Return a list of paths of the file, such as ``paths.extra_stores``, each as ``path`` returns one.

        Raises:
            ConfigError: The file has no such key, or its value is not a list of texts that are not empty.
        """
        value = self._value(name)
        if not isinstance(value, tuple) or not all(isinstance(item, str) and item for item in value):
            raise ConfigError(f"{self.source} has no list of paths {name}.")
        return tuple(self._absolute(item, name) for item in value)

    def _value(self, name: str) -> Any:
        table, _, key = name.rpartition(".")
        return self.table(table).get(key)

    def _absolute(self, value: str, name: str) -> Path:
        return self.source.parent / _expand(value, f"{name} of {self.source}")


def target(path: str | Path | None, environ: Mapping[str, str], cwd: Path) -> Path:
    """Name the configuration file that is meant, whether or not it exists.

    Args:
        path: The file that the caller names, or None.
        environ: The real environment; an empty variable counts as not set.
        cwd: The folder where relative names start.

    Returns:
        The argument, else ``CRYPTO_QUANT_CONFIG``, else ``./config.toml``. A ``~`` without a known home folder
        is a ``ConfigError``.
    """
    named = path if path is not None else environ.get(CONFIG_ENV) or None
    what = CONFIG_ENV if path is None else "the name of the configuration file"
    return cwd / _expand("config.toml" if named is None else named, what)


def locate(path: str | Path | None, environ: Mapping[str, str], cwd: Path) -> Path:
    """Find the configuration file: the argument, then ``CRYPTO_QUANT_CONFIG``, then ``./config.toml``.

    The first of the three that is given is the answer: a wrong name never falls back to another file.

    Args:
        path: The file that the caller names, or None.
        environ: The real environment; an empty variable counts as not set.
        cwd: The folder where relative names start.

    Returns:
        The path of a file that exists.

    Raises:
        ConfigMissingError: There is no file there.
        ConfigError: The system refuses to look at the file, or the home folder of a ``~`` is unknown.
    """
    source = target(path, environ, cwd)
    failure = None
    found = False
    try:
        found = source.is_file()
    except OSError as error:  # such as a folder that may not be searched; Python 3.14 answers False instead
        failure = f"cannot read {source}: {error.strerror}"
    if failure:
        raise ConfigError(failure)
    if found:
        return source
    if path is None and environ.get(CONFIG_ENV):
        where = f"{CONFIG_ENV} names {source}, which is not a file"
    else:
        where = f"no configuration file {source}"
    raise ConfigMissingError(f"{where}. Run `crypto-quant init` to write one.")


def read_document(source: Path) -> tuple[str, dict[str, Any]]:
    """Read a TOML file without checking it against the schema.

    Args:
        source: The file.

    Returns:
        Its text, with its own line ends and without a byte order mark, and its data.
        A file that does not exist is a ``ConfigMissingError``, one that cannot be read a ``ConfigError``.

    Raises:
        ConfigInvalidError: It is not a UTF-8 TOML text; one issue of code ``syntax``.
    """
    # Every error is raised outside its except block: the original holds the text of the file, maybe a secret.
    failure: ConfigError | None = None
    raw = b""
    try:
        raw = source.read_bytes()
    except FileNotFoundError:
        failure = ConfigMissingError(f"no configuration file {source}. Run `crypto-quant init` to write one.")
    except OSError as error:
        failure = ConfigError(f"cannot read {source}: {error.strerror}")
    except ValueError:  # a name with a null character
        failure = ConfigError(f"cannot read {str(source)!r}: the system refuses this name.")
    if failure:
        raise failure
    text = None
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        pass
    if text is None:
        issue = Issue("syntax", "", None, "The file is not a UTF-8 text. Save it as UTF-8.")
        raise ConfigInvalidError(source, (issue,))
    data = parse_text(text)
    if isinstance(data, Issue):
        raise ConfigInvalidError(source, (data,))
    return text, data


def load_settings(path: str | Path | None = None, *, schema: Schema = SCHEMA) -> Settings:
    """Load the configuration and the ``.env`` file beside it.

    Args:
        path: The TOML file; None searches ``CRYPTO_QUANT_CONFIG`` and then ``./config.toml``.
        schema: What the file may contain; the tables of the provider plugins that the file names are added.

    Returns:
        The checked settings.

    Raises:
        ConfigInvalidError: The file is not valid; it lists every issue.
    """
    source = locate(path, os.environ, Path.cwd())
    text, data = read_document(source)
    checked, unusable = _with_plugins(data, schema)
    if issues := validate(data, text, checked):
        raise ConfigInvalidError(source, issues)
    canonical = None
    try:
        canonical = json.dumps(data, sort_keys=True, separators=(",", ":"))
    except ValueError:  # a number written in hexadecimal can be too long to write in decimal
        pass
    if canonical is None:
        issue = Issue("bad_value", "", None, "A number of the file has too many digits.")
        raise ConfigInvalidError(source, (issue,))
    digest = hashlib.sha256(canonical.encode()).hexdigest()
    env = read_env(source.parent, os.environ)
    unchecked = tuple((name, clean(why, env)) for name, why in unusable.items())
    for name, why in unchecked:
        logger.warning("plugin %r cannot be used, so its table is not checked: %s", name, why)
    return Settings(source, _freeze(data), env, digest, unchecked)


def _with_plugins(data: Mapping[str, Any], schema: Schema) -> tuple[Schema, Mapping[str, str]]:
    """Add the tables of provider plugins, and import their code only for a table that the schema does not know.

    The second value says why each of these plugins that cannot be used cannot be.
    """
    tables = data.get("providers")
    if not isinstance(tables, Mapping):
        return schema, {}
    known = schema.named.get("providers", {})
    if "*" in known or all(name in known or not isinstance(table, Mapping) for name, table in tables.items()):
        return schema, {}
    from crypto_quant.providers.registry import _schema_and_unusable  # it imports this module

    return _schema_and_unusable(data, schema)


def profile_text(name: str = "paper-free") -> str:
    """Return the text of a profile that ships with the package.

    Args:
        name: The name of the file without ``.toml``.

    Returns:
        The profile, with ``\\n`` line ends.

    Raises:
        ConfigError: The package ships no such profile.
    """
    folder = resources.files("crypto_quant.profiles")
    shipped = sorted(item.name.removesuffix(".toml") for item in folder.iterdir() if item.name.endswith(".toml"))
    if name not in shipped:
        raise ConfigError(f"there is no profile {name!r}; the package ships: {', '.join(shipped)}.")
    return (folder / f"{name}.toml").read_text(encoding="utf-8")


def _expand(value: str | Path, what: str) -> Path:
    """Replace a leading ``~`` with the home folder; an error names ``what``, never the value."""
    expanded = None
    try:
        expanded = Path(value).expanduser()
    except RuntimeError:  # no home folder is known for the user
        pass
    if expanded is None:
        raise ConfigError(f"cannot find the home folder for {what}. Write the full path instead of ~.")
    return expanded


def parse_text(text: str) -> dict[str, Any] | Issue:
    """Parse a TOML text, or say what is wrong without quoting it.

    Args:
        text: The text of a file.

    Returns:
        Its data, or one issue of code ``syntax``.
    """
    try:
        return tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        return _syntax_issue(text, str(error))
    except ValueError:  # such as a number of more than 4300 digits
        message = "The file holds a value that cannot be read, such as a number with too many digits."
    except RecursionError:
        message = "The file cannot be read: its names or lists are nested too deep."
    return Issue("syntax", "", None, message)


def _syntax_issue(text: str, reason: str) -> Issue:
    """Describe a syntax error. The reason of ``tomllib`` can quote names and characters of the file."""
    lines = text.removesuffix("\n").split("\n")  # as tomllib counts: other separators do not end a line
    found = _AT_LINE.search(reason)
    number = int(found[1]) if found else len(lines)  # no line is given at the end of the file
    if reason.startswith(("Cannot", "Duplicate")):
        message = "Not valid TOML: a key or a table is defined more than once."
    else:
        message = "Not valid TOML: check the quotes, the brackets and the value."
    if _BACKSLASH_IN_DOUBLE_QUOTES.search(lines[number - 1]):
        message += (
            " In double quotes a backslash starts a special character: write a Windows path in single quotes, "
            "such as 'D:\\data', or with forward slashes."
        )
    return Issue("syntax", "", number, message)


def _freeze(value: Any) -> Any:
    """Make tables and lists read-only at every level."""
    if isinstance(value, dict):
        return MappingProxyType({name: _freeze(item) for name, item in value.items()})
    if isinstance(value, list):
        return tuple(_freeze(item) for item in value)
    return value

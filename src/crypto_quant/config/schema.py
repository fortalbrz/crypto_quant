"""What a configuration file may contain, as data, and the check of a file against it.

No default lives here: every value comes from a TOML file, so a missing key and an unknown key are both errors.
Functions take the schema as an argument, so a later release adds tables without touching them.
"""

from __future__ import annotations

import difflib
import json
import math
import operator
import re
import tomllib
import unicodedata
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from types import MappingProxyType
from typing import Any, Literal

__all__ = [
    "CLOSE_MATCH",
    "SCHEMA",
    "Issue",
    "Key",
    "Schema",
    "join_path",
    "split_path",
    "statements",
    "validate",
]

UNSET = "unset"
CONFIG_VERSION = 1
AVAILABLE_MODES = ("paper",)  # the modes this release can run; "demo" and "live" need the execution layer
CLOSE_MATCH = 0.7  # how alike two names must be to suggest one for the other
_BARE_NAME = re.compile(r"[A-Za-z0-9_-]+")  # a TOML name that needs no quotes
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_TYPES: Mapping[str, type | tuple[type, ...]] = MappingProxyType(
    {"str": str, "int": int, "float": (int, float), "bool": bool, "date": str}
)
_WORDS: Mapping[str, str] = MappingProxyType(
    {
        "str": "a text in quotes",
        "int": "a whole number",
        "float": "a finite number",
        "bool": "true or false",
        "date": 'a date in quotes, "YYYY-MM-DD" and not later than today, or ""',
        "list[str]": 'a list of texts, such as ["a", "b"]',
    }
)


@dataclass(frozen=True)
class Key:
    """What one key of the file may hold."""

    kind: Literal["str", "int", "float", "bool", "date", "list[str]"]
    doc: str  # one line, shown by init and the reference page
    choices: tuple[str | int, ...] = ()  # for "list[str]": the allowed elements
    minimum: float | None = None
    maximum: float | None = None
    unset: Literal["never", "paper"] = "never"  # "paper": the text "unset" is valid while mode = "paper"
    protected: bool = False  # doctor explains it and never changes it


@dataclass(frozen=True)
class Issue:
    """One thing that is wrong with a file. It never quotes a value, which could be a secret pasted by mistake."""

    code: Literal[
        "syntax",
        "missing_key",
        "missing_table",
        "unknown_key",
        "unknown_table",
        "wrong_type",
        "bad_value",
        "unset",
        "old_version",
        "new_version",
    ]
    path: str  # "paths.store"
    line: int | None  # 1-based
    message: str
    suggestion: str | None = None


@dataclass(frozen=True)
class Schema:
    """The keys and tables of one release."""

    version: int
    root: Mapping[str, Key]
    tables: Mapping[str, Mapping[str, Key]]  # must be present, and complete
    # "providers" -> name -> keys; "*" = any name; may be absent. None for keys: the table is not checked.
    named: Mapping[str, Mapping[str, Mapping[str, Key] | None]]
    rules: tuple[Callable[[Mapping[str, Any]], Iterable[Issue]], ...] = ()  # across tables, run when all else is valid


def _available_mode(data: Mapping[str, Any]) -> Iterator[Issue]:
    """Refuse a mode that this release cannot run."""
    if data["mode"] not in AVAILABLE_MODES:
        message = 'mode: "demo" and "live" are not available in this version. Write mode = "paper".'
        yield Issue("bad_value", "mode", None, message)


_RELATIONS: Mapping[str, Callable[[float, float], bool]] = MappingProxyType(
    {"be above": operator.gt, "not be above": operator.le, "not be below": operator.ge}
)


def _http_rule(name: str, relation: str, other: str) -> Callable[[Mapping[str, Any]], Iterator[Issue]]:
    """A rule for two numbers of ``[http]``; ``name`` is the one that is reported."""

    def rule(data: Mapping[str, Any]) -> Iterator[Issue]:
        if not _RELATIONS[relation](data["http"][name], data["http"][other]):
            message = f"http.{name} must {relation} http.{other}. Change one of the two."
            yield Issue("bad_value", f"http.{name}", None, message)

    return rule


def _list_rule(name: str) -> Callable[[Mapping[str, Any]], Iterator[Issue]]:
    """A rule for a list of ``[recorder]``: it holds something, and nothing twice."""

    def rule(data: Mapping[str, Any]) -> Iterator[Issue]:
        value = data["recorder"][name]
        if not value or len(set(value)) < len(value):
            wrong = "names something twice" if value else "is empty"
            message = f"recorder.{name} {wrong}. Write each name once, and at least one."
            yield Issue("bad_value", f"recorder.{name}", None, message)

    return rule


def _mode_doc(modes: tuple[str, ...]) -> str:
    """Describe the key ``mode``, with the modes that this release runs."""
    *first, last = modes
    listed = f"{', '.join(first)} and {last}" if first else last
    return f"What orders are: paper, demo or live; this version runs only {listed}"


def _frozen[T](**entries: T) -> Mapping[str, T]:
    return MappingProxyType(entries)


SCHEMA = Schema(
    version=CONFIG_VERSION,
    root=_frozen(
        config_version=Key("int", "Version of the layout of this file"),
        mode=Key("str", _mode_doc(AVAILABLE_MODES), choices=("paper", "demo", "live"), protected=True),
    ),
    tables=_frozen(
        paths=_frozen(
            store=Key("str", "Folder of the stored data; a relative path starts at the folder of this file"),
            extra_stores=Key("list[str]", "Read-only copies of the store, for example from another machine"),
        ),
        compute=_frozen(
            device=Key("str", "Where arrays are computed: cpu or cuda (NVIDIA GPU)", choices=("cpu", "cuda")),
            n_jobs=Key("int", "Number of parallel workers; the results do not depend on it", minimum=1),
            seed=Key("int", "Seed of the random numbers", minimum=0),
        ),
        http=_frozen(
            requests_per_second=Key("float", "Requests per second to one provider at most", minimum=0.1, maximum=20),
            connect_timeout_s=Key(
                "float", "Seconds for a connect, for the TLS handshake and for each sending", minimum=1, maximum=60
            ),
            read_timeout_s=Key("float", "Seconds without a byte of an answer", minimum=1, maximum=300),
            request_max_s=Key("float", "Seconds for one try in all; above read_timeout_s", maximum=3600),
            max_body_mb=Key("int", "Largest answer, unpacked, in MiB", minimum=1, maximum=2048),
            retries=Key("int", "Further tries after a server error or a broken connection", minimum=0, maximum=10),
            backoff_s=Key(
                "float",
                "Seconds before the first further try, doubled for each next one, up to max_wait_s",
                minimum=0.1,
                maximum=60,
            ),
            rate_limit_wait_s=Key(
                "float",
                "Seconds after a 429 or 418 that does not say how long; not above max_wait_s",
                minimum=1,
                maximum=600,
            ),
            rate_limit_tries=Key("int", "Calls that end in a 429 or 418 before a gap", minimum=1, maximum=10),
            max_wait_s=Key(
                "float", "Seconds; a longer wait that a venue asks for is a gap at once", minimum=1, maximum=3600
            ),
            max_hold_s=Key(
                "float",
                "Seconds; a longer wait that a venue asks for is held for this time only; not below max_wait_s",
                maximum=604800,
            ),
            clock_warn_s=Key(
                "float",
                "Seconds that our clock may differ from the time in an answer before a warning",
                minimum=1,
                maximum=3600,
            ),
        ),
        recorder=_frozen(
            option_assets=Key("list[str]", "Coins whose options are recorded and fetched", choices=("BTC", "ETH")),
            option_settlements=Key(
                "list[str]",
                "Which of these options: those settled in the coin, in USDC or both; what is not recorded is lost",
                choices=("coin", "usdc"),
            ),
            min_free_gb=Key(
                "float",
                "GB (10^9 bytes) that stay free on the disk; below it nothing is recorded or fetched",
                minimum=0,
            ),
            estimate_days=Key(
                "int", "Whole days with data that `data fetch` loads before it says how much the rest needs", minimum=1
            ),
            max_failed_days=Key(
                "int", "Whole days in a row without an answer for one scope after which `data fetch` stops", minimum=1
            ),
        ),
    ),
    named=_frozen(
        providers=_frozen(
            binance=_frozen(
                enabled=Key("bool", "Use the public data of Binance: instruments and venue status", protected=True)
            ),
            deribit=_frozen(
                enabled=Key("bool", "Use the public data of Deribit: option chain and option trades", protected=True),
                accept_terms=Key("date", "The day on which you read and accepted the terms of Deribit", protected=True),
            ),
        )
    ),
    rules=(
        _available_mode,
        _http_rule("request_max_s", "be above", "read_timeout_s"),
        _http_rule("rate_limit_wait_s", "not be above", "max_wait_s"),
        _http_rule("max_hold_s", "not be below", "max_wait_s"),
        _list_rule("option_assets"),
        _list_rule("option_settlements"),
    ),
)


def validate(
    data: Mapping[str, Any], text: str, schema: Schema = SCHEMA, *, today: date | None = None
) -> tuple[Issue, ...]:
    """Check the parsed file against the schema.

    Args:
        data: The parsed file, as ``tomllib`` returns it.
        text: The file itself, used to find line numbers.
        schema: What the file may contain.
        today: The latest date that a key of kind "date" accepts; None means the local date of today.

    Returns:
        Every issue at once; empty for a valid file. Another ``config_version`` is reported alone.
    """
    version = data.get("config_version")
    if type(version) is int and version != schema.version:
        found = (_version_issue(version, schema.version),)
    else:
        found = tuple(_check_file(data, schema, today or date.today()))
        if not found:
            found = tuple(issue for rule in schema.rules for issue in rule(data))
    if not found:
        return ()  # indexing the lines costs time, and a good file needs none
    line_of = _line_finder(text)
    return tuple(issue if issue.line else replace(issue, line=line_of(issue.path)) for issue in found)


def find_line(text: str, path: str) -> int | None:
    """Find the line of a key or table in a TOML text.

    Args:
        text: The file.
        path: Names joined by dots, quoted where TOML needs it, such as ``providers.deribit.enabled``.

    Returns:
        The 1-based line where the key or table is written. For a key that is absent, the line of the header
        (or inline table) of its table. None when no line is certain.
    """
    return _line_finder(text)(path)


def split_path(path: str) -> tuple[str, ...]:
    """Cut a path, as :func:`join_path` writes it, into its names.

    Args:
        path: Such as ``providers.deribit.enabled``.

    Returns:
        The names; empty for a text that is not a path.
    """
    return _chain(_parse(f"{path} = 0"))


def statements(lines: Sequence[str]) -> Iterator[tuple[int, int, dict[str, Any]]]:
    """Cut the lines of a TOML text into its statements; a blank or comment line is one of its own.

    ``tomllib`` gives no positions, but it can tell where a statement ends: a file cut after line n parses only
    when no text or list is still open. So comments, quoted names and multi-line values need no scanner of ours.

    Args:
        lines: The lines of a text that parses, without their line ends.

    Yields:
        The first line, the line after the last (both 0-based) and the data of the text up to there.
    """
    start = 0
    for end in range(1, len(lines) + 1):
        data = _parse("".join(f"{line}\n" for line in lines[:end]))
        if data is not None:
            yield start, end, data
            start = end


def _version_issue(version: int, wanted: int) -> Issue:
    if version < wanted:
        advice = "Run `crypto-quant doctor` to bring the file up to date."
        code = "old_version"
    else:
        advice = "Update the package: this release cannot read a newer file."
        code = "new_version"
    # A huge number is not quoted: it says nothing, and Python refuses to print one of more than 4300 digits.
    shown = version if abs(version) < 1000 else "a very large number"
    message = f"config_version is {shown} and this release reads {wanted}. {advice}"
    return Issue(code, "config_version", None, message)


def _check_file(data: Mapping[str, Any], schema: Schema, today: date) -> Iterator[Issue]:
    mode_key = schema.root.get("mode")
    # None for a mode that is not a choice: nobody knows then whether "unset" is allowed.
    mode = data.get("mode") if mode_key and data.get("mode") in mode_key.choices else None

    def check(table: Mapping[str, Any], keys: Mapping[str, Key], parts: tuple[str, ...]) -> Iterator[Issue]:
        for name, key in keys.items():
            if name not in table:
                yield _missing_key(key, (*parts, name))
            elif issue := _check_value(table[name], key, join_path((*parts, name)), mode, today):
                yield issue

    yield from check(data, schema.root, ())
    yield from _unknown_names(data, (*schema.root, *schema.tables, *schema.named), ())
    for name, keys in schema.tables.items():
        if name not in data:
            yield _missing_table(name, keys)
        elif not isinstance(data[name], Mapping):
            yield _not_a_table(name)
        else:
            yield from check(data[name], keys, (name,))
            yield from _unknown_names(data[name], keys, (name,))
    for group, entries in schema.named.items():
        tables = data.get(group, {})
        if not isinstance(tables, Mapping):
            yield _not_a_table(group)
            continue
        known = tuple(name for name in entries if name != "*")
        for name, table in tables.items():
            keys = entries.get(name, entries.get("*"))
            if name in entries and keys is None:  # nobody can say what it may hold
                continue
            if keys is None:
                yield _unknown(name, table, known, (group,))
            elif not isinstance(table, Mapping):
                yield _not_a_table(join_path((group, name)))
            else:
                yield from check(table, keys, (group, name))
                yield from _unknown_names(table, keys, (group, name))


def _unknown_names(table: Mapping[str, Any], known: Iterable[str], parts: tuple[str, ...]) -> Iterator[Issue]:
    names = tuple(known)
    for name, value in table.items():
        if name not in names:
            yield _unknown(name, value, names, parts)


def _unknown(name: str, value: object, known: tuple[str, ...], parts: tuple[str, ...]) -> Issue:
    """Report a name the schema does not have. The value and what is inside it are never shown."""
    path = join_path((*parts, name))
    close = difflib.get_close_matches(name, known, n=1, cutoff=CLOSE_MATCH)
    suggestion = close[0] if close else None
    is_table = isinstance(value, Mapping)
    what = f"[{path}] is not a known table" if is_table else f"{path} is not a known key"
    remove = "the table" if is_table else "the line"
    if suggestion:
        advice = f"Did you mean {suggestion}? Write that name instead, or remove {remove}."
    else:
        advice = f"Remove {remove}, or check how the name is spelled."
    return Issue("unknown_table" if is_table else "unknown_key", path, None, f"{what}. {advice}", suggestion)


def _missing_key(key: Key, parts: tuple[str, ...]) -> Issue:
    path = join_path(parts)
    where = f"in the table [{join_path(parts[:-1])}]" if parts[:-1] else "above the first table header"
    message = f"{path} is missing. Add a line `{join_path(parts[-1:])} = ...` {where}; the value is {_expected(key)}."
    return Issue("missing_key", path, None, message)


def _missing_table(name: str, keys: Mapping[str, Key]) -> Issue:
    message = f"The table [{name}] is missing. Add the line [{name}] and below it the keys: {', '.join(keys)}."
    return Issue("missing_table", name, None, message)


def _not_a_table(path: str) -> Issue:
    message = f"{path} must be a table. Write the line [{path}] with its keys on the lines below it."
    return Issue("wrong_type", path, None, message)


def _check_value(value: object, key: Key, path: str, mode: str | None, today: date) -> Issue | None:
    if value == UNSET:
        return _check_unset(key, path, mode)
    if not _has_kind(value, key.kind):
        return Issue("wrong_type", path, None, f"{path} has the wrong type. Write {_expected(key)}.")
    if any(_has_control_character(item) for item in _items(value)):
        message = (
            f"{path} holds a control character, such as a tab or a line break. In double quotes a backslash starts "
            "a special character: put the text in single quotes, such as 'D:\\temp', or write / instead."
        )
    elif not _is_allowed(value, key, today):
        message = f"{path} must be {_expected(key)}."
    else:
        return None
    return Issue("bad_value", path, None, message)


def _check_unset(key: Key, path: str, mode: str | None) -> Issue | None:
    if key.unset == "never":
        return Issue("unset", path, None, f'{path} cannot be "unset". Write {_expected(key)}.')
    if mode in {None, "paper"}:
        return None
    message = f'{path} may be "unset" only while mode = "paper". For {mode} write {_expected(key, unset=False)}.'
    return Issue("unset", path, None, message)


def _has_kind(value: object, kind: str) -> bool:
    """Say whether a value has the TOML type of a kind; an int is a float, and a bool is neither."""
    if isinstance(value, bool):  # in Python a bool is an int
        return kind == "bool"
    if kind == "list[str]":
        return isinstance(value, list) and all(isinstance(item, str) for item in value)
    return isinstance(value, _TYPES[kind])


def _items(value: object) -> list[Any]:
    return value if isinstance(value, list) else [value]


def _has_control_character(value: object) -> bool:
    return isinstance(value, str) and any(unicodedata.category(char) == "Cc" for char in value)


def _is_allowed(value: Any, key: Key, today: date) -> bool:
    """Judge a value that already has the right type."""
    if key.choices:
        return all(item in key.choices for item in _items(value))
    if key.kind == "date":
        return not value or _is_past_date(value, today)
    if key.kind not in {"int", "float"}:
        return True
    return (
        (isinstance(value, int) or math.isfinite(value))  # an int too large for a float is finite
        and (key.minimum is None or value >= key.minimum)
        and (key.maximum is None or value <= key.maximum)
    )


def _is_past_date(value: str, today: date) -> bool:
    if not _DATE.fullmatch(value):
        return False
    try:
        return date.fromisoformat(value) <= today
    except ValueError:  # such as 30 February
        return False


def _expected(key: Key, *, unset: bool = True) -> str:
    """Say in plain words what to write for a key."""
    if key.choices:
        *first, last = [json.dumps(choice) for choice in key.choices]
        listed = f"{', '.join(first)} or {last}" if first else last
        words = f"a list with any of {listed}" if key.kind == "list[str]" else f"one of {listed}"
    else:
        words = _WORDS[key.kind]
        if key.minimum is not None:
            words += f" of at least {key.minimum}"
        if key.maximum is not None:
            words += f" of at most {key.maximum}" if key.minimum is None else f" and at most {key.maximum}"
    if unset and key.unset == "paper":
        words += ', or "unset" while mode is "paper"'
    return words


def join_path(parts: tuple[str, ...]) -> str:
    """Write a path as TOML would, quoting the names that need it."""
    return ".".join(part if _BARE_NAME.fullmatch(part) else json.dumps(part, ensure_ascii=False) for part in parts)


def _line_finder(text: str) -> Callable[[str], int | None]:
    """Index a TOML text once and return the lookup of :func:`find_line`."""
    first: dict[tuple[str, ...], int] = {}  # where a path appears first
    headers: dict[tuple[str, ...], int] = {}  # where its own [header] is
    inline: set[tuple[str, ...]] = set()  # tables written as { ... }
    if _parse(text) is not None:
        lines = text.split("\n")
        for start, end, data in statements(lines):
            statement = "".join(f"{line}\n" for line in lines[start:end])
            for parts, value in _walk(data):
                if parts not in first:
                    first[parts] = start + 1
                    if isinstance(value, dict) and "{" in statement:
                        inline.add(parts)
            if statement.lstrip().startswith("["):
                headers.setdefault(_chain(_parse(statement)), start + 1)

    def line_of(path: str) -> int | None:
        parts = split_path(path)
        if not parts:
            return None
        if parts in headers or parts in first:
            return headers.get(parts, first.get(parts))
        parent = parts[:-1]
        return headers.get(parent, first[parent] if parent in inline else None)

    return line_of


def _parse(text: str) -> dict[str, Any] | None:
    try:
        return tomllib.loads(text)
    except (ValueError, RecursionError):  # bad TOML, a number of too many digits, or names nested too deep
        return None


def _walk(data: Mapping[str, Any]) -> Iterator[tuple[tuple[str, ...], Any]]:
    """Name every path of the data with its value, without recursion: tomllib accepts 1000 nested tables."""
    pending: list[tuple[tuple[str, ...], Mapping[str, Any]]] = [((), data)]
    while pending:
        parts, table = pending.pop()
        for name, value in table.items():
            yield (*parts, name), value
            if isinstance(value, dict):
                pending.append(((*parts, name), value))


def _chain(data: object) -> tuple[str, ...]:
    """Name the tables of one header or one dotted key: each level holds a single name."""
    parts: tuple[str, ...] = ()
    while isinstance(data, dict) and data:
        ((name, data),) = data.items()
        parts = (*parts, name)
    return parts

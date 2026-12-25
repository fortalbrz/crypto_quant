"""What ``crypto-quant doctor`` does: repair a configuration file, write a file safely, check the machine.

``init`` writes its new files with :func:`create_file`.

:func:`repair` is pure. It never changes a protected key, and it checks each of its edits: the new text must hold
the old data with exactly the intended change, or the edit is dropped and the issue is left to the user.

The checks of the machine are in ``config._machine``; their names are imported from here.
"""

from __future__ import annotations

import difflib
import itertools
import os
import re
import shutil
import stat
import tempfile
import tomllib
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from types import MappingProxyType
from typing import Any

import tomlkit
from tomlkit import TOMLDocument

from crypto_quant.config._machine import CHECKS, Check, Finding, check_compute, check_machine
from crypto_quant.config.loader import parse_text
from crypto_quant.config.reference import differences
from crypto_quant.config.schema import CLOSE_MATCH, Issue, Key, Schema, join_path, split_path, statements, validate
from crypto_quant.errors import ConfigError, ConfigExistsError, ConfigMissingError

__all__ = [
    "CHECKS",
    "MIGRATIONS",
    "Change",
    "Check",
    "Finding",
    "Repair",
    "check_compute",
    "check_free",
    "check_machine",
    "create_file",
    "read_bytes",
    "repair",
    "write_atomic",
    "write_with_backup",
]

#: ``MIGRATIONS[n]`` brings a file of version n to n + 1. An upgrade that touches a protected key is dropped.
MIGRATIONS: Mapping[int, Callable[[TOMLDocument], None]] = MappingProxyType({})


@dataclass(frozen=True)
class Change:
    """One edit of a repair. It names keys, never values."""

    path: str
    line: int | None  # 1-based, in the file as it was; None for something added
    what: str  # "renamed sede to seed"


@dataclass(frozen=True)
class Repair:
    """What :func:`repair` proposes."""

    text: str  # equal to the old one when there is nothing to do
    changes: tuple[Change, ...]
    left: tuple[Issue, ...]  # what the user has to decide; lines of the new text


@dataclass(frozen=True)
class _Statement:
    start: int  # 0-based first line
    end: int  # the line after the last
    table: tuple[str, ...] | None  # the table it is in; None inside an array of tables
    header: bool
    empty: bool  # a blank line or a comment


def repair(text: str, schema: Schema, profile: str) -> Repair:
    """Repair what can be repaired without a decision of the user.

    In this order: rename a misspelled key, take the quotes from a number or bool, add a missing key or table with
    the value and comment of the profile, offer each named table of the profile that is absent, bring an old version
    up to date. A named table, and a missing ``enabled`` in one, is added with ``enabled = false``.

    Args:
        text: The file, without a byte order mark.
        schema: What the file may contain.
        profile: The text of the profile that gives the values of what is missing.

    Returns:
        The new text, what was changed and what is left. New lines get the line end that the file uses most.
    """
    data = parse_text(text)
    if isinstance(data, Issue):
        return Repair(text, (), (data,))
    new = text.replace("\r\n", "\n")
    changes: list[Change] = []
    new = _fix(new, schema, profile, changes)
    upgraded = _upgrade(new, schema, changes)
    if upgraded != new:  # an old file reports nothing but its version: now the rest can be seen
        new = _fix(upgraded, schema, profile, changes)
    if not changes:
        new = text
    elif 2 * text.count("\r\n") > text.count("\n"):
        new = new.replace("\n", "\r\n")
    data = tomllib.loads(new)
    left = validate(data, new, schema)
    meant = _misspelled(left)
    return Repair(new, tuple(changes), tuple(_explain(issue, schema, data, meant) for issue in left))


def check_free(path: Path) -> None:
    """Make sure that a new file can be written at a path: nothing is there, and its folder exists.

    A file, a folder or a link that is there, even a broken one, is a ``ConfigExistsError``.

    Args:
        path: Where the file would be.

    Raises:
        ConfigError: There is no such folder; none is created.
    """
    if os.path.lexists(path):
        raise _in_the_way(path)
    if not os.path.isdir(path.parent):  # ruff: ignore[os-path-isdir]  (never raises)
        raise ConfigError(f"there is no folder {path.parent}; init creates none. Create it first.")


def create_file(path: Path, data: bytes, mode: int = 0o666) -> None:
    """Write a new file; whatever is already there stays as it is.

    Something in the way is a ``ConfigExistsError``; a write that the system refuses is a ``ConfigError``, and
    nothing is left behind.

    Args:
        path: The new file.
        data: Its content, written as it is.
        mode: The rights of the file from its first byte, less those that the system takes away.
    """
    # O_EXCL alone is not enough: on Windows it goes through a broken link and creates the target.
    if os.path.lexists(path):
        raise _in_the_way(path)
    failure: ConfigError | None = None
    created = written = False
    try:
        handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), mode)
        created = True
        with os.fdopen(handle, "wb") as file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        written = True
    except OSError as error:  # Windows does not say FileExistsError for a folder
        taken = not created and os.path.lexists(path)
        failure = _in_the_way(path) if taken else ConfigError(f"cannot write {path}: {error.strerror}.")
    finally:
        if created and not written:  # a part of a file would pass for the whole one
            try:
                path.unlink(missing_ok=True)
            except OSError:  # the first failure is the one to report
                if failure:
                    failure = ConfigError(f"{failure} A part of the file was left at {path}: remove it.")
    if failure:
        raise failure


def write_atomic(path: Path, data: bytes) -> None:
    """Write a file so that it holds either the old content or the new one, never a part of it.

    Args:
        path: The file; a link keeps pointing at its target.
        data: The new content. When the system refuses, a ``ConfigError`` says so and the old file is as it was.
            The file keeps its mode; on Windows it takes the access rights of the folder, not those of the old file.
    """
    failure = None
    try:
        _replace_file(path.resolve(), data)
    except OSError as error:
        failure = ConfigError(f"cannot write {path}: {error.strerror}")
    if failure:
        raise failure


def read_bytes(source: Path) -> bytes:
    """Read a file exactly as it is.

    Args:
        source: The file.

    Returns:
        Its content. A file that does not exist is a ``ConfigMissingError``, one that cannot be read a ``ConfigError``.
    """
    failure: ConfigError | None = None
    data = b""
    try:
        data = source.read_bytes()
    except FileNotFoundError:
        failure = ConfigMissingError(f"no configuration file {source}. Run `crypto-quant init` to write one.")
    except OSError as error:
        failure = ConfigError(f"cannot read {source}: {error.strerror}")
    if failure:
        raise failure
    return data


def write_with_backup(source: Path, text: str, now: datetime) -> Path:
    """Copy a file beside itself, then replace its content.

    Args:
        source: The file.
        text: The new content, written as UTF-8 with its own line ends.
        now: The time in the name of the backup. Only its owner can read the backup until it has the mode of the
            file; on Windows the file and the backup take the access rights of the folder, not those of the old file.

    Returns:
        The backup, ``<name>.bak-YYYYMMDD-HHMMSS``, with a number after it when that name is taken. When the
        system refuses to read or to write, a ``ConfigError`` says so and the file is as it was.
    """
    old = read_bytes(source)
    stem = f"{source.name}.bak-{now:%Y%m%d-%H%M%S}"
    failure = None
    backup = source.with_name(stem)
    for number in itertools.count(1):
        created = False
        try:
            # O_EXCL: an older backup is never overwritten. 0600 before the first byte: the file can be private.
            handle = os.open(backup, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
            created = True
            with os.fdopen(handle, "wb") as file:
                file.write(old)
                file.flush()
                os.fsync(file.fileno())
            shutil.copymode(source, backup)
        except FileExistsError:
            backup = source.with_name(f"{stem}-{number}")
            continue
        except OSError as error:
            failure = ConfigError(f"cannot write the backup {backup}: {error.strerror}")
            if created:
                backup.unlink(missing_ok=True)  # a part of a copy would pass for the old file
        break
    if failure:
        raise failure
    write_atomic(source, text.encode("utf-8"))
    return backup


def _in_the_way(path: Path) -> ConfigExistsError:
    """Say what is at a path where a new file should go."""
    if os.path.isdir(path):  # ruff: ignore[os-path-isdir]  (never raises)
        what = "a folder"
    elif os.path.islink(path) and not os.path.exists(path):  # ruff: ignore[os-path-islink, os-path-exists]
        what = "a broken link"
    else:
        what = "a file"
    return ConfigExistsError(
        f"there is already {what} at {path}; init never overwrites. `crypto-quant doctor` checks and repairs "
        "a configuration file that is there."
    )


def _replace_file(target: Path, data: bytes) -> None:
    handle, name = tempfile.mkstemp(dir=target.parent, prefix=f"{target.name}.", suffix=".tmp")
    temporary = Path(name)
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        if target.exists():
            shutil.copymode(target, temporary)
        Path(temporary).replace(target)
    finally:
        if temporary.exists():  # something failed
            temporary.chmod(stat.S_IREAD | stat.S_IWRITE)  # Windows does not remove a read-only file
            temporary.unlink()


def _fix(text: str, schema: Schema, profile: str, changes: list[Change]) -> str:
    text = _rename(text, schema, changes)
    text = _convert(text, schema, changes)
    text = _add(text, schema, profile, changes)
    return _offer(text, schema, profile, changes)


def _rename(text: str, schema: Schema, changes: list[Change]) -> str:
    """Give a misspelled key its name, when only one name and only one key can be meant."""
    data = tomllib.loads(text)
    unknown = []
    for issue in validate(data, text, schema):
        if issue.code == "unknown_key":
            parts = split_path(issue.path)
            if parts:
                keys = _keys(schema, parts[:-1])
                unknown.append((parts, issue.line, difflib.get_close_matches(parts[-1], keys, 2, CLOSE_MATCH)))
    claims = Counter((*parts[:-1], name) for parts, _, names in unknown for name in names)
    indexed = _statements(_lines(text))  # a rename moves no line, so one index serves them all
    for parts, line, names in unknown:
        if len(names) != 1:
            continue
        table, old, new = parts[:-1], parts[-1], names[0]
        if claims[*table, new] != 1 or new in _table(data, table) or _keys(schema, table)[new].protected:
            continue
        lines = _lines(text)
        found = _find_key(lines, indexed, parts)
        if found is None:  # such as a key inside { }
            continue
        statement, match = found
        line_text = lines[statement.start]
        lines[statement.start] = line_text[: match.start("last")] + new + line_text[match.end("last") :]
        expected = tomllib.loads(text)
        renamed = _table(expected, table)
        renamed[new] = renamed.pop(old)
        candidate = _join(lines)
        if _holds(candidate, expected):
            text = candidate
            changes.append(Change(join_path((*table, new)), line, f"renamed {join_path((old,))} to {new}"))
    return text


def _convert(text: str, schema: Schema, changes: list[Change]) -> str:
    """Take the quotes from a text that is exactly the number or bool that the key wants."""
    data = tomllib.loads(text)
    for issue in validate(data, text, schema):
        parts = split_path(issue.path)
        if issue.code != "wrong_type" or not parts:
            continue
        key = _keys(schema, parts[:-1]).get(parts[-1])
        if key is None or key.protected:
            continue
        value = _literal(_table(data, parts[:-1])[parts[-1]], key.kind)
        if value is None:
            continue
        candidate = _with_value(text, parts, value)
        if candidate is None:
            continue
        expected = tomllib.loads(text)
        _table(expected, parts[:-1])[parts[-1]] = value
        if (
            _holds(candidate, expected)
            and _lines_changed(text, candidate) == 1
            and all(left.path != issue.path for left in validate(expected, candidate, schema))  # in range, too
        ):
            text = candidate
            changes.append(Change(issue.path, issue.line, f"wrote {issue.path} without quotes"))
    return text


def _with_value(text: str, parts: tuple[str, ...], value: object) -> str | None:
    """Write another value for a key, with its comment kept; None when tomlkit cannot."""
    try:
        document = tomlkit.parse(text)
        _table(document, parts[:-1])[parts[-1]] = value
        return tomlkit.dumps(document)
    except Exception:  # whatever tomlkit cannot edit is left to the user
        return None


def _add(text: str, schema: Schema, profile: str, changes: list[Change]) -> str:
    """Add each missing key and table as the profile writes it.

    Nothing is added beside a name that looks like a misspelling of it: whoever then corrects that name would have
    it twice, or would lose the value under it. A protected key is added all the same, with its inactive value.
    """
    shipped = tomllib.loads(profile)
    source = _lines(profile)
    source_statements = _statements(source)
    issues = validate(tomllib.loads(text), text, schema)
    meant = _misspelled(issues)
    for issue in issues:
        if issue.code not in {"missing_key", "missing_table"}:
            continue
        parts = split_path(issue.path)
        if parts in meant and not _is_protected(schema, issue.path):
            continue
        table = parts[:-1]
        lines = _lines(text)
        if issue.code == "missing_key":
            found = _find_key(source, source_statements, parts)
            block = source[found[0].start : found[0].end] if found else None
            at = _end_of_table(_statements(lines), table)
            what = f"added {issue.path}"
        else:
            block = _table_block(source, source_statements, parts)
            if block and lines and lines[-1].strip():
                block = ["", *block]
            at = len(lines)
            what = f"added the table [{issue.path}]"
        if block is None or at is None:  # not in the profile, or a table without a header of its own
            continue
        expected = tomllib.loads(text)
        value = _table(shipped, table)[parts[-1]]
        if parts[0] in schema.named and parts[-1] == "enabled":  # doctor switches no source on
            block, value = _switched_off(block), False
        _table(expected, table)[parts[-1]] = value
        candidate = _join(_insert(lines, at, block))
        if _holds(candidate, expected):
            text = candidate
            changes.append(Change(issue.path, None, what))
    return text


def _offer(text: str, schema: Schema, profile: str, changes: list[Change]) -> str:
    """Add, switched off, each named table that the profile has and the file does not.

    Such a table may be absent, so the file is valid without it (design 13.1).
    """
    data = tomllib.loads(text)
    if data.get("config_version") != schema.version:  # a newer file is left alone
        return text
    meant = _misspelled(validate(data, text, schema))
    shipped = tomllib.loads(profile)
    source = _lines(profile)
    source_statements = _statements(source)
    for group, entries in schema.named.items():
        for name in entries:
            expected = tomllib.loads(text)
            present = expected.setdefault(group, {})
            block = _table_block(source, source_statements, (group, name))
            if block is None or (group,) in meant or (group, name) in meant:
                continue
            if not isinstance(present, dict) or name in present:
                continue
            table = shipped[group][name]
            present[name] = {**table, "enabled": False} if "enabled" in table else table
            lines = _lines(text)
            if lines and lines[-1].strip():
                lines.append("")
            candidate = _join([*lines, *_switched_off(block)])
            if _holds(candidate, expected):
                text = candidate
                path = join_path((group, name))
                changes.append(Change(path, None, f"added the table [{path}], switched off"))
    return text


def _switched_off(lines: Sequence[str]) -> list[str]:
    return [re.sub(r"^(\s*enabled\s*=\s*)true\b", r"\1false", line) for line in lines]


def _upgrade(text: str, schema: Schema, changes: list[Change]) -> str:
    """Run the steps from the version of the file to the one of the schema; all of them, or none."""
    before = tomllib.loads(text)
    version = before.get("config_version")
    if type(version) is not int or version >= schema.version:
        return text
    try:
        document = tomlkit.parse(text)
        for step in range(version, schema.version):
            MIGRATIONS[step](document)
        document["config_version"] = schema.version
        candidate = tomlkit.dumps(document)
        after = tomllib.loads(candidate)
    except Exception:  # a missing or failing step leaves the file as it is
        return text
    touched = [found for found in differences(before, after) if found[0] != "config_version"]
    if any(_is_protected(schema, path) for path, _, _ in touched):
        return text
    changes.append(Change("config_version", None, f"brought config_version from {version} to {schema.version}"))
    for path, old, new in touched:
        verb = "added" if old is None else "removed" if new is None else "changed"
        changes.append(Change(path, None, f"{verb} {path}"))
    return candidate


def _misspelled(issues: tuple[Issue, ...]) -> Mapping[tuple[str, ...], str]:
    """Map each name that an unknown one looks like, with its table, to the path of the unknown one."""
    found: dict[tuple[str, ...], str] = {}
    for issue in issues:
        if issue.suggestion and issue.code in {"unknown_key", "unknown_table"}:
            found[*split_path(issue.path)[:-1], issue.suggestion] = issue.path
    return found


def _explain(issue: Issue, schema: Schema, data: dict[str, Any], meant: Mapping[tuple[str, ...], str]) -> Issue:
    """Make the message of the check fit the repaired file, so that doing what it says gives a valid one."""
    if issue.code == "old_version":
        more = f"compare your file with `crypto-quant config profile`, then write config_version = {schema.version}."
        return replace(issue, message=f"doctor cannot bring this version of the file up to date: {more}")
    parts = split_path(issue.path)
    message = issue.message
    if issue.code in {"missing_key", "missing_table"} and parts in meant:
        path, other = issue.path, meant[parts]
        if issue.code == "missing_table":
            path, other = f"[{path}]", f"[{other}]"
        message = f"{path} is missing, and {other} looks like a misspelling of it: "
        message += "correct that name instead of adding another one."
    if _is_protected(schema, issue.path):
        message += " This key is protected: doctor never changes it, the choice is yours."
    if issue.suggestion and issue.code in {"unknown_key", "unknown_table"}:
        right = (*parts[:-1], issue.suggestion)
        name = issue.suggestion
        if name in _table(data, parts[:-1]):  # writing that name again would make the file invalid
            if issue.code == "unknown_key":
                message = (
                    f"{issue.path} is not a known key. {name} has a line of its own: if this is the value you want,"
                )
                message += " put your value there and remove this line."
            else:
                message = f"[{issue.path}] is not a known table. [{name}] is in the file: move the values you want"
                message += " into it, in place of its lines, then remove this table."
        if _is_protected(schema, join_path(right)):
            message += f" {name} is yours to decide: doctor never changes it and does not move your value there."
    return replace(issue, message=message)


def _is_protected(schema: Schema, path: str) -> bool:
    parts = split_path(path)
    key = _keys(schema, parts[:-1]).get(parts[-1]) if parts else None
    return key is not None and key.protected


def _keys(schema: Schema, table: tuple[str, ...]) -> Mapping[str, Key]:
    """Return what a table may hold; nothing for a table that the schema does not have."""
    if not table:
        return schema.root
    if len(table) == 1:
        return schema.tables.get(table[0], {})
    entries = schema.named.get(table[0], {}) if len(table) == 2 else {}
    return entries.get(table[-1], entries.get("*")) or {}


def _table(data: Any, parts: tuple[str, ...]) -> Any:
    for part in parts:
        data = data[part]
    return data


def _literal(value: object, kind: str) -> int | float | bool | None:
    """Read a text that is exactly a TOML number or bool of the wanted kind."""
    if not isinstance(value, str) or value != value.strip() or any(char in value for char in "#\r\n"):
        return None
    found = parse_text(f"k = {value}")
    if isinstance(found, Issue):
        return None
    read = found["k"]
    wanted = {"int": (int,), "float": (int, float), "bool": (bool,)}.get(kind, ())
    return read if type(read) in wanted else None


def _lines(text: str) -> list[str]:
    return text.removesuffix("\n").split("\n") if text else []


def _join(lines: Sequence[str]) -> str:
    return "".join(f"{line}\n" for line in lines)


def _insert(lines: list[str], at: int, block: list[str]) -> list[str]:
    return [*lines[:at], *block, *lines[at:]]


def _lines_changed(old: str, new: str) -> int | None:
    """Count the lines that differ; None when lines were added or removed."""
    first, second = _lines(old), _lines(new)
    return sum(a != b for a, b in zip(first, second, strict=True)) if len(first) == len(second) else None


def _holds(text: str, expected: dict[str, Any]) -> bool:
    """Say whether a text parses to exactly the expected data."""
    found = parse_text(text)
    if isinstance(found, Issue):
        return False
    pending: list[tuple[object, object]] = [(found, expected)]
    while pending:  # no recursion: tomllib accepts 1000 nested tables
        first, second = pending.pop()
        if type(first) is not type(second):  # 1, 1.0 and true are equal in Python
            return False
        if isinstance(first, dict) and isinstance(second, dict):
            if first.keys() != second.keys():
                return False
            pending.extend((first[name], second[name]) for name in first)
        elif isinstance(first, list) and isinstance(second, list):
            if len(first) != len(second):
                return False
            pending.extend(zip(first, second, strict=True))
        elif first != second and (first == first or second == second):  # nan is not equal to itself  # ruff: ignore[comparison-with-itself]
            return False
    return True


def _statements(lines: Sequence[str]) -> list[_Statement]:
    found: list[_Statement] = []
    table: tuple[str, ...] | None = ()
    for start, end, _ in statements(lines):
        first = lines[start].strip()
        header = first.startswith("[")
        if header:
            table = None if first.startswith("[[") else _header_parts(first)
        found.append(_Statement(start, end, table, header, not first or first.startswith("#")))
    return found


def _header_parts(header: str) -> tuple[str, ...]:
    data: Any = tomllib.loads(header)
    parts: tuple[str, ...] = ()
    while data:
        ((name, data),) = data.items()
        parts = (*parts, name)
    return parts


def _find_key(
    lines: Sequence[str], found: Sequence[_Statement], parts: tuple[str, ...]
) -> tuple[_Statement, re.Match[str]] | None:
    """Find the statement that writes a key at its start, plain, quoted or dotted."""
    for statement in found:
        table = statement.table
        if statement.header or table is None or parts[: len(table)] != table or len(parts) == len(table):
            continue
        *front, last = [f"(?:{re.escape(n)}|\"{re.escape(n)}\"|'{re.escape(n)}')" for n in parts[len(table) :]]
        pattern = r"\s*" + "".join(rf"{name}\s*\.\s*" for name in front) + rf"(?P<last>{last})\s*="
        if match := re.match(pattern, lines[statement.start]):
            return statement, match
    return None


def _end_of_table(found: Sequence[_Statement], table: tuple[str, ...]) -> int | None:
    """Find the line after the last key of a table; None when the table has no header of its own."""
    headers = [index for index, statement in enumerate(found) if statement.header]
    first = -1
    if table:
        first = next((index for index in headers if found[index].table == table), None)
        if first is None:
            return None
    end = next((index for index in headers if index > first), len(found))
    while end and found[end - 1].empty:  # comments above the next header belong to it
        end -= 1
    return found[end - 1].end if end else 0


def _table_block(lines: Sequence[str], found: Sequence[_Statement], table: tuple[str, ...]) -> list[str] | None:
    """Return the lines of a table, with the comments directly above its header."""
    end = _end_of_table(found, table)
    if end is None:
        return None
    start = next(statement.start for statement in found if statement.header and statement.table == table)
    while start and lines[start - 1].lstrip().startswith("#"):
        start -= 1
    return list(lines[start:end])

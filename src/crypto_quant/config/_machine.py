"""The checks of the machine that ``crypto-quant doctor`` runs (private; import them from ``config.doctor``).

A check reads the machine and writes nothing, but for a temporary file that is removed at once. No detail holds the
value of a variable.
"""

from __future__ import annotations

import os
import re
import shutil
import stat
import subprocess
import tempfile
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from crypto_quant.backend import array_module
from crypto_quant.config.loader import Settings
from crypto_quant.config.schema import join_path
from crypto_quant.errors import CryptoQuantError

# Below this free space of the store: a warning. M0c replaces it with [recorder] min_free_gb.
MIN_FREE_BYTES = 5 * 10**9
GIT_TIMEOUT_SECONDS = 10
# What git gets of the environment: enough to find itself, the user and the user's configuration. No secret of the
# user, and nothing such as GIT_DIR that makes it look at another repository. PATH is added apart.
_GIT_ENVIRON = frozenset(
    {
        "APPDATA",
        "GIT_CEILING_DIRECTORIES",
        "GIT_CONFIG_GLOBAL",
        "GIT_CONFIG_NOSYSTEM",
        "GIT_CONFIG_SYSTEM",
        "GIT_DISCOVERY_ACROSS_FILESYSTEM",
        "HOME",
        "HOMEDRIVE",
        "HOMEPATH",
        "LOCALAPPDATA",
        "PROGRAMDATA",
        "SYSTEMDRIVE",
        "SYSTEMROOT",
        "TEMP",
        "TMP",
        "TMPDIR",
        "USERPROFILE",
        "WINDIR",
        "XDG_CONFIG_HOME",
    }
)
_USUAL_NAME = re.compile(r"[A-Z_][A-Z0-9_]*")


@dataclass(frozen=True)
class Finding:
    """What a check found about one thing."""

    name: str
    status: Literal["ok", "warn", "problem"]
    detail: str


Check = Callable[[Settings], Iterable[Finding]]


def check_variables(settings: Settings) -> Iterator[Finding]:
    """Say of every variable that a key ending in ``_env`` names whether it is set, and from where."""
    for path, name in _named_variables(settings.values, ()):
        origin = settings.env.origin(name)
        # The text in the file can be a key that was pasted in place of a name: show it only when it cannot be one.
        hidden = origin == "file" and name not in settings.env.names()
        shown = not hidden and (origin is not None or _USUAL_NAME.fullmatch(name) is not None)
        if origin:
            where = "the environment" if origin == "environment" else "the .env file"
            yield Finding(name if shown else path, "ok", f"{path}: set in {where}")
        else:
            detail = f"{path}: the variable it names is not set, neither in the environment nor in .env"
            yield Finding(name if shown else path, "problem", detail)


def check_compute(settings: Settings) -> Iterator[Finding]:
    """Try the device of ``[compute]``."""
    device = settings.table("compute")["device"]
    try:
        array_module(device)
    except CryptoQuantError as error:  # the text of the package says what to install
        yield Finding("compute", "problem", str(error))
    else:
        yield Finding("compute", "ok", f"device {device} works")


def check_store(settings: Settings) -> Iterator[Finding]:
    """Try to write where the store is or will be, and look at the free space there. No folder is created."""
    folder = settings.path("paths.store")
    while not folder.exists() and folder != folder.parent:
        folder = folder.parent
    try:
        # It has no name (Linux), or goes when it is closed or the process ends (Windows): nothing is left behind.
        with tempfile.TemporaryFile(dir=folder, prefix=".crypto-quant-doctor-") as file:
            file.write(b"x")
            file.flush()
    except OSError as error:
        yield Finding("store", "problem", f"cannot write a file for paths.store: {type(error).__name__}")
    else:
        yield Finding("store", "ok", "paths.store can be written")
    free = shutil.disk_usage(folder).free
    detail = f"{free // 10**8 / 10} GB free for paths.store"
    if free < MIN_FREE_BYTES:
        yield Finding("disk", "warn", f"{detail}, less than {MIN_FREE_BYTES // 10**9} GB")
    else:
        yield Finding("disk", "ok", detail)


def check_git(settings: Settings) -> Iterator[Finding]:
    """Ask git whether it tracks the configuration file or the ``.env`` beside it."""
    # The two folders may come from somebody else: a program in them is not the git of the user.
    avoid = frozenset({Path.cwd().resolve(), settings.source.parent.resolve()})
    path = _trusted_path(avoid)
    program = _find_git(path, avoid)
    if program is None:
        yield Finding("git", "ok", "git is not installed")
        return
    magic = ":(literal,icase)" if os.name == "nt" else ":(literal)"
    names = (settings.source.name, ".env")
    environ = {name: value for name, value in os.environ.items() if name.upper() in _GIT_ENVIRON}
    environ |= {
        "PATH": os.pathsep.join(path),
        "LC_ALL": "C",  # messages that are not translated
        "GIT_OPTIONAL_LOCKS": "0",
        "GIT_TERMINAL_PROMPT": "0",
        # A partial clone must not fetch: its configuration can name the program that does it.
        "GIT_NO_LAZY_FETCH": "1",
        "GIT_ALLOW_PROTOCOL": "",
    }
    # What the configuration of the repository could make git run: the file monitor, hooks and a pager.
    safe = ["--no-pager", "-c", "core.fsmonitor=false", "-c", f"core.hooksPath={os.devnull}"]
    try:
        done = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true]
            [program, *safe, "ls-files", "-z", "--", *(magic + name for name in names)],
            cwd=settings.source.parent,
            env=environ,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=GIT_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as error:
        yield Finding("git", "ok", f"could not be checked: {type(error).__name__}")
        return
    if done.returncode:
        if b"not a git repository" in done.stderr:
            yield Finding("git", "ok", "not in a git repository")
        else:  # its message is not shown: it can hold paths and the name of a user
            yield Finding("git", "ok", f"could not be checked: git ended with exit code {done.returncode}")
        return
    tracked = [name for name in done.stdout.decode("utf-8", "replace").split("\0") if name]
    if not tracked:
        yield Finding("git", "ok", f"git tracks neither {names[0]} nor {names[1]}")
        return
    listed = " ".join(f'"{name}"' for name in tracked)
    detail = f"git tracks {listed}: in the folder of the configuration file, run `git rm --cached -- {listed}` and add "
    detail += "it to .gitignore. What was committed stays in the history: replace every key that was in it."
    yield Finding("git", "problem", detail)


def check_env_rights(settings: Settings) -> Iterator[Finding]:
    """Warn when others can read ``.env``. Windows has no such rights: it gets no finding."""
    if os.name == "nt":
        return
    path = settings.source.parent / ".env"
    if path.exists() and path.stat().st_mode & (stat.S_IRGRP | stat.S_IROTH):
        detail = "others on this machine can read it: run `chmod 600 .env` in the folder of the configuration file"
        yield Finding(".env", "warn", detail)


CHECKS: tuple[Check, ...] = (check_variables, check_compute, check_store, check_git, check_env_rights)


def check_machine(settings: Settings, checks: Iterable[Check] = CHECKS) -> tuple[Finding, ...]:
    """Run every check; one that fails is a problem, and the others still run.

    Args:
        settings: A checked configuration.
        checks: What to run.

    Returns:
        The findings in the order of the checks. A check that raised gives one, with the class of the error only:
        its text could hold a secret.
    """
    found: list[Finding] = []
    for check in checks:
        try:
            found.extend(tuple(check(settings)))  # a generator raises only when it is read
        except Exception as error:
            name = getattr(check, "__name__", type(check).__name__).removeprefix("check_")
            found.append(Finding(name, "problem", f"the check failed: {type(error).__name__}"))
    return tuple(found)


def _trusted_path(avoid: frozenset[Path]) -> list[str]:
    """Return the entries of PATH that are full paths of folders other than the ones to avoid.

    An empty or relative entry means the current folder or one below it.
    """
    trusted = []
    for entry in os.environ.get("PATH", "").split(os.pathsep):
        folder = Path(entry.strip('"') if os.name == "nt" else entry)
        if folder.is_absolute() and (real := _resolve(folder)) is not None and real not in avoid:
            trusted.append(str(folder))
    return trusted


def _find_git(path: list[str], avoid: frozenset[Path]) -> str | None:
    """Find git by the full name of each candidate.

    ``shutil.which`` is not used: on Windows it looks in the current folder first and takes a ``git.bat``.
    """
    name = "git.exe" if os.name == "nt" else "git"
    for folder in path:
        candidate = Path(folder, name)
        try:
            # A link in a good folder may point into one to avoid.
            found = candidate.is_file() and os.access(candidate, os.X_OK) and candidate.resolve().parent not in avoid
        except OSError:  # such as a folder of PATH that may not be searched
            continue
        if found:
            return str(candidate)
    return None


def _resolve(folder: Path) -> Path | None:
    """Return the real path of a folder, or None when the system does not say."""
    try:
        return folder.resolve()
    except (OSError, RuntimeError):  # RuntimeError: links that point at each other
        return None


def _named_variables(table: Mapping[str, Any], parts: tuple[str, ...]) -> Iterator[tuple[str, str]]:
    """Name every key ending in ``_env`` that is used, with the variable it names."""
    if table.get("enabled") is False:
        return
    for key, value in table.items():
        if isinstance(value, Mapping):
            yield from _named_variables(value, (*parts, key))
        elif key.endswith("_env") and value:
            yield join_path((*parts, key)), value

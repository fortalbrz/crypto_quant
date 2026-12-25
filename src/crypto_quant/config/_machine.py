"""The checks of the machine that ``crypto-quant doctor`` runs (private; import them from ``config.doctor``).

A check reads the machine and writes nothing, but for temporary files that are removed at once. No detail holds the
value of a variable.
"""

from __future__ import annotations

import logging
import os
import re
import secrets
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from crypto_quant.backend import array_module
from crypto_quant.config.loader import Settings
from crypto_quant.config.schema import join_path
from crypto_quant.errors import ConfigError, CryptoQuantError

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
_LOGGER = logging.getLogger(__name__)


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
    try:
        folder = settings.path("paths.store")
    except ConfigError as error:
        yield Finding("store", "problem", str(error))
        return
    while not folder.exists() and folder != folder.parent:
        folder = folder.parent
    if not folder.exists():
        detail = "no part of the path of paths.store exists, such as a drive that is not there"
        yield Finding("store", "problem", detail)
        return
    try:
        _write_and_remove(folder)
    except OSError as error:
        yield Finding("store", "problem", f"cannot write a file for paths.store: {type(error).__name__}")
    else:
        yield Finding("store", "ok", "paths.store can be written")
    try:
        free = shutil.disk_usage(folder).free
    except OSError as error:
        yield Finding("disk", "warn", f"the free space for paths.store is not known: {type(error).__name__}")
        return
    detail = f"{free // 10**8 / 10} GB free for paths.store"
    if free < MIN_FREE_BYTES:
        yield Finding("disk", "warn", f"{detail}, less than {MIN_FREE_BYTES // 10**9} GB")
    else:
        yield Finding("disk", "ok", detail)


def check_git(settings: Settings) -> Iterator[Finding]:
    """Ask git whether it tracks the configuration file or the ``.env`` beside it."""
    # The two folders may come from somebody else: a program in them is not the git of the user.
    avoid = (Path.cwd(), settings.source.parent)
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
    # What the configuration of the repository could make git run. `ls-files` does run the file monitor; hooks and a
    # pager are out of its reach today (it writes no index, and its output is not a terminal): a second guard.
    safe = ["--no-pager", "-c", "core.fsmonitor=false", "-c", f"core.hooksPath={os.devnull}"]
    command = [program, *safe, "ls-files", "-z", "--", *(magic + name for name in names)]
    try:
        done = _run(command, cwd=settings.source.parent, env=environ, timeout=GIT_TIMEOUT_SECONDS)
    except (OSError, subprocess.SubprocessError) as error:
        yield _no_answer(type(error).__name__)
        return
    if done.returncode:
        # Only this message says that there is no repository; a broken one says something else.
        if b"not a git repository (or any" in done.stderr:
            yield Finding("git", "ok", "not in a git repository")
        else:  # the message of git is not shown: it can hold paths and the name of a user
            yield _no_answer(f"git ended with exit code {done.returncode}")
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


def check_plugins(settings: Settings) -> Iterator[Finding]:
    """Name each provider plugin that cannot be used: its table was not checked."""
    for name, why in settings.unchecked:
        detail = f"{why}; its table is left as it is and is not checked"
        yield Finding(join_path(("providers", name)), "warn", detail)


CHECKS: tuple[Check, ...] = (check_plugins, check_variables, check_compute, check_store, check_git, check_env_rights)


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


def _no_answer(reason: str) -> Finding:
    """Warn that the check for tracked secrets did not run."""
    detail = f"could not be checked ({reason}): run `git status` in the folder of the configuration file"
    return Finding("git", "warn", detail)


def _write_and_remove(folder: Path) -> None:
    """Create one file in a folder, write to it and remove it; an ``OSError`` says why it cannot be done.

    ``tempfile`` is not used: on Windows it tries a folder that refuses again and again, ``TMP_MAX`` times, which is
    2147483647 in Python 3.13.0.
    """
    path = folder / f".crypto-quant-doctor-{secrets.token_hex(8)}.tmp"
    # O_TEMPORARY (Windows): the file goes when it is closed, also when the process is killed.
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_TEMPORARY", 0)
    handle = os.open(path, flags, 0o600)
    try:
        if os.name != "nt":
            path.unlink()  # the name goes at once, so that a killed process leaves nothing
        os.write(handle, b"x")
    finally:
        os.close(handle)


def _run(
    args: Sequence[str], *, cwd: Path, env: Mapping[str, str], timeout: float
) -> subprocess.CompletedProcess[bytes]:
    """Run a program and end it, with every process that it started, when it takes too long.

    The output goes to files, not to pipes: a pipe is read to its end, and a child that outlives a wrapper (as the
    ``git.exe`` of ``Git\\cmd`` is) keeps it open for as long as it runs.
    """
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        process = subprocess.Popen(  # ruff: ignore[subprocess-without-shell-equals-true]
            args, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=err, start_new_session=True
        )
        try:
            process.wait(timeout)
        except BaseException:  # also Ctrl+C
            _end_tree(process)
            raise
        out.seek(0)
        err.seek(0)
        return subprocess.CompletedProcess(args, process.returncode, out.read(), err.read())


def _end_tree(process: subprocess.Popen[bytes]) -> None:
    """End a process and those that it started. Never raises for one that cannot be ended."""
    try:
        if sys.platform == "win32":
            # While the parent lives: taskkill finds the children through it.
            taskkill = Path(os.environ["SYSTEMROOT"], "System32", "taskkill.exe")
            subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true]
                [taskkill, "/T", "/F", "/PID", str(process.pid)],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=GIT_TIMEOUT_SECONDS,
                check=False,
            )
        else:
            os.killpg(process.pid, signal.SIGKILL)  # its own session, so its own group
    except (OSError, KeyError, subprocess.SubprocessError):
        _LOGGER.debug("the processes of %s could not all be ended", process.pid)
    process.kill()
    try:
        process.wait(GIT_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:  # such as one that waits for a network drive
        _LOGGER.debug("process %s did not end", process.pid)


def _trusted_path(avoid: tuple[Path, ...]) -> list[str]:
    """Return the entries of PATH that are full paths of folders other than the ones to avoid.

    An empty or relative entry means the current folder or one below it.
    """
    trusted = []
    for entry in os.environ.get("PATH", "").split(os.pathsep):
        folder = Path(entry.strip('"') if os.name == "nt" else entry)
        if folder.is_absolute() and not _is_avoided(folder, avoid):
            trusted.append(str(folder))
    return trusted


def _find_git(path: list[str], avoid: tuple[Path, ...]) -> str | None:
    """Find git by the full name of each candidate.

    ``shutil.which`` is not used: on Windows it looks in the current folder first and takes a ``git.bat``.
    """
    name = "git.exe" if os.name == "nt" else "git"
    for folder in path:
        candidate = Path(folder, name)
        try:
            # A link in a good folder may point into one to avoid.
            found = (
                candidate.is_file()
                and os.access(candidate, os.X_OK)
                and not _is_avoided(candidate.resolve().parent, avoid)
            )
        except (OSError, RuntimeError):  # a folder that may not be searched, or links that point at each other
            continue
        if found:
            return str(candidate)
    return None


def _is_avoided(folder: Path, avoid: tuple[Path, ...]) -> bool:
    """Say whether a folder is one of those to avoid, however it is written; yes when the system cannot tell.

    The folders themselves are compared: ``\\\\?\\C:\\x`` and ``\\\\localhost\\C$\\x`` are ``C:\\x`` too, and
    ``resolve`` keeps such a spelling.
    """
    try:
        return any(folder.samefile(other) for other in avoid)
    except OSError:
        return True


def _named_variables(table: Mapping[str, Any], parts: tuple[str, ...]) -> Iterator[tuple[str, str]]:
    """Name every key ending in ``_env`` that is used, with the variable it names."""
    if table.get("enabled") is False:
        return
    for key, value in table.items():
        if isinstance(value, Mapping):
            yield from _named_variables(value, (*parts, key))
        elif key.endswith("_env") and value:
            yield join_path((*parts, key)), value

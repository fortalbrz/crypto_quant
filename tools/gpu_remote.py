"""Run the GPU tests, or a GPU benchmark command, of the newest ``crypto_quant`` build on the remote RTX 3090.

Steps: build a fresh wheel (``uv build``), export the locked dependency set (``uv export``, so the ``[tool.uv]`` CUDA
constraints hold), pack the wheel with ``tests/``, ``tools/`` and ``pyproject.toml`` (never ``src/``: the tests
import the installed wheel), copy the bundle over SFTP/SCP, start a generated ``run.sh`` detached on the server (venv
sync, wheel install, CUDA preflight, GPU state, pytest or ``--command``, GPU state), follow its log until it ends, copy
``run.log``, ``results/`` and ``exit_code`` back to ``build/gpu-runs/<run>/`` and exit with the payload's exit code.

``--command CMD`` runs ``bash -c CMD`` in the run directory instead of pytest (``crypto_quant`` is the installed wheel;
write outputs under ``results/``). ``--pause-service NAME`` acts only on a systemd unit that is ``active`` (under the
venv lock and again right before the stop): it proves that ``sudo -n`` may start it (a no-op start of the active unit),
stops it before the payload, waits for the VRAM to be released, and starts it again from the EXIT trap of ``run.sh``
on every exit. A unit that is not active (inactive, failed, activating, …) is left as is: never stopped, never started,
no sudo needed. Either way the payload then runs under a remote limit of ``--timeout`` seconds.

Access is the system OpenSSH client with ``BatchMode=yes``: the host (default ``gpu``, an alias in ``~/.ssh/config``)
must accept a key, never a password. A dropped connection during a long run is followed again from the byte already
received; ``--attach RUN`` follows an earlier run.

Usage::

    uv run python tools/gpu_remote.py                       # pytest -m gpu on the server
    uv run python tools/gpu_remote.py -- -m "gpu and not slow" tests/test_backend.py -x
    uv run python tools/gpu_remote.py --command "python tools/bench.py --device gpu"
    uv run python tools/gpu_remote.py --pause-service llama-server.service \\
        --command "python tools/bench.py --out results/bench.json"
    uv run python tools/gpu_remote.py --root ../crypto-quant-worktrees/m2 --command "crypto-quant --help"  # a worktree
    uv run python tools/gpu_remote.py --attach 20261219-101500-87476b6

Exit codes: the payload's own (pytest: 0 passed, 1 failed, 5 nothing collected, …; ``--command``: CMD's); 21 local
build, 22 transfer, 23 remote setup (venv, install, no CUDA device), 24 run lost (remote process gone without an exit
code, or server out of reach: the message tells which), 25 timeout (local wait, or a paused payload that ran up to its
remote limit), 26 the service could not be paused (``sudo -n`` refused stop or start: the author must add the sudoers
rule that the message prints; the payload did not run; a 26 without that message in ``run.log`` is the payload's own),
143 SIGTERM (``run.sh`` got TERM, or the payload itself got TERM or exited 143). Under ``--pause-service`` a 137 before
the remote limit is a SIGKILL (e.g. the OOM killer) and stays 137.
"""

from __future__ import annotations

import argparse
import datetime as dt
import io
import logging
import math
import re
import shlex
import shutil
import subprocess
import sys
import tarfile
import threading
import time
import xml.etree.ElementTree as ET  # ruff: ignore[suspicious-xml-etree-import] - parses only our own pytest report
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

ROOT = Path(__file__).resolve().parents[1]
LOCAL_RUNS = Path("build/gpu-runs")
DEFAULT_PYTEST_ARGS = ("-m", "gpu")
PAYLOAD_PATHS = ("tests", "tools", "pyproject.toml")  # tests load tools/*.py; never src/

EXIT_BUILD = 21
EXIT_TRANSFER = 22
EXIT_SETUP = 23
EXIT_LOST = 24
EXIT_TIMEOUT = 25
EXIT_SERVICE = 26

SYSTEMCTL = "/usr/bin/systemctl"  # full path: sudoers matches the command literally
# systemd unit characters without ':' (special in sudoers arguments, like , = \); no spaces, quotes, ;, $ or leading -
SERVICE_RE = r"[A-Za-z0-9][A-Za-z0-9@._-]*"
VRAM_WAIT_S = 60  # seconds to wait for the paused service to release VRAM
VRAM_IDLE_MIB = 1024  # used VRAM at or below which the device counts as released
PAUSE_GRACE_S = 600  # extra local wait of a paused run: remote limit, -k 60, restart and GPU after
STABLE_S = 60  # a connection that lasted this long, or gave output, ends a row of drops
TERM_GRACE_S = 10  # seconds the payload's process group has after TERM before run.sh sends it KILL

_SSH_OPTIONS = (
    "-o",
    "BatchMode=yes",
    "-o",
    "ConnectTimeout=20",
    "-o",
    "ServerAliveInterval=30",
    "-o",
    "ServerAliveCountMax=4",
)
_FINISHED = 0  # follow script: exit_code file present
_VANISHED = 99  # follow script: remote process gone without an exit_code file

log = logging.getLogger("gpu_remote")


class ToolError(Exception):
    """A step of the tool failed; ``code`` is the process exit code to return."""

    def __init__(self, message: str, code: int) -> None:
        super().__init__(message)
        self.code = code


# ---------------------------------------------------------------- pure parts (tested without a server) ----


def pytest_args(user_args: Sequence[str], junit: str = "results/junit.xml") -> list[str]:
    """Pytest arguments for the remote run.

    Args:
        user_args: Arguments given after ``--``; empty means :data:`DEFAULT_PYTEST_ARGS`.
        junit: Path of the JUnit XML report, relative to the run directory.

    Returns:
        The argument list: ``--no-cov`` unless a ``--cov…`` option is given (a partial run cannot meet the 90 %
        gate of ``addopts``), then the user's arguments, then ``--junitxml``.
    """
    args = list(user_args) or list(DEFAULT_PYTEST_ARGS)
    prefix = [] if any(a.startswith("--cov") for a in args) else ["--no-cov"]
    return [*prefix, *args, f"--junitxml={junit}"]


def service_name(text: str) -> str:
    """``argparse`` type of ``--pause-service``: a systemd unit name, used verbatim in ``run.sh`` and in sudoers.

    Args:
        text: The value given on the command line.

    Returns:
        ``text`` unchanged.

    Raises:
        argparse.ArgumentTypeError: If ``text`` is not a unit name (spaces, quotes, ``;``, ``$``, a leading ``-``…).
    """
    if re.fullmatch(SERVICE_RE, text) is None:
        msg = f"not a systemd unit name: {text!r}"
        raise argparse.ArgumentTypeError(msg)
    return text


def sudoers_rule(service: str) -> str:
    """The sudoers line the author adds so that ``sudo -n`` may stop and start ``service``.

    Args:
        service: The unit name (validated by :func:`service_name`).

    Returns:
        The rule for a placeholder ``<user>``: the real user name never goes into the repository or a message.
    """
    return f"<user> ALL=(root) NOPASSWD: {SYSTEMCTL} stop {service}, {SYSTEMCTL} start {service}"


REFUSED_PREFIX = "sudo -n cannot run systemctl stop/start "  # starts every refusal line run.sh prints


def pause_refused_message(service: str) -> str:
    """What ``run.sh`` prints when ``sudo -n`` may not stop or start ``service`` (exit :data:`EXIT_SERVICE`)."""
    return (
        f"{REFUSED_PREFIX}{service}: ask the author to add, with "
        f'"sudo visudo -f /etc/sudoers.d/gpu-remote": {sudoers_rule(service)}'
    )


def service_refused(run_log: str) -> bool:
    """Whether ``run.sh`` refused to pause a service: a line of ``run_log`` starts with :data:`REFUSED_PREFIX`.

    Every exit :data:`EXIT_SERVICE` of ``run.sh`` itself prints :func:`pause_refused_message` on a line of its own,
    before the payload starts; a payload that exits 26 prints no such line (a quote of it, e.g. in a pytest failure
    diff, does not start the line).

    Args:
        run_log: Content of ``run.log``.

    Returns:
        ``True`` if the refusal line is there.
    """
    return any(line.startswith(REFUSED_PREFIX) for line in run_log.splitlines())


_EXIT_MEANINGS = {
    0: "success (pytest: all selected tests passed; --command: the command succeeded)",
    1: "pytest: some tests failed; --command: the command failed",
    2: "pytest interrupted or bad usage (collection errors); --command: the command's usage error",
    5: "pytest collected no tests",
    EXIT_BUILD: "local build or export failed",
    EXIT_TRANSFER: "transfer or SSH failed",
    EXIT_SETUP: "remote setup failed (uv, venv, install, import, no CUDA device), see run.log",
    EXIT_LOST: "run lost: the remote process is gone without an exit code, or the server is out of reach",
    EXIT_TIMEOUT: "timeout: local wait expired, or the remote limit of a --pause-service run",
    EXIT_SERVICE: "service not paused (sudo -n refused stop or start: add the sudoers rule); tests or command not run",
    124: "GNU timeout expired inside the command (its own limit)",
    130: "interrupted (Ctrl-C or SIGINT)",
    137: "killed by SIGKILL (e.g. the kernel OOM killer), see run.log",
    143: "terminated by SIGTERM (run.sh got TERM and killed what it ran first, or what it ran got TERM itself or "
    "exited 143), see run.log",
}


def exit_meaning(code: int, *, run_log: str | None = None) -> str:
    """One-line meaning of an exit code of the tool.

    Args:
        code: The exit code.
        run_log: Content of the run's ``run.log`` when it was fetched: a 26 without the refusal line
            (:func:`service_refused`) is the payload's own.

    Returns:
        The meaning of a code the tool or pytest defines, else ``"exit code N of the payload"``.
    """
    if code == EXIT_SERVICE and run_log is not None and not service_refused(run_log):
        return f"exit code {code} of the payload"
    return _EXIT_MEANINGS.get(code, f"exit code {code} of the payload")


def local_timeout(timeout: float, *, paused: bool) -> float:
    """Seconds the client follows the log.

    Args:
        timeout: ``--timeout`` (also the remote limit of a paused payload).
        paused: Whether the run pauses a service.

    Returns:
        ``timeout`` plus :data:`PAUSE_GRACE_S` when paused, so the client still sees the remote limit expire, the
        restart and ``exit_code``; else ``timeout``.
    """
    return timeout + PAUSE_GRACE_S if paused else timeout


def _on_exit(service: str | None) -> str:
    restart = ""
    if service is not None:
        n = service
        restart = f"""    if [ "$PAUSED" = 1 ]; then
        step "restarting {n}"
        sudo -n {SYSTEMCTL} start {n} || echo "restart of {n} FAILED: run sudo -n systemctl start {n} on the server"
        STATE="$(systemctl is-active {n})"
        echo "{n} after restart: $STATE"
        echo "{n} $STATE" > service
    fi
"""
    return f"""on_exit() {{
    rc=$?
    trap '' TERM INT
{restart}    echo "$rc" > exit_code.tmp; mv -f exit_code.tmp exit_code
}}
"""


def _permission_check(service: str) -> str:
    # Fast exit when no rule exists at all, only for a unit that is active (a unit left as is needs no sudo). Not a
    # guarantee: with sudoers' default listpw=any, `sudo -n -l CMD` passes for every permitted command once the user
    # has any NOPASSWD entry; `_start_probe` proves the start. A wrong reading here (before the lock) is safe: the
    # probe and the stop decide under the lock.
    n = service
    return f"""step "sudo permissions for {n}"
if [ "$(systemctl is-active {n})" = active ]; then
    sudo -n -l {SYSTEMCTL} stop {n} >/dev/null 2>&1 \\
        && sudo -n -l {SYSTEMCTL} start {n} >/dev/null 2>&1 \\
        || {{ echo {shlex.quote(pause_refused_message(n))}; exit {EXIT_SERVICE}; }}
else
    echo "{n} is not active: no sudo needed"
fi
"""


def _start_probe(service: str) -> str:
    # Under the venv lock (no other run of the tool is mid-pause), before anything is stopped: a `start` of an active
    # unit is a no-op that proves the restart needs no password. A unit that is not active is never started or
    # stopped by the run (the author may keep it stopped on purpose).
    n = service
    return f"""step "sudo -n start of {n} (no-op on the active unit)"
BEFORE="$(systemctl is-active {n})"
if [ "$BEFORE" = active ]; then
    sudo -n {SYSTEMCTL} start {n} || {{ echo {shlex.quote(pause_refused_message(n))}; exit {EXIT_SERVICE}; }}
    echo "sudo -n systemctl start {n}: allowed"
else
    echo "{n} is ${{BEFORE:-unknown}}: start not probed (this run neither stops nor starts it)"
fi
"""


def _pause(service: str, wait_s: int) -> str:
    # Stop only a unit that was active under the lock (its restart proven by `_start_probe`) and still is: setup may
    # take minutes, and the author may stop or start the unit by hand meanwhile. PAUSED=1 right before the stop, so
    # the EXIT trap starts again only a unit this run stopped.
    n = service
    refused = shlex.quote(pause_refused_message(n))
    return f"""step "pausing {n}"
NOW="$(systemctl is-active {n})"
if [ "$BEFORE" = active ] && [ "$NOW" = active ]; then
    echo "{n} before stop: $NOW"
    PAUSED=1
    sudo -n {SYSTEMCTL} stop {n} || {{ echo "systemctl stop {n} failed"; echo {refused}; exit {EXIT_SERVICE}; }}
    echo "{n} after stop: $(systemctl is-active {n})"
    step "waiting for VRAM release (up to {wait_s} s)"
    vram_used() {{
        nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits 2>/dev/null | head -n1 | tr -d ' '
    }}
    WAITED=0
    USED="$(vram_used)"
    echo "VRAM used: ${{USED}} MiB"
    while :; do
        case "$USED" in ''|*[!0-9]*) echo "VRAM use unreadable ('$USED'); going on"; break;; esac
        if [ "$USED" -le {VRAM_IDLE_MIB} ]; then echo "VRAM released: $USED MiB used after $WAITED s"; break; fi
        if [ "$WAITED" -ge {wait_s} ]; then echo "VRAM still $USED MiB used after $WAITED s; going on"; break; fi
        sleep 1; WAITED=$((WAITED + 1)); USED="$(vram_used)"
        if [ $((WAITED % 5)) -eq 0 ]; then echo "VRAM used: $USED MiB after $WAITED s"; fi
    done
else
    echo "service {n} was ${{NOW:-unknown}}; left as is"
    if [ "$BEFORE" != active ] && [ "$NOW" = active ]; then
        echo "({n} was ${{BEFORE:-unknown}} under the lock: its restart is not proven, so it is not stopped)"
    fi
fi
"""


def _gpu_state(label: str) -> str:
    return f"""step "GPU {label}"
nvidia-smi --query-gpu=name,driver_version,memory.used,memory.total --format=csv,noheader || echo "nvidia-smi failed"
nvidia-smi || echo "nvidia-smi failed"
"""


def run_script(
    *,
    venv: str,
    python: str,
    pytest_argv: Sequence[str] = (),
    command: str | None = None,
    service: str | None = None,
    payload_timeout: float | None = None,
    vram_wait_s: int = VRAM_WAIT_S,
    term_grace_s: int = TERM_GRACE_S,
) -> str:
    """The ``run.sh`` executed on the server inside the run directory.

    Args:
        venv: Absolute path of the persistent remote virtual environment.
        python: Python version of the venv (``uv venv --python``).
        pytest_argv: Arguments passed to ``python -m pytest`` (the payload unless ``command`` is given).
        command: Shell command run with ``bash -c`` instead of pytest (``--command``).
        service: systemd unit stopped before the payload and started again by the EXIT trap (``--pause-service``),
            already validated by :func:`service_name`; only if it is ``active`` under the lock and at the stop,
            otherwise left as is (logged ``service NAME was STATE; left as is``).
        payload_timeout: Remote limit of the payload in seconds (``timeout -k 60``, rounded up); required with
            ``service``, ignored without it.
        vram_wait_s: Most seconds to wait for the VRAM release after the stop (tests shorten it).
        term_grace_s: Seconds the payload's process group has after TERM (``run.sh`` got TERM or INT, or a paused
            payload ended 124/137) before it gets KILL (tests shorten it).

    Returns:
        The bash script (LF line endings). It writes ``pid`` at start and ``exit_code`` last, from its only EXIT trap;
        setup failures exit with :data:`EXIT_SETUP`, a refused pause (``sudo -n -l``, the no-op start probe of the
        active unit after ``flock 9``, or the stop) with :data:`EXIT_SERVICE`, a paused payload that ran up to its
        remote limit with :data:`EXIT_TIMEOUT` (an earlier 124 or 137 keeps its code), otherwise with the payload's
        exit code.

    Raises:
        ValueError: If both ``pytest_argv`` and ``command`` are given, or ``service`` without a finite positive
            ``payload_timeout`` (the service must not stay down without bound).
    """
    if pytest_argv and command is not None:
        msg = "give pytest arguments or a command, not both"
        raise ValueError(msg)
    if service is not None and not (
        payload_timeout is not None and math.isfinite(payload_timeout) and payload_timeout > 0
    ):
        msg = f"service={service!r} needs a finite payload_timeout > 0, got {payload_timeout!r}"
        raise ValueError(msg)
    v, py, s = shlex.quote(venv), shlex.quote(python), EXIT_SETUP
    if command is not None:
        label, payload = "command " + command, "bash -c " + shlex.quote(command)
    else:
        pytest_cmd = shlex.join(pytest_argv)
        label, payload = "pytest " + pytest_cmd, f'"$VENV/bin/python" -m pytest {pytest_cmd}'
    limit = started = remote_limit = ""
    if service is not None and payload_timeout is not None:  # the service must not stay down without bound
        seconds = math.ceil(payload_timeout)
        limit = f"timeout -k 60 {seconds} "
        started = "T0=$SECONDS\n"
        # 124/137 are the limit only if the payload ran that long; an earlier 137 is a SIGKILL (e.g. the OOM killer,
        # which GNU timeout re-raises) and keeps its code.
        # GNU timeout ends with its own child, so a grandchild that ignores TERM would outlive it: stop the group.
        remote_limit = f"""case "$rc" in 124|137)
    ELAPSED=$((SECONDS - T0))
    [ -n "$SETSID" ] && stop_payload "$PAYLOAD_GROUP"
    if [ "$ELAPSED" -ge {seconds} ]; then
        echo "payload stopped at the remote limit of {seconds} s"; rc={EXIT_TIMEOUT}
    elif [ "$rc" = 137 ]; then
        echo "payload killed by SIGKILL after $ELAPSED s, before the remote limit (e.g. the OOM killer)"
    fi;;
esac
"""
    paused_init = "PAUSED=0\n" if service is not None else ""
    check = _permission_check(service) if service is not None else ""
    probe = _start_probe(service) if service is not None else ""
    pause = _pause(service, vram_wait_s) if service is not None else ""
    return f"""#!/usr/bin/env bash
# Generated by tools/gpu_remote.py; runs inside its run directory.
set -u
cd "$(dirname "$0")"
echo $$ > pid
{paused_init}PAYLOAD_PID=
SETSID=
{_on_exit(service)}trap on_exit EXIT
# The payload leads its own process group (setsid), so TERM reaches its children too (`bash -c CMD` forks python);
# what is still running {term_grace_s} s later gets KILL. Without setsid (Git Bash) only the payload's pid is signalled.
stop_payload() {{
    if [ -n "$SETSID" ]; then TARGET="-$1"; else TARGET="$1"; fi
    kill -0 -- "$TARGET" 2>/dev/null || return 0
    echo "stopping the payload: TERM to ${{SETSID:+process group }}$1"
    kill -TERM -- "$TARGET" 2>/dev/null
    TICKS=0
    while kill -0 -- "$TARGET" 2>/dev/null; do
        if [ "$TICKS" -ge {term_grace_s * 10} ]; then
            echo "payload still running {term_grace_s} s after TERM: sending KILL"
            kill -KILL -- "$TARGET" 2>/dev/null
            break
        fi
        sleep 0.1; TICKS=$((TICKS + 1))
    done
    wait "$1" 2>/dev/null
}}
on_signal() {{ trap '' TERM INT; [ -n "$PAYLOAD_PID" ] && stop_payload "$PAYLOAD_PID"; exit "$1"; }}
trap 'on_signal 143' TERM
trap 'on_signal 130' INT
export PYTHONUNBUFFERED=1 PATH="$HOME/.local/bin:$PATH"
UV="$(command -v uv)" || {{ echo "uv not found on the server"; exit {s}; }}
VENV={v}
step() {{ echo; echo "== $(date '+%F %T') $*"; }}
{check}step "host $(hostname); waiting for the venv lock"
mkdir -p "$(dirname "$VENV")" results
exec 9>"$VENV.lock"
flock 9
{probe}nvidia-smi || echo "nvidia-smi failed"
step "venv $VENV (Python {py})"
HAVE="$("$VENV/bin/python" -c 'import sys; print("%d.%d" % sys.version_info[:2])' 2>/dev/null)"
if [ "$HAVE" != {py} ]; then
    "$UV" venv --clear --python {py} "$VENV" || exit {s}
fi
step "locked dependencies (uv export)"
"$UV" pip sync --python "$VENV/bin/python" requirements.txt || exit {s}
step "crypto_quant wheel $(ls dist/*.whl)"
"$UV" pip install --python "$VENV/bin/python" --no-deps --reinstall dist/*.whl || exit {s}
"$VENV/bin/python" -c "import crypto_quant; print('crypto_quant imported from', crypto_quant.__file__)" || exit {s}
step "CUDA preflight"
"$VENV/bin/python" -c "import cupy; n = cupy.cuda.runtime.getDeviceCount(); print('CUDA devices:', n); assert n > 0" \\
    || exit {s}
{pause}{_gpu_state("before")}export VIRTUAL_ENV="$VENV" PATH="$VENV/bin:$PATH"
CHROME="$(dirname "$VENV")/chrome/chrome-wrap.sh"  # optional: a Chrome that starts without a desktop
if [ -x "$CHROME" ]; then export BROWSER_PATH="${{BROWSER_PATH:-$CHROME}}"; fi
step {shlex.quote(label)}
# A background job of a shell without job control is never a group leader, so setsid does not fork: $! is the group.
if command -v setsid >/dev/null 2>&1; then SETSID=setsid; else echo "no setsid: TERM reaches only the payload's pid"; fi
{started}$SETSID {limit}{payload} &
PAYLOAD_PID=$!; PAYLOAD_GROUP=$PAYLOAD_PID
wait "$PAYLOAD_PID"; rc=$?; PAYLOAD_PID=
{remote_limit}# Children that the payload left in the background hold the venv lock (fd 9) and the GPU: stop them.
[ -n "$SETSID" ] && stop_payload "$PAYLOAD_GROUP"
{_gpu_state("after")}exit "$rc"
"""


def launch_script(args: argparse.Namespace, *, venv: str) -> str:
    """The ``run.sh`` of a new run for the parsed command line.

    Args:
        args: Result of :func:`_parse` (not an ``--attach`` run).
        venv: Absolute path of the remote virtual environment.

    Returns:
        :func:`run_script` for ``--command`` or the pytest arguments; with ``--pause-service`` the payload's remote
        limit is ``--timeout``.
    """
    return run_script(
        venv=venv,
        python=args.python,
        pytest_argv=() if args.command is not None else pytest_args(args.pytest_args),
        command=args.command,
        service=args.pause_service,
        payload_timeout=args.timeout if args.pause_service is not None else None,
    )


def follow_script(run_dir: str, offset: int) -> str:
    """Remote shell command that streams ``run.log`` from byte ``offset`` until the run ends.

    Args:
        run_dir: Remote run directory.
        offset: Bytes of the log already received.

    Returns:
        The command; it exits 0 once ``exit_code`` exists and 99 if the run's process is gone without one. The ``cd``
        is a statement of its own: ``cd … && tail … &`` would background the whole list, so ``$!`` would not be
        ``tail`` and the wait loop would run in the wrong directory.
    """
    return (
        f"cd {shlex.quote(run_dir)} || exit {EXIT_LOST}; "
        f"tail -c +{offset + 1} -F run.log 2>/dev/null & T=$!; "
        'while [ ! -e exit_code ] && { [ ! -e pid ] || kill -0 "$(cat pid)" 2>/dev/null; }; do sleep 1; done; '
        "sleep 2; kill $T 2>/dev/null; wait $T 2>/dev/null; "
        f"if [ -e exit_code ]; then exit {_FINISHED}; else exit {_VANISHED}; fi"
    )


class Stream(Protocol):
    """The part of :class:`subprocess.Popen` that :func:`follow` uses."""

    stdout: io.BufferedIOBase | None

    def wait(self) -> int:
        """Wait for the process and return its exit code."""
        ...

    def kill(self) -> None:
        """Kill the process."""
        ...


def follow(
    open_stream: Callable[[int], Stream],
    sink: Callable[[bytes], None],
    *,
    timeout: float,
    retries: int = 30,
    pause: float = 10.0,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> str:
    """Stream the remote log into ``sink`` until the run ends, reconnecting from the received offset.

    Args:
        open_stream: Opens the follow command for a byte offset (see :func:`follow_script`).
        sink: Receives every chunk of the log, in order, exactly once.
        timeout: Seconds to wait in total.
        retries: Drops allowed in a row; a connection that gave output or lasted :data:`STABLE_S` starts a new row.
        pause: Seconds between reconnections.
        clock: Monotonic clock (tests replace it).
        sleep: Sleep function (tests replace it).

    Returns:
        ``"finished"``, ``"vanished"`` (process gone without an exit code), ``"timeout"`` or ``"lost"`` (retries
        exhausted: the server is out of reach, and the run may still be going).
    """
    deadline = clock() + timeout
    offset, failures = 0, 0
    while True:
        remaining = deadline - clock()
        if remaining <= 0:
            return "timeout"
        received = offset
        proc = open_stream(offset)
        watchdog = threading.Timer(remaining, proc.kill)
        watchdog.start()
        try:
            stdout = proc.stdout
            while stdout is not None and (chunk := stdout.read1(65536)):
                sink(chunk)
                offset += len(chunk)
            code = proc.wait()
        finally:
            watchdog.cancel()
        if code == _FINISHED:
            return "finished"
        if code == _VANISHED:
            return "vanished"
        now = clock()
        if now >= deadline:
            return "timeout"
        if offset > received or now - (deadline - remaining) >= STABLE_S:
            failures = 0
        failures += 1
        if failures > retries:
            return "lost"
        log.warning("connection dropped (exit %s) at byte %d; reconnecting (%d/%d)", code, offset, failures, retries)
        sleep(pause)


@dataclass(frozen=True)
class Summary:
    """Counts of a JUnit report."""

    tests: int = 0
    failures: int = 0
    errors: int = 0
    skipped: int = 0
    seconds: float = 0.0
    failed: tuple[str, ...] = field(default_factory=tuple)

    def line(self) -> str:
        """One-line description of the counts."""
        passed = self.tests - self.failures - self.errors - self.skipped
        return (
            f"{self.tests} tests: {passed} passed, {self.failures} failed, {self.errors} errors, "
            f"{self.skipped} skipped in {self.seconds:.1f} s"
        )


def junit_summary(xml_text: str) -> Summary:
    """Summarise a pytest JUnit XML report.

    Args:
        xml_text: Content of the report.

    Returns:
        The totals over every ``testsuite`` and the ids (``class::name``) of the failed or erroring test cases.
    """
    root = ET.fromstring(xml_text)  # ruff: ignore[suspicious-xml-element-tree-usage] - our own pytest report, fetched from our own server
    suites = [root] if root.tag == "testsuite" else root.findall("testsuite")
    total = {"tests": 0, "failures": 0, "errors": 0, "skipped": 0}
    seconds = 0.0
    failed: list[str] = []
    for suite in suites:
        for key in total:
            total[key] += int(suite.get(key, "0"))
        seconds += float(suite.get("time", "0"))
        for case in suite.iter("testcase"):
            if case.find("failure") is not None or case.find("error") is not None:
                failed.append("::".join(filter(None, (case.get("classname"), case.get("name")))))
    return Summary(**total, seconds=seconds, failed=tuple(failed))


def payload_files(root: Path, paths: Sequence[str], git: Callable[[Sequence[str]], str]) -> list[Path]:
    """Files to send: tracked or untracked-but-not-ignored files under ``paths``, as they are in the working tree.

    Args:
        root: Repository root.
        paths: Repository-relative files or directories.
        git: Runs ``git`` with the given arguments in ``root`` and returns its standard output.

    Returns:
        Sorted repository-relative paths that exist (deleted tracked files are left out), without ``__pycache__``.
    """
    # -z: without it git quotes a name with an accent, and the quoted name is no file
    listed = git(["ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", *paths]).split("\0")
    files = {Path(p) for p in listed if p and "__pycache__" not in p}
    return sorted(p for p in files if (root / p).is_file())


def included_files(root: Path, include: Sequence[str], git: Callable[[Sequence[str]], str]) -> list[Path]:
    """Files of the ``--include`` paths; a path that would send nothing stops the launch.

    Args:
        root: Repository root.
        include: Repository-relative files or directories.
        git: As in :func:`payload_files`.

    Returns:
        Repository-relative files, sorted within each path.

    Raises:
        ToolError: If a path does not exist or has only files ignored by git, with :data:`EXIT_BUILD`.
    """
    out: list[Path] = []
    for path in include:
        files = payload_files(root, [path], git)
        if not files:
            why = "has only files ignored by git, which are never sent" if (root / path).exists() else "does not exist"
            raise ToolError(f"--include {path}: {why} (root {root})", EXIT_BUILD)
        out += files
    return out


def prune_script(keep: int) -> str:
    """Shell command that deletes the oldest runs of the current directory, never one that is still going.

    Args:
        keep: Runs left, the one about to be created included; the runs still going come on top of it.

    Returns:
        The command. A run is still going while it has no ``exit_code`` and the process of its ``pid`` is alive
        (a run that waits for the venv lock too).
    """
    return (
        f"ls -1dt */ 2>/dev/null | tail -n +{max(keep, 1)} | while IFS= read -r d; do "
        'if [ ! -e "$d/exit_code" ] && [ -s "$d/pid" ] && kill -0 "$(cat "$d/pid")" 2>/dev/null; then continue; fi; '
        'rm -rf -- "$d"; done'
    )


def make_bundle(
    target: Path,
    *,
    root: Path,
    files: Sequence[Path],
    wheel: Path,
    requirements: str,
    script: str,
) -> None:
    """Write the ``.tar.gz`` sent to the server.

    Args:
        target: Path of the archive to write.
        root: Repository root the ``files`` are relative to.
        files: Repository-relative files (tests, ``pyproject.toml``, extras).
        wheel: The built wheel, stored as ``dist/<name>``.
        requirements: Content of ``requirements.txt`` (the locked dependencies).
        script: Content of ``run.sh``.
    """
    with tarfile.open(target, "w:gz") as tar:
        for rel in files:
            tar.add(root / rel, arcname=rel.as_posix(), recursive=False)
        tar.add(wheel, arcname=f"dist/{wheel.name}")
        for name, text, mode in (("requirements.txt", requirements, 0o644), ("run.sh", script, 0o755)):
            data = text.replace("\r\n", "\n").encode()
            info = tarfile.TarInfo(name)
            info.size, info.mode, info.mtime = len(data), mode, int(time.time())
            tar.addfile(info, io.BytesIO(data))


# ---------------------------------------------------------------- side effects ----


def _exe(name: str) -> str:
    path = shutil.which(name)
    if path is None:
        raise ToolError(f"{name} not found on PATH", EXIT_BUILD if name in {"uv", "git"} else EXIT_TRANSFER)
    return path


def _run(argv: Sequence[str], *, code: int, cwd: Path | None = None) -> str:
    """Run a local command in ``cwd`` (default :data:`ROOT`), return its stdout; a failure raises :class:`ToolError`."""
    log.debug("$ %s", shlex.join(argv))
    proc = subprocess.run(argv, cwd=cwd or ROOT, capture_output=True, encoding="utf-8", errors="replace", check=False)  # ruff: ignore[subprocess-without-shell-equals-true] - argv list, no shell
    if proc.returncode != 0:
        raise ToolError(f"{shlex.join(argv)} failed ({proc.returncode}):\n{proc.stderr}{proc.stdout}", code)
    return proc.stdout


@dataclass(frozen=True)
class Remote:
    """The server, through the system OpenSSH client."""

    host: str

    def ssh(self, command: str, *, code: int = EXIT_TRANSFER) -> str:
        """Run a shell command on the server and return its stdout."""
        return _run([_exe("ssh"), *_SSH_OPTIONS, self.host, command], code=code)

    def stream(self, command: str) -> subprocess.Popen[bytes]:
        """Start a shell command on the server with its stdout as a byte pipe."""
        argv = [_exe("ssh"), *_SSH_OPTIONS, self.host, command]
        return subprocess.Popen(argv, stdout=subprocess.PIPE, stdin=subprocess.DEVNULL)  # ruff: ignore[subprocess-without-shell-equals-true] - argv list

    def put(self, local: Path, remote: str) -> None:
        """Copy a local file to the server (SFTP protocol)."""
        _run([_exe("scp"), "-q", *_SSH_OPTIONS, str(local), f"{self.host}:{remote}"], code=EXIT_TRANSFER)

    def get(self, remote: str, local: Path, *, quiet: bool = False) -> bool:
        """Copy a remote file or directory back; ``False`` if missing or the copy fails (``quiet``: no warning)."""
        try:
            _run([_exe("scp"), "-q", "-r", *_SSH_OPTIONS, f"{self.host}:{remote}", str(local)], code=EXIT_TRANSFER)
        except ToolError as exc:
            if not quiet:
                log.warning("could not fetch %s: %s", remote, str(exc).strip().splitlines()[-1])
            return False
        return True


def _git(argv: Sequence[str], root: Path) -> str:
    return _run([_exe("git"), *argv], code=EXIT_BUILD, cwd=root)


def _run_id(root: Path) -> str:
    sha = _git(["rev-parse", "--short", "HEAD"], root).strip()
    dirty = "-dirty" if _git(["status", "--porcelain", "--untracked-files=no"], root).strip() else ""
    return f"{dt.datetime.now():%Y%m%d-%H%M%S}-{sha}{dirty}"


def _build_wheel(out_dir: Path, root: Path) -> Path:
    log.info("building the wheel into %s", out_dir)
    _run([_exe("uv"), "build", "--wheel", "--out-dir", str(out_dir)], code=EXIT_BUILD, cwd=root)
    wheels = sorted(out_dir.glob("*.whl"))  # any name: the distribution and import names differ
    if len(wheels) != 1:
        raise ToolError(f"expected one wheel in {out_dir}, found {[w.name for w in wheels]}", EXIT_BUILD)
    return wheels[0]


def _requirements(root: Path) -> str:
    argv = [_exe("uv"), "export", "--frozen", "--all-extras", "--no-emit-project", "--no-hashes", "--quiet"]
    return _run(argv, code=EXIT_BUILD, cwd=root)


def _launch(remote: Remote, args: argparse.Namespace, run_id: str, local_dir: Path) -> str:
    """Build, pack, send and start a run; return its remote directory."""
    root = args.root

    def git(argv: Sequence[str]) -> str:
        return _git(argv, root)

    files = sorted({*payload_files(root, PAYLOAD_PATHS, git), *included_files(root, args.include, git)})
    wheel = Path(args.wheel).resolve() if args.wheel else _build_wheel(local_dir / "dist", root)
    base = (
        args.remote_dir if args.remote_dir.startswith("/") else f"{remote.ssh('echo $HOME').strip()}/{args.remote_dir}"
    )
    run_dir = f"{base}/runs/{run_id}"
    script = launch_script(args, venv=f"{base}/venv")
    bundle = local_dir / "bundle.tar.gz"
    make_bundle(bundle, root=root, files=files, wheel=wheel, requirements=_requirements(root), script=script)
    log.info("bundle: %s, %d files, %.1f MB", wheel.name, len(files), bundle.stat().st_size / 1e6)
    remote.ssh(
        f"mkdir -p {shlex.quote(base)}/runs && cd {shlex.quote(base)}/runs && "
        f"{{ {prune_script(args.keep)}; }} && mkdir -p {shlex.quote(run_id)}",
    )
    log.info("sending to %s:%s", remote.host, run_dir)
    remote.put(bundle, f"{run_dir}/bundle.tar.gz")
    q = shlex.quote(run_dir)
    remote.ssh(
        f"cd {q} && tar xzf bundle.tar.gz && rm bundle.tar.gz && "
        "(setsid nohup bash run.sh > run.log 2>&1 < /dev/null &)",
    )
    return run_dir


def _resolve_run_dir(remote: Remote, args: argparse.Namespace) -> str:
    base = args.remote_dir if args.remote_dir.startswith("/") else f"$HOME/{args.remote_dir}"
    run_dir = remote.ssh(f"cd {base}/runs/{shlex.quote(args.attach)} && pwd").strip()
    if not run_dir:
        raise ToolError(f"run {args.attach} not found on {remote.host}", EXIT_TRANSFER)
    return run_dir


def _collect(remote: Remote, run_dir: str, local_dir: Path, outcome: str) -> int:
    """Fetch the log, results and exit code; print the summary; return the exit code of the tool."""
    for name in ("run.log", "exit_code", "results"):
        remote.get(f"{run_dir}/{name}", local_dir)
    log.info("full output in %s", local_dir / "run.log")
    if remote.get(f"{run_dir}/service", local_dir, quiet=True):  # only a --pause-service run writes it
        name, _, state = (local_dir / "service").read_text(encoding="utf-8").strip().partition(" ")
        if state == "active":
            log.info("service %s restarted: %s", name, state)
        else:
            log.error(
                "service %s is %s after the run; start it again: ssh %s sudo -n systemctl start %s",
                name,
                state or "unknown",
                remote.host,
                name,
            )
    junit = local_dir / "results" / "junit.xml"
    if junit.is_file():
        summary = junit_summary(junit.read_text(encoding="utf-8"))
        log.info("%s", summary.line())
        for test in summary.failed:
            log.info("  FAILED %s", test)
    if outcome == "timeout":
        log.error(
            "timeout: the run goes on at %s:%s (follow it with --attach %s)", remote.host, run_dir, local_dir.name
        )
        return EXIT_TIMEOUT
    if outcome == "lost":
        log.error("the server is out of reach; the run may still be going (follow it with --attach %s)", local_dir.name)
        return EXIT_LOST
    exit_file = local_dir / "exit_code"
    if outcome != "finished" or not exit_file.is_file():
        log.error("the run ended without an exit code (%s)", outcome)
        return EXIT_LOST
    code = int(exit_file.read_text(encoding="utf-8").strip() or EXIT_LOST)
    run_log = local_dir / "run.log"
    text = run_log.read_text(encoding="utf-8", errors="replace") if run_log.is_file() else None
    log.info("remote exit code %d: %s", code, exit_meaning(code, run_log=text))
    if code == EXIT_SERVICE and text is not None and service_refused(text):
        for line in text.splitlines():
            if line.startswith(REFUSED_PREFIX):
                log.error("%s", line.strip())
    return code


def _parse(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="gpu_remote",
        description="Build crypto_quant, run its GPU tests on the remote server, return the full output.",
        epilog="Arguments after -- go to pytest (default: -m gpu); --command runs a shell command instead.",
    )
    parser.add_argument("--host", default="gpu", help="SSH host or alias with key login (default: gpu)")
    parser.add_argument("--python", default="3.12", help="Python version of the remote venv (default: 3.12)")
    parser.add_argument("--remote-dir", default="crypto-quant-gpu", help="remote base directory, relative to $HOME")
    parser.add_argument(
        "--root", type=Path, metavar="DIR", help="checkout to build and send, e.g. a worktree (default: the tool's own)"
    )
    parser.add_argument(
        "--include",
        action="append",
        default=[],
        metavar="PATH",
        help="extra repo path to send (not a path ignored by git)",
    )
    parser.add_argument("--wheel", help="send this wheel instead of building one")
    parser.add_argument("--timeout", type=float, default=4 * 3600, help="seconds to wait for the run (default 4 h)")
    parser.add_argument(
        "--keep",
        type=int,
        default=10,
        help="remote runs kept, this one included; a run still going is never removed (default 10)",
    )
    parser.add_argument("--attach", metavar="RUN", help="follow an earlier run instead of starting one")
    parser.add_argument(
        "--command",
        metavar="CMD",
        help="run CMD with bash in the run directory instead of pytest (write --command=-x for a CMD starting with -)",
    )
    parser.add_argument(
        "--pause-service",
        metavar="NAME",
        type=service_name,
        help="if this systemd unit is active, stop it before the payload and start it again at exit (needs a sudoers "
        "rule); a unit that is not active is left as is",
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="log every command")
    argv = list(argv)
    split = argv.index("--") if "--" in argv else len(argv)
    args = parser.parse_args(argv[:split])
    args.pytest_args = argv[split + 1 :]
    args.root = (args.root or ROOT).resolve()
    if args.root != ROOT and not (args.root / "pyproject.toml").is_file():
        parser.error(f"--root {args.root} has no pyproject.toml")
    if not (math.isfinite(args.timeout) and args.timeout > 0):
        parser.error(f"--timeout must be a finite number of seconds > 0, got {args.timeout}")
    if args.command is not None and split < len(argv):  # a bare `--` too: it starts a (here empty) pytest list
        parser.error("--command and pytest arguments after -- are mutually exclusive")
    if args.command is not None and not args.command.strip():
        parser.error("--command needs a non-empty command")
    if args.attach and (args.command is not None or args.pause_service):
        parser.error("--attach follows an earlier run; it takes neither --command nor --pause-service")
    return args


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point; returns the exit code (see the module docstring)."""
    args = _parse(sys.argv[1:] if argv is None else argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO, format="gpu_remote: %(message)s")
    remote = Remote(args.host)
    try:
        run_id = args.attach or _run_id(args.root)
        local_dir = args.root / LOCAL_RUNS / run_id
        local_dir.mkdir(parents=True, exist_ok=True)
        run_dir = _resolve_run_dir(remote, args) if args.attach else _launch(remote, args, run_id, local_dir)
        log.info("run %s started on %s; following its log", run_id, remote.host)
        out = sys.stdout.buffer

        def sink(chunk: bytes) -> None:
            out.write(chunk)
            out.flush()

        timeout = local_timeout(args.timeout, paused=args.pause_service is not None)
        outcome = follow(lambda offset: remote.stream(follow_script(run_dir, offset)), sink, timeout=timeout)
        return _collect(remote, run_dir, local_dir, outcome)
    except ToolError as exc:
        log.error("%s", exc)  # ruff: ignore[logging-error-instead-of-exception] - no traceback, the message says it all
        return exc.code
    except KeyboardInterrupt:
        log.error("interrupted; the remote run goes on (follow it with --attach)")  # ruff: ignore[logging-error-instead-of-exception] - no traceback on Ctrl-C
        return 130


if __name__ == "__main__":
    sys.exit(main())

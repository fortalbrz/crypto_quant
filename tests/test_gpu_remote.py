"""tools/gpu_remote.py: the parts that need no server (arguments, payload, run.sh, log following, JUnit summary)."""

from __future__ import annotations

import argparse
import importlib.util
import io
import logging
import os
import shlex
import shutil
import subprocess
import sys
import tarfile
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if not (ROOT / "tools" / "gpu_remote.py").is_file():
    pytest.skip("tools/ is not in the sdist", allow_module_level=True)
_SPEC = importlib.util.spec_from_file_location("gpu_remote", ROOT / "tools" / "gpu_remote.py")
assert _SPEC is not None
assert _SPEC.loader is not None
gpu_remote = importlib.util.module_from_spec(_SPEC)
sys.modules["gpu_remote"] = gpu_remote
_SPEC.loader.exec_module(gpu_remote)


# ---- pytest arguments ----


def test_default_pytest_args_select_gpu_without_coverage():
    assert gpu_remote.pytest_args([]) == ["--no-cov", "-m", "gpu", "--junitxml=results/junit.xml"]


def test_user_pytest_args_replace_the_default():
    args = gpu_remote.pytest_args(["-k", "parity", "tests/test_backend.py"])
    assert args == ["--no-cov", "-k", "parity", "tests/test_backend.py", "--junitxml=results/junit.xml"]


def test_a_cov_option_keeps_coverage_on():
    assert "--no-cov" not in gpu_remote.pytest_args(["--cov=crypto_quant", "-m", "gpu"])


def test_arguments_after_double_dash_go_to_pytest():
    args = gpu_remote._parse(["--host", "box", "--include", "docs/research", "--", "-m", "gpu and slow", "-x"])
    assert args.host == "box"
    assert args.include == ["docs/research"]
    assert args.pytest_args == ["-m", "gpu and slow", "-x"]
    assert gpu_remote._parse([]).pytest_args == []


# ---- run.sh ----


def test_run_script_installs_the_wheel_over_the_locked_deps_and_runs_pytest():
    script = gpu_remote.run_script(
        venv="/home/u/crypto-quant-gpu/venv",
        python="3.13",
        pytest_argv=gpu_remote.pytest_args(["-m", "gpu and not slow"]),
    )
    assert "\r" not in script
    assert script.startswith("#!/usr/bin/env bash\n")
    order = [
        "echo $$ > pid",
        "trap ",
        "flock 9",
        "pip sync --python",
        "--no-deps --reinstall dist/*.whl",
        "getDeviceCount",
        "-m pytest --no-cov -m 'gpu and not slow' --junitxml=results/junit.xml",
    ]
    positions = [script.index(token) for token in order]
    assert positions == sorted(positions)
    assert f"exit {gpu_remote.EXIT_SETUP}" in script
    assert "--python 3.13" in script


_NASTY_CMD = "echo 'it''s' \"$HOME\"; crypto-quant --version\nprintf '%s\\n' \"a;b\" $((1 + 2))"
_SERVICE = "gpu-worker.service"


def _script(**kwargs):
    kwargs.setdefault("venv", "/home/u/crypto-quant-gpu/venv")
    kwargs.setdefault("python", "3.13")
    return gpu_remote.run_script(**kwargs)


def _in_order(script: str, tokens: list[str]) -> None:
    positions = [script.index(token) for token in tokens]
    assert positions == sorted(positions), list(zip(tokens, positions, strict=True))


def _on_exit_body(script: str) -> str:
    start = script.index("on_exit() {")
    return script[start : script.index("\n}\n", start)]


@pytest.mark.parametrize("mode", ["pytest", "command"])
@pytest.mark.parametrize("service", [None, _SERVICE])
def test_run_script_is_valid_bash(mode, service):
    payload = {"pytest_argv": ["-m", 'a "b" $c']} if mode == "pytest" else {"command": _NASTY_CMD}
    script = gpu_remote.run_script(venv="/v", python="3.13", service=service, payload_timeout=60, **payload)
    bash = shutil.which("bash")
    # The script goes on stdin: on Windows `bash` may be the WSL launcher, which cannot open a C:\\ path.
    usable = bash is not None and subprocess.run([bash, "-c", "true"], capture_output=True, check=False).returncode == 0  # ruff: ignore[subprocess-without-shell-equals-true] - fixed argv
    if not usable:
        pytest.skip("needs a working bash")
    assert bash is not None
    proc = subprocess.run([bash, "-n"], input=script.encode(), capture_output=True, check=False)  # ruff: ignore[subprocess-without-shell-equals-true] - fixed argv
    assert proc.returncode == 0, proc.stderr.decode(errors="replace")


def test_run_script_runs_the_command_with_bash_instead_of_pytest():
    script = _script(command="crypto-quant backtest --device cuda")
    assert "-m pytest" not in script
    assert "--junitxml" not in script
    tail = script[script.index('wait "$PAYLOAD_PID"; rc=$?') :]
    _in_order(
        script,
        [
            "echo $$ > pid",
            "trap on_exit EXIT",
            "flock 9",
            "pip sync --python",
            "--reinstall dist/*.whl",
            "getDeviceCount",
            "--query-gpu=name",
            "export VIRTUAL_ENV=",
            "bash -c 'crypto-quant backtest --device cuda' &",
            'wait "$PAYLOAD_PID"; rc=$?',
        ],
    )
    _in_order(tail, ["--query-gpu=name", 'exit "$rc"'])
    assert script.rstrip().endswith('exit "$rc"')


def test_run_script_gives_the_payload_the_chrome_of_the_server():
    """A sandboxed browser may close at start on a server without a desktop: every run gets the optional wrapper."""
    script = _script(command="crypto-quant chart --out results/charts")
    line = next(text for text in script.splitlines() if "BROWSER_PATH" in text)
    assert "chrome/chrome-wrap.sh" in script
    assert '[ -x "$CHROME" ]' in line  # without the setup, the browser of PATH is used as before
    assert '"${BROWSER_PATH:-$CHROME}"' in line  # a value that the caller sets wins
    assert script.index("BROWSER_PATH") < script.index("crypto-quant chart")


def test_run_script_quotes_the_command():
    script = _script(command=_NASTY_CMD)
    fragment = "bash -c " + shlex.quote(_NASTY_CMD)
    assert fragment in script
    assert shlex.split(fragment) == ["bash", "-c", _NASTY_CMD]


def test_run_script_without_service_never_calls_sudo():
    for script in (_script(pytest_argv=["-m", "gpu"]), _script(command="crypto-quant --version")):
        for word in ("sudo", "systemctl", "timeout -k", "PAUSED"):
            assert word not in script


def test_run_script_pauses_the_service_around_the_payload():
    script = _script(command="crypto-quant --version", service=_SERVICE, payload_timeout=600)
    _in_order(
        script,
        [
            "trap on_exit EXIT",
            f'systemctl is-active {_SERVICE})" = active ]',  # no sudo at all for a unit that is not active
            f"sudo -n -l /usr/bin/systemctl stop {_SERVICE}",
            f"sudo -n -l /usr/bin/systemctl start {_SERVICE}",
            "flock 9",
            "getDeviceCount",
            'if [ "$BEFORE" = active ] && [ "$NOW" = active ]; then',
            "PAUSED=1",
            f"sudo -n /usr/bin/systemctl stop {_SERVICE}",
            "memory.used",
            "--query-gpu=name",
            "bash -c 'crypto-quant --version' &",
        ],
    )
    assert f"exit {gpu_remote.EXIT_SERVICE}" in script
    assert gpu_remote.sudoers_rule(_SERVICE) in script
    # The permission check fails before the lock, and the stop failing still restarts (PAUSED=1 comes first).
    assert script.index("PAUSED=1") < script.index(f"sudo -n /usr/bin/systemctl stop {_SERVICE} ||")


def test_start_is_probed_on_the_active_unit_after_the_lock_and_before_the_stop():
    # `sudo -n -l` passes for every permitted command once any NOPASSWD entry exists (sudoers listpw=any): only a
    # real, no-op `start` of the active unit proves the restart needs no password.
    script = _script(command="crypto-quant --version", service=_SERVICE, payload_timeout=600)
    locked = script[script.index("flock 9") :]  # on_exit, above, holds the restart's own start
    probe = f"sudo -n /usr/bin/systemctl start {_SERVICE} ||"
    _in_order(
        locked,
        [
            f"systemctl is-active {_SERVICE}",
            'if [ "$BEFORE" = active ]; then',
            probe,
            "getDeviceCount",
            "PAUSED=1",
            f"sudo -n /usr/bin/systemctl stop {_SERVICE}",
        ],
    )
    refused = locked[locked.index(probe) :].split("\n", 1)[0]
    assert shlex.quote(gpu_remote.pause_refused_message(_SERVICE)) in refused
    assert f"exit {gpu_remote.EXIT_SERVICE}" in refused
    assert "PAUSED=1" not in script[: script.index("flock 9")] + locked[: locked.index(probe)]


def test_a_failing_stop_prints_the_sudoers_rule():
    script = _script(command="crypto-quant --version", service=_SERVICE, payload_timeout=600)
    stop = script[script.index(f"sudo -n /usr/bin/systemctl stop {_SERVICE} ||") :].split("\n", 1)[0]
    assert shlex.quote(gpu_remote.pause_refused_message(_SERVICE)) in stop
    assert f"exit {gpu_remote.EXIT_SERVICE}" in stop


def test_exit_trap_restarts_the_service_before_writing_exit_code():
    script = _script(pytest_argv=["-m", "gpu"], service=_SERVICE, payload_timeout=600)
    body = _on_exit_body(script)
    _in_order(
        body,
        [
            "rc=$?",
            'if [ "$PAUSED" = 1 ]',
            f"/usr/bin/systemctl start {_SERVICE}",
            f"systemctl is-active {_SERVICE}",
            "> service",
            "> exit_code.tmp",
            "mv -f exit_code.tmp exit_code",
        ],
    )
    # The recovery hint names no host: --host may be another alias than gpu.
    assert f"restart of {_SERVICE} FAILED: run sudo -n systemctl start {_SERVICE} on the server" in body
    assert "ssh " not in body
    assert body.split("\n")[1].strip() == "rc=$?"
    assert body.split("\n")[2].strip() == "trap '' TERM INT"  # a second signal cannot cut the restart short
    assert script.count("trap on_exit EXIT") == 1
    assert script.count(" EXIT") == 1
    _in_order(script, ["PAUSED=0", "trap on_exit EXIT", f"sudo -n -l /usr/bin/systemctl stop {_SERVICE}"])
    assert "trap 'on_signal 143' TERM" in script
    assert "trap 'on_signal 130' INT" in script
    on_signal = script[script.index("on_signal() {") :].split("\n", 1)[0]
    # Further signals cannot cut the grace short; the payload's process group is stopped before the EXIT trap.
    _in_order(on_signal, ["trap '' TERM INT", 'stop_payload "$PAYLOAD_PID"', 'exit "$1"'])
    stop = script[script.index("stop_payload() {") : script.index("\n}\n", script.index("stop_payload() {"))]
    _in_order(stop, ['TARGET="-$1"', 'kill -TERM -- "$TARGET"', "sending KILL", 'kill -KILL -- "$TARGET"', 'wait "$1"'])
    _in_order(script, ["command -v setsid", "$SETSID timeout -k 60 600 ", 'wait "$PAYLOAD_PID"; rc=$?'])


def test_paused_payload_has_a_remote_limit():
    script = _script(command="crypto-quant --version", service=_SERVICE, payload_timeout=14400)
    assert "timeout -k 60 14400 bash -c 'crypto-quant --version' &" in script
    _in_order(script, ["T0=$SECONDS", "timeout -k 60 14400 bash -c", 'wait "$PAYLOAD_PID"; rc=$?'])
    case = script[script.index('case "$rc" in') :].split("esac", 1)[0]
    assert case.startswith('case "$rc" in 124|137)')
    # Only a payload that ran up to the limit maps to 25; an earlier 137 is a SIGKILL (e.g. the OOM killer).
    _in_order(
        case,
        ["ELAPSED=$((SECONDS - T0))", 'if [ "$ELAPSED" -ge 14400 ]; then', f"rc={gpu_remote.EXIT_TIMEOUT}", "SIGKILL"],
    )
    assert "T0=" not in _script(command="crypto-quant --version")
    pytest_script = _script(pytest_argv=["-m", "gpu"], service=_SERVICE, payload_timeout=90.5)
    assert 'timeout -k 60 91 "$VENV/bin/python" -m pytest -m gpu &' in pytest_script


def test_run_script_rejects_pytest_args_and_a_command():
    with pytest.raises(ValueError, match="pytest"):
        _script(pytest_argv=["-m", "gpu"], command="crypto-quant --version")


@pytest.mark.parametrize("payload_timeout", [None, 0, -5, float("inf"), float("nan")])
def test_a_paused_service_needs_a_finite_positive_remote_limit(payload_timeout):
    # Without the limit a hanging payload would keep the service stopped with no bound.
    with pytest.raises(ValueError, match="payload_timeout"):
        _script(command="crypto-quant --version", service=_SERVICE, payload_timeout=payload_timeout)


def test_the_vram_wait_bound_is_a_parameter():
    script = _script(command="crypto-quant --version", service=_SERVICE, payload_timeout=600, vram_wait_s=7)
    assert "waiting for VRAM release (up to 7 s)" in script
    assert 'if [ "$WAITED" -ge 7 ]; then' in script
    default = _script(command="crypto-quant --version", service=_SERVICE, payload_timeout=600)
    assert f'if [ "$WAITED" -ge {gpu_remote.VRAM_WAIT_S} ]; then' in default


@pytest.mark.parametrize(
    ("argv", "limit"),
    [
        (
            ["--pause-service", _SERVICE, "--timeout", "100", "--command", "crypto-quant --version"],
            "timeout -k 60 100 bash -c ",
        ),
        (["--pause-service", _SERVICE, "--", "-m", "gpu"], f"timeout -k 60 {4 * 3600} "),
        (["--command", "crypto-quant --version"], None),
        ([], None),
    ],
)
def test_launch_script_wires_the_arguments(argv, limit):
    script = gpu_remote.launch_script(gpu_remote._parse(argv), venv="/b/venv")
    assert "VENV=/b/venv" in script
    if limit is None:
        assert "timeout -k" not in script
        assert "systemctl" not in script
    else:
        assert limit in script
        assert f"sudo -n /usr/bin/systemctl stop {_SERVICE}" in script
    if "--command" in argv:
        assert "bash -c 'crypto-quant --version' &" in script
        assert "-m pytest" not in script
    else:
        assert "-m pytest --no-cov -m gpu --junitxml=results/junit.xml" in script


def test_pause_service_accepts_unit_names_only():
    for name in ("gpu-worker.service", "foo@1.service", "a_b-c.target"):
        assert gpu_remote.service_name(name) == name
    # ',', ':', '=' and '\' are special in sudoers command arguments: such a name would print a broken rule.
    for bad in ("a b", "x;rm", "-x", "$(id)", "", "a'b", "a\nb", "a_b:c.target", "a,b", "a=b", "a\\b"):
        with pytest.raises(argparse.ArgumentTypeError):
            gpu_remote.service_name(bad)


def test_sudoers_rule_names_stop_and_start_for_a_placeholder_user():
    assert gpu_remote.sudoers_rule(_SERVICE) == (
        "<user> ALL=(root) NOPASSWD: /usr/bin/systemctl stop gpu-worker.service, "
        "/usr/bin/systemctl start gpu-worker.service"
    )


def test_exit_codes_are_distinct_and_explained():
    assert gpu_remote.EXIT_SERVICE == 26
    codes = {name: value for name, value in vars(gpu_remote).items() if name.startswith("EXIT_")}
    assert len(set(codes.values())) == len(codes)
    for code in (0, 1, 2, 5, *codes.values(), 124, 130, 137, 143):
        meaning = gpu_remote.exit_meaning(code)
        assert meaning
        assert "payload" not in meaning or code in {0, 1, 2, 5}
    assert gpu_remote.exit_meaning(7) == "exit code 7 of the payload"
    assert "sudoers" in gpu_remote.exit_meaning(gpu_remote.EXIT_SERVICE)
    assert "SIGTERM" in gpu_remote.exit_meaning(143)
    # The same 143 comes from a CMD (or pytest) that was itself terminated or exited 143, in either mode.
    assert "itself" in gpu_remote.exit_meaning(143)


def test_exit_26_is_a_refused_service_only_when_run_log_holds_the_refusal():
    # run.sh prints pause_refused_message on every 26 of its own; a payload that exits 26 prints no such line.
    refused = f"== step\n{gpu_remote.pause_refused_message(_SERVICE)}\n"
    assert gpu_remote.service_refused(refused)
    assert not gpu_remote.service_refused("== step\npayload output\n")
    # The message quoted inside the payload's output (a pytest failure diff) does not start a line.
    assert not gpu_remote.service_refused(f"E   {gpu_remote.pause_refused_message(_SERVICE)}\n")
    assert "sudoers" in gpu_remote.exit_meaning(gpu_remote.EXIT_SERVICE, run_log=refused)
    own = gpu_remote.exit_meaning(gpu_remote.EXIT_SERVICE, run_log="payload output\n")
    assert own == "exit code 26 of the payload"
    assert "sudoers" in gpu_remote.exit_meaning(gpu_remote.EXIT_SERVICE)  # run.log not fetched: the tool's meaning
    assert gpu_remote.exit_meaning(1, run_log="x") == gpu_remote.exit_meaning(1)


class _FakeRemote:
    host = "box"

    def __init__(self, files: dict[str, str]) -> None:
        self.files = files

    def get(self, remote: str, local: Path, **_: object) -> bool:
        name = remote.rsplit("/", 1)[1]
        if name not in self.files:
            return False
        (local / name).write_text(self.files[name], encoding="utf-8")
        return True


@pytest.mark.parametrize("refused", [True, False])
def test_collect_reports_a_payload_26_as_the_payloads_own(tmp_path, caplog, refused):
    caplog.set_level(logging.INFO, logger="gpu_remote")
    run_log = "== GPU before\n" + (gpu_remote.pause_refused_message(_SERVICE) + "\n" if refused else "payload\n")
    remote = _FakeRemote({"run.log": run_log, "exit_code": "26\n"})
    assert gpu_remote._collect(remote, "/r/runs/R", tmp_path, "finished") == gpu_remote.EXIT_SERVICE
    text = caplog.text
    assert ("NOPASSWD:" in text) == refused
    assert ("exit code 26 of the payload" in text) == (not refused)


def test_local_wait_adds_the_restart_grace_when_paused():
    assert gpu_remote.local_timeout(100, paused=False) == 100
    assert gpu_remote.local_timeout(100, paused=True) == 100 + gpu_remote.PAUSE_GRACE_S


@pytest.mark.parametrize(("extra", "expected"), [([], 100), (["--pause-service", _SERVICE], 100 + 600)])
def test_main_follows_a_paused_run_longer(monkeypatch, tmp_path, extra, expected):
    seen = {}

    def fake_follow(*_, timeout):
        seen["timeout"] = timeout
        return "finished"

    monkeypatch.setattr(gpu_remote, "ROOT", tmp_path)
    monkeypatch.setattr(gpu_remote, "_run_id", lambda *_: "R")
    monkeypatch.setattr(gpu_remote, "_launch", lambda *_: "/r/runs/R")
    monkeypatch.setattr(gpu_remote, "follow", fake_follow)
    monkeypatch.setattr(gpu_remote, "_collect", lambda *_: 7)
    assert gpu_remote.main(["--timeout", "100", *extra, "--command", "true"]) == 7
    assert seen["timeout"] == expected
    assert gpu_remote.PAUSE_GRACE_S == 600


@pytest.mark.parametrize("value", ["inf", "nan", "0", "-5", "-inf"])
def test_timeout_must_be_finite_and_positive(capsys, value):
    with pytest.raises(SystemExit) as exc:
        gpu_remote._parse([f"--timeout={value}", "--pause-service", _SERVICE, "--command", "true"])
    assert exc.value.code == 2
    assert "--timeout" in capsys.readouterr().err
    assert gpu_remote._parse(["--timeout", "1e3"]).timeout == 1000


def test_command_and_pytest_args_are_mutually_exclusive(capsys):
    for argv in (
        ["--command", "x", "--", "-m", "gpu"],
        ["--command", "x", "--"],  # a bare -- is a pytest-argument list too, empty or not
        ["--command=-x", "--pause-service", _SERVICE, "--"],
        ["--command", ""],
        ["--command", "  "],
        ["--attach", "R", "--command", "x"],
        ["--attach", "R", "--pause-service", "u.service"],
        ["--pause-service", "a b"],
    ):
        with pytest.raises(SystemExit) as exc:
            gpu_remote._parse(argv)
        assert exc.value.code == 2, argv
    capsys.readouterr()
    args = gpu_remote._parse(["--command", "crypto-quant --version"])
    assert args.command == "crypto-quant --version"
    assert args.pytest_args == []
    assert args.pause_service is None
    args = gpu_remote._parse(["--command=-x", "--pause-service", _SERVICE])
    assert (args.command, args.pause_service, args.pytest_args) == ("-x", _SERVICE, [])
    assert gpu_remote._parse(["--pause-service", _SERVICE, "--"]).pytest_args == []  # pytest mode, default args
    args = gpu_remote._parse(["--pause-service", _SERVICE, "--", "-m", "gpu"])
    assert args.command is None
    assert args.pytest_args == ["-m", "gpu"]


# ---- run.sh executed with stubs (Linux bash, or Git Bash on Windows; on the server through the tool itself) ----

_STUB = """#!/bin/sh
echo "{name} $*" >> "$CALLS"
{body}
"""
_STUBS = {
    "sudo": (
        'if [ "$1 $2" = "-n -l" ]; then exit "${SUDO_LIST_RC:-0}"; fi; '
        'case "$*" in *" stop "*) exit "${SUDO_STOP_RC:-0}";; *" start "*) exit "${SUDO_START_RC:-0}";; esac; exit 0'
    ),
    # STUB_UNIT_STATE is a list: the n-th `is-active` prints its n-th word, the last word repeats.
    "systemctl": (
        'if [ "$1" = is-active ]; then N=$(($(cat "$CALLS.n" 2>/dev/null || echo 0) + 1)); echo "$N" > "$CALLS.n"; '
        'set -- ${STUB_UNIT_STATE:-active}; [ "$N" -gt "$#" ] && N=$#; eval "echo \\"\\${$N}\\""; fi; exit 0'
    ),
    "flock": "exit 0",
    "nvidia-smi": 'case "$*" in *memory.used*nounits*) echo "${VRAM:-300}";; *) echo "GPU stub";; esac; exit 0',
    "uv": "exit 0",
}
_PYTHON_STUB = 'case "$*" in *version_info*) echo 3.13;; "-m pytest"*) eval "${PYTEST_STUB:-}";; esac; exit 0'
_DUMMY = "crypto-quant-test-dummy.service"  # never a real unit: every systemctl/sudo call goes to a stub
_STOP = f"sudo -n /usr/bin/systemctl stop {_DUMMY}"
_START = f"sudo -n /usr/bin/systemctl start {_DUMMY}"
_RUN_LIMIT_S = 30  # a run.sh that has not finished by then waits without bound (the failure these tests look for)


def _git_bash() -> str | None:
    """Git for Windows' MSYS bash (never the WSL launcher in System32 or WindowsApps)."""
    git = shutil.which("git")
    roots = list(Path(git).resolve().parents) if git else []
    roots.append(Path(os.environ.get("PROGRAMFILES", r"C:\Program Files")) / "Git")
    return next(
        (str(r / "usr" / "bin" / "bash.exe") for r in roots if (r / "usr" / "bin" / "bash.exe").is_file()), None
    )


def _posix_bash() -> str:
    """The bash that runs ``run.sh`` here: Git Bash on Windows, else ``bash`` on ``PATH``."""
    bash = _git_bash() if sys.platform == "win32" else shutil.which("bash")
    if bash is None:
        pytest.skip("needs bash (on Windows: Git for Windows)")
    path = f"{Path(bash).parent}{os.pathsep}{os.environ.get('PATH', '')}"
    probe = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - fixed argv
        [bash, "-c", "timeout --version"],
        env={**os.environ, "PATH": path},
        capture_output=True,
        check=False,
    )
    if probe.returncode != 0 or not any(name in probe.stdout for name in (b"GNU", b"uutils", b"coreutils")):
        pytest.skip(f"{bash} has no coreutils timeout (GNU, or uutils as on the server)")
    return bash


def _write_stub(path: Path, name: str, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_STUB.format(name=name, body=body), encoding="utf-8", newline="\n")
    path.chmod(0o755)


def _wait_for(predicate, what: str) -> None:
    deadline = time.monotonic() + _RUN_LIMIT_S
    while not predicate():
        if time.monotonic() > deadline:
            pytest.fail(f"timed out waiting for {what}")
        time.sleep(0.05)


def _run_with_stubs(
    tmp_path: Path,
    bash: str,
    *,
    command: str | None = None,
    pytest_stub: str = "",
    service: str | None = _DUMMY,
    term_grace_s: int = gpu_remote.TERM_GRACE_S,
    sudo_list_rc: int = 0,
    stop_rc: int = 0,
    start_rc: int = 0,
    unit_state: str = "active",
    vram_mib: int = 300,
    payload_timeout: float = 30,
    vram_wait_s: int = gpu_remote.VRAM_WAIT_S,
    signal_at: str | None = None,
    signals: int = 1,
) -> tuple[int, Path, str]:
    """Run the real ``run.sh`` with stub tools; with ``signal_at``, send TERM to it once that line is in the calls.

    Without ``command`` the payload is pytest: the stub ``python -m pytest`` evaluates ``pytest_stub``.
    """
    stubs, run_dir, venv = tmp_path / "stubs", tmp_path / "run", tmp_path / "venv"
    for name, body in _STUBS.items():
        _write_stub(stubs / name, name, body)
    _write_stub(venv / "bin" / "python", "python", _PYTHON_STUB)
    (run_dir / "dist").mkdir(parents=True)
    (run_dir / "dist" / "pycryptoquant-0.1.0-py3-none-any.whl").write_bytes(b"PK")
    (run_dir / "requirements.txt").write_text("", encoding="utf-8")
    script = gpu_remote.run_script(
        venv=venv.as_posix(),
        python="3.13",
        pytest_argv=() if command is not None else ("-x",),
        command=command,
        service=service,
        payload_timeout=payload_timeout,
        vram_wait_s=vram_wait_s,
        term_grace_s=term_grace_s,
    )
    (run_dir / "run.sh").write_text(script, encoding="utf-8", newline="\n")
    calls = tmp_path / "calls.log"
    calls.touch()
    env = {
        **({"SYSTEMROOT": os.environ["SYSTEMROOT"]} if "SYSTEMROOT" in os.environ else {}),
        "HOME": str(tmp_path),
        # bash's own directory first: on Windows a GNU `timeout` must win over System32\timeout.exe.
        "PATH": os.pathsep.join([str(stubs), str(Path(bash).parent), os.environ.get("PATH", "")]),
        "CALLS": str(calls),
        "SUDO_LIST_RC": str(sudo_list_rc),
        "SUDO_STOP_RC": str(stop_rc),
        "SUDO_START_RC": str(start_rc),
        "STUB_UNIT_STATE": unit_state,
        "VRAM": str(vram_mib),
        "PYTEST_STUB": pytest_stub,
    }

    def signal_run(sig: str) -> None:
        # The pid in `pid` is bash's own ($$): on Windows an MSYS pid, so the signal goes through bash's kill.
        pid = (run_dir / "pid").read_text(encoding="utf-8").strip()
        subprocess.run([bash, "-c", f"kill -{sig} {pid}"], env=env, capture_output=True, check=False)  # ruff: ignore[subprocess-without-shell-equals-true] - fixed argv

    with (run_dir / "run.log").open("wb") as out:
        proc = subprocess.Popen([bash, "run.sh"], cwd=run_dir, env=env, stdout=out, stderr=subprocess.STDOUT)  # ruff: ignore[subprocess-without-shell-equals-true] - fixed argv
        try:
            if signal_at is not None:
                _wait_for(lambda: signal_at in calls.read_text(encoding="utf-8").splitlines(), signal_at)
                for _ in range(signals):
                    signal_run("TERM")
                    time.sleep(0.3)
            proc.wait(timeout=_RUN_LIMIT_S)
        except subprocess.TimeoutExpired:
            pytest.fail(f"run.sh still running after {_RUN_LIMIT_S} s:\n{(run_dir / 'run.log').read_text('utf-8')}")
        finally:
            if proc.poll() is None:  # never leave a run.sh behind (marker or run timeout)
                signal_run("KILL")
                proc.kill()
                proc.wait()
    code = int((run_dir / "exit_code").read_text(encoding="utf-8").strip())
    return code, run_dir, calls.read_text(encoding="utf-8")


def _starts(lines: list[str]) -> list[int]:
    return [i for i, line in enumerate(lines) if line == _START]


def _probe_stop_restart(lines: list[str]) -> tuple[int, int, int]:
    """Positions of the no-op start probe, the stop and the restart; exactly one of each."""
    starts = _starts(lines)
    assert len(starts) == 2, lines
    assert lines.count(_STOP) == 1, lines
    probe, restart = starts
    stop = lines.index(_STOP)
    assert probe < stop < restart
    return probe, stop, restart


def test_trap_restarts_the_service_after_a_failing_command(tmp_path):
    bash = _posix_bash()
    code, run_dir, calls = _run_with_stubs(tmp_path, bash, command='echo "payload $*" >> "$CALLS"; exit 3')
    assert code == 3
    lines = calls.splitlines()
    _, stop, restart = _probe_stop_restart(lines)
    assert stop < lines.index("payload ") < restart
    assert (run_dir / "service").read_text(encoding="utf-8").strip() == f"{_DUMMY} active"
    assert "VRAM released: 300 MiB" in (run_dir / "run.log").read_text(encoding="utf-8")


def test_missing_sudoers_rule_stops_before_the_payload(tmp_path):
    bash = _posix_bash()
    code, run_dir, calls = _run_with_stubs(tmp_path, bash, command='echo "payload" >> "$CALLS"', sudo_list_rc=1)
    assert code == gpu_remote.EXIT_SERVICE
    assert gpu_remote.sudoers_rule(_DUMMY) in (run_dir / "run.log").read_text(encoding="utf-8")
    assert gpu_remote.service_refused((run_dir / "run.log").read_text(encoding="utf-8"))
    assert "payload" not in calls
    lines = calls.splitlines()
    assert _STOP not in lines
    assert _START not in lines
    assert "flock" not in calls
    assert not (run_dir / "service").exists()


def test_a_start_that_needs_a_password_stops_nothing(tmp_path):
    # `sudo -n -l` passes (another NOPASSWD entry exists) but the real start asks for a password: the no-op start
    # probe on the active unit fails, so the unit is never stopped and the run ends with 26 and the rule.
    bash = _posix_bash()
    code, run_dir, calls = _run_with_stubs(tmp_path, bash, command='echo "payload" >> "$CALLS"', start_rc=1)
    assert code == gpu_remote.EXIT_SERVICE
    lines = calls.splitlines()
    assert _STOP not in lines
    assert "payload" not in lines
    assert lines.count(_START) == 1  # the probe; the trap does not restart a unit this run never stopped
    assert lines.index("flock 9") < lines.index(_START)  # probed under the venv lock: no other run is mid-pause
    assert gpu_remote.sudoers_rule(_DUMMY) in (run_dir / "run.log").read_text(encoding="utf-8")
    assert not (run_dir / "service").exists()


@pytest.mark.parametrize("state", ["inactive", "failed", "activating", "deactivating", "reloading"])
def test_a_unit_that_is_not_active_is_left_as_is(tmp_path, state):
    # A unit may be stopped on purpose: a run must never start a unit it did not stop, and needs no sudo at all for it
    # (every sudo call would be refused here).
    bash = _posix_bash()
    code, run_dir, calls = _run_with_stubs(
        tmp_path,
        bash,
        command='echo "payload" >> "$CALLS"',
        unit_state=state,
        sudo_list_rc=1,
        stop_rc=1,
        start_rc=1,
    )
    assert code == 0
    lines = calls.splitlines()
    assert "payload" in lines
    assert [line for line in lines if line.startswith("sudo ")] == []
    run_log = (run_dir / "run.log").read_text(encoding="utf-8")
    assert f"service {_DUMMY} was {state}; left as is" in run_log
    assert "waiting for VRAM" not in run_log
    assert not gpu_remote.service_refused(run_log)
    assert not (run_dir / "service").exists()  # the client then prints no "start it again" hint


_SLOW_PAYLOAD = 'echo "payload" >> "$CALLS"; sleep 5; echo "payload-end" >> "$CALLS"'
_DEAF_PAYLOAD = 'trap "" TERM; echo "payload" >> "$CALLS"; sleep 2; echo "payload-end" >> "$CALLS"'
_NOT_ACTIVE_EXITS = [
    pytest.param({"command": 'echo "payload" >> "$CALLS"; exit 3'}, 3, id="payload-fails"),
    pytest.param({"command": _SLOW_PAYLOAD, "payload_timeout": 2}, 25, id="remote-limit"),
    pytest.param({"command": _SLOW_PAYLOAD, "signal_at": "payload"}, 143, id="term-in-payload"),
    pytest.param({"command": 'echo "payload" >> "$CALLS"; exit 26'}, 26, id="payloads-own-26"),
]


@pytest.mark.parametrize("state", ["inactive", "failed"])
@pytest.mark.parametrize(("options", "expected"), _NOT_ACTIVE_EXITS)
def test_a_unit_that_is_not_active_is_never_started_on_any_exit(tmp_path, state, options, expected):
    # Every exit path of a run that found the unit not active: no sudo call (all would be refused), no stop, no
    # start, no `service` file, no refusal line; the payload's code (or 25/143) is the run's.
    bash = _posix_bash()
    code, run_dir, calls = _run_with_stubs(
        tmp_path, bash, unit_state=state, sudo_list_rc=1, stop_rc=1, start_rc=1, **options
    )
    assert code == expected
    lines = calls.splitlines()
    assert "payload" in lines
    assert [line for line in lines if line.startswith("sudo ")] == []
    run_log = (run_dir / "run.log").read_text(encoding="utf-8")
    assert f"service {_DUMMY} was {state}; left as is" in run_log
    assert not gpu_remote.service_refused(run_log)
    assert not (run_dir / "service").exists()
    if expected == gpu_remote.EXIT_SERVICE:
        assert gpu_remote.exit_meaning(code, run_log=run_log) == "exit code 26 of the payload"


@pytest.mark.parametrize(
    ("states", "probes"),
    [
        pytest.param("active active inactive", 1, id="stopped-by-hand-during-setup"),
        pytest.param("inactive inactive active", 0, id="started-by-hand-during-setup"),
    ],
)
def test_a_unit_whose_state_changed_during_setup_is_left_as_is(tmp_path, states, probes):
    # Stop only a unit that was active under the lock (its restart proven) and is still active at the stop.
    bash = _posix_bash()
    code, run_dir, calls = _run_with_stubs(tmp_path, bash, command='echo "payload" >> "$CALLS"', unit_state=states)
    assert code == 0
    lines = calls.splitlines()
    assert _STOP not in lines
    assert len(_starts(lines)) == probes  # the probe only; never a restart
    assert "payload" in lines
    run_log = (run_dir / "run.log").read_text(encoding="utf-8")
    assert f"service {_DUMMY} was {states.split()[-1]}; left as is" in run_log
    assert not (run_dir / "service").exists()


def test_a_payload_exit_26_is_the_payloads_own(tmp_path):
    bash = _posix_bash()
    code, run_dir, calls = _run_with_stubs(tmp_path, bash, command='echo "payload" >> "$CALLS"; exit 26')
    assert code == gpu_remote.EXIT_SERVICE
    run_log = (run_dir / "run.log").read_text(encoding="utf-8")
    assert not gpu_remote.service_refused(run_log)
    assert gpu_remote.exit_meaning(code, run_log=run_log) == "exit code 26 of the payload"
    _probe_stop_restart(calls.splitlines())
    assert (run_dir / "service").read_text(encoding="utf-8").strip() == f"{_DUMMY} active"


def test_vram_wait_is_bounded_then_the_payload_runs(tmp_path):
    bash = _posix_bash()
    code, run_dir, calls = _run_with_stubs(
        tmp_path, bash, command='echo "payload" >> "$CALLS"', vram_mib=20000, vram_wait_s=2
    )
    assert code == 0
    lines = calls.splitlines()
    _, stop, restart = _probe_stop_restart(lines)
    assert stop < lines.index("payload") < restart
    run_log = (run_dir / "run.log").read_text(encoding="utf-8")
    assert "VRAM still 20000 MiB used after 2 s; going on" in run_log
    assert (run_dir / "service").read_text(encoding="utf-8").strip() == f"{_DUMMY} active"


@pytest.mark.parametrize(
    ("options", "expected", "ran", "ended"),
    [
        pytest.param({"command": _SLOW_PAYLOAD, "signal_at": "payload"}, 143, True, False, id="term-in-payload"),
        pytest.param(
            {"command": _DEAF_PAYLOAD, "signal_at": "payload", "signals": 3}, 143, True, True, id="term-x3-deaf-payload"
        ),
        pytest.param({"command": _SLOW_PAYLOAD, "payload_timeout": 2}, 25, True, False, id="remote-limit"),
        pytest.param({"command": 'echo "payload" >> "$CALLS"', "stop_rc": 1}, 26, False, False, id="stop-fails"),
        pytest.param(
            {"command": 'echo "payload" >> "$CALLS"', "vram_mib": 20000, "vram_wait_s": 20, "signal_at": _STOP},
            143,
            False,
            False,
            id="term-in-vram-wait",
        ),
    ],
)
def test_every_exit_restarts_the_service_before_exit_code(tmp_path, options, expected, ran, ended):
    bash = _posix_bash()
    code, run_dir, calls = _run_with_stubs(tmp_path, bash, **options)
    assert code == expected
    lines = calls.splitlines()
    assert ("payload" in lines) == ran
    assert ("payload-end" in lines) == ended
    _, _, restart = _probe_stop_restart(lines)
    if ran:
        assert lines.index("payload") < restart
    if ended:
        assert lines.index("payload-end") < restart
    assert (run_dir / "service").read_text(encoding="utf-8").strip() == f"{_DUMMY} active"
    run_log = (run_dir / "run.log").read_text(encoding="utf-8")
    if expected == gpu_remote.EXIT_TIMEOUT:
        assert "payload stopped at the remote limit of 2 s" in run_log
    if expected == gpu_remote.EXIT_SERVICE:  # a stop that asks for a password prints the rule too
        assert gpu_remote.sudoers_rule(_DUMMY) in run_log
    assert gpu_remote.service_refused(run_log) == (expected == gpu_remote.EXIT_SERVICE)


@pytest.mark.parametrize(("rc", "note"), [(137, "SIGKILL"), (124, None)])
def test_an_early_137_or_124_is_not_the_remote_limit(tmp_path, rc, note):
    # A kernel OOM kill (SIGKILL: GNU timeout re-raises it, wait gives 137) long before the limit is not a timeout.
    bash = _posix_bash()
    code, run_dir, calls = _run_with_stubs(
        tmp_path, bash, command=f'echo "payload" >> "$CALLS"; exit {rc}', payload_timeout=20
    )
    assert code == rc
    run_log = (run_dir / "run.log").read_text(encoding="utf-8")
    assert "payload stopped at the remote limit" not in run_log
    assert ("SIGKILL" in run_log) == (note is not None)
    _probe_stop_restart(calls.splitlines())
    assert (run_dir / "service").read_text(encoding="utf-8").strip() == f"{_DUMMY} active"


# A child of the payload's first process, as python is of `bash -c "export X; python … && crypto-quant …"`: it records its
# pid, then marks the calls (the TERM point). `exec` keeps the pid; a TERM ignored before it stays ignored by `sleep`.
_GRANDCHILD = 'echo $$ > "$CALLS.gc"; echo grandchild >> "$CALLS"; exec sleep 30'
_COOPERATIVE = f"sh -c '{_GRANDCHILD}'; echo payload-end >> \"$CALLS\""
_DEAF = f'sh -c \'trap "" TERM; {_GRANDCHILD}\'; echo payload-end >> "$CALLS"'


def _alive(bash: str, pid: str) -> bool:
    # Through bash's own `kill` (on Windows an MSYS pid).
    return subprocess.run([bash, "-c", f"kill -0 {pid}"], capture_output=True, check=False).returncode == 0  # ruff: ignore[subprocess-without-shell-equals-true] - fixed argv


@pytest.mark.parametrize(
    ("options", "expected", "killed"),
    [
        pytest.param(
            {"command": _COOPERATIVE, "service": None, "signal_at": "grandchild"}, 143, False, id="term-command"
        ),
        pytest.param(
            {"pytest_stub": _COOPERATIVE, "service": None, "signal_at": "grandchild"}, 143, False, id="term-pytest"
        ),
        pytest.param({"command": _COOPERATIVE, "signal_at": "grandchild"}, 143, False, id="term-command-paused"),
        pytest.param(
            {"command": _DEAF, "service": None, "term_grace_s": 2, "signal_at": "grandchild"},
            143,
            True,
            id="term-deaf-grandchild",
        ),
        pytest.param(
            {"command": _DEAF, "term_grace_s": 2, "signal_at": "grandchild"},
            143,
            True,
            id="term-deaf-grandchild-paused",
        ),
        pytest.param(
            {"command": _DEAF, "term_grace_s": 2, "payload_timeout": 2},
            gpu_remote.EXIT_TIMEOUT,
            True,
            id="remote-limit-deaf-grandchild",
        ),
    ],
)
def test_term_and_the_remote_limit_leave_no_child_of_the_payload(tmp_path, options, expected, killed):
    # TERM to run.sh must not leave the payload's python running behind the `bash -c` that started it. The payload
    # leads its own process group (setsid); TERM, and the remote limit, reach the whole group, and what ignores TERM
    # gets KILL after the grace.
    bash = _posix_bash()
    if subprocess.run([bash, "-c", "command -v setsid"], capture_output=True, check=False).returncode != 0:  # ruff: ignore[subprocess-without-shell-equals-true] - fixed argv
        pytest.skip(f"{bash} has no setsid (the server's bash has)")
    gc = tmp_path / "calls.log.gc"
    start = time.monotonic()
    try:
        code, run_dir, calls = _run_with_stubs(tmp_path, bash, **options)
        elapsed = time.monotonic() - start
        assert code == expected
        assert "grandchild" in calls.splitlines()
        assert "payload-end" not in calls.splitlines()
        pid = gc.read_text(encoding="utf-8").strip()
        assert not _alive(bash, pid), f"a child of the payload (pid {pid}) outlived run.sh"
        run_log = (run_dir / "run.log").read_text(encoding="utf-8")
        assert ("sending KILL" in run_log) == killed
        if not killed:  # a payload that obeys TERM ends at once, not after the grace
            assert elapsed < gpu_remote.TERM_GRACE_S
    finally:
        if gc.exists() and _alive(bash, pid := gc.read_text(encoding="utf-8").strip()):
            subprocess.run([bash, "-c", f"kill -KILL {pid}"], capture_output=True, check=False)  # ruff: ignore[subprocess-without-shell-equals-true] - fixed argv


def test_a_background_child_does_not_keep_the_venv_lock(tmp_path):
    # A background child of --command would outlive the payload with the lock of the venv: the next run would wait.
    bash = _posix_bash()
    if subprocess.run([bash, "-c", "command -v setsid"], capture_output=True, check=False).returncode != 0:  # ruff: ignore[subprocess-without-shell-equals-true] - fixed argv
        pytest.skip(f"{bash} has no setsid (the server's bash has)")
    left = "sh -c 'echo $$ > \"$CALLS.gc\"; exec sleep 30' & sleep 0.5; exit 3"
    code, run_dir, _ = _run_with_stubs(tmp_path, bash, command=left, service=None)
    assert code == 3
    pid = (tmp_path / "calls.log.gc").read_text(encoding="utf-8").strip()
    assert not _alive(bash, pid)
    assert "stopping the payload" in (run_dir / "run.log").read_text(encoding="utf-8")


def test_follow_script_starts_after_the_received_bytes():
    script = gpu_remote.follow_script("/r/run 1", 1234)
    assert script.startswith(f"cd '/r/run 1' || exit {gpu_remote.EXIT_LOST}; tail -c +1235 -F run.log")
    assert "exit_code" in script
    assert f"exit {gpu_remote._VANISHED}" in script


# ---- payload ----


def test_payload_keeps_existing_files_and_drops_pycache_and_deleted(tmp_path):
    (tmp_path / "tests" / "unit").mkdir(parents=True)
    for name in ("tests/__init__.py", "tests/unit/test_a.py", "pyproject.toml"):
        (tmp_path / name).write_text("x", encoding="utf-8")
    listed = "tests/__init__.py\0tests/unit/test_a.py\0tests/gone.py\0tests/__pycache__/a.pyc\0pyproject.toml\0"
    calls = []

    def git(argv):
        calls.append(list(argv))
        return listed

    files = gpu_remote.payload_files(tmp_path, ["tests", "pyproject.toml"], git)
    assert files == [Path("pyproject.toml"), Path("tests/__init__.py"), Path("tests/unit/test_a.py")]
    assert calls[0][:5] == ["ls-files", "-z", "--cached", "--others", "--exclude-standard"]


def _repository(root: Path) -> None:
    """A git repository with an accented name, an ignored directory and a file outside git."""
    for name, text in ((".gitignore", "build/\n"), ("docs/figura-ação.txt", "x"), ("build/tool.py", "x")):
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(root)], check=True, capture_output=True)  # ruff: ignore[subprocess-without-shell-equals-true, start-process-with-partial-path] - fixed argv


def test_payload_keeps_names_that_git_quotes(tmp_path):
    # Without -z git prints "docs/figura-a\\303\\247\\303\\243o.txt", quoted: no such file, and it was left out in silence.
    _repository(tmp_path)
    files = gpu_remote.payload_files(tmp_path, ["docs"], lambda argv: gpu_remote._git(argv, tmp_path))
    assert files == [Path("docs/figura-ação.txt")]


@pytest.mark.parametrize(("path", "reason"), [("build/tool.py", "ignored by git"), ("docs/none.txt", "does not exist")])
def test_an_include_that_sends_nothing_stops_the_launch(tmp_path, path, reason):
    # A path ignored by git would be dropped in silence and the payload would fail on the server.
    _repository(tmp_path)
    with pytest.raises(gpu_remote.ToolError, match=reason) as exc:
        gpu_remote.included_files(tmp_path, ["docs", path], lambda argv: gpu_remote._git(argv, tmp_path))
    assert exc.value.code == gpu_remote.EXIT_BUILD
    assert path in str(exc.value)


def test_root_selects_the_checkout_that_is_sent(monkeypatch, tmp_path, capsys):
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    seen = []
    monkeypatch.setattr(gpu_remote, "_run_id", lambda root: seen.append(root) or "R")
    monkeypatch.setattr(gpu_remote, "_launch", lambda *_: "/r/runs/R")
    monkeypatch.setattr(gpu_remote, "follow", lambda *_, **__: "finished")
    monkeypatch.setattr(gpu_remote, "_collect", lambda _r, _d, local, _o: seen.append(local) or 0)
    assert gpu_remote.main(["--root", str(tmp_path), "--command", "true"]) == 0
    assert seen == [tmp_path.resolve(), tmp_path.resolve() / gpu_remote.LOCAL_RUNS / "R"]
    with pytest.raises(SystemExit):
        gpu_remote._parse(["--root", str(tmp_path / "none")])
    assert "--root" in capsys.readouterr().err


def test_pruning_never_removes_a_run_that_is_still_going(tmp_path):
    # Newer runs must not push the directory of a long one, still going, out from under its feet.
    bash = _posix_bash()
    runs = tmp_path / "runs"
    for i, name in enumerate(("going", "crashed", "old", "new")):
        (runs / name).mkdir(parents=True)
        (runs / name / "pid").write_text("999999\n", encoding="utf-8")
        os.utime(runs / name, (1000 + i, 1000 + i))
    (runs / "old" / "exit_code").write_text("0\n", encoding="utf-8")
    os.utime(runs / "old", (1002, 1002))
    script = f"echo $$ > going/pid; touch -d @1000 going; {gpu_remote.prune_script(2)}"
    env = {**os.environ, "PATH": f"{Path(bash).parent}{os.pathsep}{os.environ.get('PATH', '')}"}
    proc = subprocess.run([bash, "-c", script], cwd=runs, env=env, capture_output=True, text=True, check=False)  # ruff: ignore[subprocess-without-shell-equals-true] - fixed argv
    assert proc.returncode == 0, proc.stderr
    assert sorted(p.name for p in runs.iterdir()) == ["going", "new"]


def test_bundle_holds_files_wheel_requirements_and_an_lf_script(tmp_path):
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_x.py").write_text("def test(): pass\n", encoding="utf-8")
    wheel = tmp_path / "pycryptoquant-0.1.0-py3-none-any.whl"
    wheel.write_bytes(b"PK")
    target = tmp_path / "bundle.tar.gz"
    gpu_remote.make_bundle(
        target,
        root=tmp_path,
        files=[Path("tests/test_x.py")],
        wheel=wheel,
        requirements="numpy==2.2\n",
        script="#!/usr/bin/env bash\r\necho hi\r\n",
    )
    with tarfile.open(target) as tar:
        names = set(tar.getnames())
        run_sh = tar.extractfile("run.sh")
        assert run_sh is not None
        assert run_sh.read() == b"#!/usr/bin/env bash\necho hi\n"
        assert tar.getmember("run.sh").mode == 0o755
    assert names == {"tests/test_x.py", "dist/pycryptoquant-0.1.0-py3-none-any.whl", "requirements.txt", "run.sh"}


# ---- following the log ----


class _FakeStream:
    def __init__(self, data: bytes, code: int) -> None:
        self.stdout = io.BufferedReader(io.BytesIO(data))  # type: ignore[arg-type]
        self.code = code

    def wait(self) -> int:
        return self.code

    def kill(self) -> None:
        pass


def test_follow_reconnects_from_the_received_offset():
    log = b"line 1\nline 2\nline 3\n"
    plan = [(log[:7], 255), (log[7:], gpu_remote._FINISHED)]
    offsets, received = [], []

    def open_stream(offset):
        offsets.append(offset)
        data, code = plan[len(offsets) - 1]
        return _FakeStream(data, code)

    outcome = gpu_remote.follow(open_stream, received.append, timeout=60, pause=0, sleep=lambda _: None)
    assert outcome == "finished"
    assert offsets == [0, 7]
    assert b"".join(received) == log


def test_follow_reports_a_vanished_run():
    outcome = gpu_remote.follow(lambda _: _FakeStream(b"", gpu_remote._VANISHED), lambda _: None, timeout=60)
    assert outcome == "vanished"


def test_follow_gives_up_after_the_retries():
    outcome = gpu_remote.follow(
        lambda _: _FakeStream(b"", 255), lambda _: None, timeout=60, retries=2, pause=0, sleep=lambda _: None
    )
    assert outcome == "lost"


@pytest.mark.parametrize(("data", "seconds"), [(b"x", 0.0), (b"", 3600.0)])
def test_follow_counts_only_drops_in_a_row(data, seconds):
    # 30 drops spread over a long run are not a lost run: output, or a connection that lasted, starts the count again.
    now, opened = [0.0], []

    def open_stream(offset):
        opened.append(offset)
        now[0] += seconds
        return _FakeStream(data, 255 if len(opened) < 6 else gpu_remote._FINISHED)

    outcome = gpu_remote.follow(
        open_stream, lambda _: None, timeout=1e6, retries=2, clock=lambda: now[0], sleep=lambda _: None
    )
    assert outcome == "finished"


def test_collect_of_a_lost_connection_says_that_the_run_goes_on(tmp_path, caplog):
    caplog.set_level(logging.INFO, logger="gpu_remote")
    assert gpu_remote._collect(_FakeRemote({}), "/r/runs/R", tmp_path, "lost") == gpu_remote.EXIT_LOST
    assert f"--attach {tmp_path.name}" in caplog.text


def test_follow_stops_at_the_timeout():
    now = iter([0.0, 0.0, 100.0])
    outcome = gpu_remote.follow(
        lambda _: _FakeStream(b"x", 255), lambda _: None, timeout=10, clock=lambda: next(now), sleep=lambda _: None
    )
    assert outcome == "timeout"


# ---- JUnit summary ----

_JUNIT = """<?xml version="1.0" encoding="utf-8"?>
<testsuites><testsuite name="pytest" errors="1" failures="1" skipped="1" tests="5" time="12.5">
<testcase classname="tests.test_backend" name="test_ok" time="1"/>
<testcase classname="tests.test_backend" name="test_bad" time="1"><failure message="x">boom</failure></testcase>
<testcase classname="tests.test_special" name="test_err" time="1"><error message="y">fixture</error></testcase>
<testcase classname="tests.test_special" name="test_skip" time="0"><skipped message="z"/></testcase>
<testcase classname="" name="tests.test_broken" time="0"><error message="collection failure">x</error></testcase>
</testsuite></testsuites>"""


def test_junit_summary_counts_and_names_the_failures():
    summary = gpu_remote.junit_summary(_JUNIT)
    assert (summary.tests, summary.failures, summary.errors, summary.skipped) == (5, 1, 1, 1)
    assert summary.failed == (
        "tests.test_backend::test_bad",
        "tests.test_special::test_err",
        "tests.test_broken",
    )
    assert summary.line() == "5 tests: 2 passed, 1 failed, 1 errors, 1 skipped in 12.5 s"


def test_run_script_recreates_a_venv_of_another_python():
    script = gpu_remote.run_script(venv="/v", python="3.13", pytest_argv=["-m", "gpu"])
    assert "sys.version_info[:2]" in script
    assert 'if [ "$HAVE" != 3.13 ]; then' in script
    assert 'venv --clear --python 3.13 "$VENV"' in script


def test_default_payload_sends_tests_tools_and_pyproject():
    assert gpu_remote.PAYLOAD_PATHS == ("tests", "tools", "pyproject.toml")

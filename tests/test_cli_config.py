"""``crypto-quant --version`` and the ``config`` commands."""

from __future__ import annotations

import json
import os
import subprocess
import sys

import pytest
import typer

import crypto_quant
from crypto_quant.cli import main
from crypto_quant.cli._app import guard, interactive
from crypto_quant.config.loader import profile_text
from crypto_quant.errors import ConfigError, ConfigMissingError, DataNotFoundError
from tests.conftest import edit, run


def test_version():
    assert run("--version").output.strip() == f"crypto-quant {crypto_quant.__version__}"


def test_help_of_a_command_is_plain():
    assert "--json" in run("config", "show", "--help").output


def test_main_runs_the_app(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["crypto-quant", "--version"])
    with pytest.raises(SystemExit) as stop:
        main()
    assert stop.value.code == 0
    assert capsys.readouterr().out.strip() == f"crypto-quant {crypto_quant.__version__}"


def test_show_prints_the_file_and_every_key(project):
    result = run("config", "show")
    assert result.exit_code == 0
    for text in (str(project / "config.toml"), "paths.store", '"data/store"', "compute.seed", "20260101"):
        assert text in result.stdout


def test_show_prints_the_bound_of_a_key(project):
    rows = [[cell.strip() for cell in line.split("|")[1:-1]] for line in run("config", "show").stdout.splitlines()]
    assert ["key", "value", "bound"] in rows
    assert ["http.requests_per_second", "5", "at least 0.1, at most 20"] in rows
    assert ["http.max_hold_s", "86400", "at most 604800"] in rows
    assert ["compute.n_jobs", "1", "at least 1"] in rows
    assert ["mode", '"paper"', ""] in rows


def test_show_prints_values_of_the_file_as_plain_text(project):
    edit(project, '"data/store"', '"[red]data[/red]"')
    assert "[red]data[/red]" in run("config", "show").stdout


def test_show_json_has_values_and_source_but_no_secret(project):
    (project / ".env").write_text("K=hunter2\n")
    result = run("config", "show", "--json")
    assert json.loads(result.output)["values"]["mode"] == "paper"
    assert "hunter2" not in result.output
    assert json.loads(result.stdout)["source"] == str(project / "config.toml")


@pytest.mark.parametrize("command", [("show",), ("show", "--json"), ("diff",), ("diff", "--json")])
def test_no_command_prints_a_variable(project, monkeypatch, command):
    monkeypatch.setenv("BINANCE_API_KEY", "marker-of-environment")
    (project / ".env").write_text("BINANCE_API_SECRET=marker-of-file\n")
    result = run("config", *command)
    assert result.exit_code == 0
    assert "marker-of" not in result.stdout + result.stderr


def test_show_takes_the_file_of_the_option(project):
    (project / "config.toml").rename(project / "other.toml")
    result = run("config", "show", "--config", "other.toml", "--json")
    assert json.loads(result.stdout)["source"] == str(project / "other.toml")


def test_diff_lists_only_changes(project):
    edit(project, "seed = 20260101", "seed = 7")
    assert json.loads(run("config", "diff", "--json").output) == [
        {"key": "compute.seed", "yours": 7, "shipped": 20260101}
    ]


def test_diff_as_a_table(project):
    edit(project, "seed = 20260101", "seed = 7")
    out = run("config", "diff").stdout
    assert "compute.seed" in out
    assert "20260101" in out
    assert "paths.store" not in out


def test_diff_of_the_shipped_file(project):
    assert json.loads(run("config", "diff", "--json").stdout) == []
    assert run("config", "diff").stdout.strip() == "no differences from the shipped profile"


def test_profile_prints_the_shipped_file(empty_folder):
    result = run("config", "profile")
    assert result.exit_code == 0
    assert result.stdout == profile_text()


@pytest.mark.parametrize("command", ["show", "diff"])
def test_exit_code_3_without_a_traceback(project, command):
    edit(project, "seed", "sede")
    result = run("config", command)
    assert result.exit_code == 3
    assert "Traceback" not in result.output
    assert "compute.sede" in result.output
    assert result.stdout == ""
    assert "compute.sede" in result.stderr


def test_missing_file_in_a_script(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    result = run("config", "show")
    assert result.exit_code == 3
    assert "crypto-quant init" in result.output


@pytest.mark.parametrize(("error", "code"), [(ConfigError, 3), (ConfigMissingError, 3), (DataNotFoundError, 1)])
def test_guard_turns_package_errors_into_exit_codes(capsys, error, code):
    with pytest.raises(typer.Exit) as stop, guard():
        raise error("[bold]the message")
    assert stop.value.exit_code == code
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == "error: [bold]the message\n"


def test_guard_lets_other_errors_pass():
    with pytest.raises(KeyError), guard():
        raise KeyError("x")


class _Stream:
    def __init__(self, terminal):
        self.terminal = terminal

    def isatty(self):
        return self.terminal


@pytest.mark.parametrize(
    ("stdin", "stdout", "expected"),
    [(True, True, True), (False, True, False), (True, False, False), (None, True, False)],
)
def test_interactive_needs_a_terminal_on_both_sides(monkeypatch, stdin, stdout, expected):
    monkeypatch.setattr(sys, "stdin", None if stdin is None else _Stream(stdin))
    monkeypatch.setattr(sys, "stdout", _Stream(stdout))
    assert interactive() is expected


def _python(code, *args, **env):
    return subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true]
        [sys.executable, "-c", code, *args], capture_output=True, check=False, env={**os.environ, **env}
    )


@pytest.mark.parametrize("command", [("show",), ("show", "--json"), ("diff",), ("diff", "--json")])
def test_output_in_a_narrow_cp1252_pipe(project, command):
    store = "dados-ação-日本-" + "x" * 100
    edit(project, '"data/store"', f'"{store}"')
    result = _python(
        "from crypto_quant.cli import main; main()", "config", *command, PYTHONIOENCODING="cp1252", COLUMNS="20"
    )
    assert result.returncode == 0, result.stderr
    assert b"\x1b" not in result.stdout
    if "--json" in command:
        document = json.loads(result.stdout.decode("ascii"))
        values = document["values"]["paths"] if command[0] == "show" else {"store": document[0]["yours"]}
        assert values["store"] == store
    else:
        assert b"x" * 100 in result.stdout


def test_importing_the_package_does_not_import_typer():
    code = "import sys, crypto_quant, crypto_quant.cli; assert 'typer' not in sys.modules"
    assert _python(code).returncode == 0

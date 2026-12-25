"""``crypto-quant doctor`` on real files."""

from __future__ import annotations

import os
import subprocess
import sys
import tomllib
from dataclasses import replace
from functools import partial

import pytest

from crypto_quant.cli import config_cmds
from crypto_quant.config.loader import load_settings, profile_text
from crypto_quant.config.schema import SCHEMA, Key
from tests.conftest import run

GOOD = profile_text().encode()
BROKEN = GOOD.replace(b"seed =", b"sede =").replace(b'device = "cpu"', b'# MARKER\ndevice = "cpu"')


@pytest.fixture
def terminal(monkeypatch):
    monkeypatch.setattr(config_cmds, "interactive", lambda: True)


@pytest.fixture
def config(empty_folder):
    path = empty_folder / "config.toml"
    path.write_bytes(BROKEN)
    return path


def backups(path):
    return sorted(path.parent.glob("config.toml.bak-*"))


def test_answer_no_writes_nothing(config, terminal):
    result = run("doctor", input="n\n")
    assert result.exit_code == 3
    assert "+seed =" in result.stdout
    assert "renamed sede to seed" in result.stdout
    assert "nothing was written" in result.stdout
    assert config.read_bytes() == BROKEN
    assert backups(config) == []


@pytest.mark.parametrize("answer", ["", "\n"], ids=["ended", "default"])
def test_no_answer_writes_nothing(config, terminal, answer):
    result = run("doctor", input=answer)
    assert result.exit_code == 3
    assert ("no answer: nothing was written" in result.stdout) is (answer == "")
    assert "nothing was written" in result.stdout
    assert config.read_bytes() == BROKEN
    assert backups(config) == []


def test_answer_yes_writes_the_file_and_the_backup(config, terminal):
    result = run("doctor", input="y\n")
    assert result.exit_code == 0, result.output
    assert config.read_bytes() == GOOD.replace(b'device = "cpu"', b'# MARKER\ndevice = "cpu"')
    (backup,) = backups(config)
    assert backup.read_bytes() == BROKEN
    assert backup.name in result.stdout


def test_a_repair_that_leaves_something_open_exits_3(config, terminal):
    config.write_bytes(BROKEN.replace(b'mode = "paper"', b'mode = "live"'))
    result = run("doctor", input="y\n")
    assert result.exit_code == 3
    assert "you have to decide" in result.stdout
    assert b"seed =" in config.read_bytes()
    assert b'mode = "live"' in config.read_bytes()


def test_only_things_to_decide_are_listed_without_a_question(config, terminal):
    text = GOOD.replace(b'mode = "paper"', b'mode = "live"')
    config.write_bytes(text)
    result = run("doctor")
    assert result.exit_code == 3
    assert "line 4: mode" in result.stdout
    assert "?" not in result.stdout.split("mode:")[0]
    assert config.read_bytes() == text
    assert backups(config) == []


@pytest.mark.parametrize("args", [("--check",), ()], ids=["check", "no terminal"])
def test_check_changes_nothing_and_prints_no_line_of_the_file(config, args, monkeypatch):
    monkeypatch.setattr(config_cmds, "interactive", lambda: bool(args))
    result = run("doctor", *args, input="y\n")
    assert result.exit_code == 3
    assert "renamed sede to seed" in result.stdout
    assert "MARKER" not in result.stdout + result.stderr
    assert "20260101" not in result.stdout + result.stderr
    assert config.read_bytes() == BROKEN
    assert backups(config) == []


def test_check_gives_the_line_of_the_file_as_it_is(config):
    text = GOOD.replace(b"n_jobs = 1\n", b"n_jobs = 1\nx = 1\n")
    text = b"\n".join(line for line in text.split(b"\n") if not line.startswith(b"store ="))  # added again, above x
    config.write_bytes(text)
    number = text.split(b"\n").index(b"x = 1") + 1
    assert f"line {number}: compute.x" in run("doctor", "--check").stdout


@pytest.mark.parametrize("args", [("--check",), ()])
def test_a_good_file(config, terminal, args):
    config.write_bytes(GOOD)
    result = run("doctor", *args)
    assert result.exit_code == 0
    assert "nothing to repair" in result.stdout
    assert config.read_bytes() == GOOD


def test_crlf_and_a_byte_order_mark(config, terminal):
    config.write_bytes(b"\xef\xbb\xbf" + BROKEN.replace(b"\n", b"\r\n"))
    assert run("doctor", input="y\n").exit_code == 0
    written = config.read_bytes()
    assert b"\r\r\n" not in written
    assert not written.startswith(b"\xef\xbb\xbf")
    assert b"\n" not in written.replace(b"\r\n", b"")
    assert load_settings(config).values["compute"]["seed"] == 20260101


def test_a_failed_write_leaves_the_file(config, terminal, monkeypatch):
    def fail(*args):
        raise PermissionError(13, "Access is denied")

    monkeypatch.setattr(os, "replace", fail)
    result = run("doctor", input="y\n")
    assert result.exit_code == 3
    assert "Access is denied" in result.stderr
    assert "Traceback" not in result.output
    assert config.read_bytes() == BROKEN


def test_a_file_that_changed_while_doctor_asked(config, terminal, monkeypatch):
    def edit_then_agree(*args, **kwargs):
        config.write_bytes(GOOD)
        return True

    monkeypatch.setattr(config_cmds.typer, "confirm", edit_then_agree)
    result = run("doctor")
    assert result.exit_code == 3
    assert "changed" in result.stderr
    assert config.read_bytes() == GOOD
    assert backups(config) == []


def test_a_file_that_is_not_toml(config, terminal):
    config.write_bytes(b"mode = [ MARKER\n")
    result = run("doctor")
    assert result.exit_code == 3
    assert "line 1: Not valid TOML" in result.stdout
    assert "MARKER" not in result.output
    assert "Run `crypto-quant doctor`" not in result.output


def test_a_missing_file_is_not_repaired(empty_folder, terminal):
    result = run("doctor")
    assert result.exit_code == 3
    assert "crypto-quant init" in result.stderr
    assert list(empty_folder.iterdir()) == []


def test_the_file_of_the_option(config):
    config.rename(config.parent / "other.toml")
    result = run("doctor", "--check", "--config", "other.toml")
    assert result.exit_code == 3
    assert "other.toml" in result.stdout


@pytest.mark.parametrize("args", [(), ("--check",)])
def test_standard_streams_at_the_null_device(config, args):
    """On Windows the null device says that it is a terminal."""
    result = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true]
        [sys.executable, "-c", "from crypto_quant.cli import main; main()", "doctor", *args],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        check=False,
    )
    assert result.returncode == 3, result.stderr
    assert b"Traceback" not in result.stderr
    assert config.read_bytes() == BROKEN
    assert backups(config) == []


def test_the_access_rights_are_named_on_windows(config, terminal):
    result = run("doctor", input="y\n")
    assert result.exit_code == 0
    assert ("take the access rights of the folder" in result.stdout) is (sys.platform == "win32")


@pytest.fixture
def offered(empty_folder, monkeypatch):
    """A valid file without a table that the profile has, which doctor offers to add."""
    named = {"providers": {"binance": {"enabled": Key("bool", "Use this source", protected=True)}}}
    schema = replace(SCHEMA, named=named)
    monkeypatch.setattr(config_cmds, "SCHEMA", schema)
    monkeypatch.setattr(config_cmds, "load_settings", partial(load_settings, schema=schema))
    monkeypatch.setattr(config_cmds, "profile_text", lambda: profile_text() + "\n[providers.binance]\nenabled = true\n")
    path = empty_folder / "config.toml"
    path.write_bytes(GOOD)
    return path


@pytest.mark.parametrize(
    ("args", "answer"), [(("--check",), None), ((), "n\n"), ((), None)], ids=["check", "no", "ended"]
)
def test_an_offer_alone_does_not_make_the_file_wrong(offered, terminal, args, answer):
    result = run("doctor", *args, input=answer)
    assert result.exit_code == 0, result.output
    assert "added the table [providers.binance], switched off" in result.stdout
    assert "checks of the machine:" in result.stdout
    assert offered.read_bytes() == GOOD


def test_an_offer_that_is_taken_is_written(offered, terminal):
    result = run("doctor", input="y\n")
    assert result.exit_code == 0, result.output
    assert tomllib.loads(offered.read_text(encoding="utf-8"))["providers"]["binance"] == {"enabled": False}


def test_an_offer_without_a_terminal_writes_nothing(offered, monkeypatch):
    monkeypatch.setattr(config_cmds, "interactive", lambda: False)
    result = run("doctor")
    assert result.exit_code == 0, result.output
    assert offered.read_bytes() == GOOD

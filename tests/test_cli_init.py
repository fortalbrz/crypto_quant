"""``crypto-quant init``, and the offer to run it when the file is missing."""

from __future__ import annotations

import os
import subprocess
import sys
import tomllib
from dataclasses import replace
from pathlib import Path

import pytest
import typer

from crypto_quant.cli import config_cmds
from crypto_quant.cli.config_cmds import DEMO_EXPLAINED, FIRST_QUESTION, LIVE_EXPLAINED, SAME_FILE
from crypto_quant.config import wizard
from crypto_quant.config.loader import profile_text
from crypto_quant.config.schema import SCHEMA, Key
from crypto_quant.config.wizard import default_answers
from crypto_quant.providers.binance import BinanceProvider
from crypto_quant.providers.deribit import DeribitProvider
from tests.config_samples import SAMPLE, SAMPLE_TEXT
from tests.conftest import run

LAST_QUESTION = "Write this file?"
YES = "\n\n\n\ny\n"  # every default, then yes


@pytest.fixture
def terminal(monkeypatch):
    monkeypatch.setattr(config_cmds, "interactive", lambda: True)


@pytest.fixture
def with_variable(monkeypatch):
    """A profile and a schema that name the variable K, which the shipped profile does not."""
    text = SAMPLE_TEXT.replace("enabled = false", "enabled = true").replace('api_key_env = ""', 'api_key_env = "K"')
    monkeypatch.setattr(wizard, "profile_text", lambda: text)
    monkeypatch.setattr(wizard, "SCHEMA", SAMPLE)
    return text


def written(folder, name="config.toml"):
    return tomllib.loads((folder / name).read_text(encoding="utf-8"))


def test_defaults_write_the_profile_byte_for_byte(empty_folder):
    result = run("init", "--defaults")
    assert result.exit_code == 0, result.output
    assert (empty_folder / "config.toml").read_bytes() == profile_text().encode()
    assert str(empty_folder / "config.toml") in result.output
    assert "crypto-quant doctor" in result.output
    assert FIRST_QUESTION not in result.output
    assert [path.name for path in empty_folder.iterdir()] == ["config.toml"]


def test_the_default_answers_write_the_profile(empty_folder):
    result = run("init", input=YES)
    assert result.exit_code == 0, result.output
    assert (empty_folder / "config.toml").read_bytes() == profile_text().encode()
    assert "--extra" not in result.output
    assert result.output.index(str(empty_folder / "config.toml")) < result.output.index(FIRST_QUESTION)
    assert SAME_FILE in result.output


def test_the_answers_are_written(empty_folder):
    result = run("init", input="study\nD:\\data\\store\ncuda\n4\ny\n")
    assert result.exit_code == 0, result.output
    data = written(empty_folder)
    assert data["paths"]["store"] == "D:\\data\\store"
    assert (data["compute"]["device"], data["compute"]["n_jobs"]) == ("cuda", 4)
    assert "in the source checkout, run `uv sync --inexact --extra gpu`" in result.output
    assert "pip install" not in result.output
    assert "PyCryptoQuant" not in result.output


@pytest.mark.parametrize(
    "answers",
    [
        ["nothing", "[red]", "study", "unset", "a\x07b", "[/]", "gpu", "unset", "cpu", "x", "1.5", "0", "9" * 5000],
        ['"', "[bold]", "paper", "unset", "[/]", "cpu", "-1"],
    ],
)
def test_a_wrong_answer_is_asked_again(empty_folder, answers):
    result = run("init", input="\n".join([*answers, "2", "y", ""]))
    assert result.exit_code == 0, result.output
    assert written(empty_folder)["compute"]["n_jobs"] == 2
    assert "Traceback" not in result.output


@pytest.mark.parametrize(("goal", "explained"), [("live", LIVE_EXPLAINED), ("demo", DEMO_EXPLAINED)])
def test_live_is_explained_and_not_offered(empty_folder, goal, explained):
    result = run("init", input=f"{goal}\nstudy\n\n\n\nn\n")
    assert explained in result.output
    assert result.output.count(FIRST_QUESTION) == 2
    assert "max_daily_loss" not in result.output


def test_the_file_is_shown_before_it_is_written(empty_folder):
    result = run("init", input="\n\n\n\nn\n")
    assert result.exit_code == 1
    assert result.output.index(profile_text()) < result.output.index(LAST_QUESTION)
    assert "nothing was written" in result.output
    assert list(empty_folder.iterdir()) == []


def test_the_last_answer_is_no_by_default(empty_folder):
    assert run("init", input="\n\n\n\n\n").exit_code == 1
    assert list(empty_folder.iterdir()) == []


@pytest.mark.parametrize("given", range(5))
def test_the_end_of_the_input_writes_nothing(empty_folder, given):
    result = run("init", input="\n" * given)
    assert result.exit_code == 1
    assert "nothing was written" in result.output
    assert "Traceback" not in result.output
    assert list(empty_folder.iterdir()) == []


def test_ctrl_c_writes_nothing(empty_folder, monkeypatch):
    def interrupt(*args, **kwargs):
        raise typer.Abort

    monkeypatch.setattr(typer, "confirm", interrupt)
    result = run("init", input="\n\n\n\n")
    assert result.exit_code == 1
    assert "nothing was written" in result.output
    assert list(empty_folder.iterdir()) == []


@pytest.mark.parametrize("args", [(), ("--defaults",)])
def test_an_existing_file_is_never_overwritten(project, args):
    before = (project / "config.toml").read_bytes()
    result = run("init", *args, input=YES)
    assert result.exit_code == 5
    assert (project / "config.toml").read_bytes() == before
    assert "doctor" in result.output
    assert FIRST_QUESTION not in result.output


def test_a_folder_in_the_way(empty_folder):
    (empty_folder / "config.toml").mkdir()
    result = run("init")
    assert result.exit_code == 5
    assert "folder" in result.output
    assert FIRST_QUESTION not in result.output


def test_a_file_that_appears_while_init_asks(empty_folder, monkeypatch):
    def create_then_agree(*args, **kwargs):
        (empty_folder / "config.toml").write_bytes(b"theirs")
        return True

    monkeypatch.setattr(typer, "confirm", create_then_agree)
    result = run("init", input="\n\n\n\n")
    assert result.exit_code == 5
    assert (empty_folder / "config.toml").read_bytes() == b"theirs"


def test_a_missing_folder_is_not_created(empty_folder):
    result = run("init", "--config", "gone/config.toml")
    assert result.exit_code == 3
    assert "no folder" in result.output
    assert FIRST_QUESTION not in result.output
    assert list(empty_folder.iterdir()) == []


def test_the_option_wins_over_the_variable(empty_folder, monkeypatch):
    monkeypatch.setenv("CRYPTO_QUANT_CONFIG", "from-variable.toml")
    result = run("init", "--defaults", "--config", "my file.toml")
    assert result.exit_code == 0, result.output
    assert (empty_folder / "my file.toml").exists()
    assert f'crypto-quant doctor --config "{empty_folder / "my file.toml"}"' in result.output
    assert run("init", "--defaults").exit_code == 0
    assert sorted(path.name for path in empty_folder.iterdir()) == ["from-variable.toml", "my file.toml"]


def test_env_file_gets_names_only_and_is_private(empty_folder, with_variable, monkeypatch):
    monkeypatch.setenv("K", "marker-of-environment")
    result = run("init", input="\n\n\n\ny\ny\n")
    assert result.exit_code == 0, result.output
    env = empty_folder / ".env"
    assert "K=" in env.read_text(encoding="utf-8").splitlines()
    assert b"\r" not in env.read_bytes()
    assert "marker" not in result.output + env.read_text(encoding="utf-8")
    if os.name != "nt":
        assert env.stat().st_mode & 0o777 == 0o600


def test_env_file_can_be_declined(empty_folder, with_variable):
    assert run("init", input="\n\n\n\ny\n\n").exit_code == 0
    assert [path.name for path in empty_folder.iterdir()] == ["config.toml"]


def test_the_end_of_the_input_at_the_env_question_writes_nothing(empty_folder, with_variable):
    result = run("init", input=YES)
    assert result.exit_code == 1
    assert list(empty_folder.iterdir()) == []


def test_an_existing_env_file_keeps_its_bytes(empty_folder, with_variable):
    (empty_folder / ".env").write_bytes(b"K=hunter2\r\n")
    result = run("init", input=YES)
    assert result.exit_code == 0, result.output
    assert ".env" not in result.output
    assert "hunter2" not in result.output
    assert (empty_folder / ".env").read_bytes() == b"K=hunter2\r\n"


def test_an_env_file_that_appears_while_init_asks(empty_folder, with_variable, monkeypatch):
    def create_then_agree(question, **kwargs):
        if ".env" in question:  # the file comes after init has looked for it
            (empty_folder / ".env").write_bytes(b"theirs")
        return True

    monkeypatch.setattr(typer, "confirm", create_then_agree)
    result = run("init", input="\n\n\n\n")
    assert result.exit_code == 5
    assert (empty_folder / ".env").read_bytes() == b"theirs"
    assert (empty_folder / "config.toml").exists()  # written before, and complete


def test_defaults_write_no_env_file(empty_folder, with_variable):
    assert run("init", "--defaults").exit_code == 0
    assert [path.name for path in empty_folder.iterdir()] == ["config.toml"]


def test_a_pasted_key_is_named_by_its_path_only(empty_folder, with_variable, monkeypatch):
    text = with_variable.replace('api_key_env = "K"', 'api_key_env = "sk-AbC123secret"')
    monkeypatch.setattr(wizard, "profile_text", lambda: text)
    result = run("init", "--defaults")
    assert result.exit_code == 0, result.output
    assert "providers.deribit.api_key_env" in result.output
    assert "AbC123" not in result.output


@pytest.mark.parametrize("command", [("config", "show"), ("config", "diff"), ("doctor",)])
def test_a_command_without_a_file_offers_init_in_a_terminal(empty_folder, terminal, command):
    result = run(*command, input=f"y\n{YES}")
    assert result.exit_code == 0, result.output
    assert "`init`" in result.stdout
    assert (empty_folder / "config.toml").read_bytes() == profile_text().encode()
    after = result.stdout.split(LAST_QUESTION)[1]
    assert {"show": "compute.seed", "diff": "no differences", "doctor": "checks of the machine"}[command[-1]] in after


def test_the_offer_writes_the_named_file(empty_folder, terminal):
    result = run("config", "show", "--config", "other.toml", input=f"y\n{YES}")
    assert result.exit_code == 0, result.output
    assert [path.name for path in empty_folder.iterdir()] == ["other.toml"]


@pytest.mark.parametrize("command", [("config", "show"), ("config", "diff"), ("doctor",)])
@pytest.mark.parametrize("answer", ["n\n", "\n", ""], ids=["no", "default", "ended"])
def test_the_offer_declined(empty_folder, terminal, command, answer):
    result = run(*command, input=answer)
    assert result.exit_code == 3
    assert "Run `crypto-quant init`" in result.stderr
    assert "Traceback" not in result.output
    assert list(empty_folder.iterdir()) == []


@pytest.mark.parametrize("command", [("config", "show"), ("config", "diff"), ("doctor",)])
def test_without_a_terminal_nothing_is_asked(empty_folder, command):
    result = run(*command, input="y\n")
    assert result.exit_code == 3
    assert result.stdout == ""
    assert "crypto-quant init" in result.stderr


@pytest.mark.parametrize(
    "command",
    [("config", "show", "--json"), ("config", "diff", "--json"), ("doctor", "--json"), ("doctor", "--check")],
)
def test_no_offer_for_a_script(empty_folder, terminal, command):
    result = run(*command, input="y\n")
    assert result.exit_code == 3
    assert result.stdout == ""


def test_no_offer_for_another_error(project, terminal):
    (project / "config.toml").write_text("[broken\n", encoding="utf-8")
    result = run("config", "show", input="y\n")
    assert result.exit_code == 3
    assert "`init`" not in result.stdout


def test_no_offer_when_something_is_there(empty_folder, terminal):
    (empty_folder / "config.toml").mkdir()
    result = run("config", "show", input="y\n")
    assert result.exit_code == 3
    assert result.stdout == ""


def test_input_that_is_not_text_is_asked_again(tmp_path):
    result = subprocess.run(
        [sys.executable, "-c", "from crypto_quant.cli import main; main()", "init"],
        input=b"\n\x81\ngood\n\n\ny\n",
        capture_output=True,
        check=False,
        cwd=tmp_path,
        env={**os.environ, "PYTHONIOENCODING": "cp1252"},
    )
    assert result.returncode == 0, result.stderr
    assert tomllib.loads((Path(tmp_path) / "config.toml").read_text(encoding="utf-8"))["paths"]["store"] == "good"


def test_importing_the_package_does_not_import_the_wizard():
    code = "import sys, crypto_quant; assert 'crypto_quant.config.wizard' not in sys.modules"
    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0  # ruff: ignore[subprocess-without-shell-equals-true]


@pytest.mark.parametrize("command", [("config", "show"), ("doctor",)])
def test_the_input_ends_after_the_offer_was_accepted(empty_folder, terminal, command):
    result = run(*command, input="y\n")
    assert result.exit_code == 1
    assert "nothing was written" in result.output
    assert "Traceback" not in result.output
    assert list(empty_folder.iterdir()) == []


@pytest.mark.parametrize(
    ("typed", "store"),
    [
        ('"D:\\a b"', "D:\\a b"),
        ("'D:\\a b'", "D:\\a b"),
        ('  " D:\\a b "  ', "D:\\a b"),
        ('""', "data/store"),
        ("'  '", "data/store"),
        ('"', '"'),
        ("\"a'", "\"a'"),
        ('""a""', '"a"'),
    ],
)
def test_the_quotes_around_a_pasted_path_are_taken_off(empty_folder, typed, store):
    result = run("init", input=f"\n{typed}\n\n\ny\n")
    assert result.exit_code == 0, result.output
    assert written(empty_folder)["paths"]["store"] == store


def test_a_tab_is_explained_without_advice_on_toml(empty_folder):
    result = run("init", input="\na\tb\ngood\n\n\ny\n")
    assert result.exit_code == 0, result.output
    assert "paths.store holds a control character" in result.output
    assert "single quotes" not in result.output
    assert written(empty_folder)["paths"]["store"] == "good"


# The test runner gives each command its own standard input, so a closed one needs a process of its own.
CLOSED = """
import sys
from crypto_quant.cli import config_cmds, main
sys.stdin = None  # as Python leaves it for `crypto-quant init <&-`
if sys.argv.pop(1) == "terminal":
    config_cmds.interactive = lambda: True
main()
"""


@pytest.mark.parametrize(
    ("terminal_", "command", "code", "said"),
    [
        ("pipe", ("init",), 1, b"nothing was written"),
        ("pipe", ("config", "show"), 3, b"crypto-quant init"),
        ("terminal", ("config", "show"), 3, b"crypto-quant init"),
    ],
)
def test_a_closed_input_is_an_ended_one(tmp_path, terminal_, command, code, said):
    result = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true]
        [sys.executable, "-c", CLOSED, terminal_, *command], capture_output=True, check=False, cwd=tmp_path
    )
    assert result.returncode == code, result.stderr
    assert said in result.stdout + result.stderr
    assert b"Traceback" not in result.stderr
    assert list(tmp_path.iterdir()) == []


def test_a_key_of_a_named_table_is_asked(monkeypatch):
    named = {"providers": {"binance": {"enabled": Key("bool", "Use the data of this venue", protected=True)}}}
    monkeypatch.setattr(config_cmds, "SCHEMA", replace(SCHEMA, named=named))
    asked = []
    monkeypatch.setattr(config_cmds, "_answer", lambda question, default: asked.append((question, default)) or default)
    answers = default_answers()
    assert config_cmds._ask_key("providers.binance.enabled", "true", lambda typed: answers) == answers
    assert asked == [("Use the data of this venue", "true")]


def test_init_shows_the_terms_of_binance(empty_folder):
    result = run("init", "--defaults")
    assert result.exit_code == 0, result.output
    for licence in BinanceProvider.licences.values():
        assert licence.terms_url in result.stdout


def test_the_wizard_shows_the_terms_before_it_asks_to_write(terminal, empty_folder):
    result = run("init", input=YES)
    assert result.exit_code == 0, result.output
    assert result.stdout.index(BinanceProvider.licences["archive"].terms_url) < result.stdout.index(LAST_QUESTION)


def test_init_shows_the_terms_of_deribit_and_writes_no_date(empty_folder):
    result = run("init", "--defaults")
    assert result.exit_code == 0, result.output
    assert DeribitProvider.licences["rest"].terms_url in result.stdout
    written = tomllib.loads((empty_folder / "config.toml").read_text(encoding="utf-8"))
    assert written["providers"]["deribit"] == {"enabled": False, "accept_terms": ""}

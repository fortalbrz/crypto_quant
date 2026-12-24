"""The .env file and the values that must never be shown."""

from __future__ import annotations

import logging
import os
import pickle  # ruff: ignore[suspicious-pickle-import]
import sys
from pathlib import Path

import pytest

from crypto_quant.config import secrets
from crypto_quant.config.secrets import LIVE_ACCOUNT, Env, Secret, read_env
from crypto_quant.errors import ConfigError


def value(env: Env, name: str) -> str:
    secret = env.get(name)
    assert secret is not None
    return secret.reveal()


def write(folder, text):
    (folder / ".env").write_text(text, encoding="utf-8")


def test_no_file_is_silent(tmp_path, caplog):
    with caplog.at_level(logging.DEBUG):
        assert read_env(tmp_path, {}).names() == ()
    assert caplog.records == []


def test_the_real_environment_wins_and_is_not_changed(tmp_path):
    write(tmp_path, "A=file\nB=file\n")
    environ = {"A": "real"}
    env = read_env(tmp_path, environ)
    found = (value(env, "A"), env.origin("A"), value(env, "B"), env.origin("B"))
    assert found == ("real", "environment", "file", "file")
    assert environ == {"A": "real"}


def test_an_empty_variable_of_the_environment_counts_as_not_set(tmp_path):
    write(tmp_path, "A=file\n")
    env = read_env(tmp_path, {"A": "", "B": ""})
    assert (value(env, "A"), env.origin("A")) == ("file", "file")
    assert env.get("B") is None
    assert env.origin("B") is None


def test_an_empty_value_in_the_file_counts_as_not_set(tmp_path):
    write(tmp_path, "A=\n")
    env = read_env(tmp_path, {})
    assert env.names() == ("A",)
    assert env.get("A") is None
    assert env.origin("A") is None


def test_a_line_without_equals_counts_as_not_set_and_is_not_listed(tmp_path):
    write(tmp_path, "hunter2\nB=1\n")  # a key pasted alone on a line
    env = read_env(tmp_path, {})
    assert env.get("hunter2") is None
    assert env.origin("hunter2") is None
    assert env.names() == ("B",)
    assert "hunter2" not in repr(env)


def test_a_line_that_cannot_be_parsed_is_not_quoted_in_the_log(tmp_path, caplog):
    write(tmp_path, 'K="hunter2\nB=1\n')
    read_env(tmp_path, {})
    assert "could not parse" in caplog.text
    assert "hunter2" not in caplog.text


def test_a_byte_order_mark_is_skipped(tmp_path):
    (tmp_path / ".env").write_bytes(b"\xef\xbb\xbfA=1\n")
    assert value(read_env(tmp_path, {}), "A") == "1"


def test_a_dollar_in_a_secret_is_kept(tmp_path):
    write(tmp_path, "K=pa$HOME${A}\n")
    assert value(read_env(tmp_path, {"HOME": "x", "A": "y"}), "K") == "pa$HOME${A}"


def test_only_the_given_folder_is_read(tmp_path):
    write(tmp_path, "A=parent\n")
    child = tmp_path / "child"
    child.mkdir()
    assert read_env(child, {}).get("A") is None


@pytest.mark.parametrize("name", [LIVE_ACCOUNT, LIVE_ACCOUNT.lower()])
def test_live_account_in_the_file_is_ignored_with_a_warning(tmp_path, caplog, name):
    write(tmp_path, f"{name}=acc-77\n")
    env = read_env(tmp_path, {})
    assert env.get(LIVE_ACCOUNT) is None
    assert env.origin(LIVE_ACCOUNT) is None
    assert env.names() == ()
    assert "ignored" in caplog.text
    assert "acc-77" not in caplog.text


def test_live_account_is_taken_from_the_real_environment(tmp_path):
    write(tmp_path, f"{LIVE_ACCOUNT}=other\n")
    env = read_env(tmp_path, {LIVE_ACCOUNT: "acc-77"})
    assert (value(env, LIVE_ACCOUNT), env.origin(LIVE_ACCOUNT)) == ("acc-77", "environment")


def test_names_of_the_environment_follow_the_platform(tmp_path, monkeypatch):
    monkeypatch.setenv("CQ_TEST_KEY", "x")
    found = read_env(tmp_path, os.environ).get("Cq_Test_Key")
    assert (found is not None) == (sys.platform == "win32")


def test_secrets_do_not_leak(tmp_path):
    write(tmp_path, "K=hunter2\n")
    env = read_env(tmp_path, {"R": "hunter2"})
    secret = env.get("K")
    assert secret is not None
    assert repr(secret) == str(secret) == f"{secret}" == "Secret(***)"
    assert "hunter2" not in f"{env!r} {env}"
    assert "K" in repr(env)
    assert not hasattr(secret, "__dict__")
    assert not hasattr(env, "__dict__")
    assert secret != "hunter2"


def test_secrets_survive_a_trip_to_a_worker():
    assert pickle.loads(pickle.dumps(Secret("hunter2"))).reveal() == "hunter2"  # ruff: ignore[suspicious-pickle-usage]


def test_a_file_that_is_not_utf8_says_how_to_save_it(tmp_path):
    (tmp_path / ".env").write_bytes("K=hunter2\n".encode("utf-16"))
    with pytest.raises(ConfigError, match="UTF-8") as caught:
        read_env(tmp_path, {})
    assert str(tmp_path / ".env") in str(caught.value)
    assert caught.value.__context__ is None
    assert caught.value.__cause__ is None
    assert "hunter2" not in str(caught.value)


def test_a_file_that_cannot_be_read_is_a_configuration_error(tmp_path, monkeypatch):
    def refuse(*args, **kwargs):
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(secrets, "dotenv_values", refuse)
    with pytest.raises(ConfigError, match="Permission denied") as caught:
        read_env(tmp_path, {})
    assert caught.value.__context__ is None


def test_a_padded_key_pasted_alone_is_not_shown(tmp_path):
    write(tmp_path, "c2VjcmV0a2V5==\ncGFzdGVka2V5=\nB=1\nC==x\n")  # base64 keys pasted alone, two names beside them
    env = read_env(tmp_path, {})
    assert env.names() == ("cGFzdGVka2V5", "B")
    assert repr(env) == "Env(file names=('B',))"
    assert value(env, "c2VjcmV0a2V5") == "="
    assert (value(env, "C"), env.origin("C")) == ("=x", "file")


@pytest.mark.parametrize("folder", ["a\0b", "x" * 40_000], ids=["null-character", "too-long"])
def test_a_folder_name_the_system_refuses_is_a_configuration_error(folder):
    failure = None
    try:
        read_env(Path(folder), {})
    except ConfigError as error:
        failure = error
    # Only some systems refuse the long name; none may let another error out.
    assert failure is None or (failure.__context__ is None and failure.__cause__ is None)
    assert failure is not None or "\0" not in folder

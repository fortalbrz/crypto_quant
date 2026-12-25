"""Finding, reading and freezing the TOML file."""

from __future__ import annotations

import errno
import pickle  # ruff: ignore[suspicious-pickle-import]
import subprocess
import sys
from pathlib import Path

import pytest

import crypto_quant
from crypto_quant.config.loader import (
    CONFIG_ENV,
    ConfigInvalidError,
    Settings,
    load_settings,
    locate,
    profile_text,
    read_document,
)
from crypto_quant.errors import ConfigError, ConfigMissingError
from tests.config_samples import SAMPLE, SAMPLE_TEXT


def write(path, text=None):
    path.write_text(profile_text() if text is None else text, encoding="utf-8")
    return path


def line_of(text, start):
    return next(n for n, line in enumerate(text.splitlines(), 1) if line.startswith(start))


def refused(path):
    """Read a bad file and check that the error keeps nothing of the parser, which holds the text of the file."""
    with pytest.raises(ConfigInvalidError) as caught:
        read_document(path)
    assert caught.value.__context__ is None
    assert caught.value.__cause__ is None
    (issue,) = caught.value.issues
    assert issue.code == "syntax"
    return caught.value, issue


def test_search_order(tmp_path):
    a, b = write(tmp_path / "a.toml"), write(tmp_path / "config.toml")
    assert locate(a, {CONFIG_ENV: str(b)}, tmp_path) == a
    assert locate(str(a), {}, tmp_path) == a
    assert locate(None, {CONFIG_ENV: str(a)}, tmp_path) == a
    assert locate(None, {}, tmp_path) == b


def test_relative_names_start_at_the_working_folder_and_the_home_is_expanded(tmp_path, monkeypatch):
    a = write(tmp_path / "a.toml")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    assert locate("a.toml", {}, tmp_path) == a
    assert locate(None, {CONFIG_ENV: "~/a.toml"}, Path("elsewhere")) == a


def test_an_empty_variable_counts_as_not_set(tmp_path):
    b = write(tmp_path / "config.toml")
    assert locate(None, {CONFIG_ENV: ""}, tmp_path) == b


def test_a_wrong_variable_does_not_fall_back(tmp_path):
    write(tmp_path / "config.toml")
    with pytest.raises(ConfigMissingError, match=CONFIG_ENV):
        locate(None, {CONFIG_ENV: str(tmp_path / "gone.toml")}, tmp_path)


def test_a_wrong_argument_does_not_fall_back(tmp_path):
    write(tmp_path / "config.toml")
    with pytest.raises(ConfigMissingError, match=r"gone\.toml.*crypto-quant init"):
        locate(tmp_path / "gone.toml", {}, tmp_path)


def test_no_file_names_the_command(tmp_path):
    with pytest.raises(ConfigMissingError, match="crypto-quant init"):
        locate(None, {}, tmp_path)


def test_load_settings_searches_the_environment_and_the_current_folder(tmp_path, monkeypatch):
    source = write(tmp_path / "config.toml")
    other = write(tmp_path / "other.toml")
    monkeypatch.chdir(tmp_path)
    assert load_settings().source == source
    monkeypatch.setenv(CONFIG_ENV, str(other))
    assert load_settings().source == other


def test_the_package_exports_the_loader():
    assert crypto_quant.load_settings is load_settings
    assert crypto_quant.Settings is Settings


def test_the_shipped_profile_is_valid(tmp_path):
    assert (
        "\r" not in profile_text()
    )  # also from a checkout with CRLF: only the file of the user keeps its own line ends
    (tmp_path / "config.toml").write_text(profile_text(), encoding="utf-8")
    settings = load_settings(tmp_path / "config.toml")
    assert settings.values["mode"] == "paper"
    assert settings.path("paths.store") == tmp_path / "data" / "store"


def test_the_shipped_profile_holds_the_values_of_the_design(tmp_path):
    values = load_settings(write(tmp_path / "config.toml")).values
    assert values["config_version"] == 1
    assert dict(values["paths"]) == {"store": "data/store", "extra_stores": ()}
    assert dict(values["compute"]) == {"device": "cpu", "n_jobs": 1, "seed": 20260101}


@pytest.mark.parametrize("name", ["nothing", "../config/schema"])
def test_an_unknown_profile_is_a_configuration_error(name):
    with pytest.raises(ConfigError, match="paper-free"):
        profile_text(name)


def test_relative_paths_start_at_the_file(tmp_path, monkeypatch):
    source = write(tmp_path / "config.toml")
    other = tmp_path / "other"
    other.mkdir()
    monkeypatch.chdir(other)
    assert load_settings(source).path("paths.store") == tmp_path / "data" / "store"


def test_an_absolute_path_and_the_home_are_kept(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
    store = (tmp_path / "elsewhere").as_posix()
    source = write(tmp_path / "config.toml", profile_text().replace("data/store", store))
    assert load_settings(source).path("paths.store") == tmp_path / "elsewhere"
    write(source, profile_text().replace("data/store", "~/store"))
    assert load_settings(source).path("paths.store") == tmp_path / "home" / "store"


def test_byte_order_mark(tmp_path):
    source = tmp_path / "config.toml"
    source.write_bytes(b"\xef\xbb\xbf" + profile_text().encode())
    assert load_settings(source).values["mode"] == "paper"


def test_read_document_returns_the_text_with_its_line_ends(tmp_path):
    source = tmp_path / "config.toml"
    source.write_bytes(b"a = 1\r\nb = 2\r\n")
    assert read_document(source) == ("a = 1\r\nb = 2\r\n", {"a": 1, "b": 2})


@pytest.mark.parametrize("path", ["D:\\data", "C:\\Users\\me", "D:\\temp", "D:\\bars", "D:\\data\\"])
def test_backslash_path_explains_itself(tmp_path, path):
    text = profile_text().replace('"data/store"', f'"{path}"')
    source = tmp_path / "config.toml"
    source.write_text(text, encoding="utf-8")
    with pytest.raises(ConfigInvalidError, match=r"single quotes") as caught:
        load_settings(source)
    assert caught.value.issues[0].line == line_of(text, "store")


def test_a_syntax_error_without_a_backslash_gives_no_such_advice(tmp_path):
    error, issue = refused(write(tmp_path / "config.toml", "a = 1\nb = \n"))
    assert issue.line == 2
    assert "single quotes" not in str(error)


def test_an_error_at_the_end_of_the_file_names_the_last_line(tmp_path):
    _, issue = refused(write(tmp_path / "config.toml", 'a = 1\nb = """open\n'))
    assert issue.line == 2


@pytest.mark.parametrize(
    "text",
    [
        "hunter2\n",
        'key = "hunter2\n',
        'key = "hunter2\\q"\n',
        "[hunter2]\n[hunter2]\n",
        "hunter2 = 1\nhunter2 = 2\n",
        "a = {hunter2 = 1, hunter2 = 2}\n",
    ],
)
def test_a_syntax_message_never_quotes_the_file(tmp_path, text):
    error, issue = refused(write(tmp_path / "config.toml", text))
    assert "hunter2" not in f"{error} {issue!r}"
    assert issue.line


@pytest.mark.parametrize(
    ("text", "words"),
    [("a = " + "9" * 5000, "digits"), ("a = " + "[" * 100_000, "nested too deep")],
    ids=["huge-number", "deep-nesting"],
)
def test_other_errors_of_the_parser_are_syntax_issues(tmp_path, text, words):
    error, _ = refused(write(tmp_path / "config.toml", text))
    assert words in str(error)


def test_a_file_that_is_not_utf8_is_a_configuration_error(tmp_path):
    source = tmp_path / "config.toml"
    source.write_bytes(profile_text().encode("utf-16"))
    with pytest.raises(ConfigInvalidError, match="UTF-8"):
        load_settings(source)
    refused(source)


def test_a_file_that_cannot_be_read_is_a_configuration_error(tmp_path):
    with pytest.raises(ConfigMissingError) as missing:
        read_document(tmp_path / "gone.toml")
    with pytest.raises(ConfigError) as folder:
        read_document(tmp_path)
    assert missing.value.__context__ is None
    assert folder.value.__context__ is None


def test_all_issues_are_reported_at_once(tmp_path):
    text = profile_text().replace("seed", "sede").replace("n_jobs = 1", 'n_jobs = "x"')
    with pytest.raises(ConfigInvalidError) as caught:
        load_settings(write(tmp_path / "config.toml", text))
    assert {i.path for i in caught.value.issues} == {"compute.sede", "compute.seed", "compute.n_jobs"}
    message = str(caught.value)
    assert "crypto-quant doctor" in message
    assert str(tmp_path / "config.toml") in message
    for issue in caught.value.issues:
        assert f"line {issue.line}: {issue.message}" in message


def test_the_error_survives_a_trip_from_a_worker(tmp_path):
    error, _ = refused(write(tmp_path / "config.toml", "a = \n"))
    copy = pickle.loads(pickle.dumps(error))  # ruff: ignore[suspicious-pickle-usage]
    assert (str(copy), copy.issues) == (str(error), error.issues)


def test_settings_are_read_only_and_the_digest_ignores_comments_and_secrets(tmp_path):
    source = write(tmp_path / "config.toml")
    first = load_settings(source)
    with pytest.raises(TypeError):
        first.values["compute"]["seed"] = 1
    with pytest.raises(TypeError):
        first.values["mode"] = "live"  # pyrefly: ignore[unsupported-operation]
    assert first.values["paths"]["extra_stores"] == ()
    source.write_text("# note\n" + profile_text(), encoding="utf-8")
    (tmp_path / ".env").write_text("K=v\n")
    assert load_settings(source).digest == first.digest
    write(source, profile_text().replace("n_jobs = 1", "n_jobs = 2"))
    assert load_settings(source).digest != first.digest
    assert len(first.digest) == 64


def test_the_env_of_the_settings_is_read_beside_the_file_and_nothing_shows_it(tmp_path, monkeypatch):
    folder = tmp_path / "conf"
    folder.mkdir()
    (folder / ".env").write_text("CQ_TEST_FILE=hunter2\n")
    monkeypatch.delenv("CQ_TEST_FILE", raising=False)
    settings = load_settings(write(folder / "config.toml"))
    secret = settings.env.get("CQ_TEST_FILE")
    assert secret is not None
    assert secret.reveal() == "hunter2"
    assert "hunter2" not in repr(settings)
    assert "data/store" not in repr(settings)  # the file could hold a secret pasted by mistake


def test_tables_of_the_file(tmp_path):
    settings = load_settings(write(tmp_path / "config.toml", SAMPLE_TEXT), schema=SAMPLE)
    assert settings.table("paths")["store"] == "data/store"
    assert settings.table("providers.deribit")["enabled"] is False


@pytest.mark.parametrize("name", ["providers.binance", "nothing", "mode", "paths.store"])
def test_an_absent_table_is_named(tmp_path, name):
    settings = load_settings(write(tmp_path / "config.toml", SAMPLE_TEXT), schema=SAMPLE)
    with pytest.raises(ConfigError, match=rf"\[{name}\].*crypto-quant doctor"):
        settings.table(name)


@pytest.mark.parametrize("name", ["paths.nothing", "compute.n_jobs", "nothing.store"])
def test_a_name_that_is_no_path_is_refused(tmp_path, name):
    settings = load_settings(write(tmp_path / "config.toml"))
    with pytest.raises(ConfigError):
        settings.path(name)


@pytest.mark.parametrize("mode", ["demo", "live"])
def test_modes_without_an_execution_layer_are_refused(tmp_path, mode):
    with pytest.raises(ConfigInvalidError, match="not available in this version"):
        load_settings(write(tmp_path / "config.toml", profile_text().replace('mode = "paper"', f'mode = "{mode}"')))


def test_importing_the_package_reads_no_file(tmp_path):
    (tmp_path / "config.toml").write_text("not toml [")
    (tmp_path / ".env").write_text("A=1\n")
    code = "import os, crypto_quant; assert 'A' not in os.environ"
    cmd = [sys.executable, "-c", code]  # fixed script, current interpreter
    assert subprocess.run(cmd, cwd=tmp_path, check=False).returncode == 0  # ruff: ignore[subprocess-without-shell-equals-true]


def test_a_number_too_long_to_write_down_is_a_configuration_error(tmp_path):
    text = profile_text().replace("seed = 20260101", "seed = 0x" + "f" * 5000)  # no digit limit in hexadecimal
    with pytest.raises(ConfigInvalidError, match="digits") as caught:
        load_settings(write(tmp_path / "config.toml", text))
    assert caught.value.__context__ is None


def test_the_line_of_an_error_is_counted_as_the_parser_counts_it(tmp_path):
    source = tmp_path / "config.toml"
    source.write_bytes('# a\u2028b\u2028c\na = 1\nb = """open\n'.encode())
    assert refused(source)[1].line == 3


def test_a_home_folder_that_cannot_be_found_is_a_configuration_error(tmp_path, monkeypatch):
    settings = load_settings(write(tmp_path / "config.toml", profile_text().replace("data/store", "~nobody/store")))

    def no_home(self):
        raise RuntimeError("Could not determine home directory.")

    monkeypatch.setattr(Path, "expanduser", no_home)
    with pytest.raises(ConfigError, match=r"home folder.*paths\.store") as from_file:
        settings.path("paths.store")
    with pytest.raises(ConfigError, match="home folder") as from_argument:
        locate("~nobody/config.toml", {}, tmp_path)
    with pytest.raises(ConfigError, match=f"home folder.*{CONFIG_ENV}") as from_variable:
        locate(None, {CONFIG_ENV: "~nobody/config.toml"}, tmp_path)
    for caught in (from_file, from_argument, from_variable):
        assert "~nobody" not in str(caught.value)
        assert caught.value.__context__ is None


@pytest.mark.parametrize("code", [errno.EACCES, errno.ENAMETOOLONG])
def test_a_file_that_the_system_will_not_look_at_is_a_configuration_error(tmp_path, monkeypatch, code):
    def refuse(self):
        raise OSError(code, "refused by the system")

    monkeypatch.setattr(Path, "is_file", refuse)
    with pytest.raises(ConfigError, match=r"config\.toml: refused by the system") as caught:
        locate(None, {}, tmp_path)
    assert caught.value.__context__ is None
    assert caught.value.__cause__ is None


def test_a_name_with_a_null_character_is_a_configuration_error():
    with pytest.raises(ConfigError, match="cannot read") as caught:
        read_document(Path("a\0b"))
    assert caught.value.__context__ is None
    assert caught.value.__cause__ is None


def test_a_list_of_paths_follows_the_rule_of_one_path(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
    text = profile_text().replace("extra_stores = []", 'extra_stores = ["copy", "~/other"]')
    settings = load_settings(write(tmp_path / "config.toml", text))
    monkeypatch.chdir(tmp_path.parent)
    assert settings.paths("paths.extra_stores") == (tmp_path / "copy", tmp_path / "home" / "other")
    assert load_settings(write(tmp_path / "config.toml")).paths("paths.extra_stores") == ()


@pytest.mark.parametrize(
    ("key", "text"),
    [("paths.extra_stores", 'extra_stores = ["a", ""]'), ("paths.store", ""), ("paths.no_such", "")],
    ids=["empty text", "no list", "no key"],
)
def test_what_is_no_list_of_paths_is_refused(tmp_path, key, text):
    profile = profile_text().replace("extra_stores = []", text) if text else profile_text()
    settings = load_settings(write(tmp_path / "config.toml", profile))
    with pytest.raises(ConfigError, match="no list of paths"):
        settings.paths(key)


def test_an_empty_path_is_refused(tmp_path):
    settings = load_settings(write(tmp_path / "config.toml", profile_text().replace("data/store", "")))
    with pytest.raises(ConfigError, match=r"no path paths\.store"):
        settings.path("paths.store")

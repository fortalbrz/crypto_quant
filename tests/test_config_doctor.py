"""The repair of the configuration file: ``repair``, the atomic write and the backup."""

from __future__ import annotations

import os
import stat
import sys
import tomllib
from dataclasses import replace
from datetime import UTC, datetime

import pytest

from crypto_quant.config import doctor
from crypto_quant.config.doctor import Change, Repair, read_bytes, repair, write_atomic, write_with_backup
from crypto_quant.config.loader import profile_text
from crypto_quant.config.schema import SCHEMA, Key, validate
from crypto_quant.errors import ConfigError, ConfigMissingError
from tests.config_samples import HTTP_TEXT, RECORDER_TEXT, SAMPLE, SAMPLE_TEXT

NOW = datetime(2026, 12, 24, 13, 5, 9, tzinfo=UTC)
SHIPPED_ON = {"binance"}


def fix(text, profile=SAMPLE_TEXT, schema=SAMPLE):
    """Repair a text and check what must hold for every repair."""
    result = repair(text, schema, profile)
    again = repair(result.text, schema, profile)
    assert again.text == result.text
    assert again.changes == ()
    if result.changes:
        data = tomllib.loads(result.text)
        found = validate(data, result.text, schema)
        assert [(i.code, i.path, i.line) for i in result.left] == [(i.code, i.path, i.line) for i in found]
    else:
        assert result.text == text
    return result


def comments(text):
    return [line for line in text.splitlines() if line.startswith("#")]


def codes(result):
    return [(issue.code, issue.path) for issue in result.left]


def test_typo_and_missing_key_are_fixed_and_comments_stay():
    broken = SAMPLE_TEXT.replace("seed = ", "sede = ").replace('store = "data/store"', "")
    fixed = fix(broken)
    assert validate(tomllib.loads(fixed.text), fixed.text, SAMPLE) == ()
    assert [c.path for c in fixed.changes] == ["compute.seed", "paths.store"]
    assert comments(broken) == comments(fixed.text)
    assert fixed.changes[0] == Change("compute.seed", 13, "renamed sede to seed")
    assert fixed.changes[1] == Change("paths.store", None, "added paths.store")


def test_repair_is_idempotent_and_leaves_a_good_file_alone():
    assert repair(SAMPLE_TEXT, SAMPLE, SAMPLE_TEXT) == Repair(SAMPLE_TEXT, (), ())
    mixed = SAMPLE_TEXT.replace("\n", "\r\n", 3)
    assert repair(mixed, SAMPLE, SAMPLE_TEXT) == Repair(mixed, (), ())


def test_a_typo_in_a_protected_key_is_explained_not_fixed():
    broken = SAMPLE_TEXT.replace('accept_terms = ""', 'acept_terms = "2026-12-01"')
    fixed = fix(broken)
    data = tomllib.loads(fixed.text)["providers"]["deribit"]
    assert data["accept_terms"] == ""
    assert data["acept_terms"] == "2026-12-01"
    assert [i.path for i in fixed.left] == ["providers.deribit.acept_terms"]
    assert "accept_terms is yours to decide" in fixed.left[0].message
    assert "2026-12-01" not in fixed.left[0].message


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ('mode = "paper"', 'mode = "Live"'),
        ("protective_stop = true", 'protective_stop = "false"'),
        ('max_daily_loss = "unset"', 'max_daily_loss = "10"'),
        ("enabled = false", 'enabled = "true"'),
        ('accept_terms = ""', "accept_terms = true"),
    ],
)
def test_doctor_never_touches_a_protected_value(old, new):
    broken = SAMPLE_TEXT.replace(old, new)
    fixed = fix(broken)
    assert fixed.text == broken
    assert len(fixed.left) == 1
    assert "doctor never changes" in fixed.left[0].message


def test_a_mode_that_this_release_cannot_run_is_left():
    broken = profile_text().replace('mode = "paper"', 'mode = "live"')
    fixed = fix(broken, profile_text(), SCHEMA)
    assert fixed.text == broken
    assert codes(fixed) == [("bad_value", "mode")]


def test_a_limit_missing_in_live_becomes_unset_and_stays_an_error():
    broken = SAMPLE_TEXT.replace('mode = "paper"', 'mode = "live"').replace('max_daily_loss = "unset"\n', "")
    fixed = fix(broken)
    assert 'max_daily_loss = "unset"' in fixed.text
    assert [i.code for i in fixed.left] == ["unset"]


@pytest.mark.parametrize(
    ("schema", "profile"), [(SAMPLE, SAMPLE_TEXT), (SCHEMA, profile_text())], ids=["sample", "shipped"]
)
def test_the_profile_holds_the_inactive_value_of_every_protected_key(schema, profile):
    inactive = {
        "enabled": False,
        "accept_terms": "",
        "max_daily_loss": "unset",
        "mode": "paper",
        "protective_stop": True,
    }
    data = tomllib.loads(profile)
    # The author ships these sources on (design 7.2); doctor still adds them switched off.
    for name in SHIPPED_ON if schema is SCHEMA else ():
        assert data["providers"][name]["enabled"] is True
        data["providers"][name]["enabled"] = False
    protected = _protected(schema, data)
    assert protected
    for name, value in protected:
        assert type(value) is type(inactive[name])
        assert value == inactive[name]


def _protected(schema, data):
    """The name and value of each protected key of a profile."""
    tables = [(schema.root, data)]
    tables += [(keys, data[name]) for name, keys in schema.tables.items()]
    tables += [
        (entries.get(name, entries.get("*")) or {}, table)
        for group, entries in schema.named.items()
        for name, table in data.get(group, {}).items()
    ]
    return [(name, table[name]) for keys, table in tables for name, key in keys.items() if key.protected]


def test_the_inactive_values_are_checked_in_tables_of_any_name():
    any_name = {"*": {"enabled": Key("bool", "On", protected=True)}, "known": {}}
    schema = replace(SAMPLE, root={}, tables={}, named={"runs": any_name})
    assert _protected(schema, {"runs": {"mine": {"enabled": True}, "known": {}}}) == [("enabled", True)]


# A profile that has a source switched on, as the shipped one has.
ON = SAMPLE_TEXT.replace("enabled = false", "enabled = true")
TABLE = SAMPLE_TEXT[SAMPLE_TEXT.index("[providers.deribit]") : SAMPLE_TEXT.index("[http]")]


def test_an_absent_named_table_is_offered_switched_off():
    fixed = fix(SAMPLE_TEXT.replace(TABLE, ""), ON)
    assert tomllib.loads(fixed.text) == tomllib.loads(SAMPLE_TEXT)
    assert fixed.changes == (Change("providers.deribit", None, "added the table [providers.deribit], switched off"),)
    assert fixed.left == ()


def test_a_named_table_without_enabled_is_not_switched_on():
    fixed = fix(SAMPLE_TEXT.replace("enabled = false\n", ""), ON)
    assert tomllib.loads(fixed.text)["providers"]["deribit"]["enabled"] is False
    assert [c.path for c in fixed.changes] == ["providers.deribit.enabled"]


@pytest.mark.parametrize(
    ("old", "new"), [("providers.deribit]", "providers.deribitt]"), ("[providers.deribit]", "[provider.deribit]")]
)
def test_no_table_is_offered_beside_a_misspelling_of_it(old, new):
    broken = SAMPLE_TEXT.replace(old, new)
    assert fix(broken, ON).text == broken


def test_no_table_is_offered_to_a_newer_file():
    newer = SAMPLE_TEXT.replace(TABLE, "").replace("config_version = 1", "config_version = 2")
    assert fix(newer, ON).text == newer


def test_a_missing_key_goes_below_the_last_key_of_its_table():
    broken = SAMPLE_TEXT.replace('store = "data/store"\n', "")  # a comment stands above the next header
    lines = fix(broken).text.splitlines()
    header = lines.index("[compute]")
    assert lines[header - 1].startswith("#")
    assert lines.index('store = "data/store"') < header - 1


def test_a_missing_key_has_the_comment_of_the_profile():
    profile = profile_text()
    line = next(line for line in profile.splitlines() if line.startswith("mode ="))
    fixed = fix(profile.replace(f"{line}\n", ""), profile, SCHEMA)
    assert line in fixed.text.splitlines()
    assert fixed.left == ()


def test_a_missing_key_of_a_table_without_keys_goes_below_its_header():
    broken = SAMPLE_TEXT.replace("protective_stop = true\n", "")
    assert "[guards]\nprotective_stop = true\n\n[providers" in fix(broken).text


def test_a_missing_table_is_added_with_its_comments():
    start, end = SAMPLE_TEXT.index("# Where"), SAMPLE_TEXT.index("[limits]")
    broken = SAMPLE_TEXT[:start] + SAMPLE_TEXT[end:]
    fixed = fix(broken)
    assert fixed.text == broken + "\n" + SAMPLE_TEXT[start:end].rstrip() + "\n"
    assert [c.what for c in fixed.changes] == ["added the table [compute]"]
    assert fixed.left == ()


def test_an_empty_file_gets_every_table():
    fixed = fix("")
    assert fixed.left == ()
    assert tomllib.loads(fixed.text) == tomllib.loads(SAMPLE_TEXT)


@pytest.mark.parametrize(
    ("line", "text", "value"),
    [
        ("n_jobs = 1", '"4"', 4),
        ("n_jobs = 1", "'4'", 4),
        ("seed = 20260101", '"0"', 0),
    ],
)
def test_a_number_in_quotes_loses_them(line, text, value):
    name = line.split()[0]
    broken = SAMPLE_TEXT.replace(line, f"{name} = {text}   # mine")
    fixed = fix(broken)
    assert fixed.text == SAMPLE_TEXT.replace(line, f"{name} = {value}   # mine")
    assert fixed.changes == (Change(f"compute.{name}", fixed.changes[0].line, f"wrote compute.{name} without quotes"),)


@pytest.mark.parametrize("text", ['"four"', '"0"', '"1.5"', '"true"', '" 4"', '"4 # x"', '"4\\nx=1"', '"nan"', '""'])
def test_a_text_that_is_not_exactly_a_valid_number_is_left(text):
    broken = SAMPLE_TEXT.replace("n_jobs = 1", f"n_jobs = {text}")
    fixed = fix(broken)
    assert fixed.text == broken
    assert [i.path for i in fixed.left] == ["compute.n_jobs"]


def test_a_text_that_is_a_bool_is_converted():
    schema_text = SAMPLE_TEXT.replace("protective_stop = true", 'protective_stop = "true"')
    unprotected = SAMPLE.tables["guards"]["protective_stop"]
    schema = replace(
        SAMPLE, tables={**SAMPLE.tables, "guards": {"protective_stop": replace(unprotected, protected=False)}}
    )
    assert fix(schema_text, schema=schema).text == SAMPLE_TEXT


@pytest.mark.parametrize(
    "extra",
    [
        "sede = 1\nsed = 2\n",  # two candidates for one key
        "seed_ = 1\n",  # the key it resembles is there
    ],
)
def test_a_rename_in_doubt_is_left(extra):
    broken = SAMPLE_TEXT.replace("seed = 20260101\n", extra if "sede" in extra else f"seed = 20260101\n{extra}")
    fixed = fix(broken)
    assert all(line in fixed.text for line in extra.splitlines())
    assert fixed.changes == ()
    assert "unknown_key" in {i.code for i in fixed.left}


def test_a_name_close_to_two_keys_is_left():
    keys = dict.fromkeys(("seed_a", "seed_b"), SAMPLE.tables["compute"]["seed"])
    schema = replace(SAMPLE, tables={**SAMPLE.tables, "extra": keys})
    broken = SAMPLE_TEXT + "\n[extra]\nseed_ = 1\n"
    fixed = fix(broken, SAMPLE_TEXT, schema)
    assert fixed.text == broken
    assert ("unknown_key", "extra.seed_") in codes(fixed)
    assert ("missing_key", "extra.seed_a") in codes(fixed)  # the profile has no value for it


# Awkward files: the repair is right, or the file is as it was and the issue is left.

DOTTED = SAMPLE_TEXT.replace('[paths]\nstore = "data/store"\nextra_stores = []\n', "").replace(
    'mode = "paper"', 'mode = "paper"\npaths.stor = "mine"\npaths.extra_stores = []'
)


def test_a_dotted_key_is_renamed():
    fixed = fix(DOTTED)
    assert fixed.text == DOTTED.replace("paths.stor =", "paths.store =")
    assert fixed.left == ()


@pytest.mark.parametrize(
    "paths",
    [
        "paths.extra_stores = []",  # no header to put the key under
        "paths = {extra_stores = []}",  # an inline table
        "paths . extra_stores = []",
        '"paths".extra_stores = []',
    ],
)
def test_a_table_without_a_header_gets_no_new_key(paths):
    broken = DOTTED.replace('paths.stor = "mine"\npaths.extra_stores = []', paths)
    fixed = fix(broken)
    assert fixed.text == broken
    assert codes(fixed) == [("missing_key", "paths.store")]


def test_an_inline_table_keeps_its_typo_but_loses_quotes():
    broken = SAMPLE_TEXT.replace('[compute]\ndevice = "cpu"\nn_jobs = 1\nseed = 20260101\n', "").replace(
        'mode = "paper"', 'mode = "paper"\ncompute = {device = "cpu", n_jobs = "2", sede = 1}  # c'
    )
    fixed = fix(broken)
    assert fixed.text == broken.replace('n_jobs = "2"', "n_jobs = 2")
    assert codes(fixed) == [("missing_key", "compute.seed"), ("unknown_key", "compute.sede")]


@pytest.mark.parametrize("written", ['"sede"', "'sede'", "  sede"])
def test_a_quoted_or_indented_key_is_renamed(written):
    broken = SAMPLE_TEXT.replace("seed = ", f"{written} = ")
    indent = written[: -len(written.lstrip())]
    assert fix(broken).text == SAMPLE_TEXT.replace("seed = ", f"{indent}seed = ")


def test_the_name_in_a_string_or_a_comment_is_not_touched():
    broken = SAMPLE_TEXT.replace("seed = 20260101", "sede = 20260101  # sede = 1").replace(
        '"data/store"', '"sede = 2"  # sede'
    )
    assert fix(broken).text == broken.replace("sede = 20260101", "seed = 20260101")


def test_a_multi_line_string_that_looks_like_a_header_and_a_key():
    value = '"""\n[compute]\nsede = 1\n\n# end\n"""'
    broken = SAMPLE_TEXT.replace('"data/store"', value).replace("seed = ", "sede = ")
    broken = broken.replace('device = "cpu"\n', "")
    fixed = fix(broken)
    assert value in fixed.text
    assert tomllib.loads(fixed.text)["compute"] == {"device": "cpu", "n_jobs": 1, "seed": 20260101}


def test_a_multi_line_value_with_the_missing_key_after_it():
    broken = SAMPLE_TEXT.replace("extra_stores = []", 'extra_stores = [\n  "a",\n# inside\n\n]').replace(
        'store = "data/store"\n', ""
    )
    fixed = fix(broken)
    assert '# inside\n\n]\nstore = "data/store"\n' in fixed.text
    assert fixed.left == ()


@pytest.mark.parametrize("header", ["[compute]  # c", '[ "compute" ]', "  [compute]"])
def test_other_ways_to_write_a_header(header):
    broken = SAMPLE_TEXT.replace("[compute]", header).replace('device = "cpu"\n', "")
    fixed = fix(broken)
    assert fixed.left == ()
    assert header in fixed.text


def test_an_array_of_tables_is_left():
    broken = SAMPLE_TEXT.replace("[compute]", "[[compute]]").replace("seed = ", "sede = ")
    fixed = fix(broken)
    assert fixed.text == broken
    assert codes(fixed) == [("wrong_type", "compute")]


def test_keys_before_an_array_of_tables_stay_in_their_table():
    broken = SAMPLE_TEXT.replace('device = "cpu"\n', "") + "\n[[other]]\nsede = 1\n"
    fixed = fix(broken)
    assert fixed.text.index('device = "cpu"') < fixed.text.index("[[other]]")
    assert codes(fixed) == [("unknown_key", "other")]  # an array is not a table


@pytest.mark.parametrize("ending", ["", "\r\n"])
def test_a_file_without_a_last_line_break(ending):
    broken = SAMPLE_TEXT.replace('[providers.deribit]\nenabled = false\naccept_terms = ""\napi_key_env = ""\n', "")
    broken = broken.replace("protective_stop = true\n\n", "").replace("\n", ending or "\n").rstrip()
    fixed = fix(broken)
    assert "protective_stop = true" in fixed.text.splitlines()
    assert fixed.left == ()


def test_a_table_written_in_parts_through_dotted_keys():
    broken = SAMPLE_TEXT.split("[providers.deribit]")[0] + (
        "[providers]\nderibit.enabled = false\nderibit.acept_terms = ''\nderibit.api_key_env = ''\n"
        + HTTP_TEXT
        + RECORDER_TEXT
    )
    fixed = fix(broken)
    assert fixed.text == broken
    assert codes(fixed) == [
        ("missing_key", "providers.deribit.accept_terms"),
        ("unknown_key", "providers.deribit.acept_terms"),
    ]


def test_a_sub_table_written_before_its_table():
    broken = SAMPLE_TEXT.replace("[compute]", "[compute.sub]\n[compute]").replace('device = "cpu"\n', "")
    fixed = fix(broken)
    assert tomllib.loads(fixed.text)["compute"]["device"] == "cpu"
    assert codes(fixed) == [("unknown_table", "compute.sub")]


def test_line_endings_are_kept():
    crlf = SAMPLE_TEXT.replace("\n", "\r\n").replace('store = "data/store"\r\n', "")
    fixed = fix(crlf).text
    assert "\n" not in fixed.replace("\r\n", "")
    assert "\r\r" not in fixed


def test_syntax_errors_are_left_to_the_user():
    fixed = fix("mode = [")
    assert fixed.text == "mode = ["
    assert [i.code for i in fixed.left] == ["syntax"]


def test_a_key_that_the_profile_does_not_have_is_left():
    broken = SAMPLE_TEXT.replace('api_key_env = ""\n', "")
    fixed = fix(broken, profile_text())
    assert fixed.text == broken
    assert codes(fixed) == [("missing_key", "providers.deribit.api_key_env")]


def test_a_table_that_the_profile_does_not_have_is_left():
    broken = SAMPLE_TEXT.split("[limits]")[0] + TABLE + HTTP_TEXT + RECORDER_TEXT
    fixed = fix(broken, profile_text())
    assert fixed.text == broken
    assert ("missing_table", "limits") in codes(fixed)


def test_an_edit_that_would_change_another_value_is_dropped(monkeypatch):
    monkeypatch.setattr(doctor, "_insert", lambda lines, at, block: [*lines[:at], "other = 1", *block, *lines[at:]])
    broken = SAMPLE_TEXT.replace('device = "cpu"\n', "")
    fixed = repair(broken, SAMPLE, SAMPLE_TEXT)
    assert fixed.text == broken
    assert codes(fixed) == [("missing_key", "compute.device")]


def test_an_edit_that_tomlkit_cannot_make_is_dropped(monkeypatch):
    def fail(text):
        raise ValueError("boom")

    monkeypatch.setattr(doctor.tomlkit, "parse", fail)
    broken = SAMPLE_TEXT.replace("n_jobs = 1", 'n_jobs = "1"')
    fixed = repair(broken, SAMPLE, SAMPLE_TEXT)
    assert fixed.text == broken
    assert codes(fixed) == [("wrong_type", "compute.n_jobs")]


# Old versions.

NEWER = replace(SAMPLE, version=2)
NEWER_TEXT = SAMPLE_TEXT.replace("config_version = 1", "config_version = 2")


def test_an_old_version_without_a_step_is_left():
    fixed = fix(SAMPLE_TEXT, NEWER_TEXT, NEWER)
    assert fixed.text == SAMPLE_TEXT
    assert codes(fixed) == [("old_version", "config_version")]
    assert "crypto-quant config profile" in fixed.left[0].message


def test_an_old_version_is_brought_up_and_then_repaired(monkeypatch):
    def step(document):
        document["compute"]["seed"] = document["compute"].pop("salt")

    monkeypatch.setattr(doctor, "MIGRATIONS", {1: step})
    broken = SAMPLE_TEXT.replace("seed = ", "salt = ").replace('device = "cpu"\n', "")
    fixed = fix(broken, NEWER_TEXT, NEWER)
    assert fixed.left == ()
    assert [c.what for c in fixed.changes] == [
        "brought config_version from 1 to 2",
        "added compute.seed",
        "removed compute.salt",
        "added compute.device",
    ]


@pytest.mark.parametrize("path", [("mode",), ("providers", "deribit", "enabled")])
def test_an_upgrade_that_touches_a_protected_key_is_dropped(monkeypatch, path):
    def step(document):
        *tables, name = path
        table = document
        for part in tables:
            table = table[part]
        table[name] = True

    monkeypatch.setattr(doctor, "MIGRATIONS", {1: step})
    fixed = fix(SAMPLE_TEXT, NEWER_TEXT, NEWER)
    assert fixed.text == SAMPLE_TEXT
    assert codes(fixed) == [("old_version", "config_version")]


def test_a_step_that_fails_is_dropped(monkeypatch):
    def step(document):
        document["mode"] = "live"
        raise KeyError("secret")

    monkeypatch.setattr(doctor, "MIGRATIONS", {1: step})
    fixed = fix(SAMPLE_TEXT, NEWER_TEXT, NEWER)
    assert fixed.text == SAMPLE_TEXT
    assert "secret" not in str(fixed.left)


def test_a_newer_version_is_left():
    broken = SAMPLE_TEXT.replace("config_version = 1", "config_version = 7")
    fixed = fix(broken)
    assert fixed.text == broken
    assert codes(fixed) == [("new_version", "config_version")]


# Writing.


def files(folder):
    return sorted(path.name for path in folder.iterdir())


def test_write_atomic_replaces_a_file_and_leaves_nothing_behind(tmp_path):
    target = tmp_path / "config.toml"
    write_atomic(target, b"a\r\n")
    write_atomic(target, b"b\r\n")
    assert target.read_bytes() == b"b\r\n"
    assert files(tmp_path) == ["config.toml"]


@pytest.mark.parametrize("name", ["replace", "fsync"])
def test_a_failed_write_keeps_the_old_file(tmp_path, monkeypatch, name):
    target = tmp_path / "config.toml"
    target.write_bytes(b"old")

    def fail(*args):
        raise PermissionError(13, "Access is denied")

    monkeypatch.setattr(os, name, fail)
    with pytest.raises(ConfigError, match="Access is denied") as raised:
        write_atomic(target, b"new")
    assert raised.value.__context__ is None
    assert target.read_bytes() == b"old"
    assert files(tmp_path) == ["config.toml"]


def test_the_backup_holds_the_old_bytes_and_never_overwrites(tmp_path):
    source = tmp_path / "config.toml"
    source.write_bytes(b"\xef\xbb\xbfone\r\n")
    first = write_with_backup(source, "two\n", NOW)
    second = write_with_backup(source, "três\n", NOW)
    assert first.name == "config.toml.bak-20261224-130509"
    assert second.name == "config.toml.bak-20261224-130509-1"
    assert first.read_bytes() == b"\xef\xbb\xbfone\r\n"
    assert second.read_bytes() == b"two\n"
    assert source.read_bytes() == "três\n".encode()


def test_a_backup_that_cannot_be_written_stops_the_write(tmp_path, monkeypatch):
    source = tmp_path / "config.toml"
    source.write_bytes(b"one")

    def fail(*args, **kwargs):
        raise PermissionError(13, "Access is denied")

    monkeypatch.setattr(os, "open", fail)
    with pytest.raises(ConfigError, match="cannot write the backup"):
        write_with_backup(source, "two", NOW)
    monkeypatch.undo()
    assert source.read_bytes() == b"one"


def test_half_a_backup_is_removed(tmp_path, monkeypatch):
    source = tmp_path / "config.toml"
    source.write_bytes(b"one")

    def fail(descriptor):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(os, "fsync", fail)
    with pytest.raises(ConfigError, match="cannot write the backup"):
        write_with_backup(source, "two", NOW)
    assert files(tmp_path) == ["config.toml"]


def test_reading_bytes(tmp_path):
    with pytest.raises(ConfigMissingError, match="crypto-quant init"):
        read_bytes(tmp_path / "config.toml")
    with pytest.raises(ConfigError, match="cannot read"):
        read_bytes(tmp_path)


def test_the_backup_is_created_private_and_new(tmp_path, monkeypatch):
    source = tmp_path / "config.toml"
    source.write_bytes(b"one\n")
    opened = []
    real = os.open

    def spy(path, flags, mode=0o777, **kwargs):
        if ".bak-" in str(path):
            opened.append((flags, mode))
        return real(path, flags, mode, **kwargs)

    monkeypatch.setattr(os, "open", spy)
    assert write_with_backup(source, "two\n", NOW).read_bytes() == b"one\n"
    ((flags, mode),) = opened
    assert mode == 0o600
    assert flags & os.O_CREAT
    assert flags & os.O_EXCL


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no modes of owner, group and others")
@pytest.mark.parametrize("mode", [0o600, 0o640, 0o644])
def test_the_files_of_doctor_are_never_wider_than_the_old_one(tmp_path, monkeypatch, mode):
    source = tmp_path / "config.toml"
    source.write_bytes(b"one\n")
    source.chmod(mode)
    while_writing = []
    real = os.fsync

    def spy(descriptor):
        while_writing.append(stat.S_IMODE(os.fstat(descriptor).st_mode))
        real(descriptor)

    monkeypatch.setattr(os, "fsync", spy)
    previous = os.umask(0)
    try:
        backup = write_with_backup(source, "two\n", NOW)
    finally:
        os.umask(previous)
    assert while_writing == [0o600, 0o600]  # the backup, then the temporary file
    assert stat.S_IMODE(backup.stat().st_mode) == mode
    assert stat.S_IMODE(source.stat().st_mode) == mode


# The guard on upgrades sees a change of type and of an empty table.


@pytest.mark.parametrize(("number", "value"), [(1, True), (0, False)])
def test_an_upgrade_may_not_turn_a_protected_number_into_a_bool(monkeypatch, number, value):
    def step(document):
        document["providers"]["deribit"]["enabled"] = value

    monkeypatch.setattr(doctor, "MIGRATIONS", {1: step})
    old = SAMPLE_TEXT.replace("enabled = false", f"enabled = {number}")
    fixed = fix(old, NEWER_TEXT, NEWER)
    assert fixed.text == old
    assert codes(fixed) == [("old_version", "config_version")]


@pytest.mark.parametrize(("old", "verb"), [("", "added"), ("[spare]\n", "removed")])
def test_an_upgrade_lists_an_empty_table_it_adds_or_removes(monkeypatch, old, verb):
    def step(document):
        if "spare" in document:
            del document["spare"]
        else:
            document["spare"] = {}

    monkeypatch.setattr(doctor, "MIGRATIONS", {1: step})
    result = repair(SAMPLE_TEXT + old, NEWER, NEWER_TEXT)
    assert f"{verb} spare" in [c.what for c in result.changes]


# What doctor prints can be followed to the letter.


def followed(broken, expected_left):
    """Repair a text and check the issues that are left; the caller then does what they say."""
    fixed = fix(broken)
    assert codes(fixed) == expected_left
    return fixed


def valid(text):
    data = tomllib.loads(text)
    assert validate(data, text, SAMPLE) == ()
    return data


def test_the_advice_for_a_misspelled_table():
    fixed = followed(
        SAMPLE_TEXT.replace("[limits]", "[limts]").replace('max_daily_loss = "unset"', "max_daily_loss = 100"),
        [("unknown_table", "limts"), ("missing_table", "limits")],
    )
    assert fixed.changes == ()
    unknown, missing = fixed.left
    assert "Did you mean limits? Write that name instead" in unknown.message
    assert "[limits] is missing, and [limts] looks like a misspelling of it" in missing.message
    assert "correct that name instead of adding another" in missing.message
    assert valid(fixed.text.replace("[limts]", "[limits]"))["limits"] == {"max_daily_loss": 100}


@pytest.mark.parametrize("right_key_was_there", [False, True])
def test_the_advice_for_a_misspelled_protected_key(right_key_was_there):
    typed = 'acept_terms = "2026-12-01"'
    lines = f'accept_terms = ""\n{typed}' if right_key_was_there else typed
    fixed = followed(
        SAMPLE_TEXT.replace('accept_terms = ""', lines), [("unknown_key", "providers.deribit.acept_terms")]
    )
    message = fixed.left[0].message
    assert "put your value there and remove this line" in message
    assert "Write that name instead" not in message
    text = fixed.text.replace(f"{typed}\n", "").replace('accept_terms = ""', 'accept_terms = "2026-12-01"')
    assert valid(text)["providers"]["deribit"]["accept_terms"] == "2026-12-01"


def test_the_advice_for_a_misspelled_mode():
    fixed = followed(SAMPLE_TEXT.replace('mode = "paper"', 'mdoe = "paper"'), [("unknown_key", "mdoe")])
    assert "put your value there and remove this line" in fixed.left[0].message
    lines = [line for line in fixed.text.splitlines() if not line.startswith("mdoe")]
    assert valid("\n".join(lines))["mode"] == "paper"


def test_the_advice_for_a_misspelled_key_beside_the_right_one():
    broken = SAMPLE_TEXT.replace("seed = 20260101\n", "seed = 20260101\nseed_ = 7\n")
    fixed = followed(broken, [("unknown_key", "compute.seed_")])
    assert "put your value there and remove this line" in fixed.left[0].message
    text = fixed.text.replace("seed_ = 7\n", "").replace("seed = 20260101", "seed = 7")
    assert valid(text)["compute"]["seed"] == 7


def test_the_advice_for_two_candidates_of_a_missing_key():
    fixed = followed(
        SAMPLE_TEXT.replace("seed = 20260101\n", "sede = 7\nsed = 8\n"),
        [("missing_key", "compute.seed"), ("unknown_key", "compute.sede"), ("unknown_key", "compute.sed")],
    )
    assert fixed.changes == ()
    assert "correct that name instead of adding another" in fixed.left[0].message
    assert valid(fixed.text.replace("sede = 7", "seed = 7").replace("sed = 8\n", ""))["compute"]["seed"] == 7


def test_the_advice_for_a_misspelled_table_beside_the_right_one():
    fixed = followed(SAMPLE_TEXT + "\n[comptue]\nseed = 7\n", [("unknown_table", "comptue")])
    assert "[compute] is in the file" in fixed.left[0].message
    text = fixed.text.replace("\n[comptue]\nseed = 7\n", "").replace("seed = 20260101", "seed = 7")
    assert valid(text)["compute"]["seed"] == 7

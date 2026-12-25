"""The schema of the TOML file, its validation and the search for the line of a key."""

from __future__ import annotations

import tomllib
from dataclasses import replace
from datetime import date

import pytest
import tomlkit

from crypto_quant.config import schema as schema_module
from crypto_quant.config.schema import SCHEMA, Issue, Key, Schema, find_line, validate
from tests.config_samples import HTTP_TEXT, RECORDER_TEXT, SAMPLE, SAMPLE_TEXT

WITHOUT_PROVIDERS = SAMPLE_TEXT.split("\n[providers.deribit]")[0] + HTTP_TEXT + RECORDER_TEXT
TODAY = date(2026, 12, 24)
SECRET = "hunter2"  # what a user might paste in the wrong place


def issues(text, schema=SAMPLE):
    return validate(tomllib.loads(text), text, schema, today=TODAY)


def codes(text, schema=SAMPLE):
    return [(i.code, i.path) for i in issues(text, schema)]


def shipped_text():
    document = tomlkit.parse(SAMPLE_TEXT)
    for name in ("limits", "guards", "providers"):
        del document[name]
    return tomlkit.dumps(document)


def line_of(text, start):
    return next(number for number, line in enumerate(text.splitlines(), 1) if line.startswith(start))


@pytest.mark.parametrize(
    "literal",
    [
        "# Where the arrays are computed.\n[compute]\n",
        'mode = "paper"',
        "config_version = 1",
        'store = "data/store"',
        "n_jobs = 1",
        "\nseed = ",
        'max_daily_loss = "unset"',
        "protective_stop = true",
        "enabled = false",
        'accept_terms = ""',
        'api_key_env = ""',
    ],
)
def test_the_sample_holds_each_literal_once(literal):
    assert SAMPLE_TEXT.count(literal) == 1


def test_valid_file_has_no_issue():
    assert codes(SAMPLE_TEXT) == []


def test_the_shipped_schema_accepts_its_tables():
    assert codes(shipped_text(), SCHEMA) == []


def test_missing_unknown_and_wrong_type_are_errors():
    assert codes(SAMPLE_TEXT.replace('store = "data/store"\n', "")) == [("missing_key", "paths.store")]
    assert codes(SAMPLE_TEXT.replace("n_jobs = 1", 'n_jobs = "1"')) == [("wrong_type", "compute.n_jobs")]
    assert codes(SAMPLE_TEXT.replace("n_jobs = 1", "n_jobs = true")) == [("wrong_type", "compute.n_jobs")]


def test_unknown_key_names_the_closest_one_and_its_line():
    text = SAMPLE_TEXT.replace("seed = ", "sede = ")
    unknown = next(i for i in issues(text) if i.code == "unknown_key")
    assert unknown.suggestion == "seed"
    assert unknown.line is not None
    assert text.splitlines()[unknown.line - 1].startswith("sede")


def test_a_missing_key_points_to_the_header_of_its_table():
    text = SAMPLE_TEXT.replace('store = "data/store"\n', "")
    assert issues(text)[0].line == line_of(text, "[paths]")


def test_named_table_may_be_absent_but_not_incomplete():
    without = tomlkit.parse(SAMPLE_TEXT)
    del without["providers"]
    assert codes(tomlkit.dumps(without)) == []
    assert ("missing_key", "providers.deribit.accept_terms") in codes(SAMPLE_TEXT.replace('accept_terms = ""\n', ""))


def test_other_tables_must_be_present():
    without = tomlkit.parse(SAMPLE_TEXT)
    del without["guards"]
    found = issues(tomlkit.dumps(without))
    assert [(i.code, i.path) for i in found] == [("missing_table", "guards")]
    assert "[guards]" in found[0].message
    assert "protective_stop" in found[0].message


def test_an_unknown_table_names_the_closest_one():
    text = SAMPLE_TEXT + "\n[provider]\n"
    (issue,) = issues(text)
    assert (issue.code, issue.path, issue.suggestion) == ("unknown_table", "provider", "providers")
    assert issue.line == line_of(text, "[provider]")


@pytest.mark.parametrize(
    ("extra", "expected"),
    [
        ("\n[providers.derbit]\n", ("unknown_table", "providers.derbit", "deribit")),
        ("\n[providers.zzz]\n", ("unknown_table", "providers.zzz", None)),
        ("\n[providers]\nderibt = 1\n", ("unknown_key", "providers.deribt", "deribit")),
    ],
)
def test_an_unknown_name_of_a_named_table(extra, expected):
    (issue,) = issues(SAMPLE_TEXT + extra)
    assert (issue.code, issue.path, issue.suggestion) == expected
    assert issue.line is not None


def test_a_star_accepts_any_name():
    schema = replace(SAMPLE, named={"runs": {"*": {"strategy": Key("str", "Which strategy")}}})
    text = WITHOUT_PROVIDERS
    assert codes(text + '\n[runs."my run"]\nstrategy = "trend"\n', schema) == []
    assert codes(text + '\n[runs."my run"]\n', schema) == [("missing_key", 'runs."my run".strategy')]


@pytest.mark.parametrize(
    ("text", "path"),
    [
        (
            SAMPLE_TEXT.replace("\n[guards]\nprotective_stop = true\n", "").replace("\n[paths]", "guards = 1\n[paths]"),
            "guards",
        ),
        (WITHOUT_PROVIDERS.replace("\n[paths]", "providers = 1\n[paths]"), "providers"),
        (WITHOUT_PROVIDERS + "\n[providers]\nderibit = 1\n", "providers.deribit"),
        (SAMPLE_TEXT.replace('store = "data/store"', "store = {}"), "paths.store"),
    ],
)
def test_a_value_in_place_of_a_table_and_the_reverse(text, path):
    assert codes(text) == [("wrong_type", path)]


@pytest.mark.parametrize(
    ("mode", "expected"),
    [("paper", []), ("demo", [("unset", "limits.max_daily_loss")]), ("live", [("unset", "limits.max_daily_loss")])],
)
def test_unset_is_valid_only_in_paper(mode, expected):
    assert codes(SAMPLE_TEXT.replace('mode = "paper"', f'mode = "{mode}"')) == expected


@pytest.mark.parametrize(("new", "code"), [('mode = "Live"', "bad_value"), ("mode = 1", "wrong_type")])
def test_a_wrong_mode_is_one_issue_and_unset_is_not_judged(new, code):
    assert codes(SAMPLE_TEXT.replace('mode = "paper"', new)) == [(code, "mode")]


def test_the_text_unset_is_refused_where_it_is_not_allowed():
    assert codes(SAMPLE_TEXT.replace('store = "data/store"', 'store = "unset"')) == [("unset", "paths.store")]
    assert codes(SAMPLE_TEXT.replace("n_jobs = 1", 'n_jobs = "unset"')) == [("unset", "compute.n_jobs")]


def test_versions():
    assert codes(SAMPLE_TEXT.replace("config_version = 1", "config_version = 0")) == [("old_version", "config_version")]
    assert codes(SAMPLE_TEXT.replace("config_version = 1", "config_version = 99")) == [
        ("new_version", "config_version")
    ]


def test_another_version_stops_the_other_checks():
    text = SAMPLE_TEXT.replace("config_version = 1", "config_version = 2").replace("seed = ", "sede = ")
    assert codes(text) == [("new_version", "config_version")]


def test_a_version_that_is_not_a_number_does_not_stop_them():
    text = SAMPLE_TEXT.replace("config_version = 1", "config_version = true").replace("n_jobs = 1", "n_jobs = 0")
    assert codes(text) == [("wrong_type", "config_version"), ("bad_value", "compute.n_jobs")]


@pytest.mark.parametrize("value", ["nan", "inf", "-1.0"])
def test_a_limit_is_a_finite_number_from_its_minimum_up(value):
    text = SAMPLE_TEXT.replace('max_daily_loss = "unset"', f"max_daily_loss = {value}")
    assert codes(text) == [("bad_value", "limits.max_daily_loss")]


def test_an_int_is_a_float():
    assert codes(SAMPLE_TEXT.replace('max_daily_loss = "unset"', "max_daily_loss = 10")) == []


def test_a_maximum_is_enforced():
    schema = replace(SAMPLE, tables={**SAMPLE.tables, "guards": {"protective_stop": Key("float", "", maximum=0.2)}})
    assert codes(SAMPLE_TEXT.replace("protective_stop = true", "protective_stop = 0.3"), schema) == [
        ("bad_value", "guards.protective_stop")
    ]
    assert codes(SAMPLE_TEXT.replace("protective_stop = true", "protective_stop = 0.2"), schema) == []


@pytest.mark.parametrize(
    ("new", "expected"),
    [
        ('extra_stores = ["a", 1]', [("wrong_type", "paths.extra_stores")]),
        ('extra_stores = "a"', [("wrong_type", "paths.extra_stores")]),
        ('extra_stores = ["a"]', []),
    ],
)
def test_a_list_of_texts(new, expected):
    assert codes(SAMPLE_TEXT.replace("extra_stores = []", new)) == expected


def test_a_list_holds_only_its_choices():
    paths = {**SAMPLE.tables["paths"], "extra_stores": Key("list[str]", "", choices=("a", "b"))}
    schema = replace(SAMPLE, tables={**SAMPLE.tables, "paths": paths})
    assert codes(SAMPLE_TEXT.replace("extra_stores = []", 'extra_stores = ["b", "a"]'), schema) == []
    assert codes(SAMPLE_TEXT.replace("extra_stores = []", 'extra_stores = ["c"]'), schema) == [
        ("bad_value", "paths.extra_stores")
    ]


def test_a_mode_without_an_execution_layer_is_not_available():
    (issue,) = issues(shipped_text().replace('mode = "paper"', 'mode = "demo"'), SCHEMA)
    assert (issue.code, issue.path, issue.line) == ("bad_value", "mode", 3)
    assert "not available in this version" in issue.message


def test_rules_run_only_when_all_else_is_valid():
    def rule(_):
        yield Issue("bad_value", "compute.seed", None, "from a rule")

    schema = replace(SAMPLE, rules=(rule,))
    assert [(i.message, i.line) for i in issues(SAMPLE_TEXT, schema)] == [("from a rule", line_of(SAMPLE_TEXT, "seed"))]
    assert codes(SAMPLE_TEXT.replace("n_jobs = 1", "n_jobs = 0"), schema) == [("bad_value", "compute.n_jobs")]


@pytest.mark.parametrize("new", [r'store = "D:\temp"', 'extra_stores = ["D:\\bars"]'])
def test_a_control_character_explains_the_backslash(new):
    old = 'store = "data/store"' if new.startswith("store") else "extra_stores = []"
    (issue,) = issues(SAMPLE_TEXT.replace(old, new))
    assert issue.code == "bad_value"
    assert "backslash" in issue.message
    assert "single quotes" in issue.message


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ('""', []),
        ('"2026-12-24"', []),
        ('"2026-12-25"', [("bad_value", "providers.deribit.accept_terms")]),
        ('"20261201"', [("bad_value", "providers.deribit.accept_terms")]),
        ('"2026-02-30"', [("bad_value", "providers.deribit.accept_terms")]),
        ('"yesterday"', [("bad_value", "providers.deribit.accept_terms")]),
        ("2026-12-01", [("wrong_type", "providers.deribit.accept_terms")]),
    ],
)
def test_a_date_is_empty_or_a_past_day_in_quotes(value, expected):
    assert codes(SAMPLE_TEXT.replace('accept_terms = ""', f"accept_terms = {value}")) == expected


def test_without_a_date_for_today_the_clock_is_read():
    text = SAMPLE_TEXT.replace('accept_terms = ""', 'accept_terms = "9999-01-01"')
    assert [i.code for i in validate(tomllib.loads(text), text, SAMPLE)] == ["bad_value"]


@pytest.mark.parametrize(
    "text",
    [
        SAMPLE_TEXT.replace('api_key_env = ""', f"api_key_env = ['{SECRET}']"),
        SAMPLE_TEXT.replace('api_key_env = ""', f'api_key_env = "{SECRET}\\t"'),
        SAMPLE_TEXT.replace('api_key_env = ""', f"api_key_env = {{ {SECRET} = 1 }}"),
        SAMPLE_TEXT.replace('api_key_env = ""', f'api_key_env = ""\napi_key = "{SECRET}"'),
        SAMPLE_TEXT + f'\n[providers.other]\napi_key_env = "{SECRET}"\n',
        SAMPLE_TEXT + f'\n[secrets]\nkey = "{SECRET}"\n',
    ],
)
def test_an_issue_never_shows_what_may_be_a_secret(text):
    found = issues(text)
    assert found
    assert SECRET not in repr(found)


def test_every_message_says_what_to_write():
    text = SAMPLE_TEXT.replace("n_jobs = 1", "n_jobs = 0").replace('device = "cpu"', 'device = "gpu"')
    device, jobs = issues(text)
    assert '"cpu" or "cuda"' in device.message
    assert "a whole number of at least 1" in jobs.message


def test_the_shipped_schema_cannot_be_changed():
    with pytest.raises(TypeError):
        SCHEMA.tables["compute"]["seed"] = Key("int", "")  # type: ignore[index]
    assert isinstance(SCHEMA, Schema)
    assert SCHEMA.root["mode"].protected


TRICKY = """\
# seed = 1 is only a comment, and so is [compute]
title = "n_jobs = 3"
text = \"\"\"
[compute]
seed = 2
\"\"\"
[ providers . deribit ]# no space
enabled = false
[providers.bitstamp]
enabled = true   # enabled = false
[compute]
list = [
    [1, 2],
    "seed = 3",
]
n_jobs = 1
"seed" = 4
[paths]
a.b = 1
'c d'.e = 2
inline = { enabled = true, store = "x" }
"""


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
@pytest.mark.parametrize(
    ("path", "line"),
    [
        ("title", 2),
        ("text", 3),
        ("providers.deribit", 7),
        ("providers.deribit.enabled", 8),
        ("providers.bitstamp", 9),
        ("providers.bitstamp.enabled", 10),
        ("providers.bitstamp.missing", 9),
        ("compute", 11),
        ("compute.list", 12),
        ("compute.n_jobs", 16),
        ("compute.seed", 17),
        ("compute.device", 11),
        ("paths.a.b", 19),
        ('paths."c d".e', 20),
        ("paths.inline.enabled", 21),
        ("paths.inline.missing", 21),
        ("missing", None),
        ("missing.key", None),
        ("paths.a.missing", None),
        ("not a path", None),
    ],
)
def test_find_line(newline, path, line):
    assert find_line(TRICKY.replace("\n", newline), path) == line


def test_find_line_prefers_the_header_of_the_table_itself():
    assert find_line("[a.b]\n[a]\nc = 1\n", "a") == 2


def test_find_line_gives_nothing_for_a_broken_file():
    assert find_line("a = 1\nb = [", "a") is None


def test_a_number_too_large_for_a_float_is_judged_like_any_int():
    assert codes(SAMPLE_TEXT.replace("seed = 20260101", "seed = 1" + "0" * 400)) == []


@pytest.mark.parametrize(("sign", "code"), [("", "new_version"), ("-", "old_version")])
def test_a_huge_config_version_is_an_issue_and_not_quoted(sign, code):
    # tomllib reads any hex integer; Python refuses to print one of more than 4300 digits.
    data = tomllib.loads("config_version = 0x" + "f" * 5000)
    data["config_version"] *= -1 if sign else 1
    (issue,) = validate(data, SAMPLE_TEXT, SAMPLE, today=TODAY)
    assert (issue.code, issue.path) == (code, "config_version")
    assert len(issue.message) < 200


def test_find_line_gives_nothing_when_the_parser_gives_up_on_a_number():
    assert find_line("a = " + "9" * 5000, "a") is None


def test_find_line_gives_nothing_when_the_parser_gives_up_on_nesting(monkeypatch):
    # Which names are nested too deep depends on the patch release of Python, so the parser is made to say so.
    text = "a = 1\n"
    assert find_line(text, "a") == 1
    real = tomllib.loads

    def too_deep(given):
        if given == text:  # the path "a" is still read
            raise RecursionError
        return real(given)

    monkeypatch.setattr(schema_module.tomllib, "loads", too_deep)
    assert find_line(text, "a") is None


def test_the_deepest_key_that_tomllib_accepts_is_an_unknown_table():
    text = SAMPLE_TEXT + ".".join(["a"] * 1000) + " = 1\n"  # inside [recorder]
    (issue,) = issues(text)
    assert (issue.code, issue.path, issue.line) == ("unknown_table", "recorder.a", len(text.splitlines()))

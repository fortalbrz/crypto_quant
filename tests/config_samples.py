"""A larger schema than the shipped one, and a valid file for it: the tests of the configuration share them."""

from __future__ import annotations

from dataclasses import replace

from crypto_quant.config.schema import SCHEMA, Key, Schema

SAMPLE: Schema = replace(
    SCHEMA,
    tables={
        **SCHEMA.tables,
        "limits": {
            "max_daily_loss": Key("float", "Largest loss of a day, USD", minimum=0, unset="paper", protected=True)
        },
        "guards": {"protective_stop": Key("bool", "A stop for every position", protected=True)},
    },
    named={
        "providers": {
            "deribit": {
                "enabled": Key("bool", "Use this source", protected=True),
                "accept_terms": Key("date", "The day you accepted the terms", protected=True),
                "api_key_env": Key("str", "Name of the variable that holds the key"),
            },
        },
    },
    rules=(),
)

SAMPLE_TEXT = """\
# A sample file for the tests.
config_version = 1
mode = "paper"                  # paper | demo | live

[paths]
store = "data/store"
extra_stores = []

# Where the arrays are computed.
[compute]
device = "cpu"
n_jobs = 1
seed = 20260101

[limits]                        # USD
max_daily_loss = "unset"

[guards]
protective_stop = true

[providers.deribit]
enabled = false
accept_terms = ""
api_key_env = ""
"""

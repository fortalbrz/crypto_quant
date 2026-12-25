"""A larger schema than the shipped one, and a valid file for it: the tests of the configuration share them."""

from __future__ import annotations

import tomllib
from dataclasses import replace

from crypto_quant.config.loader import profile_text
from crypto_quant.config.schema import SCHEMA, Key, Schema
from crypto_quant.providers.base import HttpLimits

SHIPPED = HttpLimits.of(tomllib.loads(profile_text())["http"])


def offline_profile(*, tables: bool = True) -> str:
    """The shipped file with every network provider off, so that a test sends nothing.

    With ``tables=False`` it has no table of a provider at all.
    """
    if not tables:
        return profile_text().split("\n[providers.")[0]
    off = profile_text().replace("\nenabled = true\n", "\nenabled = false\n")
    assert off != profile_text()
    return off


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

HTTP_TEXT = """
[http]
requests_per_second = 5
connect_timeout_s = 5
read_timeout_s = 60
request_max_s = 300
max_body_mb = 256
retries = 3
backoff_s = 1
rate_limit_wait_s = 10
rate_limit_tries = 5
max_wait_s = 120
max_hold_s = 86400
clock_warn_s = 60
"""

RECORDER_TEXT = """
[recorder]
option_assets = ["BTC", "ETH"]
option_settlements = ["coin", "usdc"]
min_free_gb = 5
estimate_days = 7
max_failed_days = 3
"""

SAMPLE_TEXT = (
    """\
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
    + HTTP_TEXT
    + RECORDER_TEXT
)

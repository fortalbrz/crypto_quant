"""Contract suites: the checks that a part of your own has to pass (design 14). None of them needs pytest."""

from __future__ import annotations

from crypto_quant.testing.data import Check, CheckResult, ContractFailure, data_checks, run_checks

__all__ = [
    "Check",
    "CheckResult",
    "ContractFailure",
    "data_checks",
    "run_checks",
]

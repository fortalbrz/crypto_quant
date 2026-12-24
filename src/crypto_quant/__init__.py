"""Crypto quant toolkit: market data, signals, backtests, risk and guarded execution."""

from crypto_quant.config.loader import Settings, load_settings
from crypto_quant.errors import (
    BackendError,
    ConfigError,
    ConfigExistsError,
    ConfigMissingError,
    CryptoQuantError,
    DataNotFoundError,
    DependencyError,
)

__all__ = [
    "BackendError",
    "ConfigError",
    "ConfigExistsError",
    "ConfigMissingError",
    "CryptoQuantError",
    "DataNotFoundError",
    "DependencyError",
    "Settings",
    "load_settings",
]
__version__ = "0.1.0.dev0"

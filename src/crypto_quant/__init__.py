"""Crypto quant toolkit: market data, signals, backtests, risk and guarded execution."""

from crypto_quant.config.loader import Settings, load_settings
from crypto_quant.errors import (
    AmbiguousSpecError,
    BackendError,
    ConfigError,
    ConfigExistsError,
    ConfigMissingError,
    CryptoQuantError,
    DataArgumentError,
    DataNotFoundError,
    DependencyError,
    ProviderDisabledError,
    SchemaError,
    StorageError,
)

__all__ = [
    "AmbiguousSpecError",
    "BackendError",
    "ConfigError",
    "ConfigExistsError",
    "ConfigMissingError",
    "CryptoQuantError",
    "DataArgumentError",
    "DataNotFoundError",
    "DependencyError",
    "ProviderDisabledError",
    "SchemaError",
    "Settings",
    "StorageError",
    "load_settings",
]
__version__ = "0.1.0.dev0"

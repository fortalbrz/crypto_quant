"""Exception hierarchy."""

from __future__ import annotations

import pytest

from crypto_quant import errors


@pytest.mark.parametrize(
    "name",
    [
        "AmbiguousSpecError",
        "BackendError",
        "ConfigError",
        "ConfigExistsError",
        "ConfigMissingError",
        "DataArgumentError",
        "DataNotFoundError",
        "DependencyError",
        "SchemaError",
        "StorageError",
    ],
)
def test_every_error_derives_from_the_base(name):
    assert issubclass(getattr(errors, name), errors.CryptoQuantError)


def test_a_missing_file_is_a_configuration_error():
    assert issubclass(errors.ConfigMissingError, errors.ConfigError)
    assert issubclass(errors.ConfigExistsError, errors.ConfigError)


def test_a_missing_dependency_is_an_import_error():
    assert issubclass(errors.DependencyError, ImportError)


def test_data_given_as_an_option_is_a_type_error():
    assert issubclass(errors.DataArgumentError, TypeError)

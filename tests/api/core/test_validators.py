"""
Python module containing unit tests for validator functions.
"""

import pytest

from src.api.core.schema.validators import Validators


class TestValidators:
    def test_validate_month_names(self):
        """
        Test that a list of valid English month names passes through unchanged.
        """
        months = ["March", "April"]
        assert Validators.validate_month_names(months) == months

    def test_validate_month_names_with_an_invalid_month_raises(self):
        """
        Test that an unrecognised month name raises a ValueError.
        """
        with pytest.raises(ValueError, match="Invalid month"):
            Validators.validate_month_names(["Not A Month"])

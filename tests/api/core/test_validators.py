"""
Python module containing unit tests for validator functions.
"""

import pytest

from src.api.core.schema.users import GithubUser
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

    def test_validate_github_email_if_exists(self):
        """
        Test that when validating an existing email it remains unchanged.
        """
        user = GithubUser(id=1234, login="spegg", email="simon-pegg@hotfuzz.com", name="simon pegg")
        assert user.email == "simon-pegg@hotfuzz.com"

    def test_validate_github_email_if_not_exists(self):
        """
        Test that a GitHub email is created when one does not exist.
        """
        user = GithubUser(id=1234, login="spegg", name="simon pegg")
        assert user.email == "spegg@github.com"

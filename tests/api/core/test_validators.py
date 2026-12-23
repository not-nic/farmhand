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

    def test_github_user_keeps_a_null_email(self):
        """
        Test that a GitHub user with no email keeps a null email.
        """
        user = GithubUser(id=1234, login="spegg", name="simon pegg")
        assert user.email is None

    def test_github_user_without_a_name_uses_the_username(self):
        """
        Test that a GitHub user with no display name has their username as their name.
        """
        user = GithubUser(id=1234, login="spegg", name=None)
        assert user.name == "spegg"

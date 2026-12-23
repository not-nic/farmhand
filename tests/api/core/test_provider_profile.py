"""
Unit Tests for the profile every identity provider's user is normalised to.
"""

import pytest

from src.api.core.schema.users import ProviderProfile


class TestProviderProfile:
    @pytest.mark.parametrize(
        "field, value, expected",
        [
            ("name", "n" * 300, "n" * 255),
            ("email", "e" * 300 + "@example.com", None),
            ("avatar_url", "javascript:alert(1)", None),
            ("avatar_url", "http://avatars.example.com/a.png", None),
            (
                "avatar_url",
                "https://avatars.example.com/a.png",
                "https://avatars.example.com/a.png",
            ),
        ],
    )
    def test_field_is_cut_or_dropped_when_it_cannot_be_stored_or_shown(
        self, field, value, expected
    ):
        """
        Test that a long name is cut, and a long email or an avatar that isn't https is dropped.
        :param field: (str) the profile field to set
        :param value: (str) the value from the provider
        :param expected: (str | None) the value in the profile
        """
        profile = ProviderProfile(
            **{"provider_user_id": "1", "username": "user", "name": "user", field: value}
        )

        assert getattr(profile, field) == expected

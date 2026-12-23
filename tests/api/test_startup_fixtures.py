"""
Unit Tests for the start-up Fixtures.
"""

import pytest

from src.api.core.repositories import UserRepository
from src.api.fixtures.fixtures import Fixtures


class TestFixtures:
    @pytest.mark.asyncio
    async def test_create_service_user_ignores_a_github_user_with_the_same_username(
        self, db, github_user_named_like_service_user
    ):
        """
        Test that a new service user is created when a GitHub user already has the service user's username.
        :param db: database session fixture
        :param github_user_named_like_service_user: GitHub user sharing the service user's username
        """
        service_user = await Fixtures.create_service_user()

        try:
            assert service_user.id != github_user_named_like_service_user.id
        finally:
            await UserRepository(db).delete(service_user)

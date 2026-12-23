"""
Unit Tests for the User Repository.
"""

import pytest
from sqlalchemy.exc import IntegrityError

from src.api.core.db import SessionLocal
from src.api.core.repositories import UserRepository


class TestUserRepository:
    @pytest.mark.asyncio
    async def test_create_rejects_a_second_password_account_with_the_same_username(
        self, db, unit_test_user
    ):
        """
        Test that a password account cannot be created when its username is held by another password account.
        :param db: database session fixture, ensuring the tables exist
        :param unit_test_user: the unit test user fixture, a password account with the username
        """
        async with SessionLocal() as session:
            with pytest.raises(IntegrityError):
                await UserRepository(session).create(
                    username=unit_test_user.username, password="hashed", name="duplicate"
                )

    @pytest.mark.asyncio
    async def test_get_password_user_ignores_users_without_a_password(self, db, github_user):
        """
        Test that no user is returned when the username is only held by a GitHub user.
        :param db: database session fixture
        :param github_user: GitHub user fixture, who has no password
        """
        assert await UserRepository(db).get_password_user(github_user.username) is None

"""
Unit Tests for the User Repository.
"""

import pytest
from sqlalchemy.exc import IntegrityError

from src.api.constants import IdentityProvider
from src.api.core.db import SessionLocal
from src.api.core.db.models import User, UserIdentity
from src.api.core.repositories import UserRepository
from tests.conftest import PROVIDER_USER_ID


class TestUserRepository:
    async def test_create_rejects_a_second_password_account_with_the_same_username(
        self, db, unit_test_user
    ):
        """
        Test that a password account can't be created when another one has its username.
        :param db: database session fixture, ensuring the tables exist
        :param unit_test_user: the unit test user fixture, a password account with the username
        """
        async with SessionLocal() as session:
            with pytest.raises(IntegrityError):
                await UserRepository(session).create(
                    username=unit_test_user.username, password="hashed", name="duplicate"
                )

    async def test_get_password_user_ignores_users_without_a_password(self, db, provider_user):
        """
        Test that no user is returned when the username is only held by a provider user.
        :param db: database session fixture
        :param provider_user: the provider user fixture, who has no password
        """
        assert await UserRepository(db).get_password_user(provider_user.username) is None

    async def test_add_provider_user_returns_none_when_the_identity_exists(self, db, provider_user):
        """
        Test that no user is added when their provider identity already exists.
        :param db: database session fixture, ensuring the tables exist
        :param provider_user: the provider user fixture, who holds the identity
        """
        duplicate = User(
            username="duplicate",
            name="duplicate",
            identities=[
                UserIdentity(provider=IdentityProvider.GITHUB, provider_user_id=PROVIDER_USER_ID)
            ],
        )

        async with SessionLocal() as session:
            assert await UserRepository(session).add_provider_user(duplicate) is None

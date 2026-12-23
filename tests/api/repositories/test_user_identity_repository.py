"""
Unit Tests for the User Identity Repository.
"""

import pytest
from sqlalchemy.exc import IntegrityError

from src.api.constants import IdentityProvider
from src.api.core.db import SessionLocal
from src.api.core.repositories import UserIdentityRepository
from tests.conftest import GITHUB_TESTING_ID


class TestUserIdentityRepository:
    @pytest.mark.asyncio
    async def test_create_rejects_a_duplicate_provider_user_id(
        self, db, github_user, unit_test_user
    ):
        """
        Test that an identity cannot be created when its provider and provider user id are already linked to another user.
        :param db: database session fixture, ensuring the tables exist
        :param github_user: GitHub user fixture, who already has the identity
        :param unit_test_user: the unit test user fixture to link the duplicate identity to
        """
        async with SessionLocal() as session:
            with pytest.raises(IntegrityError):
                await UserIdentityRepository(session).create(
                    user_id=unit_test_user.id,
                    provider=IdentityProvider.GITHUB,
                    provider_user_id=GITHUB_TESTING_ID,
                )

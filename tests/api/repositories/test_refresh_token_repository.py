"""
Module for testing the Refresh Token repository.
"""

from datetime import UTC, datetime, timedelta

import pytest

from src.api.core.repositories import RefreshTokenRepository


class TestRefreshTokenRepository:
    @pytest.mark.asyncio
    async def test_mark_used_only_succeeds_once(self, refresh_token, get_token_row, db):
        """
        Test that only the first of two attempts to mark a token as used succeeds.
        :param refresh_token: the refresh token from logging in
        :param get_token_row: function reading the stored row of a refresh token
        :param db: database session fixture
        """
        repository = RefreshTokenRepository(db)
        row = await get_token_row(refresh_token)

        results = [await repository.mark_used(row.id, datetime.now(UTC)) for _ in range(2)]
        await repository.save()

        assert results == [True, False]

    @pytest.mark.asyncio
    async def test_mark_used_fails_for_a_revoked_token(self, refresh_token, get_token_row, db):
        """
        Test that a revoked token can't be marked as used.
        :param refresh_token: the refresh token from logging in
        :param get_token_row: function reading the stored row of a refresh token
        :param db: database session fixture
        """
        repository = RefreshTokenRepository(db)
        row = await repository.update(
            await get_token_row(refresh_token), revoked_at=datetime.now(UTC)
        )

        assert await repository.mark_used(row.id, datetime.now(UTC)) is False

    @pytest.mark.asyncio
    async def test_expiry_is_returned_in_utc_from_sqlite(self, refresh_token, get_token_row):
        """
        Test that stored datetimes are returned in UTC, as SQLite drops the timezone.
        :param refresh_token: the refresh token from logging in
        :param get_token_row: function reading the stored row of a refresh token
        """
        row = await get_token_row(refresh_token)

        assert row.expires_at.utcoffset() == timedelta(0)

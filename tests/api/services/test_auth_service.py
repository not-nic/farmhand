"""
Unit Tests for the Auth Service sessions and refresh tokens.
"""

from datetime import timedelta

import pytest

from src.api.core.config import settings
from src.api.services.auth import AuthService, InvalidRefreshTokenError
from tests.conftest import UNIT_TESTING_PASSWORD, UNIT_TESTING_USER


class TestAuthService:
    @pytest.fixture
    def auth_service(self, db) -> AuthService:
        """
        Fixture for the auth service.
        :param db: database session fixture.
        :return: (AuthService) the service.
        """
        return AuthService(db)

    @pytest.fixture
    async def tokens(self, auth_service, unit_test_user):
        """
        Fixture for the tokens of logging the unit test user in.
        :param auth_service: the auth service
        :param unit_test_user: the unit test user fixture
        :return: (IssuedTokens) the tokens of the new session.
        """
        return await auth_service.login(UNIT_TESTING_USER, UNIT_TESTING_PASSWORD)

    async def test_refresh_returns_a_different_refresh_token(self, auth_service, tokens):
        """
        Test that refreshing returns a new refresh token.
        :param auth_service: the auth service
        :param tokens: the tokens of the unit test user's login
        """
        refreshed = await auth_service.refresh(tokens.refresh_token)

        assert refreshed.refresh_token != tokens.refresh_token

    async def test_refresh_restarts_the_refresh_token_lifetime(self, auth_service, tokens):
        """
        Test that the refreshed token expires later than the one it replaced.
        :param auth_service: the auth service
        :param tokens: the tokens of the unit test user's login
        """
        refreshed = await auth_service.refresh(tokens.refresh_token)

        assert refreshed.refresh_expires_at > tokens.refresh_expires_at

    async def test_refresh_never_outlasts_the_session(self, mocker, auth_service):
        """
        Test that a refreshed token expires when the session does, not a full lifetime later.
        :param mocker: pytest mocker
        :param auth_service: the auth service
        """
        mocker.patch.object(settings, "REFRESH_SESSION_LIFETIME", timedelta(days=1))
        tokens = await auth_service.login(UNIT_TESTING_USER, UNIT_TESTING_PASSWORD)

        refreshed = await auth_service.refresh(tokens.refresh_token)

        assert refreshed.refresh_expires_at == tokens.refresh_expires_at

    async def test_refresh_token_can_be_reused_within_the_grace_period(self, auth_service, tokens):
        """
        Test that a refresh token still works when it is used twice within the grace period.
        :param auth_service: the auth service
        :param tokens: the tokens of the unit test user's login
        """
        await auth_service.refresh(tokens.refresh_token)

        assert await auth_service.refresh(tokens.refresh_token)

    async def test_refresh_token_reuse_after_the_grace_period_revokes_the_session(
        self, mocker, auth_service, tokens
    ):
        """
        Test that reusing a token after the grace period is refused, as is its replacement.
        :param mocker: pytest mocker
        :param auth_service: the auth service
        :param tokens: the tokens of the unit test user's login
        """
        mocker.patch.object(settings, "REFRESH_TOKEN_GRACE_PERIOD", timedelta(seconds=-1))
        refreshed = await auth_service.refresh(tokens.refresh_token)

        with pytest.raises(InvalidRefreshTokenError):
            await auth_service.refresh(tokens.refresh_token)
        with pytest.raises(InvalidRefreshTokenError):
            await auth_service.refresh(refreshed.refresh_token)

    async def test_refresh_is_refused_when_the_token_has_expired(self, mocker, auth_service):
        """
        Test that an expired refresh token is refused.
        :param mocker: pytest mocker
        :param auth_service: the auth service
        """
        mocker.patch.object(settings, "REFRESH_TOKEN_LIFETIME", timedelta(seconds=-1))
        tokens = await auth_service.login(UNIT_TESTING_USER, UNIT_TESTING_PASSWORD)

        with pytest.raises(InvalidRefreshTokenError):
            await auth_service.refresh(tokens.refresh_token)

    async def test_refresh_is_refused_when_the_user_is_inactive(self, auth_service, inactive_user):
        """
        Test that a refresh token of an inactive user is refused.
        :param auth_service: the auth service
        :param inactive_user: the inactive user fixture
        """
        tokens = await auth_service.start_session(inactive_user)

        with pytest.raises(InvalidRefreshTokenError):
            await auth_service.refresh(tokens.refresh_token)

    async def test_refresh_is_refused_after_logout(self, auth_service, tokens):
        """
        Test that a refresh token is refused once its session has logged out.
        :param auth_service: the auth service
        :param tokens: the tokens of the unit test user's login
        """
        await auth_service.logout(tokens.refresh_token)

        with pytest.raises(InvalidRefreshTokenError):
            await auth_service.refresh(tokens.refresh_token)

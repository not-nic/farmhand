"""
Refresh Token Repository containing refresh token database interactions.
see: base_repository.py to see the base repository to inherit from.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import delete, exists, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.core.db.models import RefreshToken
from src.api.core.repositories.base_repository import Repository


class RefreshTokenRepository(Repository[RefreshToken]):
    """
    Refresh Token Repository for interaction with the DB. Write methods don't commit.
    """

    def __init__(self, db: AsyncSession) -> None:
        super().__init__(db, RefreshToken)

    async def get_by_hash(self, token_hash: str) -> RefreshToken | None:
        """
        Get a refresh token by the hash of the token.

        :param token_hash: (str) SHA-256 hash of the token
        :return: (RefreshToken | None) the matching token, or None.
        """
        stmt = (
            select(RefreshToken)
            .where(RefreshToken.token_hash == token_hash)
            .execution_options(populate_existing=True)
        )
        return (await self.db.execute(stmt)).scalars().first()

    async def mark_used(self, token_id: UUID, used_at: datetime) -> bool:
        """
        Mark a token as used in one conditional update, so only one caller can win.

        :param token_id: (UUID) id of the token to mark
        :param used_at: (datetime) when the token was used
        :return: (bool) if this call marked the token.
        """
        stmt = (
            update(RefreshToken)
            .where(
                RefreshToken.id == token_id,
                RefreshToken.used_at.is_(None),
                RefreshToken.revoked_at.is_(None),
            )
            .values(used_at=used_at)
            .execution_options(synchronize_session=False)
        )
        return (await self.db.execute(stmt)).rowcount == 1

    async def session_has_revoked_token(self, session_id: UUID) -> bool:
        """
        Check if any token in a session has been revoked.

        :param session_id: (UUID) the session to check
        :return: (bool) if a token in the session is revoked.
        """
        stmt = select(
            exists().where(
                RefreshToken.session_id == session_id, RefreshToken.revoked_at.is_not(None)
            )
        )
        return bool((await self.db.execute(stmt)).scalar())

    async def revoke_session(self, session_id: UUID, revoked_at: datetime) -> None:
        """
        Revoke every token in a session that is not already revoked.

        :param session_id: (UUID) the session to revoke
        :param revoked_at: (datetime) when the session was revoked
        """
        stmt = (
            update(RefreshToken)
            .where(RefreshToken.session_id == session_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=revoked_at)
            .execution_options(synchronize_session=False)
        )
        await self.db.execute(stmt)

    async def delete_expired(self, user_id: UUID, now: datetime) -> None:
        """
        Delete a user's tokens that have expired.

        :param user_id: (UUID) the user whose tokens to clean up
        :param now: (datetime) the time tokens are checked against
        """
        stmt = (
            delete(RefreshToken)
            .where(RefreshToken.user_id == user_id, RefreshToken.expires_at < now)
            .execution_options(synchronize_session=False)
        )
        await self.db.execute(stmt)

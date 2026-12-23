"""
User Repository containing user database interactions.
see: base_repository.py to see the base repository to inherit from.
"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.core.db.models import User
from src.api.core.repositories.base_repository import Repository


class UserRepository(Repository[User]):
    """
    User Repository for interaction with the DB
    """

    def __init__(self, db: AsyncSession):
        super().__init__(db, User)

    async def get_password_user(self, username: str) -> User | None:
        """
        Get a password account by its username, ignoring users that sign in with an identity provider.

        :param username: (str) the username of the password account
        :return: (User | None) the password account with the username, or None.
        """
        stmt = select(User).where(User.username == username, User.password.is_not(None))
        return (await self.db.execute(stmt)).scalars().first()

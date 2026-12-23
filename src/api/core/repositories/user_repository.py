"""
User Repository containing user database interactions.
see: base_repository.py to see the base repository to inherit from.
"""

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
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
        Get a password account by its username, ignoring identity provider users.

        :param username: (str) the username of the password account
        :return: (User | None) the password account with the username, or None.
        """
        stmt = select(User).where(User.username == username, User.password.is_not(None))
        return (await self.db.execute(stmt)).scalars().first()

    async def add_provider_user(self, user: User) -> User | None:
        """
        Add a new user with their identity without committing.

        A concurrent first login can insert the identity first, which rolls back the session.

        :param user: (User) the new user, with their identity
        :return: (User | None) the added user, or None if the identity already exists.
        """
        try:
            return await self.add(user)
        except IntegrityError:
            await self.db.rollback()
            return None

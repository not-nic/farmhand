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

    async def get_by_username(self, username: str) -> User | None:
        """
        get a user by their username
        :param username:
        :return: the user that matches the username, or none.
        """
        stmt = select(User).where(User.username == username)
        return (await self.db.execute(stmt)).scalars().first()

    async def get_by_email(self, email: str) -> User | None:
        """
        get a user by their email
        :param email: the users email
        :return: the user that matches the email, or none.
        """
        stmt = select(User).where(User.email_address == email)
        return (await self.db.execute(stmt)).scalars().first()

    async def get_by_github_id(self, github_id: int) -> User | None:
        """
        get a user by their email
        :param github_id: the users GitHub ID.
        :return: the user that matches the email, or none.
        """
        stmt = select(User).where(User.github_id == github_id)
        return (await self.db.execute(stmt)).scalars().first()

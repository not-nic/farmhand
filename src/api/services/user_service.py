"""
Python module containing a user service for finding and creating users from identity providers.
"""

from sqlalchemy.ext.asyncio import AsyncSession

from src.api.constants import IdentityProvider
from src.api.core.db.models import User, UserIdentity
from src.api.core.logger import logger
from src.api.core.repositories import UserIdentityRepository, UserRepository
from src.api.core.schema.users import GithubUser


class UserService:
    """
    Python class for the User Service for managing users that sign in with an identity provider.
    """

    def __init__(self, db: AsyncSession) -> None:
        self.user_repository = UserRepository(db)
        self.identity_repository = UserIdentityRepository(db)

    async def get_or_create_github_user(self, github_user: GithubUser) -> User:
        """
        Find the user for a GitHub account and update their profile, or create the user and identity together.

        :param github_user: (GithubUser) the GitHub profile of the signed in user
        :return: (User) the existing or newly created user
        """
        identity = await self.identity_repository.get_by_provider_user_id(
            IdentityProvider.GITHUB, str(github_user.id)
        )

        if identity:
            user = await self.user_repository.get_by_id(identity.user_id)
            user.username = github_user.username
            user.email_address = github_user.email
            user.avatar_url = github_user.avatar_url
        else:
            logger.info("[User Service]: GitHub user does not exist, creating a new user")
            user = await self.user_repository.add(
                User(
                    username=github_user.username,
                    email_address=github_user.email,
                    avatar_url=github_user.avatar_url,
                    name=github_user.name,
                    identities=[
                        UserIdentity(
                            provider=IdentityProvider.GITHUB,
                            provider_user_id=str(github_user.id),
                        )
                    ],
                )
            )

        await self.user_repository.save()
        return user

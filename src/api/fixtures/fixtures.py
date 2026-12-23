"""
Module for initialisation scripts (fixtures) to be run
on the start-up of the application.
"""

from src.api.core.config import settings
from src.api.core.db import db_session
from src.api.core.db.models.users import User
from src.api.core.logger import logger
from src.api.core.repositories.user_repository import UserRepository
from src.api.core.security import Security


class Fixtures:
    """
    Fixtures class to define data on application startup, e.g. creating a service_user.
    """

    @staticmethod
    async def create_service_user() -> User:
        """
        Python fixture to create or update a service-user on startup of the application.
        If the service user already exists, update the username, email, and password.
        :return: (User) the created or updated user.
        """

        user_data = {
            "username": settings.SERVICE_USER_USERNAME,
            "email_address": settings.SERVICE_USER_EMAIL,
            "password": Security.get_password_hash(settings.SERVICE_USER_PASSWORD),
            "name": "service-user",
        }

        async with db_session() as session:
            user_repository = UserRepository(session)
            service_user = await user_repository.get_password_user(
                username=settings.SERVICE_USER_USERNAME
            )

            if not service_user:
                logger.info("Creating service user...")
                service_user = await user_repository.create(**user_data)
                logger.info("Service user created - %s", service_user.email_address)
            else:
                logger.info("Service user already exists, updating values if changed.")
                await user_repository.update(service_user, **user_data)

            return service_user

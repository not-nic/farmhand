"""
Pytest conftest.py containing test setup, TestClient Fixtures and other mocks.
"""

from collections.abc import AsyncGenerator, Generator
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from main import app
from src.api.constants import IdentityProvider
from src.api.core.config import settings
from src.api.core.db import SessionLocal
from src.api.core.db.models import User
from src.api.core.db.models._model_base import SqlAlchemyBase
from src.api.core.repositories import UserIdentityRepository, UserRepository
from src.api.core.security import Security

pytest_plugins = ["tests.fixtures"]

UNIT_TESTING_USER = "unit-testing-user"
UNIT_TESTING_PASSWORD = "unit-testing-password"
PROVIDER_USER_ID = "provider-account-1"
TEST_BASE_URL = "https://testserver"


@pytest.fixture(scope="session")
async def db():
    """
    Fixture providing a database session
    :return: database session fixture.
    """
    # TestClient runs each request on its own event loop, so connections can't be pooled.
    engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
    SessionLocal.configure(bind=engine)

    async with engine.begin() as connection:
        await connection.run_sync(SqlAlchemyBase.metadata.drop_all)
        await connection.run_sync(SqlAlchemyBase.metadata.create_all)

    async with SessionLocal() as db:
        yield db

    await engine.dispose()


@pytest.fixture(scope="session")
def client(db, make_httpserver):
    """
    Fixture for a FastAPI test client.
    """
    settings.DATA_API_URL = make_httpserver.url_for("")
    return TestClient(app, base_url=TEST_BASE_URL)


@pytest.fixture(scope="session")
async def unit_test_user(db) -> AsyncGenerator[User, Any]:
    """
    Fixture for creating a user in the 'SQLite test database'
    :return: The user object.
    """
    user_repository = UserRepository(db)
    test_user = await user_repository.create(
        username=UNIT_TESTING_USER,
        password=Security.get_password_hash(UNIT_TESTING_PASSWORD),
        email_address="unit-test@mail.com",
        name="unit-tester",
    )

    yield await user_repository.get_by_id(test_user.id)
    await user_repository.delete(test_user)


@pytest.fixture(scope="session")
def session(client, unit_test_user) -> Generator[str | None, Any]:
    """
    Sign the shared test client in as the unit test user with the access token in the auth header.
    :param unit_test_user: The mock unit test user
    :param client: The FastAPI test client
    :return: the access token
    """
    payload = {"username": UNIT_TESTING_USER, "password": UNIT_TESTING_PASSWORD}
    result = client.post(url=f"{settings.API_V1_STR}/auth/login", json=payload)
    access_token = result.json()["access_token"]
    client.headers["Authorization"] = f"Bearer {access_token}"
    client.cookies.clear()
    yield access_token
    client.headers.pop("Authorization", None)


@pytest.fixture(scope="session")
def user_id(unit_test_user) -> Any:
    """
    Fixture for the user_id of the unit testing account.
    :return: (UUID) unit test user id
    """
    return unit_test_user.id


@pytest.fixture
async def service_user(db) -> AsyncGenerator[User, Any]:
    """
    Fixture for the service user, removed after the test.
    :param db: database session fixture.
    :return: (User) the service user.
    """
    user = await UserRepository(db).create(
        username=settings.SERVICE_USER_USERNAME,
        password=Security.get_password_hash(settings.SERVICE_USER_PASSWORD),
        name="service-user",
    )
    yield user
    await UserRepository(db).delete(user)


@pytest.fixture
async def inactive_user(db) -> AsyncGenerator[User, Any]:
    """
    Fixture for a user with a password who is not active, removed after the test.
    :param db: database session fixture.
    :return: (User) the inactive user.
    """
    user = await UserRepository(db).create(
        username="inactive-testing-user",
        password=Security.get_password_hash(UNIT_TESTING_PASSWORD),
        name="inactive-user",
        is_active=False,
    )
    yield user
    await UserRepository(db).delete(user)


@pytest.fixture
async def provider_user(db) -> AsyncGenerator[User, Any]:
    """
    Fixture for a user with no password and a GitHub identity, removed after the test.
    :param db: database session fixture.
    :return: (User) the provider user, whose identity id is PROVIDER_USER_ID.
    """
    user = await UserRepository(db).create(
        username=f"provider-user-{uuid4().hex}",
        name="provider-user",
        email_address="provider-user@example.com",
        avatar_url="https://avatars.example.com/provider-user.png",
    )
    await UserIdentityRepository(db).create(
        user_id=user.id, provider=IdentityProvider.GITHUB, provider_user_id=PROVIDER_USER_ID
    )
    yield user
    await UserRepository(db).delete(user)


@pytest.fixture
def auth_client(db) -> Generator[TestClient, Any]:
    """
    Fixture for a signed out test client with its own cookie jar.
    :param db: database session fixture, ensuring the tables exist.
    :return: (TestClient) a client that shares no cookies or headers with other tests.
    """
    client = TestClient(app, base_url=TEST_BASE_URL)
    yield client
    client.close()

"""
Pytest conftest.py containing test setup, TestClient Fixtures and other mocks.
"""

from collections.abc import AsyncGenerator, Callable, Generator
from datetime import UTC, datetime
from typing import Any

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
from src.api.core.schema.users import TokenModel
from src.api.core.security import Security, github

pytest_plugins = "tests.fixtures"

UNIT_TESTING_USER = "unit-testing-user"
UNIT_TESTING_PASSWORD = "unit-testing-password"
GITHUB_TESTING_USER = "github-testing-user"
GITHUB_TESTING_ID = "123456"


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
    return TestClient(app)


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


async def _create_github_user(db, provider_user_id: str, **user_fields) -> User:
    """
    Create a user with no password and a GitHub identity.
    :param db: database session fixture.
    :param provider_user_id: (str) the GitHub id to link to the user.
    :param user_fields: fields for the user.
    :return: (User) the created user.
    """
    user = await UserRepository(db).create(**user_fields)
    await UserIdentityRepository(db).create(
        user_id=user.id, provider=IdentityProvider.GITHUB, provider_user_id=provider_user_id
    )
    return user


@pytest.fixture(scope="session")
async def github_user(db) -> AsyncGenerator[User, Any]:
    """
    Fixture for creating a user with a GitHub identity in the 'SQLite test database'
    :return: The user object.
    """
    github_test_user = await _create_github_user(
        db,
        GITHUB_TESTING_ID,
        username=GITHUB_TESTING_USER,
        email_address="github-user@github.com",
        avatar_url="https://avatars.example.com/github-user.png",
        name="github-user",
    )
    yield await UserRepository(db).get_by_id(github_test_user.id)
    await UserRepository(db).delete(github_test_user)


@pytest.fixture
async def inactive_github_user(db) -> AsyncGenerator[User, Any]:
    """
    Fixture for creating a user with a GitHub identity who is not active, removed after the test.
    :param db: database session fixture.
    :return: (User) the inactive GitHub user.
    """
    user = await _create_github_user(
        db, "222222", username="inactive-github-user", name="inactive-github-user", is_active=False
    )
    yield user
    await UserRepository(db).delete(user)


@pytest.fixture
async def github_user_named_like_service_user(db) -> AsyncGenerator[User, Any]:
    """
    Fixture for creating a GitHub user with the service user's username and email, removed after the test.
    :param db: database session fixture.
    :return: (User) the GitHub user sharing the service user's details.
    """
    user = await _create_github_user(
        db,
        "333333",
        username=settings.SERVICE_USER_USERNAME,
        email_address=settings.SERVICE_USER_EMAIL,
        name="github-service-lookalike",
    )
    yield user
    await UserRepository(db).delete(user)


@pytest.fixture(scope="session")
def session(client, unit_test_user) -> Generator[str | None, Any]:
    """
    Create a session for the unit test user.
    :param unit_test_user: The mock unit test user
    :param client: The FastAPI test client
    :return: the session token
    """
    payload = {"username": UNIT_TESTING_USER, "password": UNIT_TESTING_PASSWORD}
    result = client.post(url=f"{settings.API_V1_STR}/auth/login", json=payload)
    session_token = result.cookies.get("farmhand_user")
    client.cookies["farmhand_user"] = session_token
    yield session_token


@pytest.fixture
async def service_user(db) -> AsyncGenerator[User, Any]:
    """
    Fixture for creating the service user, removed after the test.
    :param db: database session fixture.
    :return: (User) the service user.
    """
    user_repository = UserRepository(db)
    user = await user_repository.create(
        username=settings.SERVICE_USER_USERNAME,
        password=Security.get_password_hash(settings.SERVICE_USER_PASSWORD),
        email_address=settings.SERVICE_USER_EMAIL,
        name="service-user",
    )
    yield user
    await user_repository.delete(user)


@pytest.fixture
async def inactive_user(db) -> AsyncGenerator[User, Any]:
    """
    Fixture for creating a user with a password who is not active, removed after the test.
    :param db: database session fixture.
    :return: (User) the inactive user.
    """
    user_repository = UserRepository(db)
    user = await user_repository.create(
        username="inactive-testing-user",
        password=Security.get_password_hash(UNIT_TESTING_PASSWORD),
        email_address="inactive-user@mail.com",
        name="inactive-user",
        is_active=False,
    )
    yield user
    await user_repository.delete(user)


@pytest.fixture
async def deleted_user(db) -> User:
    """
    Fixture for a user that has been removed from the database.
    :param db: database session fixture.
    :return: (User) the removed user, whose id no longer exists.
    """
    user_repository = UserRepository(db)
    user = await user_repository.create(
        username="deleted-testing-user",
        password=Security.get_password_hash(UNIT_TESTING_PASSWORD),
        email_address="deleted-user@mail.com",
        name="deleted-user",
    )
    await user_repository.delete(user)
    return user


@pytest.fixture
def client_for_user(client) -> Generator[Callable[[User | None], TestClient], Any]:
    """
    Fixture returning a function that builds a test client signed in as a user, or signed out for None, so the shared client's cookies are untouched.
    :param client: the shared FastAPI test client, ensuring the database is set up.
    :return: (Callable) function taking a user and returning a separate test client.
    """
    clients: list[TestClient] = []

    def _client_for_user(user: User | None) -> TestClient:
        user_client = TestClient(app)
        clients.append(user_client)
        if user:
            token = TokenModel(
                sub=user.id,
                exp=datetime.now(UTC) + settings.JWT_TOKEN_EXPIRATION_TIME,
                iat=datetime.now(UTC),
            )
            user_client.cookies["farmhand_user"] = Security.encode_jwt(token)
        return user_client

    yield _client_for_user

    for user_client in clients:
        user_client.close()


@pytest.fixture(scope="session")
def user_id(unit_test_user) -> Any:
    """
    Fixture for the user_id of the unit testing account.
    :return: (UUID) unit test user id
    """
    return unit_test_user.id


@pytest.fixture
async def mock_github_login(mocker):
    """
    Mock the '/github' login and redirect request
    :param mocker: pytest-mocker
    :return: the mocked authorize_redirect object.
    """

    async def _mock_redirect(request, redirect_uri):
        """Mock the GitHub redirect"""
        return None

    return mocker.patch.object(github, "authorize_redirect", side_effect=_mock_redirect)


@pytest.fixture
async def mock_github_profile(mocker, db) -> AsyncGenerator[Callable[..., None], Any]:
    """
    Fixture returning a function that mocks the GitHub callback to return a profile, removing any user created for a new GitHub id after the test.
    :param mocker: pytest mocker
    :param db: database session fixture.
    :return: (Callable) function taking the GitHub profile fields as keyword arguments.
    """
    github_ids: list[str] = []

    def _mock_github_profile(id: str = GITHUB_TESTING_ID, **profile) -> None:
        if id != GITHUB_TESTING_ID:
            github_ids.append(id)

        async def _mock_github_token_response(url, token):
            """Mock the GitHub token check"""
            mock_response = mocker.MagicMock()
            mock_response.json.return_value = {"id": int(id), **profile}
            return mock_response

        mocker.patch.object(
            github, "authorize_access_token", return_value={"access_token": "some-token"}
        )
        mocker.patch.object(github, "get", side_effect=_mock_github_token_response)

    yield _mock_github_profile

    identity_repository = UserIdentityRepository(db)
    user_repository = UserRepository(db)
    for github_id in github_ids:
        identity = await identity_repository.get_by_provider_user_id(
            IdentityProvider.GITHUB, github_id
        )
        if identity and (created_user := await user_repository.get_by_id(identity.user_id)):
            await user_repository.delete(created_user)

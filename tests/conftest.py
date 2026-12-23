"""
Pytest conftest.py containing test setup, TestClient Fixtures and other mocks.
"""

from collections.abc import AsyncGenerator, Awaitable, Callable, Generator
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import jwt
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
from src.api.core.repositories import (
    RefreshTokenRepository,
    UserIdentityRepository,
    UserRepository,
)
from src.api.core.security import Security
from src.api.services.providers.github import GithubProvider

pytest_plugins = "tests.fixtures"

UNIT_TESTING_USER = "unit-testing-user"
UNIT_TESTING_PASSWORD = "unit-testing-password"
TEST_BASE_URL = "https://testserver"
GITHUB_TESTING_USER = "github-testing-user"
GITHUB_TESTING_ID = "123456"
NEW_GITHUB_ID = "654321"
RETURNING_GITHUB_ID = "444444"
GITHUB_ACCESS_TOKEN = "gho_unit-testing-provider-token"
PKCE_VERIFIER = "unit-testing-code-verifier-0123456789abcdefghij"
GITHUB_REDIRECT_URI = f"{TEST_BASE_URL}/auth/callback/github"
PRIMARY_VERIFIED_EMAIL = [{"email": "github-user@github.com", "primary": True, "verified": True}]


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
def create_github_user(db) -> Callable[..., Awaitable[User]]:
    """
    Fixture returning a function that creates a user with no password and a GitHub identity.
    :param db: database session fixture.
    :return: (Callable) async function taking the GitHub id and the user's fields.
    """

    async def _create_github_user(provider_user_id: str, **user_fields: Any) -> User:
        user = await UserRepository(db).create(**user_fields)
        await UserIdentityRepository(db).create(
            user_id=user.id, provider=IdentityProvider.GITHUB, provider_user_id=provider_user_id
        )
        return user

    return _create_github_user


@pytest.fixture(scope="session")
async def github_user(db, create_github_user) -> AsyncGenerator[User, Any]:
    """
    Fixture for creating a user with a GitHub identity in the 'SQLite test database'
    :return: The user object.
    """
    github_test_user = await create_github_user(
        GITHUB_TESTING_ID,
        username=GITHUB_TESTING_USER,
        email_address="github-user@github.com",
        avatar_url="https://avatars.example.com/github-user.png",
        name="github-user",
    )
    yield await UserRepository(db).get_by_id(github_test_user.id)
    await UserRepository(db).delete(github_test_user)


@pytest.fixture
async def returning_github_user(db, create_github_user) -> AsyncGenerator[User, Any]:
    """
    Fixture for creating a GitHub user whose profile a login changes, removed after the test.
    :param db: database session fixture.
    :return: (User) the returning GitHub user.
    """
    user = await create_github_user(
        RETURNING_GITHUB_ID,
        username="returning-github-user",
        email_address="returning-user@github.com",
        avatar_url="https://avatars.example.com/returning-user.png",
        name="returning-github-user",
    )
    yield user
    await UserRepository(db).delete(user)


@pytest.fixture
async def inactive_github_user(db, create_github_user) -> AsyncGenerator[User, Any]:
    """
    Fixture for creating a user with a GitHub identity who is not active, removed after the test.
    :param db: database session fixture.
    :return: (User) the inactive GitHub user.
    """
    user = await create_github_user(
        "222222", username="inactive-github-user", name="inactive-github-user", is_active=False
    )
    yield user
    await UserRepository(db).delete(user)


@pytest.fixture
async def github_user_named_like_service_user(db, create_github_user) -> AsyncGenerator[User, Any]:
    """
    Fixture for creating a GitHub user with the service user's details, removed after the test.
    :param db: database session fixture.
    :return: (User) the GitHub user sharing the service user's details.
    """
    user = await create_github_user(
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
    Fixture returning a function that builds a separate test client signed in as a user.
    :param client: the shared FastAPI test client, ensuring the database is set up.
    :return: (Callable) function taking a user, or None for a signed out client.
    """
    clients: list[TestClient] = []

    def _client_for_user(user: User | None) -> TestClient:
        user_client = TestClient(app, base_url=TEST_BASE_URL)
        clients.append(user_client)
        if user:
            access_token = Security.create_access_token(user.id)
            user_client.headers["Authorization"] = f"Bearer {access_token}"
        return user_client

    yield _client_for_user

    for user_client in clients:
        user_client.close()


@pytest.fixture
def auth_client(client_for_user) -> TestClient:
    """
    Fixture for a signed out test client with its own cookie jar, closed after the test.
    :param client_for_user: function building a test client signed in as a user
    :return: (TestClient) a client that shares no cookies or headers with other tests.
    """
    return client_for_user(None)


@pytest.fixture
async def password_user(db) -> AsyncGenerator[User, Any]:
    """
    Fixture for creating a user with a password, removed with their refresh tokens after the test.
    :param db: database session fixture.
    :return: (User) the password user.
    """
    user_repository = UserRepository(db)
    user = await user_repository.create(
        username="password-testing-user",
        password=Security.get_password_hash(UNIT_TESTING_PASSWORD),
        email_address="password-user@mail.com",
        name="password-user",
    )
    yield user
    await user_repository.delete(user)


@pytest.fixture
def login_response(auth_client, password_user):
    """
    Fixture for the response of logging the password user in with a fresh test client.
    :param auth_client: a signed out test client
    :param password_user: the password user fixture
    :return: (Response) the login response, which holds the refresh token cookie.
    """
    payload = {"username": password_user.username, "password": UNIT_TESTING_PASSWORD}
    return auth_client.post(url=f"{settings.API_V1_STR}/auth/login", json=payload)


@pytest.fixture
def refresh_token(login_response) -> str:
    """
    Fixture for the refresh token the password user received when logging in.
    :param login_response: the login response
    :return: (str) the refresh token from the cookie.
    """
    return login_response.cookies["farmhand_refresh"]


@pytest.fixture
def post_with_refresh_token(auth_client) -> Callable[[str, str | None], Any]:
    """
    Fixture returning a function that posts to an auth route with a given refresh token.
    :param auth_client: a signed out test client
    :return: (Callable) function taking the route name and a refresh token, or None.
    """

    def _post(route: str, token: str | None) -> Any:
        headers = {"Cookie": f"farmhand_refresh={token}"} if token else {}
        return auth_client.post(f"{settings.API_V1_STR}/auth/{route}", headers=headers)

    return _post


@pytest.fixture
def get_token_row(db) -> Callable[[str], Any]:
    """
    Fixture returning a function that reads the stored row of a refresh token, as saved by the API.
    :param db: database session fixture.
    :return: (Callable) async function taking a refresh token and returning its RefreshToken row.
    """

    async def _get_token_row(token: str):
        return await RefreshTokenRepository(db).get_by_hash(Security.hash_refresh_token(token))

    return _get_token_row


@pytest.fixture
async def rotated_tokens(
    post_with_refresh_token, refresh_token, get_token_row, db
) -> tuple[str, str]:
    """
    Fixture for a refreshed session whose old token was used past the grace period.
    :param post_with_refresh_token: function posting to an auth route with a given refresh token
    :param refresh_token: the refresh token from logging in
    :param get_token_row: function reading the stored row of a refresh token
    :param db: database session fixture.
    :return: (tuple[str, str]) the old refresh token and the one that replaced it.
    """
    response = post_with_refresh_token("refresh", refresh_token)
    old_row = await get_token_row(refresh_token)
    await RefreshTokenRepository(db).update(
        old_row, used_at=datetime.now(UTC) - timedelta(minutes=1)
    )
    return refresh_token, response.cookies["farmhand_refresh"]


@pytest.fixture
def forge_token() -> Callable[..., str]:
    """
    Fixture returning a function that signs an access token for a user.
    :return: (Callable) function taking a user, key, algorithm and claims, where None drops a claim.
    """

    def _forge_token(user: User, key: str | None = None, algorithm: str = "HS256", **claims) -> str:
        now = datetime.now(UTC)
        payload = {
            "sub": str(user.id),
            "iss": settings.JWT_ISSUER,
            "aud": settings.JWT_AUDIENCE,
            "iat": now,
            "exp": now + timedelta(minutes=5),
            "jti": str(uuid4()),
            **claims,
        }
        payload = {name: value for name, value in payload.items() if value is not None}
        return jwt.encode(payload, key or settings.JWT_SECRET_KEY, algorithm=algorithm)

    return _forge_token


@pytest.fixture(scope="session")
def user_id(unit_test_user) -> Any:
    """
    Fixture for the user_id of the unit testing account.
    :return: (UUID) unit test user id
    """
    return unit_test_user.id


@pytest.fixture
async def mock_github(httpserver, mocker, db) -> AsyncGenerator[Callable[..., Any], Any]:
    """
    Fixture returning a function that serves GitHub's endpoints locally, then removes the new user.
    :param httpserver: pytest-httpserver fixture.
    :param mocker: pytest mocker
    :param db: database session fixture.
    :return: (Callable) function taking the user's fields and each endpoint's body and status.
    """
    mocker.patch.object(
        GithubProvider, "TOKEN_URL", httpserver.url_for("/login/oauth/access_token")
    )
    mocker.patch.object(GithubProvider, "USER_URL", httpserver.url_for("/user"))
    mocker.patch.object(GithubProvider, "EMAILS_URL", httpserver.url_for("/user/emails"))

    def _respond(path: str, method: str, body: Any, status: int) -> None:
        handler = httpserver.expect_request(path, method=method)
        if isinstance(body, str):
            handler.respond_with_data(body, status=status)
        else:
            handler.respond_with_json(body, status=status)

    def _mock_github(
        id: int = int(GITHUB_TESTING_ID),
        login: str = GITHUB_TESTING_USER,
        name: str | None = "GitHub User",
        avatar_url: str | None = "https://avatars.example.com/github-user.png",
        emails: Any = PRIMARY_VERIFIED_EMAIL,
        token: Any = None,
        token_status: int = 200,
        user: Any = None,
        user_status: int = 200,
        emails_status: int = 200,
    ):
        token = (
            {"access_token": GITHUB_ACCESS_TOKEN, "token_type": "bearer"}
            if token is None
            else token
        )
        user = (
            {"id": id, "login": login, "name": name, "avatar_url": avatar_url}
            if user is None
            else user
        )
        _respond("/login/oauth/access_token", "POST", token, token_status)
        _respond("/user", "GET", user, user_status)
        _respond("/user/emails", "GET", emails, emails_status)
        return httpserver

    yield _mock_github

    identity = await UserIdentityRepository(db).get_by_provider_user_id(
        IdentityProvider.GITHUB, NEW_GITHUB_ID
    )
    if identity and (created_user := await UserRepository(db).get_by_id(identity.user_id)):
        await UserRepository(db).delete(created_user)


@pytest.fixture
def post_callback(auth_client) -> Callable[..., Any]:
    """
    Fixture returning a function that posts an authorization code to the callback route.
    :param auth_client: a signed out test client
    :return: (Callable) function taking the provider and body fields, where None removes a field.
    """

    def _post_callback(provider: str = "github", **fields) -> Any:
        body = {
            "code": "unit-testing-authorization-code",
            "code_verifier": PKCE_VERIFIER,
            "redirect_uri": GITHUB_REDIRECT_URI,
            **fields,
        }
        body = {name: value for name, value in body.items() if value is not None}
        return auth_client.post(f"{settings.API_V1_STR}/auth/{provider}/callback", json=body)

    return _post_callback


@pytest.fixture
def get_new_user(db) -> Callable[[], Awaitable[User]]:
    """
    Fixture returning a function that gets the user created for the new GitHub id.
    :param db: database session fixture.
    :return: (Callable) async function returning the user linked to the new GitHub id.
    """

    async def _get_new_user() -> User:
        identity = await UserIdentityRepository(db).get_by_provider_user_id(
            IdentityProvider.GITHUB, NEW_GITHUB_ID
        )
        return await UserRepository(db).get_by_id(identity.user_id)

    return _get_new_user


@pytest.fixture
def identity_lookup_misses_once(mocker) -> None:
    """
    Fixture that makes the first identity lookup miss, as when two first logins run at once.
    :param mocker: pytest mocker
    """
    original = UserIdentityRepository.get_by_provider_user_id
    lookups = []

    async def _lookup(self, provider, provider_user_id):
        lookups.append(provider_user_id)
        if len(lookups) == 1:
            return None
        return await original(self, provider, provider_user_id)

    mocker.patch.object(UserIdentityRepository, "get_by_provider_user_id", _lookup)

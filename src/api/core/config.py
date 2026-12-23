"""
Module containing the config / settings for the Farmhand Application.
"""

import json
import os
from datetime import timedelta
from typing import Annotated, ClassVar, Literal

from pydantic import PostgresDsn, ValidationInfo, computed_field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class BaseSettingsConfig(BaseSettings):
    """Shared settings"""

    model_config = SettingsConfigDict(hide_input_in_errors=True)

    PROJECT_NAME: str = "Farmhand"
    VERSION: str = "0.1"
    API_V1_STR: str = "/api/v1"

    MIN_JWT_SECRET_KEY_BYTES: ClassVar[int] = 32

    JWT_ALGORITHM: Literal["HS256"] = "HS256"
    JWT_SECRET_KEY: str
    JWT_ISSUER: str = "farmhand-api"
    JWT_AUDIENCE: str = "farmhand-ui"
    JWT_ACCESS_TOKEN_LIFETIME: timedelta = timedelta(minutes=15)

    REFRESH_TOKEN_LIFETIME: timedelta = timedelta(days=30)
    REFRESH_SESSION_LIFETIME: timedelta = timedelta(days=90)
    REFRESH_TOKEN_GRACE_PERIOD: timedelta = timedelta(seconds=10)

    CORS_ORIGINS: Annotated[list[str], NoDecode] = []
    ALLOWED_REDIRECT_URIS: Annotated[list[str], NoDecode] = []

    DATA_API_URL: str = "http://localhost:8001/api/v1"

    LOG_FORMAT: str = (
        "[%(asctime)s] - [%(levelname)s] - %(filename)s::%(funcName)s::%(lineno)s - %(message)s"
    )

    @field_validator("JWT_SECRET_KEY")
    @classmethod
    def check_jwt_secret_key_length(cls, value: str) -> str:
        """
        Check the JWT secret key is long enough to sign tokens.

        :param value: (str) the configured secret key
        :return: (str) the secret key
        :raises ValueError: if the key is shorter than 32 bytes.
        """
        if len(value.encode("utf-8")) < cls.MIN_JWT_SECRET_KEY_BYTES:
            raise ValueError(
                f"JWT_SECRET_KEY must be at least {cls.MIN_JWT_SECRET_KEY_BYTES} bytes"
            )
        return value

    @field_validator("CORS_ORIGINS", "ALLOWED_REDIRECT_URIS", mode="before")
    @classmethod
    def parse_url_list(cls, value: str | list[str], info: ValidationInfo) -> list[str]:
        """
        Read URLs from a JSON list or comma-separated string.

        :param value: (str | list[str]) the configured URLs
        :param info: (ValidationInfo) the field being validated
        :return: (list[str]) the configured URLs
        :raises ValueError: if a URL contains a wildcard.
        """
        if isinstance(value, str):
            value = (
                json.loads(value)
                if value.strip().startswith("[")
                else [url.strip() for url in value.split(",") if url.strip()]
            )
        if any("*" in url for url in value):
            raise ValueError(f"{info.field_name} must list explicit URLs, not a wildcard")
        return value


class Settings(BaseSettingsConfig):
    """Default settings for the application."""

    model_config = SettingsConfigDict(
        env_file="../.env",
        env_ignore_empty=True,
        extra="ignore",
    )

    POSTGRES_HOST: str
    POSTGRES_PORT: int = 5432
    POSTGRES_USER: str
    POSTGRES_PASSWORD: str
    POSTGRES_DB: str

    SERVICE_USER_USERNAME: str
    SERVICE_USER_EMAIL: str
    SERVICE_USER_PASSWORD: str

    GITHUB_CLIENT_ID: str
    GITHUB_CLIENT_SECRET: str

    DISCORD_CLIENT_ID: str = ""
    DISCORD_CLIENT_SECRET: str = ""

    @computed_field  # type: ignore[prop-decorator]
    @property
    def DATABASE_URL(self) -> PostgresDsn:
        return PostgresDsn.build(
            scheme="postgresql+psycopg",
            username=self.POSTGRES_USER,
            password=self.POSTGRES_PASSWORD,
            host=self.POSTGRES_HOST,
            port=self.POSTGRES_PORT,
            path=self.POSTGRES_DB,
        )


class TestSettings(BaseSettingsConfig):
    """Settings for unit tests"""

    SERVICE_USER_USERNAME: str = "unit-tester"
    SERVICE_USER_EMAIL: str = "unit-test@farmhand.uk"
    SERVICE_USER_PASSWORD: str = "password"

    GITHUB_CLIENT_ID: str = "unit-testing"
    GITHUB_CLIENT_SECRET: str = "unit-testing"

    DISCORD_CLIENT_ID: str = "unit-testing-discord"
    DISCORD_CLIENT_SECRET: str = "unit-testing-discord-secret"

    JWT_SECRET_KEY: str = "unit-testing-secret-key-0123456789abcdef"

    ALLOWED_REDIRECT_URIS: Annotated[list[str], NoDecode] = [
        "https://testserver/auth/callback/github",
        "https://testserver/auth/callback/discord",
    ]

    DATABASE_URL: str = "sqlite+aiosqlite:///./instance/testdb.sqlite"


def get_settings() -> BaseSettingsConfig:
    """
    Function to get the correct configuration based on the
    testing .env variable.
    :return: Setting or TestSettings configuration.
    """
    testing = os.getenv("TESTING", "").lower() == "true"
    return TestSettings() if testing else Settings()


settings = get_settings()

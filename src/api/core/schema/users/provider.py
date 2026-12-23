"""
Python module containing pydantic models for signing in with an identity provider.
"""

from pydantic import BaseModel, ConfigDict, Field, field_validator

MAX_TEXT_LENGTH = 255
MAX_URL_LENGTH = 2048


class ProviderCallbackRequest(BaseModel):
    """
    Request model for exchanging an authorization code from the provider's callback page.
    """

    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1, max_length=2048)
    code_verifier: str = Field(min_length=43, max_length=128, pattern=r"^[A-Za-z0-9._~-]+$")
    redirect_uri: str = Field(min_length=1, max_length=2048)


class ProviderProfile(BaseModel):
    """
    Profile of a user at an identity provider, in the same shape for every provider.
    """

    model_config = ConfigDict(hide_input_in_errors=True)

    provider_user_id: str = Field(min_length=1, max_length=MAX_TEXT_LENGTH)
    username: str = Field(min_length=1, max_length=MAX_TEXT_LENGTH)
    name: str = Field(min_length=1)
    email: str | None = None
    avatar_url: str | None = None

    @field_validator("name", mode="after")
    @classmethod
    def truncate_name_to_fit_the_column(cls, value: str) -> str:
        """
        Cut a name longer than the column, rather than refuse the login.

        :param value: (str) the display name
        :return: (str) the name, at most 255 characters.
        """
        return value[:MAX_TEXT_LENGTH]

    @field_validator("email", mode="after")
    @classmethod
    def drop_email_too_long_to_store(cls, value: str | None) -> str | None:
        """
        Drop an email longer than the column, as it is optional.

        :param value: (str | None) the verified email
        :return: (str | None) the email, or None if it is too long.
        """
        return value if value is not None and len(value) <= MAX_TEXT_LENGTH else None

    @field_validator("avatar_url", mode="after")
    @classmethod
    def drop_avatar_that_is_not_https(cls, value: str | None) -> str | None:
        """
        Drop an avatar URL that isn't a short https URL, as the UI renders it as an image.

        :param value: (str | None) the avatar URL
        :return: (str | None) the URL, or None if it can't be used.
        """
        if value is not None and value.startswith("https://") and len(value) <= MAX_URL_LENGTH:
            return value
        return None

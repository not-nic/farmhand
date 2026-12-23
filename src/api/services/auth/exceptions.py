"""
Exceptions raised by the auth service.
"""


class InvalidCredentialsError(Exception):
    """
    Raised when a password login fails, or a provider refuses the authorization code.
    """


class InvalidRedirectUriError(Exception):
    """
    Raised when a redirect URI isn't allowed for the provider it was sent for.
    """


class InactiveUserError(Exception):
    """
    Raised when a user who signed in with an identity provider is not active.
    """


class InvalidRefreshTokenError(Exception):
    """
    Raised when a refresh token is unknown, expired, revoked, reused or its user is inactive.
    """

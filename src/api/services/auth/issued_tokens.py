"""
The tokens issued for a login session.
"""

from dataclasses import dataclass
from datetime import datetime


@dataclass
class IssuedTokens:
    """
    The tokens for a started or refreshed session.
    """

    access_token: str
    expires_in: int
    refresh_token: str
    refresh_expires_at: datetime

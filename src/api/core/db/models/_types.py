"""
Python module containing custom SQLAlchemy column types.
"""

from datetime import UTC, datetime

from sqlalchemy import DateTime
from sqlalchemy.engine import Dialect
from sqlalchemy.types import TypeDecorator


class UTCDateTime(TypeDecorator):
    """
    A timezone aware datetime stored as UTC, and returned as UTC even from SQLite.
    """

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        """
        Convert a datetime to UTC before storing it.

        :param value: (datetime | None) timezone aware datetime to store
        :param dialect: (Dialect) the database dialect
        :return: (datetime | None) the datetime in UTC.
        :raises ValueError: if the datetime has no timezone.
        """
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("UTCDateTime requires a timezone aware datetime")
        return value.astimezone(UTC)

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        """
        Mark a stored datetime as UTC when the database returns it without a timezone.

        :param value: (datetime | None) datetime read from the database
        :param dialect: (Dialect) the database dialect
        :return: (datetime | None) the timezone aware datetime in UTC.
        """
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)

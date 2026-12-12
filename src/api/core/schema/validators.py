"""
Module for Farmhand Data validators to be used alongside the pydantic models.
"""

import calendar


class Validators:
    """
    Farmhand Data validators to be used alongside the pydantic models.
    """

    MONTHS = tuple(calendar.month_name[1:])

    @staticmethod
    def validate_month_names(value: list[str]) -> list[str]:
        """
        Validate every entry is a recognised English month name.
        :param value: The list of month names.
        :return: The validated list.
        :raises: ValueError if an entry isn't a valid month.
        """
        for month in value:
            if month not in Validators.MONTHS:
                raise ValueError(f"Invalid month: '{month}'.")

        return value

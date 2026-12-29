"""
Python module containing base game fertiliser usage and cost calculations.
"""

from src.api.constants import FertilizerTypes
from src.api.services.calculations.game_values import (
    FERTILIZER_PRICE_PER_LITER,
    FERTILIZER_RATE_PER_SECOND,
)

WORKING_SPEED_KMH = 24
IMPLEMENT_WIDTH_M = 36


def calculate_working_time(field_size_ha: float) -> float:
    """
    Calculate the time taken to spread a field at the base game working speed and implement width.

    :param field_size_ha: (float) the size of the field, in hectares.
    :return: (float) the time taken to work the field, in seconds.
    """
    speed_meters_per_s = (WORKING_SPEED_KMH * 1000) / 3600
    return (field_size_ha * 10_000) / (IMPLEMENT_WIDTH_M * speed_meters_per_s)


def calculate_fertilizer_usage(field_size_ha: float) -> float:
    """
    Calculate the base game solid fertiliser usage in litres.

    :param field_size_ha: (float) the size of the field, in hectares.
    :return: (float) the fertiliser usage in litres.
    """
    rate_per_second = FERTILIZER_RATE_PER_SECOND[FertilizerTypes.SOLID]
    return (rate_per_second * calculate_working_time(field_size_ha)) * 1000


def calculate_fertilizer_cost(usage: float) -> float:
    """
    Calculate the cost of base game solid fertiliser.

    :param usage: (float) the fertiliser usage in litres.
    :return: (float) the cost of the fertiliser.
    """
    return usage * FERTILIZER_PRICE_PER_LITER[FertilizerTypes.SOLID]

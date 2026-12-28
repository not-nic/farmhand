"""
Python module containing unit tests for the base game fertilizer calculations.
"""

import pytest

from src.api.services.calculations.fertilizer import (
    calculate_fertilizer_cost,
    calculate_fertilizer_usage,
)


class TestFertilizer:
    def test_calculate_fertilizer_usage_doubles_with_the_field_size(self):
        """
        Test that the fertilizer usage doubles when the field size doubles.
        """
        usage = calculate_fertilizer_usage(10.0)

        assert calculate_fertilizer_usage(20.0) == pytest.approx(usage * 2)

    def test_calculate_fertilizer_cost_uses_the_solid_fertilizer_price(self):
        """
        Test that the fertilizer cost is the usage times the solid fertilizer price per litre.
        """
        assert calculate_fertilizer_cost(100.0) == pytest.approx(192.0)

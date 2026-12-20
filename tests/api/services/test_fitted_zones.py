"""
Fitted Soil Zones Unit Tests.
"""

import pytest
from shapely.geometry import Polygon

from src.api.services.geometry_service import fitted_zones

FIELD = [[0, 0], [20, 0], [20, 20], [0, 20]]


class TestFittedZones:
    def test_zones_spilling_past_the_field_are_clipped_to_it(self):
        """
        Test that a zone reaching past the field outline is cut back to the field.
        """
        zones = fitted_zones({"loam": [[[-5, -5], [25, -5], [25, 25], [-5, 25]]]}, [FIELD])

        assert Polygon(zones["loam"][0]).bounds == pytest.approx((0, 0, 20, 20))

    def test_gaps_between_soils_and_the_field_edge_are_filled(self):
        """
        Test that the uncovered strip at the field edge and the hairline gap between two soils are filled.
        """
        loam = [[0, 0], [10, 0], [10, 20], [0, 20]]
        silty_clay = [[10.5, 0], [15, 0], [15, 20], [10.5, 20]]

        zones = fitted_zones({"loam": [loam], "silty_clay": [silty_clay]}, [FIELD])

        covered = sum(Polygon(ring).area for rings in zones.values() for ring in rings)
        assert covered >= 400

    def test_an_uncovered_edge_is_filled_from_the_nearest_soil(self):
        """
        Test that a strip the traced zones don't reach goes to the soil next to it, not the field's main soil.
        """
        loam = [[0, 0], [10, 0], [10, 20], [0, 20]]
        silty_clay = [[10, 0], [15, 0], [15, 20], [10, 20]]

        zones = fitted_zones({"loam": [loam], "silty_clay": [silty_clay]}, [FIELD])

        assert Polygon(zones["silty_clay"][0]).bounds[2] == pytest.approx(20)

    def test_no_valid_field_gives_none(self):
        """
        Test that zones can't be fitted to a field with no valid outline.
        """
        assert fitted_zones({"loam": [FIELD]}, [[[0, 0], [1, 1]]]) is None

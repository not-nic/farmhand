"""
Python module containing unit tests for the soil composition of a farmland.
"""

import pytest

from src.api.constants import SoilTypes
from src.api.core.db.models import Farmland
from src.api.core.repositories import FarmlandRepository
from src.api.core.schema.precision_farming.precision_farming import Range, SoilTypeValues


@pytest.mark.usefixtures("db", "unit_test_user")
class TestSoilComposition:
    async def test_types_ignores_an_unrecognised_soil_type(
        self, db, precision_farming_farmland
    ) -> None:
        """
        Test that the soil composition leaves out a soil type key that isn't a known soil.

        :param db: (Session) database session fixture
        :param precision_farming_farmland: (Farmland) a 15 ha, fully sandy loam farmland
        """
        farmland = await FarmlandRepository(db).update(
            precision_farming_farmland, soil_types={"loam": 60.0, "not-a-soil": 40.0}
        )

        assert farmland.soil_composition.types == [SoilTypes.LOAM]

    def test_total_uses_each_soils_hectares(self, precision_farming_farmland, wheat) -> None:
        """
        Test the total across a farmland's soil types.

        :param precision_farming_farmland: (Farmland) a 15 ha, fully sandy loam farmland
        :param wheat: (Crop) Wheat, with nitrogen targets per soil type
        """
        soil = precision_farming_farmland.soil_composition

        assert (
            soil.total(SoilTypeValues(**wheat.nitrogen_targets))
            == 15.0 * wheat.nitrogen_targets["sandy_loam"]
        )

    def test_min_max_excludes_minor_soils(self, mixed_soil_farmland, wheat) -> None:
        """
        Test that the range leaves out a minor soil type.

        :param mixed_soil_farmland: (Farmland) a farmland with a minor soil type
        :param wheat: (Crop) Wheat, with nitrogen targets per soil type
        """
        soil = mixed_soil_farmland.soil_composition

        assert soil.min_max(SoilTypeValues(**wheat.nitrogen_targets)) == Range(
            min=wheat.nitrogen_targets["loamy_sand"], max=wheat.nitrogen_targets["loam"]
        )

    def test_average_weights_each_soil_by_its_percentage(self, mixed_soil_farmland) -> None:
        """
        Test that the average is weighted by each soil's percentage.

        :param mixed_soil_farmland: (Farmland) a farmland that is 60% loamy sand, 38% loam and 2% sandy loam
        """
        soil = mixed_soil_farmland.soil_composition
        values = SoilTypeValues(loamy_sand=10.0, loam=20.0)

        assert soil.average(values) == pytest.approx((60 * 10.0 + 38 * 20.0) / 98)

    def test_main_is_the_soil_covering_the_most(self, mixed_soil_farmland) -> None:
        """
        Test that the main soil type is the one with the highest percentage.

        :param mixed_soil_farmland: (Farmland) a farmland that is 60% loamy sand, 38% loam and 2% sandy loam
        """
        assert mixed_soil_farmland.soil_composition.main == SoilTypes.LOAMY_SAND

    @pytest.mark.parametrize("farmland_index, expected", [(0, False), (1, True), (2, True)])
    def test_is_heavy_when_loam_and_silty_clay_cover_half(
        self, precision_farming_farmlands, farmland_index, expected
    ) -> None:
        """
        Test that a farmland is heavy when loam and silty clay cover at least half of it.

        :param precision_farming_farmlands: (list[Farmland]) sandy loam, loam and silty clay farmlands
        :param farmland_index: (int) the farmland to check
        :param expected: (bool) whether the farmland is heavy
        """
        farmland = precision_farming_farmlands[farmland_index]

        assert farmland.soil_composition.is_heavy is expected

    @pytest.mark.parametrize("soil_types", [{}, None])
    async def test_no_soil_data_has_no_soil_types(
        self, db, precision_farming_farmland, soil_types
    ) -> None:
        """
        Test that an empty or missing soil type distribution has no soil types or main soil.

        :param db: (Session) database session fixture
        :param precision_farming_farmland: (Farmland) a 15 ha, fully sandy loam farmland
        :param soil_types: (dict | None) the soil type distribution to set
        """
        farmland: Farmland = await FarmlandRepository(db).update(
            precision_farming_farmland, soil_types=soil_types
        )

        assert (farmland.soil_composition.types, farmland.soil_composition.main) == ([], None)

"""
Unit Tests for the Seasons Planning API Routes.
"""

import datetime
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from fastapi import status

from src.api.constants import CropOrigin, SeasonStatus
from src.api.core.repositories import (
    CropRepository,
    FarmlandRepository,
    SeasonFarmlandRepository,
    SeasonRepository,
)
from src.config import settings


@pytest.mark.usefixtures("client", "session")
class TestPlanningRoutes:
    @staticmethod
    def plan_url(farm_id: UUID, number: int, suffix: str = "") -> str:
        """planning url util method"""
        return f"{settings.API_V1_STR}/farms/{farm_id}/seasons/{number}/plan{suffix}"

    @staticmethod
    def farmland_plan_url(
        farm_id: UUID, number: int, farmland_number: int, suffix: str = ""
    ) -> str:
        """farmland planning url util method"""
        return (
            f"{settings.API_V1_STR}/farms/{farm_id}/seasons/{number}"
            f"/farmlands/{farmland_number}/plan{suffix}"
        )

    @staticmethod
    def events_url(farm_id: UUID, number: int, farmland_number: int, suffix: str = "") -> str:
        """events url util method"""
        return (
            f"{settings.API_V1_STR}/farms/{farm_id}/seasons/{number}"
            f"/farmlands/{farmland_number}/events{suffix}"
        )

    @staticmethod
    def nitrogen_url(farm_id: UUID, number: int, farmland_number: int) -> str:
        """nitrogen url util method"""
        return (
            f"{settings.API_V1_STR}/farms/{farm_id}/seasons/{number}"
            f"/farmlands/{farmland_number}/nitrogen"
        )

    @pytest.fixture
    def season_farmland_repository(self, db):
        """SeasonFarmland Repository Instance fixture."""
        return SeasonFarmlandRepository(db)

    @pytest.fixture
    def season_repository(self, db):
        """Season Repository Instance fixture."""
        return SeasonRepository(db)

    @pytest.fixture
    def crop_repository(self, db):
        """Crop Repository Instance fixture."""
        return CropRepository(db)

    @pytest.fixture
    def farmland_repository(self, db):
        """Farmland Repository Instance fixture."""
        return FarmlandRepository(db)

    @pytest.fixture
    def pf_farm(self, farms):
        """The Precision Farming farm fixture."""
        return farms[1]

    @pytest.fixture
    def pf_wheat(self, pf_farm, crop_repository):
        """A Precision Farming wheat crop (root crop) with nitrogen targets."""
        return crop_repository.create(
            farm_id=pf_farm.id,
            fruit_type="WHEAT",
            name="Wheat",
            origin=CropOrigin.MAP,
            yield_per_ha=8900.0,
            seed_liters_per_ha=500.0,
            price_per_liter=0.377,
            root_crop=True,
            needs_rolling=False,
            planted_in=["September"],
            harvested_in=["July"],
            nitrogen_targets={"sandy_loam": 180, "loam": 200},
        )

    @pytest.fixture
    def spelt(self, pf_farm, crop_repository):
        """
        The Calculations.md worked example's Spelt crop: nitrogen targets of
        80/100/140 kg/ha for loamy sand/sandy loam/loam.
        """
        return crop_repository.create(
            farm_id=pf_farm.id,
            fruit_type="SPELT",
            name="Spelt",
            origin=CropOrigin.MAP,
            yield_per_ha=5000.0,
            seed_liters_per_ha=150.0,
            price_per_liter=0.3,
            root_crop=False,
            needs_rolling=False,
            planted_in=["September"],
            harvested_in=["August"],
            nitrogen_targets={"loamy_sand": 80, "sandy_loam": 100, "loam": 140},
        )

    @pytest.fixture
    def spelt_53(self, pf_farm, farmland_repository):
        """
        The Calculations.md worked example's farmland #53: 4.44 ha, 62%
        loamy sand, 1% sandy loam, 37% loam.
        """
        farmland = farmland_repository.create(
            farm_id=pf_farm.id,
            number=53,
            size_ha=Decimal("4.44"),
            price_per_ha=Decimal("1000.00"),
            price_scale=Decimal("1.0"),
            starting=False,
            owned=True,
            soil_types={"loamy_sand": 62.0, "sandy_loam": 1.0, "loam": 37.0},
            coordinates=[[0, 0], [1, 0], [1, 1], [0, 1]],
        )
        return farmland_repository.get_by_id(farmland.id)

    @pytest.fixture
    def pf_active_season(
        self, farms, precision_farming_farmlands, season_repository, season_farmland_repository
    ):
        """An active season (number 1) on the Precision Farming farm, with a season farmland for each owned farmland."""
        season = season_repository.create(
            farm_id=farms[1].id,
            number=1,
            status=SeasonStatus.ACTIVE,
            started_at=datetime.datetime.now(),
        )
        owned_ids = [farmland.id for farmland in precision_farming_farmlands if farmland.owned]
        season_farmland_repository.create_season_cards(season.id, owned_ids)
        season_farmland_repository.save()
        return season

    # --- Plow flag ---------------------------------------------------

    def test_plow_flag_required_after_a_root_crop_then_done_then_required_again(
        self, client, session, farms, active_season, base_game_farmlands, farm_crops
    ):
        """
        Test that the plow flag is required on the next season after a root
        crop (Wheat), done once a plowed event is recorded, and required
        again once that event is deleted.
        """
        season_farmland_url = (
            f"{settings.API_V1_STR}/farms/{farms[0].id}/seasons/{active_season.number}/farmlands/1"
        )
        client.put(season_farmland_url, json={"crop": "WHEAT"})

        created = client.post(f"{settings.API_V1_STR}/farms/{farms[0].id}/seasons")
        next_number = created.json()["number"]
        client.put(
            season_farmland_url.replace(
                f"/seasons/{active_season.number}/", f"/seasons/{next_number}/"
            ),
            json={"crop": "WHEAT"},
        )

        plan = client.get(self.plan_url(farms[0].id, next_number))
        row = next(row for row in plan.json()["rows"] if row["farmland_number"] == 1)
        plow_flag = next(flag for flag in row["flags"] if flag["kind"] == "plow")
        assert plow_flag["state"] == "required"

        create_result = client.post(
            self.events_url(farms[0].id, next_number, 1), json={"kind": "plowed"}
        )
        assert create_result.status_code == status.HTTP_201_CREATED
        drawer = create_result.json()
        plow_flag = next(flag for flag in drawer["flags"] if flag["kind"] == "plow")
        assert plow_flag["state"] == "done"
        event_id = plow_flag["event_id"]
        assert event_id is not None

        delete_result = client.delete(self.events_url(farms[0].id, next_number, 1, f"/{event_id}"))
        assert delete_result.status_code == status.HTTP_200_OK
        plow_flag = next(flag for flag in delete_result.json()["flags"] if flag["kind"] == "plow")
        assert plow_flag["state"] == "required"

    # --- No crop -----------------------------------------------------

    def test_no_flags_with_no_crop(
        self, client, session, farms, active_season, base_game_farmlands
    ):
        """
        Test that a farmland's season with no crop assigned has no flags.
        """
        plan = client.get(self.plan_url(farms[0].id, active_season.number))
        row = next(row for row in plan.json()["rows"] if row["farmland_number"] == 1)
        assert row["flags"] == []

    # --- Sow flag ----------------------------------------------------

    def test_sow_flag_required_then_done_once_sown(
        self, client, session, farms, active_season, base_game_farmlands, farm_crops
    ):
        """
        Test that the sow flag is required once a crop is assigned, and
        reports done once a sown event is recorded. The row also carries
        the season farmland's crop status.
        """
        client.put(
            self.season_farmland_url(farms[0].id, active_season.number, 1), json={"crop": "CANOLA"}
        )

        plan = client.get(self.plan_url(farms[0].id, active_season.number))
        row = next(row for row in plan.json()["rows"] if row["farmland_number"] == 1)
        assert row["crop_status"] == "growing"
        sow_flag = next(flag for flag in row["flags"] if flag["kind"] == "sow")
        assert sow_flag["state"] == "required"

        create_result = client.post(
            self.events_url(farms[0].id, active_season.number, 1), json={"kind": "sown"}
        )
        assert create_result.status_code == status.HTTP_201_CREATED
        sow_flag = next(flag for flag in create_result.json()["flags"] if flag["kind"] == "sow")
        assert sow_flag["state"] == "done"
        assert sow_flag["event_id"] is not None

    # --- Roll flag ---------------------------------------------------

    def test_roll_flag_required_then_done_once_rolled(
        self, client, session, farms, active_season, base_game_farmlands, farm_crops
    ):
        """
        Test that the roll flag is required once a crop needing rolling
        (Canola) is assigned, and reports done once a rolled event is
        recorded.
        """
        client.put(
            self.season_farmland_url(farms[0].id, active_season.number, 1), json={"crop": "CANOLA"}
        )

        plan = client.get(self.plan_url(farms[0].id, active_season.number))
        row = next(row for row in plan.json()["rows"] if row["farmland_number"] == 1)
        roll_flag = next(flag for flag in row["flags"] if flag["kind"] == "roll")
        assert roll_flag["state"] == "required"
        assert roll_flag["reason"] == "Canola needs rolling after sowing"

        create_result = client.post(
            self.events_url(farms[0].id, active_season.number, 1), json={"kind": "rolled"}
        )
        assert create_result.status_code == status.HTTP_201_CREATED
        roll_flag = next(flag for flag in create_result.json()["flags"] if flag["kind"] == "roll")
        assert roll_flag["state"] == "done"
        assert roll_flag["event_id"] is not None

    # --- Spray flag ----------------------------------------------------

    def test_spray_flag_required_once_a_crop_is_assigned(
        self,
        client,
        session,
        farms,
        active_season,
        base_game_farmlands,
        farm_crops,
        farmland_repository,
    ):
        """
        Test that the spray flag is required once a crop is assigned to
        the farmland's season, with no plowed event recorded. An organic farmland
        shows the same requirement as a weed flag instead, done once a
        weeded event is recorded.
        """
        client.put(
            self.season_farmland_url(farms[0].id, active_season.number, 2), json={"crop": "WHEAT"}
        )

        plan = client.get(self.plan_url(farms[0].id, active_season.number))
        row = next(row for row in plan.json()["rows"] if row["farmland_number"] == 2)
        spray_flag = next(flag for flag in row["flags"] if flag["kind"] == "spray")
        assert spray_flag["state"] == "required"

        organic_farmland = next(farmland for farmland in base_game_farmlands if farmland.number == 1)
        farmland_repository.update(organic_farmland, organic=True)
        client.put(
            self.season_farmland_url(farms[0].id, active_season.number, 1), json={"crop": "WHEAT"}
        )

        plan = client.get(self.plan_url(farms[0].id, active_season.number))
        row = next(row for row in plan.json()["rows"] if row["farmland_number"] == 1)
        weed_flag = next(flag for flag in row["flags"] if flag["kind"] == "weed")
        assert weed_flag["state"] == "required"
        assert all(flag["kind"] != "spray" for flag in row["flags"])

        create_result = client.post(
            self.events_url(farms[0].id, active_season.number, 1), json={"kind": "weeded"}
        )
        assert create_result.status_code == status.HTTP_201_CREATED
        weed_flag = next(flag for flag in create_result.json()["flags"] if flag["kind"] == "weed")
        assert weed_flag["state"] == "done"
        assert weed_flag["event_id"] is not None

    def test_spray_flag_not_required_after_plowing(
        self, client, session, farms, active_season, base_game_farmlands, farm_crops
    ):
        """
        Test that the spray flag isn't required once a plowed event is
        recorded this season, even with a crop assigned.
        """
        client.put(
            self.season_farmland_url(farms[0].id, active_season.number, 2), json={"crop": "WHEAT"}
        )
        create_result = client.post(
            self.events_url(farms[0].id, active_season.number, 2), json={"kind": "plowed"}
        )
        assert create_result.status_code == status.HTTP_201_CREATED

        spray_flag = next(flag for flag in create_result.json()["flags"] if flag["kind"] == "spray")
        assert spray_flag["state"] == "not_required"
        assert spray_flag["reason"] == "Plowed this season, so no weeds"

    # --- Lime ------------------------------------------------------------

    def test_rotation_labels_each_season_by_its_number(
        self,
        client,
        session,
        farms,
        precision_farming_farmlands,
        season_repository,
        season_farmland_repository,
        pf_active_season,
        pf_wheat,
    ):
        """
        Test that the rotation strip labels earlier seasons with their
        season number and the current one as "This season".
        """
        owned_ids = [farmland.id for farmland in precision_farming_farmlands if farmland.owned]
        for number in (2, 3):
            season = season_repository.create(
                farm_id=farms[1].id, number=number, status=SeasonStatus.PLANNED
            )
            season_farmland_repository.create_season_cards(season.id, owned_ids)
        season_farmland_repository.save()

        drawer = client.get(self.farmland_plan_url(farms[1].id, 3, 1)).json()

        assert [(entry["season_number"], entry["label"]) for entry in drawer["rotation"]] == [
            (1, "Season 1"),
            (2, "Season 2"),
            (3, "This season"),
        ]

    def test_lime_due_with_no_record(self, client, session, farms, pf_active_season, pf_wheat):
        """
        Test that lime is due, with no due season shown, when a Precision
        Farming farmland has never been limed.
        """
        client.put(
            self.season_farmland_url(farms[1].id, pf_active_season.number, 1),
            json={"crop": "WHEAT"},
        )

        drawer = client.get(self.farmland_plan_url(farms[1].id, pf_active_season.number, 1)).json()

        assert drawer["lime"]["status"] == "due"
        assert drawer["lime"]["harvests_since_limed"] is None
        assert drawer["lime"]["next_due_season"] is None
        assert drawer["lime"]["last_limed_season"] is None

        lime_flag = next(flag for flag in drawer["flags"] if flag["kind"] == "lime")
        assert lime_flag["state"] == "required"
        assert lime_flag["reason"] == "No lime record"

    def test_lime_due_on_a_planned_season_three_harvests_after_liming(
        self,
        client,
        session,
        farms,
        precision_farming_farmlands,
        season_repository,
        season_farmland_repository,
        pf_active_season,
        pf_wheat,
    ):
        """
        Test that lime is required on the planned season three harvests
        after liming, counting planned seasons' crops, and not required on
        the planned seasons before it.
        """
        owned_ids = [farmland.id for farmland in precision_farming_farmlands if farmland.owned]
        for number in (2, 3, 4):
            season = season_repository.create(
                farm_id=farms[1].id, number=number, status=SeasonStatus.PLANNED
            )
            season_farmland_repository.create_season_cards(season.id, owned_ids)
        season_farmland_repository.save()

        for number in (1, 2, 3, 4):
            client.put(
                self.season_farmland_url(farms[1].id, number, 1),
                json={"crop": "WHEAT"},
            )
        client.post(self.events_url(farms[1].id, 1, 1), json={"kind": "limed"})

        def lime_flag(number: int) -> dict:
            plan = client.get(self.farmland_plan_url(farms[1].id, number, 1)).json()
            return next(flag for flag in plan["flags"] if flag["kind"] == "lime")

        assert lime_flag(1)["state"] == "done"
        season_3_lime = client.get(self.farmland_plan_url(farms[1].id, 3, 1)).json()["lime"]
        assert season_3_lime["status"] == "not_due"
        assert season_3_lime["last_limed_season"] == 1
        assert season_3_lime["next_due_season"] == 4
        assert lime_flag(2)["state"] == "not_required"
        assert lime_flag(3)["state"] == "not_required"
        assert lime_flag(4) == {
            "kind": "lime",
            "state": "required",
            "reason": "3 harvests since last limed",
            "event_id": None,
        }

    # --- Nitrogen plan (Calculations.md #53 worked example) ---------

    def test_nitrogen_plan_matches_the_spelt_53_worked_example(
        self, client, session, farms, pf_active_season, spelt, spelt_53
    ):
        """
        Test that farmland #53's nitrogen plan, once set to manure (organic)
        plus liquid fertiliser (top-up), matches the Calculations.md and
        Seasons Planning Table Update worked example: target 456 kg (80-140
        kg/ha), manure 245 kg / 35,019 L (40-80 kg/ha), top-up 211 kg / 601 L
        (40-60 kg/ha).
        """
        client.put(
            self.season_farmland_url(farms[1].id, pf_active_season.number, 53),
            json={"crop": "SPELT"},
        )

        put_result = client.put(
            self.nitrogen_url(farms[1].id, pf_active_season.number, 53),
            json={
                "layers": [
                    {"role": "organic", "source": "manure"},
                    {"role": "top_up", "source": "liquid_fertilizer"},
                ]
            },
        )
        assert put_result.status_code == status.HTTP_200_OK
        nitrogen = put_result.json()

        assert nitrogen["target_kg"] == pytest.approx(456, rel=0.01)
        assert nitrogen["target_range"] == {"min": 80, "max": 140}

        organic, top_up = nitrogen["layers"]
        assert organic["total_kg"] == pytest.approx(245, rel=0.01)
        assert organic["liters"] == pytest.approx(35019, rel=0.01)
        assert organic["kg_per_ha_range"] == {"min": 40, "max": 80}

        assert top_up["total_kg"] == pytest.approx(211, rel=0.01)
        assert top_up["liters"] == pytest.approx(601, rel=0.01)
        assert top_up["kg_per_ha_range"] == {"min": 40, "max": 60}
        assert top_up["cost"] == pytest.approx(top_up["liters"] * 1.60, rel=0.001)

        # the drawer shows the same stored plan.
        drawer = client.get(self.farmland_plan_url(farms[1].id, pf_active_season.number, 53)).json()
        assert drawer["nitrogen"]["target_kg"] == pytest.approx(456, rel=0.01)

    def test_adding_a_cover_crop_adds_its_soil_credit(
        self, client, session, farms, pf_active_season, spelt, spelt_53, crop_repository
    ):
        """
        Test that the drawer's soil credits gain the 25 kg/ha cover crop credit
        when a cover crop is set on the farmland's season.

        :param client: (TestClient) the API test client
        :param session: (Session) the test database session
        :param farms: (list[Farm]) the test farms
        :param pf_active_season: (Season) the active Precision Farming season
        :param spelt: (Crop) the worked example's Spelt crop
        :param spelt_53: (Farmland) the worked example's farmland #53
        :param crop_repository: (CropRepository) repository to add the cover crop
        """
        crop_repository.create(
            farm_id=farms[1].id,
            fruit_type="FLOWERING_CATCH_CROP",
            name="Flowering Catch Crop",
            origin=CropOrigin.MAP,
            yield_per_ha=0.0,
            seed_liters_per_ha=100.0,
            root_crop=False,
            needs_rolling=False,
            cover_crop=True,
            planted_in=["August"],
            harvested_in=[],
        )
        season_farmland_url = self.season_farmland_url(farms[1].id, pf_active_season.number, 53)
        drawer_url = self.farmland_plan_url(farms[1].id, pf_active_season.number, 53)
        client.put(season_farmland_url, json={"crop": "SPELT"})

        before = client.get(drawer_url).json()["nitrogen"]["credits"]
        assert before["kg_per_ha"] == 0

        updated = client.put(season_farmland_url, json={"cover_crop": "FLOWERING_CATCH_CROP"})
        assert updated.status_code == status.HTTP_200_OK

        after = client.get(drawer_url).json()["nitrogen"]["credits"]
        assert after["cover_crop"] == "FLOWERING_CATCH_CROP"
        assert after["kg_per_ha"] == 25
        assert after["total_kg"] == pytest.approx(4.44 * 25, rel=0.001)

    def test_nitrogen_top_up_edit_rebalances_the_organic_layer(
        self, client, session, farms, pf_active_season, spelt, spelt_53
    ):
        """
        Test that editing the top-up average moves the organic layer's
        average inversely: a 0 kg/ha top-up pushes the organic layer's
        average up (to the most it can take, per zone caps), and a top-up
        at the full target average clamps the organic layer to 0.
        """
        client.put(
            self.season_farmland_url(farms[1].id, pf_active_season.number, 53),
            json={"crop": "SPELT"},
        )

        full_top_up_result = client.put(
            self.nitrogen_url(farms[1].id, pf_active_season.number, 53),
            json={
                "layers": [
                    {"role": "organic", "source": "manure"},
                    {"role": "top_up", "source": "liquid_fertilizer", "kg_per_ha": 0},
                ]
            },
        ).json()
        organic_full = full_top_up_result["layers"][0]
        target_average = full_top_up_result["target_kg"] / 4.44

        no_organic_result = client.put(
            self.nitrogen_url(farms[1].id, pf_active_season.number, 53),
            json={
                "layers": [
                    {"role": "organic", "source": "manure"},
                    {"role": "top_up", "source": "liquid_fertilizer", "kg_per_ha": target_average},
                ]
            },
        ).json()
        organic_zero = no_organic_result["layers"][0]

        assert organic_zero["kg_per_ha"] == pytest.approx(0, abs=0.01)
        assert organic_full["kg_per_ha"] > organic_zero["kg_per_ha"]

    def test_applying_a_default_layer_by_pass_number_with_no_stored_layers(
        self, client, session, farms, pf_active_season, spelt, spelt_53
    ):
        """
        Test that a season farmland with no stored nitrogen layers can still have its
        default organic layer marked applied, by 'pass_number': the
        default layers are saved first, then the matching one is applied.
        """
        client.put(
            self.season_farmland_url(farms[1].id, pf_active_season.number, 53),
            json={"crop": "SPELT"},
        )

        applied_result = client.post(
            self.events_url(farms[1].id, pf_active_season.number, 53),
            json={"kind": "nitrogen_applied", "pass_number": 1},
        )
        assert applied_result.status_code == status.HTTP_201_CREATED

        organic = applied_result.json()["nitrogen"]["layers"][0]
        assert organic["id"] is not None
        assert organic["applied"] is True
        assert organic["event_id"] is not None

    def test_nitrogen_update_allows_changing_the_top_up_source_after_organic_applied(
        self, client, session, farms, pf_active_season, spelt, spelt_53
    ):
        """
        Test that the top-up layer's source can still be changed after the
        organic layer has been applied.
        """
        layer_id = self._apply_organic_layer(client, farms[1].id, pf_active_season.number, 53)

        result = client.put(
            self.nitrogen_url(farms[1].id, pf_active_season.number, 53),
            json={
                "layers": [
                    {"id": layer_id, "role": "organic", "source": "manure"},
                    {"role": "top_up", "source": "solid_fertilizer"},
                ]
            },
        )
        assert result.status_code == status.HTTP_200_OK
        assert result.json()["layers"][1]["source"] == "solid_fertilizer"

    def test_nitrogen_update_returns_409_when_editing_top_up_amount_while_organic_applied(
        self, client, session, farms, pf_active_season, spelt, spelt_53
    ):
        """
        Test that editing the top-up layer's kg/ha returns a 409 while the
        organic layer is applied, since the top-up is then purely the
        remainder of the applied amount.
        """
        layer_id = self._apply_organic_layer(client, farms[1].id, pf_active_season.number, 53)

        result = client.put(
            self.nitrogen_url(farms[1].id, pf_active_season.number, 53),
            json={
                "layers": [
                    {"id": layer_id, "role": "organic", "source": "manure"},
                    {"role": "top_up", "source": "liquid_fertilizer", "kg_per_ha": 10},
                ]
            },
        )
        assert result.status_code == status.HTTP_409_CONFLICT

    def test_nitrogen_update_returns_409_when_changing_the_applied_layer(
        self, client, session, farms, pf_active_season, spelt, spelt_53
    ):
        """
        Test that changing the applied layer's source, or leaving it out,
        both return a 409.
        """
        layer_id = self._apply_organic_layer(client, farms[1].id, pf_active_season.number, 53)

        changed_source = client.put(
            self.nitrogen_url(farms[1].id, pf_active_season.number, 53),
            json={
                "layers": [
                    {"id": layer_id, "role": "organic", "source": "slurry"},
                    {"role": "top_up", "source": "liquid_fertilizer"},
                ]
            },
        )
        assert changed_source.status_code == status.HTTP_409_CONFLICT

        left_out = client.put(
            self.nitrogen_url(farms[1].id, pf_active_season.number, 53),
            json={"layers": [{"role": "top_up", "source": "liquid_fertilizer"}]},
        )
        assert left_out.status_code == status.HTTP_409_CONFLICT

    def test_chopped_straw_still_toggles_after_applying_and_applied_total_is_unchanged(
        self, client, session, farms, pf_active_season, spelt, spelt_53
    ):
        """
        Test that chopped straw can still be toggled after the organic
        layer has been applied, and that the applied layer's total_kg
        stays the same while the top-up absorbs the credit.
        """
        layer_id = self._apply_organic_layer(client, farms[1].id, pf_active_season.number, 53)
        before = client.get(
            self.farmland_plan_url(farms[1].id, pf_active_season.number, 53)
        ).json()["nitrogen"]
        applied_total_before = before["layers"][0]["total_kg"]
        top_up_total_before = before["layers"][1]["total_kg"]

        result = client.put(
            self.nitrogen_url(farms[1].id, pf_active_season.number, 53),
            json={
                "chopped_straw": True,
                "layers": [
                    {"id": layer_id, "role": "organic", "source": "manure"},
                    {"role": "top_up", "source": "liquid_fertilizer"},
                ],
            },
        )
        assert result.status_code == status.HTTP_200_OK

        nitrogen = result.json()
        assert nitrogen["credits"]["chopped_straw"] is True
        assert nitrogen["layers"][0]["total_kg"] == pytest.approx(applied_total_before)
        assert nitrogen["layers"][1]["total_kg"] < top_up_total_before

    def test_undoing_the_applied_event_unlocks_the_layer(
        self, client, session, farms, pf_active_season, spelt, spelt_53
    ):
        """
        Test that deleting the 'nitrogen_applied' event allows the layer's
        source to be changed again.
        """
        layer_id = self._apply_organic_layer(client, farms[1].id, pf_active_season.number, 53)

        drawer = client.get(self.farmland_plan_url(farms[1].id, pf_active_season.number, 53)).json()
        event_id = drawer["nitrogen"]["layers"][0]["event_id"]

        delete_result = client.delete(
            self.events_url(farms[1].id, pf_active_season.number, 53, f"/{event_id}")
        )
        assert delete_result.status_code == status.HTTP_200_OK
        assert delete_result.json()["nitrogen"]["layers"][0]["applied"] is False

        changed = client.put(
            self.nitrogen_url(farms[1].id, pf_active_season.number, 53),
            json={
                "layers": [
                    {"id": layer_id, "role": "organic", "source": "slurry"},
                    {"role": "top_up", "source": "liquid_fertilizer"},
                ]
            },
        )
        assert changed.status_code == status.HTTP_200_OK
        assert changed.json()["layers"][0]["source"] == "slurry"

    def _apply_organic_layer(
        self, client, farm_id: UUID, season_number: int, farmland_number: int
    ) -> str:
        """
        Set the farmland's season crop to Spelt, set up farmland #53's nitrogen plan
        (manure + liquid fertiliser) and mark the organic layer applied,
        returning its id.
        """
        client.put(
            self.season_farmland_url(farm_id, season_number, farmland_number),
            json={"crop": "SPELT"},
        )
        put_result = client.put(
            self.nitrogen_url(farm_id, season_number, farmland_number),
            json={
                "layers": [
                    {"role": "organic", "source": "manure"},
                    {"role": "top_up", "source": "liquid_fertilizer"},
                ]
            },
        ).json()
        layer_id = put_result["layers"][0]["id"]

        applied_result = client.post(
            self.events_url(farm_id, season_number, farmland_number),
            json={"kind": "nitrogen_applied", "layer_id": layer_id},
        )
        assert applied_result.status_code == status.HTTP_201_CREATED
        assert applied_result.json()["nitrogen"]["layers"][0]["applied"] is True
        return layer_id

    # --- Fertiliser flags -------------------------------------------

    def test_fertiliser_flags_go_from_required_to_done_after_applying(
        self, client, session, farms, pf_active_season, spelt, spelt_53
    ):
        """
        Test that the organic fertiliser flag reports required, then
        done, once the organic layer is applied, while the mineral
        fertiliser flag (the unapplied top-up) stays required.
        """
        client.put(
            self.season_farmland_url(farms[1].id, pf_active_season.number, 53),
            json={"crop": "SPELT"},
        )
        client.put(
            self.nitrogen_url(farms[1].id, pf_active_season.number, 53),
            json={
                "layers": [
                    {"role": "organic", "source": "manure"},
                    {"role": "top_up", "source": "liquid_fertilizer"},
                ]
            },
        )

        drawer = client.get(self.farmland_plan_url(farms[1].id, pf_active_season.number, 53)).json()
        organic_flag = next(f for f in drawer["flags"] if f["kind"] == "organic_fertiliser")
        mineral_flag = next(f for f in drawer["flags"] if f["kind"] == "mineral_fertiliser")
        assert organic_flag["state"] == "required"
        assert mineral_flag["state"] == "required"

        layer_id = self._apply_organic_layer(client, farms[1].id, pf_active_season.number, 53)

        drawer = client.get(self.farmland_plan_url(farms[1].id, pf_active_season.number, 53)).json()
        organic_flag = next(f for f in drawer["flags"] if f["kind"] == "organic_fertiliser")
        mineral_flag = next(f for f in drawer["flags"] if f["kind"] == "mineral_fertiliser")
        assert organic_flag["state"] == "done"
        assert organic_flag["reason"] == "Applied"
        assert mineral_flag["state"] == "required"
        assert layer_id is not None

    def test_fertiliser_flags_not_required_for_a_no_nitrogen_crop(
        self, client, session, farms, pf_active_season, spelt_53, crop_repository
    ):
        """
        Test that both fertiliser flags report not required for a crop
        with no nitrogen target.
        """
        crop_repository.create(
            farm_id=farms[1].id,
            fruit_type="PEAS",
            name="Peas",
            origin=CropOrigin.MAP,
            yield_per_ha=3500.0,
            seed_liters_per_ha=100.0,
            root_crop=False,
            needs_rolling=False,
            planted_in=["April"],
            harvested_in=["August"],
            nitrogen_targets=None,
        )
        client.put(
            self.season_farmland_url(farms[1].id, pf_active_season.number, 53),
            json={"crop": "PEAS"},
        )

        drawer = client.get(self.farmland_plan_url(farms[1].id, pf_active_season.number, 53)).json()
        organic_flag = next(f for f in drawer["flags"] if f["kind"] == "organic_fertiliser")
        mineral_flag = next(f for f in drawer["flags"] if f["kind"] == "mineral_fertiliser")

        assert organic_flag["state"] == "not_required"
        assert mineral_flag["state"] == "not_required"

    # --- Organic farmland validation ------------------------------------

    def test_organic_farmland_rejects_a_fertiliser_top_up_layer(
        self, client, session, farms, pf_active_season, spelt, spelt_53, farmland_repository
    ):
        """
        Test that an organic farmland's nitrogen plan update is rejected
        (422) when a layer uses a non-organic (fertiliser) source.
        """
        farmland_repository.update(spelt_53, organic=True)
        client.put(
            self.season_farmland_url(farms[1].id, pf_active_season.number, 53),
            json={"crop": "SPELT"},
        )

        result = client.put(
            self.nitrogen_url(farms[1].id, pf_active_season.number, 53),
            json={
                "layers": [
                    {"role": "organic", "source": "slurry"},
                    {"role": "top_up", "source": "liquid_fertilizer"},
                ]
            },
        )
        assert result.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    def test_organic_farmland_accepts_organic_only_layers(
        self, client, session, farms, pf_active_season, spelt, spelt_53, farmland_repository
    ):
        """
        Test that an organic farmland's nitrogen plan update succeeds when
        every layer uses an organic source.
        """
        farmland_repository.update(spelt_53, organic=True)
        client.put(
            self.season_farmland_url(farms[1].id, pf_active_season.number, 53),
            json={"crop": "SPELT"},
        )

        result = client.put(
            self.nitrogen_url(farms[1].id, pf_active_season.number, 53),
            json={
                "layers": [
                    {"role": "organic", "source": "slurry"},
                    {"role": "organic", "source": "manure"},
                ]
            },
        )
        assert result.status_code == status.HTTP_200_OK
        assert {layer["source"] for layer in result.json()["layers"]} == {"slurry", "manure"}

        drawer = client.get(self.farmland_plan_url(farms[1].id, pf_active_season.number, 53)).json()
        assert drawer["nitrogen"]["source_options"]["top_up"] == ["slurry", "manure", "digestate"]

    # --- Base game farms --------------------------------------------

    def test_base_game_farm_has_null_nitrogen_and_lime(
        self, client, session, farms, active_season, base_game_farmlands, farm_crops
    ):
        """
        Test that a base game farm's drawer shows 'nitrogen' and 'lime' as
        null, since they're Precision Farming only. The header also carries
        the season farmland's crop status.
        """
        client.put(
            self.season_farmland_url(farms[0].id, active_season.number, 1), json={"crop": "WHEAT"}
        )

        drawer = client.get(self.farmland_plan_url(farms[0].id, active_season.number, 1)).json()

        assert drawer["nitrogen"] is None
        assert drawer["lime"] is None
        assert drawer["header"]["crop_status"] == "growing"

    # --- 404s -------------------------------------------------------

    def test_get_farmland_plan_for_a_farmland_that_does_not_exist_returns_404(
        self, client, session, farms, active_season
    ):
        """
        Test that getting the drawer for a farmland number that doesn't
        exist on the farm returns a 404.
        """
        result = client.get(self.farmland_plan_url(farms[0].id, active_season.number, 999))
        assert result.status_code == status.HTTP_404_NOT_FOUND

    def test_get_farmland_plan_for_an_unowned_farmland_returns_404(
        self, client, session, farms, active_season, base_game_farmlands
    ):
        """
        Test that getting the drawer for an unowned farmland (with no
        season farmland in this season) returns a 404.
        """
        result = client.get(self.farmland_plan_url(farms[0].id, active_season.number, 3))
        assert result.status_code == status.HTTP_404_NOT_FOUND

    def test_get_season_plan_for_a_season_that_does_not_exist_returns_404(
        self, client, session, farms
    ):
        """
        Test that getting the plan for a season number that doesn't exist returns a 404.
        """
        result = client.get(self.plan_url(farms[0].id, 99))
        assert result.status_code == status.HTTP_404_NOT_FOUND

    def test_delete_event_that_does_not_exist_returns_404(
        self, client, session, farms, active_season, base_game_farmlands
    ):
        """
        Test that deleting an event id that doesn't exist on the farmland's season returns a 404.
        """
        result = client.delete(self.events_url(farms[0].id, active_season.number, 1, f"/{uuid4()}"))
        assert result.status_code == status.HTTP_404_NOT_FOUND

    @staticmethod
    def season_farmland_url(farm_id: UUID, number: int, farmland_number: int) -> str:
        """season farmland url util method, for setting up a farmland's crop via season_routes"""
        return f"{settings.API_V1_STR}/farms/{farm_id}/seasons/{number}/farmlands/{farmland_number}"

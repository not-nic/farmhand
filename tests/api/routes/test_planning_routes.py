"""
Unit Tests for the Seasons Planning API Routes.
"""

from uuid import UUID, uuid4

import pytest
from fastapi import status

from src.api.core.config import settings


@pytest.mark.usefixtures("client", "session")
class TestPlanningRoutes:
    @staticmethod
    def plan_url(farm_id: UUID, number: int) -> str:
        """
        Build a season's plan url.
        """
        return f"{settings.API_V1_STR}/farms/{farm_id}/seasons/{number}/plan"

    @staticmethod
    def farmland_plan_url(farm_id: UUID, number: int, farmland_number: int) -> str:
        """
        Build a farmland's plan url for a season.
        """
        return (
            f"{settings.API_V1_STR}/farms/{farm_id}/seasons/{number}"
            f"/farmlands/{farmland_number}/plan"
        )

    @staticmethod
    def events_url(farm_id: UUID, number: int, farmland_number: int, suffix: str = "") -> str:
        """
        Build a farmland's season events url.
        """
        return (
            f"{settings.API_V1_STR}/farms/{farm_id}/seasons/{number}"
            f"/farmlands/{farmland_number}/events{suffix}"
        )

    @staticmethod
    def nitrogen_url(farm_id: UUID, number: int, farmland_number: int) -> str:
        """
        Build a farmland's season nitrogen plan url.
        """
        return (
            f"{settings.API_V1_STR}/farms/{farm_id}/seasons/{number}"
            f"/farmlands/{farmland_number}/nitrogen"
        )

    @staticmethod
    def season_farmland_url(farm_id: UUID, number: int, farmland_number: int) -> str:
        """
        Build a season farmland's url, for setting its crop via the season routes.
        """
        return f"{settings.API_V1_STR}/farms/{farm_id}/seasons/{number}/farmlands/{farmland_number}"

    def test_get_season_plan_returns_a_row_per_owned_farmland(
        self, client, session, farms, active_season, base_game_farmlands
    ) -> None:
        """
        Test that a season's plan has one row for each owned farmland, skipping the unowned one.

        :param client: (TestClient) FastAPI test client.
        :param session: (str) the user's session token.
        :param farms: (list[Farm]) farms fixture.
        :param active_season: (Season) active season fixture.
        :param base_game_farmlands: (list[Farmland]) base game farmlands fixture.
        """
        result = client.get(self.plan_url(farms[0].id, active_season.number))

        assert result.status_code == status.HTTP_200_OK
        assert {row["farmland_number"] for row in result.json()["rows"]} == {1, 2}

    def test_row_has_no_flags_with_no_crop(
        self, client, session, farms, active_season, base_game_farmlands
    ) -> None:
        """
        Test that a farmland's row has no flags when it has no crop assigned.

        :param client: (TestClient) FastAPI test client.
        :param session: (str) the user's session token.
        :param farms: (list[Farm]) farms fixture.
        :param active_season: (Season) active season fixture.
        :param base_game_farmlands: (list[Farmland]) base game farmlands fixture.
        """
        plan = client.get(self.plan_url(farms[0].id, active_season.number))
        row = next(row for row in plan.json()["rows"] if row["farmland_number"] == 1)

        assert row["flags"] == []

    def test_plow_flag_required_after_a_root_crop_then_done_then_required_again(
        self, client, session, farms, active_season, base_game_farmlands, farm_crops
    ) -> None:
        """
        Test that the plow flag goes required, done, then required again when its event is deleted.

        :param client: (TestClient) FastAPI test client.
        :param session: (str) the user's session token.
        :param farms: (list[Farm]) farms fixture.
        :param active_season: (Season) active season fixture.
        :param base_game_farmlands: (list[Farmland]) base game farmlands fixture.
        :param farm_crops: (list[Crop]) the farm's crops, including root-crop Wheat.
        """
        client.put(
            self.season_farmland_url(farms[0].id, active_season.number, 1),
            json={"crop": "WHEAT", "crop_status": "harvested"},
        )

        created = client.post(f"{settings.API_V1_STR}/farms/{farms[0].id}/seasons")
        next_number = created.json()["number"]
        client.put(self.season_farmland_url(farms[0].id, next_number, 1), json={"crop": "WHEAT"})

        plan = client.get(self.plan_url(farms[0].id, next_number))
        row = next(row for row in plan.json()["rows"] if row["farmland_number"] == 1)
        plow_flag = next(flag for flag in row["flags"] if flag["kind"] == "plow")
        assert plow_flag["state"] == "required"

        created_event = client.post(
            self.events_url(farms[0].id, next_number, 1), json={"kind": "plowed"}
        )
        assert created_event.status_code == status.HTTP_201_CREATED
        plow_flag = next(flag for flag in created_event.json()["flags"] if flag["kind"] == "plow")
        assert plow_flag["state"] == "done"

        deleted_event = client.delete(
            self.events_url(farms[0].id, next_number, 1, f"/{plow_flag['event_id']}")
        )
        assert deleted_event.status_code == status.HTTP_200_OK
        plow_flag = next(flag for flag in deleted_event.json()["flags"] if flag["kind"] == "plow")
        assert plow_flag["state"] == "required"

    @pytest.mark.parametrize(
        "previous_farmland_season, expected_can_record",
        [
            ({"crop": "WHEAT"}, False),
            ({"crop": "WHEAT", "crop_status": "harvested"}, True),
            ({"fallow": True}, True),
            ({}, True),
        ],
    )
    def test_planned_season_row_can_record_once_the_previous_farmland_season_is_finished(
        self,
        client,
        session,
        farms,
        active_season,
        base_game_farmlands,
        farm_crops,
        previous_farmland_season,
        expected_can_record,
    ) -> None:
        """
        Test that a planned season's row can record only when the previous season's farmland season is finished.

        :param client: (TestClient) FastAPI test client.
        :param session: (str) the user's session token.
        :param farms: (list[Farm]) farms fixture.
        :param active_season: (Season) active season fixture.
        :param base_game_farmlands: (list[Farmland]) base game farmlands fixture.
        :param farm_crops: (list[Crop]) the farm's crops.
        :param previous_farmland_season: (dict) the update applied to the active season's farmland season.
        :param expected_can_record: (bool) whether the planned season's row can record.
        """
        client.put(
            self.season_farmland_url(farms[0].id, active_season.number, 1),
            json=previous_farmland_season,
        )
        created = client.post(f"{settings.API_V1_STR}/farms/{farms[0].id}/seasons")

        plan = client.get(self.plan_url(farms[0].id, created.json()["number"]))
        row = next(row for row in plan.json()["rows"] if row["farmland_number"] == 1)

        assert row["can_record"] is expected_can_record

    def test_event_on_a_locked_planned_field_returns_409(
        self, client, session, farms, active_season, base_game_farmlands, farm_crops
    ) -> None:
        """
        Test that recording an event returns a 409 when the previous season's crop is still growing.

        :param client: (TestClient) FastAPI test client.
        :param session: (str) the user's session token.
        :param farms: (list[Farm]) farms fixture.
        :param active_season: (Season) active season fixture.
        :param base_game_farmlands: (list[Farmland]) base game farmlands fixture.
        :param farm_crops: (list[Crop]) the farm's crops.
        """
        client.put(
            self.season_farmland_url(farms[0].id, active_season.number, 1), json={"crop": "WHEAT"}
        )
        created = client.post(f"{settings.API_V1_STR}/farms/{farms[0].id}/seasons")

        result = client.post(
            self.events_url(farms[0].id, created.json()["number"], 1), json={"kind": "plowed"}
        )

        assert result.status_code == status.HTTP_409_CONFLICT

    @pytest.mark.parametrize("delete", [False, True])
    def test_event_on_a_completed_season_returns_409(
        self, client, session, farms, active_season, base_game_farmlands, farm_crops, delete
    ) -> None:
        """
        Test that recording or deleting an event returns a 409 once the season is completed.

        :param client: (TestClient) FastAPI test client.
        :param session: (str) the user's session token.
        :param farms: (list[Farm]) farms fixture.
        :param active_season: (Season) active season fixture.
        :param base_game_farmlands: (list[Farmland]) base game farmlands fixture.
        :param farm_crops: (list[Crop]) the farm's crops.
        :param delete: (bool) whether to delete a recorded event, rather than record one.
        """
        number = active_season.number
        client.put(self.season_farmland_url(farms[0].id, number, 1), json={"crop": "WHEAT"})
        recorded = client.post(self.events_url(farms[0].id, number, 1), json={"kind": "sown"})
        created = client.post(f"{settings.API_V1_STR}/farms/{farms[0].id}/seasons")
        client.post(
            f"{settings.API_V1_STR}/farms/{farms[0].id}/seasons/{created.json()['number']}/start"
        )

        if delete:
            event_id = next(
                flag["event_id"] for flag in recorded.json()["flags"] if flag["event_id"]
            )
            result = client.delete(self.events_url(farms[0].id, number, 1, f"/{event_id}"))
        else:
            result = client.post(self.events_url(farms[0].id, number, 1), json={"kind": "plowed"})

        assert result.status_code == status.HTTP_409_CONFLICT

    def test_sow_and_roll_flags_required_for_a_crop_that_needs_rolling(
        self, client, session, farms, active_season, base_game_farmlands, farm_crops
    ) -> None:
        """
        Test that both the sow and roll flags are required once a crop that needs rolling (Canola) is assigned.

        :param client: (TestClient) FastAPI test client.
        :param session: (str) the user's session token.
        :param farms: (list[Farm]) farms fixture.
        :param active_season: (Season) active season fixture.
        :param base_game_farmlands: (list[Farmland]) base game farmlands fixture.
        :param farm_crops: (list[Crop]) the farm's crops, including Canola.
        """
        client.put(
            self.season_farmland_url(farms[0].id, active_season.number, 1), json={"crop": "CANOLA"}
        )

        plan = client.get(self.plan_url(farms[0].id, active_season.number))
        row = next(row for row in plan.json()["rows"] if row["farmland_number"] == 1)
        flags = {flag["kind"]: flag["state"] for flag in row["flags"]}

        assert flags["sow"] == "required"
        assert flags["roll"] == "required"

    def test_cover_crop_flag_is_done_with_its_event_once_sown(
        self, client, session, farms, active_season, base_game_farmlands, farm_crops
    ) -> None:
        """
        Test that the cover crop flag is done, with an event to undo, when the cover crop is marked sown.

        :param client: (TestClient) FastAPI test client.
        :param session: (str) the user's session token.
        :param farms: (list[Farm]) farms fixture.
        :param active_season: (Season) active season fixture.
        :param base_game_farmlands: (list[Farmland]) base game farmlands fixture.
        :param farm_crops: (list[Crop]) the farm's crops, including Oilseed Radish.
        """
        client.put(
            self.season_farmland_url(farms[0].id, active_season.number, 1),
            json={"cover_crop": "OILSEEDRADISH"},
        )

        result = client.post(
            self.events_url(farms[0].id, active_season.number, 1), json={"kind": "cover_crop_sown"}
        )
        flag = next(flag for flag in result.json()["flags"] if flag["kind"] == "cover_crop")

        assert flag["state"] == "done"
        assert flag["event_id"]

    def test_spray_flag_not_required_after_plowing(
        self, client, session, farms, active_season, base_game_farmlands, farm_crops
    ) -> None:
        """
        Test that the spray flag isn't required when the farmland has been plowed.

        :param client: (TestClient) FastAPI test client.
        :param session: (str) the user's session token.
        :param farms: (list[Farm]) farms fixture.
        :param active_season: (Season) active season fixture.
        :param base_game_farmlands: (list[Farmland]) base game farmlands fixture.
        :param farm_crops: (list[Crop]) the farm's crops.
        """
        client.put(
            self.season_farmland_url(farms[0].id, active_season.number, 2), json={"crop": "WHEAT"}
        )

        result = client.post(
            self.events_url(farms[0].id, active_season.number, 2), json={"kind": "plowed"}
        )
        spray_flag = next(flag for flag in result.json()["flags"] if flag["kind"] == "spray")

        assert spray_flag["state"] == "not_required"

    def test_organic_farmland_shows_a_weed_flag_instead_of_spray(
        self,
        client,
        session,
        farms,
        precision_farming_season,
        precision_farming_wheat,
        organic_farmland,
    ) -> None:
        """
        Test that an organic farmland shows a weed flag instead of a spray flag once a crop is assigned.

        :param client: (TestClient) FastAPI test client.
        :param session: (str) the user's session token.
        :param farms: (list[Farm]) farms fixture.
        :param precision_farming_season: (Season) active precision farming season fixture.
        :param precision_farming_wheat: (Crop) Wheat with nitrogen targets fixture.
        :param organic_farmland: (Farmland) a precision farming farmland marked organic.
        """
        client.put(
            self.season_farmland_url(
                farms[1].id, precision_farming_season.number, organic_farmland.number
            ),
            json={"crop": "WHEAT"},
        )

        plan = client.get(self.plan_url(farms[1].id, precision_farming_season.number))
        row = next(
            row for row in plan.json()["rows"] if row["farmland_number"] == organic_farmland.number
        )
        flag_kinds = {flag["kind"] for flag in row["flags"]}

        assert "weed" in flag_kinds
        assert "spray" not in flag_kinds

    def test_rotation_labels_each_season_by_its_number(
        self,
        client,
        session,
        farms,
        precision_farming_season,
        precision_farming_wheat,
        planned_seasons,
    ) -> None:
        """
        Test that the rotation labels earlier seasons by number and the current one 'This season'.

        :param client: (TestClient) FastAPI test client.
        :param session: (str) the user's session token.
        :param farms: (list[Farm]) farms fixture.
        :param precision_farming_season: (Season) active precision farming season fixture.
        :param precision_farming_wheat: (Crop) Wheat with nitrogen targets fixture.
        :param planned_seasons: (list[Season]) planned seasons 2, 3 and 4 fixture.
        """
        farmland_plan = client.get(self.farmland_plan_url(farms[1].id, 3, 1)).json()

        assert [
            (entry["season_number"], entry["label"]) for entry in farmland_plan["rotation"]
        ] == [
            (1, "Season 1"),
            (2, "Season 2"),
            (3, "This season"),
        ]

    def test_lime_due_with_no_record(
        self, client, session, farms, precision_farming_season, precision_farming_wheat
    ) -> None:
        """
        Test that lime is due, with no due season, when a precision farming farmland has never been limed.

        :param client: (TestClient) FastAPI test client.
        :param session: (str) the user's session token.
        :param farms: (list[Farm]) farms fixture.
        :param precision_farming_season: (Season) active precision farming season fixture.
        :param precision_farming_wheat: (Crop) Wheat with nitrogen targets fixture.
        """
        client.put(
            self.season_farmland_url(farms[1].id, precision_farming_season.number, 1),
            json={"crop": "WHEAT"},
        )

        farmland_plan = client.get(
            self.farmland_plan_url(farms[1].id, precision_farming_season.number, 1)
        ).json()
        lime_flag = next(flag for flag in farmland_plan["flags"] if flag["kind"] == "lime")

        assert farmland_plan["lime"]["status"] == "due"
        assert farmland_plan["lime"]["cost"] > 0
        assert lime_flag["state"] == "required"

    def test_lime_plan_starts_from_the_farmland_seasons_ph(
        self, client, session, farms, precision_farming_season, precision_farming_wheat
    ) -> None:
        """
        Test that the lime plan uses the actual pH when it's saved on the farmland's season.

        :param client: (TestClient) FastAPI test client.
        :param session: (str) the user's session token.
        :param farms: (list[Farm]) farms fixture.
        :param precision_farming_season: (Season) active precision farming season fixture.
        :param precision_farming_wheat: (Crop) Wheat with nitrogen targets fixture.
        """
        client.put(self.season_farmland_url(farms[1].id, 1, 1), json={"ph": {"sandy_loam": 6.25}})

        lime = client.get(self.farmland_plan_url(farms[1].id, 1, 1)).json()["lime"]

        assert lime["harvests_since_limed"] == 2

    @pytest.mark.parametrize("ph", [4.4, 8.1])
    def test_ph_outside_the_games_range_returns_422(
        self, client, session, farms, precision_farming_season, ph
    ) -> None:
        """
        Test that a 422 is returned when an actual pH is outside the game's range.

        :param client: (TestClient) FastAPI test client.
        :param session: (str) the user's session token.
        :param farms: (list[Farm]) farms fixture.
        :param precision_farming_season: (Season) active precision farming season fixture.
        :param ph: (float) the actual pH to send.
        """
        response = client.put(
            self.season_farmland_url(farms[1].id, 1, 1),
            json={"ph": {"sandy_loam": ph}},
        )

        assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    def test_lime_flag_required_after_three_harvests_since_liming(
        self,
        client,
        session,
        farms,
        precision_farming_season,
        precision_farming_wheat,
        planned_seasons,
    ) -> None:
        """
        Test that the lime flag is required three harvests after liming.

        :param client: (TestClient) FastAPI test client.
        :param session: (str) the user's session token.
        :param farms: (list[Farm]) farms fixture.
        :param precision_farming_season: (Season) active precision farming season fixture.
        :param precision_farming_wheat: (Crop) Wheat with nitrogen targets fixture.
        :param planned_seasons: (list[Season]) planned seasons 2, 3 and 4 fixture.
        """
        for number in (1, 2, 3, 4):
            client.put(self.season_farmland_url(farms[1].id, number, 1), json={"crop": "WHEAT"})
        client.post(self.events_url(farms[1].id, 1, 1), json={"kind": "limed"})

        def lime_flag(number: int) -> dict:
            plan = client.get(self.farmland_plan_url(farms[1].id, number, 1)).json()
            return next(flag for flag in plan["flags"] if flag["kind"] == "lime")

        assert lime_flag(2)["state"] == "not_required"
        assert lime_flag(3)["state"] == "not_required"
        assert lime_flag(4)["state"] == "required"

    def test_nitrogen_update_returns_the_passes_in_order(
        self, client, session, farms, precision_farming_season, precision_farming_wheat
    ) -> None:
        """
        Test that a nitrogen plan update returns its passes in the order sent, numbered by position, with their timing and due month.

        :param client: (TestClient) FastAPI test client.
        :param session: (str) the user's session token.
        :param farms: (list[Farm]) farms fixture.
        :param precision_farming_season: (Season) active precision farming season fixture.
        :param precision_farming_wheat: (Crop) Wheat with nitrogen targets fixture.
        """
        client.put(
            self.season_farmland_url(farms[1].id, precision_farming_season.number, 1),
            json={"crop": "WHEAT"},
        )

        result = client.put(
            self.nitrogen_url(farms[1].id, precision_farming_season.number, 1),
            json={
                "passes": [
                    {"source": "liquid_fertilizer", "kg_per_ha": 40},
                    {"source": "digestate", "kg_per_ha": 20, "timing": "growth"},
                    {"source": "liquid_fertilizer", "timing": "growth"},
                ]
            },
        )

        assert result.status_code == status.HTTP_200_OK
        assert [
            (item["pass_number"], item["source"], item["timing"], item["due_month"])
            for item in result.json()["passes"]
        ] == [
            (1, "liquid_fertilizer", "sowing", "September"),
            (2, "digestate", "growth", "September"),
            (3, "liquid_fertilizer", "growth", "June"),
        ]

    @pytest.mark.parametrize(
        "passes, expected_status",
        [
            (
                [{"source": "slurry"}, {"source": "liquid_fertilizer"}],
                status.HTTP_422_UNPROCESSABLE_ENTITY,
            ),
            ([{"source": "slurry"}, {"source": "manure"}], status.HTTP_200_OK),
        ],
    )
    def test_organic_farmland_only_accepts_organic_sources(
        self,
        client,
        session,
        farms,
        precision_farming_season,
        precision_farming_wheat,
        organic_farmland,
        passes,
        expected_status,
    ) -> None:
        """
        Test that an organic farmland rejects a mineral fertiliser pass with a 422 and accepts organic ones.

        :param client: (TestClient) FastAPI test client.
        :param session: (str) the user's session token.
        :param farms: (list[Farm]) farms fixture.
        :param precision_farming_season: (Season) active precision farming season fixture.
        :param precision_farming_wheat: (Crop) Wheat with nitrogen targets fixture.
        :param organic_farmland: (Farmland) a precision farming farmland marked organic.
        :param passes: (list[dict]) the passes to send.
        :param expected_status: (int) the expected response status.
        """
        number = precision_farming_season.number
        client.put(
            self.season_farmland_url(farms[1].id, number, organic_farmland.number),
            json={"crop": "WHEAT"},
        )

        result = client.put(
            self.nitrogen_url(farms[1].id, number, organic_farmland.number),
            json={"passes": passes},
        )

        assert result.status_code == expected_status

    @pytest.mark.parametrize(
        "spread_last, organic_sources, conventional_sources",
        [
            (False, ["slurry", "manure"], ["slurry", "solid_fertilizer"]),
            (True, ["slurry", "solid_fertilizer"], ["slurry", "solid_fertilizer"]),
        ],
        ids=["unspread passes switch", "spread passes stay"],
    )
    def test_switching_organic_updates_the_saved_passes(
        self,
        client,
        session,
        farms,
        precision_farming_season,
        precision_farming_wheat,
        spread_last,
        organic_sources,
        conventional_sources,
    ) -> None:
        """
        Test that unspread passes switch source, and the plan can still be saved, when a farmland's organic setting changes.

        :param client: (TestClient) FastAPI test client.
        :param session: (str) the user's session token.
        :param farms: (list[Farm]) farms fixture.
        :param precision_farming_season: (Season) active precision farming season fixture.
        :param precision_farming_wheat: (Crop) Wheat with nitrogen targets fixture.
        :param spread_last: (bool) whether the mineral pass is spread before switching.
        :param organic_sources: (list[str]) the sources expected once organic.
        :param conventional_sources: (list[str]) the sources expected after switching back.
        """
        farm_id, number = farms[1].id, precision_farming_season.number
        farmland_url = f"{settings.API_V1_STR}/farms/{farm_id}/farmlands/1"
        nitrogen_url = self.nitrogen_url(farm_id, number, 1)
        client.put(self.season_farmland_url(farm_id, number, 1), json={"crop": "WHEAT"})
        client.put(
            nitrogen_url,
            json={"passes": [{"source": "slurry"}, {"source": "solid_fertilizer"}]},
        )
        if spread_last:
            client.post(
                self.events_url(farm_id, number, 1),
                json={"kind": "nitrogen_applied", "pass_number": 2},
            )

        for organic, expected in ((True, organic_sources), (False, conventional_sources)):
            client.patch(farmland_url, json={"organic": organic})
            plan = client.get(self.farmland_plan_url(farm_id, number, 1)).json()["nitrogen"]
            sources = [item["source"] for item in plan["passes"]]
            saved = client.put(
                nitrogen_url, json={"passes": [{"source": source} for source in sources]}
            )

            assert sources == expected
            assert saved.status_code == status.HTTP_200_OK

    @pytest.mark.parametrize(
        "passes",
        [
            [],
            [{"source": "liquid_fertilizer"}, {"source": "slurry", "kg_per_ha": 20}],
            [{"source": "slurry", "kg_per_ha": -5}],
        ],
    )
    def test_nitrogen_update_rejects_invalid_passes(
        self, client, session, farms, precision_farming_season, precision_farming_wheat, passes
    ) -> None:
        """
        Test that an update with no passes, an early mineral pass without a rate, or a negative rate returns a 422.

        :param client: (TestClient) FastAPI test client.
        :param session: (str) the user's session token.
        :param farms: (list[Farm]) farms fixture.
        :param precision_farming_season: (Season) active precision farming season fixture.
        :param precision_farming_wheat: (Crop) Wheat with nitrogen targets fixture.
        :param passes: (list[dict]) the passes to send.
        """
        number = precision_farming_season.number
        client.put(self.season_farmland_url(farms[1].id, number, 1), json={"crop": "WHEAT"})

        result = client.put(self.nitrogen_url(farms[1].id, number, 1), json={"passes": passes})

        assert result.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    def test_nitrogen_apply_marks_the_pass_applied(
        self, client, session, farms, precision_farming_season, applied_organic_pass
    ) -> None:
        """
        Test that marking a nitrogen pass applied is reflected in the farmland's plan.

        :param client: (TestClient) FastAPI test client.
        :param session: (str) the user's session token.
        :param farms: (list[Farm]) farms fixture.
        :param precision_farming_season: (Season) active precision farming season fixture.
        :param applied_organic_pass: (NitrogenPass) applied organic pass fixture.
        """
        farmland_plan = client.get(
            self.farmland_plan_url(farms[1].id, precision_farming_season.number, 1)
        ).json()
        first_pass = farmland_plan["nitrogen"]["passes"][0]

        assert first_pass["id"] == str(applied_organic_pass.id)
        assert first_pass["applied"] is True

    @pytest.mark.parametrize(
        "organic_source, kg_per_ha, timing, undo, expected_status",
        [
            ("slurry", None, "sowing", False, status.HTTP_409_CONFLICT),
            ("manure", 10, "sowing", False, status.HTTP_409_CONFLICT),
            ("manure", None, "growth", False, status.HTTP_409_CONFLICT),
            ("manure", None, "sowing", False, status.HTTP_200_OK),
            ("slurry", None, "sowing", True, status.HTTP_200_OK),
        ],
    )
    def test_nitrogen_update_locks_the_applied_pass_until_undone(
        self,
        client,
        session,
        farms,
        precision_farming_season,
        applied_organic_pass,
        organic_source,
        kg_per_ha,
        timing,
        undo,
        expected_status,
    ) -> None:
        """
        Test that changing a spread nitrogen pass returns a 409 until its event is undone.

        :param client: (TestClient) FastAPI test client.
        :param session: (str) the user's session token.
        :param farms: (list[Farm]) farms fixture.
        :param precision_farming_season: (Season) active precision farming season fixture.
        :param applied_organic_pass: (NitrogenPass) applied organic pass fixture, manure first.
        :param organic_source: (str) the first pass's new source.
        :param kg_per_ha: (int | None) the first pass's new rate, None to leave it.
        :param timing: (str) the first pass's new timing.
        :param undo: (bool) whether to delete the 'nitrogen_applied' event first.
        :param expected_status: (int) the expected response status.
        """
        number = precision_farming_season.number
        if undo:
            farmland_plan = client.get(self.farmland_plan_url(farms[1].id, number, 1)).json()
            event_id = farmland_plan["nitrogen"]["passes"][0]["event_id"]
            client.delete(self.events_url(farms[1].id, number, 1, f"/{event_id}"))

        result = client.put(
            self.nitrogen_url(farms[1].id, number, 1),
            json={
                "passes": [
                    {
                        "id": str(applied_organic_pass.id),
                        "source": organic_source,
                        "kg_per_ha": kg_per_ha,
                        "timing": timing,
                    },
                    {"source": "liquid_fertilizer"},
                ]
            },
        )

        assert result.status_code == expected_status

    @pytest.mark.parametrize("chopped_straw, with_passes", [(True, False), (False, True)])
    def test_nitrogen_update_sets_chopped_straw_in_a_farmlands_only_season(
        self,
        client,
        session,
        farms,
        precision_farming_season,
        precision_farming_wheat,
        chopped_straw,
        with_passes,
    ) -> None:
        """
        Test that chopped straw is added or removed when the farmland has a single season, and passes are only saved when sent.

        :param client: (TestClient) FastAPI test client.
        :param session: (str) the user's session token.
        :param farms: (list[Farm]) farms fixture.
        :param precision_farming_season: (Season) active precision farming season fixture.
        :param precision_farming_wheat: (Crop) Wheat with nitrogen targets fixture.
        :param chopped_straw: (bool) whether the straw is chopped.
        :param with_passes: (bool) whether the update also sends passes.
        """
        number = precision_farming_season.number
        client.put(self.season_farmland_url(farms[1].id, number, 1), json={"crop": "WHEAT"})
        update = {"chopped_straw": chopped_straw}
        if with_passes:
            update["passes"] = [{"source": "slurry"}]

        result = client.put(self.nitrogen_url(farms[1].id, number, 1), json=update)

        assert result.status_code == status.HTTP_200_OK
        assert result.json()["credits"]["chopped_straw"] is chopped_straw
        assert (result.json()["passes"][0]["id"] is not None) is with_passes

    @pytest.mark.parametrize(
        "organic, expected_sources",
        [(False, ["solid_fertilizer"]), (True, [])],
        ids=["solid fertiliser", "none when organic"],
    )
    def test_default_nitrogen_plan_is_a_solid_fertiliser_pass_unless_organic(
        self,
        client,
        session,
        farms,
        precision_farming_season,
        precision_farming_wheat,
        organic,
        expected_sources,
    ) -> None:
        """
        Test that a farmland with no saved passes defaults to one solid fertiliser pass, or none when organic.

        :param client: (TestClient) FastAPI test client.
        :param session: (str) the user's session token.
        :param farms: (list[Farm]) farms fixture.
        :param precision_farming_season: (Season) active precision farming season fixture.
        :param precision_farming_wheat: (Crop) Wheat with nitrogen targets fixture.
        :param organic: (bool) whether the farmland is organic.
        :param expected_sources: (list[str]) the sources of the default passes.
        """
        number = precision_farming_season.number
        client.patch(
            f"{settings.API_V1_STR}/farms/{farms[1].id}/farmlands/1", json={"organic": organic}
        )
        client.put(self.season_farmland_url(farms[1].id, number, 1), json={"crop": "WHEAT"})

        plan = client.get(self.farmland_plan_url(farms[1].id, number, 1)).json()["nitrogen"]

        assert [item["source"] for item in plan["passes"]] == expected_sources

    def test_nitrogen_update_on_a_completed_season_returns_409(
        self, client, session, farms, precision_farming_season, precision_farming_wheat
    ) -> None:
        """
        Test that updating a nitrogen plan returns a 409 once the season is completed.

        :param client: (TestClient) FastAPI test client.
        :param session: (str) the user's session token.
        :param farms: (list[Farm]) farms fixture.
        :param precision_farming_season: (Season) active precision farming season fixture.
        :param precision_farming_wheat: (Crop) Wheat with nitrogen targets fixture.
        """
        number = precision_farming_season.number
        client.put(self.season_farmland_url(farms[1].id, number, 1), json={"crop": "WHEAT"})
        created = client.post(f"{settings.API_V1_STR}/farms/{farms[1].id}/seasons")
        client.post(
            f"{settings.API_V1_STR}/farms/{farms[1].id}/seasons/{created.json()['number']}/start"
        )

        result = client.put(
            self.nitrogen_url(farms[1].id, number, 1), json={"passes": [{"source": "slurry"}]}
        )

        assert result.status_code == status.HTTP_409_CONFLICT

    def test_crop_estimates_use_the_requested_seasons_passes(
        self,
        client,
        session,
        farms,
        precision_farming_season,
        precision_farming_wheat,
        planned_seasons,
    ) -> None:
        """
        Test that a crop's fertiliser estimate uses the requested season's passes, not the active season's.

        :param client: (TestClient) FastAPI test client.
        :param session: (str) the user's session token.
        :param farms: (list[Farm]) farms fixture.
        :param precision_farming_season: (Season) active precision farming season fixture.
        :param precision_farming_wheat: (Crop) Wheat with nitrogen targets fixture.
        :param planned_seasons: (list[Season]) planned seasons 2, 3 and 4 fixture.
        """
        active, planned = precision_farming_season.number, planned_seasons[0].number
        for number in (active, planned):
            client.put(self.season_farmland_url(farms[1].id, number, 1), json={"crop": "WHEAT"})
        client.put(
            self.nitrogen_url(farms[1].id, planned, 1),
            json={"passes": [{"source": "slurry", "kg_per_ha": 50}]},
        )
        estimates_url = f"{settings.API_V1_STR}/farms/{farms[1].id}/crops/{precision_farming_wheat.id}/estimates"

        usage = [
            client.get(
                estimates_url, params={"farmland_number": 1, "season_number": number}
            ).json()["estimated_fertilizer_usage"]["fertilizer_usage"]
            for number in (active, planned)
        ]

        assert usage[1] == 0 < usage[0]

    def test_base_game_farmland_plan_has_null_nitrogen_and_lime(
        self, client, session, farms, active_season, base_game_farmlands, farm_crops
    ) -> None:
        """
        Test that a base game farmland's plan has no nitrogen or lime.

        :param client: (TestClient) FastAPI test client.
        :param session: (str) the user's session token.
        :param farms: (list[Farm]) farms fixture.
        :param active_season: (Season) active season fixture.
        :param base_game_farmlands: (list[Farmland]) base game farmlands fixture.
        :param farm_crops: (list[Crop]) the farm's crops.
        """
        client.put(
            self.season_farmland_url(farms[0].id, active_season.number, 1), json={"crop": "WHEAT"}
        )

        farmland_plan = client.get(
            self.farmland_plan_url(farms[0].id, active_season.number, 1)
        ).json()

        assert farmland_plan["nitrogen"] is None
        assert farmland_plan["lime"] is None

    @pytest.mark.parametrize("farmland_number", [999, 3])
    def test_get_farmland_plan_for_an_inaccessible_farmland_returns_404(
        self, client, session, farms, active_season, base_game_farmlands, farmland_number
    ) -> None:
        """
        Test that getting the plan for a farmland that doesn't exist, or isn't owned, returns a 404.

        :param client: (TestClient) FastAPI test client.
        :param session: (str) the user's session token.
        :param farms: (list[Farm]) farms fixture.
        :param active_season: (Season) active season fixture.
        :param base_game_farmlands: (list[Farmland]) base game farmlands fixture.
        :param farmland_number: (int) a farmland number that doesn't exist, or that isn't owned.
        """
        result = client.get(
            self.farmland_plan_url(farms[0].id, active_season.number, farmland_number)
        )

        assert result.status_code == status.HTTP_404_NOT_FOUND

    def test_get_season_plan_for_a_season_that_does_not_exist_returns_404(
        self, client, session, farms
    ) -> None:
        """
        Test that getting the plan for a season number that doesn't exist returns a 404.

        :param client: (TestClient) FastAPI test client.
        :param session: (str) the user's session token.
        :param farms: (list[Farm]) farms fixture.
        """
        result = client.get(self.plan_url(farms[0].id, 99))

        assert result.status_code == status.HTTP_404_NOT_FOUND

    def test_delete_event_that_does_not_exist_returns_404(
        self, client, session, farms, active_season, base_game_farmlands
    ) -> None:
        """
        Test that deleting an event id that doesn't exist on the farmland's season returns a 404.

        :param client: (TestClient) FastAPI test client.
        :param session: (str) the user's session token.
        :param farms: (list[Farm]) farms fixture.
        :param active_season: (Season) active season fixture.
        :param base_game_farmlands: (list[Farmland]) base game farmlands fixture.
        """
        result = client.delete(self.events_url(farms[0].id, active_season.number, 1, f"/{uuid4()}"))

        assert result.status_code == status.HTTP_404_NOT_FOUND

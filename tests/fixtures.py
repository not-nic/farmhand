"""
Fixtures module for reusable pytest fixtures to be used across tests.
"""

import datetime
from collections.abc import AsyncGenerator
from decimal import Decimal

import pytest

from src.api.constants import (
    CropOrigin,
    FarmTypes,
    FertilizerStates,
    FieldEventKind,
    SeasonStatus,
    TaskBoardKind,
)
from src.api.core.db.models.crops import Crop
from src.api.core.db.models.farmlands import BaseGameFarmlandState, Farmland
from src.api.core.db.models.farms import Farm
from src.api.core.db.models.seasons import NitrogenLayer, Season, SeasonFarmland
from src.api.core.db.models.tasks import TaskBoard
from src.api.core.repositories import (
    CropRepository,
    FarmlandRepository,
    FarmRepository,
    NitrogenLayerRepository,
    Repository,
    SeasonFarmlandEventRepository,
    SeasonFarmlandRepository,
    SeasonRepository,
)
from src.api.core.schema.maps.maps import MapCropModel
from src.api.core.schema.seasons import NitrogenLayerUpdate, NitrogenPlanUpdate
from src.api.services.calculations.game_values import LayerRole, NitrogenSource
from src.api.services.planning import NitrogenPlanService
from src.api.services.task_board_service import TaskBoardService
from src.api.services.tasks_service import TaskService
from tests.utils import seed_default_boards


@pytest.fixture
async def farms(user_id, db) -> AsyncGenerator[list[Farm]]:
    """
    Fixture containing farms for the unit test user.
    :param db: The database session fixture.
    :param user_id: The unit test user id
    :return: A list of farms.
    """
    farm_repository = FarmRepository(db)
    farms = [
        await farm_repository.create(
            name="farm 1", description="description 1", map_name="map 1", owner_id=user_id
        ),
        await farm_repository.create(
            name="farm 2",
            description="description 2",
            farm_type=FarmTypes.PRECISION_FARMING,
            map_name="map 3",
            owner_id=user_id,
        ),
    ]

    for created_farm in farms:
        await seed_default_boards(db, created_farm.id)

    yield farms

    for farm in farms:
        await farm_repository.delete(farm)


@pytest.fixture
def farm(farms) -> Farm:
    """
    Fixture of a single farm
    :param farms: farms fixture
    :return: (Farm) a farm
    """
    return farms[0]


@pytest.fixture
async def farm_crops(farms, db) -> list[Crop]:
    """
    Fixture seeding a base set of crops (Wheat, Barley, Maize, Canola, Oilseed
    Radish) on the base game farm, mirroring what creating a farm from a map
    (or the default crops fallback) would create. Oilseed Radish is flagged
    as a cover crop, as 'create_from_map' does for its real fruit type. Wheat
    carries nitrogen targets, yield potential and seed rates for the
    calculation tests; Barley has none of these, for their fallback paths.
    :param farms: farms fixture.
    :param db: database session fixture.
    :return: a list of crops.
    """
    crop_repository = CropRepository(db)
    crops = await crop_repository.create_from_map(
        farm_id=farms[0].id,
        crops=[
            MapCropModel(**crop)
            for crop in [
                {
                    "fruit_type": "WHEAT",
                    "name": "Wheat",
                    "yield_liters_per_sqm": 0.89,
                    "seed_liters_per_sqm": 0.05,
                    "price_per_liter": 0.377,
                    "root_crop": True,
                    "needs_rolling": False,
                    "planted_in": ["September", "October"],
                    "harvested_in": ["July", "August", "September"],
                    "nitrogen_targets": {
                        "loamy_sand": 140,
                        "sandy_loam": 180,
                        "loam": 200,
                        "silty_clay": 160,
                    },
                    "yield_potential": {
                        "loamy_sand": 0.8,
                        "sandy_loam": 1.0,
                        "loam": 1.25,
                        "silty_clay": 0.9,
                    },
                    "seed_rates": {
                        "low": {
                            "seeds_per_sqm": 150,
                            "liters_per_sqm": 0.012,
                            "yield_potential": {"sandy_loam": 1.0, "loam": 1.0},
                        },
                        "medium": {
                            "seeds_per_sqm": 180,
                            "liters_per_sqm": 0.015,
                            "yield_potential": {"sandy_loam": 1.0, "loam": 1.1},
                        },
                        "high": {
                            "seeds_per_sqm": 220,
                            "liters_per_sqm": 0.02,
                            "yield_potential": {"sandy_loam": 1.05, "loam": 1.1},
                        },
                    },
                },
                {
                    "fruit_type": "BARLEY",
                    "name": "Barley",
                    "yield_liters_per_sqm": 0.96,
                    "seed_liters_per_sqm": 0.05,
                    "price_per_liter": 0.313,
                    "root_crop": True,
                    "needs_rolling": False,
                    "planted_in": ["September", "October"],
                    "harvested_in": ["June", "July"],
                },
                {
                    "fruit_type": "MAIZE",
                    "name": "Maize",
                    "yield_liters_per_sqm": 0.92,
                    "seed_liters_per_sqm": 0.04,
                    "price_per_liter": 0.808,
                    "root_crop": True,
                    "needs_rolling": False,
                    "planted_in": ["April", "May"],
                    "harvested_in": ["October", "November"],
                },
                {
                    "fruit_type": "CANOLA",
                    "name": "Canola",
                    "yield_liters_per_sqm": 0.72,
                    "seed_liters_per_sqm": 0.015,
                    "price_per_liter": 0.45,
                    "root_crop": False,
                    "needs_rolling": True,
                    "planted_in": ["August"],
                    "harvested_in": ["July"],
                },
                {
                    "fruit_type": "OILSEEDRADISH",
                    "name": "Oilseed Radish",
                    "yield_liters_per_sqm": 0,
                    "seed_liters_per_sqm": 0.03,
                    "price_per_liter": 0.0,
                    "root_crop": False,
                    "needs_rolling": False,
                    "planted_in": [
                        "March",
                        "April",
                        "May",
                        "June",
                        "July",
                        "August",
                        "September",
                        "October",
                    ],
                    "harvested_in": [
                        "March",
                        "April",
                        "May",
                        "June",
                        "July",
                        "August",
                        "September",
                        "October",
                    ],
                },
            ]
        ],
    )
    await crop_repository.save()
    return crops


@pytest.fixture
def mock_map_response(httpserver):
    """
    Fixture providing a realistic data-api 'GET /maps/{id}' response, used when
    creating a farm: a handful of farmlands (one starting/default plot, one
    that isn't a field), a couple of assets, and the map's dimensions.
    :param httpserver: pytest-httpserver fixture.
    :return: (tuple) of the httpserver instance and the raw mock response payload.
    """
    mock_id = 123456
    mock_response = {
        "id": mock_id,
        "name": "custom-map-1",
        "category": "European Maps",
        "author": "Simon Pegg",
        "release_date": str(datetime.date(year=2025, month=3, day=11)),
        "version": "1.0.0.0",
        "width": 2048,
        "height": 2048,
        "assets": [
            {"asset_type": "icon", "asset_uri": "s3://farmhand/custom-map-1/icon.png"},
            {"asset_type": "overview", "asset_uri": "s3://farmhand/custom-map-1/overview.png"},
        ],
        "farmlands": [
            {
                "number": 1,
                "price_per_ha": 1000.0,
                "price_scale": 1.0,
                "default": True,
                "size_ha": 10.5,
                "coordinates": [[0, 0], [10, 0], [10, 10], [0, 10]],
                "soil_types": {"loam": 100.0},
                "soil_zones": {"loam": [[[0, 0], [10, 0], [10, 10], [0, 10]]]},
                "area_types": {"farmland": 100.0},
            },
            {
                "number": 2,
                "price_per_ha": 2000.0,
                "price_scale": 1.2,
                "default": False,
                "size_ha": 8.25,
                "coordinates": [[10, 0], [20, 0], [20, 10], [10, 10]],
                "soil_types": {"sandy_loam": 60.0, "loam": 40.0},
                "area_types": {"farmland": 98.0},
            },
            {
                "number": 3,
                "price_per_ha": 1500.0,
                "price_scale": 1.0,
                "default": False,
                "size_ha": 5.0,
                "coordinates": [[20, 0], [25, 0], [25, 5], [20, 5]],
                "soil_types": {"silty_clay": 100.0},
                "area_types": {"farmland": 40.0, "forest": 60.0},
            },
        ],
        "crops": [
            {
                "fruit_type": "WHEAT",
                "name": "Wheat",
                "color": "#d9c04f",
                "yield_liters_per_sqm": 0.89,
                "seed_liters_per_sqm": 0.05,
                "price_per_liter": 0.377,
                "needs_rolling": False,
                "root_crop": True,
                "planted_in": ["September", "October"],
                "harvested_in": ["July", "August", "September"],
                "nitrogen_targets": {"loam": 200.0},
                "yield_potential": {"loam": 1.25},
            },
            {
                "fruit_type": "BARLEY",
                "name": "Barley",
                "color": None,
                "yield_liters_per_sqm": 0.96,
                "seed_liters_per_sqm": 0.05,
                "price_per_liter": None,
                "needs_rolling": True,
                "root_crop": False,
                "planted_in": ["September", "October"],
                "harvested_in": ["June", "July"],
            },
        ],
    }

    httpserver.expect_request(f"/maps/{mock_id}", method="GET").respond_with_json(
        mock_response, status=200
    )

    return httpserver, mock_response


@pytest.fixture
def mock_map_response_without_crops(httpserver):
    """
    Fixture providing a data-api 'GET /maps/{id}' response with no resolved
    crops, plus a 'GET /crops' default crops response, used to test that farm
    creation falls back to all default crops.
    :param httpserver: pytest-httpserver fixture.
    :return: (tuple) of the httpserver instance and the raw mock map response.
    """
    mock_id = 654321
    mock_response = {
        "id": mock_id,
        "name": "no-crops-map",
        "category": "European Maps",
        "author": "Simon Pegg",
        "release_date": str(datetime.date(year=2025, month=3, day=11)),
        "version": "1.0.0.0",
        "width": 1024,
        "height": 1024,
        "assets": [],
        "farmlands": [
            {
                "number": 1,
                "price_per_ha": 1000.0,
                "price_scale": 1.0,
                "default": True,
                "size_ha": 10.0,
                "coordinates": [[0, 0], [10, 0], [10, 10], [0, 10]],
                "soil_types": {"loam": 100.0},
                "area_types": {"farmland": 100.0},
            },
        ],
        "crops": [],
    }

    httpserver.expect_request(f"/maps/{mock_id}", method="GET").respond_with_json(
        mock_response, status=200
    )
    httpserver.expect_request("/crops", method="GET").respond_with_json(
        [
            {
                "fruit_type": "WHEAT",
                "name": "Wheat",
                "color": None,
                "yield_liters_per_sqm": 0.89,
                "seed_liters_per_sqm": 0.05,
                "price_per_liter": 0.377,
                "needs_rolling": False,
                "root_crop": True,
                "planted_in": ["September", "October"],
                "harvested_in": ["July", "August", "September"],
                "nitrogen_targets": None,
                "yield_potential": None,
                "default_crop": True,
            },
            {
                "fruit_type": "ONION",
                "name": "Onions",
                "color": None,
                "yield_liters_per_sqm": 0.5,
                "seed_liters_per_sqm": 0.05,
                "price_per_liter": 0.1,
                "needs_rolling": False,
                "root_crop": False,
                "planted_in": ["May"],
                "harvested_in": ["September"],
                "nitrogen_targets": None,
                "yield_potential": None,
                "default_crop": False,
            },
        ],
        status=200,
    )

    return httpserver, mock_response


@pytest.fixture
async def base_game_farmlands(farms: list[Farm], db) -> list[Farmland]:
    """
    Fixture containing a list of base game farmlands (owned, on a base game farm)
    with varied work states, used across farmland route and metric service tests.
    :param farms: farms fixture
    :param db: database session fixture.
    :return: list(Farmland) of base game farmlands.
    """
    farmland_repository = FarmlandRepository(db)
    state_repository = Repository(db, BaseGameFarmlandState)

    entries = [
        {
            "number": 1,
            "size_ha": Decimal("15.0"),
            "price_per_ha": Decimal("1000.00"),
            "price_scale": Decimal("1.0"),
            "starting": True,
            "owned": True,
            "soil_types": {"loam": 100.0},
            "coordinates": [[0, 0], [10, 0], [10, 10], [0, 10]],
            "state": {"fertilized": FertilizerStates.ONE_HUNDRED_PERCENT, "limed": True},
        },
        {
            "number": 2,
            "size_ha": Decimal("20.0"),
            "price_per_ha": Decimal("1200.00"),
            "price_scale": Decimal("1.0"),
            "starting": False,
            "owned": True,
            "soil_types": {"sandy_loam": 100.0},
            "coordinates": [[0, 0], [20, 0], [20, 20], [0, 20]],
            "state": {"fertilized": FertilizerStates.FIFTY_PERCENT, "limed": True},
        },
        {
            "number": 3,
            "size_ha": Decimal("10.5"),
            "price_per_ha": Decimal("900.00"),
            "price_scale": Decimal("1.0"),
            "starting": False,
            "owned": False,
            "soil_types": {"loamy_sand": 100.0},
            "coordinates": [[0, 0], [10, 0], [10, 10], [0, 10]],
            "state": {"fertilized": FertilizerStates.FIFTY_PERCENT, "limed": True},
        },
    ]

    farmlands = []
    for entry in entries:
        state = entry.pop("state")
        farmland = await farmland_repository.create(farm_id=farms[0].id, **entry)
        await state_repository.create(id=farmland.id, **state)
        await db.refresh(farmland)
        farmlands.append(await farmland_repository.get_by_id(farmland.id))

    return farmlands


@pytest.fixture
async def precision_farming_farmlands(farms: list[Farm], db) -> list[Farmland]:
    """
    Fixture containing a list of precision farming farmlands (owned, on a precision
    farming farm) with varied work states, used across farmland route and metric
    service tests.
    :param farms: farms fixture
    :param db: database session fixture.
    :return: list(Farmland) of precision farming farmlands.
    """
    farmland_repository = FarmlandRepository(db)

    entries = [
        {
            "number": 1,
            "size_ha": Decimal("15.0"),
            "price_per_ha": Decimal("1000.00"),
            "price_scale": Decimal("1.0"),
            "starting": True,
            "owned": True,
            "soil_types": {"sandy_loam": 100.0},
            "coordinates": [[0, 0], [10, 0], [10, 10], [0, 10]],
        },
        {
            "number": 2,
            "size_ha": Decimal("20.0"),
            "price_per_ha": Decimal("1200.00"),
            "price_scale": Decimal("1.0"),
            "starting": False,
            "owned": True,
            "soil_types": {"loam": 100.0},
            "coordinates": [[0, 0], [20, 0], [20, 20], [0, 20]],
        },
        {
            "number": 3,
            "size_ha": Decimal("10.5"),
            "price_per_ha": Decimal("900.00"),
            "price_scale": Decimal("1.0"),
            "starting": False,
            "owned": False,
            "soil_types": {"silty_clay": 100.0},
            "coordinates": [[0, 0], [10, 0], [10, 10], [0, 10]],
        },
    ]

    farmlands = []
    for entry in entries:
        farmland = await farmland_repository.create(farm_id=farms[1].id, **entry)
        farmlands.append(await farmland_repository.get_by_id(farmland.id))

    return farmlands


@pytest.fixture
async def mixed_soil_farmland(farms: list[Farm], db) -> Farmland:
    """
    Fixture for a precision farming farmland with a minor (under 5%) soil zone, used to test that it's excluded from a rate range.
    :param farms: farms fixture
    :param db: database session fixture.
    :return: (Farmland) a mixed-soil precision farming farmland.
    """
    farmland_repository = FarmlandRepository(db)
    farmland = await farmland_repository.create(
        farm_id=farms[1].id,
        number=4,
        size_ha=Decimal("10.0"),
        owned=True,
        soil_types={"loamy_sand": 60.0, "loam": 38.0, "sandy_loam": 2.0},
    )
    return await farmland_repository.get_by_id(farmland.id)


@pytest.fixture
def soil_zones() -> dict:
    """
    Fixture for a farmland's soil zones: one loam polygon.
    :return: (dict) the soil zones, keyed by soil type.
    """
    return {"loam": [[[0, 0], [5, 0], [5, 5]]]}


@pytest.fixture
async def zoned_farmland(base_game_farmland, soil_zones, db) -> Farmland:
    """
    Fixture for a base game farmland with soil zones.
    :param base_game_farmland: base game farmland fixture.
    :param soil_zones: soil zones fixture.
    :param db: database session fixture.
    :return: (Farmland) the farmland with its soil zones set.
    """
    return await FarmlandRepository(db).update(base_game_farmland, soil_zones=soil_zones)


@pytest.fixture
def base_game_farmland(base_game_farmlands) -> Farmland:
    """
    Fixture for a single base game farmland.
    :param base_game_farmlands: base game farmlands fixture.
    """
    return base_game_farmlands[0]


@pytest.fixture
def precision_farming_farmland(precision_farming_farmlands) -> Farmland:
    """
    Fixture for a single precision farming farmland.
    :param precision_farming_farmlands: precision farming farmlands fixture.
    """
    return precision_farming_farmlands[0]


@pytest.fixture
async def organic_farmland(precision_farming_farmland, db) -> Farmland:
    """
    Fixture marking a precision farming farmland as organic.
    :param precision_farming_farmland: precision farming farmland fixture.
    :param db: database session fixture.
    :return: (Farmland) the farmland, marked organic.
    """
    return await FarmlandRepository(db).update(precision_farming_farmland, organic=True)


@pytest.fixture
async def active_season(farms, base_game_farmlands, db) -> Season:
    """
    Fixture for an active season (number 1) on the base game farm, with farmland seasons
    for its owned farmlands (numbers 1 and 2; number 3 is unowned and has no farmland season).
    :param farms: farms fixture.
    :param base_game_farmlands: base game farmlands fixture.
    :param db: database session fixture.
    :return: (Season) the active season.
    """
    season_repository = SeasonRepository(db)
    season_farmland_repository = SeasonFarmlandRepository(db)

    season = await season_repository.create(
        farm_id=farms[0].id,
        number=1,
        status=SeasonStatus.ACTIVE,
        started_at=datetime.datetime.now(),
    )

    owned_ids = [farmland.id for farmland in base_game_farmlands if farmland.owned]
    await season_farmland_repository.create_for_farmlands(season.id, owned_ids)
    await season_farmland_repository.save()

    return season


@pytest.fixture
async def precision_farming_season(farms, precision_farming_farmlands, db) -> Season:
    """
    Fixture for an active season (number 1) on the precision farming farm, with season
    farmlands for its owned farmlands (numbers 1 and 2; number 3 is unowned and has none).
    :param farms: farms fixture.
    :param precision_farming_farmlands: precision farming farmlands fixture.
    :param db: database session fixture.
    :return: (Season) the active season.
    """
    season_repository = SeasonRepository(db)
    season_farmland_repository = SeasonFarmlandRepository(db)

    season = await season_repository.create(
        farm_id=farms[1].id,
        number=1,
        status=SeasonStatus.ACTIVE,
        started_at=datetime.datetime.now(),
    )

    owned_ids = [farmland.id for farmland in precision_farming_farmlands if farmland.owned]
    await season_farmland_repository.create_for_farmlands(season.id, owned_ids)
    await season_farmland_repository.save()

    return season


@pytest.fixture
async def farmland_in_active_season(
    precision_farming_season, precision_farming_farmland, db
) -> Farmland:
    """
    Fixture for precision farming farmland #1 with its seasons loaded, in the active season.
    :param precision_farming_season: active precision farming season fixture.
    :param precision_farming_farmland: precision farming farmland fixture.
    :param db: database session fixture.
    :return: (Farmland) the farmland, with its seasons loaded.
    """
    await FarmlandRepository(db).refresh(precision_farming_farmland, ["seasons"])
    return precision_farming_farmland


@pytest.fixture
async def planned_seasons(
    farms, precision_farming_farmlands, precision_farming_season, db
) -> list[Season]:
    """
    Fixture for planned seasons 2, 3 and 4 on the precision farming farm, each with season
    farmlands for its owned farmlands.
    :param farms: farms fixture.
    :param precision_farming_farmlands: precision farming farmlands fixture.
    :param precision_farming_season: active precision farming season fixture.
    :param db: database session fixture.
    :return: (list[Season]) the planned seasons, ordered by number.
    """
    season_repository = SeasonRepository(db)
    season_farmland_repository = SeasonFarmlandRepository(db)

    owned_ids = [farmland.id for farmland in precision_farming_farmlands if farmland.owned]
    seasons = []
    for number in (2, 3, 4):
        season = await season_repository.create(
            farm_id=farms[1].id, number=number, status=SeasonStatus.PLANNED
        )
        await season_farmland_repository.create_for_farmlands(season.id, owned_ids)
        seasons.append(season)
    await season_farmland_repository.save()

    return seasons


@pytest.fixture
async def farmland_seasons(active_season, db) -> list[SeasonFarmland]:
    """
    Fixture for the farmland seasons on the active season's board.
    :param active_season: active season fixture.
    :param db: database session fixture.
    :return: a list of farmland seasons.
    """
    return await SeasonFarmlandRepository(db).get_all_for_season(active_season.id)


@pytest.fixture
async def general_board(farm, db) -> TaskBoard:
    """
    Fixture for a farm's (already-seeded) 'General' board.
    :param farm: farm fixture.
    :param db: database session fixture.
    :return: (TaskBoard) the general board.
    """
    boards = await TaskBoardService(db).get_boards(farm.id)
    return next(board for board in boards if board.kind == TaskBoardKind.GENERAL)


@pytest.fixture
async def fieldwork_board(farm, db) -> TaskBoard:
    """
    Fixture for a farm's (already-seeded) 'Fieldwork' board.
    :param farm: farm fixture.
    :param db: database session fixture.
    :return: (TaskBoard) the fieldwork board.
    """
    boards = await TaskBoardService(db).get_boards(farm.id)
    return next(board for board in boards if board.kind == TaskBoardKind.FIELDWORK)


@pytest.fixture
async def tasks(farm, general_board, db):
    """
    Pytest tasks fixture: 2 tasks in 'To do' and 1 in 'Done' on the farm's
    'General' board.
    """
    todo_column = next(column for column in general_board.columns if not column.is_done)
    done_column = next(column for column in general_board.columns if column.is_done)

    task_service = TaskService(db)
    await task_service.create_task(
        "new task data 1", farm_id=farm.id, board_id=general_board.id, column_id=todo_column.id
    )
    await task_service.create_task(
        "new task data 2", farm_id=farm.id, board_id=general_board.id, column_id=done_column.id
    )
    await task_service.create_task(
        "new task data 3", farm_id=farm.id, board_id=general_board.id, column_id=todo_column.id
    )
    await db.refresh(farm, ["tasks"])
    return farm.tasks


@pytest.fixture
async def wheat(farms, farm_crops, db) -> Crop:
    """
    Fixture of Wheat, with nitrogen targets, yield potential and seed rates.
    :param farms: farms fixture.
    :param farm_crops: farm_crops fixture.
    :param db: database session fixture.
    :return: (Crop) Wheat.
    """
    return await CropRepository(db).get_by_fruit_type(farms[0].id, "WHEAT")


@pytest.fixture
async def barley(farms, farm_crops, db) -> Crop:
    """
    Fixture of Barley, with no nitrogen targets, yield potential or seed rates.
    :param farms: farms fixture.
    :param farm_crops: farm_crops fixture.
    :param db: database session fixture.
    :return: (Crop) Barley.
    """
    return await CropRepository(db).get_by_fruit_type(farms[0].id, "BARLEY")


@pytest.fixture
async def precision_farming_wheat(farms, db) -> Crop:
    """
    Fixture of Wheat on the precision farming farm, with nitrogen targets per soil type.
    :param farms: farms fixture.
    :param db: database session fixture.
    :return: (Crop) Wheat.
    """
    return await CropRepository(db).create(
        farm_id=farms[1].id,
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
        nitrogen_targets={"loamy_sand": 140, "sandy_loam": 180, "loam": 200, "silty_clay": 160},
    )


@pytest.fixture
async def oilseed_radish(farms, farm_crops, db) -> Crop:
    """
    Fixture of Oilseed Radish, with 0 base yield and no nitrogen targets.
    :param farms: farms fixture.
    :param farm_crops: farm_crops fixture.
    :param db: database session fixture.
    :return: (Crop) Oilseed Radish.
    """
    return await CropRepository(db).get_by_fruit_type(farms[0].id, "OILSEEDRADISH")


@pytest.fixture
async def canola(farms, farm_crops, db) -> Crop:
    """
    Fixture of Canola, a crop that isn't a root crop and needs rolling.
    :param farms: farms fixture.
    :param farm_crops: farm_crops fixture.
    :param db: database session fixture.
    :return: (Crop) Canola.
    """
    return await CropRepository(db).get_by_fruit_type(farms[0].id, "CANOLA")


@pytest.fixture
async def cropped_seasons(
    farms, precision_farming_farmland, wheat, canola, db
) -> list[SeasonFarmland]:
    """
    Fixture for four seasons on precision farmland #1: wheat limed in season 1, wheat in season 2, canola in season 3, wheat in season 4.
    :param farms: farms fixture.
    :param precision_farming_farmland: precision farming farmland fixture.
    :param wheat: wheat fixture.
    :param canola: canola fixture.
    :param db: database session fixture.
    :return: (list[SeasonFarmland]) the four season farmlands, ordered by season number.
    """
    season_repository = SeasonRepository(db)
    season_farmland_repository = SeasonFarmlandRepository(db)
    event_repository = SeasonFarmlandEventRepository(db)

    season_farmlands = []
    for number, crop in ((1, wheat), (2, wheat), (3, canola), (4, wheat)):
        season = await season_repository.create(farm_id=farms[1].id, number=number)
        season_farmland = (
            await season_farmland_repository.create_for_farmlands(
                season.id, [precision_farming_farmland.id]
            )
        )[0]
        await season_farmland_repository.update(season_farmland, crop_id=crop.id)
        season_farmlands.append(season_farmland)

    await event_repository.create_event(season_farmlands[0].id, FieldEventKind.LIMED)
    await event_repository.save()

    for season_farmland in season_farmlands:
        await season_farmland_repository.refresh(season_farmland, ["events"])

    await FarmlandRepository(db).refresh(precision_farming_farmland, ["seasons"])

    return [
        await season_farmland_repository.get_by_id(season_farmland.id)
        for season_farmland in season_farmlands
    ]


@pytest.fixture
async def limed_season_farmlands(farms, base_game_farmland, wheat, db) -> list[SeasonFarmland]:
    """
    Fixture for four seasons on the base game farm: wheat limed in season 1, wheat in season 2, fallow in season 3, no crop in season 4.
    :param farms: farms fixture.
    :param base_game_farmland: base game farmland fixture.
    :param wheat: wheat fixture.
    :param db: database session fixture.
    :return: (list[SeasonFarmland]) the four season farmlands, ordered by season number.
    """
    season_repository = SeasonRepository(db)
    season_farmland_repository = SeasonFarmlandRepository(db)
    event_repository = SeasonFarmlandEventRepository(db)

    season_farmlands = []
    for number, crop_id, fallow in (
        (1, wheat.id, False),
        (2, wheat.id, False),
        (3, None, True),
        (4, None, False),
    ):
        season = await season_repository.create(farm_id=farms[0].id, number=number)
        season_farmland = (
            await season_farmland_repository.create_for_farmlands(
                season.id, [base_game_farmland.id]
            )
        )[0]
        await season_farmland_repository.update(season_farmland, crop_id=crop_id, fallow=fallow)
        season_farmlands.append(season_farmland)

    await event_repository.create_event(season_farmlands[0].id, FieldEventKind.LIMED)
    await event_repository.save()

    for season_farmland in season_farmlands:
        await season_farmland_repository.refresh(season_farmland, ["events"])

    await FarmlandRepository(db).refresh(base_game_farmland, ["seasons"])

    return [
        await season_farmland_repository.get_by_id(season_farmland.id)
        for season_farmland in season_farmlands
    ]


@pytest.fixture
async def applied_organic_layer(
    precision_farming_season, precision_farming_farmland, precision_farming_wheat, db
) -> NitrogenLayer:
    """
    Fixture for farmland #1's nitrogen plan (manure organic, liquid fertiliser top-up)
    with the organic layer applied, built through the real nitrogen plan service.
    :param precision_farming_season: active precision farming season fixture.
    :param precision_farming_farmland: precision farming farmland fixture.
    :param precision_farming_wheat: precision farming wheat fixture.
    :param db: database session fixture.
    :return: (NitrogenLayer) the applied organic layer.
    """
    season_farmland_repository = SeasonFarmlandRepository(db)
    season_farmland = await season_farmland_repository.get_by_season_and_farmland(
        precision_farming_season.id, precision_farming_farmland.id
    )
    await season_farmland_repository.update(season_farmland, crop_id=precision_farming_wheat.id)

    nitrogen_service = NitrogenPlanService.from_db(db)
    await nitrogen_service.update(
        season_farmland,
        NitrogenPlanUpdate(
            layers=[
                NitrogenLayerUpdate(role=LayerRole.ORGANIC, source=NitrogenSource.MANURE),
                NitrogenLayerUpdate(role=LayerRole.TOP_UP, source=NitrogenSource.LIQUID_FERTILIZER),
            ]
        ),
    )

    organic_layer = (
        await NitrogenLayerRepository(db).get_all_for_season_farmland(season_farmland.id)
    )[0]
    await nitrogen_service.apply_layer(season_farmland, organic_layer.id, None)
    await SeasonFarmlandEventRepository(db).save()

    return organic_layer

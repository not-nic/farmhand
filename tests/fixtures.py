"""
Fixtures module for reusable pytest fixtures to be used across tests.
"""

import datetime
from collections.abc import Generator
from decimal import Decimal

import pytest

from src.api.constants import FarmTypes, FertilizerStates, SeasonStatus, TaskBoardKind, WeedStates
from src.api.core.db.models.crops import Crop
from src.api.core.db.models.farmlands import BaseGameFarmlandState, Farmland, PrecisionFarmlandState
from src.api.core.db.models.farms import Farm
from src.api.core.db.models.seasons import Season, SeasonFarmland
from src.api.core.db.models.tasks import TaskBoard
from src.api.core.repositories import (
    CropRepository,
    FarmlandRepository,
    FarmRepository,
    Repository,
    SeasonFarmlandRepository,
    SeasonRepository,
)
from src.api.core.schema.maps.maps import MapCropModel
from src.api.services.task_board_service import TaskBoardService
from src.api.services.tasks_service import TaskService
from tests.utils import seed_default_boards


@pytest.fixture
def farms(user_id, db) -> Generator[list[Farm]]:
    """
    Fixture containing farms for the unit test user.
    :param db: The database session fixture.
    :param user_id: The unit test user id
    :return: A list of farms.
    """
    farm_repository = FarmRepository(db)
    farms = [
        farm_repository.create(
            name="farm 1", description="description 1", map_name="map 1", owner_id=user_id
        ),
        farm_repository.create(
            name="farm 2",
            description="description 2",
            farm_type=FarmTypes.PRECISION_FARMING,
            map_name="map 3",
            owner_id=user_id,
        ),
    ]

    for created_farm in farms:
        seed_default_boards(db, created_farm.id)

    yield farms

    for farm in farms:
        farm_repository.delete(farm)


@pytest.fixture
def farm(farms) -> Farm:
    """
    Fixture of a single farm
    :param farms: farms fixture
    :return: (Farm) a farm
    """
    return farms[0]


@pytest.fixture
def farm_crops(farms, db) -> list[Crop]:
    """
    Fixture seeding a base set of crops (Wheat, Barley, Maize, Canola, Oilseed
    Radish) on the base game farm, mirroring what creating a farm from a map
    (or the default crops fallback) would create. Oilseed Radish is flagged
    as a cover crop, as 'create_from_map' does for its real fruit type.
    :param farms: farms fixture.
    :param db: database session fixture.
    :return: a list of crops.
    """
    crop_repository = CropRepository(db)
    crops = crop_repository.create_from_map(
        farm_id=farms[0].id,
        crops=[
            MapCropModel(**crop)
            for crop in [
                {
                    "fruit_type": "WHEAT",
                    "name": "Wheat",
                    "yield_liters_per_sqm": 0.89,
                    "seed_liters_per_sqm": 0.05,
                    "nitrogen_per_kg_ha": 200.0,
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
                },
                {
                    "fruit_type": "BARLEY",
                    "name": "Barley",
                    "yield_liters_per_sqm": 0.96,
                    "seed_liters_per_sqm": 0.05,
                    "nitrogen_per_kg_ha": 200.0,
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
                    "nitrogen_per_kg_ha": 200.0,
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
                    "nitrogen_per_kg_ha": 180.0,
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
                    "nitrogen_per_kg_ha": 0.0,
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
    crop_repository.save()
    return crops


@pytest.fixture
def mock_map_response(httpserver):
    """
    Fixture providing a realistic data-api 'GET /maps/{id}' response, used when
    creating a farm: a handful of farmlands (one starting/default plot, one
    that isn't farmable), a couple of assets, and the map's dimensions.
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
                "nitrogen_per_kg_ha": 200.0,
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
                "nitrogen_per_kg_ha": 200.0,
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
                "nitrogen_per_kg_ha": None,
                "default_crop": False,
            },
        ],
        status=200,
    )

    return httpserver, mock_response


@pytest.fixture
def base_game_farmlands(farms: list[Farm], db) -> list[Farmland]:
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
            "plowed": True,
            "rolled": True,
            "mulched": True,
            "weeds": WeedStates.NO_WEEDS,
            "soil_types": {"loam": 100.0},
            "area_types": {"farmland": 100.0},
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
            "plowed": True,
            "rolled": True,
            "mulched": False,
            "weeds": WeedStates.MEDIUM_WEEDS,
            "soil_types": {"sandy_loam": 100.0},
            "area_types": {"farmland": 30.0, "forest": 70.0},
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
            "plowed": True,
            "rolled": True,
            "mulched": False,
            "weeds": WeedStates.MEDIUM_WEEDS,
            "soil_types": {"loamy_sand": 100.0},
            "area_types": {"farmland": 100.0},
            "coordinates": [[0, 0], [10, 0], [10, 10], [0, 10]],
            "state": {"fertilized": FertilizerStates.FIFTY_PERCENT, "limed": True},
        },
    ]

    farmlands = []
    for entry in entries:
        state = entry.pop("state")
        farmland = farmland_repository.create(farm_id=farms[0].id, **entry)
        state_repository.create(id=farmland.id, **state)
        farmlands.append(farmland_repository.get_by_id(farmland.id))

    return farmlands


@pytest.fixture
def precision_farming_farmlands(farms: list[Farm], db) -> list[Farmland]:
    """
    Fixture containing a list of precision farming farmlands (owned, on a precision
    farming farm) with varied work states, used across farmland route and metric
    service tests.
    :param farms: farms fixture
    :param db: database session fixture.
    :return: list(Farmland) of precision farming farmlands.
    """
    farmland_repository = FarmlandRepository(db)
    state_repository = Repository(db, PrecisionFarmlandState)

    entries = [
        {
            "number": 1,
            "size_ha": Decimal("15.0"),
            "price_per_ha": Decimal("1000.00"),
            "price_scale": Decimal("1.0"),
            "starting": True,
            "owned": True,
            "plowed": True,
            "rolled": True,
            "mulched": True,
            "weeds": WeedStates.NO_WEEDS,
            "soil_types": {"sandy_loam": 100.0},
            "area_types": {"farmland": 100.0},
            "coordinates": [[0, 0], [10, 0], [10, 10], [0, 10]],
            "state": {"nitrogen_level": 200, "ph_level": 6.500},
        },
        {
            "number": 2,
            "size_ha": Decimal("20.0"),
            "price_per_ha": Decimal("1200.00"),
            "price_scale": Decimal("1.0"),
            "starting": False,
            "owned": True,
            "plowed": True,
            "rolled": True,
            "mulched": False,
            "weeds": WeedStates.MEDIUM_WEEDS,
            "soil_types": {"loam": 100.0},
            "area_types": {"farmland": 20.0, "forest": 80.0},
            "coordinates": [[0, 0], [20, 0], [20, 20], [0, 20]],
            "state": {"nitrogen_level": 100, "ph_level": 5.0},
        },
        {
            "number": 3,
            "size_ha": Decimal("10.5"),
            "price_per_ha": Decimal("900.00"),
            "price_scale": Decimal("1.0"),
            "starting": False,
            "owned": False,
            "plowed": True,
            "rolled": True,
            "mulched": False,
            "weeds": WeedStates.MEDIUM_WEEDS,
            "soil_types": {"silty_clay": 100.0},
            "area_types": {"farmland": 100.0},
            "coordinates": [[0, 0], [10, 0], [10, 10], [0, 10]],
            "state": {"nitrogen_level": 100, "ph_level": 5.0},
        },
    ]

    farmlands = []
    for entry in entries:
        state = entry.pop("state")
        farmland = farmland_repository.create(farm_id=farms[1].id, **entry)
        state_repository.create(id=farmland.id, **state)
        farmlands.append(farmland_repository.get_by_id(farmland.id))

    return farmlands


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
def active_season(farms, base_game_farmlands, db) -> Season:
    """
    Fixture for an active season (number 1) on the base game farm, with cards
    for its owned farmlands (numbers 1 and 2; number 3 is unowned and has no card).
    :param farms: farms fixture.
    :param base_game_farmlands: base game farmlands fixture.
    :param db: database session fixture.
    :return: (Season) the active season.
    """
    season_repository = SeasonRepository(db)
    season_farmland_repository = SeasonFarmlandRepository(db)

    season = season_repository.create(
        farm_id=farms[0].id,
        number=1,
        status=SeasonStatus.ACTIVE,
        started_at=datetime.datetime.now(),
    )

    owned_ids = [farmland.id for farmland in base_game_farmlands if farmland.owned]
    season_farmland_repository.create_season_cards(season.id, owned_ids)
    season_farmland_repository.save()

    return season


@pytest.fixture
def season_cards(active_season, db) -> list[SeasonFarmland]:
    """
    Fixture for the season farmland 'cards' on the active season's board.
    :param active_season: active season fixture.
    :param db: database session fixture.
    :return: a list of cards.
    """
    return SeasonFarmlandRepository(db).get_all_for_season(active_season.id)


@pytest.fixture
def general_board(farm, db) -> TaskBoard:
    """
    Fixture for a farm's (already-seeded) 'General' board.
    :param farm: farm fixture.
    :param db: database session fixture.
    :return: (TaskBoard) the general board.
    """
    boards = TaskBoardService(db).get_boards(farm.id)
    return next(board for board in boards if board.kind == TaskBoardKind.GENERAL)


@pytest.fixture
def fieldwork_board(farm, db) -> TaskBoard:
    """
    Fixture for a farm's (already-seeded) 'Fieldwork' board.
    :param farm: farm fixture.
    :param db: database session fixture.
    :return: (TaskBoard) the fieldwork board.
    """
    boards = TaskBoardService(db).get_boards(farm.id)
    return next(board for board in boards if board.kind == TaskBoardKind.FIELDWORK)


@pytest.fixture
def tasks(farm, general_board, db):
    """
    Pytest tasks fixture: 2 tasks in 'To do' and 1 in 'Done' on the farm's
    'General' board.
    """
    todo_column = next(column for column in general_board.columns if not column.is_done)
    done_column = next(column for column in general_board.columns if column.is_done)

    task_service = TaskService(db)
    task_service.create_task(
        "new task data 1", farm_id=farm.id, board_id=general_board.id, column_id=todo_column.id
    )
    task_service.create_task(
        "new task data 2", farm_id=farm.id, board_id=general_board.id, column_id=done_column.id
    )
    task_service.create_task(
        "new task data 3", farm_id=farm.id, board_id=general_board.id, column_id=todo_column.id
    )
    return farm.tasks

"""
Utils for pytest unit tests.
"""

import json
import os.path
from uuid import UUID

from sqlalchemy.orm import Session

from src.api.constants import TaskBoardKind
from src.api.core.schema.tasks.boards import TaskColumnRequest
from src.api.services.task_board_service import TaskBoardService


def seed_default_boards(db: Session, farm_id: UUID) -> None:
    """
    Create a 'General' and 'Fieldwork' board (with columns) for a test farm,
    standing in for the board templates the frontend now creates boards from.
    :param db: database session.
    :param farm_id: the id of the farm to seed boards for.
    """
    service = TaskBoardService(db)
    service.create_board(
        farm_id=farm_id,
        name="General",
        kind=TaskBoardKind.GENERAL,
        columns=[
            TaskColumnRequest(name="To do"),
            TaskColumnRequest(name="In progress"),
            TaskColumnRequest(name="Done", is_done=True),
        ],
    )
    service.create_board(
        farm_id=farm_id,
        name="Fieldwork",
        kind=TaskBoardKind.FIELDWORK,
        columns=[
            TaskColumnRequest(name="Not started"),
            TaskColumnRequest(name="Cover crop"),
            TaskColumnRequest(name="Slurry / manure"),
            TaskColumnRequest(name="Cultivated"),
            TaskColumnRequest(name="Sown"),
            TaskColumnRequest(name="Fertilised"),
            TaskColumnRequest(name="Sprayed"),
            TaskColumnRequest(name="Harvested", is_done=True),
        ],
    )


def load_test_resource(filename: str) -> str:
    """
    Util function to load a file from the resources' folder.
    :param filename: the filename to open
    :return: the file
    """
    filepath = os.path.join("tests", "resources", filename)
    with open(filepath) as file:
        return file.read()


def crop_data() -> list[dict]:
    """
    get crop data from test resource
    :return: (list[dict]) of crop data.
    """
    return json.loads(load_test_resource("test_crop_data.json"))

"""
Farmland Service Module for managing farmlands owned (or ownable) by a farm.
"""

from uuid import UUID

from sqlalchemy.orm import Session

from src.api.core.db.models.farmlands import Farmland
from src.api.core.db.models.farms import Farm
from src.api.core.logger import logger
from src.api.core.repositories import FarmlandRepository
from src.api.core.schema.farmlands import (
    BaseGameFarmlandStateModel,
    FarmlandResponse,
    FarmlandsResponse,
    FarmlandUpdate,
    PrecisionFarmlandStateModel,
)


class FarmlandService:
    """
    Farmland Service class for farmland CRUD methods and any additional logic relating to farmlands.
    """

    def __init__(self, db: Session):
        self.db = db
        self.farmland_repository = FarmlandRepository(self.db)

    def get_farmland_by_number(self, number: int, farm_id: UUID) -> Farmland:
        """
        Get a farmland from the database by its number and raise an error if it doesn't exist.
        :param farm_id: the id of the farm that requested the farmland
        :param number: the number of the farmland to retrieve.
        :return: the farmland if it exists.
        """
        farmland = self.farmland_repository.get_farmland_by_number(number, farm_id)

        if not farmland:
            logger.info(f"[Farm: {farm_id}] farmland '{number}' not found.")
            raise ValueError("Farmland not found")

        return farmland

    def get_all_farmlands(
        self,
        current_farm: Farm,
        owned: bool | None = None,
        farmable: bool | None = None,
    ) -> dict:
        """
        Get all farmlands associated with a farm, optionally filtered by ownership or farmability.
        :param current_farm: the current farm to get farmlands from
        :param owned: filter to only owned (True) or unowned (False) farmlands.
        :param farmable: filter to only farmable (True) or unfarmable (False) farmlands.
        :return: a dict containing the filtered farmlands and the amount.
        """
        farmlands = self.farmland_repository.get_all_for_farm(current_farm.id, owned=owned)

        if farmable is not None:
            farmlands = [farmland for farmland in farmlands if farmland.is_farmable == farmable]

        farmland_details = [self.get_farmland_details(farmland) for farmland in farmlands]
        return FarmlandsResponse(
            farmlands=farmland_details, count=len(farmland_details)
        ).model_dump(exclude_none=True)

    @staticmethod
    def get_farmland_details(farmland: Farmland) -> FarmlandResponse:
        """
        Get the details of a farmland and its associated work-state relationship
        (base game or precision farming).
        :param farmland: the farmland to get details about
        :return: a FarmlandResponse object containing all the details.
        """
        farmland_data = FarmlandResponse(**farmland.to_dict())

        if farmland.base_game_state:
            farmland_data.set_base_state(
                BaseGameFarmlandStateModel(**farmland.base_game_state.to_dict())
            )

        if farmland.precision_state:
            farmland_data.set_precision_state(
                PrecisionFarmlandStateModel(**farmland.precision_state.to_dict())
            )

        return farmland_data

    def update_farmland(self, farmland: Farmland, farmland_update: FarmlandUpdate) -> None:
        """
        Update a farmland and its associated work-state with FarmlandUpdate data.
        :param farmland: the farmland to update
        :param farmland_update: the farmland update request
        """
        logger.info(
            f"Updating Farmland: {farmland.number} ({farmland.id}) with the following data: "
            f"{farmland_update}"
        )
        update_data = farmland_update.model_dump(exclude_unset=True)
        self.farmland_repository.update_obj(farmland, **update_data)

    def purchase_farmland(self, farmland: Farmland) -> None:
        """
        Purchase a farmland, marking it as owned.
        :param farmland: the farmland to purchase.
        :raises: ValueError if the farmland is already owned.
        """
        if farmland.owned:
            logger.info(f"Farmland: {farmland.number} ({farmland.id}) is already owned.")
            raise ValueError(f"Farmland {farmland.number} is already owned.")

        self.farmland_repository.update(farmland, owned=True)

    def sell_farmland(self, farmland: Farmland) -> None:
        """
        Sell a farmland, marking it as not owned.
        :param farmland: the farmland to sell.
        :raises: ValueError if the farmland is not owned.
        """
        if not farmland.owned:
            logger.info(f"Farmland: {farmland.number} ({farmland.id}) is not owned.")
            raise ValueError(f"Farmland {farmland.number} is not owned.")

        self.farmland_repository.update(farmland, owned=False)

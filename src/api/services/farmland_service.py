"""
Farmland Service Module for managing farmlands owned (or ownable) by a farm.
"""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from src.api.constants import FarmlandType
from src.api.core.db.models.farmlands import Farmland
from src.api.core.db.models.farms import Farm
from src.api.core.logger import logger
from src.api.core.repositories import (
    FarmlandRepository,
    SeasonFarmlandRepository,
    TaskRepository,
)
from src.api.core.schema.farmlands import (
    BaseGameFarmlandStateModel,
    FarmlandResponse,
    FarmlandsResponse,
    FarmlandUpdate,
)
from src.api.core.schema.seasons import FarmlandHistoryEntry
from src.api.services.geometry_service import fitted_zones, merged_outline
from src.api.services.season_service import SeasonService


class FarmlandService:
    """
    Farmland Service class for farmland CRUD methods and any additional logic relating to farmlands.
    """

    def __init__(self, db: AsyncSession):
        self.farmland_repository = FarmlandRepository(db)
        self.season_farmland_repository = SeasonFarmlandRepository(db)
        self.task_repository = TaskRepository(db)
        self.season_service = SeasonService(db)

    async def get_farmland_by_number(self, number: int, farm_id: UUID) -> Farmland:
        """
        Get a farmland from the database by its number and raise an error if it doesn't exist.
        :param farm_id: the id of the farm that requested the farmland
        :param number: the number of the farmland to retrieve.
        :return: the farmland if it exists.
        """
        farmland = await self.farmland_repository.get_farmland_by_number(number, farm_id)

        if not farmland:
            logger.info("[Farm: %s] farmland '%s' not found.", farm_id, number)
            raise ValueError("Farmland not found")

        return farmland

    async def get_all_farmlands(
        self,
        current_farm: Farm,
        owned: bool | None = None,
        farmland_type: FarmlandType | None = None,
    ) -> dict:
        """
        Get all farmlands associated with a farm, optionally filtered by ownership or type.
        :param current_farm: the current farm to get farmlands from
        :param owned: filter to only owned (True) or unowned (False) farmlands.
        :param farmland_type: filter to only farmlands of this type.
        :return: a dict containing the filtered farmlands and the amount.
        """
        farmlands = await self.farmland_repository.get_all_for_farm(current_farm.id, owned=owned)

        if farmland_type is not None:
            farmlands = [farmland for farmland in farmlands if farmland.type == farmland_type]

        farmland_details = [self.get_farmland_details(farmland) for farmland in farmlands]
        return FarmlandsResponse(
            farmlands=farmland_details, count=len(farmland_details)
        ).model_dump(exclude_none=True)

    async def update_farmland(self, farmland: Farmland, farmland_update: FarmlandUpdate) -> None:
        """
        Update a farmland and its associated work-state with FarmlandUpdate data,
        adding or removing its season cards when an owned farmland's type changes.
        :param farmland: The farmland to update
        :param farmland_update: the farmland update request
        """
        logger.info(
            "Updating Farmland: %s (%s) with the following data: %s",
            farmland.number,
            farmland.id,
            farmland_update,
        )
        update_data = farmland_update.model_dump(exclude_unset=True)
        previous_type = farmland.type

        self.farmland_repository.update_obj(farmland, **update_data)

        if all((farmland.type != previous_type, farmland.owned, farmland.combined_into_id is None)):
            if farmland.is_field:
                await self.season_service.add_farmland_cards(farmland)
            else:
                await self.season_service.remove_unstarted_cards(farmland)

        await self.farmland_repository.save()

    async def purchase_farmland(self, farmland: Farmland) -> None:
        """
        Purchase a farmland and add it to the active and planned seasons.
        :param farmland: The farmland to purchase.
        :raises: ValueError if the farmland is already owned.
        """
        if farmland.owned:
            logger.info("Farmland: %s (%s) is already owned.", farmland.number, farmland.id)
            raise ValueError(f"Farmland {farmland.number} is already owned.")

        farmland.owned = True
        await self.season_service.add_farmland_cards(farmland)
        await self.farmland_repository.save()

    async def sell_farmland(self, farmland: Farmland) -> None:
        """
        Sell a farmland and remove its unstarted cards from the active and planned seasons.
        :param farmland: The farmland to sell.
        :raises: ValueError if the farmland is not owned, or is combined with other farmlands.
        """
        if not farmland.owned:
            logger.info("Farmland: %s (%s) is not owned.", farmland.number, farmland.id)
            raise ValueError(f"Farmland {farmland.number} is not owned.")

        if farmland.members or farmland.combined_into_id is not None:
            logger.info(
                "Farmland: %s (%s) is part of a combined field.", farmland.number, farmland.id
            )
            raise ValueError(
                f"Farmland {farmland.number} is combined with other farmlands. Uncombine first."
            )

        farmland.owned = False
        await self.season_service.remove_unstarted_cards(farmland)
        await self.farmland_repository.save()

    async def combine_farmlands(
        self, main_farmland: Farmland, farmland_numbers: list[int]
    ) -> Farmland:
        """
        Merge farmland plots into one, transferring any tasks to the main plot.

        :param main_farmland: (Farmland) the farmland the others are combined into.
        :param farmland_numbers: (list[int]) the numbers of the farmlands to combine in.
        :return: (Farmland) the updated main farmland.
        """
        if not main_farmland.owned:
            raise ValueError(f"Farmland {main_farmland.number} is not owned.")

        if main_farmland.combined_into_id is not None:
            raise ValueError(
                f"Farmland {main_farmland.number} is itself a member of a combined field."
            )

        members = await self._resolve_combine_members(main_farmland, farmland_numbers)

        self.farmland_repository.combine(main_farmland, members)
        await self.task_repository.move_to_farmland(
            [member.id for member in members], main_farmland.id
        )
        await self.season_service.remove_farmland_cards(members)
        await self.farmland_repository.save()

        return main_farmland

    async def uncombine_farmlands(
        self, main_farmland: Farmland, farmland_numbers: list[int] | None
    ) -> Farmland:
        """
        Uncombine farmlands from a main farmland: fresh empty cards are
        created for the freed farmlands in the active and planned seasons.
        Tasks stay on the main farmland.

        :param main_farmland: (Farmland) the main farmland to release members from.
        :param farmland_numbers: (list[int] | None) the numbers of the members to
            release, or None/empty to split the whole group.
        :return: (Farmland) the updated main farmland.
        :raises: ValueError if the main farmland has no members, or a listed
            number isn't a member of this group.
        """
        if not main_farmland.members:
            raise ValueError(f"Farmland {main_farmland.number} has no combined farmlands.")

        members_to_release = self._resolve_uncombine_members(main_farmland, farmland_numbers)
        self.farmland_repository.uncombine(main_farmland, members_to_release)

        for member in members_to_release:
            await self.season_service.add_farmland_cards(member)

        await self.farmland_repository.save()

        return main_farmland

    async def get_history(self, farmland: Farmland) -> list[FarmlandHistoryEntry]:
        """
        Get farmland's crop history: its cards across every season, newest first.
        :param farmland: The farmland to get history for.
        :return: A list of history entries.
        """
        cards = await self.season_farmland_repository.get_all_for_farmland(farmland.id)
        cards = sorted(cards, key=lambda card: card.season.number, reverse=True)

        return [
            FarmlandHistoryEntry(
                season_number=card.season.number,
                season_status=card.season.status,
                crop=card.crop.fruit_type if card.crop else None,
                cover_crop=card.cover_crop.fruit_type if card.cover_crop else None,
                fallow=card.fallow,
                harvested_at=card.harvested_at,
            )
            for card in cards
        ]

    async def _resolve_combine_members(
        self, main_farmland: Farmland, farmland_numbers: list[int]
    ) -> list[Farmland]:
        """
        Resolve and validate the farmland numbers to combine into a main farmland.

        :param main_farmland: (Farmland) the farmland the others are combined into.
        :param farmland_numbers: (list[int]) the numbers of the farmlands to combine in.
        :return: (list[Farmland]) the deduplicated, validated member farmlands.
        """
        numbers = set(farmland_numbers)

        if main_farmland.number in numbers:
            raise ValueError(f"Farmland {main_farmland.number} can't be combined into itself.")

        members = await self.farmland_repository.get_by_numbers(main_farmland.farm_id, numbers)

        missing = numbers - {member.number for member in members}
        if missing:
            raise LookupError(f"Farmland(s) {sorted(missing)} not found.")

        blocked = [member.number for member in members if not member.can_join_combined_field]
        if blocked:
            raise ValueError(
                f"Farmland(s) {blocked} can't be combined: each must be owned and "
                "not already part of a combined field."
            )

        return members

    @staticmethod
    def get_farmland_details(farmland: Farmland) -> FarmlandResponse:
        """
        Get the details of a farmland and its associated work-state relationship
        (base game or precision farming).
        :param farmland: The farmland to get details about
        :return: a FarmlandResponse object containing all the details.
        """
        field_soil_zones = farmland.field_soil_zones
        field_outline = None
        if farmland.members:
            field_outline = merged_outline(
                [
                    group_farmland.coordinates
                    for group_farmland in [farmland, *farmland.members]
                    if group_farmland.coordinates
                ]
            )

        if field_soil_zones:
            boundary = field_outline if farmland.members else [farmland.coordinates or []]
            field_soil_zones = fitted_zones(field_soil_zones, boundary or [])

        farmland_data = FarmlandResponse(
            **farmland.to_dict(),
            combined_into_number=farmland.combined_into.number if farmland.combined_into else None,
            member_numbers=sorted(member.number for member in farmland.members),
            field_size_ha=farmland.field_size_ha,
            field_soil_types=farmland.field_soil_types,
            field_soil_zones=field_soil_zones,
            field_outline=field_outline,
        )

        if farmland.base_game_state:
            farmland_data.set_base_state(
                BaseGameFarmlandStateModel(**farmland.base_game_state.to_dict())
            )

        return farmland_data

    @staticmethod
    def _resolve_uncombine_members(
        main_farmland: Farmland, farmland_numbers: list[int] | None
    ) -> list[Farmland]:
        """
        Resolve and validate the farmland numbers to release from a main farmland group.

        :param main_farmland: (Farmland) the main farmland to release members from.
        :param farmland_numbers: (list[int] | None) the numbers of the members to release.
        :return: (list[Farmland]) the member farmlands to release.
        :raises: ValueError if a listed number isn't a member of this group.
        """
        if not farmland_numbers:
            return list(main_farmland.members)

        numbers = set(farmland_numbers)
        members = [member for member in main_farmland.members if member.number in numbers]

        unknown = numbers - {member.number for member in members}
        if unknown:
            raise ValueError(
                f"Farmland(s) {sorted(unknown)} are not members of farmland "
                f"{main_farmland.number}'s combined field."
            )

        return members

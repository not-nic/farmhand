"""
Farmland Service Module for managing farmlands owned (or ownable) by a farm.
"""

from uuid import UUID

from sqlalchemy.orm import Session

from src.api.core.db.models.farmlands import Farmland
from src.api.core.db.models.farms import Farm
from src.api.core.db.models.seasons import Season, SeasonFarmland
from src.api.core.logger import logger
from src.api.core.repositories import (
    FarmlandRepository,
    SeasonFarmlandRepository,
    SeasonRepository,
    TaskRepository,
)
from src.api.core.schema.farmlands import (
    BaseGameFarmlandStateModel,
    FarmlandResponse,
    FarmlandsResponse,
    FarmlandUpdate,
    PrecisionFarmlandStateModel,
)
from src.api.core.schema.seasons import FarmlandHistoryEntry
from src.api.services.geometry import merged_outline


class FarmlandService:
    """
    Farmland Service class for farmland CRUD methods and any additional logic relating to farmlands.
    """

    def __init__(self, db: Session):
        self.db = db
        self.farmland_repository = FarmlandRepository(self.db)
        self.season_repository = SeasonRepository(self.db)
        self.season_farmland_repository = SeasonFarmlandRepository(self.db)
        self.task_repository = TaskRepository(self.db)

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
        field_outline = None
        if farmland.members:
            field_outline = merged_outline(
                [
                    group_farmland.coordinates
                    for group_farmland in [farmland, *farmland.members]
                    if group_farmland.coordinates
                ]
            )

        farmland_data = FarmlandResponse(
            **farmland.to_dict(),
            combined_into_number=farmland.combined_into.number if farmland.combined_into else None,
            member_numbers=sorted(member.number for member in farmland.members),
            field_size_ha=farmland.field_size_ha,
            field_soil_types=farmland.field_soil_types,
            field_outline=field_outline,
        )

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
        Purchase a farmland and add it to the active and planned seasons.
        :param farmland: the farmland to purchase.
        :raises: ValueError if the farmland is already owned.
        """
        if farmland.owned:
            logger.info(f"Farmland: {farmland.number} ({farmland.id}) is already owned.")
            raise ValueError(f"Farmland {farmland.number} is already owned.")

        self.farmland_repository.update(farmland, owned=True)
        self._create_missing_cards(farmland)

    def sell_farmland(self, farmland: Farmland) -> None:
        """
        Sell a farmland and remove its unstarted cards from the active and planned seasons.
        :param farmland: the farmland to sell.
        :raises: ValueError if the farmland is not owned, or is combined with other farmlands.
        """
        if not farmland.owned:
            logger.info(f"Farmland: {farmland.number} ({farmland.id}) is not owned.")
            raise ValueError(f"Farmland {farmland.number} is not owned.")

        if farmland.members or farmland.combined_into_id is not None:
            logger.info(f"Farmland: {farmland.number} ({farmland.id}) is part of a combined field.")
            raise ValueError(
                f"Farmland {farmland.number} is combined with other farmlands. Uncombine first."
            )

        self.farmland_repository.update(farmland, owned=False)
        self._delete_unstarted_cards(farmland)

    def combine_farmlands(self, main_farmland: Farmland, farmland_numbers: list[int]) -> Farmland:
        """
        Combine farmlands into a main farmland: their tasks are relinked onto
        the main farmland and their active/planned season cards are deleted,
        all in a single transaction.
        :param main_farmland: the farmland the others are combined into.
        :param farmland_numbers: the numbers of the farmlands to combine in.
        :return: the updated main farmland.
        :raises: LookupError if a listed farmland number doesn't exist.
        :raises: ValueError if the main farmland isn't owned or is itself a
            member, a listed farmland is unowned, already a member, or is a
            main farmland with members, or the list includes the main farmland.
        """
        if not main_farmland.owned:
            raise ValueError(f"Farmland {main_farmland.number} is not owned.")

        if main_farmland.combined_into_id is not None:
            raise ValueError(
                f"Farmland {main_farmland.number} is itself a member of a combined field."
            )

        members = self._resolve_combine_members(main_farmland, farmland_numbers)

        for member in members:
            member.combined_into = main_farmland

            for task in self.task_repository.get_all_for_farmland(member.id):
                task.farmland_id = main_farmland.id

            for season in self._active_and_planned_seasons(member.farm_id):
                card = self.season_farmland_repository.get_by_season_and_farmland(
                    season.id, member.id
                )
                if card is not None:
                    self.db.delete(card)

        self.db.commit()
        self.db.refresh(main_farmland)
        return main_farmland

    def uncombine_farmlands(
        self, main_farmland: Farmland, farmland_numbers: list[int] | None
    ) -> Farmland:
        """
        Uncombine farmlands from a main farmland: fresh empty cards are
        created for the freed farmlands in the active and planned seasons.
        Tasks stay on the main farmland.
        :param main_farmland: the main farmland to release members from.
        :param farmland_numbers: the numbers of the members to release, or
            None/empty to split the whole group.
        :return: the updated main farmland.
        :raises: ValueError if the main farmland has no members, or a listed
            number isn't a member of this group.
        """
        if not main_farmland.members:
            raise ValueError(f"Farmland {main_farmland.number} has no combined farmlands.")

        members_to_release = self._resolve_uncombine_members(main_farmland, farmland_numbers)

        for member in members_to_release:
            member.combined_into = None

        self.db.commit()

        for member in members_to_release:
            self.db.refresh(member)
            self._create_missing_cards(member)

        self.db.refresh(main_farmland)
        return main_farmland

    def _resolve_combine_members(
        self, main_farmland: Farmland, farmland_numbers: list[int]
    ) -> list[Farmland]:
        """
        Resolve and validate the farmland numbers to combine into a main farmland.
        :param main_farmland: the farmland the others are combined into.
        :param farmland_numbers: the numbers of the farmlands to combine in.
        :return: the de-duplicated, validated member farmlands.
        :raises: LookupError if a farmland number doesn't exist.
        :raises: ValueError on any invalid combination.
        """
        unique_numbers = sorted(set(farmland_numbers))

        if main_farmland.number in unique_numbers:
            raise ValueError(f"Farmland {main_farmland.number} can't be combined into itself.")

        members = []
        for number in unique_numbers:
            member = self.farmland_repository.get_farmland_by_number(number, main_farmland.farm_id)
            if member is None:
                raise LookupError(f"Farmland {number} not found.")

            if not member.owned:
                raise ValueError(f"Farmland {number} is not owned.")

            if member.combined_into_id is not None:
                raise ValueError(f"Farmland {number} is already a member of a combined field.")

            if member.members:
                raise ValueError(f"Farmland {number} is a main farmland with its own members.")

            members.append(member)

        return members

    @staticmethod
    def _resolve_uncombine_members(
        main_farmland: Farmland, farmland_numbers: list[int] | None
    ) -> list[Farmland]:
        """
        Resolve and validate the farmland numbers to release from a main farmland's group.
        :param main_farmland: the main farmland to release members from.
        :param farmland_numbers: the numbers of the members to release, or
            None/empty to release the whole group.
        :return: the member farmlands to release.
        :raises: ValueError if a listed number isn't a member of this group.
        """
        if not farmland_numbers:
            return list(main_farmland.members)

        members_by_number = {member.number: member for member in main_farmland.members}
        unknown_numbers = sorted(
            {number for number in farmland_numbers if number not in members_by_number}
        )

        if unknown_numbers:
            raise ValueError(
                f"Farmland(s) {unknown_numbers} are not members of farmland "
                f"{main_farmland.number}'s combined field."
            )

        return [members_by_number[number] for number in set(farmland_numbers)]

    def get_history(self, farmland: Farmland) -> list[FarmlandHistoryEntry]:
        """
        Get a farmland's crop history: its cards across every season, newest first.
        :param farmland: the farmland to get history for.
        :return: a list of history entries.
        """
        cards = self.season_farmland_repository.get_all_for_farmland(farmland.id)
        cards = sorted(cards, key=lambda card: card.season.number, reverse=True)

        return [
            FarmlandHistoryEntry(
                season_number=card.season.number,
                season_status=card.season.status,
                crop=card.crop.type if card.crop else None,
                cover_crop=card.cover_crop,
                harvested_at=card.harvested_at,
            )
            for card in cards
        ]

    def _create_missing_cards(self, farmland: Farmland) -> None:
        """
        Create a card for a farmland in its farm's active season, and in its
        planned season if one exists, unless a card already exists there.
        :param farmland: the (now owned) farmland.
        """
        for season in self._active_and_planned_seasons(farmland.farm_id):
            if (
                self.season_farmland_repository.get_by_season_and_farmland(season.id, farmland.id)
                is None
            ):
                self.season_farmland_repository.create(season_id=season.id, farmland_id=farmland.id)

    def _delete_unstarted_cards(self, farmland: Farmland) -> None:
        """
        Delete a farmland's cards in its active and planned seasons, but only
        the ones that are still untouched (no recorded progress).
        :param farmland: the (now unowned) farmland.
        """
        for season in self._active_and_planned_seasons(farmland.farm_id):
            card = self.season_farmland_repository.get_by_season_and_farmland(
                season.id, farmland.id
            )
            if card is not None and self._card_is_untouched(card):
                self.season_farmland_repository.delete(card)

    @staticmethod
    def _card_is_untouched(card: SeasonFarmland) -> bool:
        """
        Whether a season farmland card has no recorded progress, i.e. it's
        safe to delete rather than keep as history.
        :param card: the card to check.
        :return: (bool) whether the card is untouched.
        """
        return (
            card.crop_id is None
            and card.cover_crop is None
            and not card.limed
            and not card.slurry
            and not card.manure
            and not card.plowed
            and not card.needs_plowing
            and not card.notes
            and card.harvested_at is None
        )

    def _active_and_planned_seasons(self, farm_id: UUID) -> list[Season]:
        """
        Get the farm's active and planned seasons, omitting whichever don't exist.
        :param farm_id: the id of the farm.
        :return: a list of 0, 1 or 2 seasons.
        """
        seasons = [
            self.season_repository.get_active(farm_id),
            self.season_repository.get_planned(farm_id),
        ]
        return [season for season in seasons if season is not None]

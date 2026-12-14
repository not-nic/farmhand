"""
Farmland Repository containing farmland database interactions.
see: base_repository.py to see the base repository to inherit from.
"""

from uuid import UUID

from sqlalchemy import and_, select
from sqlalchemy.orm import Session, selectinload

from src.api.constants import FarmTypes
from src.api.core.db.models.farmlands import BaseGameFarmlandState, Farmland, PrecisionFarmlandState
from src.api.core.repositories import Repository
from src.api.core.schema.maps.maps import MapFarmlandModel


class FarmlandRepository(Repository[Farmland]):
    """
    Farmland Repository for interacting with the DB and making queries.
    """

    def __init__(self, db: Session):
        super().__init__(db, Farmland)

    def get_farmland_by_number(self, number: int, farm_id: UUID) -> Farmland | None:
        """
        Get a farmland from a farm by its farmland number.
        :param number: The number of the farmland.
        :param farm_id: The id of the farm.
        :return: (Farmland) the requested farmland if it exists, else None.
        """
        stmt = (
            select(Farmland)
            .where(and_(Farmland.number == number, Farmland.farm_id == farm_id))
            .options(selectinload(Farmland.members), selectinload(Farmland.combined_into))
        )
        return self.db.execute(stmt).scalars().first()

    def get_by_numbers(self, farm_id: UUID, numbers: set[int]) -> list[Farmland]:
        """
        Get a farm's farmlands matching any of the given numbers.
        :param farm_id: (UUID) the id of the farm.
        :param numbers: (set[int]) the farmland numbers to fetch.
        :return: (list[Farmland]) the matching farmlands, ordered by number.
        """
        stmt = (
            select(Farmland)
            .where(and_(Farmland.number.in_(numbers), Farmland.farm_id == farm_id))
            .options(selectinload(Farmland.members), selectinload(Farmland.combined_into))
            .order_by(Farmland.number)
        )
        return list(self.db.execute(stmt).scalars().all())

    def get_all_for_farm(self, farm_id: UUID, owned: bool | None = None) -> list[Farmland]:
        """
        Get all farmlands for a farm, optionally filtered by ownership. Eager
        loads 'members' and 'combined_into' to avoid N+1 queries when listing.
        :param farm_id: The id of the farm.
        :param owned: Filter to only owned (True) or unowned (False) farmlands.
        :return: A list of matching farmlands, ordered by number.
        """
        stmt = (
            select(Farmland)
            .where(Farmland.farm_id == farm_id)
            .options(selectinload(Farmland.members), selectinload(Farmland.combined_into))
            .order_by(Farmland.number)
        )

        if owned is not None:
            stmt = stmt.where(Farmland.owned == owned)

        return list(self.db.execute(stmt).scalars().all())

    def update_obj(self, farmland: Farmland, **kwargs) -> Farmland:
        """
        Update the details of a farmland and any associated state relationship
        such as base_game_state or precision_state, without committing.
        :param farmland: The farmland instance to update.
        :param kwargs: Parameters to update, e.g. {name: "Top Fields"}.
        :return: The updated farmland object.
        """
        base_state_values = ["fertilized", "limed"]
        precision_state_values = ["nitrogen_level", "ph_level"]

        for key, value in kwargs.items():
            if hasattr(farmland, key):
                setattr(farmland, key, value)

        if farmland.base_game_state:
            base_state_kwargs = {key: kwargs[key] for key in base_state_values if key in kwargs}
            if base_state_kwargs:
                self._set_fields(farmland.base_game_state, **base_state_kwargs)

        if farmland.precision_state:
            precision_state_kwargs = {
                key: kwargs[key] for key in precision_state_values if key in kwargs
            }
            if precision_state_kwargs:
                self._set_fields(farmland.precision_state, **precision_state_kwargs)

        return farmland

    def create_from_map(
        self, farm_id: UUID, farm_type: FarmTypes, farmlands: list[MapFarmlandModel]
    ) -> list[Farmland]:
        """
        Create a farm's farmlands (and their work-state subrows) from its map,
        without committing.

        :param farm_id: The id of the farm the farmlands belong to.
        :param farm_type: The type of farm, used to decide which state subrow to create.
        :param farmlands: The data-api farmlands to copy.
        :return: The newly created farmland objects.
        """
        created: list[Farmland] = []

        for map_farmland in farmlands:
            farmland = Farmland(
                farm_id=farm_id, owned=map_farmland.starting, **map_farmland.model_dump()
            )
            self.db.add(farmland)
            created.append(farmland)

        self.db.flush()

        for farmland in created:
            if farm_type == FarmTypes.BASE:
                self.db.add(BaseGameFarmlandState(id=farmland.id))
            elif farm_type == FarmTypes.PRECISION_FARMING:
                self.db.add(PrecisionFarmlandState(id=farmland.id))

        self.db.flush()

        return created

    @staticmethod
    def combine(main_farmland: Farmland, members: list[Farmland]) -> Farmland:
        """
        Link member farmlands to a main farmland, without committing.

        :param main_farmland: (Farmland) the farmland the members are combined into.
        :param members: (list[Farmland]) the farmlands to combine in.
        :return: (Farmland) the main farmland.
        """
        for member in members:
            member.combined_into = main_farmland

        return main_farmland

    @staticmethod
    def uncombine(main_farmland: Farmland, members: list[Farmland]) -> Farmland:
        """
        Release member farmlands from a main farmland, without committing.

        :param main_farmland: (Farmland) the main farmland to release members from.
        :param members: (list[Farmland]) the member farmlands to release.
        :return: (Farmland) the main farmland.
        """
        for member in members:
            member.combined_into = None

        return main_farmland

    @staticmethod
    def _set_fields(obj: object, **kwargs) -> None:
        """
        Set fields on an already-fetched object, without committing.
        :param obj: (object) the model instance to update.
        :param kwargs: fields to set, e.g. {limed: True}.
        """
        for key, value in kwargs.items():
            setattr(obj, key, value)

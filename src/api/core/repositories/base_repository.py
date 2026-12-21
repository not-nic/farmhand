"""
Python module containing farmhand repositories.

Farmhand follows the repository pattern, and each database model should
inherit from a repository, and if any custom database logic is required

E.g. getting all fields that share the same crop, it should be written
as a method within its own <model_name>Repository.
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import DeclarativeBase


class Repository[T: DeclarativeBase]:
    """
    Base Repository class for generic CRUD database operations.
    """

    def __init__(self, db: AsyncSession, model: type[T]):
        self.db = db
        self.model = model

    async def all(self) -> list[T]:
        """
        get all items from DB using inherited class.
        :return: all items in a specific database table.
        """
        return list((await self.db.execute(select(self.model))).scalars().all())

    async def add(self, obj: T) -> T:
        """
        Add an object to the session and flush, without committing.

        :param obj: (T) the object to add.
        :return: (T) the added object, with its generated id populated.
        """
        self.db.add(obj)
        await self.db.flush()
        return obj

    async def create(self, **kwargs) -> T:
        """
        Create an object in the specified DB table
        :param kwargs: parameters to update, i.e. Model.update(id, value_1="some-id")
        :return: the created object
        """
        db_obj = self.model(**kwargs)
        self.db.add(db_obj)
        await self.db.commit()
        await self.db.refresh(db_obj)
        return db_obj

    async def get_by_id(self, id: UUID | int | None) -> T | None:
        """
        Get a single record from DB by its ID.
        :param id: id of the item to get
        :return: a single record from the database matching the associated id.
        """
        return await self.db.get(self.model, id)

    async def delete(self, obj: T) -> None:
        """
        Delete an already-fetched object directly.
        :param obj: The model instance to delete.
        """
        await self.db.delete(obj)
        await self.db.commit()

    async def update(self, obj: T, **kwargs) -> T:
        """
        Update an already-fetched object directly.
        :param obj: The model instance to update.
        :param kwargs: Fields to update, e.g. update_obj(farm, name="new name")
        :return: the updated object
        """
        for key, value in kwargs.items():
            setattr(obj, key, value)
        await self.db.commit()
        await self.db.refresh(obj)
        return obj

    async def refresh(self, obj: T, attribute_names: list[str] | None = None) -> T:
        """
        Reload an object so its relationships include rows added or removed by foreign key.

        :param obj: (T) the model instance to reload
        :param attribute_names: (list[str] | None) attributes to reload, or None for all of them
        :return: (T) the reloaded object
        """
        await self.db.refresh(obj, attribute_names)
        return obj

    async def save(self) -> None:
        """
        Commit the current session, so a service can commit several
        repository operations together, once, at the end of a write.
        """
        await self.db.commit()

    @staticmethod
    def to_dict(obj: DeclarativeBase) -> dict:
        """
        Return a dictionary representation of the object.
        :return: dict with column names as keys and their values.
        """
        return {column.name: getattr(obj, column.name) for column in obj.__table__.columns}

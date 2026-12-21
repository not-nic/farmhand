"""
Python module for initialising the database instance used in the Farmhand API.
"""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from src.api.core.config import settings


def _make_engine(url: str) -> AsyncEngine:
    return create_async_engine(url, pool_size=10, max_overflow=20)


def _make_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


engine: AsyncEngine = _make_engine(str(settings.DATABASE_URL))
SessionLocal: async_sessionmaker[AsyncSession] = _make_session_factory(engine)


async def get_db() -> AsyncGenerator[AsyncSession]:
    """FastAPI dependency that provides a database session."""
    async with SessionLocal() as session:
        yield session


@asynccontextmanager
async def db_session() -> AsyncGenerator[AsyncSession]:
    """Context manager for use outside of FastAPI DI (scripts, CLI, etc.)."""
    async with SessionLocal() as session:
        yield session

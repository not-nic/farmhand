"""
Module for the FastAPI routes and the routers
each set of routes should be appended too.
"""

from fastapi import APIRouter

from src.api.routes import (
    auth_routes,
    board_routes,
    crop_routes,
    farm_routes,
    farmland_routes,
    map_routes,
    planning_routes,
    season_routes,
    tasks_routes,
    user_routes,
)

api_router = APIRouter()
api_router.include_router(auth_routes.router)
api_router.include_router(user_routes.router)
api_router.include_router(farmland_routes.router)
api_router.include_router(season_routes.router)
api_router.include_router(planning_routes.router)
api_router.include_router(board_routes.router)
api_router.include_router(tasks_routes.router)
api_router.include_router(farm_routes.router)
api_router.include_router(crop_routes.router)
api_router.include_router(map_routes.router)

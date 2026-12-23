"""
Entrypoint for starting the application.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from src.api.core.config import settings
from src.api.core.logger import logger
from src.api.fixtures.fixtures import Fixtures
from src.api.routes import api_router
from src.api.utils import format_pydantic_errors


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Functions that can be run on the startup and teardown
    of an application.
    :param app: the FastAPI application instance
    """
    await Fixtures.create_service_user()
    yield  # Continue running the app


app = FastAPI(title=f"{settings.PROJECT_NAME}-{settings.VERSION}", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)
app.include_router(api_router, prefix=settings.API_V1_STR)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    """
    Exception handler for pydantic validation errors to return a standard format:
        '{"detail": "error message"}'
    :param request: FastAPI Request object
    :param exc: the pydantic validation error
    :return: a new JSON response of a formatted pydantic error.
    """
    error = format_pydantic_errors(exc)
    logger.warning("Error validating pydantic model: %s", error["detail"])
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, content=jsonable_encoder(error)
    )

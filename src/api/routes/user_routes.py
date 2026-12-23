"""
API Routes for User Management.

This module defines the API routes for managing user-related actions.
It allows fetching the current logged-in user's information and creating new users.

Routes:
    - GET /users/me: Get the information of the current logged-in user.
    - POST /users: Create a new user with a username, email, and password.

Dependencies:
    - CurrentUser: Fetches the current authenticated user.
"""

from fastapi import APIRouter, Depends, HTTPException, status

from src.api.core.dependencies import CurrentUser, SessionDep, is_service_user
from src.api.core.repositories import UserRepository
from src.api.core.schema.users import UserCreate, UserCreatedResponse, UserResponse
from src.api.core.security import Security

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me")
async def get_user_info(current_user: CurrentUser) -> UserResponse:
    """
    Get the information of a current logged-in user.
    :param current_user: current user dependency
    :return: (UserResponse) the current user's details
    """
    return UserResponse(
        email=current_user.email_address,
        username=current_user.username,
        name=current_user.name,
        avatar_url=current_user.avatar_url,
        created_at=current_user.created_at,
    )


@router.post("", status_code=status.HTTP_201_CREATED, dependencies=[Depends(is_service_user)])
async def create_user(user_create: UserCreate, db: SessionDep) -> UserCreatedResponse:
    """
    Create a new user in the service
    :param user_create: create user pydantic model
    :param db: database session dependency
    :return: (UserCreatedResponse) message confirming the account was created.
    """
    user_repository = UserRepository(db)

    if await user_repository.get_password_user(user_create.username):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Username already taken"
        )

    user_create.password = Security.get_password_hash(user_create.password)
    await user_repository.create(**user_create.model_dump())

    return UserCreatedResponse(message="Account created successfully")

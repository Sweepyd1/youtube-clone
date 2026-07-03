from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from core.auth import create_access_token, create_refresh_token
from core.dependencies import get_current_user, get_user_service
from database.postgres.models import User
from schemas.user import (
    UserLogin,
    UserProfileResponse,
    UserRegister,
    UserResponse,
)
from services.user import UserService

router = APIRouter(prefix="/user", tags=["пользователи"])



def set_auth_cookies(response: Response, access_token: str, refresh_token: str) -> None:
    """Устанавливает cookies с токенами."""
    response.set_cookie(
        key="access_token",
        value=access_token,
        httponly=True,
        secure=False,  
        samesite="lax",
        max_age=60 * 60 * 24,  
    )
    response.set_cookie(
        key="refresh_token",
        value=refresh_token,
        httponly=True,
        secure=False,
        samesite="lax",
        max_age=60 * 60 * 24 * 30,  
    )


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Регистрация нового пользователя",
)
async def register(
    data: UserRegister,
    response: Response,
    user_service: UserService = Depends(get_user_service),
):
    """
    Создаёт нового пользователя и автоматически логинит.
    """
    try:
        user = await user_service.register_user(data)

        access_token = create_access_token(user.id)
        refresh_token = create_refresh_token(user.id)

        set_auth_cookies(response, access_token, refresh_token)

        return user

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )


@router.post(
    "/login",
    response_model=UserResponse,
    summary="Вход в систему",
)
async def login(
    data: UserLogin,
    response: Response,
    user_service: UserService = Depends(get_user_service),
):
    """
    Проверяет email/password и устанавливает cookies с токенами.
    """
    try:
        user = await user_service.authenticate_user(data.email, data.password)

        access_token = create_access_token(user.id)
        refresh_token = create_refresh_token(user.id)

        set_auth_cookies(response, access_token, refresh_token)

        return user

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(e),
        )



@router.get(
    "/me",
    response_model=UserProfileResponse,
    summary="Получить данные текущего пользователя",
)
async def get_me(
    current_user: User = Depends(get_current_user),
):
    """
    Возвращает полный профиль текущего пользователя.
    Токен читается из cookies.
    """
    return current_user



@router.patch(
    "/me",
    response_model=UserResponse,
    summary="Обновить профиль",
)
async def update_profile(
    display_name: str | None = None,
    bio: str | None = None,
    current_user: User = Depends(get_current_user),
    user_service: UserService = Depends(get_user_service),
):
    """
    Обновляет данные текущего пользователя.
    """
    return await user_service.update_user_profile(
        current_user, display_name, bio
    )



@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Выход из системы",
)
async def logout(
    response: Response,
    current_user: User = Depends(get_current_user),
):
    """
    Очищает cookies с токенами.
    """
    response.delete_cookie("access_token")
    response.delete_cookie("refresh_token")
    return None



@router.post(
    "/refresh",
    response_model=UserResponse,
    summary="Обновить access token",
)
async def refresh_token(
    request: Request,
    response: Response,
    user_service: UserService = Depends(get_user_service),
):

    refresh_token = request.cookies.get("refresh_token")
    if refresh_token is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token not found",
        )

    try:
        user = await user_service.refresh_access_token(refresh_token)

        new_access_token = create_access_token(user.id)
        new_refresh_token = create_refresh_token(user.id)

        set_auth_cookies(response, new_access_token, new_refresh_token)

        return user

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(e),
        )
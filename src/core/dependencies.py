from collections.abc import AsyncIterator
from functools import lru_cache

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from core.auth import get_user_id_from_token
from database.postgres.db_manager import db_manager
from database.postgres.models import User
from repo.user import UserRepository
from services.s3 import S3Service
from services.user import UserService


async def get_db_session() -> AsyncIterator[AsyncSession]:
    async with db_manager.get_session() as session:
        yield session

def get_token_from_cookies(request: Request) -> str | None:
    """Извлекает access_token из cookies."""
    return request.cookies.get("access_token")

@lru_cache(maxsize=1)
def get_s3_service() -> S3Service:
    """
    Singleton через lru_cache — клиент MinIO тред-сейф,
    создавать его на каждый запрос нет смысла.
    """
    return S3Service(
        endpoint="localhost:9000",         
        access_key="minioadmin",
        secret_key="minioadmin",
        bucket="videos",
        secure=False,
    )

S3ServiceDep = Depends(get_s3_service)

def get_user_repository(session: AsyncSession = Depends(get_db_session)) -> UserRepository:
    return UserRepository(session)

def get_user_service(repo:UserRepository = Depends(get_user_repository)) -> UserService:
    return UserService(repo=repo)

async def get_current_user(
    request: Request,
    user_repo: UserRepository = Depends(get_user_repository),
) -> User:
    """
    Извлекает пользователя из JWT токена в cookies.
    """
    token = get_token_from_cookies(request)
    
    if token is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
        )
    
    user_id = get_user_id_from_token(token)
    
    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
        )
    
    user = await user_repo.get(user_id)
    
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )
    
    if user.is_deleted or user.is_banned:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is banned or deleted",
        )
    
    return user

async def require_admin(
    current_user: User = Depends(get_current_user),
) -> User:
    """Требует роль admin."""
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required",
        )
    return current_user
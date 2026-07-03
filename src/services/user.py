from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from core.auth import hash_password
from database.postgres.models import User
from repo.user import UserRepository
from schemas.user import UserRegister


class UserService:
    def __init__(self, repo: UserRepository):
        self.user_repo = repo

    async def register_user(self, data: UserRegister) -> User:
        """Регистрация нового пользователя."""
        # Проверяем уникальность email
        existing = await self.user_repo.get_by_email(data.email)
        if existing:
            raise ValueError("Email already registered")

        # Создаём пользователя
        new_user = User(
            email=data.email,
            hashed_password=hash_password(data.password),
            display_name=data.display_name,
        )

        return await self.user_repo.create(new_user)

    async def get_user_by_id(self, user_id: UUID) -> User | None:
        """Получить пользователя по ID."""
        return await self.user_repo.get_by_id(user_id)

    async def get_user_by_email(self, user_email: UUID) -> User | None:
        """Получить пользователя по email."""
        return await self.user_repo.get_by_email(user_email)
    async def update_user_profile(
        self,
        user: User,
        display_name: str | None = None,
        bio: str | None = None,
    ) -> User:
        """Обновить профиль пользователя."""
        if display_name is not None:
            user.display_name = display_name
        if bio is not None:
            user.bio = bio

        return await self.user_repo.update(user)
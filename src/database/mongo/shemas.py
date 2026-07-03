# app/database/mongo/schemas.py
from pydantic import BaseModel, Field
from datetime import datetime
from typing import Optional
from bson import ObjectId
from uuid import UUID


class CommentReply(BaseModel):
    """Вложенный ответ (Mongo позволяет неограниченную вложенность)."""

    id: str = Field(default_factory=lambda: str(ObjectId()))
    user_id: str  # UUID как строка (Mongo не умеет в PG UUID нативно)
    display_name: str
    avatar_url: Optional[str] = None
    text: str
    like_count: int = 0
    is_edited: bool = False
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    # Рекурсия: ответ на ответ
    replies: list["CommentReply"] = Field(default_factory=list)


class CommentDocument(BaseModel):
    """
    Корневой комментарий к видео.

    Почему Mongo:
    - Древовидная структура (ответ на ответ)
    - Read-heavy: обычно читаем всё дерево сразу
    - Гибкая схема: можно добавить "pinned", "highlighted" без миграций
    """

    _id: ObjectId = Field(default_factory=ObjectId)
    video_id: str
    user_id: str
    display_name: str
    avatar_url: Optional[str] = None

    text: str
    like_count: int = 0
    dislike_count: int = 0
    total_reply_count: int = 0

    is_pinned: bool = False
    is_edited: bool = False
    is_hidden: bool = False

    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    replies: list[CommentReply] = Field(default_factory=list)


# Позволяет рекурсивную вложенность
CommentReply.model_rebuild()


class VideoChapter(BaseModel):
    """Одна глава видео (timestamp + название)."""

    start_seconds: int
    title: str
    thumbnail_url: Optional[str] = None


class VideoChaptersDocument(BaseModel):
    """
    Главы видео хранятся в Mongo, потому что:
    - Это массив переменной длины (0-100 глав)
    - Не нужны JOIN-ы
    - Обновляется целиком (автор расставил главы → перезаписали документ)
    """

    video_id: str  # UUID из PG
    chapters: list[VideoChapter]
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class ModerationFlag(BaseModel):
    """Жалоба на видео или комментарий."""

    video_id: Optional[str] = None
    comment_id: Optional[str] = None  # Mongo ObjectId
    reporter_user_id: str
    reason: str  # "spam", "violence", "copyright", "other"
    description: Optional[str] = None
    status: str = "pending"  # pending, reviewed, dismissed
    reviewed_by: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)

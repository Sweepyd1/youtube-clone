from datetime import datetime
from typing import Optional, List
from uuid import UUID
from pydantic import BaseModel, Field


class VideoCreate(BaseModel):
    """Схема для создания видео."""
    title: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = Field(None, max_length=10000)
    tags: Optional[List[str]] = None
    category: Optional[str] = None
    visibility: str = "public"


class VideoUpdate(BaseModel):
    """Схема для обновления видео."""
    title: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = Field(None, max_length=10000)
    tags: Optional[List[str]] = None
    category: Optional[str] = None
    visibility: Optional[str] = None


class VideoResponse(BaseModel):
    """Ответ с данными видео."""
    id: UUID
    owner_id: UUID
    title: str
    description: Optional[str] = None
    tags: Optional[List[str]] = None
    category: Optional[str] = None
    thumbnail_url: Optional[str] = None
    duration_seconds: Optional[int] = None
    view_count: int
    like_count: int
    dislike_count: int
    comment_count: int
    status: str
    visibility: str
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True


class VideoWithUrlResponse(VideoResponse):
    """Ответ с URL для воспроизведения."""
    video_url: Optional[str] = None
    hls_url: Optional[str] = None


class LikeToggleRequest(BaseModel):
    """Запрос на лайк/дизлайк."""
    video_id: UUID
    reaction_type: str  # "like" или "dislike"


class WatchLaterRequest(BaseModel):
    """Запрос на добавление в «смотреть позже»."""
    video_id: UUID


class PlaylistCreate(BaseModel):
    """Создание плейлиста."""
    title: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    visibility: str = "public"


class PlaylistAddVideo(BaseModel):
    """Добавление видео в плейлист."""
    video_id: UUID
    position: Optional[int] = None


class SubscriptionResponse(BaseModel):
    """Информация о подписке."""
    id: UUID
    subscriber_id: UUID
    channel_owner_id: UUID
    notification_level: str
    subscribed_at: datetime

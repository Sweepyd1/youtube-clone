from datetime import datetime
from typing import Optional, List
from uuid import UUID
from pydantic import BaseModel, Field


class CommentReplyCreate(BaseModel):
    """Создание ответа на комментарий."""
    text: str = Field(..., min_length=1, max_length=5000)


class CommentCreate(BaseModel):
    """Создание комментария."""
    video_id: UUID
    text: str = Field(..., min_length=1, max_length=5000)
    parent_comment_id: Optional[str] = None  # ObjectId для вложенных ответов


class CommentUpdate(BaseModel):
    """Обновление комментария."""
    text: str = Field(..., min_length=1, max_length=5000)


class CommentReplyResponse(BaseModel):
    """Ответ с данными ответа на комментарий."""
    id: str
    user_id: str
    display_name: str
    avatar_url: Optional[str] = None
    text: str
    like_count: int = 0
    is_edited: bool = False
    created_at: datetime
    updated_at: datetime
    replies: List["CommentReplyResponse"] = []


class CommentResponse(BaseModel):
    """Ответ с данными комментария."""
    id: str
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
    created_at: datetime
    updated_at: datetime
    replies: List[CommentReplyResponse] = []


class CommentLikeRequest(BaseModel):
    """Запрос на лайк комментария."""
    comment_id: str
    action: str  # "like" или "dislike"


class ModerationFlagCreate(BaseModel):
    """Жалоба на контент."""
    video_id: Optional[UUID] = None
    comment_id: Optional[str] = None
    reason: str  # "spam", "violence", "copyright", "other"
    description: Optional[str] = None


# Обновляем forward reference
CommentReplyResponse.model_rebuild()

import uuid
from sqlalchemy import (
    String,
    Boolean,
    Integer,
    Text,
    Enum as PgEnum,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import UUID
from enum import Enum

import uuid
from datetime import datetime
from sqlalchemy import (
    String,
    Integer,
    BigInteger,
    Text,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    ARRAY,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import UUID

from app.base import Base
from app.database.postgres.mixins import TimestampMixin, SoftDeleteMixin


class UserRole(str, Enum):
    VIEWER = "viewer"
    CREATOR = "creator"
    MODERATOR = "moderator"
    ADMIN = "admin"


class User(Base, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    email: Mapped[str] = mapped_column(
        String(255), unique=True, nullable=False, index=True
    )
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str] = mapped_column(String(100), nullable=False)
    avatar_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    banner_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    bio: Mapped[str | None] = mapped_column(Text, nullable=True)
    role: Mapped[UserRole] = mapped_column(
        PgEnum(UserRole), default=UserRole.VIEWER, nullable=False
    )
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_banned: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    channel_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    channel_description: Mapped[str | None] = mapped_column(Text, nullable=True)

    videos: Mapped[list["Video"]] = relationship(
        back_populates="owner", lazy="selectin"
    )
    subscriptions_to: Mapped[list["Subscription"]] = relationship(
        foreign_keys="Subscription.subscriber_id", back_populates="subscriber"
    )
    subscribers_of: Mapped[list["Subscription"]] = relationship(
        foreign_keys="Subscription.channel_owner_id", back_populates="channel_owner"
    )
    playlists: Mapped[list["Playlist"]] = relationship(back_populates="owner")
    watch_later: Mapped[list["WatchLater"]] = relationship(back_populates="user")
    likes: Mapped[list["Like"]] = relationship(back_populates="user")
    notifications: Mapped[list["Notification"]] = relationship(back_populates="user")

    def __repr__(self) -> str:
        return f"<User {self.display_name} ({self.email})>"


class VideoStatus(str):
    UPLOADED = "uploaded"
    PROCESSING = "processing"
    PROCESSED = "processed"
    PUBLISHED = "published"
    PRIVATE = "private"
    BLOCKED = "blocked"
    FAILED = "failed"


class VideoVisibility(str):
    PUBLIC = "public"
    UNLISTED = "unlisted"
    PRIVATE = "private"


class Video(Base, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "videos"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    owner_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )

    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    tags: Mapped[list[str] | None] = mapped_column(ARRAY(String), nullable=True)
    category: Mapped[str | None] = mapped_column(String(50), nullable=True, index=True)

    original_file_key: Mapped[str] = mapped_column(
        String(500), nullable=False, comment="S3 key оригинального файла"
    )
    hls_master_key: Mapped[str | None] = mapped_column(
        String(500), nullable=True, comment="S3 key мастер .m3u8 плейлиста"
    )
    thumbnail_key: Mapped[str | None] = mapped_column(
        String(500), nullable=True, comment="S3 key превью"
    )

    duration_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    resolution_width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    resolution_height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    file_size_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)

    status: Mapped[str] = mapped_column(
        String(20), default=VideoStatus.UPLOADED, nullable=False, index=True
    )
    visibility: Mapped[str] = mapped_column(
        String(20), default=VideoVisibility.PUBLIC, nullable=False
    )

    view_count: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    like_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    dislike_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    comment_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    scheduled_publish_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    is_age_restricted: Mapped[bool] = mapped_column(Boolean, default=False)

    owner: Mapped["User"] = relationship(back_populates="videos")
    likes: Mapped[list["Like"]] = relationship(back_populates="video")
    playlist_items: Mapped[list["PlaylistVideo"]] = relationship(back_populates="video")
    watch_later_entries: Mapped[list["WatchLater"]] = relationship(
        back_populates="video"
    )
    processing_tasks: Mapped[list["VideoProcessingTask"]] = relationship(
        back_populates="video"
    )

    # Индексы для поиска и фильтрации
    __table_args__ = (
        Index("ix_videos_owner_published", "owner_id", "published_at"),
        Index("ix_videos_status_published", "status", "published_at"),
        Index("ix_videos_category_published", "category", "published_at"),
        Index("ix_videos_view_count", "view_count"),
        # GIN индекс для полнотекстового поиска по title
        # (в продакшене лучше использовать PostgreSQL Full Text Search)
        Index("ix_videos_title_trgm", "title", postgresql_using="gin"),
    )

    def __repr__(self) -> str:
        return f"<Video '{self.title}' ({self.status})>"


class Subscription(Base):
    __tablename__ = "subscriptions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    subscriber_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    channel_owner_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )

    # Тип уведомления при подписке
    notification_level: Mapped[str] = mapped_column(
        String(20), default="all", nullable=False, comment="all | personal | none"
    )

    subscribed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    # Связи
    subscriber: Mapped["User"] = relationship(
        foreign_keys=[subscriber_id], back_populates="subscriptions_to"
    )
    channel_owner: Mapped["User"] = relationship(
        foreign_keys=[channel_owner_id], back_populates="subscribers_of"
    )

    __table_args__ = (
        UniqueConstraint("subscriber_id", "channel_owner_id", name="uq_subscription"),
    )

    def __repr__(self) -> str:
        return f"<Sub {self.subscriber_id} -> {self.channel_owner_id}>"


class Like(Base, TimestampMixin):
    __tablename__ = "likes"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    video_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("videos.id", ondelete="CASCADE"), nullable=False
    )
    # "like" или "dislike"
    reaction_type: Mapped[str] = mapped_column(String(10), nullable=False)

    # Связи
    user: Mapped["User"] = relationship(back_populates="likes")
    video: Mapped["Video"] = relationship(back_populates="likes")

    __table_args__ = (
        # Один юзер может оставить только одну реакцию на видео
        UniqueConstraint("user_id", "video_id", name="uq_user_video_reaction"),
    )


class Playlist(Base, TimestampMixin):
    __tablename__ = "playlists"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    owner_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    visibility: Mapped[str] = mapped_column(
        String(20), default="public", nullable=False
    )
    video_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Связи
    owner: Mapped["User"] = relationship(back_populates="playlists")
    items: Mapped[list["PlaylistVideo"]] = relationship(
        back_populates="playlist", order_by="PlaylistVideo.position"
    )


class PlaylistVideo(Base):
    __tablename__ = "playlist_videos"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    playlist_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("playlists.id", ondelete="CASCADE"),
        nullable=False,
    )
    video_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("videos.id", ondelete="CASCADE"), nullable=False
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)

    # Когда добавлено
    added_at = mapped_column(default=func.now(), nullable=False)

    # Связи
    playlist: Mapped["Playlist"] = relationship(back_populates="items")
    video: Mapped["Video"] = relationship(back_populates="playlist_items")

    __table_args__ = (
        UniqueConstraint("playlist_id", "video_id", name="uq_playlist_video"),
        UniqueConstraint("playlist_id", "position", name="uq_playlist_position"),
    )


class WatchLater(Base):
    __tablename__ = "watch_later"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    video_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("videos.id", ondelete="CASCADE"), nullable=False
    )
    added_at = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    # Позиция видео в очереди (для drag-and-drop переупорядочивания)
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    user: Mapped["User"] = relationship(back_populates="watch_later")
    video: Mapped["Video"] = relationship(back_populates="watch_later_entries")

    __table_args__ = (UniqueConstraint("user_id", "video_id", name="uq_watch_later"),)


class VideoProcessingTask(Base, TimestampMixin):
    """
    Отслеживание статуса каждой стадии обработки видео.
    Позволяет показывать пользователю прогресс:
    "Конвертация 1080p: 45%"
    """

    __tablename__ = "video_processing_tasks"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    video_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("videos.id", ondelete="CASCADE"), nullable=False
    )

    # Тип задачи: "transcode_360", "transcode_720", "transcode_1080",
    #              "generate_hls", "generate_thumbnails", "extract_metadata"
    task_type: Mapped[str] = mapped_column(String(50), nullable=False)

    # Статус: "pending", "running", "completed", "failed", "retrying"
    status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False)

    progress_percent: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # TaskIQ task id для возможности отмены
    taskiq_task_id: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # Ошибка, если failed
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    video: Mapped["Video"] = relationship(back_populates="processing_tasks")


class NotificationType(str):
    NEW_VIDEO = "new_video"  # Подписка выложила видео
    COMMENT_REPLY = "comment_reply"  # Ответ на комментарий
    LIKE = "like"  # Лайк на видео
    MENTION = "mention"  # Упоминание в комментарии
    SYSTEM = "system"  # Системное (бан, верификация)


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    type: Mapped[str] = mapped_column(String(30), nullable=False)

    # Контент
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    body: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Ссылка куда ведёт (например "/watch?v=xxx")
    link: Mapped[str | None] = mapped_column(String(500), nullable=True)

    # Прочитано?
    is_read: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False, index=True
    )

    created_at = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    user: Mapped["User"] = relationship(back_populates="notifications")

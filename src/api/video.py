from typing import List, Optional
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, or_

from database.postgres.db_manager import db_manager
from database.postgres.models import Video, User, Like, WatchLater, Subscription
from database.mongo.mongo_client import get_mongo_client, MongoClient
from database.redis.redis_client import get_redis_client, RedisClient
from core.analytics import get_clickhouse_client
from schemas.video import (
    VideoCreate, VideoUpdate, VideoResponse, VideoWithUrlResponse,
    LikeToggleRequest, WatchLaterRequest, PlaylistCreate, PlaylistAddVideo
)
from core.dependencies import get_current_user, get_s3_service
from services.s3 import S3Service

router = APIRouter(prefix="/videos", tags=["Видео"])


async def get_db() -> AsyncSession:
    async with db_manager.get_session() as session:
        yield session


@router.post("/", response_model=VideoResponse, status_code=status.HTTP_201_CREATED)
async def create_video(
    data: VideoCreate,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    """Создание записи о видео после загрузки файла."""
    video = Video(
        owner_id=current_user.id,
        title=data.title,
        description=data.description,
        tags=data.tags,
        category=data.category,
        original_file_key=f"videos/{current_user.id}/{data.title}",
        visibility=data.visibility,
    )
    
    session.add(video)
    await session.commit()
    await session.refresh(video)
    
    return video


@router.get("/{video_id}", response_model=VideoWithUrlResponse)
async def get_video(
    video_id: UUID,
    session: AsyncSession = Depends(get_db),
    redis: RedisClient = Depends(get_redis_client),
    s3: S3Service = Depends(get_s3_service),
):
    """Получение видео по ID с кешированием."""
    # Проверяем кеш
    cached = await redis.get_video_metadata(str(video_id))
    if cached:
        return VideoWithUrlResponse(**cached)
    
    # Запрос в БД
    result = await session.execute(select(Video).where(Video.id == video_id))
    video = result.scalar_one_or_none()
    
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    
    if video.visibility != "public":
        raise HTTPException(status_code=403, detail="Video is not public")
    
    # Генерируем presigned URL для S3
    video_url = None
    hls_url = None
    
    try:
        if video.original_file_key:
            video_url = s3.client.presigned_get_object(
                s3.bucket, video.original_file_key, expires=3600
            )
        if video.hls_master_key:
            hls_url = s3.client.presigned_get_object(
                s3.bucket, video.hls_master_key, expires=3600
            )
    except Exception:
        pass
    
    response_data = {
        "id": str(video.id),
        "owner_id": str(video.owner_id),
        "title": video.title,
        "description": video.description,
        "tags": video.tags,
        "category": video.category,
        "thumbnail_url": video.thumbnail_key,
        "duration_seconds": video.duration_seconds,
        "view_count": video.view_count,
        "like_count": video.like_count,
        "dislike_count": video.dislike_count,
        "comment_count": video.comment_count,
        "status": video.status,
        "visibility": video.visibility,
        "created_at": video.created_at.isoformat(),
        "updated_at": video.updated_at.isoformat(),
        "video_url": video_url,
        "hls_url": hls_url,
    }
    
    # Кешируем
    await redis.cache_video_metadata(str(video_id), response_data)
    
    return response_data


@router.patch("/{video_id}", response_model=VideoResponse)
async def update_video(
    video_id: UUID,
    data: VideoUpdate,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    """Обновление видео (только владелец)."""
    result = await session.execute(select(Video).where(Video.id == video_id))
    video = result.scalar_one_or_none()
    
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    
    if video.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")
    
    update_data = data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        if value is not None:
            setattr(video, field, value)
    
    await session.commit()
    await session.refresh(video)
    
    # Инвалидируем кеш
    redis = await get_redis_client()
    await redis.delete(f"{redis.KEY_PREFIX}:video:{video_id}")
    
    return video


@router.delete("/{video_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_video(
    video_id: UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    s3: S3Service = Depends(get_s3_service),
):
    """Удаление видео (только владелец или админ)."""
    result = await session.execute(select(Video).where(Video.id == video_id))
    video = result.scalar_one_or_none()
    
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    
    if video.owner_id != current_user.id and current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Not authorized")
    
    # Удаляем файлы из S3
    try:
        if video.original_file_key:
            s3.delete_file(video.original_file_key)
        if video.hls_master_key:
            s3.delete_file(video.hls_master_key)
        if video.thumbnail_key:
            s3.delete_file(video.thumbnail_key)
    except Exception:
        pass
    
    # Удаляем из БД
    await session.delete(video)
    await session.commit()
    
    # Инвалидируем кеш
    redis = await get_redis_client()
    await redis.delete(f"{redis.KEY_PREFIX}:video:{video_id}")


@router.get("/", response_model=List[VideoResponse])
async def list_videos(
    category: Optional[str] = None,
    tags: Optional[str] = None,
    sort_by: str = Query("created_at", regex="^(created_at|view_count|like_count)$"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_db),
):
    """Список видео с фильтрацией и сортировкой."""
    query = select(Video).where(
        Video.visibility == "public",
        Video.status == "processed"
    )
    
    if category:
        query = query.where(Video.category == category)
    
    if tags:
        tag_list = tags.split(",")
        query = query.where(Video.tags.overlap(tag_list))
    
    # Сортировка
    if sort_by == "view_count":
        query = query.order_by(Video.view_count.desc())
    elif sort_by == "like_count":
        query = query.order_by(Video.like_count.desc())
    else:
        query = query.order_by(Video.created_at.desc())
    
    query = query.offset(offset).limit(limit)
    
    result = await session.execute(query)
    videos = result.scalars().all()
    
    return videos


@router.get("/trending", response_model=List[VideoResponse])
async def get_trending_videos(
    limit: int = Query(10, ge=1, le=50),
    hours: int = Query(24, ge=1, le=168),
    session: AsyncSession = Depends(get_db),
):
    """Получение трендовых видео из ClickHouse."""
    ch = get_clickhouse_client()
    trending = ch.get_trending_videos(limit=limit, hours=hours)
    
    if not trending:
        return []
    
    video_ids = [UUID(item["video_id"]) for item in trending]
    result = await session.execute(
        select(Video).where(Video.id.in_(video_ids))
    )
    videos = result.scalars().all()
    
    # Сортируем в порядке трендов
    video_map = {str(v.id): v for v in videos}
    sorted_videos = [video_map.get(item["video_id"]) for item in trending]
    
    return [v for v in sorted_videos if v]


@router.post("/{video_id}/like")
async def toggle_like(
    video_id: UUID,
    reaction_type: str = Query(..., regex="^(like|dislike)$"),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    """Поставить лайк или дизлайк."""
    # Проверяем существование видео
    result = await session.execute(select(Video).where(Video.id == video_id))
    video = result.scalar_one_or_none()
    
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    
    # Проверяем существующую реакцию
    existing = await session.execute(
        select(Like).where(
            Like.user_id == current_user.id,
            Like.video_id == video_id
        )
    )
    like = existing.scalar_one_or_none()
    
    if like:
        if like.reaction_type == reaction_type:
            # Убираем реакцию
            await session.delete(like)
            if reaction_type == "like":
                video.like_count -= 1
            else:
                video.dislike_count -= 1
        else:
            # Меняем реакцию
            like.reaction_type = reaction_type
            if reaction_type == "like":
                video.like_count += 1
                video.dislike_count -= 1
            else:
                video.dislike_count += 1
                video.like_count -= 1
    else:
        # Новая реакция
        new_like = Like(
            user_id=current_user.id,
            video_id=video_id,
            reaction_type=reaction_type
        )
        session.add(new_like)
        if reaction_type == "like":
            video.like_count += 1
        else:
            video.dislike_count += 1
    
    await session.commit()
    
    # Записываем в аналитику
    ch = get_clickhouse_client()
    ch.record_user_action(
        user_id=str(current_user.id),
        action_type=reaction_type,
        video_id=str(video_id)
    )
    
    return {"status": "success", "reaction_type": reaction_type}


@router.post("/{video_id}/watch-later")
async def add_to_watch_later(
    video_id: UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    """Добавить в «смотреть позже»."""
    # Проверяем существование видео
    result = await session.execute(select(Video).where(Video.id == video_id))
    video = result.scalar_one_or_none()
    
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    
    # Проверяем дубликат
    existing = await session.execute(
        select(WatchLater).where(
            WatchLater.user_id == current_user.id,
            WatchLater.video_id == video_id
        )
    )
    
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Already in watch later")
    
    # Получаем максимальную позицию
    max_pos = await session.execute(
        select(func.max(WatchLater.position)).where(
            WatchLater.user_id == current_user.id
        )
    )
    position = (max_pos.scalar() or 0) + 1
    
    watch_later = WatchLater(
        user_id=current_user.id,
        video_id=video_id,
        position=position
    )
    session.add(watch_later)
    await session.commit()
    
    return {"status": "success"}


@router.delete("/{video_id}/watch-later")
async def remove_from_watch_later(
    video_id: UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    """Удалить из «смотреть позже»."""
    result = await session.execute(
        select(WatchLater).where(
            WatchLater.user_id == current_user.id,
            WatchLater.video_id == video_id
        )
    )
    watch_later = result.scalar_one_or_none()
    
    if not watch_later:
        raise HTTPException(status_code=404, detail="Not in watch later")
    
    await session.delete(watch_later)
    await session.commit()
    
    return {"status": "success"}


@router.post("/subscribe/{channel_id}")
async def subscribe_to_channel(
    channel_id: UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    """Подписаться на канал."""
    if channel_id == current_user.id:
        raise HTTPException(status_code=400, detail="Cannot subscribe to yourself")
    
    # Проверяем существование канала
    result = await session.execute(select(User).where(User.id == channel_id))
    channel_owner = result.scalar_one_or_none()
    
    if not channel_owner:
        raise HTTPException(status_code=404, detail="Channel not found")
    
    # Проверяем существующую подписку
    existing = await session.execute(
        select(Subscription).where(
            Subscription.subscriber_id == current_user.id,
            Subscription.channel_owner_id == channel_id
        )
    )
    
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Already subscribed")
    
    subscription = Subscription(
        subscriber_id=current_user.id,
        channel_owner_id=channel_id
    )
    session.add(subscription)
    await session.commit()
    
    # Записываем в аналитику
    ch = get_clickhouse_client()
    ch.record_user_action(
        user_id=str(current_user.id),
        action_type="subscribe",
        target_id=str(channel_id)
    )
    
    return {"status": "success"}


@router.delete("/subscribe/{channel_id}")
async def unsubscribe_from_channel(
    channel_id: UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    """Отписаться от канала."""
    result = await session.execute(
        select(Subscription).where(
            Subscription.subscriber_id == current_user.id,
            Subscription.channel_owner_id == channel_id
        )
    )
    subscription = result.scalar_one_or_none()
    
    if not subscription:
        raise HTTPException(status_code=404, detail="Not subscribed")
    
    await session.delete(subscription)
    await session.commit()
    
    return {"status": "success"}

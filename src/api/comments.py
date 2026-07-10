from typing import List, Optional
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from database.postgres.db_manager import db_manager
from database.postgres.models import User
from database.mongo.mongo_client import get_mongo_client, MongoClient
from database.redis.redis_client import get_redis_client, RedisClient
from schemas.comments import (
    CommentCreate, CommentUpdate, CommentResponse, 
    CommentReplyCreate, CommentReplyResponse, ModerationFlagCreate
)
from core.dependencies import get_current_user
from bson import ObjectId

router = APIRouter(prefix="/comments", tags=["Комментарии"])


async def get_db() -> AsyncSession:
    async with db_manager.get_session() as session:
        yield session


@router.post("/", response_model=CommentResponse, status_code=status.HTTP_201_CREATED)
async def create_comment(
    data: CommentCreate,
    current_user: User = Depends(get_current_user),
    mongo: MongoClient = Depends(get_mongo_client),
):
    """Создание комментария к видео."""
    comment_doc = {
        "video_id": str(data.video_id),
        "user_id": str(current_user.id),
        "display_name": current_user.display_name,
        "avatar_url": current_user.avatar_url,
        "text": data.text,
        "like_count": 0,
        "dislike_count": 0,
        "total_reply_count": 0,
        "is_pinned": False,
        "is_edited": False,
        "is_hidden": False,
        "replies": [],
    }
    
    result = await mongo.comments.insert_one(comment_doc)
    comment_doc["_id"] = str(result.inserted_id)
    
    # Обновляем счетчик комментариев в Postgres
    async with db_manager.get_session() as session:
        from database.postgres.models import Video
        video_result = await session.execute(select(Video).where(Video.id == data.video_id))
        video = video_result.scalar_one_or_none()
        if video:
            video.comment_count += 1
            await session.commit()
    
    return comment_doc


@router.get("/video/{video_id}", response_model=List[CommentResponse])
async def get_video_comments(
    video_id: UUID,
    limit: int = Query(50, ge=1, le=200),
    sort_by: str = Query("created_at", regex="^(created_at|like_count)$"),
    mongo: MongoClient = Depends(get_mongo_client),
):
    """Получение комментариев к видео."""
    query = {"video_id": str(video_id), "is_hidden": False}
    
    if sort_by == "like_count":
        sort_order = [("like_count", -1), ("created_at", -1)]
    else:
        sort_order = [("created_at", -1)]
    
    cursor = mongo.comments.find(query).sort(sort_order).limit(limit)
    comments = await cursor.to_list(length=limit)
    
    for comment in comments:
        comment["id"] = str(comment.pop("_id"))
    
    return comments


@router.put("/{comment_id}", response_model=CommentResponse)
async def update_comment(
    comment_id: str,
    data: CommentUpdate,
    current_user: User = Depends(get_current_user),
    mongo: MongoClient = Depends(get_mongo_client),
):
    """Обновление комментария (только автор)."""
    result = await mongo.comments.find_one({"_id": ObjectId(comment_id)})
    
    if not result:
        raise HTTPException(status_code=404, detail="Comment not found")
    
    if result["user_id"] != str(current_user.id):
        raise HTTPException(status_code=403, detail="Not authorized")
    
    update_data = {
        "text": data.text,
        "is_edited": True,
    }
    
    await mongo.comments.update_one(
        {"_id": ObjectId(comment_id)},
        {"$set": update_data}
    )
    
    updated = await mongo.comments.find_one({"_id": ObjectId(comment_id)})
    updated["id"] = str(updated.pop("_id"))
    return updated


@router.delete("/{comment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_comment(
    comment_id: str,
    current_user: User = Depends(get_current_user),
    mongo: MongoClient = Depends(get_mongo_client),
    session: AsyncSession = Depends(get_db),
):
    """Удаление комментария (автор или админ)."""
    comment = await mongo.comments.find_one({"_id": ObjectId(comment_id)})
    
    if not comment:
        raise HTTPException(status_code=404, detail="Comment not found")
    
    if comment["user_id"] != str(current_user.id) and current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Not authorized")
    
    # Уменьшаем счетчик комментариев
    from database.postgres.models import Video
    video_result = await session.execute(select(Video).where(Video.id == UUID(comment["video_id"])))
    video = video_result.scalar_one_or_none()
    if video and video.comment_count > 0:
        video.comment_count -= 1
        await session.commit()
    
    await mongo.comments.delete_one({"_id": ObjectId(comment_id)})


@router.post("/{comment_id}/reply", response_model=CommentReplyResponse)
async def add_reply(
    comment_id: str,
    data: CommentReplyCreate,
    current_user: User = Depends(get_current_user),
    mongo: MongoClient = Depends(get_mongo_client),
):
    """Добавление ответа на комментарий."""
    parent = await mongo.comments.find_one({"_id": ObjectId(comment_id)})
    
    if not parent:
        raise HTTPException(status_code=404, detail="Parent comment not found")
    
    reply = {
        "id": str(ObjectId()),
        "user_id": str(current_user.id),
        "display_name": current_user.display_name,
        "avatar_url": current_user.avatar_url,
        "text": data.text,
        "like_count": 0,
        "is_edited": False,
        "created_at": None,
        "updated_at": None,
        "replies": [],
    }
    
    await mongo.comments.update_one(
        {"_id": ObjectId(comment_id)},
        {
            "$push": {"replies": reply},
            "$inc": {"total_reply_count": 1}
        }
    )
    
    return reply


@router.post("/{comment_id}/like")
async def toggle_comment_like(
    comment_id: str,
    action: str = Query(..., regex="^(like|dislike)$"),
    current_user: User = Depends(get_current_user),
    redis: RedisClient = Depends(get_redis_client),
    mongo: MongoClient = Depends(get_mongo_client),
):
    """Лайк/дизлайк комментария."""
    key = f"comment:{comment_id}:likes:{current_user.id}"
    existing = await redis.get(key)
    
    comment = await mongo.comments.find_one({"_id": ObjectId(comment_id)})
    if not comment:
        raise HTTPException(status_code=404, detail="Comment not found")
    
    if existing:
        # Убираем реакцию
        await redis.delete(key)
        if existing == "like":
            await mongo.comments.update_one(
                {"_id": ObjectId(comment_id)},
                {"$inc": {"like_count": -1}}
            )
        else:
            await mongo.comments.update_one(
                {"_id": ObjectId(comment_id)},
                {"$inc": {"dislike_count": -1}}
            )
        return {"status": "removed"}
    else:
        # Новая реакция
        await redis.set(key, action, ex=86400 * 7)
        if action == "like":
            await mongo.comments.update_one(
                {"_id": ObjectId(comment_id)},
                {"$inc": {"like_count": 1}}
            )
        else:
            await mongo.comments.update_one(
                {"_id": ObjectId(comment_id)},
                {"$inc": {"dislike_count": 1}}
            )
        return {"status": "success", "action": action}


@router.post("/flag", status_code=status.HTTP_201_CREATED)
async def create_moderation_flag(
    data: ModerationFlagCreate,
    current_user: User = Depends(get_current_user),
    mongo: MongoClient = Depends(get_mongo_client),
):
    """Жалоба на контент."""
    flag = {
        "video_id": str(data.video_id) if data.video_id else None,
        "comment_id": data.comment_id,
        "reporter_user_id": str(current_user.id),
        "reason": data.reason,
        "description": data.description,
        "status": "pending",
    }
    
    result = await mongo.moderation_flags.insert_one(flag)
    flag["id"] = str(result.inserted_id)
    
    return flag

import logging
from typing import Optional, List
from datetime import datetime
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
from bson import ObjectId

from config import settings

logger = logging.getLogger(__name__)


class MongoClient:
    """Асинхронный клиент MongoDB для комментариев и других документо-ориентированных данных."""
    
    def __init__(self, uri: str, database: str):
        self.uri = uri
        self.database_name = database
        self.client: Optional[AsyncIOMotorClient] = None
        self.db: Optional[AsyncIOMotorDatabase] = None
        
    async def connect(self):
        """Установка соединения с MongoDB."""
        try:
            self.client = AsyncIOMotorClient(
                self.uri,
                maxPoolSize=settings.mongo.MAX_POOL_SIZE,
                minPoolSize=settings.mongo.MIN_POOL_SIZE
            )
            self.db = self.client[self.database_name]
            
            # Проверка соединения
            await self.client.admin.command('ping')
            logger.info("Connected to MongoDB")
        except Exception as e:
            logger.error(f"Failed to connect to MongoDB: {e}")
            raise
    
    async def disconnect(self):
        """Закрытие соединения с MongoDB."""
        if self.client:
            self.client.close()
            logger.info("MongoDB connection closed")
    
    async def create_indexes(self):
        """Создает индексы для оптимизации запросов."""
        if not self.db:
            await self.connect()
        
        # Индексы для комментариев
        await self.db.comments.create_index([("video_id", 1), ("created_at", -1)])
        await self.db.comments.create_index([("user_id", 1)])
        await self.db.comments.create_index([("is_pinned", 1)])
        
        # Индексы для глав видео
        await self.db.video_chapters.create_index([("video_id", 1)], unique=True)
        
        # Индексы для жалоб модерации
        await self.db.moderation_flags.create_index([("status", 1)])
        await self.db.moderation_flags.create_index([("created_at", -1)])
        
        logger.info("MongoDB indexes created")
    
    @property
    def comments(self):
        """Коллекция комментариев."""
        if not self.db:
            raise RuntimeError("MongoDB not connected")
        return self.db.comments
    
    @property
    def video_chapters(self):
        """Коллекция глав видео."""
        if not self.db:
            raise RuntimeError("MongoDB not connected")
        return self.db.video_chapters
    
    @property
    def moderation_flags(self):
        """Коллекция жалоб модерации."""
        if not self.db:
            raise RuntimeError("MongoDB not connected")
        return self.db.moderation_flags


# Singleton instance
_mongo_client: Optional[MongoClient] = None


async def get_mongo_client() -> MongoClient:
    """Получает singleton экземпляр MongoDB клиента."""
    global _mongo_client
    if _mongo_client is None:
        _mongo_client = MongoClient(
            uri=settings.mongo.dsn,
            database=settings.mongo.DB
        )
        await _mongo_client.connect()
        await _mongo_client.create_indexes()
    return _mongo_client

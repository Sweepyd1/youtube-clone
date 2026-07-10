import logging
from typing import Optional, Any, Dict, List
from datetime import timedelta
import json
import redis.asyncio as redis

from config import settings

logger = logging.getLogger(__name__)


class RedisClient:
    """
    Асинхронный клиент Redis для кеширования, сессий и счетчиков.
    
    Использование:
    - Кеширование метаданных видео (TTL 10 мин)
    - Хранение сессий пользователей (TTL 7 дней)
    - Счетчики просмотров/лайков в реальном времени
    - Очереди для фоновых задач
    """
    
    def __init__(self, url: str, db: int = 0):
        self.url = url
        self.db = db
        self.client: Optional[redis.Redis] = None
        
    async def connect(self):
        """Установка соединения с Redis."""
        try:
            self.client = redis.from_url(
                self.url,
                db=self.db,
                decode_responses=True,
                max_connections=settings.redis.MAX_CONNECTIONS
            )
            await self.client.ping()
            logger.info("Connected to Redis")
        except Exception as e:
            logger.error(f"Failed to connect to Redis: {e}")
            raise
    
    async def disconnect(self):
        """Закрытие соединения с Redis."""
        if self.client:
            await self.client.close()
            logger.info("Redis connection closed")
    
    # === Key-Value операции ===
    
    async def get(self, key: str) -> Optional[str]:
        """Получение значения по ключу."""
        return await self.client.get(key)
    
    async def set(self, key: str, value: str, ex: Optional[int] = None) -> bool:
        """Установка значения с опциональным TTL."""
        return await self.client.set(key, value, ex=ex)
    
    async def delete(self, *keys: str) -> int:
        """Удаление ключей."""
        return await self.client.delete(*keys)
    
    async def exists(self, key: str) -> bool:
        """Проверка существования ключа."""
        return await self.client.exists(key) > 0
    
    # === JSON сериализация ===
    
    async def get_json(self, key: str) -> Optional[Any]:
        """Получение JSON объекта."""
        data = await self.client.get(key)
        if data:
            return json.loads(data)
        return None
    
    async def set_json(self, key: str, data: Any, ex: Optional[int] = None) -> bool:
        """Установка JSON объекта."""
        return await self.client.set(key, json.dumps(data), ex=ex)
    
    # === Hash операции (для объектов) ===
    
    async def hget(self, name: str, key: str) -> Optional[str]:
        """Получение поля из hash."""
        return await self.client.hget(name, key)
    
    async def hset(self, name: str, key: str, value: str) -> int:
        """Установка поля в hash."""
        return await self.client.hset(name, key, value)
    
    async def hgetall(self, name: str) -> Dict[str, str]:
        """Получение всех полей hash."""
        return await self.client.hgetall(name)
    
    async def hdel(self, name: str, *keys: str) -> int:
        """Удаление полей из hash."""
        return await self.client.hdel(name, *keys)
    
    # === Counter операции (инкременты) ===
    
    async def incr(self, key: str, amount: int = 1) -> int:
        """Инкремент счетчика."""
        return await self.client.incr(key, amount)
    
    async def decr(self, key: str, amount: int = 1) -> int:
        """Декремент счетчика."""
        return await self.client.decr(key, amount)
    
    async def incrby(self, key: str, amount: int) -> int:
        """Инкремент на произвольное значение."""
        return await self.client.incrby(key, amount)
    
    # === List операции (очереди) ===
    
    async def lpush(self, name: str, *values: str) -> int:
        """Добавление в начало списка."""
        return await self.client.lpush(name, *values)
    
    async def rpush(self, name: str, *values: str) -> int:
        """Добавление в конец списка."""
        return await self.client.rpush(name, *values)
    
    async def lpop(self, name: str) -> Optional[str]:
        """Извлечение из начала списка."""
        return await self.client.lpop(name)
    
    async def rpop(self, name: str) -> Optional[str]:
        """Извлечение из конца списка."""
        return await self.client.rpop(name)
    
    async def llen(self, name: str) -> int:
        """Длина списка."""
        return await self.client.llen(name)
    
    # === Sorted Set операции (рейтинги, топы) ===
    
    async def zadd(self, name: str, mapping: Dict[str, float]) -> int:
        """Добавление элементов в sorted set."""
        return await self.client.zadd(name, mapping)
    
    async def zrem(self, name: str, *values: str) -> int:
        """Удаление элементов из sorted set."""
        return await self.client.zrem(name, *values)
    
    async def zrange(self, name: str, start: int, end: int, withscores: bool = False) -> List:
        """Получение диапазона элементов."""
        return await self.client.zrange(name, start, end, withscores=withscores)
    
    async def zrevrange(self, name: str, start: int, end: int, withscores: bool = False) -> List:
        """Получение диапазона элементов в обратном порядке (топ)."""
        return await self.client.zrevrange(name, start, end, withscores=withscores)
    
    async def zscore(self, name: str, value: str) -> Optional[float]:
        """Получение счета элемента."""
        return await self.client.zscore(name, value)
    
    async def zrank(self, name: str, value: str) -> Optional[int]:
        """Получение ранга элемента."""
        return await self.client.zrank(name, value)
    
    # === Pub/Sub ===
    
    async def publish(self, channel: str, message: str) -> int:
        """Публикация сообщения в канал."""
        return await self.client.publish(channel, message)
    
    async def subscribe(self, *channels: str):
        """Подписка на каналы."""
        pubsub = self.client.pubsub()
        await pubsub.subscribe(*channels)
        return pubsub
    
    # === Блокирующие операции ===
    
    async def blpop(self, keys: List[str], timeout: int = 0) -> Optional[tuple]:
        """Блокирующее извлечение из списка."""
        return await self.client.blpop(keys, timeout=timeout)
    
    # === Специальные методы для YouTube Clone ===
    
    async def cache_video_metadata(self, video_id: str, metadata: Dict[str, Any]) -> bool:
        """Кеширование метаданных видео."""
        key = f"{settings.redis.KEY_PREFIX}:video:{video_id}"
        return await self.set_json(key, metadata, ex=settings.redis.VIDEO_METADATA_TTL)
    
    async def get_video_metadata(self, video_id: str) -> Optional[Dict[str, Any]]:
        """Получение кешированных метаданных видео."""
        key = f"{settings.redis.KEY_PREFIX}:video:{video_id}"
        return await self.get_json(key)
    
    async def increment_video_views(self, video_id: str) -> int:
        """Инкремент счетчика просмотров видео."""
        key = f"{settings.redis.KEY_PREFIX}:views:{video_id}"
        return await self.incr(key)
    
    async def get_video_views(self, video_id: str) -> int:
        """Получение счетчика просмотров видео."""
        key = f"{settings.redis.KEY_PREFIX}:views:{video_id}"
        val = await self.get(key)
        return int(val) if val else 0
    
    async def add_to_trending(self, video_id: str, score: float) -> int:
        """Добавление видео в тренды."""
        key = f"{settings.redis.KEY_PREFIX}:trending"
        return await self.zadd(key, {video_id: score})
    
    async def get_trending(self, limit: int = 10) -> List[tuple]:
        """Получение трендовых видео."""
        key = f"{settings.redis.KEY_PREFIX}:trending"
        return await self.zrevrange(key, 0, limit - 1, withscores=True)
    
    async def cache_user_session(self, user_id: str, session_data: Dict[str, Any]) -> bool:
        """Кеширование сессии пользователя."""
        key = f"{settings.redis.KEY_PREFIX}:session:{user_id}"
        return await self.set_json(key, session_data, ex=settings.redis.SESSION_TTL)
    
    async def get_user_session(self, user_id: str) -> Optional[Dict[str, Any]]:
        """Получение сессии пользователя."""
        key = f"{settings.redis.KEY_PREFIX}:session:{user_id}"
        return await self.get_json(key)
    
    async def invalidate_user_session(self, user_id: str) -> int:
        """Инвалидация сессии пользователя."""
        key = f"{settings.redis.KEY_PREFIX}:session:{user_id}"
        return await self.delete(key)


# Singleton instance
_redis_client: Optional[RedisClient] = None


async def get_redis_client() -> RedisClient:
    """Получает singleton экземпляр Redis клиента."""
    global _redis_client
    if _redis_client is None:
        _redis_client = RedisClient(
            url=settings.redis.dsn,
            db=settings.redis.DB
        )
        await _redis_client.connect()
    return _redis_client

import logging
from typing import List, Dict, Any, Optional
from contextlib import asynccontextmanager
import clickhouse_connect
from datetime import datetime

logger = logging.getLogger(__name__)


class ClickHouseClient:
    """Клиент для работы с ClickHouse - аналитика просмотров, лайков, активности."""
    
    def __init__(self, host: str, port: int, user: str, password: str, database: str = "analytics"):
        self.host = host
        self.port = port
        self.user = user
        self.password = password
        self.database = database
        self.client: Optional[clickhouse_connect.driver.client.Client] = None
        
    def connect(self):
        """Установка соединения с ClickHouse."""
        try:
            self.client = clickhouse_connect.get_client(
                host=self.host,
                port=self.port,
                username=self.user,
                password=self.password,
                database=self.database
            )
            logger.info("Connected to ClickHouse")
        except Exception as e:
            logger.error(f"Failed to connect to ClickHouse: {e}")
            raise
    
    def create_database_and_tables(self):
        """Создает базу данных и таблицы для аналитики."""
        if not self.client:
            self.connect()
            
        try:
            # Создаем базу данных
            self.client.command(f"CREATE DATABASE IF NOT EXISTS {self.database}")
            logger.info(f"Database {self.database} verified")
            
            # Таблица для логов просмотров видео
            video_views_query = f"""
            CREATE TABLE IF NOT EXISTS {self.database}.video_views (
                event_id UUID DEFAULT generateUUIDv4(),
                video_id UUID,
                user_id Nullable(UUID),
                session_id String,
                watched_seconds UInt32,
                total_duration UInt32,
                device_type String,
                country String,
                timestamp DateTime DEFAULT now()
            ) ENGINE = MergeTree()
            ORDER BY (timestamp, video_id)
            """
            self.client.command(video_views_query)
            logger.info("Table video_views created/verified")
            
            # Таблица для логов действий (лайки, дизлайки, подписки)
            user_actions_query = f"""
            CREATE TABLE IF NOT EXISTS {self.database}.user_actions (
                event_id UUID DEFAULT generateUUIDv4(),
                user_id UUID,
                video_id Nullable(UUID),
                action_type String,  -- like, dislike, subscribe, unsubscribe, comment
                target_id Nullable(UUID),  -- id комментария или другого объекта
                timestamp DateTime DEFAULT now()
            ) ENGINE = MergeTree()
            ORDER BY (timestamp, user_id, action_type)
            """
            self.client.command(user_actions_query)
            logger.info("Table user_actions created/verified")
            
            # Таблица для поисковых запросов
            search_queries_query = f"""
            CREATE TABLE IF NOT EXISTS {self.database}.search_queries (
                query_id UUID DEFAULT generateUUIDv4(),
                user_id Nullable(UUID),
                query_text String,
                results_count UInt32,
                clicked_video_id Nullable(UUID),
                timestamp DateTime DEFAULT now()
            ) ENGINE = MergeTree()
            ORDER BY (timestamp, query_text)
            """
            self.client.command(search_queries_query)
            logger.info("Table search_queries created/verified")
            
            # Materialized View для статистики видео
            video_stats_query = f"""
            CREATE MATERIALIZED VIEW IF NOT EXISTS {self.database}.video_stats_daily
            ENGINE = SummingMergeTree()
            ORDER BY (video_id, date)
            AS SELECT 
                video_id,
                toDate(timestamp) as date,
                count() as views,
                sum(watched_seconds) as total_watched_seconds,
                uniq(user_id) as unique_viewers
            FROM {self.database}.video_views
            GROUP BY video_id, date
            """
            self.client.command(video_stats_query)
            logger.info("Materialized view video_stats_daily created/verified")
            
        except Exception as e:
            logger.error(f"Error setting up ClickHouse tables: {e}")
            raise
    
    def record_video_view(self, video_id: str, user_id: Optional[str], 
                         watched_seconds: int, total_duration: int,
                         session_id: str, device_type: str = "web", country: str = "unknown"):
        """Записывает событие просмотра видео."""
        if not self.client:
            self.connect()
            
        query = f"""
        INSERT INTO {self.database}.video_views 
        (video_id, user_id, session_id, watched_seconds, total_duration, device_type, country)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        """
        self.client.command(query, (video_id, user_id, session_id, watched_seconds, 
                                    total_duration, device_type, country))
    
    def record_user_action(self, user_id: str, action_type: str, 
                          video_id: Optional[str] = None, 
                          target_id: Optional[str] = None):
        """Записывает действие пользователя (лайк, дизлайк, подписка)."""
        if not self.client:
            self.connect()
            
        query = f"""
        INSERT INTO {self.database}.user_actions 
        (user_id, video_id, action_type, target_id)
        VALUES (%s, %s, %s, %s)
        """
        self.client.command(query, (user_id, video_id, action_type, target_id))
    
    def record_search_query(self, query_text: str, results_count: int,
                           user_id: Optional[str] = None,
                           clicked_video_id: Optional[str] = None):
        """Записывает поисковый запрос."""
        if not self.client:
            self.connect()
            
        query = f"""
        INSERT INTO {self.database}.search_queries 
        (user_id, query_text, results_count, clicked_video_id)
        VALUES (%s, %s, %s, %s)
        """
        self.client.command(query, (user_id, query_text, results_count, clicked_video_id))
    
    def get_video_stats(self, video_id: str, days: int = 7) -> Dict[str, Any]:
        """Получает статистику просмотров видео за период."""
        if not self.client:
            self.connect()
            
        query = f"""
        SELECT 
            sum(views) as total_views,
            sum(total_watched_seconds) as total_watched_seconds,
            sum(unique_viewers) as unique_viewers,
            avg(total_watched_seconds / nullif(views, 0)) as avg_watch_time
        FROM {self.database}.video_stats_daily
        WHERE video_id = %s AND date >= today() - %s
        """
        result = self.client.query(query, (video_id, days))
        
        if result.result_rows:
            row = result.result_rows[0]
            return {
                "total_views": row[0] or 0,
                "total_watched_seconds": row[1] or 0,
                "unique_viewers": row[2] or 0,
                "avg_watch_time": float(row[3]) if row[3] else 0.0
            }
        return {"total_views": 0, "total_watched_seconds": 0, "unique_viewers": 0, "avg_watch_time": 0.0}
    
    def get_trending_videos(self, limit: int = 10, hours: int = 24) -> List[Dict[str, Any]]:
        """Получает трендовые видео за период."""
        if not self.client:
            self.connect()
            
        query = f"""
        SELECT 
            video_id,
            sum(views) as views,
            sum(unique_viewers) as unique_viewers,
            sum(total_watched_seconds) as watch_time
        FROM {self.database}.video_stats_daily
        WHERE date >= today() - %s
        GROUP BY video_id
        ORDER BY views DESC, unique_viewers DESC
        LIMIT %s
        """
        result = self.client.query(query, (hours // 24 + 1, limit))
        
        return [
            {
                "video_id": str(row[0]),
                "views": row[1],
                "unique_viewers": row[2],
                "watch_time": row[3]
            }
            for row in result.result_rows
        ]
    
    def close(self):
        """Закрывает соединение с ClickHouse."""
        if self.client:
            self.client.close()
            logger.info("ClickHouse connection closed")


# Singleton instance
_clickhouse_client: Optional[ClickHouseClient] = None


def get_clickhouse_client() -> ClickHouseClient:
    """Получает singleton экземпляр ClickHouse клиента."""
    global _clickhouse_client
    if _clickhouse_client is None:
        from config import settings
        _clickhouse_client = ClickHouseClient(
            host=settings.clickhouse.HOST,
            port=settings.clickhouse.HTTP_PORT,
            user=settings.clickhouse.USER,
            password=settings.clickhouse.PASSWORD,
            database=settings.clickhouse.DB
        )
        _clickhouse_client.connect()
        _clickhouse_client.create_database_and_tables()
    return _clickhouse_client
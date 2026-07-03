from pathlib import Path
from typing import Annotated, Optional

from pydantic import AmqpDsn, Field, MongoDsn, PostgresDsn, RedisDsn, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR: Path = Path(__file__).resolve().parent.parent
ENV_FILE: Path = BASE_DIR / ".env"


class AppSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="APP_", env_file=ENV_FILE, extra="ignore")

    NAME: str = "YouTube Clone"
    VERSION: str = "0.1.0"
    DEBUG: bool = False
    ENVIRONMENT: str = Field(default="development", pattern="^(development|staging|production)$")
    LOG_LEVEL: str = "INFO"

    CORS_ORIGINS: list[str] = ["http://localhost:3000", "http://localhost:5173"]
    CORS_ALLOW_CREDENTIALS: bool = True
    CORS_ALLOW_METHODS: list[str] = ["*"]
    CORS_ALLOW_HEADERS: list[str] = ["*"]


class ApiSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="API_", env_file=ENV_FILE, extra="ignore")

    HOST: str = "0.0.0.0"
    PORT: int = 8000
    RELOAD: bool = False
    WORKERS: int = 1
    ROOT_PATH: str = ""
    DOCS_URL: Optional[str] = "/docs"
    REDOC_URL: Optional[str] = "/redoc"


class PostgresSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="POSTGRES_", env_file=ENV_FILE, extra="ignore")

    HOST: str = "localhost"
    PORT: int = 5432
    USER: str = "postgres"
    PASSWORD: str = ""
    DB: str = "youtube"
    ECHO: bool = False
    POOL_SIZE: int = 20
    MAX_OVERFLOW: int = 10
    POOL_RECYCLE: int = 1800

    @property
    def dsn(self) -> str:
        return f"postgresql+asyncpg://{self.USER}:{self.PASSWORD}@{self.HOST}:{self.PORT}/{self.DB}"

    @property
    def sync_dsn(self) -> str:
        """Для Alembic (синхронный драйвер)."""
        return f"postgresql+psycopg2://{self.USER}:{self.PASSWORD}@{self.HOST}:{self.PORT}/{self.DB}"


class MongoSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="MONGO_", env_file=ENV_FILE, extra="ignore")

    HOST: str = "mongo"
    PORT: int = 27017
    USER: str = "youtube"
    PASSWORD: str = "mongo_pass"
    DB: str = "youtube_documents"
    MAX_POOL_SIZE: int = 50
    MIN_POOL_SIZE: int = 5

    @property
    def dsn(self) -> str:
        return f"mongodb://{self.USER}:{self.PASSWORD}@{self.HOST}:{self.PORT}/{self.DB}?authSource=admin"

class ClickHouseSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="CLICKHOUSE_", env_file=ENV_FILE, extra="ignore")

    HOST: str = "clickhouse"
    HTTP_PORT: int = 8123
    NATIVE_PORT: int = 9000
    USER: str = "default"
    PASSWORD: str = ""
    DB: str = "analytics"
    SECURE: bool = False

    @property
    def dsn(self) -> str:
        scheme = "https" if self.SECURE else "http"
        return f"{scheme}://{self.USER}:{self.PASSWORD}@{self.HOST}:{self.HTTP_PORT}/{self.DB}"

class RedisSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="REDIS_", env_file=ENV_FILE, extra="ignore")

    HOST: str = "redis"
    PORT: int = 6379
    PASSWORD: Optional[str] = None
    DB: int = 0
    DECODE_RESPONSES: bool = True
    MAX_CONNECTIONS: int = 50

    KEY_PREFIX: str = "yt"

    VIDEO_METADATA_TTL: int = 600          
    FEED_TTL: int = 300                   
    TRENDING_TTL: int = 180                
    SESSION_TTL: int = 86400 * 7           

    COUNTERS_FLUSH_INTERVAL: int = 60      

    @property
    def dsn(self) -> str:
        auth = f":{self.PASSWORD}@" if self.PASSWORD else ""
        return f"redis://{auth}{self.HOST}:{self.PORT}/{self.DB}"


class RabbitSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="RABBIT_", env_file=ENV_FILE, extra="ignore")

    HOST: str = "rabbitmq"
    PORT: int = 5672
    USER: str = "youtube"
    PASSWORD: str = "rabbit_pass"
    VHOST: str = "/"

    VIDEO_PROCESSING_EXCHANGE: str = "video_processing"
    VIDEO_PROCESSING_QUEUE: str = "video_processing_queue"
    ANALYTICS_QUEUE: str = "analytics_logs_queue"
    NOTIFICATIONS_QUEUE: str = "notifications_queue"
    DEAD_LETTER_EXCHANGE: str = "dead_letter"

    PREFETCH_COUNT: int = 1

    @property
    def dsn(self) -> str:
        return f"amqp://{self.USER}:{self.PASSWORD}@{self.HOST}:{self.PORT}/{self.VHOST}"

    @property
    def taskiq_broker_url(self) -> str:
        """URL для TaskIQ брокера."""
        return self.dsn


class S3Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="S3_", env_file=ENV_FILE, extra="ignore")

    ENDPOINT_URL: str = "http://minio:9000"
    ACCESS_KEY: str = "youtube_minio"
    SECRET_KEY: str = "minio_secret_key"
    REGION: str = "us-east-1"
    SECURE: bool = False

    VIDEOS_BUCKET: str = "videos"
    THUMBNAILS_BUCKET: str = "thumbnails"
    AVATARS_BUCKET: str = "avatars"
    HLS_BUCKET: str = "hls-chunks"
    TEMP_BUCKET: str = "temp-uploads"


    PRESIGNED_URL_EXPIRES: int = 3600      
    MAX_UPLOAD_SIZE_MB: int = 5120         

    MULTIPART_CHUNK_SIZE_MB: int = 10      
    MULTIPART_THRESHOLD_MB: int = 100      

    PUBLIC_URL: Optional[str] = None


class AuthSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="AUTH_", env_file=ENV_FILE, extra="ignore")

    SECRET_KEY: str = "fewofewnjokefw89u43894398%^#@$^&^&*$HBbui49783(&*(*&*(&)))"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24  
    REFRESH_TOKEN_EXPIRE_DAYS: int = 30
    ISSUER: str = "youtube-clone"


    BCRYPT_ROUNDS: int = 12

class TaskIQSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="TASKIQ_", env_file=ENV_FILE, extra="ignore")

    RESULT_BACKEND_URL: str = "redis://redis:6379/1"

    WORKER_CONCURRENCY: int = 4
    MAX_JOBS_PER_WORKER: int = 100
    SHUTDOWN_TIMEOUT: int = 30


    DEFAULT_MAX_RETRIES: int = 3
    DEFAULT_RETRY_DELAY: int = 60

    VIDEO_PROCESSING_CONCURRENCY: int = 2   


class VideoSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="VIDEO_", env_file=ENV_FILE, extra="ignore")

    RESOLUTIONS: list[str] = ["360p", "720p", "1080p"]

    HLS_SEGMENT_DURATION: int = 6          
    HLS_PLAYLIST_SIZE: int = 10            
    THUMBNAILS_COUNT: int = 10             
    THUMBNAIL_WIDTH: int = 160
    THUMBNAIL_HEIGHT: int = 90

    FFMPEG_PATH: str = "ffmpeg"
    FFPROBE_PATH: str = "ffprobe"
    FFMPEG_TIMEOUT: int = 3600             


    MAX_DURATION_SECONDS: int = 43200      


    ALLOWED_EXTENSIONS: list[str] = [".mp4", ".mov", ".avi", ".mkv", ".webm"]
    MAX_FILE_SIZE_MB: int = 10240      


class AnalyticsSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ANALYTICS_", env_file=ENV_FILE, extra="ignore")

    BATCH_SIZE: int = 100
    BATCH_TIMEOUT: int = 5                
    QUEUE_NAME: str = "analytics_logs_queue"
    FLUSH_INTERVAL: int = 60               


class Settings(BaseSettings):
    """
    Главный класс настроек. Агрегирует все подмодули.
    Используется как: settings.postgres.dsn
    """
    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")

    app: AppSettings = Field(default_factory=AppSettings)
    api: ApiSettings = Field(default_factory=ApiSettings)
    postgres: PostgresSettings = Field(default_factory=PostgresSettings)
    mongo: MongoSettings = Field(default_factory=MongoSettings)
    clickhouse: ClickHouseSettings = Field(default_factory=ClickHouseSettings)
    redis: RedisSettings = Field(default_factory=RedisSettings)
    rabbit: RabbitSettings = Field(default_factory=RabbitSettings)
    s3: S3Settings = Field(default_factory=S3Settings)
    auth: AuthSettings = Field(default_factory=AuthSettings)
    taskiq: TaskIQSettings = Field(default_factory=TaskIQSettings)
    video: VideoSettings = Field(default_factory=VideoSettings)
    analytics: AnalyticsSettings = Field(default_factory=AnalyticsSettings)

settings = Settings()

def get_postgres_dsn() -> str:
    return settings.postgres.dsn


def get_postgres_sync_dsn() -> str:
    return settings.postgres.sync_dsn


def get_mongo_dsn() -> str:
    return settings.mongo.dsn


def get_redis_dsn() -> str:
    return settings.redis.dsn


def get_rabbit_dsn() -> str:
    return settings.rabbit.dsn


def get_clickhouse_dsn() -> str:
    return settings.clickhouse.dsn



def print_config() -> None:
    """Выводит конфигурацию в консоль, маскируя пароли."""
    import json
    data = settings.model_dump()
    
    # Маскируем чувствительные данные
    sensitive_keys = {"PASSWORD", "SECRET_KEY", "ACCESS_KEY", "SECRET_KEY"}
    
    def mask(d: dict) -> dict:
        for k, v in d.items():
            if isinstance(v, dict):
                d[k] = mask(v)
            elif k.upper() in sensitive_keys and isinstance(v, str):
                d[k] = "***MASKED***"
        return d
    
    print(json.dumps(mask(data), indent=2, default=str))


from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    
    RABBITMQ_URL: str = "amqp://guest:guest@rabbitmq:5672/"
    QUEUE_NAME: str = "analytics_logs_queue"
    

    CLICKHOUSE_HOST: str = "clickhouse"
    CLICKHOUSE_PORT: int = 8123
    CLICKHOUSE_USER: str = "default"
    CLICKHOUSE_PASSWORD: str = ""
    CLICKHOUSE_DATABASE: str = "analytics"
    
    BATCH_SIZE: int = 100  
    BATCH_TIMEOUT: int = 5  

    class Config:
        env_file = ".env"

settings = Settings()
# src/tasks/broker.py
from taskiq_redis import RedisStreamBroker, RedisAsyncResultBackend

# Брокер на основе Redis Streams (надежный, с acknowledgment)
broker = RedisStreamBroker(url="redis://localhost:6379/1")

# Backend для хранения результатов задач
result_backend = RedisAsyncResultBackend(redis_url="redis://localhost:6379/2")

# Привязываем result backend к брокеру
broker.result_backend = result_backend
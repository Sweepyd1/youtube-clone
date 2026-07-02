from taskiq import TaskiqRedisBroker, RedisAsyncResultBackend

broker = TaskiqRedisBroker("redis://localhost:6379/1")
result_backend = RedisAsyncResultBackend("redis://localhost:6379/2")
broker.result_backend = result_backend
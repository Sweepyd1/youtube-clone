import asyncio
import json
import time
import uuid
from contextlib import asynccontextmanager
from contextvars import ContextVar
from datetime import datetime

import aio_pika
import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse

from api.loader import router as loader_router
from api.user import router as user_router
from config import settings

request_id_ctx: ContextVar[str] = ContextVar("request_id", default="")

RABBITMQ_URL = "amqp://guest:guest@rabbitmq:5672/"

@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.http_client = httpx.AsyncClient(timeout=60.0)
    
    # try:
    #     app.state.rabbit_connection = await aio_pika.connect_robust(
    #         RABBITMQ_URL, 
    #         heartbeat=600
    #     )
    #     app.state.rabbit_channel = await app.state.rabbit_connection.channel()
        
    #     await app.state.rabbit_channel.declare_queue('analytics_logs_queue', durable=True)
    #     print("✅ Successfully connected to RabbitMQ and declared queue")
    # except Exception as e:
    #     print(f"❌ Failed to connect to RabbitMQ: {e}")
    #     raise 

    yield
    
    await app.state.http_client.aclose()
    if hasattr(app.state, 'rabbit_connection'):
        await app.state.rabbit_connection.close()

app = FastAPI(
    lifespan=lifespan,
    title=settings.app.NAME,
    version=settings.app.VERSION,
    debug=settings.app.DEBUG,
    docs_url=settings.api.DOCS_URL,
    redoc_url=settings.api.REDOC_URL,
)
app.include_router(loader_router)
app.include_router(user_router)

# async def publish_log_to_rabbitmq(app: FastAPI, log_data: dict):
#     try:
#         message = aio_pika.Message(
#             body=json.dumps(log_data).encode("utf-8"),
#             delivery_mode=aio_pika.DeliveryMode.PERSISTENT
#         )
#         await app.state.rabbit_channel.default_exchange.publish(
#             message, routing_key="analytics_logs_queue"
#         )
#     except Exception as e:
#         print(f"Failed to publish log to RabbitMQ: {e}")

# @app.middleware("http")
# async def logging_middleware(request: Request, call_next):
#     request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
#     request.state.request_id = request_id
#     token = request_id_ctx.set(request_id)

#     start_time = time.time()
#     client_ip = request.client.host if request.client else None
    
#     try:
#         response = await call_next(request)
#         status_code = response.status_code
#     except Exception as e:
#         status_code = 500
#         response = JSONResponse(status_code=500, content={"detail": "Internal Server Error"})
    
#     elapsed_time = time.time() - start_time
#     log_data = {
#         "request_id": request_id,
#         "method": request.method,
#         "path": request.url.path,
#         "query_params": dict(request.query_params),
#         "status_code": status_code,
#         "elapsed_time": elapsed_time,
#         "client_ip": client_ip,
#         "user_agent": request.headers.get("user-agent"),
#         "timestamp": int(time.time()) 
#     }
    
#     asyncio.create_task(publish_log_to_rabbitmq(request.app, log_data))
    
#     response.headers["X-Request-ID"] = request_id
#     request_id_ctx.reset(token)
#     return response

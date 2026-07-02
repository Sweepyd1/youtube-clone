from fastapi import FastAPI

from api.loader import router as loader_router

import asyncio
from fastapi import  Request
from fastapi.responses import StreamingResponse, JSONResponse
import httpx
import uuid
import time
from contextvars import ContextVar
from contextlib import asynccontextmanager
import aio_pika
import json
from datetime import datetime 


request_id_ctx: ContextVar[str] = ContextVar("request_id", default="")

SERVICES = {
    "files":    "http://file-service:8000",
    "ai":       "http://ai-service:8000",
    "webrtc":   "http://webrtc-service:8000",
    "realtime": "http://realtime-service:8000",
    "auth":     "http://auth-service:8000"
}

PUBLIC_PATHS = [
    "auth/login",
    "auth/register",
    "auth/refresh",
    "files/public",
    "health"
]
app = FastAPI()
app.include_router(loader_router)
RABBITMQ_URL = "amqp://guest:guest@rabbitmq:5672/"

@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.http_client = httpx.AsyncClient(timeout=60.0)
    
    try:
        app.state.rabbit_connection = await aio_pika.connect_robust(
            RABBITMQ_URL, 
            heartbeat=600
        )
        app.state.rabbit_channel = await app.state.rabbit_connection.channel()
        
        await app.state.rabbit_channel.declare_queue('analytics_logs_queue', durable=True)
        print("✅ Successfully connected to RabbitMQ and declared queue")
    except Exception as e:
        print(f"❌ Failed to connect to RabbitMQ: {e}")
        raise 

    yield
    
    await app.state.http_client.aclose()
    if hasattr(app.state, 'rabbit_connection'):
        await app.state.rabbit_connection.close()

app = FastAPI(lifespan=lifespan)

async def publish_log_to_rabbitmq(app: FastAPI, log_data: dict):
    try:
        message = aio_pika.Message(
            body=json.dumps(log_data).encode("utf-8"),
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT
        )
        await app.state.rabbit_channel.default_exchange.publish(
            message, routing_key="analytics_logs_queue"
        )
    except Exception as e:
        print(f"Failed to publish log to RabbitMQ: {e}")

@app.api_route("/{path:path}", methods=["GET", "POST", "PUT", "DELETE", "PATCH"])
async def proxy(request: Request, path: str):
    target_service = None
    for prefix, base_url in SERVICES.items():
        if path.startswith(prefix):
            target_service = base_url
            break

    if not target_service:
        return JSONResponse(status_code=404, content={"error": "Service not found"})

    is_public = any(path.startswith(p) for p in PUBLIC_PATHS)
    if not is_public:
        auth_header = request.headers.get("Authorization")
        if not auth_header:
            return JSONResponse(status_code=401, content={"detail": "Not authenticated"})

    excluded_headers = ['host', 'content-length', 'transfer-encoding', 'connection', 'keep-alive']
    headers = {
        k: v for k, v in request.headers.items()
        if k.lower() not in excluded_headers
    }

    client: httpx.AsyncClient = request.app.state.http_client
    
    try:
        response = await client.request(
            method=request.method,
            url=f"{target_service}/{path}",
            headers=headers,
            content=await request.body(),
            params=request.query_params,
            follow_redirects=True,
        )

        response_headers = {
            k: v for k, v in response.headers.items()
            if k.lower() not in excluded_headers
        }

        return StreamingResponse(
            content=response.iter_bytes(),
            status_code=response.status_code,
            headers=response_headers,
        )
        
    except httpx.RequestError as e:
        return JSONResponse(status_code=502, content={"detail": f"Service unavailable: {str(e)}"})
    except Exception as e:
        return JSONResponse(status_code=500, content={"detail": "Internal proxy error"})

@app.middleware("http")
async def logging_middleware(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
    request.state.request_id = request_id
    token = request_id_ctx.set(request_id)

    start_time = time.time()
    client_ip = request.client.host if request.client else None
    
    try:
        response = await call_next(request)
        status_code = response.status_code
    except Exception as e:
        status_code = 500
        response = JSONResponse(status_code=500, content={"detail": "Internal Server Error"})
    
    elapsed_time = time.time() - start_time
    log_data = {
        "request_id": request_id,
        "method": request.method,
        "path": request.url.path,
        "query_params": dict(request.query_params),
        "status_code": status_code,
        "elapsed_time": elapsed_time,
        "client_ip": client_ip,
        "user_agent": request.headers.get("user-agent"),
        "timestamp": int(time.time()) 
    }
    
    asyncio.create_task(publish_log_to_rabbitmq(request.app, log_data))
    
    response.headers["X-Request-ID"] = request_id
    request_id_ctx.reset(token)
    return response
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app)
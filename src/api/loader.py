import uuid
import shutil
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, BackgroundTasks
from fastapi.responses import StreamingResponse
from taskiq import TaskiqResult

from services import S3Service
from tasks.broker import broker
from tasks.video_tasks import upload_video_to_s3
from core.dependencies import get_s3_service

router = APIRouter(prefix="/loader", tags=["загрузка видео"])

BACKGROUND_THRESHOLD = 50 * 1024 * 1024  # 50MB
UPLOAD_DIR = Path("/tmp/video_uploads")
UPLOAD_DIR.mkdir(exist_ok=True)
ALLOWED_EXTENSIONS = {".mp4", ".avi", ".mov", ".mkv", ".webm"}
MAX_SIZE = 500 * 1024 * 1024


def _validate_filename(filename: str) -> str:
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(400, f"Недопустимый формат: {ext}")
    return filename


@router.post("/upload")
async def upload_video(
    file: UploadFile = File(...),
    s3: S3Service = Depends(get_s3_service),
):
    """
    Умная загрузка:
    - Маленькие файлы (<50MB) — сразу в S3
    - Большие файлы — стримим во временный файл и кидаем в TaskIQ
    """
    if not file.filename:
        raise HTTPException(400, "Имя файла не указано")

    filename = _validate_filename(file.filename)
    unique_id = uuid.uuid4().hex
    object_name = f"videos/{unique_id}_{filename}"
    temp_path = UPLOAD_DIR / f"{unique_id}.tmp"

    total_size = 0
    try:
        with open(temp_path, "wb") as f:
            while chunk := await file.read(1024 * 1024):
                f.write(chunk)
                total_size += len(chunk)
                if total_size > MAX_SIZE:
                    raise HTTPException(413, "Файл слишком большой")
    except HTTPException:
        if temp_path.exists():
            temp_path.unlink()
        raise
    except Exception as e:
        if temp_path.exists():
            temp_path.unlink()
        raise HTTPException(500, f"Ошибка при сохранении: {e}")

    if total_size < BACKGROUND_THRESHOLD:
        import asyncio

        loop = asyncio.get_event_loop()
        with open(temp_path, "rb") as f:
            etag = await loop.run_in_executor(
                None,
                lambda: s3.upload_file(
                    object_name, f, total_size, file.content_type or "video/mp4"
                ),
            )
        temp_path.unlink()
        return {
            "status": "completed",
            "object_name": object_name,
            "size": total_size,
            "etag": etag,
        }

    task = await upload_video_to_s3.kiq(
        object_name=object_name,
        temp_path=str(temp_path),
        content_type=file.content_type or "video/mp4",
        file_size=total_size,
    )
    return {
        "status": "processing",
        "task_id": task.task_id,
        "object_name": object_name,
        "size": total_size,
        "message": "Файл принят, загрузка в S3 выполняется в фоне",
        "status_url": f"/loader/status/{task.task_id}",
    }


@router.get("/status/{task_id}")
async def task_status(task_id: str):
    """
    Проверка статуса фоновой задачи.
    Данные берутся из Redis через result_backend.
    """
    result: TaskiqResult = await broker.result_backend.get_result(task_id)

    if not result.is_ready:
        return {"task_id": task_id, "status": "pending"}

    if result.is_err:
        return {
            "task_id": task_id,
            "status": "failed",
            "error": str(result.error),
        }

    return {
        "task_id": task_id,
        "status": result.return_value.get("status", "completed"),
        "result": result.return_value,
    }


@router.get("/download/{object_name:path}")
async def download_video(
    object_name: str,
    s3: S3Service = Depends(get_s3_service),
):
    """Скачивание файла стримом — не грузит память сервера."""
    info = s3.get_info(object_name)

    return StreamingResponse(
        content=s3.download_file(object_name),
        media_type=info.content_type,
        headers={
            "Content-Disposition": f'attachment; filename="{Path(object_name).name}"',
            "Content-Length": str(info.size),
        },
    )


@router.get("/list")
async def list_videos(
    prefix: str = "videos/",
    s3: S3Service = Depends(get_s3_service),
):
    """Список файлов с префиксом."""
    objects = s3.list_objects(prefix=prefix)
    return [
        {
            "name": obj.name,
            "size": obj.size,
            "last_modified": obj.last_modified,
            "content_type": obj.content_type,
        }
        for obj in objects
    ]


@router.get("/info/{object_name:path}")
async def file_info(
    object_name: str,
    s3: S3Service = Depends(get_s3_service),
):
    """Метаданные файла."""
    info = s3.get_info(object_name)
    return {
        "name": info.name,
        "size": info.size,
        "last_modified": info.last_modified,
        "content_type": info.content_type,
        "etag": info.etag,
    }


@router.delete("/delete/{object_name:path}")
async def delete_video(
    object_name: str,
    s3: S3Service = Depends(get_s3_service),
):
    """Удаление файла."""
    s3.delete_file(object_name)
    return {"deleted": object_name}

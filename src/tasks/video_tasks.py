import os
import shutil
import logging
from pathlib import Path

from minio.error import S3Error

from tasks.broker import broker
from services.s3_service import S3Service

logger = logging.getLogger(__name__)

UPLOAD_DIR = Path("/tmp/video_uploads")
UPLOAD_DIR.mkdir(exist_ok=True)


@broker.task(
    task_name="upload_video_to_s3",
    retry_count=3,
    retry_delay=5.0,
    max_retries=5,
)
def upload_video_to_s3(
    object_name: str,
    temp_path: str,
    content_type: str,
    file_size: int,
) -> dict:
    """
    Фоновая загрузка видео в MinIO.
    Запускается в отдельном процессе worker'а — не мешает API.
    """
    s3 = S3Service(
        endpoint="localhost:9000",
        access_key="minioadmin",
        secret_key="minioadmin",
        bucket="videos",
    )

    logger.info(f"Начинаю загрузку {object_name} ({file_size / 1024 / 1024:.1f} MB)")

    try:
        with open(temp_path, "rb") as f:
            etag = s3.upload_file(
                name=object_name,
                file=f,
                length=file_size,
                content_type=content_type,
            )

        logger.info(f"Загружено: {object_name}, etag={etag}")

        os.remove(temp_path)

        return {
            "status": "completed",
            "object_name": object_name,
            "etag": etag,
            "size": file_size,
        }

    except S3Error as e:
        logger.error(f"S3 ошибка для {object_name}: {e}")
        raise
    except Exception as e:
        logger.exception(f"Неожиданная ошибка для {object_name}")
        if os.path.exists(temp_path):
            os.remove(temp_path)
        raise

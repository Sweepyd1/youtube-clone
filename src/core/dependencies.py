from functools import lru_cache
from fastapi import Depends

from services.s3 import S3Service


@lru_cache(maxsize=1)
def get_s3_service() -> S3Service:
    """
    Singleton через lru_cache — клиент MinIO тред-сейф,
    создавать его на каждый запрос нет смысла.
    """
    return S3Service(
        endpoint="localhost:9000",         
        access_key="minioadmin",
        secret_key="minioadmin",
        bucket="videos",
        secure=False,
    )

S3ServiceDep = Depends(get_s3_service)
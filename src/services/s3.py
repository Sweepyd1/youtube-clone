import minio
from typing import AsyncIterator, BinaryIO
from dataclasses import dataclass
from minio.error import S3Error

@dataclass(frozen=True)
class ObjectInfo:
    name: str
    size: int
    last_modified: str
    content_type: str
    etag: str

class S3Service:
    CHUNK_SIZE = 1024*1024

    def __init__(self, endpoint:str, access_key:str, secret_key:str, bucket:str, secure:bool = False):
        self.client = minio.Minio(endpoint=endpoint, access_key=access_key, secret_key=secret_key, secure=secure)
        self.bucket = bucket
        self._create_bucket()

    def _create_bucket(self,):
        if not self.client.bucket_exists(self.bucket):
            self.client.make_bucket(self.bucket)
    
    def upload_file(self, name:str, file:BinaryIO, length:int,content_type: str = "application/octet-stream",
    ) -> str:
        try:
            result = self.client.put_object(self.bucket, name, file, length, content_type)
            return result.etag
        except S3Error as e:
            raise RuntimeError(f"Upload failed: {e}") from e
    
    def download_file(self, name: str) -> AsyncIterator[bytes]:
        try:
            response = self.client.get_object(self.bucket, name)
            try:
                while True:
                    chunk = response.read(self.CHUNK_SIZE)
                    if not chunk:
                        break
                    yield chunk
            finally:
                response.close()
                response.release_conn()
        except S3Error as e:
            raise RuntimeError(f"Download failed: {e}") from e
        
    def list_objects(self, prefix: str = "") -> list[ObjectInfo]:
        try:
            objects = self.client.list_objects(self.bucket, prefix=prefix, recursive=True)
            return [
                ObjectInfo(
                    name=obj.object_name,
                    size=obj.size,
                    last_modified=str(obj.last_modified),
                    content_type=obj.content_type or "unknown",
                    etag=obj.etag,
                )
                for obj in objects
            ]
        except S3Error as e:
            raise RuntimeError(f"List failed: {e}") from e

    def get_info(self, name: str) -> ObjectInfo:
        try:
            obj = self.client.stat_object(self.bucket, name)
            return ObjectInfo(
                name=obj.object_name,
                size=obj.size,
                last_modified=str(obj.last_modified),
                content_type=obj.content_type or "unknown",
                etag=obj.etag,
            )
        except S3Error as e:
            raise RuntimeError(f"Stat failed: {e}") from e

    def delete_file(self, name: str) -> None:
        try:
            self.client.remove_object(self.bucket, name)
        except S3Error as e:
            raise RuntimeError(f"Delete failed: {e}") from e

    def exists(self, name: str) -> bool:
        try:
            self.client.stat_object(self.bucket, name)
            return True
        except S3Error:
            return False
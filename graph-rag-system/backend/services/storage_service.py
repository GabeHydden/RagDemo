import io
import hashlib
from abc import ABC, abstractmethod
from typing import BinaryIO, Optional
import boto3
from google.cloud import storage as gcs
from pathlib import Path

from ..config import settings


class StorageBackend(ABC):
    @abstractmethod
    async def upload(self, file_path: str, file_obj: BinaryIO) -> str:
        pass
    
    @abstractmethod
    async def download(self, file_path: str) -> BinaryIO:
        pass
    
    @abstractmethod
    async def delete(self, file_path: str) -> bool:
        pass
    
    @abstractmethod
    async def exists(self, file_path: str) -> bool:
        pass


class S3Storage(StorageBackend):
    def __init__(self):
        self.client = boto3.client(
            's3',
            aws_access_key_id=settings.aws_access_key_id,
            aws_secret_access_key=settings.aws_secret_access_key,
            region_name=settings.aws_region
        )
        self.bucket = settings.s3_bucket
    
    async def upload(self, file_path: str, file_obj: BinaryIO) -> str:
        try:
            self.client.upload_fileobj(file_obj, self.bucket, file_path)
            return f"s3://{self.bucket}/{file_path}"
        except Exception as e:
            raise Exception(f"S3 upload failed: {str(e)}")
    
    async def download(self, file_path: str) -> BinaryIO:
        try:
            obj = io.BytesIO()
            self.client.download_fileobj(self.bucket, file_path, obj)
            obj.seek(0)
            return obj
        except Exception as e:
            raise Exception(f"S3 download failed: {str(e)}")
    
    async def delete(self, file_path: str) -> bool:
        try:
            self.client.delete_object(Bucket=self.bucket, Key=file_path)
            return True
        except Exception:
            return False
    
    async def exists(self, file_path: str) -> bool:
        try:
            self.client.head_object(Bucket=self.bucket, Key=file_path)
            return True
        except:
            return False


class GCSStorage(StorageBackend):
    def __init__(self):
        self.client = gcs.Client(project=settings.gcp_project_id)
        self.bucket = self.client.bucket(settings.gcs_bucket)
    
    async def upload(self, file_path: str, file_obj: BinaryIO) -> str:
        try:
            blob = self.bucket.blob(file_path)
            blob.upload_from_file(file_obj)
            return f"gs://{settings.gcs_bucket}/{file_path}"
        except Exception as e:
            raise Exception(f"GCS upload failed: {str(e)}")
    
    async def download(self, file_path: str) -> BinaryIO:
        try:
            blob = self.bucket.blob(file_path)
            obj = io.BytesIO()
            blob.download_to_file(obj)
            obj.seek(0)
            return obj
        except Exception as e:
            raise Exception(f"GCS download failed: {str(e)}")
    
    async def delete(self, file_path: str) -> bool:
        try:
            blob = self.bucket.blob(file_path)
            blob.delete()
            return True
        except:
            return False
    
    async def exists(self, file_path: str) -> bool:
        blob = self.bucket.blob(file_path)
        return blob.exists()


class LocalStorage(StorageBackend):
    def __init__(self):
        # Use a local directory in the project
        self.base_path = Path("./storage/documents")
        self.base_path.mkdir(parents=True, exist_ok=True)
    
    async def upload(self, file_path: str, file_obj: BinaryIO) -> str:
        try:
            full_path = self.base_path / file_path
            full_path.parent.mkdir(parents=True, exist_ok=True)
            
            with open(full_path, 'wb') as f:
                f.write(file_obj.read())
            
            return str(full_path)
        except Exception as e:
            raise Exception(f"Local upload failed: {str(e)}")
    
    async def download(self, file_path: str) -> BinaryIO:
        try:
            full_path = self.base_path / file_path
            with open(full_path, 'rb') as f:
                return io.BytesIO(f.read())
        except Exception as e:
            raise Exception(f"Local download failed: {str(e)}")
    
    async def delete(self, file_path: str) -> bool:
        try:
            full_path = self.base_path / file_path
            full_path.unlink()
            return True
        except:
            return False
    
    async def exists(self, file_path: str) -> bool:
        full_path = self.base_path / file_path
        return full_path.exists()


class StorageService:
    def __init__(self):
        self.backend = self._get_backend()
    
    def _get_backend(self) -> StorageBackend:
        print(f"=== Storage backend setting: {settings.storage_backend} ===")
        if settings.storage_backend == "s3":
            return S3Storage()
        elif settings.storage_backend == "gcs":
            return GCSStorage()
        else:
            return LocalStorage()
    
    async def upload_document(
        self, 
        file_obj: BinaryIO, 
        environment_id: str, 
        document_id: str,
        file_extension: str
    ) -> tuple[str, str]:
        file_path = f"environments/{environment_id}/documents/{document_id}.{file_extension}"
        
        file_obj.seek(0)
        content = file_obj.read()
        content_hash = hashlib.sha256(content).hexdigest()
        file_obj.seek(0)
        
        storage_path = await self.backend.upload(file_path, file_obj)
        return storage_path, content_hash
    
    async def download_document(self, storage_path: str) -> BinaryIO:
        if storage_path.startswith("s3://"):
            file_path = storage_path.replace(f"s3://{settings.s3_bucket}/", "")
        elif storage_path.startswith("gs://"):
            file_path = storage_path.replace(f"gs://{settings.gcs_bucket}/", "")
        else:
            file_path = storage_path.replace(str(LocalStorage().base_path) + "/", "")
        
        return await self.backend.download(file_path)
    
    async def delete_document(self, storage_path: str) -> bool:
        if storage_path.startswith("s3://"):
            file_path = storage_path.replace(f"s3://{settings.s3_bucket}/", "")
        elif storage_path.startswith("gs://"):
            file_path = storage_path.replace(f"gs://{settings.gcs_bucket}/", "")
        else:
            file_path = storage_path.replace(str(LocalStorage().base_path) + "/", "")
            
        return await self.backend.delete(file_path)
from datetime import datetime
from typing import Dict, List, Optional, Any
from pydantic import BaseModel, Field
from enum import Enum

from .base import BaseModelWithId


class DocumentStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    PROCESSED = "processed"
    FAILED = "failed"


class DocumentType(str, Enum):
    PDF = "pdf"
    DOCX = "docx"
    TXT = "txt"
    MD = "md"
    HTML = "html"
    RTF = "rtf"


class DocumentMetadata(BaseModel):
    title: Optional[str] = None
    author: Optional[str] = None
    creation_date: Optional[datetime] = None
    modification_date: Optional[datetime] = None
    page_count: Optional[int] = None
    word_count: Optional[int] = None
    language: Optional[str] = None
    custom_metadata: Dict[str, Any] = Field(default_factory=dict)


class ProcessingProgress(BaseModel):
    total_chunks: int = 0
    processed_chunks: int = 0
    current_phase: str = "initializing"  # initializing, chunking, extracting, embedding, completed
    start_time: Optional[datetime] = None
    estimated_completion_time: Optional[datetime] = None
    processing_rate: float = 0.0  # chunks per second


class Document(BaseModelWithId):
    environment_id: str
    user_id: str
    filename: str
    file_type: DocumentType
    file_size: int
    storage_path: str
    content_hash: str
    status: DocumentStatus = DocumentStatus.PENDING
    metadata: DocumentMetadata = Field(default_factory=DocumentMetadata)
    processing_errors: Optional[List[str]] = None
    version: int = 1
    parent_document_id: Optional[str] = None


class DocumentChunk(BaseModelWithId):
    document_id: str
    chunk_index: int
    text: str
    start_char: int
    end_char: int
    page_number: Optional[int] = None
    section_heading: Optional[str] = None
    embedding: Optional[List[float]] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class DocumentUploadRequest(BaseModel):
    environment_id: str
    metadata: Optional[Dict[str, Any]] = None


class DocumentProcessingResult(BaseModel):
    document_id: str
    status: DocumentStatus
    chunks_created: int
    nodes_created: int
    edges_created: int
    processing_time: float
    errors: List[str] = Field(default_factory=list)
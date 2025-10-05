import io
from typing import List, Optional, BinaryIO
from datetime import datetime
import magic
import hashlib
from pathlib import Path

import pypdf
from docx import Document as DocxDocument
from bs4 import BeautifulSoup
import pytesseract
from PIL import Image
from striprtf.striprtf import rtf_to_text

from ..models import Document, DocumentStatus, DocumentType, DocumentMetadata, DocumentChunk
from ..config import settings
from .storage_service import StorageService


class DocumentProcessor:
    @staticmethod
    async def extract_text_from_pdf(file_obj: BinaryIO) -> tuple[str, DocumentMetadata]:
        reader = pypdf.PdfReader(file_obj)
        text = ""
        metadata = DocumentMetadata(page_count=len(reader.pages))
        
        for page in reader.pages:
            text += page.extract_text() + "\n"
        
        if reader.metadata:
            metadata.title = reader.metadata.get('/Title')
            metadata.author = reader.metadata.get('/Author')
            if reader.metadata.get('/CreationDate'):
                metadata.creation_date = reader.metadata.get('/CreationDate')
        
        metadata.word_count = len(text.split())
        return text, metadata
    
    @staticmethod
    async def extract_text_from_docx(file_obj: BinaryIO) -> tuple[str, DocumentMetadata]:
        doc = DocxDocument(file_obj)
        text = "\n".join([para.text for para in doc.paragraphs])
        
        metadata = DocumentMetadata(
            page_count=len(doc.sections),
            word_count=len(text.split())
        )
        
        if doc.core_properties:
            metadata.title = doc.core_properties.title
            metadata.author = doc.core_properties.author
            metadata.creation_date = doc.core_properties.created
            metadata.modification_date = doc.core_properties.modified
        
        return text, metadata
    
    @staticmethod
    async def extract_text_from_txt(file_obj: BinaryIO) -> tuple[str, DocumentMetadata]:
        text = file_obj.read().decode('utf-8', errors='replace')
        metadata = DocumentMetadata(
            word_count=len(text.split()),
            page_count=1
        )
        return text, metadata
    
    @staticmethod
    async def extract_text_from_html(file_obj: BinaryIO) -> tuple[str, DocumentMetadata]:
        html_content = file_obj.read().decode('utf-8', errors='replace')
        soup = BeautifulSoup(html_content, 'lxml')
        
        for script in soup(['script', 'style']):
            script.decompose()
        
        text = soup.get_text()
        lines = (line.strip() for line in text.splitlines())
        chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
        text = '\n'.join(chunk for chunk in chunks if chunk)
        
        metadata = DocumentMetadata(
            title=soup.find('title').string if soup.find('title') else None,
            word_count=len(text.split()),
            page_count=1
        )
        
        return text, metadata
    
    @staticmethod
    async def extract_text_from_rtf(file_obj: BinaryIO) -> tuple[str, DocumentMetadata]:
        rtf_content = file_obj.read().decode('utf-8', errors='replace')
        text = rtf_to_text(rtf_content)
        
        metadata = DocumentMetadata(
            word_count=len(text.split()),
            page_count=1  # RTF doesn't have explicit page structure
        )
        
        return text, metadata
    
    @staticmethod
    async def extract_text_with_ocr(file_obj: BinaryIO) -> tuple[str, DocumentMetadata]:
        image = Image.open(file_obj)
        text = pytesseract.image_to_string(image)
        
        metadata = DocumentMetadata(
            word_count=len(text.split()),
            page_count=1,
            custom_metadata={"ocr_processed": True}
        )
        
        return text, metadata


class DocumentService:
    def __init__(self):
        self.storage = StorageService()
        self.processor = DocumentProcessor()
    
    async def upload_document(
        self,
        file_obj: BinaryIO,
        filename: str,
        environment_id: str,
        user_id: str,
        metadata: Optional[dict] = None
    ) -> Document:
        file_extension = Path(filename).suffix[1:].lower()
        if file_extension not in settings.allowed_file_types:
            raise ValueError(f"File type {file_extension} not allowed")
        
        file_obj.seek(0, 2)
        file_size = file_obj.tell()
        file_obj.seek(0)
        
        if file_size > settings.max_file_size_mb * 1024 * 1024:
            raise ValueError(f"File size exceeds maximum of {settings.max_file_size_mb}MB")
        
        try:
            file_type = DocumentType(file_extension)
        except ValueError:
            file_type = DocumentType.TXT
        
        document = Document(
            environment_id=environment_id,
            user_id=user_id,
            filename=filename,
            file_type=file_type,
            file_size=file_size,
            storage_path="",  # Will be set after upload
            content_hash="",  # Will be set after upload
            status=DocumentStatus.PENDING
        )
        
        storage_path, content_hash = await self.storage.upload_document(
            file_obj, environment_id, document.id, file_extension
        )
        
        document.storage_path = storage_path
        document.content_hash = content_hash
        
        if metadata:
            document.metadata.custom_metadata = metadata
        
        return document
    
    async def process_document(self, document) -> tuple[str, DocumentMetadata]:
        document.status = DocumentStatus.PROCESSING
        
        try:
            file_obj = await self.storage.download_document(document.storage_path)
            
            # Handle both string and enum types
            file_type = document.file_type
            if isinstance(file_type, str):
                file_type = file_type.lower()
            else:
                file_type = file_type.value
            
            if file_type == 'pdf':
                text, metadata = await self.processor.extract_text_from_pdf(file_obj)
            elif file_type == 'docx':
                text, metadata = await self.processor.extract_text_from_docx(file_obj)
            elif file_type == 'txt':
                text, metadata = await self.processor.extract_text_from_txt(file_obj)
            elif file_type == 'html':
                text, metadata = await self.processor.extract_text_from_html(file_obj)
            elif file_type == 'md':
                text, metadata = await self.processor.extract_text_from_txt(file_obj)
            elif file_type == 'rtf':
                text, metadata = await self.processor.extract_text_from_rtf(file_obj)
            else:
                raise ValueError(f"Unsupported file type: {file_type}")
            
            if not text.strip():
                file_obj.seek(0)
                text, metadata = await self.processor.extract_text_with_ocr(file_obj)
            
            document.metadata = metadata
            document.status = DocumentStatus.PROCESSED
            document.updated_at = datetime.utcnow()
            
            return text, metadata
            
        except Exception as e:
            document.status = DocumentStatus.FAILED
            document.processing_errors = [str(e)]
            raise
    
    async def create_chunks(
        self, 
        document_id: str, 
        text: str,
        chunk_size: int = None,
        chunk_overlap: int = None
    ) -> List[DocumentChunk]:
        chunk_size = chunk_size or settings.chunk_size
        chunk_overlap = chunk_overlap or settings.chunk_overlap
        
        chunks = []
        start = 0
        chunk_index = 0
        
        while start < len(text):
            end = start + chunk_size
            
            if end < len(text):
                last_period = text.rfind('.', start, end)
                last_newline = text.rfind('\n', start, end)
                split_point = max(last_period, last_newline)
                
                if split_point > start:
                    end = split_point + 1
            
            chunk_text = text[start:end].strip()
            
            if chunk_text:
                chunk = DocumentChunk(
                    document_id=document_id,
                    chunk_index=chunk_index,
                    text=chunk_text,
                    start_char=start,
                    end_char=end
                )
                chunks.append(chunk)
                chunk_index += 1
            
            start = end - chunk_overlap if chunk_overlap > 0 else end
        
        return chunks
    
    async def delete_document(self, document: Document) -> bool:
        return await self.storage.delete_document(document.storage_path)
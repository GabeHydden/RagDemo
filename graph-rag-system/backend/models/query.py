from typing import List, Dict, Any, Optional
from datetime import datetime
from pydantic import BaseModel, Field

from .base import BaseModelWithId


class Query(BaseModelWithId):
    user_id: str
    environment_id: str
    query_text: str = Field(..., min_length=1, max_length=1000)
    response_text: str
    citations: List[Dict[str, Any]] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)
    processing_time_ms: Optional[float] = None
    
    class Config:
        json_schema_extra = {
            "example": {
                "query_text": "What is machine learning?",
                "response_text": "Machine learning is...",
                "citations": [
                    {
                        "index": 1,
                        "document_id": "doc-123",
                        "chunk_id": "chunk-456",
                        "text_preview": "Machine learning is a subset..."
                    }
                ],
                "metadata": {
                    "model": "gpt-4",
                    "temperature": 0.7,
                    "context_chunks_used": 5
                }
            }
        }


class QueryResponse(BaseModel):
    query: Query
    similar_queries: Optional[List[Query]] = None
    suggested_followups: Optional[List[str]] = None
from typing import Optional, List
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    # Application
    app_name: str = "Graph RAG System"
    debug: bool = Field(default=False)
    api_version: str = "v1"
    cors_origins: List[str] = Field(default=["http://localhost:3000"])
    
    # Server
    host: str = Field(default="0.0.0.0")
    port: int = Field(default=8000)
    workers: int = Field(default=4)
    
    # Database URLs
    neo4j_uri: str = Field(default="bolt://localhost:7687")
    neo4j_user: str = Field(default="neo4j")
    neo4j_password: str = Field(...)
    neo4j_database: str = Field(default="graph-rag")
    
    # Removed PostgreSQL and Redis - using Neo4J for all data storage
    
    # Cloud Storage
    storage_backend: str = Field(default="local", pattern="^(s3|gcs|local)$")
    aws_access_key_id: Optional[str] = Field(default=None)
    aws_secret_access_key: Optional[str] = Field(default=None)
    aws_region: str = Field(default="us-east-1")
    s3_bucket: str = Field(default="graph-rag-documents")
    
    gcp_project_id: Optional[str] = Field(default=None)
    gcs_bucket: Optional[str] = Field(default=None)
    
    # Vector Database
    vector_db_backend: str = Field(default="pinecone", pattern="^(pinecone|qdrant)$")
    pinecone_api_key: Optional[str] = Field(default=None)
    pinecone_environment: Optional[str] = Field(default=None)
    pinecone_index: str = Field(default="graph-rag-embeddings")
    
    qdrant_url: Optional[str] = Field(default=None)
    qdrant_api_key: Optional[str] = Field(default=None)
    qdrant_collection: str = Field(default="graph-rag-embeddings")
    
    # LLM Providers
    openai_api_key: Optional[str] = Field(default=None)
    anthropic_api_key: Optional[str] = Field(default=None)
    default_llm_provider: str = Field(default="openai", pattern="^(openai|anthropic)$")
    
    # Security
    secret_key: str = Field(...)
    algorithm: str = Field(default="HS256")
    access_token_expire_minutes: int = Field(default=60)
    refresh_token_expire_days: int = Field(default=7)
    
    # Celery removed - simplified architecture
    
    # Monitoring
    sentry_dsn: Optional[str] = Field(default=None)
    enable_metrics: bool = Field(default=True)
    
    # Document Processing
    max_file_size_mb: int = Field(default=100)
    allowed_file_types: List[str] = Field(
        default=["pdf", "docx", "txt", "md", "html", "rtf"]
    )
    chunk_size: int = Field(default=1000)
    chunk_overlap: int = Field(default=200)
    
    # Graph Settings
    max_graph_traversal_depth: int = Field(default=3)
    min_confidence_score: float = Field(default=0.5)
    
    # Embedding Settings
    embedding_model: str = Field(default="sentence-transformers/all-mpnet-base-v2")
    embedding_dimension: int = Field(default=768)
    
    # Rate Limiting
    rate_limit_per_minute: int = Field(default=60)
    rate_limit_per_hour: int = Field(default=1000)
    
    # Conversation Archival Settings
    conversation_stale_hours: int = Field(default=1, description="Hours before conversation is considered stale")
    archival_batch_size: int = Field(default=100, description="Number of conversations to process per batch")
    enable_automatic_archival: bool = Field(default=False, description="Enable automatic scheduled archival")
    archival_schedule_hours: int = Field(default=6, description="Run archival every N hours")


settings = Settings()
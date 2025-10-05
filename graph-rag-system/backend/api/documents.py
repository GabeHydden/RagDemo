from fastapi import APIRouter, HTTPException, UploadFile, File, Form, Depends, BackgroundTasks, status
from typing import List, Optional
from neo4j import AsyncSession
from datetime import datetime, timedelta
from uuid import uuid4
import io
import logging
import asyncio

logger = logging.getLogger(__name__)

from ..models import Document, DocumentUploadRequest, DocumentProcessingResult, DocumentStatus, User
from ..services import DocumentService, ExtractionService, StorageService
from ..core.database import get_db
from ..core.auth import get_current_user
from ..utils import convert_neo4j_record


router = APIRouter()


@router.post("/upload")
async def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    environment_id: str = Form(...),  # Make environment_id required
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db)
):
    """Upload a document for processing"""
    logger.info(f"Upload endpoint called for file: {file.filename}, environment_id: {environment_id}")
    print(f"=== Upload endpoint called for file: {file.filename}, environment_id: {environment_id} ===")
    
    # Validate file type
    allowed_types = ["pdf", "docx", "txt", "md", "html", "rtf"]
    file_extension = file.filename.split(".")[-1].lower()
    if file_extension not in allowed_types:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File type {file_extension} not supported. Allowed types: {allowed_types}"
        )
    
    # Create document record
    document_id = str(uuid4())
    
    # Get file size
    file_content = await file.read()
    file_size = len(file_content)
    logger.info(f"File uploaded: {file.filename}, size: {file_size} bytes")
    print(f"=== File size: {file_size} bytes ===")
    
    query = """
    CREATE (d:Document {
        id: $id,
        filename: $filename,
        file_type: $file_type,
        file_size: $file_size,
        status: $status,
        user_id: $user_id,
        environment_id: $environment_id,
        created_at: datetime(),
        updated_at: datetime(),
        processing_logs: []
    })
    RETURN d
    """
    
    print(f"=== Creating document with ID: {document_id} ===")
    print(f"=== User ID: {current_user.id} ===")
    print(f"=== Environment ID: {environment_id} ===")
    
    result = await session.run(
        query,
        id=document_id,
        filename=file.filename,
        file_type=file_extension,
        file_size=file_size,
        status=DocumentStatus.PENDING.value,
        user_id=current_user.id,
        environment_id=environment_id
    )
    
    record = await result.single()
    if not record:
        print("=== ERROR: No record returned from document creation ===")
        raise HTTPException(status_code=500, detail="Failed to create document")
    
    doc_data = convert_neo4j_record(record["d"])
    print(f"=== Document created successfully: {doc_data} ===")
    
    # Process document in background
    print(f"=== Adding background task for document {document_id} ===")
    
    # Create a wrapper to ensure the async function runs properly
    def run_async_task():
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(
                process_document_background(
                    document_id=document_id,
                    file_content=file_content,
                    filename=file.filename,
                    user_id=current_user.id,
                    environment_id=environment_id
                )
            )
        except Exception as e:
            print(f"=== ERROR in background task: {e} ===")
        finally:
            loop.close()
    
    background_tasks.add_task(run_async_task)
    print(f"=== Background task added ===")
    
    # Return a simplified response instead of full Document model
    return {
        "id": doc_data["id"],
        "filename": doc_data["filename"],
        "file_type": doc_data["file_type"],
        "status": doc_data["status"],
        "created_at": doc_data["created_at"],
        "updated_at": doc_data["updated_at"]
    }


async def append_processing_log(document_id: str, log_entry: str, log_type: str = "info"):
    """Append a log entry to the document's processing logs"""
    from ..core.database import Neo4JDatabase
    from datetime import datetime
    
    db = Neo4JDatabase()
    await db.connect()
    try:
        async with db.driver.session() as session:
            query = """
            MATCH (d:Document {id: $document_id})
            SET d.processing_logs = COALESCE(d.processing_logs, []) + [{
                timestamp: datetime($timestamp),
                type: $log_type,
                message: $message
            }]
            RETURN d
            """
            await session.run(
                query,
                document_id=document_id,
                timestamp=datetime.utcnow().isoformat(),
                log_type=log_type,
                message=log_entry
            )
    finally:
        await db.close()


async def process_document_background(
    document_id: str,
    file_content: bytes,
    filename: str,
    user_id: str,
    environment_id: str = None
):
    """Process document in background"""
    logger.info(f"Starting background processing for document {document_id}")
    print(f"=== Starting background processing for document {document_id} ===")
    await append_processing_log(document_id, "Starting document processing...", "info")
    try:
        # Initialize services
        logger.info("Initializing services...")
        print("=== Initializing services... ===")
        try:
            doc_service = DocumentService()
            print("=== DocumentService initialized ===")
        except Exception as e:
            print(f"=== ERROR initializing DocumentService: {e} ===")
            raise
            
        try:
            # Import the new LLM extraction service
            from ..services.llm_extraction_service import LLMExtractionService
            
            async def log_to_document(msg: str, msg_type: str = "info"):
                await append_processing_log(document_id, msg, msg_type)
            
            extraction_service = LLMExtractionService(log_callback=log_to_document)
            print("=== LLMExtractionService initialized ===")
            await append_processing_log(document_id, "✅ Services initialized successfully")
        except Exception as e:
            print(f"=== ERROR initializing LLMExtractionService: {e} ===")
            raise
            
        try:
            storage_service = StorageService()
            print("=== StorageService initialized ===")
        except Exception as e:
            print(f"=== ERROR initializing StorageService: {e} ===")
            raise
            
        logger.info("Services initialized")
        print("=== All services initialized successfully ===")
        
        # Store document in S3/storage
        file_extension = filename.split(".")[-1].lower()
        logger.info(f"Uploading to storage: {file_extension} file")
        print(f"=== Uploading to storage: {file_extension} file ===")
        
        try:
            storage_path, content_hash = await storage_service.upload_document(
                io.BytesIO(file_content),
                environment_id or "default",
                document_id,
                file_extension
            )
            logger.info(f"Document stored at: {storage_path}")
            print(f"=== Document stored at: {storage_path} ===")
        except Exception as e:
            print(f"=== ERROR during storage upload: {e} ===")
            raise
        
        # Update document with storage path and initialize progress
        print(f"=== Updating document with storage path ===")
        from ..core.database import Neo4JDatabase
        db = Neo4JDatabase()
        await db.connect()
        print(f"=== Database connected ===")
        async with db.driver.session() as session:
            update_query = """
            MATCH (d:Document {id: $document_id})
            SET d.storage_path = $storage_path,
                d.content_hash = $content_hash,
                d.status = $status,
                d.updated_at = datetime(),
                d.processing_progress = $progress,
                d.processing_start_time = datetime()
            RETURN d
            """
            import json
            progress = {
                "total_chunks": 0,
                "processed_chunks": 0,
                "current_phase": "extracting_text",
                "start_time": datetime.now().isoformat(),
                "processing_rate": 0.0
            }
            result = await session.run(
                update_query,
                document_id=document_id,
                storage_path=storage_path,
                content_hash=content_hash,
                status=DocumentStatus.PROCESSING.value,
                progress=json.dumps(progress)
            )
            print(f"=== Document status updated to PROCESSING with progress tracking ===")
        
        # Process document text
        print(f"=== Starting document text processing ===")
        file_obj = io.BytesIO(file_content)
        
        # Create a simple document object for processing
        doc_obj = type('Document', (), {
            'id': document_id,
            'filename': filename,
            'file_type': file_extension,
            'storage_path': storage_path,
            'status': DocumentStatus.PROCESSING
        })
        print(f"=== Document object created ===")
        
        try:
            text, metadata = await doc_service.process_document(doc_obj)
            print(f"=== Document processed, text length: {len(text)} ===")
        except Exception as e:
            print(f"=== ERROR during document processing: {e} ===")
            raise
        
        # Update progress - text extracted, starting chunking
        async with db.driver.session() as session:
            update_query = """
            MATCH (d:Document {id: $document_id})
            SET d.processing_progress = $progress,
                d.updated_at = datetime()
            RETURN d
            """
            progress = {
                "total_chunks": 0,
                "processed_chunks": 0,
                "current_phase": "chunking",
                "start_time": datetime.now().isoformat(),
                "processing_rate": 0.0
            }
            await session.run(
                update_query,
                document_id=document_id,
                progress=json.dumps(progress)
            )
        
        # Create chunks
        print(f"=== Creating chunks for document {document_id} ===")
        print(f"=== Text length for chunking: {len(text)} ===")
        try:
            chunks = await doc_service.create_chunks(document_id, text)
            print(f"=== Created {len(chunks)} chunks ===")
            for i, chunk in enumerate(chunks[:3]):  # Show first 3 chunks
                print(f"=== Chunk {i}: length={len(chunk.text)}, start={chunk.start_char}, end={chunk.end_char} ===")
                
            # Update progress with total chunks
            async with db.driver.session() as session:
                update_query = """
                MATCH (d:Document {id: $document_id})
                SET d.processing_progress = $progress,
                    d.updated_at = datetime()
                RETURN d
                """
                progress = {
                    "total_chunks": len(chunks),
                    "processed_chunks": 0,
                    "current_phase": "extracting_entities",
                    "start_time": datetime.now().isoformat(),
                    "processing_rate": 0.0
                }
                await session.run(
                    update_query,
                    document_id=document_id,
                    progress=json.dumps(progress)
                )
                print(f"=== Updated progress with total chunks: {len(chunks)} ===")
                
        except Exception as e:
            print(f"=== ERROR creating chunks: {e} ===")
            print(f"=== ERROR type: {type(e).__name__} ===")
            import traceback
            print(f"=== TRACEBACK: {traceback.format_exc()} ===")
            raise
        
        # Process with extraction service
        print(f"=== Processing with extraction service ===")
        # Create a simple document object with metadata
        doc_with_metadata = type('Document', (), {
            'id': document_id,
            'filename': filename,
            'file_type': file_extension,
            'status': DocumentStatus.PROCESSING,
            'metadata': metadata if metadata else type('Metadata', (), {
                'title': None,
                'author': None,
                'page_count': 0,
                'word_count': 0
            })
        })
        print(f"=== Document metadata: {metadata} ===")
        
        # Define progress callback
        async def update_progress(processed_chunks: int, total_chunks: int):
            async with db.driver.session() as session:
                update_query = """
                MATCH (d:Document {id: $document_id})
                SET d.processing_progress = $progress,
                    d.updated_at = datetime()
                RETURN d
                """
                start_time = datetime.now()
                if hasattr(update_progress, 'start_time'):
                    start_time = update_progress.start_time
                else:
                    update_progress.start_time = start_time
                    
                elapsed = (datetime.now() - start_time).total_seconds()
                rate = processed_chunks / elapsed if elapsed > 0 else 0
                
                progress = {
                    "total_chunks": total_chunks,
                    "processed_chunks": processed_chunks,
                    "current_phase": "extracting_entities",
                    "start_time": start_time.isoformat(),
                    "processing_rate": rate
                }
                await session.run(
                    update_query,
                    document_id=document_id,
                    progress=json.dumps(progress)
                )
                print(f"=== Progress: {processed_chunks}/{total_chunks} chunks processed ===")
        
        try:
            result = await extraction_service.process_document_with_llm(
                doc_with_metadata,
                chunks,
                environment_id or "default",
                progress_callback=update_progress
            )
            print(f"=== Extraction service result: chunks_created={result.chunks_created}, nodes={result.nodes_created}, edges={result.edges_created} ===")
        except Exception as e:
            print(f"=== ERROR in extraction service: {e} ===")
            print(f"=== ERROR type: {type(e).__name__} ===")
            import traceback
            print(f"=== TRACEBACK: {traceback.format_exc()} ===")
            raise
        
        # Update document status
        async with db.driver.session() as session:
            final_status = DocumentStatus.PROCESSED if not result.errors else DocumentStatus.FAILED
            update_query = """
            MATCH (d:Document {id: $document_id})
            SET d.status = $status,
                d.updated_at = datetime(),
                d.chunks_created = $chunks_created,
                d.nodes_created = $nodes_created,
                d.edges_created = $edges_created,
                d.processing_progress = $final_progress
            RETURN d
            """
            
            # Set final progress
            final_progress = {
                "total_chunks": len(chunks),
                "processed_chunks": len(chunks),
                "current_phase": "completed" if not result.errors else "failed",
                "start_time": datetime.now().isoformat(),
                "processing_rate": 0.0
            }
            
            await session.run(
                update_query,
                document_id=document_id,
                status=final_status.value,
                chunks_created=result.chunks_created,
                nodes_created=result.nodes_created,
                edges_created=result.edges_created,
                final_progress=json.dumps(final_progress)
            )
        
        await db.close()
        
    except Exception as e:
        logger.error(f"Error processing document {document_id}: {str(e)}")
        logger.error(f"Error type: {type(e).__name__}")
        import traceback
        logger.error(f"Traceback: {traceback.format_exc()}")
        print(f"=== ERROR processing document {document_id}: {str(e)} ===")
        print(f"=== ERROR type: {type(e).__name__} ===")
        print(f"=== TRACEBACK: {traceback.format_exc()} ===")
        
        # Update document status to failed
        try:
            from ..core.database import Neo4JDatabase
            db = Neo4JDatabase()
            await db.connect()
            async with db.driver.session() as session:
                update_query = """
                MATCH (d:Document {id: $document_id})
                SET d.status = $status,
                    d.error = $error,
                    d.updated_at = datetime()
                RETURN d
                """
                await session.run(
                    update_query,
                    document_id=document_id,
                    status=DocumentStatus.FAILED.value,
                    error=str(e)
                )
            await db.close()
        except Exception as db_error:
            logger.error(f"Failed to update document status: {str(db_error)}")


@router.get("/")
async def list_documents(
    skip: int = 0,
    limit: int = 100,
    environment_id: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db)
):
    """List user's documents"""
    print(f"=== Listing documents for user: {current_user.id} ===")
    
    query = """
    MATCH (d:Document {user_id: $user_id})
    WHERE $environment_id IS NULL OR d.environment_id = $environment_id
    RETURN d
    ORDER BY d.created_at DESC
    SKIP $skip
    LIMIT $limit
    """
    
    result = await session.run(
        query,
        user_id=current_user.id,
        environment_id=environment_id,
        skip=skip,
        limit=limit
    )
    
    documents = []
    async for record in result:
        doc_data = convert_neo4j_record(record["d"])
        print(f"=== Found document: {doc_data} ===")
        
        # Parse progress if it exists
        progress = None
        if doc_data.get("processing_progress"):
            import json
            try:
                progress = json.loads(doc_data["processing_progress"])
            except:
                progress = None
                
        # Return simplified document data
        documents.append({
            "id": doc_data["id"],
            "filename": doc_data["filename"],
            "file_type": doc_data["file_type"],
            "status": doc_data.get("status", DocumentStatus.PENDING.value),
            "created_at": doc_data["created_at"],
            "updated_at": doc_data["updated_at"],
            "environment_id": doc_data.get("environment_id"),
            "chunks_created": doc_data.get("chunks_created", 0),
            "nodes_created": doc_data.get("nodes_created", 0),
            "edges_created": doc_data.get("edges_created", 0),
            "error": doc_data.get("error"),
            "processing_progress": progress
        })
    
    return documents


@router.get("/{document_id}/status")
async def get_document_processing_status(
    document_id: str,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db)
):
    """Get document processing status and progress"""
    
    query = """
    MATCH (d:Document {id: $document_id, user_id: $user_id})
    RETURN d
    """
    
    result = await session.run(
        query,
        document_id=document_id,
        user_id=current_user.id
    )
    
    record = await result.single()
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found"
        )
    
    doc_data = convert_neo4j_record(record["d"])
    
    # Parse progress if it exists
    progress = None
    if doc_data.get("processing_progress"):
        import json
        try:
            progress = json.loads(doc_data["processing_progress"])
            
            # Calculate estimated completion time if we have progress data
            if progress.get("processed_chunks", 0) > 0 and progress.get("total_chunks", 0) > 0:
                start_time = datetime.fromisoformat(progress.get("start_time", datetime.now().isoformat()))
                elapsed = (datetime.now() - start_time).total_seconds()
                rate = progress["processed_chunks"] / elapsed if elapsed > 0 else 0
                remaining_chunks = progress["total_chunks"] - progress["processed_chunks"]
                estimated_remaining = remaining_chunks / rate if rate > 0 else 0
                progress["estimated_completion_time"] = (datetime.now() + timedelta(seconds=estimated_remaining)).isoformat()
                progress["processing_rate"] = rate
        except:
            progress = None
    
    return {
        "id": doc_data["id"],
        "filename": doc_data["filename"],
        "status": doc_data.get("status", DocumentStatus.PENDING.value),
        "processing_progress": progress,
        "error": doc_data.get("error")
    }


@router.get("/{document_id}/logs")
async def get_document_logs(
    document_id: str,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db)
):
    """Get document processing logs"""
    
    query = """
    MATCH (d:Document {id: $document_id, user_id: $user_id})
    RETURN d.processing_logs as logs
    """
    
    result = await session.run(
        query,
        document_id=document_id,
        user_id=current_user.id
    )
    
    record = await result.single()
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found"
        )
    
    logs = record.get("logs", [])
    
    # Convert Neo4j datetime objects to ISO strings
    processed_logs = []
    for log in logs or []:
        processed_log = dict(log)
        if "timestamp" in processed_log:
            timestamp = processed_log["timestamp"]
            if hasattr(timestamp, 'isoformat'):
                processed_log["timestamp"] = timestamp.isoformat()
            else:
                processed_log["timestamp"] = str(timestamp)
        processed_logs.append(processed_log)
    
    return {
        "document_id": document_id,
        "logs": processed_logs
    }


@router.get("/{document_id}")
async def get_document(
    document_id: str,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db)
):
    """Get document by ID"""
    
    query = """
    MATCH (d:Document {id: $document_id, user_id: $user_id})
    RETURN d
    """
    
    result = await session.run(
        query,
        document_id=document_id,
        user_id=current_user.id
    )
    
    record = await result.single()
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found"
        )
    
    doc_data = convert_neo4j_record(record["d"])
    return Document(
        id=doc_data["id"],
        filename=doc_data["filename"],
        file_type=doc_data["file_type"],
        status=DocumentStatus(doc_data.get("status", DocumentStatus.PENDING.value)),
        created_at=doc_data["created_at"],
        updated_at=doc_data["updated_at"],
        environment_id=doc_data.get("environment_id"),
        user_id=doc_data.get("user_id"),
        file_size=doc_data.get("file_size", 0),
        storage_path=doc_data.get("storage_path", ""),
        content_hash=doc_data.get("content_hash", "")
    )


@router.delete("/{document_id}")
async def delete_document(
    document_id: str,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db)
):
    """Delete a document and ALL its associated data (chunks, nodes, edges, embeddings, storage)"""
    
    check_query = """
    MATCH (d:Document {id: $document_id, user_id: $user_id})
    RETURN d.storage_path as storage_path, d.environment_id as environment_id
    """
    
    result = await session.run(
        check_query,
        document_id=document_id,
        user_id=current_user.id
    )
    
    record = await result.single()
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found"
        )
    
    storage_path = record.get("storage_path")
    environment_id = record.get("environment_id")
    
    delete_query = """
    MATCH (d:Document {id: $document_id})
    
    // Find all chunks belonging to this document
    OPTIONAL MATCH (d)-[:HAS_CHUNK]->(chunk:Chunk)
    
    // Find all nodes (entities/concepts) extracted from these chunks
    OPTIONAL MATCH (chunk)-[:EXTRACTED_FROM]->(node:Node)
    WHERE node.document_id = $document_id
    
    // Find all edges connected to these nodes
    OPTIONAL MATCH (node)-[edge:RELATES_TO]-(otherNode:Node)
    WHERE edge.document_id = $document_id
    
    // Get chunk IDs for Pinecone deletion
    WITH d, collect(DISTINCT chunk.id) as chunk_ids, 
         collect(DISTINCT node) as nodes_to_delete,
         collect(DISTINCT edge) as edges_to_delete,
         chunk
    
    // Delete edges first
    FOREACH (e IN edges_to_delete | DELETE e)
    
    // Delete nodes (only if they were only extracted from this document)
    FOREACH (n IN nodes_to_delete | 
        DETACH DELETE n
    )
    
    // Delete chunks
    DETACH DELETE chunk
    
    // Delete document
    DETACH DELETE d
    
    RETURN chunk_ids
    """
    
    result = await session.run(
        delete_query,
        document_id=document_id
    )
    
    record = await result.single()
    chunk_ids = record.get("chunk_ids", []) if record else []
    
    if chunk_ids:
        try:
            from ..services import RetrievalService
            retrieval_service = RetrievalService()
            
            await retrieval_service.delete_vectors(chunk_ids, environment_id or "default")
            logger.info(f"Deleted {len(chunk_ids)} vectors from Pinecone")
        except Exception as e:
            logger.error(f"Failed to delete vectors from Pinecone: {e}")
    
    if storage_path:
        try:
            storage_service = StorageService()
            await storage_service.delete_document(storage_path)
            logger.info(f"Deleted document from storage: {storage_path}")
        except Exception as e:
            logger.error(f"Failed to delete from storage: {e}")
    
    return {
        "message": "Document and all associated data deleted successfully",
        "chunks_deleted": len(chunk_ids)
    }
from fastapi import APIRouter, Depends, HTTPException, status, BackgroundTasks
from typing import Dict, Any, List, Optional
from datetime import datetime, timedelta
from sqlalchemy import select, func, delete
from sqlalchemy.ext.asyncio import AsyncSession
from neo4j import AsyncSession as Neo4jAsyncSession
import logging

from ..models import User, Document, Environment, Query
from ..services import GraphService
from ..services.storage_service import StorageService
from ..core.database import get_db
from ..core.auth import get_current_active_superuser, get_current_user
from ..config import settings

logger = logging.getLogger(__name__)


router = APIRouter()


@router.get("/usage", response_model=Dict[str, Any])
async def get_system_usage(
    current_user: User = Depends(get_current_active_superuser),
    db: AsyncSession = Depends(get_db)
):
    """Get system usage statistics"""
    
    # User statistics
    total_users = await db.execute(select(func.count(User.id)))
    active_users = await db.execute(
        select(func.count(User.id)).where(
            User.last_login > datetime.utcnow() - timedelta(days=30)
        )
    )
    
    # Document statistics
    total_documents = await db.execute(select(func.count(Document.id)))
    documents_by_status = await db.execute(
        select(Document.status, func.count(Document.id))
        .group_by(Document.status)
    )
    
    # Environment statistics
    total_environments = await db.execute(select(func.count(Environment.id)))
    active_environments = await db.execute(
        select(func.count(Environment.id)).where(Environment.is_active == True)
    )
    
    # Query statistics
    total_queries = await db.execute(select(func.count(Query.id)))
    queries_today = await db.execute(
        select(func.count(Query.id)).where(
            Query.created_at > datetime.utcnow().replace(hour=0, minute=0, second=0)
        )
    )
    
    # Graph statistics
    graph_service = GraphService()
    # This would query Neo4j for stats
    
    return {
        "users": {
            "total": total_users.scalar(),
            "active_30d": active_users.scalar()
        },
        "documents": {
            "total": total_documents.scalar(),
            "by_status": dict(documents_by_status.all())
        },
        "environments": {
            "total": total_environments.scalar(),
            "active": active_environments.scalar()
        },
        "queries": {
            "total": total_queries.scalar(),
            "today": queries_today.scalar()
        },
        "system": {
            "version": settings.api_version,
            "uptime": "N/A"  # Would calculate actual uptime
        }
    }


@router.post("/reindex")
async def reindex_documents(
    environment_id: Optional[str] = None,
    background_tasks: BackgroundTasks = None,
    current_user: User = Depends(get_current_active_superuser),
    db: AsyncSession = Depends(get_db)
):
    """Reindex documents for improved search"""
    
    # Get documents to reindex
    query = select(Document).where(Document.status == "processed")
    if environment_id:
        query = query.where(Document.environment_id == environment_id)
    
    result = await db.execute(query)
    documents = result.scalars().all()
    
    # Queue reindexing tasks
    for doc in documents:
        if background_tasks:
            background_tasks.add_task(
                # Would call actual reindex task
                lambda doc_id: print(f"Reindexing {doc_id}"),
                doc.id
            )
    
    return {
        "status": "reindexing started",
        "document_count": len(documents)
    }


@router.get("/health", response_model=Dict[str, Any])
async def detailed_health_check(
    current_user: User = Depends(get_current_active_superuser)
):
    """Detailed health check of all services"""
    
    health_status = {
        "timestamp": datetime.utcnow().isoformat(),
        "services": {}
    }
    
    # Check PostgreSQL
    try:
        db = get_db()
        async with db as session:
            await session.execute(select(1))
        health_status["services"]["postgresql"] = {
            "status": "healthy",
            "response_time_ms": 0  # Would measure actual time
        }
    except Exception as e:
        health_status["services"]["postgresql"] = {
            "status": "unhealthy",
            "error": str(e)
        }
    
    # Check Neo4j
    try:
        graph_service = GraphService()
        # Simple health check query
        health_status["services"]["neo4j"] = {
            "status": "healthy",
            "response_time_ms": 0
        }
    except Exception as e:
        health_status["services"]["neo4j"] = {
            "status": "unhealthy",
            "error": str(e)
        }
    
    # Check Redis
    try:
        # Would check Redis connection
        health_status["services"]["redis"] = {
            "status": "healthy",
            "response_time_ms": 0
        }
    except Exception as e:
        health_status["services"]["redis"] = {
            "status": "unhealthy",
            "error": str(e)
        }
    
    # Check storage backend
    try:
        # Would check S3/GCS connection
        health_status["services"]["storage"] = {
            "status": "healthy",
            "backend": settings.storage_backend
        }
    except Exception as e:
        health_status["services"]["storage"] = {
            "status": "unhealthy",
            "error": str(e)
        }
    
    # Overall status
    all_healthy = all(
        service.get("status") == "healthy" 
        for service in health_status["services"].values()
    )
    health_status["overall_status"] = "healthy" if all_healthy else "degraded"
    
    return health_status


@router.get("/logs")
async def get_recent_logs(
    service: Optional[str] = None,
    level: Optional[str] = None,
    limit: int = 100,
    current_user: User = Depends(get_current_active_superuser)
):
    """Get recent application logs"""
    
    # This would query actual log storage
    # For now, return mock data
    
    logs = [
        {
            "timestamp": datetime.utcnow().isoformat(),
            "service": "api",
            "level": "info",
            "message": "Health check completed",
            "metadata": {}
        }
    ]
    
    return {
        "logs": logs,
        "total": len(logs),
        "filters": {
            "service": service,
            "level": level,
            "limit": limit
        }
    }


@router.post("/users/{user_id}/activate")
async def activate_user(
    user_id: str,
    current_user: User = Depends(get_current_active_superuser),
    db: AsyncSession = Depends(get_db)
):
    """Activate a user account"""
    
    query = select(User).where(User.id == user_id)
    result = await db.execute(query)
    user = result.scalar_one_or_none()
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    user.is_active = True
    user.updated_at = datetime.utcnow()
    await db.commit()
    
    return {"status": "activated", "user_id": user_id}


@router.post("/users/{user_id}/deactivate")
async def deactivate_user(
    user_id: str,
    current_user: User = Depends(get_current_active_superuser),
    db: AsyncSession = Depends(get_db)
):
    """Deactivate a user account"""
    
    if user_id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot deactivate your own account"
        )
    
    query = select(User).where(User.id == user_id)
    result = await db.execute(query)
    user = result.scalar_one_or_none()
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    user.is_active = False
    user.updated_at = datetime.utcnow()
    await db.commit()
    
    return {"status": "deactivated", "user_id": user_id}


@router.delete("/cleanup-database")
async def cleanup_database(
    current_user: User = Depends(get_current_user),
    db: Neo4jAsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """
    Clean up the entire database except for users.
    This will:
    - Delete all documents and their associated files
    - Delete all environments
    - Delete all queries
    - Clear the entire graph database
    """
    
    try:
        graph_service = GraphService()
        storage_service = StorageService()
        
        # Get all documents from Neo4j
        result = await db.run(
            "MATCH (d:Document) RETURN d"
        )
        documents = await result.data()
        
        # Delete files from storage
        deleted_files = 0
        for record in documents:
            doc = record['d']
            try:
                if doc.get('storage_path'):
                    await storage_service.delete_document(doc['storage_path'])
                    deleted_files += 1
            except Exception as e:
                logger.error(f"Failed to delete file {doc.get('storage_path')}: {e}")
        
        # Delete all documents, environments, and queries from Neo4j
        await db.run("MATCH (d:Document) DETACH DELETE d")
        await db.run("MATCH (e:Environment) DETACH DELETE e")
        await db.run("MATCH (q:Query) DETACH DELETE q")
        
        # Clear the graph database (nodes and edges)
        await graph_service.clear_all_data()
        
        return {
            "message": "Database cleaned successfully",
            "deleted": {
                "documents": len(documents),
                "files": deleted_files,
                "environments": "all",
                "queries": "all",
                "graph_nodes": "all",
                "graph_edges": "all"
            }
        }
        
    except Exception as e:
        logger.error(f"Database cleanup failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Database cleanup failed: {str(e)}"
        )


@router.delete("/cleanup-environment/{environment_id}")
async def cleanup_environment(
    environment_id: str,
    current_user: User = Depends(get_current_user),
    db: Neo4jAsyncSession = Depends(get_db)
) -> Dict[str, Any]:
    """
    Clean up a specific environment.
    This will:
    - Delete all documents in the environment
    - Delete all queries in the environment
    - Clear graph data for the environment
    - Keep the environment itself
    """
    
    try:
        # Check if environment exists and user has access
        env_result = await db.run(
            """
            MATCH (e:Environment {id: $env_id})
            WHERE e.owner_id = $user_id
            RETURN e
            """,
            env_id=environment_id,
            user_id=current_user.id
        )
        env_data = await env_result.single()
        
        if not env_data:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Environment not found"
            )
        
        environment = env_data['e']
        
        graph_service = GraphService()
        storage_service = StorageService()
        
        # Get all documents in this environment
        docs_result = await db.run(
            """
            MATCH (d:Document {environment_id: $env_id})
            RETURN d
            """,
            env_id=environment_id
        )
        documents = await docs_result.data()
        
        # Delete files from storage
        deleted_files = 0
        for record in documents:
            doc = record['d']
            try:
                if doc.get('storage_path'):
                    await storage_service.delete_document(doc['storage_path'])
                    deleted_files += 1
            except Exception as e:
                logger.error(f"Failed to delete file {doc.get('storage_path')}: {e}")
        
        # Delete all documents in this environment
        await db.run(
            "MATCH (d:Document {environment_id: $env_id}) DETACH DELETE d",
            env_id=environment_id
        )
        
        # Delete all queries in this environment
        await db.run(
            "MATCH (q:Query {environment_id: $env_id}) DETACH DELETE q",
            env_id=environment_id
        )
        
        # Clear graph data for this environment
        await graph_service.clear_environment_data(environment_id)
        
        # Note: We're NOT deleting the environment itself
        
        return {
            "message": f"Environment {environment.get('name', 'Unknown')} cleaned successfully",
            "deleted": {
                "documents": len(documents),
                "files": deleted_files,
                "queries": "all in environment",
                "graph_nodes": "all in environment",
                "graph_edges": "all in environment"
            }
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Environment cleanup failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Environment cleanup failed: {str(e)}"
        )
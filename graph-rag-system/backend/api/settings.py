from fastapi import APIRouter, HTTPException, Depends, status
from typing import Dict, Any
from neo4j import AsyncSession
import asyncio

from ..models import User
from ..core.database import get_db
from ..core.auth import get_current_user
from ..services import StorageService
from ..config import settings

router = APIRouter()


@router.delete("/clear-all")
async def clear_all_data(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db)
):
    """Clear all documents, graph data, and storage files (preserves users)"""
    print(f"=== User {current_user.id} requested to clear all data ===")
    
    try:
        # 1. Get all documents to delete their storage files
        doc_query = """
        MATCH (d:Document)
        RETURN d.storage_path as storage_path
        """
        result = await session.run(doc_query)
        storage_paths = []
        async for record in result:
            if record["storage_path"]:
                storage_paths.append(record["storage_path"])
        
        print(f"=== Found {len(storage_paths)} documents to delete from storage ===")
        
        # 2. Delete files from storage
        storage_service = StorageService()
        deleted_files = 0
        failed_files = []
        
        for path in storage_paths:
            try:
                if await storage_service.delete_document(path):
                    deleted_files += 1
                else:
                    failed_files.append(path)
            except Exception as e:
                print(f"=== Failed to delete {path}: {e} ===")
                failed_files.append(path)
        
        print(f"=== Deleted {deleted_files} files from storage ===")
        if failed_files:
            print(f"=== Failed to delete {len(failed_files)} files ===")
        
        # 3. Delete all graph data except users
        delete_queries = [
            # Delete all relationships first
            "MATCH ()-[r:EDGE]->() DELETE r",
            
            # Delete all nodes except User nodes
            "MATCH (n:Node) DELETE n",
            "MATCH (d:Document) DELETE d",
            "MATCH (e:Environment) DELETE e",
            "MATCH (q:Query) DELETE q",
            
            # Note: We preserve User nodes and their relationships
        ]
        
        for query in delete_queries:
            print(f"=== Executing: {query} ===")
            await session.run(query)
        
        # 4. Get statistics
        stats_query = """
        MATCH (n)
        RETURN labels(n)[0] as label, count(n) as count
        """
        result = await session.run(stats_query)
        remaining_nodes = {}
        async for record in result:
            remaining_nodes[record["label"]] = record["count"]
        
        print(f"=== Remaining nodes after cleanup: {remaining_nodes} ===")
        
        return {
            "success": True,
            "message": "All data cleared successfully",
            "details": {
                "documents_deleted": len(storage_paths),
                "files_deleted": deleted_files,
                "files_failed": len(failed_files),
                "remaining_nodes": remaining_nodes
            }
        }
        
    except Exception as e:
        print(f"=== ERROR during clear all: {e} ===")
        import traceback
        print(f"=== TRACEBACK: {traceback.format_exc()} ===")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to clear all data: {str(e)}"
        )


@router.get("/stats")
async def get_system_stats(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db)
):
    """Get system statistics"""
    try:
        # Get node counts
        stats_query = """
        MATCH (n)
        RETURN labels(n)[0] as label, count(n) as count
        """
        result = await session.run(stats_query)
        node_counts = {}
        async for record in result:
            node_counts[record["label"]] = record["count"]
        
        # Get relationship count
        rel_query = """
        MATCH ()-[r]->()
        RETURN count(r) as count
        """
        result = await session.run(rel_query)
        record = await result.single()
        rel_count = record["count"] if record else 0
        
        # Get storage info
        storage_info = {
            "backend": settings.storage_backend,
            "bucket": settings.s3_bucket if settings.storage_backend == "s3" else "local"
        }
        
        return {
            "nodes": node_counts,
            "relationships": rel_count,
            "storage": storage_info,
            "database": {
                "type": "Neo4j",
                "uri": settings.neo4j_uri
            }
        }
        
    except Exception as e:
        print(f"=== ERROR getting stats: {e} ===")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get system stats: {str(e)}"
        )
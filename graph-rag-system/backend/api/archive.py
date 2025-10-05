from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from typing import Dict, Any

from ..core.auth import get_current_user
from ..models.user import User
from ..services.conversation_archiver import ConversationArchiver
import logging

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/archive/conversations/run")
async def run_conversation_archival(
    dry_run: bool = True,
    background_tasks: BackgroundTasks = None,
    current_user: User = Depends(get_current_user)
):
    """
    Manually trigger the conversation archival process.
    
    Args:
        dry_run: If True, only report what would be archived
        
    Returns:
        Summary of the archival process or task ID if run in background
    """
    try:
        # Check if user is admin (you may want to add this check)
        # if not current_user.is_admin:
        #     raise HTTPException(status_code=403, detail="Admin access required")
        
        archiver = ConversationArchiver()
        
        if dry_run:
            # Run synchronously for dry run
            result = await archiver.run_archival_process(dry_run=True)
            return result
        else:
            # For actual archival, run in background
            if background_tasks:
                background_tasks.add_task(
                    archiver.run_archival_process,
                    dry_run=False
                )
                return {
                    "message": "Archival process started in background",
                    "status": "running"
                }
            else:
                # Run synchronously if no background tasks available
                result = await archiver.run_archival_process(dry_run=False)
                return result
                
    except Exception as e:
        logger.error(f"Error in archival endpoint: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/archive/conversations/status")
async def get_archival_status(
    hours: int = 1,
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Check the status of conversations eligible for archival.
    
    Args:
        hours: Hours to consider for stale conversations
        
    Returns:
        Status information about archivable conversations
    """
    try:
        archiver = ConversationArchiver(stale_hours=hours)
        conversations = await archiver.find_stale_conversations(limit=10)
        
        total_queries = sum(c['query_count'] for c in conversations)
        
        return {
            "stale_hours": hours,
            "conversations_found": len(conversations),
            "total_queries": total_queries,
            "sample_conversations": [
                {
                    "user_id": c['user_id'][:8] + "...",  # Truncate for privacy
                    "environment_id": c['environment_id'][:8] + "...",
                    "query_count": c['query_count'],
                    "last_updated": c['last_updated'].isoformat()
                }
                for c in conversations[:5]  # Show first 5 as sample
            ]
        }
        
    except Exception as e:
        logger.error(f"Error checking archival status: {e}")
        raise HTTPException(status_code=500, detail=str(e))
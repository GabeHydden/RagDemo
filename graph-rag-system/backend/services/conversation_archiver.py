import asyncio
import logging
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional
from io import BytesIO
import json

from ..models import Query, Document, DocumentType, DocumentStatus
from ..core.database import db
from .document_service import DocumentService
from .llm_extraction_service import LLMExtractionService
from ..config import settings

logger = logging.getLogger(__name__)


class ConversationArchiver:
    """Service to archive old conversations into the document/graph system."""
    
    def __init__(self, 
                 stale_hours: int = 1,
                 batch_size: int = 100):
        """
        Initialize the ConversationArchiver.
        
        Args:
            stale_hours: Hours after which a conversation is considered stale
            batch_size: Number of conversations to process in a batch
        """
        self.stale_hours = stale_hours
        self.batch_size = batch_size
        self.document_service = DocumentService()
        self.extraction_service = LLMExtractionService()
    
    async def find_stale_conversations(self, 
                                     limit: Optional[int] = None) -> List[Dict[str, Any]]:
        """
        Find conversations that haven't been updated in the specified time period.
        
        Returns:
            List of conversation groups (user_id, environment_id, queries)
        """
        try:
            stale_time = datetime.utcnow() - timedelta(hours=self.stale_hours)
            
            async with db.session() as session:
                # Query for stale conversations grouped by user and environment
                cypher = """
                MATCH (q:Query)
                WHERE q.updated_at < $stale_time
                  AND (q.archived IS NULL OR q.archived = false)
                WITH q.user_id as user_id, 
                     q.environment_id as environment_id,
                     COLLECT({
                         id: q.id,
                         query_text: q.query_text,
                         response_text: q.response_text,
                         created_at: q.created_at,
                         updated_at: q.updated_at,
                         metadata: q.metadata
                     }) as queries
                RETURN user_id, 
                       environment_id,
                       SIZE(queries) as query_count,
                       MAX([q IN queries | q.updated_at])[0] as last_updated,
                       queries
                ORDER BY last_updated
                """
                
                if limit:
                    cypher += f" LIMIT {limit}"
                
                result = await session.run(
                    cypher,
                    stale_time=stale_time.isoformat()
                )
                
                conversations = []
                async for record in result:
                    conversations.append({
                        "user_id": record["user_id"],
                        "environment_id": record["environment_id"],
                        "last_updated": record["last_updated"],
                        "query_count": record["query_count"],
                        "queries": record["queries"]
                    })
                
                logger.info(f"Found {len(conversations)} stale conversation groups")
                return conversations
                
        except Exception as e:
            logger.error(f"Error finding stale conversations: {e}")
            raise
    
    async def format_conversation_document(self, 
                                         conversation: Dict[str, Any]) -> str:
        """
        Format a conversation into a document suitable for processing.
        
        Args:
            conversation: Dictionary with user_id, environment_id, queries
            
        Returns:
            Formatted document content
        """
        try:
            # Create header
            header = f"""# Conversation Archive

**User ID**: {conversation['user_id']}
**Environment ID**: {conversation['environment_id']}
**Date Range**: {conversation['queries'][0]['created_at']} to {conversation['queries'][-1]['created_at']}
**Total Exchanges**: {len(conversation['queries'])}

---

## Conversation History

"""
            
            # Format Q&A pairs
            content_parts = [header]
            
            for idx, query in enumerate(conversation['queries'], 1):
                # Format timestamp
                created_at = query['created_at']
                if isinstance(created_at, str):
                    timestamp = created_at
                else:
                    timestamp = created_at.strftime("%Y-%m-%d %H:%M:%S UTC")
                
                # Extract query metadata if available
                metadata = query.get('metadata', {})
                model = metadata.get('model', 'Unknown')
                
                # Format the Q&A pair
                qa_pair = f"""### Exchange {idx}

**Time**: {timestamp}
**Model**: {model}

**User Query**:
{query['query_text']}

**Assistant Response**:
{query['response_text']}

---

"""
                content_parts.append(qa_pair)
            
            # Add footer with summary metadata
            footer = f"""
## Archive Metadata

- **Archived At**: {datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")}
- **Archive Type**: Conversation History
- **Total Words**: {sum(len(q['query_text'].split()) + len(q['response_text'].split()) for q in conversation['queries'])}
- **Average Response Length**: {sum(len(q['response_text'].split()) for q in conversation['queries']) // len(conversation['queries'])} words
"""
            content_parts.append(footer)
            
            return ''.join(content_parts)
            
        except Exception as e:
            logger.error(f"Error formatting conversation document: {e}")
            raise
    
    async def create_archive_document(self, 
                                    conversation: Dict[str, Any],
                                    formatted_content: str) -> Document:
        """
        Create a document object for the archived conversation.
        
        Args:
            conversation: Original conversation data
            formatted_content: Formatted document content
            
        Returns:
            Document object ready for processing
        """
        try:
            # Generate filename
            start_date = conversation['queries'][0]['created_at']
            if isinstance(start_date, str):
                start_date = datetime.fromisoformat(start_date.replace('Z', '+00:00'))
            
            filename = f"conversation_archive_{conversation['user_id'][:8]}_{start_date.strftime('%Y%m%d_%H%M%S')}.md"
            
            # Create a BytesIO object from the formatted content
            file_obj = BytesIO(formatted_content.encode('utf-8'))
            
            # Upload as a document
            document = await self.document_service.upload_document(
                file_obj=file_obj,
                filename=filename,
                environment_id=conversation['environment_id'],
                user_id=conversation['user_id'],
                metadata={
                    "document_type": "conversation_archive",
                    "archived_at": datetime.utcnow().isoformat(),
                    "query_count": conversation['query_count'],
                    "query_ids": [q['id'] for q in conversation['queries']],
                    "date_range": {
                        "start": conversation['queries'][0]['created_at'],
                        "end": conversation['queries'][-1]['created_at']
                    }
                }
            )
            
            return document
            
        except Exception as e:
            logger.error(f"Error creating archive document: {e}")
            raise
    
    async def mark_queries_as_archived(self, query_ids: List[str]) -> None:
        """
        Mark queries as archived to prevent reprocessing.
        
        Args:
            query_ids: List of query IDs to mark as archived
        """
        try:
            async with db.session() as session:
                # Update queries to mark them as archived
                cypher = """
                MATCH (q:Query)
                WHERE q.id IN $query_ids
                SET q.archived = true,
                    q.metadata = CASE 
                        WHEN q.metadata IS NULL THEN {archived: true}
                        ELSE q.metadata + {archived: true}
                    END,
                    q.updated_at = $updated_at
                """
                
                await session.run(
                    cypher,
                    query_ids=query_ids,
                    updated_at=datetime.utcnow().isoformat()
                )
                await session.commit()
                
                logger.info(f"Marked {len(query_ids)} queries as archived")
                
        except Exception as e:
            logger.error(f"Error marking queries as archived: {e}")
            raise
    
    async def archive_conversation(self, conversation: Dict[str, Any]) -> Optional[Document]:
        """
        Archive a single conversation.
        
        Args:
            conversation: Conversation data to archive
            
        Returns:
            Document if successful, None otherwise
        """
        try:
            logger.info(f"Archiving conversation for user {conversation['user_id'][:8]} "
                       f"in environment {conversation['environment_id'][:8]}")
            
            # Format the conversation
            formatted_content = await self.format_conversation_document(conversation)
            
            # Create archive document
            document = await self.create_archive_document(conversation, formatted_content)
            
            # Process the document through the extraction pipeline
            text, metadata = await self.document_service.process_document(document)
            
            # Create chunks
            chunks = await self.document_service.create_chunks(
                document_id=document.id,
                text=text
            )
            
            # Process through LLM extraction
            result = await self.extraction_service.process_document_with_llm(
                document=document,
                chunks=chunks,
                environment_id=conversation['environment_id']
            )
            
            # Mark queries as archived
            query_ids = [q['id'] for q in conversation['queries']]
            await self.mark_queries_as_archived(query_ids)
            
            logger.info(f"Successfully archived conversation. "
                       f"Created {result.nodes_created} nodes and {result.edges_created} edges")
            
            return document
            
        except Exception as e:
            logger.error(f"Error archiving conversation: {e}")
            return None
    
    async def run_archival_process(self, dry_run: bool = False) -> Dict[str, Any]:
        """
        Run the full archival process.
        
        Args:
            dry_run: If True, only report what would be archived without actually doing it
            
        Returns:
            Summary of the archival process
        """
        try:
            logger.info(f"Starting conversation archival process (dry_run={dry_run})")
            
            # Find stale conversations
            conversations = await self.find_stale_conversations(limit=self.batch_size)
            
            if not conversations:
                logger.info("No stale conversations found")
                return {
                    "conversations_found": 0,
                    "conversations_archived": 0,
                    "errors": 0,
                    "dry_run": dry_run
                }
            
            if dry_run:
                # Just report what would be archived
                total_queries = sum(c['query_count'] for c in conversations)
                return {
                    "conversations_found": len(conversations),
                    "total_queries": total_queries,
                    "conversations_to_archive": [
                        {
                            "user_id": c['user_id'],
                            "environment_id": c['environment_id'],
                            "query_count": c['query_count'],
                            "last_updated": c['last_updated'].isoformat()
                        }
                        for c in conversations
                    ],
                    "dry_run": True
                }
            
            # Process conversations
            archived_count = 0
            error_count = 0
            archived_documents = []
            
            for conversation in conversations:
                document = await self.archive_conversation(conversation)
                if document:
                    archived_count += 1
                    archived_documents.append(document.id)
                else:
                    error_count += 1
                
                # Small delay to avoid overwhelming the system
                await asyncio.sleep(0.5)
            
            summary = {
                "conversations_found": len(conversations),
                "conversations_archived": archived_count,
                "errors": error_count,
                "archived_document_ids": archived_documents,
                "dry_run": False
            }
            
            logger.info(f"Archival process completed. {summary}")
            return summary
            
        except Exception as e:
            logger.error(f"Error in archival process: {e}")
            raise


# Scheduled task function
async def run_scheduled_archival():
    """
    Function to be called by a scheduler (e.g., cron, celery, etc.)
    """
    archiver = ConversationArchiver(
        stale_hours=getattr(settings, 'conversation_stale_hours', 1),
        batch_size=getattr(settings, 'archival_batch_size', 100)
    )
    
    try:
        result = await archiver.run_archival_process(dry_run=False)
        logger.info(f"Scheduled archival completed: {result}")
        return result
    except Exception as e:
        logger.error(f"Scheduled archival failed: {e}")
        raise
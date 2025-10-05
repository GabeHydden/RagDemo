from fastapi import APIRouter, HTTPException, Depends, status
from typing import List, Optional, Dict, Any
from datetime import datetime
from neo4j import AsyncSession
from neo4j.time import DateTime as Neo4jDateTime
from pydantic import BaseModel, Field
import logging
import json
import uuid

from ..models import Environment, Query, QueryResponse, User
from ..services import RetrievalService, LLMService
from ..services.graph_service import GraphService
from ..core.database import get_db
from ..core.auth import get_current_user
from ..core.rate_limit import RateLimiter

logger = logging.getLogger(__name__)


router = APIRouter()
rate_limiter = RateLimiter()


class QueryRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=1000)
    environment_id: str
    llm_provider: Optional[str] = None
    include_graph_context: bool = True
    max_chunks: Optional[int] = Field(None, ge=1, le=50)
    include_conversation_history: bool = True
    conversation_window: int = Field(default=5, ge=0, le=10)  # How many previous exchanges to include
    
    
class QueryResponseModel(BaseModel):
    id: str
    query: str
    response: str
    citations: List[Dict[str, Any]]
    metadata: Dict[str, Any]
    created_at: datetime


@router.post("/", response_model=QueryResponseModel)
async def submit_query(
    request: QueryRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _rate_limit = Depends(rate_limiter.check_rate_limit)
):
    """Submit a query to the RAG system"""
    
    # Get environment from Neo4j
    env_result = await db.run(
        """
        MATCH (e:Environment {id: $env_id})
        RETURN e
        """,
        env_id=request.environment_id
    )
    env_record = await env_result.single()
    
    if not env_record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Environment not found"
        )
    
    environment = env_record['e']
    
    # Check if user has access (simplified - you may want to implement proper access control)
    if environment.get('owner_id') != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied to this environment"
        )
    
    # Create services
    graph_service = GraphService()
    llm_service = LLMService()
    
    try:
        # 0. Get conversation history if requested
        conversation_history = []
        if request.include_conversation_history and request.conversation_window > 0:
            conversation_history = await get_conversation_history(
                user_id=current_user.id,
                environment_id=request.environment_id,
                limit=request.conversation_window,
                db=db
            )
            print(f"\nLoaded {len(conversation_history)} previous exchanges from conversation")
        
        # 1. Extract concepts from the query (considering conversation context)
        print(f"\n{'='*80}")
        print(f"PROCESSING QUERY: {request.query}")
        print(f"Environment: {request.environment_id}")
        print(f"Conversation history: {len(conversation_history)} previous exchanges")
        print(f"{'='*80}\n")
        
        # Create context-aware query for concept extraction
        context_aware_query = request.query
        if conversation_history:
            # Add recent context to help with concept extraction
            recent_context = "\n".join([
                f"Previous Q: {h['query']}\nPrevious A: {h['response'][:200]}..."
                for h in conversation_history[-2:]  # Last 2 exchanges
            ])
            context_aware_query = f"Given this conversation:\n{recent_context}\n\nCurrent question: {request.query}"
        
        query_concepts = await extract_query_concepts(context_aware_query, llm_service)
        print(f"Extracted {len(query_concepts)} concepts: {[c['text'] for c in query_concepts]}")
        
        # 2. Find relevant nodes in the knowledge graph
        relevant_nodes = await find_relevant_nodes(
            query_concepts,
            request.environment_id,
            graph_service,
            db
        )
        
        # 3. Get connected context from the graph
        graph_context = await get_graph_context(
            relevant_nodes,
            request.environment_id,
            graph_service,
            db
        )
        
        # 4. Get document chunks related to these nodes
        print(f"\nGetting document context for {len(relevant_nodes)} relevant nodes...")
        print(f"Relevant nodes: {[n['label'] for n in relevant_nodes[:5]]}")
        
        document_context = await get_document_context(
            relevant_nodes,
            request.environment_id,
            db,
            limit=request.max_chunks or 10
        )
        print(f"Retrieved {len(document_context)} document chunks")
        
        # 5. Prepare the full context
        full_context = {
            "graph_concepts": graph_context,
            "document_chunks": document_context,
            "environment_settings": environment.get('settings', {}),
            "direct_matches": relevant_nodes  # Include the directly matching nodes
        }
        
        # 6. Generate response using LLM with context
        llm_response = await generate_contextual_response(
            query=request.query,
            context=full_context,
            environment=environment,
            llm_service=llm_service,
            provider=request.llm_provider,
            conversation_history=conversation_history,
            query_concepts=query_concepts  # Pass the extracted concepts
        )
        
        # 7. Save query to Neo4j and extract concepts
        # Parse environment settings
        env_settings = json.loads(environment.get('settings', '{}')) if isinstance(environment.get('settings'), str) else environment.get('settings', {})
        learn_from_conversations = env_settings.get('learn_from_conversations', True)
        
        query_id = await save_query_to_neo4j(
            user_id=current_user.id,
            environment_id=request.environment_id,
            query_text=request.query,
            response_text=llm_response["response"],
            citations=llm_response.get("citations", []),
            metadata={
                **llm_response.get("metadata", {}),
                "include_graph_context": request.include_graph_context,
                "max_chunks": request.max_chunks,
                "relevant_nodes": len(relevant_nodes),
                "graph_concepts": len(graph_context),
                "document_chunks": len(document_context)
            },
            db=db,
            llm_service=llm_service if learn_from_conversations else None,
            graph_service=graph_service if learn_from_conversations else None
        )
        
        return QueryResponseModel(
            id=query_id,
            query=request.query,
            response=llm_response["response"],
            citations=llm_response.get("citations", []),
            metadata={
                "relevant_nodes": len(relevant_nodes),
                "graph_concepts": len(graph_context),
                "document_chunks": len(document_context),
                **llm_response.get("metadata", {})
            },
            created_at=datetime.utcnow()
        )
        
    except Exception as e:
        logger.error(f"Query processing failed: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Query processing failed: {str(e)}"
        )


@router.get("/history", response_model=List[QueryResponseModel])
async def get_query_history(
    environment_id: Optional[str] = None,
    skip: int = 0,
    limit: int = 50,
    current_user = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Get user's query history"""
    
    # Build query for user's queries
    query_parts = ["MATCH (q:Query {user_id: $user_id})"]
    params = {"user_id": current_user.id, "skip": skip, "limit": limit}
    
    if environment_id:
        # Verify user has access to environment
        env_result = await db.run(
            """
            MATCH (e:Environment {id: $env_id})
            RETURN e
            """,
            env_id=environment_id
        )
        env_record = await env_result.single()
        
        if not env_record:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Environment not found"
            )
        
        environment = env_record['e']
        if environment.get('owner_id') != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied to this environment"
            )
        
        query_parts[0] = "MATCH (q:Query {user_id: $user_id, environment_id: $env_id})"
        params["env_id"] = environment_id
    
    query = "\n".join([
        query_parts[0],
        "RETURN q",
        "ORDER BY q.created_at DESC",
        "SKIP $skip",
        "LIMIT $limit"
    ])
    
    result = await db.run(query, **params)
    
    queries = []
    async for record in result:
        q = record['q']
        # Convert Neo4j DateTime to Python datetime
        created_at = q['created_at']
        if isinstance(created_at, Neo4jDateTime):
            created_at = created_at.to_native()
        
        queries.append(
            QueryResponseModel(
                id=q['id'],
                query=q['query_text'],
                response=q['response_text'],
                citations=json.loads(q.get('citations', '[]')),
                metadata=json.loads(q.get('metadata', '{}')),
                created_at=created_at
            )
        )
    
    return queries


@router.post("/{query_id}/process-concepts")
async def process_query_concepts(
    query_id: str,
    current_user = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Process a historical query to extract concepts and add to knowledge graph"""
    
    # Get the query
    result = await db.run(
        """
        MATCH (q:Query {id: $query_id, user_id: $user_id})
        RETURN q
        """,
        query_id=query_id,
        user_id=current_user.id
    )
    
    record = await result.single()
    
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Query not found"
        )
    
    query_data = record['q']
    
    # Check if already processed
    metadata = json.loads(query_data.get('metadata', '{}'))
    if metadata.get('concepts_extracted', False):
        return {"message": "Concepts already extracted for this query", "concepts_extracted": True}
    
    # Initialize services
    llm_service = LLMService()
    graph_service = GraphService()
    
    try:
        # First create a conversation document node
        doc_id = f"conversation_{query_id}"
        conversation_text = f"Question: {query_data['query_text']}\n\nAnswer: {query_data['response_text']}"
        
        # Create or update document node for the conversation
        doc_query = """
        MERGE (d:Node {id: $doc_id})
        ON CREATE SET
            d.node_type = 'document',
            d.filename = $filename,
            d.environment_id = $env_id,
            d.storage_path = $storage_path,
            d.content_preview = $content_preview,
            d.source = 'conversation',
            d.query_id = $query_id,
            d.importance_score = 3,  // Conversation documents have moderate importance
            d.created_at = datetime()
        ON MATCH SET
            d.content_preview = $content_preview,
            d.updated_at = datetime()
        RETURN d
        """
        
        await db.run(
            doc_query,
            doc_id=doc_id,
            filename=f"Conversation_{query_id[:8]}.txt",
            env_id=query_data['environment_id'],
            storage_path=f"conversations/{query_id}.txt",  # Virtual path
            content_preview=conversation_text[:500],
            query_id=query_id
        )
        
        # Extract concepts from the conversation
        concepts_prompt = f"""Extract key concepts, entities, and relationships from this conversation.
Return ONLY a valid JSON object with this structure:
{{
    "concepts": [
        {{
            "text": "concept name",
            "type": "person/place/thing/idea/etc",
            "description": "brief description"
        }}
    ],
    "relationships": [
        {{
            "source": "concept1",
            "target": "concept2",
            "type": "relationship_type",
            "description": "how they relate"
        }}
    ]
}}

Conversation:
{conversation_text}"""

        concepts_response = await llm_service.generate(
            concepts_prompt,
            temperature=0.3,
            max_tokens=1000
        )
        
        # Parse the response
        import re
        json_match = re.search(r'\{[\s\S]*\}', concepts_response)
        if json_match:
            extracted_data = json.loads(json_match.group())
            concepts = extracted_data.get("concepts", [])
            relationships = extracted_data.get("relationships", [])
            
            # Add concepts to the knowledge graph
            for concept in concepts:
                node_id = str(uuid.uuid4())
                concept_query = """
                MERGE (n:Node {label: $label, environment_id: $env_id})
                ON CREATE SET 
                    n.id = $node_id,
                    n.node_type = $node_type,
                    n.description = $description,
                    n.importance_score = 5,
                    n.created_at = datetime(),
                    n.source = 'conversation',
                    n.conversation_query_id = $query_id,
                    n.source_document_ids = [$doc_id]
                ON MATCH SET
                    n.description = CASE 
                        WHEN n.description IS NULL OR n.description = '' 
                        THEN $description 
                        ELSE n.description 
                    END,
                    n.updated_at = datetime(),
                    n.source_document_ids = CASE
                        WHEN $doc_id IN n.source_document_ids
                        THEN n.source_document_ids
                        ELSE n.source_document_ids + $doc_id
                    END
                RETURN n
                """
                
                await db.run(
                    concept_query,
                    label=concept["text"],
                    env_id=query_data['environment_id'],
                    node_id=node_id,
                    node_type=concept.get("type", "concept"),
                    description=concept.get("description", ""),
                    importance=importance,
                    query_id=query_id,
                    doc_id=doc_id
                )
                
                # Create relationship from document to concept
                edge_query = """
                MATCH (d:Node {id: $doc_id})
                MATCH (n:Node {id: $node_id})
                MERGE (d)-[r:EDGE {edge_type: 'mentions'}]->(n)
                ON CREATE SET
                    r.id = $edge_id,
                    r.weight = 1.0,
                    r.created_at = datetime()
                """
                
                await db.run(
                    edge_query,
                    doc_id=doc_id,
                    node_id=node_id,
                    edge_id=str(uuid.uuid4())
                )
            
            # Add relationships
            for rel in relationships:
                rel_query = """
                MATCH (source:Node {label: $source, environment_id: $env_id})
                MATCH (target:Node {label: $target, environment_id: $env_id})
                MERGE (source)-[r:EDGE {edge_type: $rel_type}]->(target)
                ON CREATE SET
                    r.id = $edge_id,
                    r.description = $description,
                    r.weight = 1.0,
                    r.source = 'conversation',
                    r.conversation_query_id = $query_id,
                    r.created_at = datetime()
                RETURN r
                """
                
                await db.run(
                    rel_query,
                    source=rel["source"],
                    target=rel["target"],
                    env_id=query_data['environment_id'],
                    rel_type=rel.get("type", "related_to"),
                    edge_id=str(uuid.uuid4()),
                    description=rel.get("description", ""),
                    weight=weight,
                    query_id=query_id
                )
            
            # Update query metadata to mark as processed
            metadata['concepts_extracted'] = True
            metadata['concepts_count'] = len(concepts)
            metadata['relationships_count'] = len(relationships)
            
            update_query = """
            MATCH (q:Query {id: $query_id})
            SET q.metadata = $metadata
            RETURN q
            """
            
            await db.run(
                update_query,
                query_id=query_id,
                metadata=json.dumps(metadata)
            )
            
            logger.info(f"Extracted {len(concepts)} concepts and {len(relationships)} relationships from query {query_id}")
            
            return {
                "message": "Concepts extracted successfully",
                "concepts_extracted": True,
                "concepts_count": len(concepts),
                "relationships_count": len(relationships)
            }
        else:
            raise ValueError("Failed to parse LLM response as JSON")
            
    except Exception as e:
        logger.error(f"Failed to extract concepts from query: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to extract concepts: {str(e)}"
        )


@router.post("/reprocess-environment/{environment_id}")
async def reprocess_environment_conversations(
    environment_id: str,
    current_user = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Reprocess all conversations in an environment to extract concepts"""
    
    # Verify user has access to environment
    env_result = await db.run(
        """
        MATCH (e:Environment {id: $env_id})
        RETURN e
        """,
        env_id=environment_id
    )
    env_record = await env_result.single()
    
    if not env_record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Environment not found"
        )
    
    environment = env_record['e']
    if environment.get('owner_id') != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied to this environment"
        )
    
    # Get all queries for this environment
    queries_result = await db.run(
        """
        MATCH (q:Query {environment_id: $env_id})
        RETURN q
        ORDER BY q.created_at DESC
        """,
        env_id=environment_id
    )
    
    queries = []
    async for record in queries_result:
        queries.append(record['q'])
    
    if not queries:
        return {
            "message": "No conversations found in this environment",
            "processed": 0,
            "total": 0
        }
    
    # Initialize services
    llm_service = LLMService()
    graph_service = GraphService()
    
    processed = 0
    skipped = 0
    total_concepts = 0
    total_relationships = 0
    errors = []
    
    for query_data in queries:
        query_id = query_data['id']
        
        # Get existing metadata to check if already processed
        metadata = json.loads(query_data.get('metadata', '{}'))
        already_processed = metadata.get('concepts_extracted', False)
        
        try:
            # First create or update a conversation document node
            doc_id = f"conversation_{query_id}"
            conversation_text = f"Question: {query_data['query_text']}\n\nAnswer: {query_data['response_text']}"
            
            # Create or update document node for the conversation
            doc_query = """
            MERGE (d:Node {id: $doc_id})
            ON CREATE SET
                d.node_type = 'document',
                d.filename = $filename,
                d.environment_id = $env_id,
                d.storage_path = $storage_path,
                d.content_preview = $content_preview,
                d.source = 'conversation',
                d.query_id = $query_id,
                d.importance_score = 3,  // Conversation documents have moderate importance
                d.created_at = datetime()
            ON MATCH SET
                d.content_preview = $content_preview,
                d.updated_at = datetime()
            RETURN d
            """
            
            await db.run(
                doc_query,
                doc_id=doc_id,
                filename=f"Conversation_{query_id[:8]}.txt",
                env_id=environment_id,
                storage_path=f"conversations/{query_id}.txt",
                content_preview=conversation_text[:500],
                query_id=query_id
            )
            
            # Extract concepts
            concepts_prompt = f"""Extract key concepts, entities, and relationships from this conversation.
Return ONLY a valid JSON object with this structure:
{{
    "concepts": [
        {{
            "text": "concept name",
            "type": "person/place/thing/idea/etc",
            "description": "brief description"
        }}
    ],
    "relationships": [
        {{
            "source": "concept1",
            "target": "concept2",
            "type": "relationship_type",
            "description": "how they relate"
        }}
    ]
}}

Conversation:
{conversation_text}"""

            concepts_response = await llm_service.generate(
                concepts_prompt,
                temperature=0.3,
                max_tokens=1000
            )
            
            # Parse the response
            import re
            json_match = re.search(r'\{[\s\S]*\}', concepts_response)
            if json_match:
                extracted_data = json.loads(json_match.group())
                concepts = extracted_data.get("concepts", [])
                relationships = extracted_data.get("relationships", [])
                
                # Add concepts to the knowledge graph
                for concept in concepts:
                    node_id = str(uuid.uuid4())
                    concept_query = """
                    MERGE (n:Node {label: $label, environment_id: $env_id})
                    ON CREATE SET 
                        n.id = $node_id,
                        n.node_type = $node_type,
                        n.description = $description,
                        n.importance_score = 5,
                        n.created_at = datetime(),
                        n.source = 'conversation',
                        n.conversation_query_id = $query_id,
                        n.source_document_ids = [$doc_id]
                    ON MATCH SET
                        n.description = CASE 
                            WHEN n.description IS NULL OR n.description = '' 
                            THEN $description 
                            ELSE n.description 
                        END,
                        n.updated_at = datetime(),
                        n.source_document_ids = CASE
                            WHEN $doc_id IN n.source_document_ids
                            THEN n.source_document_ids
                            ELSE n.source_document_ids + $doc_id
                        END
                    RETURN n
                    """
                    
                    await db.run(
                        concept_query,
                        label=concept["text"],
                        env_id=environment_id,
                        node_id=node_id,
                        node_type=concept.get("type", "concept"),
                        description=concept.get("description", ""),
                        importance=importance,
                        query_id=query_id,
                        doc_id=doc_id
                    )
                    
                    # Create relationship from document to concept
                    edge_query = """
                    MATCH (d:Node {id: $doc_id})
                    MATCH (n:Node {id: $node_id})
                    MERGE (d)-[r:EDGE {edge_type: 'mentions'}]->(n)
                    ON CREATE SET
                        r.id = $edge_id,
                        r.weight = 1.0,
                        r.created_at = datetime()
                    """
                    
                    await db.run(
                        edge_query,
                        doc_id=doc_id,
                        node_id=node_id,
                        edge_id=str(uuid.uuid4())
                    )
                
                # Add relationships
                for rel in relationships:
                    rel_query = """
                    MATCH (source:Node {label: $source, environment_id: $env_id})
                    MATCH (target:Node {label: $target, environment_id: $env_id})
                    MERGE (source)-[r:EDGE {edge_type: $rel_type}]->(target)
                    ON CREATE SET
                        r.id = $edge_id,
                        r.description = $description,
                        r.weight = 1.0,
                        r.source = 'conversation',
                        r.conversation_query_id = $query_id,
                        r.created_at = datetime()
                    RETURN r
                    """
                    
                    await db.run(
                        rel_query,
                        source=rel["source"],
                        target=rel["target"],
                        env_id=environment_id,
                        rel_type=rel.get("type", "related_to"),
                        edge_id=str(uuid.uuid4()),
                        description=rel.get("description", ""),
                        weight=weight,
                        query_id=query_id
                    )
                
                # Update query metadata
                metadata['concepts_extracted'] = True
                metadata['concepts_count'] = len(concepts)
                metadata['relationships_count'] = len(relationships)
                
                update_query = """
                MATCH (q:Query {id: $query_id})
                SET q.metadata = $metadata
                RETURN q
                """
                
                await db.run(
                    update_query,
                    query_id=query_id,
                    metadata=json.dumps(metadata)
                )
                
                processed += 1
                if already_processed:
                    skipped += 1  # Count as both processed and skipped (reprocessed)
                total_concepts += len(concepts)
                total_relationships += len(relationships)
                
                logger.info(f"{'Re' if already_processed else ''}Processed query {query_id}: {len(concepts)} concepts, {len(relationships)} relationships")
                
        except Exception as e:
            logger.error(f"Failed to process query {query_id}: {e}")
            errors.append({
                "query_id": query_id,
                "error": str(e)
            })
    
    return {
        "message": f"Processed all conversations for environment {environment.get('name', 'Unknown')}",
        "total": len(queries),
        "processed": processed,
        "reprocessed": skipped,  # These were already processed but we processed them again
        "total_concepts": total_concepts,
        "total_relationships": total_relationships,
        "errors": len(errors),
        "error_details": errors[:5] if errors else []
    }


@router.get("/{query_id}", response_model=QueryResponseModel)
async def get_query(
    query_id: str,
    current_user = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Get a specific query"""
    
    result = await db.run(
        """
        MATCH (q:Query {id: $query_id, user_id: $user_id})
        RETURN q
        """,
        query_id=query_id,
        user_id=current_user.id
    )
    
    record = await result.single()
    
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Query not found"
        )
    
    q = record['q']
    # Convert Neo4j DateTime to Python datetime
    created_at = q['created_at']
    if isinstance(created_at, Neo4jDateTime):
        created_at = created_at.to_native()
    
    return QueryResponseModel(
        id=q['id'],
        query=q['query_text'],
        response=q['response_text'],
        citations=json.loads(q.get('citations', '[]')),
        metadata=json.loads(q.get('metadata', '{}')),
        created_at=created_at
    )


@router.post("/{query_id}/feedback")
async def submit_query_feedback(
    query_id: str,
    feedback: Dict[str, Any],
    current_user = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Submit feedback for a query"""
    
    # Check if query exists and belongs to user
    check_result = await db.run(
        """
        MATCH (q:Query {id: $query_id, user_id: $user_id})
        RETURN q.metadata as metadata
        """,
        query_id=query_id,
        user_id=current_user.id
    )
    
    record = await check_result.single()
    
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Query not found"
        )
    
    # Update feedback
    current_metadata = json.loads(record.get('metadata', '{}'))
    current_metadata["feedback"] = {
        **feedback,
        "submitted_at": datetime.utcnow().isoformat()
    }
    
    # Update the query with new metadata
    await db.run(
        """
        MATCH (q:Query {id: $query_id, user_id: $user_id})
        SET q.metadata = $metadata
        RETURN q
        """,
        query_id=query_id,
        user_id=current_user.id,
        metadata=json.dumps(current_metadata)
    )
    
    return {"status": "feedback recorded"}


@router.post("/explain")
async def explain_retrieval(
    request: QueryRequest,
    current_user = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Explain how the system would retrieve information for a query"""
    
    # Get environment
    env_result = await db.run(
        """
        MATCH (e:Environment {id: $env_id})
        RETURN e
        """,
        env_id=request.environment_id
    )
    env_record = await env_result.single()
    
    if not env_record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Environment not found"
        )
    
    environment = env_record['e']
    
    # Check access
    if environment.get('owner_id') != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied to this environment"
        )
    
    # Get environment settings
    env_settings = json.loads(environment.get('settings', '{}'))
    
    # This would show the retrieval process
    explanation = {
        "query_analysis": {
            "original_query": request.query,
            "identified_concepts": [],  # Would extract concepts
            "identified_entities": [],  # Would extract entities
            "query_embedding_generated": True
        },
        "graph_search": {
            "enabled": request.include_graph_context,
            "max_depth": env_settings.get('search_depth', 2),
            "min_confidence": env_settings.get('relevance_threshold', 0.5),
            "expected_node_types": ["concept", "entity", "document"]
        },
        "vector_search": {
            "enabled": True,
            "max_chunks": request.max_chunks or env_settings.get('chunk_limit', 10),
            "similarity_threshold": env_settings.get('relevance_threshold', 0.5)
        },
        "reranking": {
            "adherence_level": env_settings.get('adherence_level', 0.5),
            "factors": [
                "semantic_similarity",
                "keyword_overlap",
                "graph_relevance"
            ]
        },
        "response_generation": {
            "llm_provider": request.llm_provider or "default",
            "temperature": 1.0 - (env_settings.get('adherence_level', 0.5) * 0.5),
            "constraints": {
                "citation_required": env_settings.get('response_constraints', {}).get('citation_required', True),
                "max_length": env_settings.get('response_constraints', {}).get('max_length', 1000),
                "confidence_threshold": env_settings.get('response_constraints', {}).get('confidence_threshold', 0.5)
            }
        }
    }
    
    return explanation


# Helper functions for query processing

async def get_conversation_history(
    user_id: str,
    environment_id: str,
    limit: int,
    db: AsyncSession
) -> List[Dict[str, Any]]:
    """Get recent conversation history for context"""
    
    query = """
    MATCH (q:Query {user_id: $user_id, environment_id: $environment_id})
    RETURN q
    ORDER BY q.created_at DESC
    LIMIT $limit
    """
    
    result = await db.run(
        query,
        user_id=user_id,
        environment_id=environment_id,
        limit=limit
    )
    
    history = []
    async for record in result:
        q = record['q']
        history.append({
            'query': q['query_text'],
            'response': q['response_text'],
            'created_at': q['created_at']
        })
    
    # Reverse to get chronological order
    return list(reversed(history))


async def extract_query_concepts(query: str, llm_service: LLMService) -> List[Dict[str, Any]]:
    """Extract concepts from the user's query using LLM"""
    
    prompt = f"""Extract key concepts and entities from this query. Return ONLY a valid JSON array of concepts with no additional text.

Query: {query}

Return EXACTLY in this format (no other text):
[
    {{
        "text": "concept or entity name",
        "type": "concept",
        "importance": 0.8
    }}
]

Importance scoring guide (0.0 to 1.0):
- 0.9-1.0: The primary subject/focus of the query
- 0.7-0.8: Important supporting concepts directly related to the main topic
- 0.5-0.6: Secondary concepts that provide context
- 0.3-0.4: Mentioned but peripheral concepts
- 0.1-0.2: Generic or common terms with minimal relevance

Focus on:
- Main topics and concepts
- Named entities (people, places, organizations)
- Technical terms
- Key relationships mentioned

JSON Response:"""
    
    try:
        response = await llm_service.generate(
            prompt=prompt,
            temperature=0.3,
            max_tokens=500
        )
        
        # Clean the response - extract JSON from the text
        response = response.strip()
        
        # Find the JSON array in the response
        start_idx = response.find('[')
        end_idx = response.rfind(']')
        
        if start_idx != -1 and end_idx != -1:
            json_str = response[start_idx:end_idx+1]
            concepts = json.loads(json_str)
            return concepts
        else:
            raise ValueError("No JSON array found in response")
        
    except Exception as e:
        logger.error(f"Failed to extract concepts from query: {e}. Response was: {response if 'response' in locals() else 'No response'}")
        # Fallback to simple keyword extraction
        keywords = query.lower().split()
        return [{"text": kw, "type": "concept", "importance": 0.5} for kw in keywords if len(kw) > 3]


async def find_relevant_nodes(
    concepts: List[Dict[str, Any]],
    environment_id: str,
    graph_service: GraphService,
    db: AsyncSession
) -> List[Dict[str, Any]]:
    """Find nodes in the knowledge graph matching the concepts"""
    
    print(f"\n--- Finding relevant nodes for concepts: {[c['text'] for c in concepts]} ---")
    relevant_nodes = []
    
    for concept in concepts:
        # Search for nodes with similar labels
        query = """
        MATCH (n:Node)
        WHERE n.environment_id = $environment_id
          AND (
            toLower(n.label) CONTAINS toLower($concept_text)
            OR toLower($concept_text) CONTAINS toLower(n.label)
          )
        OPTIONAL MATCH (n)-[r:EDGE]-()
        WITH n, COUNT(r) as connection_count
        RETURN n, connection_count
        ORDER BY n.importance_score DESC, connection_count DESC
        LIMIT 10
        """
        
        print(f"\nSearching for nodes matching '{concept['text']}'...")
        result = await db.run(
            query,
            environment_id=environment_id,
            concept_text=concept["text"]
        )
        
        concept_nodes = []
        async for record in result:
            node = dict(record["n"])
            node["connection_count"] = record["connection_count"]
            node["match_concept"] = concept["text"]
            concept_nodes.append(node)
            print(f"  Found: {node['label']} (type: {node.get('node_type')}, connections: {node['connection_count']}, importance: {node.get('importance_score', 0)})")
        
        relevant_nodes.extend(concept_nodes)
    
    # Deduplicate nodes by ID
    seen = set()
    unique_nodes = []
    for node in relevant_nodes:
        if node["id"] not in seen:
            seen.add(node["id"])
            unique_nodes.append(node)
    
    # Sort by importance and connections (handle None values)
    unique_nodes.sort(
        key=lambda n: (
            n.get("importance_score") if n.get("importance_score") is not None else 0,
            n.get("connection_count") if n.get("connection_count") is not None else 0
        ),
        reverse=True
    )
    
    # Now also find important connected nodes (like story titles connected to concepts)
    if unique_nodes:
        print(f"\nFinding important connected nodes...")
        connected_query = """
        UNWIND $node_ids as node_id
        MATCH (n:Node {id: node_id})-[r:EDGE]-(connected:Node)
        WHERE connected.environment_id = $environment_id
          AND connected.importance_score >= 5
          AND connected.node_type IN ['entity', 'document']
        RETURN DISTINCT connected, COUNT(r) as connection_count
        ORDER BY connected.importance_score DESC, connection_count DESC
        LIMIT 10
        """
        
        node_ids = [n['id'] for n in unique_nodes[:10]]
        connected_result = await db.run(
            connected_query,
            node_ids=node_ids,
            environment_id=environment_id
        )
        
        async for record in connected_result:
            connected_node = dict(record["connected"])
            connected_node["connection_count"] = record["connection_count"]
            connected_node["match_concept"] = "connected"
            
            # Check if it's not already in our list
            if connected_node['id'] not in seen:
                print(f"  Found connected: {connected_node['label']} (type: {connected_node.get('node_type')}, importance: {connected_node.get('importance_score', 0)})")
                unique_nodes.append(connected_node)
                seen.add(connected_node['id'])
    
    return unique_nodes[:30]  # Return more nodes for better context


async def get_graph_context(
    relevant_nodes: List[Dict[str, Any]],
    environment_id: str,
    graph_service: GraphService,
    db: AsyncSession
) -> List[Dict[str, Any]]:
    """Get connected concepts and relationships from the graph"""
    
    print(f"\n--- Getting graph context for {len(relevant_nodes)} nodes ---")
    
    if not relevant_nodes:
        return []
    
    node_ids = [node["id"] for node in relevant_nodes[:15]]  # Get more nodes
    
    # Get connected nodes and relationships with importance
    # Include nodes even if they don't have relationships
    query = """
    UNWIND $node_ids as node_id
    MATCH (n:Node {id: node_id})
    OPTIONAL MATCH (n)-[r:EDGE]-(m:Node)
    WHERE m.environment_id = $environment_id OR m IS NULL
    RETURN 
        n.id as source_id,
        n.label as source_label,
        n.node_type as source_type,
        n.description as source_description,
        n.importance_score as source_importance,
        n.created_at as source_created_at,
        r.edge_type as relationship_type,
        r.weight as relationship_weight,
        m.id as target_id,
        m.label as target_label,
        m.node_type as target_type,
        m.description as target_description,
        m.importance_score as target_importance
    ORDER BY n.importance_score DESC, m.importance_score DESC
    LIMIT 150
    """
    
    result = await db.run(
        query,
        node_ids=node_ids,
        environment_id=environment_id
    )
    
    context = []
    async for record in result:
        context_item = {
            "source": {
                "id": record["source_id"],
                "label": record["source_label"],
                "type": record["source_type"],
                "description": record["source_description"],
                "importance_score": record["source_importance"]
            }
        }
        
        if record["target_id"]:
            context_item["relationship"] = {
                "type": record["relationship_type"],
                "weight": record["relationship_weight"]
            }
            context_item["target"] = {
                "id": record["target_id"],
                "label": record["target_label"],
                "type": record["target_type"],
                "description": record["target_description"],
                "importance_score": record["target_importance"]
            }
        
        context.append(context_item)
    
    return context


async def get_document_context(
    relevant_nodes: List[Dict[str, Any]],
    environment_id: str,
    db: AsyncSession,
    limit: int = 10
) -> List[Dict[str, Any]]:
    """Get document chunks related to the relevant nodes"""
    
    print(f"\n--- Getting document context for {len(relevant_nodes)} nodes ---")
    
    if not relevant_nodes:
        print("No relevant nodes provided")
        return []
    
    # Get document IDs from nodes
    doc_ids = set()
    for node in relevant_nodes:
        # Handle both source_document_ids as a property and as a list
        source_docs = node.get("source_document_ids", [])
        if source_docs:
            if isinstance(source_docs, str):
                # Single document ID as string
                doc_ids.add(source_docs)
            elif isinstance(source_docs, list):
                # List of document IDs
                doc_ids.update(source_docs)
        print(f"Node '{node['label']}' has source_document_ids: {source_docs}")
    
    print(f"Found {len(doc_ids)} unique document IDs from nodes: {list(doc_ids)[:5]}")
    
    if not doc_ids:
        # If no specific documents, get chunks mentioning the concepts
        concept_labels = [node["label"] for node in relevant_nodes[:5]]
        
        query = """
        MATCH (d:Node {node_type: 'document'})-[r:EDGE {edge_type: 'contains'}]->(c:Node {node_type: 'chunk'})
        WHERE d.environment_id = $environment_id
          AND ANY(label IN $labels WHERE toLower(c.text_preview) CONTAINS toLower(label))
        RETURN c, d.filename as document_name, d.id as document_id
        ORDER BY c.chunk_index
        LIMIT $limit
        """
        
        print(f"Searching for chunks containing concepts: {concept_labels}")
        result = await db.run(
            query,
            environment_id=environment_id,
            labels=concept_labels,
            limit=limit
        )
        
        # If no chunks found, check for conversation documents
        chunk_count = 0
        async for _ in result:
            chunk_count += 1
            
        if chunk_count == 0:
            print("No chunks found, checking for conversation documents...")
            # Try to get conversation documents that mention these concepts
            conv_query = """
            MATCH (d:Node {node_type: 'document', source: 'conversation'})-[r:EDGE {edge_type: 'mentions'}]->(n:Node)
            WHERE n.label IN $labels AND d.environment_id = $environment_id
            RETURN DISTINCT d, d.filename as document_name, d.id as document_id, d.content_preview as text
            LIMIT $limit
            """
            
            conv_result = await db.run(
                conv_query,
                labels=concept_labels,
                environment_id=environment_id,
                limit=limit
            )
            
            # Process conversation documents directly
            async for record in conv_result:
                doc_node = dict(record["d"])
                chunk_data = {
                    "id": doc_node.get("id"),
                    "text": record.get("text", doc_node.get("content_preview", "")),
                    "chunk_index": 0,
                    "start_char": 0,
                    "end_char": len(record.get("text", doc_node.get("content_preview", ""))),
                    "document_name": record.get("document_name"),
                    "document_id": record.get("document_id"),
                    "is_conversation": True
                }
                chunks.append(chunk_data)
                chunk_count += 1
                print(f"Found conversation document from concept search: {doc_node.get('id')}")
            
            # Return the conversation chunks we found
            return chunks
    else:
        # Get chunks from specific documents
        # First, let's check what documents exist
        doc_check_query = """
        MATCH (d:Node {node_type: 'document'})
        WHERE d.id IN $doc_ids
        RETURN d.id as id, d.filename as filename, d.node_type as node_type
        """
        
        print(f"\nChecking if documents exist...")
        doc_check = await db.run(doc_check_query, doc_ids=list(doc_ids))
        doc_count = 0
        async for record in doc_check:
            doc_count += 1
            print(f"Found document: {record['id']} - {record['filename']}")
        print(f"Total documents found: {doc_count}")
        
        # Check what chunks exist
        chunk_check_query = """
        MATCH (c:Node {node_type: 'chunk'})
        RETURN count(c) as count, collect(DISTINCT c.environment_id)[..5] as env_ids
        """
        
        print(f"\nChecking chunks in database...")
        chunk_check = await db.run(chunk_check_query)
        chunk_record = await chunk_check.single()
        if chunk_record:
            print(f"Total chunks in database: {chunk_record['count']}")
            print(f"Sample environment IDs: {chunk_record['env_ids']}")
        
        # Check edges from documents
        edge_check_query = """
        MATCH (d:Node {node_type: 'document'})-[r:EDGE]->(n:Node)
        WHERE d.id IN $doc_ids
        RETURN DISTINCT n.node_type as target_type, r.edge_type as edge_type, count(*) as count
        """
        
        print(f"\nChecking all edges from documents...")
        edge_result = await db.run(edge_check_query, doc_ids=list(doc_ids))
        async for record in edge_result:
            print(f"Document -> {record['target_type']} via {record['edge_type']} (count: {record['count']})")
        
        # Initialize chunks list before processing
        chunks = []
        chunk_count = 0
        
        # Check if any of the documents are conversation documents
        conv_doc_ids = [doc_id for doc_id in doc_ids if doc_id.startswith('conversation_')]
        regular_doc_ids = [doc_id for doc_id in doc_ids if not doc_id.startswith('conversation_')]
        
        print(f"Conversation documents: {len(conv_doc_ids)}, Regular documents: {len(regular_doc_ids)}")
        
        # First, get conversation documents directly
        if conv_doc_ids:
            conv_query = """
            MATCH (d:Node {node_type: 'document', source: 'conversation'})
            WHERE d.id IN $doc_ids
            RETURN d, d.filename as document_name, d.id as document_id, d.content_preview as text
            """
            
            conv_result = await db.run(
                conv_query,
                doc_ids=conv_doc_ids
            )
            
            # Add conversation documents as virtual chunks
            async for record in conv_result:
                doc_node = dict(record["d"])
                chunk_data = {
                    "id": doc_node.get("id"),
                    "text": doc_node.get("content_preview", ""),
                    "chunk_index": 0,
                    "start_char": 0,
                    "end_char": len(doc_node.get("content_preview", "")),
                    "document_name": record.get("document_name"),
                    "document_id": record.get("document_id"),
                    "is_conversation": True
                }
                chunks.append(chunk_data)
                chunk_count += 1
                print(f"Added conversation document as chunk: {doc_node.get('id')}")
        
        # Then get regular chunks if there are regular documents
        if regular_doc_ids:
            # Strategy 1: Standard query
            query = """
            MATCH (d:Node {node_type: 'document'})-[r:EDGE {edge_type: 'contains'}]->(c:Node {node_type: 'chunk'})
            WHERE d.id IN $doc_ids
            RETURN c, d.filename as document_name, d.id as document_id
            ORDER BY d.id, c.chunk_index
            LIMIT $limit
            """
            
            print(f"\nTrying standard chunk query for regular documents...")
            result = await db.run(
                query,
                doc_ids=regular_doc_ids,
                limit=limit
            )
        else:
            # No regular documents to process
            result = None
    
    # Process regular document chunks if we have a result
    if result is not None:
        async for record in result:
            # Handle both chunk nodes and document nodes (for conversations)
            if "c" in record:
                chunk_node = dict(record["c"])
                chunk_count += 1
                print(f"Found chunk: {chunk_node.get('id')} with properties: {list(chunk_node.keys())}")
                # Extract the actual text from the chunk properties
                # Note: text_preview only has first 200 chars, we need full text
                chunk_data = {
                    "id": chunk_node.get("id"),
                    "text": chunk_node.get("text_preview", ""),  # This is truncated!
                    "chunk_index": chunk_node.get("chunk_index", 0),
                    "start_char": chunk_node.get("start_char", 0),
                    "end_char": chunk_node.get("end_char", 0),
                    "document_name": record.get("document_name"),
                    "document_id": record.get("document_id")
                }
                chunks.append(chunk_data)
            elif "d" in record:
                # This is a conversation document
                doc_node = dict(record["d"])
                chunk_count += 1
                print(f"Found conversation document: {doc_node.get('id')}")
                # Create a virtual chunk from the document
                chunk_data = {
                    "id": doc_node.get("id"),
                    "text": record.get("text", doc_node.get("content_preview", "")),
                    "chunk_index": 0,
                    "start_char": 0,
                    "end_char": len(record.get("text", doc_node.get("content_preview", ""))),
                    "document_name": record.get("document_name"),
                    "document_id": record.get("document_id"),
                    "is_conversation": True
                }
                chunks.append(chunk_data)
    
    print(f"Retrieved {chunk_count} chunks from database")
    
    # Now we need to get the full text from the actual documents
    # Group chunks by document
    chunks_by_doc = {}
    for chunk in chunks:
        doc_id = chunk["document_id"]
        if doc_id not in chunks_by_doc:
            chunks_by_doc[doc_id] = []
        chunks_by_doc[doc_id].append(chunk)
    
    # Fetch full text for each document and extract chunk text
    for doc_id, doc_chunks in chunks_by_doc.items():
        # Skip conversation documents as they don't have files
        if any(chunk.get("is_conversation") for chunk in doc_chunks):
            continue
            
        # Get document content - use Node with document type
        doc_query = """
        MATCH (d:Node {id: $doc_id, node_type: 'document'})
        RETURN d.storage_path as storage_path, d.filename as filename, d.source as source
        """
        doc_result = await db.run(doc_query, doc_id=doc_id)
        doc_record = await doc_result.single()
        
        # Skip conversation documents
        if doc_record and doc_record.get("source") == "conversation":
            continue
        
        if doc_record and doc_record["storage_path"]:
            try:
                # Read the document file
                import os
                from ..core.config import settings
                
                storage_path = doc_record["storage_path"]
                # If storage_path is relative, prepend the upload directory
                if not os.path.isabs(storage_path):
                    storage_path = os.path.join(settings.upload_dir, storage_path)
                
                if os.path.exists(storage_path):
                    logger.info(f"Reading document from: {storage_path}")
                    # Read based on file type
                    if storage_path.endswith('.txt'):
                        with open(storage_path, 'r', encoding='utf-8') as f:
                            full_text = f.read()
                    elif storage_path.endswith('.pdf'):
                        import PyPDF2
                        with open(storage_path, 'rb') as f:
                            pdf_reader = PyPDF2.PdfReader(f)
                            full_text = ""
                            for page in pdf_reader.pages:
                                full_text += page.extract_text()
                    elif storage_path.endswith('.rtf'):
                        with open(storage_path, 'r', encoding='utf-8') as f:
                            content = f.read()
                        from striprtf.striprtf import rtf_to_text
                        full_text = rtf_to_text(content)
                    else:
                        # Try reading as text
                        with open(storage_path, 'r', encoding='utf-8') as f:
                            full_text = f.read()
                    
                    logger.info(f"Document has {len(full_text)} characters")
                    
                    # Extract actual chunk text using character positions
                    for chunk in doc_chunks:
                        start = chunk.get("start_char", 0)
                        end = chunk.get("end_char", len(full_text))
                        chunk["text"] = full_text[start:end] if full_text else chunk["text"]
                        logger.info(f"Chunk {chunk['chunk_index']}: chars {start}-{end}, text length: {len(chunk['text'])}")
                        
            except Exception as e:
                logger.warning(f"Failed to read document {doc_id}: {e}")
                # Keep the preview text as fallback
        
    return chunks


async def generate_contextual_response(
    query: str,
    context: Dict[str, Any],
    environment: Dict[str, Any],
    llm_service: LLMService,
    provider: Optional[str] = None,
    conversation_history: Optional[List[Dict[str, Any]]] = None,
    query_concepts: Optional[List[Dict[str, Any]]] = None
) -> Dict[str, Any]:
    """Generate a response using LLM with full context"""
    
    # Prepare context for the prompt
    context_parts = []
    
    # Add direct matches first if available
    if "direct_matches" in context and context["direct_matches"]:
        context_parts.append("## Directly Relevant Entities:\n")
        for node in context["direct_matches"][:10]:  # Show top matches
            context_parts.append(f"### {node['label']}")
            context_parts.append(f"- Type: {node.get('node_type', 'unknown')}")
            if node.get('description'):
                context_parts.append(f"- Description: {node['description']}")
            if node.get('importance_score'):
                context_parts.append(f"- Importance: {node['importance_score']}/10")
            context_parts.append(f"- Total connections: {node.get('connection_count', 0)}")
            context_parts.append("")
        context_parts.append("---\n")
    
    # Add conversation history if available
    if conversation_history and len(conversation_history) > 0:
        context_parts.append("## Previous Conversation:\n")
        for i, exchange in enumerate(conversation_history[-5:], 1):  # Last 5 exchanges
            context_parts.append(f"User: {exchange['query']}")
            # Include first 500 chars of response to keep context manageable
            response_preview = exchange['response'][:500] + "..." if len(exchange['response']) > 500 else exchange['response']
            context_parts.append(f"Assistant: {response_preview}")
            context_parts.append("")
        context_parts.append("---\n")
    
    # Add graph context - deduplicate by source node
    if context["graph_concepts"]:
        context_parts.append("## Knowledge Graph Context:\n")
        
        # Group by source node to avoid repetition
        nodes_dict = {}
        
        # First, collect all nodes that appear in the graph concepts
        all_node_ids = set()
        for item in context["graph_concepts"]:
            source = item["source"]
            source_key = source['id']
            all_node_ids.add(source_key)
            
            if source_key not in nodes_dict:
                nodes_dict[source_key] = {
                    'node': source,
                    'relationships': []
                }
            
            if "target" in item:
                target_key = item["target"]['id']
                all_node_ids.add(target_key)
                
                # Also ensure target nodes are in the dict
                if target_key not in nodes_dict:
                    nodes_dict[target_key] = {
                        'node': item["target"],
                        'relationships': []
                    }
                
                # Add relationship to source node
                nodes_dict[source_key]['relationships'].append({
                    'type': item["relationship"]['type'],
                    'target': item["target"]
                })
        
        # Sort nodes by importance and relevance (handle None values)
        sorted_nodes = sorted(
            nodes_dict.values(), 
            key=lambda x: (
                x['node'].get('importance_score') if x['node'].get('importance_score') is not None else 0,
                len(x['relationships'])
            ),
            reverse=True
        )
        
        # Now format the most important nodes and their relationships
        for node_data in sorted_nodes[:20]:  # Show more nodes
            node = node_data['node']
            context_parts.append(f"\n### {node['label']}")
            context_parts.append(f"- Type: {node['type']}")
            if node.get('description'):
                context_parts.append(f"- Description: {node['description']}")
            if node.get('importance_score'):
                context_parts.append(f"- Importance: {node.get('importance_score', 0)}/10")
            context_parts.append(f"- Connections: {len(node_data['relationships'])}")
            
            # Sort relationships by importance of target node (handle None values)
            sorted_rels = sorted(
                node_data['relationships'],
                key=lambda r: r['target'].get('importance_score') if r['target'].get('importance_score') is not None else 0,
                reverse=True
            )
            
            # Show relationships
            if sorted_rels:
                context_parts.append("- Related to:")
                for rel in sorted_rels[:8]:  # Show more relationships
                    target = rel['target']
                    rel_str = f"  - {target['label']} ({target['type']})"
                    if target.get('description'):
                        rel_str += f" - {target['description']}"
                    rel_str += f" [via {rel['type']}]"
                    context_parts.append(rel_str)
                
                if len(node_data['relationships']) > 8:
                    context_parts.append(f"  - ... and {len(node_data['relationships']) - 8} more connections")
    
    # Add document context
    if context["document_chunks"]:
        context_parts.append("\n## Relevant Document Excerpts:\n")
        for i, chunk in enumerate(context["document_chunks"][:5], 1):
            context_parts.append(f"[{i}] From '{chunk.get('document_name', 'Unknown')}':")
            context_parts.append(chunk["text"][:500] + "..." if len(chunk["text"]) > 500 else chunk["text"])
            context_parts.append("")
    
    # Build the prompt
    system_prompt = """You are a helpful assistant that answers questions based on the provided knowledge graph and document context. 

Important instructions:
1. Always check the "Directly Relevant Entities" section first for entities that match the query
2. Use the "Knowledge Graph Context" to understand relationships between entities
3. Reference the "Document Excerpts" for detailed information
4. If an entity is mentioned in the context, acknowledge it exists and describe what you know about it
5. Be accurate and cite your sources when possible"""
    
    # Add conversation awareness
    if conversation_history and len(conversation_history) > 0:
        system_prompt += " You are continuing an ongoing conversation, so consider the previous context when answering. Refer back to earlier topics when relevant."
    
    # Apply environment parameters
    env_settings = json.loads(environment.get("settings", "{}")) if isinstance(environment.get("settings"), str) else environment.get("settings", {})
    if env_settings:
        if "temperature" in env_settings:
            system_prompt += f"\nResponse style: {'Creative' if env_settings['temperature'] > 0.7 else 'Factual'}"
        if "system_prompt" in env_settings:
            system_prompt = env_settings["system_prompt"]
    
    user_prompt = f"""Based on the following context, please answer this question:

{query}

Context:
{chr(10).join(context_parts)}

Please provide a comprehensive answer based on the available information. Build upon the previous conversation when relevant. If the context doesn't contain enough information to fully answer the question, please indicate what information is missing."""
    
    # DEBUG: Log the full prompt
    print("\n" + "="*80)
    print("SENDING TO LLM:")
    print(f"System Prompt: {system_prompt}")
    print(f"User Prompt Length: {len(user_prompt)} chars")
    print(f"Number of graph concepts: {len(context['graph_concepts'])}")
    print(f"Number of document chunks: {len(context['document_chunks'])}")
    print("-"*40)
    print("Full User Prompt:")
    print(user_prompt[:2000] + "..." if len(user_prompt) > 2000 else user_prompt)
    print("="*80 + "\n")
    
    try:
        response_text = await llm_service.generate(
            prompt=user_prompt,
            system_prompt=system_prompt,
            temperature=env_settings.get("temperature", 0.7),
            max_tokens=env_settings.get("max_tokens", 1000),
            provider=provider
        )
        
        # Extract citations from the response
        citations = []
        for i, chunk in enumerate(context["document_chunks"][:5], 1):
            if f"[{i}]" in response_text:
                citations.append({
                    "document_id": chunk["document_id"],
                    "document_name": chunk["document_name"],
                    "chunk_id": chunk.get("id"),
                    "text_excerpt": chunk["text"][:200]
                })
        
        return {
            "response": response_text,
            "citations": citations,
            "metadata": {
                "provider": provider or "default",
                "context_nodes": len(context["graph_concepts"]),
                "context_chunks": len(context["document_chunks"]),
                "temperature": env_settings.get("temperature", 0.7)
            }
        }
        
    except Exception as e:
        logger.error(f"Failed to generate response: {e}")
        raise


async def save_query_to_neo4j(
    user_id: str,
    environment_id: str,
    query_text: str,
    response_text: str,
    citations: List[Dict[str, Any]],
    metadata: Dict[str, Any],
    db: AsyncSession,
    llm_service: LLMService = None,
    graph_service: GraphService = None
) -> str:
    """Save query and response to Neo4j and optionally extract concepts to knowledge graph"""
    
    query_id = str(uuid.uuid4())
    
    # First save the query
    query = """
    CREATE (q:Query {
        id: $query_id,
        user_id: $user_id,
        environment_id: $environment_id,
        query_text: $query_text,
        response_text: $response_text,
        citations: $citations,
        metadata: $metadata,
        created_at: datetime()
    })
    RETURN q.id as id
    """
    
    result = await db.run(
        query,
        query_id=query_id,
        user_id=user_id,
        environment_id=environment_id,
        query_text=query_text,
        response_text=response_text,
        citations=json.dumps(citations),
        metadata=json.dumps(metadata)
    )
    
    record = await result.single()
    saved_id = record["id"] if record else query_id
    
    # Extract and save concepts from the conversation if services are provided
    if llm_service and graph_service:
        try:
            # Create a conversation document node first
            doc_id = f"conversation_{query_id}"
            conversation_text = f"Question: {query_text}\n\nAnswer: {response_text}"
            
            # Create or update document node for the conversation
            doc_query = """
            MERGE (d:Node {id: $doc_id})
            ON CREATE SET
                d.node_type = 'document',
                d.filename = $filename,
                d.environment_id = $env_id,
                d.storage_path = $storage_path,
                d.content_preview = $content_preview,
                d.source = 'conversation',
                d.query_id = $query_id,
                d.importance_score = 3,  // Conversation documents have moderate importance
                d.created_at = datetime()
            ON MATCH SET
                d.content_preview = $content_preview,
                d.updated_at = datetime()
            RETURN d
            """
            
            await db.run(
                doc_query,
                doc_id=doc_id,
                filename=f"Conversation_{saved_id[:8]}.txt",
                env_id=environment_id,
                storage_path=f"conversations/{query_id}.txt",  # Virtual path
                content_preview=conversation_text[:500],
                query_id=query_id
            )
            
            # Extract concepts from the conversation
            concepts_prompt = f"""Extract key concepts, entities, and relationships from this conversation.
Return ONLY a valid JSON object with this structure:
{{
    "concepts": [
        {{
            "text": "concept name",
            "type": "person/place/thing/idea/etc",
            "description": "brief description"
        }}
    ],
    "relationships": [
        {{
            "source": "concept1",
            "target": "concept2",
            "type": "relationship_type",
            "description": "how they relate"
        }}
    ]
}}

Conversation:
{conversation_text}"""

            concepts_response = await llm_service.generate(
                concepts_prompt,
                temperature=0.3,
                max_tokens=1000
            )
            
            # Parse the response
            import re
            json_match = re.search(r'\{[\s\S]*\}', concepts_response)
            if json_match:
                extracted_data = json.loads(json_match.group())
                concepts = extracted_data.get("concepts", [])
                relationships = extracted_data.get("relationships", [])
                
                # Add concepts to the knowledge graph
                for concept in concepts:
                    # Create or update the concept node
                    node_id = str(uuid.uuid4())
                    concept_query = """
                    MERGE (n:Node {label: $label, environment_id: $env_id})
                    ON CREATE SET 
                        n.id = $node_id,
                        n.node_type = $node_type,
                        n.description = $description,
                        n.importance_score = 5,
                        n.created_at = datetime(),
                        n.source = 'conversation',
                        n.conversation_query_id = $query_id,
                        n.source_document_ids = [$doc_id]
                    ON MATCH SET
                        n.description = CASE 
                            WHEN n.description IS NULL OR n.description = '' 
                            THEN $description 
                            ELSE n.description 
                        END,
                        n.updated_at = datetime(),
                        n.source_document_ids = CASE
                            WHEN $doc_id IN n.source_document_ids
                            THEN n.source_document_ids
                            ELSE n.source_document_ids + $doc_id
                        END
                    WITH n
                    RETURN n.id as node_id
                    """
                    
                    await db.run(
                        concept_query,
                        label=concept["text"],
                        env_id=environment_id,
                        node_id=node_id,
                        node_type=concept.get("type", "concept"),
                        description=concept.get("description", ""),
                        importance=importance,
                        query_id=query_id,
                        doc_id=doc_id
                    )
                    
                    # Create relationship from document to concept
                    edge_query = """
                    MATCH (d:Node {id: $doc_id})
                    MATCH (n:Node {id: $node_id})
                    MERGE (d)-[r:EDGE {edge_type: 'mentions'}]->(n)
                    ON CREATE SET
                        r.id = $edge_id,
                        r.weight = 1.0,
                        r.created_at = datetime()
                    """
                    
                    await db.run(
                        edge_query,
                        doc_id=doc_id,
                        node_id=node_id,
                        edge_id=str(uuid.uuid4())
                    )
                
                # Add relationships
                for rel in relationships:
                    rel_query = """
                    MATCH (source:Node {label: $source, environment_id: $env_id})
                    MATCH (target:Node {label: $target, environment_id: $env_id})
                    MERGE (source)-[r:EDGE {edge_type: $rel_type}]->(target)
                    ON CREATE SET
                        r.id = $edge_id,
                        r.description = $description,
                        r.weight = 1.0,
                        r.source = 'conversation',
                        r.conversation_query_id = $query_id,
                        r.created_at = datetime()
                    RETURN r
                    """
                    
                    await db.run(
                        rel_query,
                        source=rel["source"],
                        target=rel["target"],
                        env_id=environment_id,
                        rel_type=rel.get("type", "related_to"),
                        edge_id=str(uuid.uuid4()),
                        description=rel.get("description", ""),
                        weight=weight,
                        query_id=query_id
                    )
                
                logger.info(f"Extracted {len(concepts)} concepts and {len(relationships)} relationships from conversation {query_id}")
                
                # Update the query metadata to mark concepts as extracted
                update_query = """
                MATCH (q:Query {id: $query_id})
                SET q.metadata = $metadata
                RETURN q
                """
                
                # Parse existing metadata and update
                try:
                    existing_metadata = json.loads(metadata if isinstance(metadata, str) else json.dumps(metadata))
                    existing_metadata['concepts_extracted'] = True
                    existing_metadata['concepts_count'] = len(concepts)
                    existing_metadata['relationships_count'] = len(relationships)
                    
                    await db.run(
                        update_query,
                        query_id=query_id,
                        metadata=json.dumps(existing_metadata)
                    )
                except Exception as meta_e:
                    logger.error(f"Failed to update metadata: {meta_e}")
                
        except Exception as e:
            logger.error(f"Failed to extract concepts from conversation: {e}")
            # Don't fail the whole operation if concept extraction fails
    
    return saved_id
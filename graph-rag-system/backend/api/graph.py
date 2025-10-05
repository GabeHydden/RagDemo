from fastapi import APIRouter, HTTPException, Depends, status
from typing import List, Optional, Dict, Any
from neo4j import AsyncSession

from ..models import (
    GraphNode, GraphEdge, GraphQuery, GraphSearchResult,
    GraphSuggestion, NodeType, EdgeType, User
)
from ..services import GraphService
from ..core.database import get_db
from ..core.auth import get_current_user
from ..utils import convert_neo4j_record


router = APIRouter()


@router.get("/explorer/{environment_id}")
async def get_graph_data(
    environment_id: str,
    node_types: Optional[str] = None,  # comma-separated list
    limit: int = 500,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db)
):
    """Get graph data for visualization"""
    print(f"=== Getting graph data for environment: {environment_id} ===")
    
    # Parse node types
    type_filter = []
    if node_types:
        type_filter = [t.strip() for t in node_types.split(",")]
    
    # First, let's check if there are any nodes at all
    count_query = """
    MATCH (n)
    RETURN count(n) as total_count,
           count(DISTINCT n.environment_id) as env_count,
           collect(DISTINCT n.environment_id)[0..10] as env_ids,
           collect(DISTINCT labels(n))[0..10] as node_labels
    """
    
    count_result = await session.run(count_query)
    count_record = await count_result.single()
    print(f"=== Total nodes: {count_record['total_count']}, Environments: {count_record['env_ids']}, Labels: {count_record['node_labels']} ===")
    
    # Check for nodes specifically in this environment
    env_check_query = """
    MATCH (n)
    WHERE n.environment_id = $environment_id
    RETURN count(n) as env_node_count
    """
    
    env_result = await session.run(env_check_query, environment_id=environment_id)
    env_record = await env_result.single()
    print(f"=== Nodes in environment {environment_id}: {env_record['env_node_count']} ===")
    
    # Also check Node-labeled nodes specifically
    node_check_query = """
    MATCH (n:Node)
    WHERE n.environment_id = $environment_id
    RETURN count(n) as node_count
    """
    
    node_result = await session.run(node_check_query, environment_id=environment_id)
    node_record = await node_result.single()
    print(f"=== Node-labeled nodes in environment {environment_id}: {node_record['node_count']} ===")
    
    # Let's also check what properties the nodes actually have
    sample_query = """
    MATCH (n)
    RETURN n, labels(n) as node_labels
    LIMIT 5
    """
    
    sample_result = await session.run(sample_query)
    print("=== Sample nodes: ===")
    async for record in sample_result:
        node = record["n"]
        print(f"Labels: {record['node_labels']}, Properties: {dict(node)}")
    
    # Query to get nodes and relationships
    # Include nodes from the selected environment, default environment, or no environment
    # Only filter nodes that are of type Node (not User, Environment, Document)
    query = """
    MATCH (n)
    WHERE (
        ('Node' IN labels(n) AND (
            n.environment_id = $environment_id 
            OR n.environment_id = 'default' 
            OR n.environment_id IS NULL
        ) AND ($type_filter = [] OR n.node_type IN $type_filter))
        OR ('Document' IN labels(n) AND (
            n.environment_id = $environment_id 
            OR n.environment_id = 'default' 
            OR n.environment_id IS NULL
        ))
    )
    WITH n, labels(n) as node_labels LIMIT $limit
    OPTIONAL MATCH (n)-[r:EDGE]-(m)
    WHERE ('Node' IN labels(m) OR 'Document' IN labels(m)) 
        AND (m.environment_id = $environment_id OR m.environment_id = 'default' OR m.environment_id IS NULL)
    RETURN 
        collect(DISTINCT {node: n, labels: node_labels}) as nodes_with_labels, 
        collect(DISTINCT {
            edge: r, 
            source_id: CASE WHEN startNode(r) = n THEN n.id ELSE m.id END,
            target_id: CASE WHEN endNode(r) = n THEN n.id ELSE m.id END,
            source: startNode(r),
            target: endNode(r)
        }) as edges_with_nodes,
        collect(DISTINCT {node: m, labels: labels(m)}) as connected_nodes_with_labels
    """
    
    result = await session.run(
        query,
        environment_id=environment_id,
        type_filter=type_filter,
        limit=limit
    )
    
    record = await result.single()
    
    # Process nodes
    all_nodes = {}
    if record and record["nodes_with_labels"]:
        for node_info in record["nodes_with_labels"]:
            node_data = convert_neo4j_record(node_info["node"])
            node_labels = node_info["labels"]
            
            # Skip if no id field
            if "id" not in node_data:
                continue
                
            # Determine node type based on labels or node_type property
            node_type = node_data.get("node_type", "unknown")
            if "Document" in node_labels:
                node_type = "document"
            
            all_nodes[node_data["id"]] = {
                "id": node_data["id"],
                "label": node_data.get("label", node_data.get("filename", "")),
                "type": node_type,
                "properties": node_data.get("properties", {}),
                "importance_score": node_data.get("importance_score", 1.0),
                "created_at": node_data.get("created_at")
            }
    
    if record and record["connected_nodes_with_labels"]:
        for node_info in record["connected_nodes_with_labels"]:
            node_data = convert_neo4j_record(node_info["node"])
            node_labels = node_info["labels"]
            
            # Skip if no id field
            if "id" not in node_data:
                continue
                
            if node_data["id"] not in all_nodes:
                # Determine node type based on labels or node_type property
                node_type = node_data.get("node_type", "unknown")
                if "Document" in node_labels:
                    node_type = "document"
                    
                all_nodes[node_data["id"]] = {
                    "id": node_data["id"],
                    "label": node_data.get("label", node_data.get("filename", "")),
                    "type": node_type,
                    "properties": node_data.get("properties", {}),
                    "importance_score": node_data.get("importance_score", 1.0),
                    "created_at": node_data.get("created_at")
                }
    
    # Process edges
    edges = []
    if record and record["edges_with_nodes"]:
        for edge_info in record["edges_with_nodes"]:
            if edge_info["edge"]:
                edge_data = convert_neo4j_record(edge_info["edge"])
                # Use the computed source_id and target_id from the query
                source_id = edge_info["source_id"]
                target_id = edge_info["target_id"]
                
                # Skip if source or target is not in our node set
                if source_id not in all_nodes or target_id not in all_nodes:
                    continue
                    
                edges.append({
                    "id": edge_data.get("id", ""),
                    "source": source_id,
                    "target": target_id,
                    "type": edge_data.get("edge_type", "relates_to"),
                    "weight": edge_data.get("weight", 1.0),
                    "confidence": edge_data.get("confidence_score", 1.0),
                    "properties": edge_data.get("properties", {})
                })
    
    print(f"=== Found {len(all_nodes)} nodes and {len(edges)} edges ===")
    
    return {
        "nodes": list(all_nodes.values()),
        "edges": edges,
        "stats": {
            "total_nodes": len(all_nodes),
            "total_edges": len(edges)
        }
    }


@router.put("/nodes/{node_id}")
async def update_node(
    node_id: str,
    update_data: Dict[str, Any],
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db)
):
    """Update a node's properties"""
    print(f"=== Updating node {node_id} ===")
    
    # Build SET clause dynamically
    set_clauses = []
    params = {"node_id": node_id}
    
    if "label" in update_data:
        set_clauses.append("n.label = $label")
        params["label"] = update_data["label"]
    
    if "importance_score" in update_data:
        set_clauses.append("n.importance_score = $importance_score")
        params["importance_score"] = float(update_data["importance_score"])
    
    if "properties" in update_data:
        # Merge properties
        set_clauses.append("n.properties = n.properties + $properties")
        params["properties"] = update_data["properties"]
    
    set_clauses.append("n.updated_at = datetime()")
    set_clauses.append("n.updated_by = $updated_by")
    params["updated_by"] = current_user.id
    
    query = f"""
    MATCH (n:Node {{id: $node_id}})
    SET {', '.join(set_clauses)}
    RETURN n
    """
    
    result = await session.run(query, **params)
    record = await result.single()
    
    if not record:
        raise HTTPException(status_code=404, detail="Node not found")
    
    return {"status": "updated", "node_id": node_id}


@router.put("/edges/{edge_id}")
async def update_edge(
    edge_id: str,
    update_data: Dict[str, Any],
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db)
):
    """Update an edge's properties"""
    print(f"=== Updating edge {edge_id} ===")
    
    # Build SET clause dynamically
    set_clauses = []
    params = {"edge_id": edge_id}
    
    if "weight" in update_data:
        set_clauses.append("r.weight = $weight")
        params["weight"] = float(update_data["weight"])
    
    if "confidence_score" in update_data:
        set_clauses.append("r.confidence_score = $confidence_score")
        params["confidence_score"] = float(update_data["confidence_score"])
    
    if "properties" in update_data:
        # Merge properties
        set_clauses.append("r.properties = r.properties + $properties")
        params["properties"] = update_data["properties"]
    
    set_clauses.append("r.updated_at = datetime()")
    set_clauses.append("r.updated_by = $updated_by")
    params["updated_by"] = current_user.id
    
    query = f"""
    MATCH ()-[r:EDGE {{id: $edge_id}}]->()
    SET {', '.join(set_clauses)}
    RETURN r
    """
    
    result = await session.run(query, **params)
    record = await result.single()
    
    if not record:
        raise HTTPException(status_code=404, detail="Edge not found")
    
    return {"status": "updated", "edge_id": edge_id}


@router.post("/concepts", response_model=GraphNode)
async def create_concept(
    node: GraphNode,
    current_user = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Create a new concept node"""
    
    # TODO: Verify user has access to environment
    
    graph_service = GraphService()
    
    # Set created_by
    node.created_by = current_user.id
    
    created_node = await graph_service.create_node(node)
    
    return created_node


@router.put("/connections", response_model=GraphEdge)
async def create_connection(
    edge: GraphEdge,
    current_user = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Create a connection between nodes"""
    
    # TODO: Verify user has access to environment
    
    graph_service = GraphService()
    
    # Set created_by
    edge.created_by = current_user.id
    
    created_edge = await graph_service.create_edge(edge)
    
    return created_edge


@router.get("/suggestions/{document_id}", response_model=List[GraphSuggestion])
async def get_connection_suggestions(
    document_id: str,
    environment_id: str,
    limit: int = 20,
    current_user = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Get AI-suggested connections for a document"""
    
    # TODO: Verify user has access to environment and document
    
    graph_service = GraphService()
    
    suggestions = await graph_service.suggest_connections(
        document_id=document_id,
        environment_id=environment_id,
        limit=limit
    )
    
    return suggestions


@router.post("/connections/approve")
async def approve_connections(
    suggestion_ids: List[str],
    current_user = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Approve suggested connections"""
    
    # TODO: Implement approval logic
    # This would create actual edges from suggestions
    
    return {
        "status": "approved",
        "connections_created": len(suggestion_ids)
    }


@router.post("/search", response_model=GraphSearchResult)
async def search_graph(
    query: GraphQuery,
    current_user = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Search the knowledge graph"""
    
    # TODO: Verify user has access to environment
    
    graph_service = GraphService()
    
    result = await graph_service.traverse_graph(query)
    
    return result


@router.delete("/nodes/{node_id}")
async def delete_node(
    node_id: str,
    environment_id: str,
    current_user = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Delete a node from the graph"""
    
    # TODO: Verify user has access to environment and permission to delete
    
    graph_service = GraphService()
    
    deleted = await graph_service.delete_node(node_id, environment_id)
    
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Node not found"
        )
    
    return {"status": "deleted", "node_id": node_id}


@router.delete("/edges/{edge_id}")
async def delete_edge(
    edge_id: str,
    environment_id: str,
    current_user = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Delete an edge from the graph"""
    
    # TODO: Verify user has access to environment and permission to delete
    
    graph_service = GraphService()
    
    deleted = await graph_service.delete_edge(edge_id, environment_id)
    
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Edge not found"
        )
    
    return {"status": "deleted", "edge_id": edge_id}


@router.put("/edges/{edge_id}/verify")
async def verify_edge(
    edge_id: str,
    environment_id: str,
    current_user = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Mark an edge as verified"""
    
    # TODO: Verify user has access to environment
    
    graph_service = GraphService()
    
    await graph_service.verify_edge(
        edge_id=edge_id,
        environment_id=environment_id,
        verified_by=current_user.id
    )
    
    return {"status": "verified", "edge_id": edge_id}
from typing import Dict, List, Optional, Any
from pydantic import BaseModel, Field
from enum import Enum
from datetime import datetime
from uuid import uuid4

from .base import BaseModelWithId


class NodeType(str, Enum):
    DOCUMENT = "document"
    CONCEPT = "concept"
    ENTITY = "entity"
    SECTION = "section"
    CHUNK = "chunk"


class EdgeType(str, Enum):
    REFERENCES = "references"
    RELATES_TO = "relates_to"
    CONTAINS = "contains"
    DEFINES = "defines"
    MENTIONS = "mentions"
    PRECEDES = "precedes"
    FOLLOWS = "follows"


class GraphNode(BaseModelWithId):
    node_type: NodeType
    label: str
    properties: Dict[str, Any] = Field(default_factory=dict)
    environment_id: str
    source_document_ids: List[str] = Field(default_factory=list)
    embedding: Optional[List[float]] = None
    importance_score: float = Field(default=1.0, ge=0.0, le=10.0)
    
    class Config:
        json_schema_extra = {
            "example": {
                "node_type": "concept",
                "label": "Machine Learning",
                "properties": {
                    "definition": "A subset of AI...",
                    "aliases": ["ML", "machine learning"],
                    "category": "technology"
                },
                "environment_id": "env-123",
                "source_document_ids": ["doc-456"],
                "importance_score": 8.5
            }
        }


class GraphEdge(BaseModelWithId):
    edge_type: EdgeType
    source_node_id: str
    target_node_id: str
    properties: Dict[str, Any] = Field(default_factory=dict)
    confidence_score: float = Field(default=1.0, ge=0.0, le=1.0)
    weight: float = Field(default=1.0, ge=0.0)
    environment_id: str
    source_document_ids: List[str] = Field(default_factory=list)
    created_by: str  # user_id or "system"
    verified: bool = Field(default=False)
    
    class Config:
        json_schema_extra = {
            "example": {
                "edge_type": "relates_to",
                "source_node_id": "node-123",
                "target_node_id": "node-456",
                "properties": {
                    "relationship_strength": "strong",
                    "context": "Used together in implementation"
                },
                "confidence_score": 0.85,
                "weight": 2.5,
                "environment_id": "env-123"
            }
        }


class GraphConnection(BaseModel):
    source_node: GraphNode
    edge: GraphEdge
    target_node: GraphNode
    path_length: int = 1
    combined_confidence: float = Field(ge=0.0, le=1.0)


class GraphSuggestion(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    edge_type: EdgeType
    source_node_id: str
    target_node_id: str
    confidence_score: float
    reasoning: str
    evidence: List[Dict[str, Any]]
    suggested_properties: Dict[str, Any] = Field(default_factory=dict)
    
    
class GraphQuery(BaseModel):
    start_nodes: Optional[List[str]] = None
    node_types: Optional[List[NodeType]] = None
    edge_types: Optional[List[EdgeType]] = None
    max_depth: int = Field(default=2, ge=1, le=5)
    min_confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    environment_id: str
    include_embeddings: bool = Field(default=False)


class GraphSearchResult(BaseModel):
    nodes: List[GraphNode]
    edges: List[GraphEdge]
    connections: List[GraphConnection]
    total_nodes: int
    total_edges: int
    query_time_ms: float
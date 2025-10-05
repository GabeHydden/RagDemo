from typing import List, Dict, Optional, Any, Tuple
from datetime import datetime
import asyncio
from neo4j import AsyncGraphDatabase, AsyncDriver
from neo4j.exceptions import Neo4jError
from neo4j.time import DateTime as Neo4jDateTime

from ..models import (
    GraphNode, GraphEdge, GraphConnection, GraphQuery, GraphSearchResult,
    NodeType, EdgeType, GraphSuggestion
)
from ..config import settings


class GraphService:
    def __init__(self):
        self.driver: AsyncDriver = AsyncGraphDatabase.driver(
            settings.neo4j_uri,
            auth=(settings.neo4j_user, settings.neo4j_password)
        )
        self.database = settings.neo4j_database
    
    async def close(self):
        await self.driver.close()
    
    async def create_indexes(self):
        async with self.driver.session() as session:
            queries = [
                "CREATE INDEX node_id IF NOT EXISTS FOR (n:Node) ON (n.id)",
                "CREATE INDEX node_env IF NOT EXISTS FOR (n:Node) ON (n.environment_id)",
                "CREATE INDEX node_type IF NOT EXISTS FOR (n:Node) ON (n.node_type)",
                "CREATE INDEX edge_id IF NOT EXISTS FOR ()-[r:EDGE]-() ON (r.id)",
                "CREATE INDEX edge_env IF NOT EXISTS FOR ()-[r:EDGE]-() ON (r.environment_id)",
                "CREATE FULLTEXT INDEX node_label IF NOT EXISTS FOR (n:Node) ON EACH [n.label]",
            ]
            
            for query in queries:
                try:
                    await session.run(query)
                except Neo4jError:
                    pass
    
    async def create_node(self, node: GraphNode) -> GraphNode:
        async with self.driver.session() as session:
            query = """
            CREATE (n:Node {
                id: $id,
                node_type: $node_type,
                label: $label,
                environment_id: $environment_id,
                created_at: datetime($created_at),
                importance_score: $importance_score,
                occurrences: 1
            })
            SET n += $properties
            SET n.source_document_ids = $source_document_ids
            RETURN n
            """
            
            result = await session.run(
                query,
                id=node.id,
                node_type=node.node_type.value,
                label=node.label,
                environment_id=node.environment_id,
                created_at=node.created_at.isoformat(),
                importance_score=node.importance_score,
                properties=node.properties,
                source_document_ids=node.source_document_ids
            )
            
            return node
    
    async def create_edge(self, edge: GraphEdge) -> GraphEdge:
        async with self.driver.session() as session:
            query = """
            MATCH (source:Node {id: $source_node_id, environment_id: $environment_id})
            MATCH (target:Node {id: $target_node_id, environment_id: $environment_id})
            CREATE (source)-[r:EDGE {
                id: $id,
                edge_type: $edge_type,
                environment_id: $environment_id,
                created_at: datetime($created_at),
                confidence_score: $confidence_score,
                weight: $weight,
                created_by: $created_by,
                verified: $verified
            }]->(target)
            SET r += $properties
            SET r.source_document_ids = $source_document_ids
            RETURN r
            """
            
            await session.run(
                query,
                id=edge.id,
                source_node_id=edge.source_node_id,
                target_node_id=edge.target_node_id,
                edge_type=edge.edge_type.value,
                environment_id=edge.environment_id,
                created_at=edge.created_at.isoformat(),
                confidence_score=edge.confidence_score,
                weight=edge.weight,
                created_by=edge.created_by,
                verified=edge.verified,
                properties=edge.properties,
                source_document_ids=edge.source_document_ids
            )
            
            return edge
    
    async def get_node(self, node_id: str, environment_id: str) -> Optional[GraphNode]:
        async with self.driver.session() as session:
            query = """
            MATCH (n:Node {id: $id, environment_id: $environment_id})
            RETURN n
            """
            
            result = await session.run(query, id=node_id, environment_id=environment_id)
            record = await result.single()
            
            if record:
                return self._record_to_node(record["n"])
            return None
    
    async def find_nodes_by_label(
        self, 
        label: str, 
        environment_id: str,
        node_type: Optional[NodeType] = None
    ) -> List[GraphNode]:
        async with self.driver.session() as session:
            query = """
            CALL db.index.fulltext.queryNodes('node_label', $label)
            YIELD node, score
            WHERE node.environment_id = $environment_id
            """
            
            if node_type:
                query += " AND node.node_type = $node_type"
            
            query += " RETURN node, score ORDER BY score DESC LIMIT 50"
            
            params = {"label": label, "environment_id": environment_id}
            if node_type:
                params["node_type"] = node_type.value
            
            result = await session.run(query, **params)
            nodes = []
            
            async for record in result:
                node = self._record_to_node(record["node"])
                nodes.append(node)
            
            return nodes
    
    async def traverse_graph(self, query: GraphQuery) -> GraphSearchResult:
        start_time = datetime.utcnow()
        
        async with self.driver.session() as session:
            if query.start_nodes:
                match_clause = "MATCH (start:Node) WHERE start.id IN $start_nodes"
                params = {"start_nodes": query.start_nodes}
            else:
                match_clause = "MATCH (start:Node)"
                params = {}
            
            params["environment_id"] = query.environment_id
            params["max_depth"] = query.max_depth
            params["min_confidence"] = query.min_confidence
            
            cypher_query = f"""
            {match_clause} AND start.environment_id = $environment_id
            CALL apoc.path.subgraphAll(start, {{
                maxLevel: $max_depth,
                relationshipFilter: 'EDGE>',
                labelFilter: '+Node'
            }})
            YIELD nodes, relationships
            WITH nodes, relationships
            UNWIND nodes AS node
            WITH DISTINCT node, relationships
            WHERE node.environment_id = $environment_id
            """
            
            if query.node_types:
                cypher_query += " AND node.node_type IN $node_types"
                params["node_types"] = [nt.value for nt in query.node_types]
            
            cypher_query += """
            WITH COLLECT(DISTINCT node) AS all_nodes, relationships
            UNWIND relationships AS rel
            WITH all_nodes, COLLECT(DISTINCT rel) AS all_rels
            WHERE ALL(r IN all_rels WHERE r.confidence_score >= $min_confidence)
            """
            
            if query.edge_types:
                cypher_query += " AND ALL(r IN all_rels WHERE r.edge_type IN $edge_types)"
                params["edge_types"] = [et.value for et in query.edge_types]
            
            cypher_query += " RETURN all_nodes, all_rels"
            
            result = await session.run(cypher_query, **params)
            record = await result.single()
            
            if record:
                nodes = [self._record_to_node(n) for n in record["all_nodes"]]
                edges = [self._record_to_edge(e) for e in record["all_rels"]]
                connections = await self._build_connections(nodes, edges)
            else:
                nodes, edges, connections = [], [], []
            
            query_time_ms = (datetime.utcnow() - start_time).total_seconds() * 1000
            
            return GraphSearchResult(
                nodes=nodes,
                edges=edges,
                connections=connections,
                total_nodes=len(nodes),
                total_edges=len(edges),
                query_time_ms=query_time_ms
            )
    
    async def suggest_connections(
        self,
        document_id: str,
        environment_id: str,
        limit: int = 20
    ) -> List[GraphSuggestion]:
        async with self.driver.session() as session:
            query = """
            MATCH (doc_nodes:Node {environment_id: $environment_id})
            WHERE $document_id IN doc_nodes.source_document_ids
            WITH COLLECT(doc_nodes) AS source_nodes
            
            MATCH (target:Node {environment_id: $environment_id})
            WHERE NOT $document_id IN target.source_document_ids
            AND ANY(source IN source_nodes WHERE 
                source.node_type = target.node_type OR
                EXISTS((source)-[:EDGE]-(target))
            )
            
            WITH source_nodes, target
            UNWIND source_nodes AS source
            WITH source, target,
                 gds.similarity.cosine(source.embedding, target.embedding) AS similarity
            WHERE similarity > 0.7
            
            RETURN source.id AS source_id, 
                   target.id AS target_id,
                   similarity,
                   source.label AS source_label,
                   target.label AS target_label
            ORDER BY similarity DESC
            LIMIT $limit
            """
            
            result = await session.run(
                query,
                document_id=document_id,
                environment_id=environment_id,
                limit=limit
            )
            
            suggestions = []
            async for record in result:
                suggestion = GraphSuggestion(
                    edge_type=EdgeType.RELATES_TO,
                    source_node_id=record["source_id"],
                    target_node_id=record["target_id"],
                    confidence_score=record["similarity"],
                    reasoning=f"High semantic similarity between '{record['source_label']}' and '{record['target_label']}'",
                    evidence=[{
                        "type": "cosine_similarity",
                        "value": record["similarity"],
                        "source_label": record["source_label"],
                        "target_label": record["target_label"]
                    }]
                )
                suggestions.append(suggestion)
            
            return suggestions
    
    async def update_node_embedding(
        self,
        node_id: str,
        embedding: List[float],
        environment_id: str
    ):
        async with self.driver.session() as session:
            query = """
            MATCH (n:Node {id: $id, environment_id: $environment_id})
            SET n.embedding = $embedding
            RETURN n
            """
            
            await session.run(
                query,
                id=node_id,
                environment_id=environment_id,
                embedding=embedding
            )
    
    async def delete_node(self, node_id: str, environment_id: str) -> bool:
        async with self.driver.session() as session:
            query = """
            MATCH (n:Node {id: $id, environment_id: $environment_id})
            DETACH DELETE n
            RETURN COUNT(n) > 0 AS deleted
            """
            
            result = await session.run(query, id=node_id, environment_id=environment_id)
            record = await result.single()
            return record["deleted"] if record else False
    
    async def delete_edge(self, edge_id: str, environment_id: str) -> bool:
        async with self.driver.session() as session:
            query = """
            MATCH ()-[r:EDGE {id: $id, environment_id: $environment_id}]-()
            DELETE r
            RETURN COUNT(r) > 0 AS deleted
            """
            
            result = await session.run(query, id=edge_id, environment_id=environment_id)
            record = await result.single()
            return record["deleted"] if record else False
    
    async def verify_edge(self, edge_id: str, environment_id: str, verified_by: str):
        async with self.driver.session() as session:
            query = """
            MATCH ()-[r:EDGE {id: $id, environment_id: $environment_id}]-()
            SET r.verified = true, r.verified_by = $verified_by, r.verified_at = datetime()
            RETURN r
            """
            
            await session.run(
                query,
                id=edge_id,
                environment_id=environment_id,
                verified_by=verified_by
            )
    
    def _record_to_node(self, record) -> GraphNode:
        props = dict(record)
        
        # Convert Neo4j DateTime to Python datetime
        created_at = props.pop("created_at", datetime.utcnow())
        if isinstance(created_at, Neo4jDateTime):
            created_at = created_at.to_native()
        
        return GraphNode(
            id=props.pop("id"),
            node_type=NodeType(props.pop("node_type")),
            label=props.pop("label"),
            environment_id=props.pop("environment_id"),
            created_at=created_at,
            importance_score=props.pop("importance_score", 1.0),
            source_document_ids=props.pop("source_document_ids", []),
            embedding=props.pop("embedding", None),
            properties=props
        )
    
    def _record_to_edge(self, record) -> GraphEdge:
        props = dict(record)
        
        # Convert Neo4j DateTime to Python datetime
        created_at = props.pop("created_at", datetime.utcnow())
        if isinstance(created_at, Neo4jDateTime):
            created_at = created_at.to_native()
        
        return GraphEdge(
            id=props.pop("id"),
            edge_type=EdgeType(props.pop("edge_type")),
            source_node_id=props.pop("source_node_id", ""),
            target_node_id=props.pop("target_node_id", ""),
            environment_id=props.pop("environment_id"),
            created_at=created_at,
            confidence_score=props.pop("confidence_score", 1.0),
            weight=props.pop("weight", 1.0),
            created_by=props.pop("created_by", "system"),
            verified=props.pop("verified", False),
            source_document_ids=props.pop("source_document_ids", []),
            properties=props
        )
    
    async def _build_connections(
        self,
        nodes: List[GraphNode],
        edges: List[GraphEdge]
    ) -> List[GraphConnection]:
        node_map = {node.id: node for node in nodes}
        connections = []
        
        for edge in edges:
            if edge.source_node_id in node_map and edge.target_node_id in node_map:
                connection = GraphConnection(
                    source_node=node_map[edge.source_node_id],
                    edge=edge,
                    target_node=node_map[edge.target_node_id],
                    combined_confidence=edge.confidence_score
                )
                connections.append(connection)
        
        return connections
    
    async def clear_all_data(self):
        """Clear all data from the graph database."""
        async with self.driver.session() as session:
            # Delete all relationships first
            await session.run("MATCH ()-[r]-() DELETE r")
            # Then delete all nodes
            await session.run("MATCH (n) DELETE n")
    
    async def clear_environment_data(self, environment_id: str):
        """Clear all data for a specific environment."""
        async with self.driver.session() as session:
            # Delete all relationships for this environment
            await session.run(
                "MATCH ()-[r:EDGE {environment_id: $env_id}]-() DELETE r",
                env_id=environment_id
            )
            # Then delete all nodes for this environment
            await session.run(
                "MATCH (n:Node {environment_id: $env_id}) DELETE n",
                env_id=environment_id
            )
    
    async def get_concepts_for_environment(
        self, 
        environment_id: str
    ) -> List[Dict[str, Any]]:
        """Get all concepts (entities and concepts) for an environment."""
        async with self.driver.session() as session:
            query = """
            MATCH (n:Node {environment_id: $env_id})
            WHERE n.node_type IN ['entity', 'concept']
            RETURN n.label as label, 
                   n.node_type as type, 
                   COALESCE(n.description, '') as description,
                   COALESCE(n.occurrences, 1) as occurrences,
                   n as node
            ORDER BY COALESCE(n.occurrences, 1) DESC, n.label
            """
            
            result = await session.run(query, env_id=environment_id)
            concepts = []
            async for record in result:
                concepts.append({
                    "label": record["label"],
                    "type": record["type"],
                    "description": record["description"],
                    "occurrences": record["occurrences"]
                })
            return concepts
    
    async def get_node_by_label(
        self,
        label: str,
        environment_id: str
    ) -> Optional[GraphNode]:
        """Get a node by its label in a specific environment."""
        async with self.driver.session() as session:
            query = """
            MATCH (n:Node {label: $label, environment_id: $env_id})
            RETURN n
            LIMIT 1
            """
            
            result = await session.run(
                query, 
                label=label, 
                env_id=environment_id
            )
            record = await result.single()
            
            if record:
                return self._record_to_node(record["n"])
            return None
    
    async def update_node_property(
        self,
        node_id: str,
        property_name: str,
        property_value: Any,
        environment_id: str
    ):
        """Update a specific property of a node."""
        async with self.driver.session() as session:
            # Build the query dynamically based on the property name
            query = f"""
            MATCH (n:Node {{id: $node_id, environment_id: $env_id}})
            SET n.{property_name} = $value
            """
            
            await session.run(
                query,
                node_id=node_id,
                env_id=environment_id,
                value=property_value
            )
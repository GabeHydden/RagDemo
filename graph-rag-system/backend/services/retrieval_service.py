from typing import List, Dict, Optional, Tuple, Any
import asyncio
from datetime import datetime
import numpy as np
from sklearn.metrics.pairwise import cosine_similarity
import re

from ..models import (
    DocumentChunk, GraphNode, GraphEdge, GraphQuery,
    Environment, EnvironmentSettings, NodeType, EdgeType
)
from .graph_service import GraphService
from .extraction_service import EmbeddingService, ConceptExtractor, EntityExtractor
from ..config import settings


class VectorStore:
    """Abstract interface for vector databases"""
    
    async def search(
        self,
        query_embedding: List[float],
        environment_id: str,
        top_k: int = 10,
        filters: Optional[Dict] = None
    ) -> List[Tuple[str, float]]:
        raise NotImplementedError
    
    async def delete(self, ids: List[str], environment_id: str):
        raise NotImplementedError


class PineconeStore(VectorStore):
    def __init__(self):
        import pinecone
        pinecone.init(
            api_key=settings.pinecone_api_key,
            environment=settings.pinecone_environment
        )
        self.index = pinecone.Index(settings.pinecone_index)
    
    async def upsert(self, vectors: List[Tuple[str, List[float], Dict]]):
        """Upsert vectors with metadata"""
        self.index.upsert(vectors=vectors)
    
    async def search(
        self,
        query_embedding: List[float],
        environment_id: str,
        top_k: int = 10,
        filters: Optional[Dict] = None
    ) -> List[Tuple[str, float]]:
        metadata_filter = {"environment_id": environment_id}
        if filters:
            metadata_filter.update(filters)
        
        results = self.index.query(
            vector=query_embedding,
            top_k=top_k,
            filter=metadata_filter,
            include_metadata=True
        )
        
        return [(match["id"], match["score"]) for match in results["matches"]]
    
    async def delete(self, ids: List[str], environment_id: str):
        """Delete vectors by IDs"""
        if ids:
            self.index.delete(ids=ids)


class QdrantStore(VectorStore):
    def __init__(self):
        from qdrant_client import QdrantClient
        from qdrant_client.models import Distance, VectorParams
        
        self.client = QdrantClient(
            url=settings.qdrant_url,
            api_key=settings.qdrant_api_key
        )
        self.collection = settings.qdrant_collection
        
        # Ensure collection exists
        try:
            self.client.create_collection(
                collection_name=self.collection,
                vectors_config=VectorParams(
                    size=settings.embedding_dimension,
                    distance=Distance.COSINE
                )
            )
        except:
            pass
    
    async def upsert(self, vectors: List[Tuple[str, List[float], Dict]]):
        """Upsert vectors with metadata"""
        from qdrant_client.models import PointStruct
        
        points = [
            PointStruct(
                id=vector_id,
                vector=embedding,
                payload=metadata
            )
            for vector_id, embedding, metadata in vectors
        ]
        
        self.client.upsert(
            collection_name=self.collection,
            points=points
        )
    
    async def search(
        self,
        query_embedding: List[float],
        environment_id: str,
        top_k: int = 10,
        filters: Optional[Dict] = None
    ) -> List[Tuple[str, float]]:
        from qdrant_client.models import Filter, FieldCondition, MatchValue
        
        must_conditions = [
            FieldCondition(
                key="environment_id",
                match=MatchValue(value=environment_id)
            )
        ]
        
        if filters:
            for key, value in filters.items():
                must_conditions.append(
                    FieldCondition(
                        key=key,
                        match=MatchValue(value=value)
                    )
                )
        
        results = self.client.search(
            collection_name=self.collection,
            query_vector=query_embedding,
            limit=top_k,
            query_filter=Filter(must=must_conditions)
        )
        
        return [(hit.id, hit.score) for hit in results]
    
    async def delete(self, ids: List[str], environment_id: str):
        """Delete vectors by IDs"""
        if ids:
            self.client.delete(
                collection_name=self.collection,
                points_selector=ids
            )


class RetrievalService:
    def __init__(self):
        self.graph_service = GraphService()
        self.embedding_service = EmbeddingService()
        self.concept_extractor = ConceptExtractor()
        self.entity_extractor = EntityExtractor()
        
        if settings.vector_db_backend == "pinecone":
            self.vector_store = PineconeStore()
        else:
            self.vector_store = QdrantStore()
    
    async def retrieve_context(
        self,
        query: str,
        environment: Environment,
        chunks_db: Any  # Database connection for chunks
    ) -> List[Dict[str, Any]]:
        """Main retrieval pipeline"""
        
        # 1. Query understanding
        concepts = self.concept_extractor.extract_concepts(query)
        entities = self.entity_extractor.extract_entities(query)
        query_embedding = (await self.embedding_service.generate_embeddings([query]))[0]
        
        # 2. Graph traversal
        relevant_nodes = await self._graph_search(
            concepts=concepts,
            entities=entities,
            environment=environment,
            max_hops=environment.settings.search_depth
        )
        
        # 3. Vector search
        chunk_results = await self._vector_search(
            query_embedding=query_embedding,
            environment_id=environment.id,
            candidate_nodes=relevant_nodes,
            top_k=environment.settings.chunk_limit
        )
        
        # 4. Fetch chunk details
        chunks = await self._fetch_chunks(chunk_results, chunks_db)
        
        # 5. Rerank results
        reranked_chunks = await self._rerank_results(
            chunks=chunks,
            query=query,
            query_embedding=query_embedding,
            graph_nodes=relevant_nodes,
            adherence_level=environment.settings.adherence_level
        )
        
        return reranked_chunks
    
    async def _graph_search(
        self,
        concepts: List[Dict],
        entities: List[Dict],
        environment: Environment,
        max_hops: int
    ) -> List[GraphNode]:
        """Search graph for relevant nodes"""
        
        all_nodes = []
        
        # Find nodes matching concepts and entities
        for concept in concepts:
            nodes = await self.graph_service.find_nodes_by_label(
                label=concept["text"],
                environment_id=environment.id,
                node_type=NodeType.CONCEPT
            )
            all_nodes.extend(nodes)
        
        for entity in entities:
            nodes = await self.graph_service.find_nodes_by_label(
                label=entity["text"],
                environment_id=environment.id,
                node_type=NodeType.ENTITY
            )
            all_nodes.extend(nodes)
        
        if not all_nodes:
            return []
        
        # Traverse graph from found nodes
        start_node_ids = [node.id for node in all_nodes[:10]]  # Limit starting nodes
        
        graph_query = GraphQuery(
            start_nodes=start_node_ids,
            environment_id=environment.id,
            max_depth=max_hops,
            min_confidence=environment.settings.relevance_threshold
        )
        
        search_result = await self.graph_service.traverse_graph(graph_query)
        
        # Score nodes by relevance
        scored_nodes = []
        for node in search_result.nodes:
            score = self._calculate_node_relevance(
                node=node,
                query_concepts=concepts,
                query_entities=entities,
                graph_distance=self._get_min_distance(node, start_node_ids, search_result)
            )
            scored_nodes.append((node, score))
        
        # Sort by score and return top nodes
        scored_nodes.sort(key=lambda x: x[1], reverse=True)
        return [node for node, score in scored_nodes[:50]]
    
    async def _vector_search(
        self,
        query_embedding: List[float],
        environment_id: str,
        candidate_nodes: List[GraphNode],
        top_k: int
    ) -> List[Tuple[str, float]]:
        """Search vector store for relevant chunks"""
        
        # If we have candidate nodes, boost chunks from their documents
        document_ids = set()
        for node in candidate_nodes:
            document_ids.update(node.source_document_ids)
        
        # Perform vector search
        if document_ids:
            # Search with document filter
            results = await self.vector_store.search(
                query_embedding=query_embedding,
                environment_id=environment_id,
                top_k=top_k * 2,  # Get more results to filter
                filters={"document_id": {"$in": list(document_ids)}}
            )
            
            # Also get some results without filter
            general_results = await self.vector_store.search(
                query_embedding=query_embedding,
                environment_id=environment_id,
                top_k=top_k // 2
            )
            
            # Combine and deduplicate
            seen = set()
            combined_results = []
            for chunk_id, score in results + general_results:
                if chunk_id not in seen:
                    seen.add(chunk_id)
                    combined_results.append((chunk_id, score))
            
            return combined_results[:top_k]
        else:
            # No graph context, pure vector search
            return await self.vector_store.search(
                query_embedding=query_embedding,
                environment_id=environment_id,
                top_k=top_k
            )
    
    async def _fetch_chunks(
        self,
        chunk_results: List[Tuple[str, float]],
        chunks_db: Any
    ) -> List[Dict[str, Any]]:
        """Fetch chunk details from database"""
        
        chunk_ids = [chunk_id for chunk_id, _ in chunk_results]
        chunks = []
        
        # This would be a database query in real implementation
        for chunk_id, score in chunk_results:
            # Fetch chunk from database
            chunk = await chunks_db.get(chunk_id)
            if chunk:
                chunks.append({
                    "chunk": chunk,
                    "vector_score": score,
                    "metadata": {}
                })
        
        return chunks
    
    async def _rerank_results(
        self,
        chunks: List[Dict],
        query: str,
        query_embedding: List[float],
        graph_nodes: List[GraphNode],
        adherence_level: float
    ) -> List[Dict[str, Any]]:
        """Rerank results based on multiple factors"""
        
        reranked = []
        
        for chunk_data in chunks:
            chunk = chunk_data["chunk"]
            
            # Calculate various relevance scores
            vector_score = chunk_data["vector_score"]
            
            # Semantic similarity
            if chunk.embedding:
                semantic_score = cosine_similarity(
                    [query_embedding],
                    [chunk.embedding]
                )[0][0]
            else:
                semantic_score = vector_score
            
            # Keyword overlap
            query_terms = set(query.lower().split())
            chunk_terms = set(chunk.text.lower().split())
            keyword_score = len(query_terms & chunk_terms) / len(query_terms)
            
            # Graph relevance
            graph_score = self._calculate_chunk_graph_relevance(
                chunk=chunk,
                graph_nodes=graph_nodes
            )
            
            # Combine scores with weights based on adherence level
            if adherence_level > 0.8:
                # High adherence: prioritize exact matches and graph connections
                final_score = (
                    0.3 * semantic_score +
                    0.3 * keyword_score +
                    0.4 * graph_score
                )
            elif adherence_level > 0.5:
                # Medium adherence: balanced approach
                final_score = (
                    0.4 * semantic_score +
                    0.2 * keyword_score +
                    0.4 * graph_score
                )
            else:
                # Low adherence: prioritize semantic similarity
                final_score = (
                    0.6 * semantic_score +
                    0.2 * keyword_score +
                    0.2 * graph_score
                )
            
            reranked.append({
                "chunk": chunk,
                "score": final_score,
                "scores": {
                    "semantic": semantic_score,
                    "keyword": keyword_score,
                    "graph": graph_score,
                    "vector": vector_score
                },
                "metadata": chunk_data.get("metadata", {})
            })
        
        # Sort by final score
        reranked.sort(key=lambda x: x["score"], reverse=True)
        
        # Apply adherence-based filtering
        if adherence_level > 0.8:
            # High adherence: only return high-confidence results
            reranked = [r for r in reranked if r["score"] > 0.7]
        
        return reranked
    
    def _calculate_node_relevance(
        self,
        node: GraphNode,
        query_concepts: List[Dict],
        query_entities: List[Dict],
        graph_distance: int
    ) -> float:
        """Calculate relevance score for a graph node"""
        
        score = 0.0
        
        # Direct match with query terms
        node_label_lower = node.label.lower()
        for concept in query_concepts:
            if concept["text"].lower() in node_label_lower:
                score += 2.0
            elif node_label_lower in concept["text"].lower():
                score += 1.5
        
        for entity in query_entities:
            if entity["text"].lower() in node_label_lower:
                score += 2.0
            elif node_label_lower in entity["text"].lower():
                score += 1.5
        
        # Node importance
        score += node.importance_score * 0.1
        
        # Graph distance penalty
        score -= graph_distance * 0.5
        
        return max(score, 0.0)
    
    def _calculate_chunk_graph_relevance(
        self,
        chunk: DocumentChunk,
        graph_nodes: List[GraphNode]
    ) -> float:
        """Calculate how relevant a chunk is based on graph context"""
        
        if not graph_nodes:
            return 0.0
        
        relevance = 0.0
        chunk_text_lower = chunk.text.lower()
        
        for node in graph_nodes:
            # Check if node concepts appear in chunk
            if node.label.lower() in chunk_text_lower:
                relevance += node.importance_score * 0.2
            
            # Check if chunk is from a document referenced by the node
            if chunk.document_id in node.source_document_ids:
                relevance += 0.3
        
        return min(relevance / len(graph_nodes), 1.0)
    
    def _get_min_distance(
        self,
        node: GraphNode,
        start_node_ids: List[str],
        search_result: Any
    ) -> int:
        """Get minimum distance from node to any start node"""
        
        if node.id in start_node_ids:
            return 0
        
        # This would use graph algorithms in real implementation
        # For now, return a default
        return 1
    
    async def index_chunk(
        self,
        chunk: DocumentChunk,
        environment_id: str
    ):
        """Index a chunk in the vector store"""
        
        if not chunk.embedding:
            chunk.embedding = (
                await self.embedding_service.generate_embeddings([chunk.text])
            )[0]
        
        metadata = {
            "environment_id": environment_id,
            "document_id": chunk.document_id,
            "chunk_index": chunk.chunk_index,
            "page_number": chunk.page_number,
            "section_heading": chunk.section_heading
        }
        
        await self.vector_store.upsert([
            (chunk.id, chunk.embedding, metadata)
        ])
    
    async def delete_vectors(self, chunk_ids: List[str], environment_id: str):
        """Delete vectors from the vector store"""
        await self.vector_store.delete(chunk_ids, environment_id)
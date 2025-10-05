import json
import asyncio
from typing import List, Dict, Any, Optional
import logging
from openai import AsyncOpenAI

from ..models import (
    DocumentChunk, GraphNode, GraphEdge, NodeType, EdgeType,
    Document, DocumentProcessingResult
)
from .graph_service import GraphService
from .llm_service import LLMService
from ..config import settings

logger = logging.getLogger(__name__)


class LLMExtractionService:
    def __init__(self, log_callback=None):
        self.graph_service = GraphService()
        self.llm_service = LLMService()
        self.log_callback = log_callback
        
    async def extract_concepts_and_relationships(
        self,
        chunk_text: str,
        existing_concepts: List[Dict[str, Any]],
        environment_id: str
    ) -> Dict[str, Any]:
        """Extract concepts and relationships from a chunk using LLM."""
        
        # Prepare the existing concepts summary
        existing_concepts_summary = ""
        if existing_concepts:
            existing_concepts_summary = "\n".join([
                f"- {c['label']} ({c['type']}): {c.get('description', '')}"
                for c in existing_concepts[:20]  # Limit to avoid token limits
            ])
        
        prompt = f"""Analyze the following text chunk and extract key concepts and their relationships.

EXISTING CONCEPTS IN THE ENVIRONMENT:
{existing_concepts_summary if existing_concepts_summary else "None yet"}

TEXT CHUNK:
{chunk_text}

INSTRUCTIONS:
1. Identify key concepts (entities, topics, technical terms, important ideas)
2. For each concept, determine if it matches an existing concept or is new
3. Identify relationships between concepts within this chunk
4. Return a JSON object with the extracted information

OUTPUT FORMAT:
{{
    "concepts": [
        {{
            "label": "concept name",
            "type": "entity|topic|technical_term|idea",
            "description": "brief description",
            "matches_existing": "exact label of existing concept or null",
            "importance": 1-10
        }}
    ],
    "relationships": [
        {{
            "source": "concept1 label",
            "target": "concept2 label", 
            "type": "relates_to|contains|defines|references|depends_on|implements|uses",
            "description": "brief description of the relationship",
            "evidence": "quote from text supporting this relationship",
            "confidence": 0.0-1.0
        }}
    ]
}}

Be selective and focus on the most important concepts and clear relationships."""

        system_prompt = "You are a knowledge extraction expert. Extract only the most relevant concepts and relationships. Be precise and avoid redundancy."
        
        async def log_message(msg: str, msg_type: str = "info"):
            """Helper to log to all outputs"""
            logger.info(msg)
            print(msg)
            if self.log_callback:
                await self.log_callback(msg, msg_type)
        
        try:
            # Log the full request
            log_header = "=" * 80
            await log_message(log_header)
            await log_message("🤖 LLM EXTRACTION REQUEST")
            await log_message(log_header)
            await log_message(f"System Prompt: {system_prompt}")
            await log_message("-" * 80)
            await log_message(f"User Prompt (first 500 chars):\n{prompt[:500]}")
            if len(prompt) > 500:
                await log_message(f"... (truncated, total length: {len(prompt)} chars)")
            await log_message("-" * 80)
            await log_message(f"Temperature: 0.1 | Response Format: json")
            await log_message(log_header)
            
            response = await self.llm_service.generate(
                prompt=prompt,
                system_prompt=system_prompt,
                temperature=0.1,
                max_tokens=4096,
                response_format="json"
            )
            
            # Log the full response
            await log_message(log_header)
            await log_message("✨ LLM EXTRACTION RESPONSE")
            await log_message(log_header)
            await log_message(f"Raw Response (first 500 chars):\n{response[:500]}")
            if len(response) > 500:
                await log_message(f"... (total length: {len(response)} chars)")
            await log_message(log_header)
            
            # Clean up response - remove markdown code fences if present
            response = response.strip()
            if response.startswith("```json"):
                response = response[7:]  # Remove ```json
            if response.startswith("```"):
                response = response[3:]  # Remove ```
            if response.endswith("```"):
                response = response[:-3]  # Remove trailing ```
            response = response.strip()
            
            # Parse and validate the response
            try:
                extracted_data = json.loads(response)
                success_msg = f"✅ Successfully parsed JSON. Concepts: {len(extracted_data.get('concepts', []))}, Relationships: {len(extracted_data.get('relationships', []))}"
                await log_message(success_msg)
            except json.JSONDecodeError as je:
                error_msg = f"❌ JSON decode error: {je}"
                await log_message(error_msg, "error")
                await log_message(f"Failed response (full): {response}", "error")
                await log_message("⚠️  Returning empty result for this chunk", "warning")
                return {"concepts": [], "relationships": []}
            
            # Validate structure
            if "concepts" not in extracted_data or "relationships" not in extracted_data:
                error_msg = f"❌ Invalid response structure. Keys: {list(extracted_data.keys())}"
                await log_message(error_msg, "error")
                raise ValueError("Invalid response structure")
            
            await log_message(log_header)
            return extracted_data
            
        except Exception as e:
            error_msg = f"❌ LLM extraction failed: {e}"
            await log_message(error_msg, "error")
            await log_message(log_header)
            # Return empty structure on failure
            return {"concepts": [], "relationships": []}
    
    async def process_document_with_llm(
        self,
        document: Document,
        chunks: List[DocumentChunk],
        environment_id: str,
        progress_callback: Optional[callable] = None
    ) -> DocumentProcessingResult:
        """Process document chunks using LLM for extraction."""
        try:
            nodes_created = 0
            edges_created = 0
            
            # Create document node
            doc_node = GraphNode(
                node_type=NodeType.DOCUMENT,
                label=document.filename,
                environment_id=environment_id,
                source_document_ids=[document.id],
                properties={
                    "title": document.metadata.title or document.filename,
                    "author": document.metadata.author,
                    "page_count": document.metadata.page_count,
                    "word_count": document.metadata.word_count
                },
                importance_score=5.0
            )
            await self.graph_service.create_node(doc_node)
            nodes_created += 1
            
            # Track all concepts across chunks
            all_concepts = {}  # label -> node
            concept_occurrences = {}  # label -> count
            
            # Process chunks
            for chunk_idx, chunk in enumerate(chunks):
                # Get existing concepts for this environment
                existing_concepts = await self.graph_service.get_concepts_for_environment(
                    environment_id
                )
                
                # Extract concepts and relationships using LLM
                extracted = await self.extract_concepts_and_relationships(
                    chunk.text,
                    existing_concepts,
                    environment_id
                )
                
                # Create chunk node
                chunk_node = GraphNode(
                    node_type=NodeType.CHUNK,
                    label=f"Chunk {chunk.chunk_index}",
                    environment_id=environment_id,
                    source_document_ids=[document.id],
                    properties={
                        "chunk_index": chunk.chunk_index,
                        "text_preview": chunk.text[:200] + "...",
                        "start_char": chunk.start_char,
                        "end_char": chunk.end_char,
                        "concepts_extracted": len(extracted["concepts"]),
                        "relationships_extracted": len(extracted["relationships"])
                    }
                )
                await self.graph_service.create_node(chunk_node)
                nodes_created += 1
                
                # Link chunk to document
                doc_chunk_edge = GraphEdge(
                    edge_type=EdgeType.CONTAINS,
                    source_node_id=doc_node.id,
                    target_node_id=chunk_node.id,
                    environment_id=environment_id,
                    source_document_ids=[document.id],
                    created_by="system",
                    confidence_score=1.0
                )
                await self.graph_service.create_edge(doc_chunk_edge)
                edges_created += 1
                
                # Process extracted concepts
                chunk_concepts = {}
                for concept in extracted["concepts"]:
                    label = concept["label"]
                    
                    # Check if concept already exists
                    if concept["matches_existing"]:
                        # Use existing concept
                        existing_node = await self.graph_service.get_node_by_label(
                            concept["matches_existing"], 
                            environment_id
                        )
                        if existing_node:
                            all_concepts[label] = existing_node
                            chunk_concepts[label] = existing_node
                            concept_occurrences[label] = concept_occurrences.get(label, 0) + 1
                            continue
                    
                    # Create new concept node if not already created
                    if label not in all_concepts:
                        node_type = NodeType.ENTITY if concept["type"] == "entity" else NodeType.CONCEPT
                        
                        node = GraphNode(
                            node_type=node_type,
                            label=label,
                            environment_id=environment_id,
                            source_document_ids=[document.id],
                            properties={
                                "concept_type": concept["type"],
                                "description": concept["description"],
                                "first_occurrence_chunk": chunk.chunk_index
                            },
                            importance_score=float(concept.get("importance", 5))
                        )
                        await self.graph_service.create_node(node)
                        all_concepts[label] = node
                        chunk_concepts[label] = node
                        nodes_created += 1
                        concept_occurrences[label] = 1
                    else:
                        chunk_concepts[label] = all_concepts[label]
                        concept_occurrences[label] += 1
                
                # Link concepts to chunk
                for concept_node in chunk_concepts.values():
                    chunk_concept_edge = GraphEdge(
                        edge_type=EdgeType.CONTAINS,
                        source_node_id=chunk_node.id,
                        target_node_id=concept_node.id,
                        environment_id=environment_id,
                        source_document_ids=[document.id],
                        created_by="system",
                        confidence_score=1.0
                    )
                    await self.graph_service.create_edge(chunk_concept_edge)
                    edges_created += 1
                
                # Process extracted relationships
                for rel in extracted["relationships"]:
                    source_label = rel["source"]
                    target_label = rel["target"]
                    
                    # Find nodes
                    source_node = all_concepts.get(source_label) or chunk_concepts.get(source_label)
                    target_node = all_concepts.get(target_label) or chunk_concepts.get(target_label)
                    
                    if source_node and target_node:
                        # Map relationship type
                        edge_type_map = {
                            "relates_to": EdgeType.RELATES_TO,
                            "contains": EdgeType.CONTAINS,
                            "defines": EdgeType.DEFINES,
                            "references": EdgeType.REFERENCES,
                            "depends_on": EdgeType.RELATES_TO,
                            "implements": EdgeType.RELATES_TO,
                            "uses": EdgeType.RELATES_TO
                        }
                        edge_type = edge_type_map.get(rel["type"], EdgeType.RELATES_TO)
                        
                        edge = GraphEdge(
                            edge_type=edge_type,
                            source_node_id=source_node.id,
                            target_node_id=target_node.id,
                            environment_id=environment_id,
                            source_document_ids=[document.id],
                            created_by="llm",
                            confidence_score=float(rel.get("confidence", 0.8)),
                            properties={
                                "description": rel.get("description", ""),
                                "evidence": rel.get("evidence", ""),
                                "extraction_type": rel["type"]
                            }
                        )
                        await self.graph_service.create_edge(edge)
                        edges_created += 1
                
                # Report progress
                if progress_callback:
                    await progress_callback(chunk_idx + 1, len(chunks))
            
            # Update concept importance based on occurrences
            for label, node in all_concepts.items():
                if label in concept_occurrences:
                    # Update importance score based on occurrences
                    new_importance = min(
                        node.importance_score + (concept_occurrences[label] - 1) * 0.5,
                        10.0
                    )
                    await self.graph_service.update_node_property(
                        node.id, 
                        "importance_score", 
                        new_importance,
                        environment_id
                    )
                    await self.graph_service.update_node_property(
                        node.id,
                        "occurrences",
                        concept_occurrences[label],
                        environment_id
                    )
            
            return DocumentProcessingResult(
                document_id=document.id,
                status=document.status,
                chunks_created=len(chunks),
                nodes_created=nodes_created,
                edges_created=edges_created,
                processing_time=0.0,  # Would be calculated in real implementation
                errors=[]
            )
            
        except Exception as e:
            logger.error(f"Document processing failed: {e}")
            return DocumentProcessingResult(
                document_id=document.id,
                status=document.status,
                chunks_created=0,
                nodes_created=nodes_created,
                edges_created=edges_created,
                processing_time=0.0,
                errors=[str(e)]
            )
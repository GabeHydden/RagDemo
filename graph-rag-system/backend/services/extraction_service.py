import re
from typing import List, Dict, Tuple, Optional, Any
import asyncio
import logging

# Handle spacy import issues with Python 3.13
try:
    import spacy
    from spacy.language import Language
    SPACY_AVAILABLE = True
except (ImportError, TypeError) as e:
    logging.warning(f"SpaCy not available: {e}")
    SPACY_AVAILABLE = False
    spacy = None
    Language = None

# Handle ML libraries import
try:
    from transformers import pipeline, AutoTokenizer, AutoModel
    import torch
    from sentence_transformers import SentenceTransformer
    from sklearn.metrics.pairwise import cosine_similarity
    import numpy as np
    ML_AVAILABLE = True
except ImportError as e:
    logging.warning(f"ML libraries not available: {e}")
    ML_AVAILABLE = False
    pipeline = None
    AutoTokenizer = None
    AutoModel = None
    torch = None
    SentenceTransformer = None
    cosine_similarity = None
    np = None

from ..models import (
    DocumentChunk, GraphNode, GraphEdge, NodeType, EdgeType,
    Document, DocumentProcessingResult
)
from .graph_service import GraphService
from ..config import settings


class EntityExtractor:
    def __init__(self):
        self.nlp = None
        if SPACY_AVAILABLE:
            try:
                self.nlp = spacy.load("en_core_web_sm")
                self.nlp.add_pipe("merge_entities")
                self.nlp.add_pipe("merge_noun_chunks")
            except Exception as e:
                logging.warning(f"Failed to load spacy model: {e}")
                self.nlp = None
        
        self.ner_pipeline = None
        if ML_AVAILABLE and pipeline is not None:
            try:
                self.ner_pipeline = pipeline(
                    "ner",
                    model="dslim/bert-base-NER",
                    aggregation_strategy="simple"
                )
            except Exception as e:
                logging.warning(f"Failed to load NER pipeline: {e}")
    
    def extract_entities(self, text: str) -> List[Dict[str, Any]]:
        entities = []
        
        # SpaCy entities
        if self.nlp is not None:
            try:
                doc = self.nlp(text)
                for ent in doc.ents:
                    entities.append({
                        "text": ent.text,
                        "label": ent.label_,
                        "start": ent.start_char,
                        "end": ent.end_char,
                        "source": "spacy"
                    })
            except Exception as e:
                logging.warning(f"SpaCy entity extraction failed: {e}")
        
        # Transformer entities
        if self.ner_pipeline is not None:
            try:
                transformer_ents = self.ner_pipeline(text)
                for ent in transformer_ents:
                    entities.append({
                        "text": ent["word"],
                        "label": ent["entity_group"],
                        "start": ent["start"],
                        "end": ent["end"],
                        "score": ent["score"],
                        "source": "transformer"
                    })
            except Exception as e:
                logging.warning(f"Transformer entity extraction failed: {e}")
        
        # Deduplicate
        seen = set()
        unique_entities = []
        for ent in entities:
            key = (ent["text"].lower(), ent["label"])
            if key not in seen:
                seen.add(key)
                unique_entities.append(ent)
        
        return unique_entities


class ConceptExtractor:
    def __init__(self):
        self.nlp = None
        if SPACY_AVAILABLE:
            try:
                self.nlp = spacy.load("en_core_web_sm")
            except Exception as e:
                logging.warning(f"Failed to load spacy model: {e}")
                self.nlp = None
        
        self.technical_terms_pattern = re.compile(
            r'\b(?:[A-Z][a-z]+(?:[A-Z][a-z]+)+|'  # CamelCase
            r'[A-Z]{2,}|'  # ACRONYMS
            r'[a-z]+(?:_[a-z]+)+|'  # snake_case
            r'[a-z]+-[a-z]+(?:-[a-z]+)*)\b'  # kebab-case
        )
    
    def extract_concepts(self, text: str) -> List[Dict[str, Any]]:
        concepts = []
        
        # Extract noun phrases using SpaCy if available
        if self.nlp is not None:
            try:
                doc = self.nlp(text)
                for chunk in doc.noun_chunks:
                    if len(chunk.text.split()) <= 3:  # Limit to 3-word phrases
                        concepts.append({
                            "text": chunk.text,
                            "type": "noun_phrase",
                            "root": chunk.root.text,
                            "pos": chunk.root.pos_
                        })
            except Exception as e:
                logging.warning(f"SpaCy concept extraction failed: {e}")
        
        # Extract technical terms
        for match in self.technical_terms_pattern.finditer(text):
            concepts.append({
                "text": match.group(),
                "type": "technical_term",
                "start": match.start(),
                "end": match.end()
            })
        
        # Extract defined terms (e.g., "X is defined as...")
        definition_patterns = [
            r'(\w+(?:\s+\w+)*)\s+is\s+(?:defined as|called|known as|referred to as)',
            r'(?:define|call|refer to)\s+(\w+(?:\s+\w+)*)\s+as',
            r'(\w+(?:\s+\w+)*)\s*:\s*[A-Z]'  # Term: Definition
        ]
        
        for pattern in definition_patterns:
            for match in re.finditer(pattern, text, re.IGNORECASE):
                term = match.group(1).strip()
                if term:
                    concepts.append({
                        "text": term,
                        "type": "defined_term",
                        "context": match.group()
                    })
        
        # Deduplicate
        seen = set()
        unique_concepts = []
        for concept in concepts:
            if concept["text"].lower() not in seen:
                seen.add(concept["text"].lower())
                unique_concepts.append(concept)
        
        return unique_concepts


class RelationshipExtractor:
    def __init__(self):
        self.nlp = None
        if SPACY_AVAILABLE:
            try:
                self.nlp = spacy.load("en_core_web_sm")
            except Exception as e:
                logging.warning(f"Failed to load spacy model: {e}")
                self.nlp = None
        
        # Relationship patterns
        self.patterns = {
            EdgeType.RELATES_TO: [
                r'{0}\s+(?:relates?|related|relating)\s+to\s+{1}',
                r'{0}\s+(?:associated?|correlates?)\s+with\s+{1}',
                r'{0}\s+and\s+{1}\s+(?:are|were)\s+(?:related|connected|linked)',
            ],
            EdgeType.CONTAINS: [
                r'{0}\s+(?:contains?|includes?|comprises?|consists?\s+of)\s+{1}',
                r'{1}\s+(?:is|are|was|were)\s+(?:in|within|inside|part\s+of)\s+{0}',
            ],
            EdgeType.DEFINES: [
                r'{0}\s+(?:is|are|was|were)\s+defined\s+as\s+{1}',
                r'{0}\s+(?:means?|refers?\s+to|denotes?)\s+{1}',
                r'{1}\s+(?:is|are)\s+(?:a|an|the)\s+{0}',
            ],
            EdgeType.REFERENCES: [
                r'{0}\s+(?:references?|cites?|mentions?|refers?\s+to)\s+{1}',
                r'(?:see|refer\s+to|as\s+per|according\s+to)\s+{0}.*{1}',
            ],
        }
    
    def extract_relationships(
        self,
        text: str,
        entities: List[Dict[str, Any]],
        concepts: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        relationships = []
        terms = entities + concepts
        
        # Sort by position in text for efficiency
        terms = sorted(terms, key=lambda x: x.get("start", 0))
        
        for i, term1 in enumerate(terms):
            for term2 in terms[i+1:]:
                # Check for relationships between terms
                for edge_type, patterns in self.patterns.items():
                    for pattern in patterns:
                        # Try both directions
                        pattern1 = pattern.format(
                            re.escape(term1["text"]),
                            re.escape(term2["text"])
                        )
                        pattern2 = pattern.format(
                            re.escape(term2["text"]),
                            re.escape(term1["text"])
                        )
                        
                        match1 = re.search(pattern1, text, re.IGNORECASE)
                        match2 = re.search(pattern2, text, re.IGNORECASE)
                        
                        if match1:
                            relationships.append({
                                "source": term1["text"],
                                "target": term2["text"],
                                "type": edge_type,
                                "evidence": match1.group(),
                                "confidence": 0.8
                            })
                        elif match2:
                            relationships.append({
                                "source": term2["text"],
                                "target": term1["text"],
                                "type": edge_type,
                                "evidence": match2.group(),
                                "confidence": 0.8
                            })
        
        # Extract dependency-based relationships
        if self.nlp is not None:
            try:
                doc = self.nlp(text)
                for token in doc:
                    if token.dep_ in ["nsubj", "dobj", "pobj"]:
                        if token.head.pos_ == "VERB":
                            # Subject-Verb-Object relationships
                            subjects = [t for t in token.head.children if t.dep_ == "nsubj"]
                            objects = [t for t in token.head.children if t.dep_ in ["dobj", "pobj"]]
                            
                            for subj in subjects:
                                for obj in objects:
                                    relationships.append({
                                        "source": subj.text,
                                        "target": obj.text,
                                        "type": EdgeType.RELATES_TO,
                                        "evidence": f"{subj.text} {token.head.text} {obj.text}",
                                        "confidence": 0.6,
                                        "verb": token.head.text
                                    })
            except Exception as e:
                logging.warning(f"SpaCy relationship extraction failed: {e}")
        
        return relationships


class EmbeddingService:
    def __init__(self):
        self.model = None
        if ML_AVAILABLE and SentenceTransformer is not None:
            try:
                self.model = SentenceTransformer(settings.embedding_model)
            except Exception as e:
                logging.warning(f"Failed to load SentenceTransformer: {e}")
                self.model = None
    
    async def generate_embeddings(self, texts: List[str]) -> List[List[float]]:
        if self.model is None:
            # Return empty embeddings if model not available
            return [[0.0] * 768 for _ in texts]  # Default embedding size
        
        try:
            # Run in thread pool to avoid blocking
            loop = asyncio.get_event_loop()
            embeddings = await loop.run_in_executor(
                None,
                lambda: self.model.encode(texts).tolist()
            )
            return embeddings
        except Exception as e:
            logging.warning(f"Embedding generation failed: {e}")
            return [[0.0] * 768 for _ in texts]
    
    def calculate_similarity(self, embedding1: List[float], embedding2: List[float]) -> float:
        if cosine_similarity is None or np is None:
            # Fallback to manual cosine similarity calculation
            import math
            dot_product = sum(a * b for a, b in zip(embedding1, embedding2))
            magnitude1 = math.sqrt(sum(a * a for a in embedding1))
            magnitude2 = math.sqrt(sum(b * b for b in embedding2))
            if magnitude1 == 0 or magnitude2 == 0:
                return 0.0
            return dot_product / (magnitude1 * magnitude2)
        
        try:
            return cosine_similarity([embedding1], [embedding2])[0][0]
        except Exception as e:
            logging.warning(f"Similarity calculation failed: {e}")
            return 0.0


class ExtractionService:
    def __init__(self):
        try:
            self.entity_extractor = EntityExtractor()
        except Exception as e:
            logging.error(f"Failed to initialize EntityExtractor: {e}")
            self.entity_extractor = None
            
        try:
            self.concept_extractor = ConceptExtractor()
        except Exception as e:
            logging.error(f"Failed to initialize ConceptExtractor: {e}")
            self.concept_extractor = None
            
        try:
            self.relationship_extractor = RelationshipExtractor()
        except Exception as e:
            logging.error(f"Failed to initialize RelationshipExtractor: {e}")
            self.relationship_extractor = None
            
        try:
            self.embedding_service = EmbeddingService()
        except Exception as e:
            logging.error(f"Failed to initialize EmbeddingService: {e}")
            self.embedding_service = None
            
        self.graph_service = GraphService()
    
    async def process_document(
        self,
        document: Document,
        chunks: List[DocumentChunk],
        environment_id: str,
        progress_callback: Optional[callable] = None
    ) -> DocumentProcessingResult:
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
            
            # Process chunks
            all_entities = []
            all_concepts = []
            chunk_nodes = []
            
            for chunk_idx, chunk in enumerate(chunks):
                # Extract entities and concepts
                entities = []
                concepts = []
                
                if self.entity_extractor is not None:
                    entities = self.entity_extractor.extract_entities(chunk.text)
                
                if self.concept_extractor is not None:
                    concepts = self.concept_extractor.extract_concepts(chunk.text)
                
                all_entities.extend(entities)
                all_concepts.extend(concepts)
                
                # Create chunk node
                chunk_node = GraphNode(
                    node_type=NodeType.CHUNK,
                    label=f"Chunk {chunk.chunk_index}",
                    environment_id=environment_id,
                    source_document_ids=[document.id],
                    properties={
                        "chunk_index": chunk.chunk_index,
                        "text_preview": chunk.text[:100] + "...",
                        "start_char": chunk.start_char,
                        "end_char": chunk.end_char
                    }
                )
                await self.graph_service.create_node(chunk_node)
                chunk_nodes.append(chunk_node)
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
                
                # Report progress
                if progress_callback:
                    await progress_callback(chunk_idx + 1, len(chunks))
            
            # Create entity nodes
            entity_nodes = {}
            for entity in self._deduplicate_entities(all_entities):
                node = GraphNode(
                    node_type=NodeType.ENTITY,
                    label=entity["text"],
                    environment_id=environment_id,
                    source_document_ids=[document.id],
                    properties={
                        "entity_type": entity["label"],
                        "occurrences": entity["count"]
                    },
                    importance_score=min(entity["count"] * 0.5, 10.0)
                )
                await self.graph_service.create_node(node)
                entity_nodes[entity["text"].lower()] = node
                nodes_created += 1
            
            # Create concept nodes
            concept_nodes = {}
            for concept in self._deduplicate_concepts(all_concepts):
                node = GraphNode(
                    node_type=NodeType.CONCEPT,
                    label=concept["text"],
                    environment_id=environment_id,
                    source_document_ids=[document.id],
                    properties={
                        "concept_type": concept["type"],
                        "occurrences": concept["count"]
                    },
                    importance_score=min(concept["count"] * 0.3, 8.0)
                )
                await self.graph_service.create_node(node)
                concept_nodes[concept["text"].lower()] = node
                nodes_created += 1
            
            # Generate embeddings
            all_node_texts = (
                [node.label for node in entity_nodes.values()] +
                [node.label for node in concept_nodes.values()] +
                [chunk.text for chunk in chunks]
            )
            
            if all_node_texts and self.embedding_service is not None:
                embeddings = await self.embedding_service.generate_embeddings(all_node_texts)
                
                # Update node embeddings
                idx = 0
                for node in entity_nodes.values():
                    await self.graph_service.update_node_embedding(
                        node.id, embeddings[idx], environment_id
                    )
                    idx += 1
                
                for node in concept_nodes.values():
                    await self.graph_service.update_node_embedding(
                        node.id, embeddings[idx], environment_id
                    )
                    idx += 1
                
                for i, chunk in enumerate(chunks):
                    chunk.embedding = embeddings[idx + i]
            
            # Extract and create relationships
            for chunk in chunks:
                entities = []
                concepts = []
                relationships = []
                
                if self.entity_extractor is not None:
                    entities = self.entity_extractor.extract_entities(chunk.text)
                
                if self.concept_extractor is not None:
                    concepts = self.concept_extractor.extract_concepts(chunk.text)
                
                if self.relationship_extractor is not None:
                    relationships = self.relationship_extractor.extract_relationships(
                        chunk.text, entities, concepts
                    )
                
                for rel in relationships:
                    source_key = rel["source"].lower()
                    target_key = rel["target"].lower()
                    
                    source_node = (
                        entity_nodes.get(source_key) or
                        concept_nodes.get(source_key)
                    )
                    target_node = (
                        entity_nodes.get(target_key) or
                        concept_nodes.get(target_key)
                    )
                    
                    if source_node and target_node:
                        edge = GraphEdge(
                            edge_type=rel["type"],
                            source_node_id=source_node.id,
                            target_node_id=target_node.id,
                            environment_id=environment_id,
                            source_document_ids=[document.id],
                            created_by="system",
                            confidence_score=rel["confidence"],
                            properties={
                                "evidence": rel["evidence"],
                                "verb": rel.get("verb")
                            }
                        )
                        await self.graph_service.create_edge(edge)
                        edges_created += 1
            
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
            return DocumentProcessingResult(
                document_id=document.id,
                status=document.status,
                chunks_created=0,
                nodes_created=nodes_created,
                edges_created=edges_created,
                processing_time=0.0,
                errors=[str(e)]
            )
    
    def _deduplicate_entities(self, entities: List[Dict]) -> List[Dict]:
        entity_map = {}
        for entity in entities:
            key = (entity["text"].lower(), entity["label"])
            if key not in entity_map:
                entity_map[key] = {
                    "text": entity["text"],
                    "label": entity["label"],
                    "count": 1
                }
            else:
                entity_map[key]["count"] += 1
        
        return list(entity_map.values())
    
    def _deduplicate_concepts(self, concepts: List[Dict]) -> List[Dict]:
        concept_map = {}
        for concept in concepts:
            key = concept["text"].lower()
            if key not in concept_map:
                concept_map[key] = {
                    "text": concept["text"],
                    "type": concept["type"],
                    "count": 1
                }
            else:
                concept_map[key]["count"] += 1
        
        return list(concept_map.values())
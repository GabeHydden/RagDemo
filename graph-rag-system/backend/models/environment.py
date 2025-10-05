from typing import Dict, List, Optional, Any
from pydantic import BaseModel, Field
from enum import Enum

from .base import BaseModelWithId


class Tone(str, Enum):
    PROFESSIONAL = "professional"
    CONVERSATIONAL = "conversational"
    ACADEMIC = "academic"
    CREATIVE = "creative"


class PersonalitySettings(BaseModel):
    tone: Tone = Tone.PROFESSIONAL
    formality: float = Field(default=0.7, ge=0.0, le=1.0)
    verbosity: float = Field(default=0.5, ge=0.0, le=1.0)
    use_examples: bool = Field(default=True)
    use_analogies: bool = Field(default=False)
    
    class Config:
        json_schema_extra = {
            "example": {
                "tone": "professional",
                "formality": 0.8,
                "verbosity": 0.6,
                "use_examples": True,
                "use_analogies": False
            }
        }


class ResponseConstraints(BaseModel):
    max_length: Optional[int] = Field(default=None, ge=50, le=10000)
    citation_required: bool = Field(default=True)
    confidence_threshold: float = Field(default=0.7, ge=0.0, le=1.0)
    max_inference_steps: int = Field(default=2, ge=0, le=5)
    require_direct_evidence: bool = Field(default=False)
    
    class Config:
        json_schema_extra = {
            "example": {
                "max_length": 500,
                "citation_required": True,
                "confidence_threshold": 0.8,
                "max_inference_steps": 1,
                "require_direct_evidence": True
            }
        }


class EnvironmentSettings(BaseModel):
    ai_name: Optional[str] = Field(default=None, description="Name of the AI assistant (e.g., 'Dungeon Master', 'Research Assistant')")
    system_prompt: Optional[str] = Field(default=None, description="Custom system prompt for the environment")
    temperature: float = Field(default=0.7, ge=0.0, le=2.0)
    custom_instructions: Optional[str] = Field(default=None, description="Additional custom instructions")
    adherence_level: float = Field(default=0.7, ge=0.0, le=1.0)
    inference_allowed: bool = Field(default=True)
    personality: PersonalitySettings = Field(default_factory=PersonalitySettings)
    response_constraints: ResponseConstraints = Field(default_factory=ResponseConstraints)
    search_depth: int = Field(default=2, ge=1, le=5)
    chunk_limit: int = Field(default=10, ge=1, le=50)
    relevance_threshold: float = Field(default=0.7, ge=0.0, le=1.0)
    learn_from_conversations: bool = Field(default=True, description="Extract concepts from conversations and add to knowledge graph")
    
    class Config:
        json_schema_extra = {
            "example": {
                "adherence_level": 0.9,
                "inference_allowed": False,
                "personality": {
                    "tone": "professional",
                    "formality": 0.9
                },
                "response_constraints": {
                    "citation_required": True,
                    "confidence_threshold": 0.8
                }
            }
        }


class Environment(BaseModelWithId):
    name: str
    description: Optional[str] = None
    owner_id: str
    settings: EnvironmentSettings = Field(default_factory=EnvironmentSettings)
    document_collection_ids: List[str] = Field(default_factory=list)
    allowed_concept_ids: List[str] = Field(default_factory=list)
    access_user_ids: List[str] = Field(default_factory=list)
    is_active: bool = Field(default=True)
    metadata: Dict[str, Any] = Field(default_factory=dict)
    
    class Config:
        json_schema_extra = {
            "example": {
                "name": "Medical Research",
                "description": "High-accuracy medical research environment",
                "owner_id": "user-123",
                "settings": {
                    "adherence_level": 0.95,
                    "inference_allowed": False
                },
                "document_collection_ids": ["coll-456"],
                "is_active": True
            }
        }


class EnvironmentCreateRequest(BaseModel):
    name: str = Field(..., min_length=3, max_length=100)
    description: Optional[str] = Field(None, max_length=500)
    settings: Optional[EnvironmentSettings] = None
    
    
class EnvironmentUpdateRequest(BaseModel):
    name: Optional[str] = Field(None, min_length=3, max_length=100)
    description: Optional[str] = Field(None, max_length=500)
    settings: Optional[EnvironmentSettings] = None
    is_active: Optional[bool] = None
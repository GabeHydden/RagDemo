from fastapi import APIRouter, HTTPException, Depends, status
from typing import List, Optional, Dict, Any
from neo4j import AsyncSession
from datetime import datetime
from uuid import uuid4
from pydantic import BaseModel, Field

from ..models import (
    Environment, EnvironmentCreateRequest, EnvironmentUpdateRequest,
    EnvironmentSettings, User
)
from ..core.database import get_db
from ..core.auth import get_current_user
from ..utils import convert_neo4j_record, prepare_neo4j_properties
from ..services import LLMService
import json


router = APIRouter()


class EnvironmentWizardRequest(BaseModel):
    """Request for environment wizard"""
    purpose: str = Field(..., description="What will this environment be used for?")
    name: Optional[str] = Field(None, description="Custom name for the environment")
    personality: str = Field(default="professional", description="Personality type: professional, friendly, academic, creative, technical")
    adherence_level: float = Field(default=0.8, ge=0.0, le=1.0, description="How closely to stick to corpus (0=loose, 1=strict)")
    temperature: float = Field(default=0.7, ge=0.0, le=2.0, description="Response creativity (0=factual, 1=balanced, 2=creative)")
    custom_instructions: Optional[str] = Field(None, description="Any additional instructions or requirements")


class EnvironmentWizardResponse(BaseModel):
    """Response from environment wizard"""
    name: str
    description: str
    system_prompt: str
    settings: Dict[str, Any]
    explanation: str


@router.post("/wizard", response_model=EnvironmentWizardResponse)
async def generate_environment_settings(
    wizard_request: EnvironmentWizardRequest,
    current_user: User = Depends(get_current_user)
):
    """Generate environment settings using LLM based on wizard inputs"""
    
    llm_service = LLMService()
    
    # Create a prompt for the LLM to generate environment settings
    prompt = f"""You are helping create a custom environment for a knowledge graph RAG system. Based on the user's requirements, generate appropriate settings.

User Requirements:
- Purpose: {wizard_request.purpose}
- Desired Name: {wizard_request.name if wizard_request.name else "Generate an appropriate name"}
- Personality Style: {wizard_request.personality}
- Adherence to Corpus: {wizard_request.adherence_level} (0=very loose/creative, 1=strictly factual)
- Temperature/Creativity: {wizard_request.temperature}
- Additional Instructions: {wizard_request.custom_instructions if wizard_request.custom_instructions else "None"}

Generate a response in EXACTLY this JSON format:
{{
    "name": "Environment name (short, descriptive)",
    "description": "A clear description of what this environment is for",
    "system_prompt": "A detailed system prompt that will guide the AI assistant. Include personality, tone, restrictions, and how to handle the corpus data",
    "settings": {{
        "temperature": {wizard_request.temperature},
        "adherence_level": {wizard_request.adherence_level},
        "personality": "{wizard_request.personality}",
        "search_depth": 2,
        "chunk_limit": 10,
        "relevance_threshold": 0.7,
        "custom_instructions": "{wizard_request.custom_instructions or ''}"
    }},
    "explanation": "A brief explanation of the choices made"
}}

Important guidelines for the system prompt:
1. If adherence_level is high (>0.8), emphasize sticking to the provided context
2. If adherence_level is low (<0.5), allow more inference and creativity
3. Match the personality style requested
4. Include clear instructions about how to handle queries
5. Be specific about tone and communication style
"""

    try:
        response = await llm_service.generate(
            prompt,  # First parameter is the prompt
            temperature=0.3,  # Use low temperature for consistent JSON
            max_tokens=1500
        )
        
        # Parse the JSON response
        import re
        json_match = re.search(r'\{[\s\S]*\}', response)
        if json_match:
            settings_data = json.loads(json_match.group())
            
            # Ensure all required fields are present
            return EnvironmentWizardResponse(
                name=settings_data.get("name", f"{wizard_request.personality.title()} Assistant"),
                description=settings_data.get("description", wizard_request.purpose),
                system_prompt=settings_data.get("system_prompt", "You are a helpful assistant."),
                settings=settings_data.get("settings", {
                    "temperature": wizard_request.temperature,
                    "adherence_level": wizard_request.adherence_level,
                    "personality": wizard_request.personality
                }),
                explanation=settings_data.get("explanation", "Environment created based on your specifications.")
            )
        else:
            raise ValueError("Failed to parse LLM response as JSON")
            
    except Exception as e:
        # Fallback response if LLM fails
        system_prompt = generate_fallback_prompt(wizard_request)
        
        return EnvironmentWizardResponse(
            name=wizard_request.name or f"{wizard_request.personality.title()} {wizard_request.purpose[:20]}",
            description=f"Environment for {wizard_request.purpose}",
            system_prompt=system_prompt,
            settings={
                "temperature": wizard_request.temperature,
                "adherence_level": wizard_request.adherence_level,
                "personality": wizard_request.personality,
                "search_depth": 2,
                "chunk_limit": 10,
                "relevance_threshold": 0.7,
                "custom_instructions": wizard_request.custom_instructions or ""
            },
            explanation=f"Environment configured with {wizard_request.personality} personality and {wizard_request.adherence_level:.0%} corpus adherence."
        )


def generate_fallback_prompt(wizard_request: EnvironmentWizardRequest) -> str:
    """Generate a fallback system prompt if LLM fails"""
    
    personality_prompts = {
        "professional": "You are a professional assistant that provides clear, concise, and accurate information.",
        "friendly": "You are a friendly and approachable assistant that helps users in a warm and conversational manner.",
        "academic": "You are an academic assistant that provides thorough, well-researched responses with attention to detail.",
        "creative": "You are a creative assistant that thinks outside the box and provides innovative perspectives.",
        "technical": "You are a technical assistant that provides precise, detailed technical information and solutions."
    }
    
    adherence_instructions = ""
    if wizard_request.adherence_level >= 0.8:
        adherence_instructions = "Always base your responses strictly on the provided context. Do not make inferences beyond what is explicitly stated."
    elif wizard_request.adherence_level >= 0.5:
        adherence_instructions = "Primarily base your responses on the provided context, but you may make reasonable inferences when needed."
    else:
        adherence_instructions = "Use the provided context as a foundation, but feel free to expand with relevant knowledge and creative insights."
    
    base_prompt = personality_prompts.get(wizard_request.personality, personality_prompts["professional"])
    
    full_prompt = f"""{base_prompt}

Purpose: {wizard_request.purpose}

{adherence_instructions}

When answering questions:
1. Consider the provided knowledge graph and document context
2. Maintain a {wizard_request.personality} tone throughout
3. {"Stick closely to the provided information" if wizard_request.adherence_level > 0.7 else "Balance accuracy with helpful elaboration"}
4. Cite sources when available
5. Be clear when information is not available in the context

{wizard_request.custom_instructions if wizard_request.custom_instructions else ""}"""
    
    return full_prompt.strip()


@router.post("/", response_model=Environment)
async def create_environment(
    environment: EnvironmentCreateRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db)
):
    """Create a new environment"""
    
    # Generate ID
    env_id = str(uuid4())
    
    # Prepare settings as JSON string for Neo4j
    settings = environment.settings.dict() if environment.settings else {}
    settings_json = json.dumps(settings)
    
    query = """
    CREATE (e:Environment {
        id: $id,
        name: $name,
        description: $description,
        owner_id: $owner_id,
        settings: $settings,
        is_active: true,
        created_at: datetime(),
        updated_at: datetime()
    })
    RETURN e
    """
    
    result = await session.run(
        query,
        id=env_id,
        name=environment.name,
        description=environment.description or '',
        owner_id=current_user.id,
        settings=settings_json
    )
    
    record = await result.single()
    env_data = convert_neo4j_record(record["e"])
    
    # Parse settings back from JSON
    if isinstance(env_data.get("settings"), str):
        env_data["settings"] = json.loads(env_data["settings"]) if env_data["settings"] else {}
    
    return Environment(**env_data)


@router.get("/", response_model=List[Environment])
async def list_environments(
    skip: int = 0,
    limit: int = 100,
    include_inactive: bool = False,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db)
):
    """List accessible environments"""
    
    # For now, return all environments owned by the user
    # In future, can add shared environments logic
    
    query = """
    MATCH (e:Environment {owner_id: $user_id})
    WHERE $include_inactive OR e.is_active = true
    RETURN e
    ORDER BY e.created_at DESC
    SKIP $skip
    LIMIT $limit
    """
    
    result = await session.run(
        query,
        user_id=current_user.id,
        include_inactive=include_inactive,
        skip=skip,
        limit=limit
    )
    
    environments = []
    async for record in result:
        env_data = convert_neo4j_record(record["e"])
        
        # Parse settings from JSON
        if isinstance(env_data.get("settings"), str):
            env_data["settings"] = json.loads(env_data["settings"]) if env_data["settings"] else {}
        
        environments.append(Environment(**env_data))
    
    return environments


@router.get("/{environment_id}", response_model=Environment)
async def get_environment(
    environment_id: str,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db)
):
    """Get a specific environment"""
    
    query = """
    MATCH (e:Environment {id: $env_id})
    WHERE e.owner_id = $user_id
    RETURN e
    """
    
    result = await session.run(
        query,
        env_id=environment_id,
        user_id=current_user.id
    )
    
    record = await result.single()
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Environment not found"
        )
    
    env_data = convert_neo4j_record(record["e"])
    
    # Parse settings from JSON
    if isinstance(env_data.get("settings"), str):
        env_data["settings"] = json.loads(env_data["settings"]) if env_data["settings"] else {}
    
    return Environment(**env_data)


@router.put("/{environment_id}", response_model=Environment)
async def update_environment(
    environment_id: str,
    environment_update: EnvironmentUpdateRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db)
):
    """Update an environment"""
    
    # First check if environment exists and user owns it
    check_query = """
    MATCH (e:Environment {id: $env_id, owner_id: $user_id})
    RETURN e
    """
    
    result = await session.run(
        check_query,
        env_id=environment_id,
        user_id=current_user.id
    )
    
    if not await result.single():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Environment not found"
        )
    
    # Build update query dynamically
    updates = []
    params = {
        "env_id": environment_id,
        "user_id": current_user.id
    }
    
    if environment_update.name is not None:
        updates.append("e.name = $name")
        params["name"] = environment_update.name
    
    if environment_update.description is not None:
        updates.append("e.description = $description")
        params["description"] = environment_update.description
    
    if environment_update.settings is not None:
        updates.append("e.settings = $settings")
        params["settings"] = json.dumps(environment_update.settings.dict())
    
    if environment_update.is_active is not None:
        updates.append("e.is_active = $is_active")
        params["is_active"] = environment_update.is_active
    
    updates.append("e.updated_at = datetime()")
    
    update_query = f"""
    MATCH (e:Environment {{id: $env_id, owner_id: $user_id}})
    SET {', '.join(updates)}
    RETURN e
    """
    
    result = await session.run(update_query, **params)
    record = await result.single()
    
    env_data = convert_neo4j_record(record["e"])
    
    # Parse settings from JSON
    if isinstance(env_data.get("settings"), str):
        env_data["settings"] = json.loads(env_data["settings"]) if env_data["settings"] else {}
    
    return Environment(**env_data)


@router.delete("/{environment_id}")
async def delete_environment(
    environment_id: str,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db)
):
    """Delete an environment"""
    
    # Delete environment and all related data
    query = """
    MATCH (e:Environment {id: $env_id, owner_id: $user_id})
    OPTIONAL MATCH (e)-[r]-()
    DELETE e, r
    RETURN COUNT(e) as deleted
    """
    
    result = await session.run(
        query,
        env_id=environment_id,
        user_id=current_user.id
    )
    
    record = await result.single()
    if record["deleted"] == 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Environment not found"
        )
    
    return {"message": "Environment deleted successfully"}


@router.post("/{environment_id}/members")
async def add_environment_member(
    environment_id: str,
    user_id: str,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db)
):
    """Add a user to an environment"""
    
    check_query = """
    MATCH (e:Environment {id: $env_id, owner_id: $owner_id})
    RETURN e
    """
    
    result = await session.run(
        check_query,
        env_id=environment_id,
        owner_id=current_user.id
    )
    
    if not await result.single():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Environment not found or you don't have permission"
        )
    
    verify_user_query = """
    MATCH (u:User {id: $user_id})
    RETURN u
    """
    
    user_result = await session.run(verify_user_query, user_id=user_id)
    if not await user_result.single():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    add_member_query = """
    MATCH (e:Environment {id: $env_id})
    MATCH (u:User {id: $user_id})
    MERGE (u)-[m:MEMBER_OF]->(e)
    ON CREATE SET m.joined_at = datetime(), m.role = 'member'
    RETURN u, m, e
    """
    
    result = await session.run(
        add_member_query,
        env_id=environment_id,
        user_id=user_id
    )
    
    await result.consume()
    
    return {"message": "User added to environment successfully"}


@router.delete("/{environment_id}/members/{user_id}")
async def remove_environment_member(
    environment_id: str,
    user_id: str,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db)
):
    """Remove a user from an environment"""
    
    check_query = """
    MATCH (e:Environment {id: $env_id, owner_id: $owner_id})
    RETURN e
    """
    
    result = await session.run(
        check_query,
        env_id=environment_id,
        owner_id=current_user.id
    )
    
    if not await result.single():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Environment not found or you don't have permission"
        )
    
    remove_query = """
    MATCH (u:User {id: $user_id})-[m:MEMBER_OF]->(e:Environment {id: $env_id})
    DELETE m
    RETURN COUNT(m) as removed
    """
    
    result = await session.run(
        remove_query,
        env_id=environment_id,
        user_id=user_id
    )
    
    record = await result.single()
    if record["removed"] == 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Member not found in environment"
        )
    
    return {"message": "User removed from environment successfully"}


@router.get("/{environment_id}/members", response_model=List[User])
async def list_environment_members(
    environment_id: str,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db)
):
    """List all members of an environment"""
    
    check_access_query = """
    MATCH (e:Environment {id: $env_id})
    WHERE e.owner_id = $user_id OR 
          EXISTS((e)<-[:MEMBER_OF]-(:User {id: $user_id}))
    RETURN e
    """
    
    result = await session.run(
        check_access_query,
        env_id=environment_id,
        user_id=current_user.id
    )
    
    if not await result.single():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Environment not found or access denied"
        )
    
    members_query = """
    MATCH (e:Environment {id: $env_id})
    MATCH (u:User)-[m:MEMBER_OF]->(e)
    RETURN u, m.role as role, m.joined_at as joined_at
    UNION
    MATCH (e:Environment {id: $env_id})
    MATCH (owner:User {id: e.owner_id})
    RETURN owner as u, 'owner' as role, e.created_at as joined_at
    """
    
    result = await session.run(members_query, env_id=environment_id)
    
    members = []
    async for record in result:
        user_data = convert_neo4j_record(record["u"])
        members.append(User(**user_data))
    
    return members
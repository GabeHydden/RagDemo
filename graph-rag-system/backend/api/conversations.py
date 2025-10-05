from fastapi import APIRouter, HTTPException, Depends, WebSocket, WebSocketDisconnect, status
from typing import List, Optional
from neo4j import AsyncSession
from datetime import datetime
from uuid import uuid4
import json
import structlog

from ..models import (
    Conversation,
    ConversationCreateRequest,
    ConversationUpdateRequest,
    ConversationInviteRequest,
    ConversationResponse,
    Message,
    MessageCreateRequest,
    MessageType,
    MemberRole,
    ConversationMember,
    User
)
from ..core.database import get_db
from ..core.auth import get_current_user
from ..core.websocket import manager
from ..utils import convert_neo4j_record
from ..services import LLMService, RetrievalService

logger = structlog.get_logger()

router = APIRouter()


@router.post("/", response_model=Conversation)
async def create_conversation(
    request: ConversationCreateRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db)
):
    """Create a new shared conversation"""
    
    check_env_query = """
    MATCH (e:Environment {id: $env_id})
    WHERE e.owner_id = $user_id OR 
          EXISTS((:User {id: $user_id})-[:MEMBER_OF]->(e))
    RETURN e
    """
    
    result = await session.run(
        check_env_query,
        env_id=request.environment_id,
        user_id=current_user.id
    )
    
    if not await result.single():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Environment not found or access denied"
        )
    
    conv_id = str(uuid4())
    
    create_query = """
    CREATE (c:Conversation {
        id: $id,
        name: $name,
        environment_id: $env_id,
        owner_id: $owner_id,
        is_active: true,
        message_count: 0,
        created_at: datetime(),
        updated_at: datetime()
    })
    RETURN c
    """
    
    result = await session.run(
        create_query,
        id=conv_id,
        name=request.name,
        env_id=request.environment_id,
        owner_id=current_user.id
    )
    
    record = await result.single()
    conv_data = convert_neo4j_record(record["c"])
    
    owner_member = ConversationMember(
        user_id=current_user.id,
        username=current_user.username,
        role=MemberRole.OWNER,
        joined_at=datetime.utcnow(),
        is_online=False
    )
    
    members = [owner_member]
    
    if request.member_user_ids:
        for member_id in request.member_user_ids:
            add_member_query = """
            MATCH (c:Conversation {id: $conv_id})
            MATCH (u:User {id: $user_id})
            CREATE (u)-[m:CONVERSATION_MEMBER {
                role: 'member',
                joined_at: datetime()
            }]->(c)
            RETURN u
            """
            
            member_result = await session.run(
                add_member_query,
                conv_id=conv_id,
                user_id=member_id
            )
            
            member_record = await member_result.single()
            if member_record:
                member_data = convert_neo4j_record(member_record["u"])
                members.append(
                    ConversationMember(
                        user_id=member_data["id"],
                        username=member_data.get("username", "Unknown"),
                        role=MemberRole.MEMBER,
                        joined_at=datetime.utcnow(),
                        is_online=False
                    )
                )
    
    conv_data["members"] = members
    
    return Conversation(**conv_data)


@router.get("/", response_model=List[Conversation])
async def list_conversations(
    environment_id: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db)
):
    """List accessible conversations"""
    
    if environment_id:
        query = """
        MATCH (c:Conversation {environment_id: $env_id})
        WHERE c.owner_id = $user_id OR 
              EXISTS((:User {id: $user_id})-[:CONVERSATION_MEMBER]->(c))
        RETURN c
        ORDER BY c.updated_at DESC
        """
        params = {"env_id": environment_id, "user_id": current_user.id}
    else:
        query = """
        MATCH (c:Conversation)
        WHERE c.owner_id = $user_id OR 
              EXISTS((:User {id: $user_id})-[:CONVERSATION_MEMBER]->(c))
        RETURN c
        ORDER BY c.updated_at DESC
        """
        params = {"user_id": current_user.id}
    
    result = await session.run(query, **params)
    
    conversations = []
    async for record in result:
        conv_data = convert_neo4j_record(record["c"])
        conv_data["members"] = []
        conversations.append(Conversation(**conv_data))
    
    return conversations


@router.get("/{conversation_id}", response_model=ConversationResponse)
async def get_conversation(
    conversation_id: str,
    limit: int = 50,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db)
):
    """Get conversation details with recent messages"""
    
    check_access_query = """
    MATCH (c:Conversation {id: $conv_id})
    WHERE c.owner_id = $user_id OR 
          EXISTS((:User {id: $user_id})-[:CONVERSATION_MEMBER]->(c))
    RETURN c
    """
    
    result = await session.run(
        check_access_query,
        conv_id=conversation_id,
        user_id=current_user.id
    )
    
    record = await result.single()
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found or access denied"
        )
    
    conv_data = convert_neo4j_record(record["c"])
    
    members_query = """
    MATCH (c:Conversation {id: $conv_id})
    MATCH (u:User)-[m:CONVERSATION_MEMBER]->(c)
    RETURN u, m.role as role, m.joined_at as joined_at
    UNION
    MATCH (c:Conversation {id: $conv_id})
    MATCH (owner:User {id: c.owner_id})
    RETURN owner as u, 'owner' as role, c.created_at as joined_at
    """
    
    members_result = await session.run(members_query, conv_id=conversation_id)
    
    members = []
    async for member_record in members_result:
        user_data = convert_neo4j_record(member_record["u"])
        online_users = manager.get_online_users(conversation_id)
        
        members.append(
            ConversationMember(
                user_id=user_data["id"],
                username=user_data.get("username", "Unknown"),
                role=MemberRole(member_record["role"]),
                joined_at=convert_neo4j_record({"dt": member_record["joined_at"]})["dt"],
                is_online=user_data["id"] in online_users
            )
        )
    
    conv_data["members"] = members
    
    messages_query = """
    MATCH (m:Message {conversation_id: $conv_id})
    RETURN m
    ORDER BY m.created_at DESC
    LIMIT $limit
    """
    
    messages_result = await session.run(
        messages_query,
        conv_id=conversation_id,
        limit=limit
    )
    
    messages = []
    async for msg_record in messages_result:
        msg_data = convert_neo4j_record(msg_record["m"])
        if isinstance(msg_data.get("metadata"), str):
            msg_data["metadata"] = json.loads(msg_data["metadata"])
        messages.append(Message(**msg_data))
    
    messages.reverse()
    
    return ConversationResponse(
        conversation=Conversation(**conv_data),
        recent_messages=messages,
        unread_count=0
    )


@router.post("/{conversation_id}/messages", response_model=Message)
async def create_message(
    conversation_id: str,
    request: MessageCreateRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db)
):
    """Create a new message in the conversation"""
    
    check_access_query = """
    MATCH (c:Conversation {id: $conv_id})
    WHERE c.owner_id = $user_id OR 
          EXISTS((:User {id: $user_id})-[:CONVERSATION_MEMBER]->(c))
    RETURN c
    """
    
    result = await session.run(
        check_access_query,
        conv_id=conversation_id,
        user_id=current_user.id
    )
    
    if not await result.single():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found or access denied"
        )
    
    msg_id = str(uuid4())
    
    create_msg_query = """
    CREATE (m:Message {
        id: $id,
        conversation_id: $conv_id,
        user_id: $user_id,
        username: $username,
        message_type: $msg_type,
        content: $content,
        metadata: $metadata,
        created_at: datetime(),
        updated_at: datetime()
    })
    RETURN m
    """
    
    result = await session.run(
        create_msg_query,
        id=msg_id,
        conv_id=conversation_id,
        user_id=current_user.id,
        username=current_user.username,
        msg_type=MessageType.USER.value,
        content=request.content,
        metadata=json.dumps({})
    )
    
    record = await result.single()
    msg_data = convert_neo4j_record(record["m"])
    msg_data["metadata"] = {}
    
    update_conv_query = """
    MATCH (c:Conversation {id: $conv_id})
    SET c.message_count = c.message_count + 1,
        c.last_message_at = datetime(),
        c.updated_at = datetime()
    """
    
    await session.run(update_conv_query, conv_id=conversation_id)
    
    message = Message(**msg_data)
    
    await manager.broadcast_message(
        conversation_id,
        message.dict()
    )
    
    return message


@router.post("/{conversation_id}/invite")
async def invite_user(
    conversation_id: str,
    request: ConversationInviteRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db)
):
    """Invite a user to the conversation"""
    
    check_owner_query = """
    MATCH (c:Conversation {id: $conv_id, owner_id: $owner_id})
    RETURN c
    """
    
    result = await session.run(
        check_owner_query,
        conv_id=conversation_id,
        owner_id=current_user.id
    )
    
    if not await result.single():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only conversation owner can invite users"
        )
    
    add_member_query = """
    MATCH (c:Conversation {id: $conv_id})
    MATCH (u:User {id: $user_id})
    MERGE (u)-[m:CONVERSATION_MEMBER]->(c)
    ON CREATE SET m.role = $role, m.joined_at = datetime()
    RETURN u
    """
    
    result = await session.run(
        add_member_query,
        conv_id=conversation_id,
        user_id=request.user_id,
        role=request.role.value
    )
    
    if not await result.single():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    return {"message": "User invited successfully"}


@router.delete("/{conversation_id}/members/{user_id}")
async def remove_member(
    conversation_id: str,
    user_id: str,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db)
):
    """Remove a user from the conversation"""
    
    check_owner_query = """
    MATCH (c:Conversation {id: $conv_id, owner_id: $owner_id})
    RETURN c
    """
    
    result = await session.run(
        check_owner_query,
        conv_id=conversation_id,
        owner_id=current_user.id
    )
    
    if not await result.single():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only conversation owner can remove members"
        )
    
    remove_query = """
    MATCH (u:User {id: $user_id})-[m:CONVERSATION_MEMBER]->(c:Conversation {id: $conv_id})
    DELETE m
    RETURN COUNT(m) as removed
    """
    
    result = await session.run(
        remove_query,
        conv_id=conversation_id,
        user_id=user_id
    )
    
    record = await result.single()
    if record["removed"] == 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Member not found"
        )
    
    return {"message": "Member removed successfully"}


@router.websocket("/{conversation_id}/ws")
async def websocket_endpoint(
    websocket: WebSocket,
    conversation_id: str,
    token: str,
    session: AsyncSession = Depends(get_db)
):
    """WebSocket endpoint for real-time conversation"""
    
    from ..core.auth import decode_access_token
    
    try:
        payload = decode_access_token(token)
        user_id = payload.get("sub")
        
        if not user_id:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
        
        user_query = """
        MATCH (u:User {id: $user_id})
        RETURN u
        """
        
        result = await session.run(user_query, user_id=user_id)
        user_record = await result.single()
        
        if not user_record:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
        
        user_data = convert_neo4j_record(user_record["u"])
        username = user_data.get("username", "Unknown")
        
        check_access_query = """
        MATCH (c:Conversation {id: $conv_id})
        WHERE c.owner_id = $user_id OR 
              EXISTS((:User {id: $user_id})-[:CONVERSATION_MEMBER]->(c))
        RETURN c
        """
        
        conv_result = await session.run(
            check_access_query,
            conv_id=conversation_id,
            user_id=user_id
        )
        
        if not await conv_result.single():
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
        
        env_query = """
        MATCH (c:Conversation {id: $conv_id})
        MATCH (e:Environment {id: c.environment_id})
        RETURN e
        """
        
        env_result = await session.run(env_query, conv_id=conversation_id)
        env_record = await env_result.single()
        env_data = convert_neo4j_record(env_record["e"])
        
        await manager.connect(websocket, conversation_id, user_id, username)
        
        try:
            while True:
                data = await websocket.receive_json()
                
                msg_type = data.get("type")
                
                if msg_type == "message":
                    content = data.get("content", "")
                    
                    msg_id = str(uuid4())
                    
                    create_msg_query = """
                    CREATE (m:Message {
                        id: $id,
                        conversation_id: $conv_id,
                        user_id: $user_id,
                        username: $username,
                        message_type: $msg_type,
                        content: $content,
                        metadata: $metadata,
                        created_at: datetime(),
                        updated_at: datetime()
                    })
                    RETURN m
                    """
                    
                    msg_result = await session.run(
                        create_msg_query,
                        id=msg_id,
                        conv_id=conversation_id,
                        user_id=user_id,
                        username=username,
                        msg_type=MessageType.USER.value,
                        content=content,
                        metadata=json.dumps({})
                    )
                    
                    msg_record = await msg_result.single()
                    msg_data = convert_neo4j_record(msg_record["m"])
                    msg_data["metadata"] = {}
                    
                    update_conv_query = """
                    MATCH (c:Conversation {id: $conv_id})
                    SET c.message_count = c.message_count + 1,
                        c.last_message_at = datetime(),
                        c.updated_at = datetime()
                    """
                    
                    await session.run(update_conv_query, conv_id=conversation_id)
                    
                    await manager.broadcast_message(conversation_id, msg_data)
                    
                    llm_service = LLMService()
                    retrieval_service = RetrievalService()
                    
                    if isinstance(env_data.get("settings"), str):
                        env_settings = json.loads(env_data["settings"])
                    else:
                        env_settings = env_data.get("settings", {})
                    
                    context_results = await retrieval_service.retrieve(
                        query=content,
                        environment_id=env_data["id"],
                        top_k=env_settings.get("chunk_limit", 10)
                    )
                    
                    ai_response = await llm_service.generate_with_context(
                        query=content,
                        context=context_results,
                        environment_settings=env_settings
                    )
                    
                    ai_msg_id = str(uuid4())
                    
                    ai_msg_result = await session.run(
                        create_msg_query,
                        id=ai_msg_id,
                        conv_id=conversation_id,
                        user_id=None,
                        username="AI Assistant",
                        msg_type=MessageType.AI.value,
                        content=ai_response.get("response", ""),
                        metadata=json.dumps({
                            "citations": ai_response.get("citations", []),
                            "confidence": ai_response.get("confidence", 0.0),
                            "chunks_used": len(context_results)
                        })
                    )
                    
                    ai_msg_record = await ai_msg_result.single()
                    ai_msg_data = convert_neo4j_record(ai_msg_record["m"])
                    if isinstance(ai_msg_data.get("metadata"), str):
                        ai_msg_data["metadata"] = json.loads(ai_msg_data["metadata"])
                    
                    await session.run(update_conv_query, conv_id=conversation_id)
                    
                    await manager.broadcast_ai_response(conversation_id, ai_msg_data)
                
                elif msg_type == "typing":
                    is_typing = data.get("is_typing", False)
                    await manager.broadcast_typing(
                        conversation_id,
                        user_id,
                        username,
                        is_typing
                    )
        
        except WebSocketDisconnect:
            manager.disconnect(conversation_id, user_id)
            await manager.broadcast_presence(
                conversation_id,
                user_id,
                username,
                "offline"
            )
    
    except Exception as e:
        logger.error("websocket_error", error=str(e), conversation_id=conversation_id)
        await websocket.close(code=status.WS_1011_INTERNAL_ERROR)

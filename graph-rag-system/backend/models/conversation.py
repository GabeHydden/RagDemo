from typing import List, Dict, Any, Optional
from datetime import datetime
from pydantic import BaseModel, Field
from enum import Enum

from .base import BaseModelWithId


class MemberRole(str, Enum):
    OWNER = "owner"
    MEMBER = "member"
    VIEWER = "viewer"


class MessageType(str, Enum):
    USER = "user"
    AI = "ai"
    SYSTEM = "system"


class ConversationMember(BaseModel):
    user_id: str
    username: str
    role: MemberRole = MemberRole.MEMBER
    joined_at: datetime = Field(default_factory=datetime.utcnow)
    is_online: bool = False
    last_seen: Optional[datetime] = None


class Message(BaseModelWithId):
    conversation_id: str
    user_id: Optional[str] = None
    username: Optional[str] = None
    message_type: MessageType
    content: str
    metadata: Dict[str, Any] = Field(default_factory=dict)
    
    class Config:
        json_schema_extra = {
            "example": {
                "conversation_id": "conv-123",
                "user_id": "user-456",
                "username": "player1",
                "message_type": "user",
                "content": "I search for traps in the hallway",
                "metadata": {}
            }
        }


class Conversation(BaseModelWithId):
    name: str
    environment_id: str
    owner_id: str
    members: List[ConversationMember] = Field(default_factory=list)
    is_active: bool = True
    last_message_at: Optional[datetime] = None
    message_count: int = 0
    metadata: Dict[str, Any] = Field(default_factory=dict)
    
    class Config:
        json_schema_extra = {
            "example": {
                "name": "Dragon's Lair Campaign - Session 1",
                "environment_id": "env-123",
                "owner_id": "user-456",
                "members": [
                    {
                        "user_id": "user-456",
                        "username": "DM_Dave",
                        "role": "owner",
                        "is_online": True
                    },
                    {
                        "user_id": "user-789",
                        "username": "ElvenRanger",
                        "role": "member",
                        "is_online": True
                    }
                ],
                "is_active": True,
                "message_count": 42
            }
        }


class ConversationCreateRequest(BaseModel):
    name: str = Field(..., min_length=3, max_length=200)
    environment_id: str
    member_user_ids: Optional[List[str]] = Field(default_factory=list)


class ConversationUpdateRequest(BaseModel):
    name: Optional[str] = Field(None, min_length=3, max_length=200)
    is_active: Optional[bool] = None


class MessageCreateRequest(BaseModel):
    content: str = Field(..., min_length=1, max_length=5000)


class ConversationInviteRequest(BaseModel):
    user_id: str
    role: MemberRole = MemberRole.MEMBER


class ConversationResponse(BaseModel):
    conversation: Conversation
    recent_messages: List[Message] = Field(default_factory=list)
    unread_count: int = 0


class WSMessage(BaseModel):
    type: str
    conversation_id: str
    data: Dict[str, Any] = Field(default_factory=dict)
    
    class Config:
        json_schema_extra = {
            "example": {
                "type": "message",
                "conversation_id": "conv-123",
                "data": {
                    "message": {
                        "id": "msg-789",
                        "user_id": "user-456",
                        "username": "player1",
                        "content": "I cast fireball!",
                        "message_type": "user"
                    }
                }
            }
        }


class WSPresenceUpdate(BaseModel):
    type: str = "presence"
    conversation_id: str
    user_id: str
    username: str
    status: str
    
    class Config:
        json_schema_extra = {
            "example": {
                "type": "presence",
                "conversation_id": "conv-123",
                "user_id": "user-456",
                "username": "player1",
                "status": "online"
            }
        }


class WSTypingIndicator(BaseModel):
    type: str = "typing"
    conversation_id: str
    user_id: str
    username: str
    is_typing: bool

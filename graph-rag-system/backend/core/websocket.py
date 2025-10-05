from typing import Dict, Set, Optional
from fastapi import WebSocket, WebSocketDisconnect
from datetime import datetime
import json
import structlog

logger = structlog.get_logger()


class ConnectionManager:
    def __init__(self):
        self.active_connections: Dict[str, Dict[str, WebSocket]] = {}
        self.user_conversations: Dict[str, Set[str]] = {}
    
    async def connect(
        self, 
        websocket: WebSocket, 
        conversation_id: str, 
        user_id: str,
        username: str
    ):
        await websocket.accept()
        
        if conversation_id not in self.active_connections:
            self.active_connections[conversation_id] = {}
        
        self.active_connections[conversation_id][user_id] = websocket
        
        if user_id not in self.user_conversations:
            self.user_conversations[user_id] = set()
        self.user_conversations[user_id].add(conversation_id)
        
        logger.info(
            "websocket_connected",
            conversation_id=conversation_id,
            user_id=user_id,
            username=username,
            total_connections=len(self.active_connections[conversation_id])
        )
        
        await self.broadcast_presence(
            conversation_id, 
            user_id, 
            username, 
            "online"
        )
    
    def disconnect(self, conversation_id: str, user_id: str):
        if conversation_id in self.active_connections:
            if user_id in self.active_connections[conversation_id]:
                del self.active_connections[conversation_id][user_id]
                
                if len(self.active_connections[conversation_id]) == 0:
                    del self.active_connections[conversation_id]
        
        if user_id in self.user_conversations:
            self.user_conversations[user_id].discard(conversation_id)
            if len(self.user_conversations[user_id]) == 0:
                del self.user_conversations[user_id]
        
        logger.info(
            "websocket_disconnected",
            conversation_id=conversation_id,
            user_id=user_id
        )
    
    async def send_personal_message(
        self, 
        message: dict, 
        conversation_id: str, 
        user_id: str
    ):
        if conversation_id in self.active_connections:
            if user_id in self.active_connections[conversation_id]:
                websocket = self.active_connections[conversation_id][user_id]
                try:
                    await websocket.send_json(message)
                except Exception as e:
                    logger.error(
                        "failed_to_send_message",
                        conversation_id=conversation_id,
                        user_id=user_id,
                        error=str(e)
                    )
    
    async def broadcast(
        self, 
        message: dict, 
        conversation_id: str, 
        exclude_user_id: Optional[str] = None
    ):
        if conversation_id not in self.active_connections:
            return
        
        disconnected_users = []
        
        for user_id, websocket in self.active_connections[conversation_id].items():
            if exclude_user_id and user_id == exclude_user_id:
                continue
            
            try:
                await websocket.send_json(message)
            except Exception as e:
                logger.error(
                    "failed_to_broadcast",
                    conversation_id=conversation_id,
                    user_id=user_id,
                    error=str(e)
                )
                disconnected_users.append(user_id)
        
        for user_id in disconnected_users:
            self.disconnect(conversation_id, user_id)
    
    async def broadcast_presence(
        self,
        conversation_id: str,
        user_id: str,
        username: str,
        status: str
    ):
        message = {
            "type": "presence",
            "conversation_id": conversation_id,
            "user_id": user_id,
            "username": username,
            "status": status,
            "timestamp": datetime.utcnow().isoformat()
        }
        
        await self.broadcast(message, conversation_id)
    
    async def broadcast_typing(
        self,
        conversation_id: str,
        user_id: str,
        username: str,
        is_typing: bool
    ):
        message = {
            "type": "typing",
            "conversation_id": conversation_id,
            "user_id": user_id,
            "username": username,
            "is_typing": is_typing,
            "timestamp": datetime.utcnow().isoformat()
        }
        
        await self.broadcast(message, conversation_id, exclude_user_id=user_id)
    
    async def broadcast_message(
        self,
        conversation_id: str,
        message_data: dict
    ):
        message = {
            "type": "message",
            "conversation_id": conversation_id,
            "data": message_data,
            "timestamp": datetime.utcnow().isoformat()
        }
        
        await self.broadcast(message, conversation_id)
    
    async def broadcast_ai_response(
        self,
        conversation_id: str,
        response_data: dict
    ):
        message = {
            "type": "ai_response",
            "conversation_id": conversation_id,
            "data": response_data,
            "timestamp": datetime.utcnow().isoformat()
        }
        
        await self.broadcast(message, conversation_id)
    
    def get_online_users(self, conversation_id: str) -> Set[str]:
        if conversation_id in self.active_connections:
            return set(self.active_connections[conversation_id].keys())
        return set()
    
    def is_user_online(self, conversation_id: str, user_id: str) -> bool:
        if conversation_id in self.active_connections:
            return user_id in self.active_connections[conversation_id]
        return False
    
    def get_connection_count(self, conversation_id: str) -> int:
        if conversation_id in self.active_connections:
            return len(self.active_connections[conversation_id])
        return 0


manager = ConnectionManager()

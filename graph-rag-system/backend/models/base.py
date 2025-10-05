from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field
from uuid import uuid4


class BaseModelWithId(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: Optional[datetime] = None
    
    class Config:
        from_attributes = True
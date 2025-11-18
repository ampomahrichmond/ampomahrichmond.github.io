"""
Audit log schemas
"""
from pydantic import BaseModel
from typing import Optional
from datetime import datetime


class AuditLogResponse(BaseModel):
    """Schema for audit log responses"""
    id: int
    instance_id: int
    user_id: int
    action: str
    from_status: Optional[str] = None
    to_status: Optional[str] = None
    details: Optional[str] = None
    timestamp: datetime

    class Config:
        from_attributes = True

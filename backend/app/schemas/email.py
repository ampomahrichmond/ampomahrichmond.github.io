"""
Email template schemas
"""
from pydantic import BaseModel
from typing import Optional
from datetime import datetime


class EmailTemplateBase(BaseModel):
    """Base email template schema"""
    name: str
    event_type: str
    subject: str
    body_html: str
    body_text: Optional[str] = None
    is_active: bool = True


class EmailTemplateCreate(EmailTemplateBase):
    """Schema for creating an email template"""
    pass


class EmailTemplateUpdate(BaseModel):
    """Schema for updating an email template"""
    name: Optional[str] = None
    event_type: Optional[str] = None
    subject: Optional[str] = None
    body_html: Optional[str] = None
    body_text: Optional[str] = None
    is_active: Optional[bool] = None
    is_approved: Optional[bool] = None


class EmailTemplateResponse(EmailTemplateBase):
    """Schema for email template responses"""
    id: int
    is_approved: bool
    created_at: datetime
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True

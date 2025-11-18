"""
Persona schemas
"""
from pydantic import BaseModel
from typing import Optional
from datetime import datetime


class PersonaBase(BaseModel):
    """Base persona schema"""
    name: str
    description: Optional[str] = None
    default_instructions: Optional[str] = None


class PersonaCreate(PersonaBase):
    """Schema for creating a persona"""
    pass


class PersonaUpdate(BaseModel):
    """Schema for updating a persona"""
    name: Optional[str] = None
    description: Optional[str] = None
    default_instructions: Optional[str] = None


class PersonaResponse(PersonaBase):
    """Schema for persona responses"""
    id: int
    created_at: datetime
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True

"""
Persona API endpoints
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import List

from ...database import get_db
from ...schemas.persona import PersonaCreate, PersonaUpdate, PersonaResponse
from ...models.persona import Persona
from ...models.user import User
from ...core.security import get_current_user, require_admin

router = APIRouter()


@router.post("/", response_model=PersonaResponse, status_code=status.HTTP_201_CREATED)
async def create_persona(
    persona_data: PersonaCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin)
):
    """Create a new persona (admin only)"""
    # Check if persona with same name exists
    existing = db.query(Persona).filter(Persona.name == persona_data.name).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Persona with this name already exists"
        )

    persona = Persona(**persona_data.dict())
    db.add(persona)
    db.commit()
    db.refresh(persona)
    return persona


@router.get("/", response_model=List[PersonaResponse])
async def get_personas(
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get all personas"""
    return db.query(Persona).offset(skip).limit(limit).all()


@router.get("/{persona_id}", response_model=PersonaResponse)
async def get_persona(
    persona_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get persona by ID"""
    persona = db.query(Persona).filter(Persona.id == persona_id).first()
    if not persona:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Persona not found"
        )
    return persona


@router.put("/{persona_id}", response_model=PersonaResponse)
async def update_persona(
    persona_id: int,
    persona_data: PersonaUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin)
):
    """Update a persona (admin only)"""
    persona = db.query(Persona).filter(Persona.id == persona_id).first()
    if not persona:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Persona not found"
        )

    update_data = persona_data.dict(exclude_unset=True)
    for field, value in update_data.items():
        setattr(persona, field, value)

    db.commit()
    db.refresh(persona)
    return persona


@router.delete("/{persona_id}")
async def delete_persona(
    persona_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin)
):
    """Delete a persona (admin only)"""
    persona = db.query(Persona).filter(Persona.id == persona_id).first()
    if not persona:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Persona not found"
        )

    db.delete(persona)
    db.commit()
    return {"message": "Persona deleted successfully"}

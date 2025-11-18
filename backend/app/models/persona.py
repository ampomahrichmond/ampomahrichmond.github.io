"""
Persona model
"""
from sqlalchemy import Column, Integer, String, Text, DateTime, Table, ForeignKey
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from ..database import Base


# Association table for many-to-many relationship between personas and survey templates
persona_template_association = Table(
    'persona_template_association',
    Base.metadata,
    Column('persona_id', Integer, ForeignKey('personas.id')),
    Column('template_id', Integer, ForeignKey('survey_templates.id'))
)


class Persona(Base):
    """Persona model for defining respondent profiles"""
    __tablename__ = "personas"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, nullable=False, index=True)
    description = Column(Text)
    default_instructions = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    templates = relationship(
        "SurveyTemplate",
        secondary=persona_template_association,
        back_populates="personas"
    )

    def __repr__(self):
        return f"<Persona(id={self.id}, name='{self.name}')>"

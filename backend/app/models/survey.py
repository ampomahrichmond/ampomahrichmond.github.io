"""
Survey-related models
"""
from sqlalchemy import (
    Column, Integer, String, Text, Boolean, DateTime, Enum as SQLEnum,
    ForeignKey, JSON, Numeric
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from enum import Enum
from ..database import Base
from .persona import persona_template_association


class TemplateStatus(str, Enum):
    """Survey template status"""
    DRAFT = "draft"
    ACTIVE = "active"
    ARCHIVED = "archived"


class QuestionType(str, Enum):
    """Types of questions supported"""
    TEXT = "text"
    TEXTAREA = "textarea"
    DROPDOWN = "dropdown"
    RADIO = "radio"
    CHECKBOX = "checkbox"
    DATE = "date"
    NUMBER = "number"
    YESNO = "yesno"


class SurveyStatus(str, Enum):
    """Survey instance workflow statuses"""
    DRAFT = "draft"
    IN_PROGRESS = "in_progress"
    UNDER_REVIEW = "under_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    NEEDS_CHANGES = "needs_changes"


class SurveyTemplate(Base):
    """Survey template model"""
    __tablename__ = "survey_templates"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False, index=True)
    description = Column(Text)
    category = Column(String, index=True)
    instructions_html = Column(Text)
    status = Column(SQLEnum(TemplateStatus), default=TemplateStatus.DRAFT, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    questions = relationship("Question", back_populates="template", cascade="all, delete-orphan")
    instances = relationship("SurveyInstance", back_populates="template")
    personas = relationship(
        "Persona",
        secondary=persona_template_association,
        back_populates="templates"
    )

    def __repr__(self):
        return f"<SurveyTemplate(id={self.id}, name='{self.name}', status='{self.status}')>"


class Question(Base):
    """Question model"""
    __tablename__ = "questions"

    id = Column(Integer, primary_key=True, index=True)
    template_id = Column(Integer, ForeignKey("survey_templates.id"), nullable=False)
    question_text = Column(Text, nullable=False)
    help_text = Column(Text)
    question_type = Column(SQLEnum(QuestionType), nullable=False)
    part = Column(Integer, nullable=False)  # 1 or 2
    section = Column(String)  # Optional grouping
    order = Column(Integer, default=0)  # For ordering questions
    required = Column(Boolean, default=False)
    options = Column(JSON)  # For dropdown, radio, checkbox (list of options)
    validation_rules = Column(JSON)  # Min, max for numbers, regex for text, etc.
    persona_tags = Column(JSON)  # List of persona names this question applies to
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    template = relationship("SurveyTemplate", back_populates="questions")
    responses = relationship("Response", back_populates="question")

    def __repr__(self):
        return f"<Question(id={self.id}, template_id={self.template_id}, part={self.part})>"


class SurveyInstance(Base):
    """Survey instance model - represents a specific survey being filled out"""
    __tablename__ = "survey_instances"

    id = Column(Integer, primary_key=True, index=True)
    template_id = Column(Integer, ForeignKey("survey_templates.id"), nullable=False)
    initiator_user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    approver_user_id = Column(Integer, ForeignKey("users.id"))
    status = Column(SQLEnum(SurveyStatus), default=SurveyStatus.DRAFT, nullable=False)
    progress_percentage = Column(Numeric(5, 2), default=0.0)

    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    submitted_for_review_at = Column(DateTime(timezone=True))
    approved_at = Column(DateTime(timezone=True))
    rejected_at = Column(DateTime(timezone=True))

    # Metadata
    metadata = Column(JSON)  # For storing additional context (business unit, etc.)

    # Relationships
    template = relationship("SurveyTemplate", back_populates="instances")
    initiator = relationship(
        "User",
        back_populates="initiated_surveys",
        foreign_keys=[initiator_user_id]
    )
    approver = relationship(
        "User",
        back_populates="approval_surveys",
        foreign_keys=[approver_user_id]
    )
    responses = relationship("Response", back_populates="instance", cascade="all, delete-orphan")
    audit_logs = relationship("AuditLog", back_populates="survey_instance")

    def __repr__(self):
        return f"<SurveyInstance(id={self.id}, status='{self.status}')>"


class Response(Base):
    """Response model - stores answers to questions"""
    __tablename__ = "responses"

    id = Column(Integer, primary_key=True, index=True)
    instance_id = Column(Integer, ForeignKey("survey_instances.id"), nullable=False)
    question_id = Column(Integer, ForeignKey("questions.id"), nullable=False)
    part = Column(Integer, nullable=False)  # 1 or 2
    answer_value = Column(JSON)  # Stores the actual answer (can be string, number, array, etc.)
    answered_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    instance = relationship("SurveyInstance", back_populates="responses")
    question = relationship("Question", back_populates="responses")
    user = relationship("User", back_populates="responses")

    def __repr__(self):
        return f"<Response(id={self.id}, instance_id={self.instance_id}, question_id={self.question_id})>"

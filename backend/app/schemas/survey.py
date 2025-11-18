"""
Survey schemas
"""
from pydantic import BaseModel
from typing import Optional, List, Any, Dict
from datetime import datetime
from decimal import Decimal
from ..models.survey import TemplateStatus, QuestionType, SurveyStatus


# Question Schemas
class QuestionBase(BaseModel):
    """Base question schema"""
    question_text: str
    help_text: Optional[str] = None
    question_type: QuestionType
    part: int  # 1 or 2
    section: Optional[str] = None
    order: int = 0
    required: bool = False
    options: Optional[List[str]] = None
    validation_rules: Optional[Dict[str, Any]] = None
    persona_tags: Optional[List[str]] = None


class QuestionCreate(QuestionBase):
    """Schema for creating a question"""
    template_id: int


class QuestionUpdate(BaseModel):
    """Schema for updating a question"""
    question_text: Optional[str] = None
    help_text: Optional[str] = None
    question_type: Optional[QuestionType] = None
    part: Optional[int] = None
    section: Optional[str] = None
    order: Optional[int] = None
    required: Optional[bool] = None
    options: Optional[List[str]] = None
    validation_rules: Optional[Dict[str, Any]] = None
    persona_tags: Optional[List[str]] = None


class QuestionResponse(QuestionBase):
    """Schema for question responses"""
    id: int
    template_id: int
    created_at: datetime
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


# Survey Template Schemas
class SurveyTemplateBase(BaseModel):
    """Base survey template schema"""
    name: str
    description: Optional[str] = None
    category: Optional[str] = None
    instructions_html: Optional[str] = None
    status: TemplateStatus = TemplateStatus.DRAFT


class SurveyTemplateCreate(SurveyTemplateBase):
    """Schema for creating a survey template"""
    persona_ids: Optional[List[int]] = None


class SurveyTemplateUpdate(BaseModel):
    """Schema for updating a survey template"""
    name: Optional[str] = None
    description: Optional[str] = None
    category: Optional[str] = None
    instructions_html: Optional[str] = None
    status: Optional[TemplateStatus] = None
    persona_ids: Optional[List[int]] = None


class SurveyTemplateResponse(SurveyTemplateBase):
    """Schema for survey template responses"""
    id: int
    created_at: datetime
    updated_at: Optional[datetime] = None
    questions: List[QuestionResponse] = []

    class Config:
        from_attributes = True


# Response Schemas
class ResponseBase(BaseModel):
    """Base response schema"""
    question_id: int
    part: int
    answer_value: Any


class ResponseCreate(ResponseBase):
    """Schema for creating a response"""
    instance_id: int


class ResponseUpdate(BaseModel):
    """Schema for updating a response"""
    answer_value: Any


class ResponseResponse(ResponseBase):
    """Schema for response responses"""
    id: int
    instance_id: int
    answered_by_user_id: int
    created_at: datetime
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


# Survey Instance Schemas
class SurveyInstanceBase(BaseModel):
    """Base survey instance schema"""
    template_id: int
    approver_user_id: Optional[int] = None
    metadata: Optional[Dict[str, Any]] = None


class SurveyInstanceCreate(SurveyInstanceBase):
    """Schema for creating a survey instance"""
    pass


class SurveyInstanceUpdate(BaseModel):
    """Schema for updating a survey instance"""
    approver_user_id: Optional[int] = None
    status: Optional[SurveyStatus] = None
    metadata: Optional[Dict[str, Any]] = None


class SurveyInstanceResponse(SurveyInstanceBase):
    """Schema for survey instance responses"""
    id: int
    initiator_user_id: int
    status: SurveyStatus
    progress_percentage: Decimal
    created_at: datetime
    updated_at: Optional[datetime] = None
    submitted_for_review_at: Optional[datetime] = None
    approved_at: Optional[datetime] = None
    rejected_at: Optional[datetime] = None
    responses: List[ResponseResponse] = []

    class Config:
        from_attributes = True


# Excel Import Schema
class ExcelImportResult(BaseModel):
    """Schema for Excel import results"""
    success: bool
    created_count: int
    updated_count: int
    errors: List[Dict[str, Any]] = []
    message: str

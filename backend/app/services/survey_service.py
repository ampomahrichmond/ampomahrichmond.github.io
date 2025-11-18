"""
Survey service for business logic
"""
from sqlalchemy.orm import Session
from typing import Optional, List
from fastapi import HTTPException, status
from datetime import datetime

from ..models.survey import (
    SurveyTemplate, Question, SurveyInstance, Response,
    SurveyStatus, TemplateStatus
)
from ..models.persona import Persona
from ..models.audit import AuditLog
from ..schemas.survey import (
    SurveyTemplateCreate, SurveyTemplateUpdate,
    QuestionCreate, QuestionUpdate,
    SurveyInstanceCreate, SurveyInstanceUpdate,
    ResponseCreate, ResponseUpdate
)


class SurveyService:
    """Service class for survey operations"""

    # Survey Template operations
    @staticmethod
    def create_template(db: Session, template_data: SurveyTemplateCreate) -> SurveyTemplate:
        """Create a new survey template"""
        db_template = SurveyTemplate(
            name=template_data.name,
            description=template_data.description,
            category=template_data.category,
            instructions_html=template_data.instructions_html,
            status=template_data.status
        )

        # Associate personas if provided
        if template_data.persona_ids:
            personas = db.query(Persona).filter(Persona.id.in_(template_data.persona_ids)).all()
            db_template.personas = personas

        db.add(db_template)
        db.commit()
        db.refresh(db_template)
        return db_template

    @staticmethod
    def get_template(db: Session, template_id: int) -> Optional[SurveyTemplate]:
        """Get a survey template by ID"""
        return db.query(SurveyTemplate).filter(SurveyTemplate.id == template_id).first()

    @staticmethod
    def get_templates(
        db: Session,
        skip: int = 0,
        limit: int = 100,
        status: Optional[TemplateStatus] = None
    ) -> List[SurveyTemplate]:
        """Get all survey templates with optional filtering"""
        query = db.query(SurveyTemplate)
        if status:
            query = query.filter(SurveyTemplate.status == status)
        return query.offset(skip).limit(limit).all()

    @staticmethod
    def update_template(
        db: Session,
        template_id: int,
        template_data: SurveyTemplateUpdate
    ) -> SurveyTemplate:
        """Update a survey template"""
        db_template = db.query(SurveyTemplate).filter(SurveyTemplate.id == template_id).first()
        if not db_template:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Template not found"
            )

        update_data = template_data.dict(exclude_unset=True)

        # Handle persona updates separately
        if "persona_ids" in update_data:
            persona_ids = update_data.pop("persona_ids")
            personas = db.query(Persona).filter(Persona.id.in_(persona_ids)).all()
            db_template.personas = personas

        for field, value in update_data.items():
            setattr(db_template, field, value)

        db.commit()
        db.refresh(db_template)
        return db_template

    # Question operations
    @staticmethod
    def create_question(db: Session, question_data: QuestionCreate) -> Question:
        """Create a new question for a template"""
        # Verify template exists
        template = db.query(SurveyTemplate).filter(
            SurveyTemplate.id == question_data.template_id
        ).first()
        if not template:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Template not found"
            )

        db_question = Question(**question_data.dict())
        db.add(db_question)
        db.commit()
        db.refresh(db_question)
        return db_question

    @staticmethod
    def get_question(db: Session, question_id: int) -> Optional[Question]:
        """Get a question by ID"""
        return db.query(Question).filter(Question.id == question_id).first()

    @staticmethod
    def get_questions_by_template(db: Session, template_id: int) -> List[Question]:
        """Get all questions for a template"""
        return db.query(Question).filter(
            Question.template_id == template_id
        ).order_by(Question.part, Question.order).all()

    @staticmethod
    def update_question(db: Session, question_id: int, question_data: QuestionUpdate) -> Question:
        """Update a question"""
        db_question = db.query(Question).filter(Question.id == question_id).first()
        if not db_question:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Question not found"
            )

        update_data = question_data.dict(exclude_unset=True)
        for field, value in update_data.items():
            setattr(db_question, field, value)

        db.commit()
        db.refresh(db_question)
        return db_question

    @staticmethod
    def delete_question(db: Session, question_id: int) -> bool:
        """Delete a question"""
        db_question = db.query(Question).filter(Question.id == question_id).first()
        if not db_question:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Question not found"
            )

        db.delete(db_question)
        db.commit()
        return True

    # Survey Instance operations
    @staticmethod
    def create_instance(
        db: Session,
        instance_data: SurveyInstanceCreate,
        initiator_id: int
    ) -> SurveyInstance:
        """Create a new survey instance"""
        # Verify template exists and is active
        template = db.query(SurveyTemplate).filter(
            SurveyTemplate.id == instance_data.template_id
        ).first()
        if not template:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Template not found"
            )
        if template.status != TemplateStatus.ACTIVE:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot create instance from inactive template"
            )

        db_instance = SurveyInstance(
            template_id=instance_data.template_id,
            initiator_user_id=initiator_id,
            approver_user_id=instance_data.approver_user_id,
            metadata=instance_data.metadata,
            status=SurveyStatus.DRAFT
        )
        db.add(db_instance)
        db.commit()
        db.refresh(db_instance)

        # Create audit log
        audit_log = AuditLog(
            instance_id=db_instance.id,
            user_id=initiator_id,
            action="instance_created",
            to_status=SurveyStatus.DRAFT.value,
            details="Survey instance created"
        )
        db.add(audit_log)
        db.commit()

        return db_instance

    @staticmethod
    def get_instance(db: Session, instance_id: int) -> Optional[SurveyInstance]:
        """Get a survey instance by ID"""
        return db.query(SurveyInstance).filter(SurveyInstance.id == instance_id).first()

    @staticmethod
    def get_user_instances(
        db: Session,
        user_id: int,
        as_initiator: bool = True,
        skip: int = 0,
        limit: int = 100
    ) -> List[SurveyInstance]:
        """Get survey instances for a user (as initiator or approver)"""
        if as_initiator:
            return db.query(SurveyInstance).filter(
                SurveyInstance.initiator_user_id == user_id
            ).offset(skip).limit(limit).all()
        else:
            return db.query(SurveyInstance).filter(
                SurveyInstance.approver_user_id == user_id
            ).offset(skip).limit(limit).all()

    @staticmethod
    def update_instance(
        db: Session,
        instance_id: int,
        instance_data: SurveyInstanceUpdate,
        user_id: int
    ) -> SurveyInstance:
        """Update a survey instance"""
        db_instance = db.query(SurveyInstance).filter(
            SurveyInstance.id == instance_id
        ).first()
        if not db_instance:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Instance not found"
            )

        update_data = instance_data.dict(exclude_unset=True)
        old_status = db_instance.status

        for field, value in update_data.items():
            setattr(db_instance, field, value)

        db.commit()
        db.refresh(db_instance)

        # Create audit log if status changed
        if "status" in update_data and update_data["status"] != old_status:
            audit_log = AuditLog(
                instance_id=instance_id,
                user_id=user_id,
                action="status_change",
                from_status=old_status.value,
                to_status=update_data["status"].value,
                details=f"Status changed from {old_status.value} to {update_data['status'].value}"
            )
            db.add(audit_log)
            db.commit()

        return db_instance

    @staticmethod
    def submit_for_review(db: Session, instance_id: int, user_id: int) -> SurveyInstance:
        """Submit survey instance for review"""
        db_instance = db.query(SurveyInstance).filter(
            SurveyInstance.id == instance_id
        ).first()
        if not db_instance:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Instance not found"
            )

        if db_instance.initiator_user_id != user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the initiator can submit for review"
            )

        if not db_instance.approver_user_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Approver must be assigned before submitting"
            )

        old_status = db_instance.status
        db_instance.status = SurveyStatus.UNDER_REVIEW
        db_instance.submitted_for_review_at = datetime.utcnow()
        db.commit()
        db.refresh(db_instance)

        # Create audit log
        audit_log = AuditLog(
            instance_id=instance_id,
            user_id=user_id,
            action="submitted_for_review",
            from_status=old_status.value,
            to_status=SurveyStatus.UNDER_REVIEW.value,
            details="Survey submitted for review"
        )
        db.add(audit_log)
        db.commit()

        return db_instance

    # Response operations
    @staticmethod
    def create_or_update_response(
        db: Session,
        response_data: ResponseCreate,
        user_id: int
    ) -> Response:
        """Create or update a response to a question"""
        # Check if response already exists
        existing_response = db.query(Response).filter(
            Response.instance_id == response_data.instance_id,
            Response.question_id == response_data.question_id
        ).first()

        if existing_response:
            # Update existing response
            existing_response.answer_value = response_data.answer_value
            existing_response.answered_by_user_id = user_id
            db.commit()
            db.refresh(existing_response)
            return existing_response
        else:
            # Create new response
            db_response = Response(
                instance_id=response_data.instance_id,
                question_id=response_data.question_id,
                part=response_data.part,
                answer_value=response_data.answer_value,
                answered_by_user_id=user_id
            )
            db.add(db_response)
            db.commit()
            db.refresh(db_response)
            return db_response

    @staticmethod
    def get_instance_responses(db: Session, instance_id: int) -> List[Response]:
        """Get all responses for a survey instance"""
        return db.query(Response).filter(Response.instance_id == instance_id).all()

    @staticmethod
    def calculate_progress(db: Session, instance_id: int) -> float:
        """Calculate completion progress for a survey instance"""
        instance = db.query(SurveyInstance).filter(SurveyInstance.id == instance_id).first()
        if not instance:
            return 0.0

        # Get all required questions for Part 1
        part1_questions = db.query(Question).filter(
            Question.template_id == instance.template_id,
            Question.part == 1,
            Question.required == True
        ).all()

        if not part1_questions:
            return 0.0

        # Count answered questions
        answered = db.query(Response).filter(
            Response.instance_id == instance_id,
            Response.part == 1,
            Response.question_id.in_([q.id for q in part1_questions])
        ).count()

        return (answered / len(part1_questions)) * 100

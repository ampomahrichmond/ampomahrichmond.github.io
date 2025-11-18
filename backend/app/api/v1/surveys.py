"""
Survey API endpoints
"""
from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from typing import List, Optional

from ...database import get_db
from ...schemas.survey import (
    SurveyTemplateCreate, SurveyTemplateUpdate, SurveyTemplateResponse,
    QuestionCreate, QuestionUpdate, QuestionResponse,
    SurveyInstanceCreate, SurveyInstanceUpdate, SurveyInstanceResponse,
    ResponseCreate, ResponseUpdate, ResponseResponse,
    ExcelImportResult
)
from ...models.user import User
from ...models.survey import TemplateStatus, SurveyStatus
from ...services.survey_service import SurveyService
from ...services.excel_service import ExcelService
from ...services.email_service import EmailService
from ...core.security import get_current_user, require_admin

router = APIRouter()


# ==================== Survey Templates ====================

@router.post("/templates", response_model=SurveyTemplateResponse, status_code=status.HTTP_201_CREATED)
async def create_template(
    template_data: SurveyTemplateCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin)
):
    """Create a new survey template (admin only)"""
    return SurveyService.create_template(db, template_data)


@router.get("/templates", response_model=List[SurveyTemplateResponse])
async def get_templates(
    skip: int = 0,
    limit: int = 100,
    status_filter: Optional[TemplateStatus] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get all survey templates"""
    return SurveyService.get_templates(db, skip=skip, limit=limit, status=status_filter)


@router.get("/templates/{template_id}", response_model=SurveyTemplateResponse)
async def get_template(
    template_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get survey template by ID"""
    template = SurveyService.get_template(db, template_id)
    if not template:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Template not found"
        )
    return template


@router.put("/templates/{template_id}", response_model=SurveyTemplateResponse)
async def update_template(
    template_id: int,
    template_data: SurveyTemplateUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin)
):
    """Update survey template (admin only)"""
    return SurveyService.update_template(db, template_id, template_data)


# ==================== Questions ====================

@router.post("/questions", response_model=QuestionResponse, status_code=status.HTTP_201_CREATED)
async def create_question(
    question_data: QuestionCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin)
):
    """Create a new question (admin only)"""
    return SurveyService.create_question(db, question_data)


@router.get("/templates/{template_id}/questions", response_model=List[QuestionResponse])
async def get_template_questions(
    template_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get all questions for a template"""
    return SurveyService.get_questions_by_template(db, template_id)


@router.put("/questions/{question_id}", response_model=QuestionResponse)
async def update_question(
    question_id: int,
    question_data: QuestionUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin)
):
    """Update a question (admin only)"""
    return SurveyService.update_question(db, question_id, question_data)


@router.delete("/questions/{question_id}")
async def delete_question(
    question_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin)
):
    """Delete a question (admin only)"""
    SurveyService.delete_question(db, question_id)
    return {"message": "Question deleted successfully"}


# ==================== Excel Import ====================

@router.post("/templates/{template_id}/import-excel", response_model=ExcelImportResult)
async def import_questions_from_excel(
    template_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin)
):
    """Import questions from Excel file (admin only)"""
    if not file.filename.endswith(('.xlsx', '.xls')):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File must be an Excel file (.xlsx or .xls)"
        )

    return await ExcelService.import_questions_from_excel(db, file, template_id)


@router.get("/excel-template")
async def download_excel_template(
    current_user: User = Depends(get_current_user)
):
    """Download Excel template for question import"""
    excel_file = ExcelService.generate_excel_template()

    return StreamingResponse(
        excel_file,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=question_import_template.xlsx"}
    )


# ==================== Survey Instances ====================

@router.post("/instances", response_model=SurveyInstanceResponse, status_code=status.HTTP_201_CREATED)
async def create_instance(
    instance_data: SurveyInstanceCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Create a new survey instance"""
    return SurveyService.create_instance(db, instance_data, current_user.id)


@router.get("/instances/my-surveys", response_model=List[SurveyInstanceResponse])
async def get_my_surveys(
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get surveys initiated by current user"""
    return SurveyService.get_user_instances(db, current_user.id, as_initiator=True, skip=skip, limit=limit)


@router.get("/instances/my-approvals", response_model=List[SurveyInstanceResponse])
async def get_my_approvals(
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get surveys assigned to current user for approval"""
    return SurveyService.get_user_instances(db, current_user.id, as_initiator=False, skip=skip, limit=limit)


@router.get("/instances/{instance_id}", response_model=SurveyInstanceResponse)
async def get_instance(
    instance_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get survey instance by ID"""
    instance = SurveyService.get_instance(db, instance_id)
    if not instance:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Survey instance not found"
        )

    # Check access permissions
    if (instance.initiator_user_id != current_user.id and
        instance.approver_user_id != current_user.id and
        current_user.role.value != "admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You don't have access to this survey"
        )

    return instance


@router.put("/instances/{instance_id}", response_model=SurveyInstanceResponse)
async def update_instance(
    instance_id: int,
    instance_data: SurveyInstanceUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Update survey instance"""
    instance = SurveyService.get_instance(db, instance_id)
    if not instance:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Survey instance not found"
        )

    # Check permissions
    if instance.initiator_user_id != current_user.id and current_user.role.value != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the initiator or admin can update this survey"
        )

    return SurveyService.update_instance(db, instance_id, instance_data, current_user.id)


@router.post("/instances/{instance_id}/submit", response_model=SurveyInstanceResponse)
async def submit_for_review(
    instance_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Submit survey for review"""
    instance = SurveyService.submit_for_review(db, instance_id, current_user.id)

    # Send email notification to approver
    if instance.approver:
        await EmailService.send_survey_submitted_notification(db, instance, instance.approver)

    return instance


@router.post("/instances/{instance_id}/approve", response_model=SurveyInstanceResponse)
async def approve_survey(
    instance_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Approve a survey"""
    instance = SurveyService.get_instance(db, instance_id)
    if not instance:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Survey instance not found"
        )

    if instance.approver_user_id != current_user.id and current_user.role.value != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the assigned approver can approve this survey"
        )

    # Update status to approved
    from ...schemas.survey import SurveyInstanceUpdate
    update_data = SurveyInstanceUpdate(status=SurveyStatus.APPROVED)
    instance = SurveyService.update_instance(db, instance_id, update_data, current_user.id)

    # Update approved timestamp
    from datetime import datetime
    instance.approved_at = datetime.utcnow()
    db.commit()
    db.refresh(instance)

    # Send email notification
    await EmailService.send_survey_approved_notification(db, instance)

    return instance


@router.post("/instances/{instance_id}/reject")
async def reject_survey(
    instance_id: int,
    reason: str = "",
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Reject a survey"""
    instance = SurveyService.get_instance(db, instance_id)
    if not instance:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Survey instance not found"
        )

    if instance.approver_user_id != current_user.id and current_user.role.value != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the assigned approver can reject this survey"
        )

    # Update status to rejected
    from ...schemas.survey import SurveyInstanceUpdate
    from datetime import datetime
    update_data = SurveyInstanceUpdate(status=SurveyStatus.REJECTED)
    instance = SurveyService.update_instance(db, instance_id, update_data, current_user.id)

    instance.rejected_at = datetime.utcnow()
    db.commit()
    db.refresh(instance)

    # Send email notification
    await EmailService.send_survey_rejected_notification(db, instance, reason)

    return {"message": "Survey rejected", "instance": instance}


@router.post("/instances/{instance_id}/request-changes")
async def request_changes(
    instance_id: int,
    comment: str = "",
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Request changes to a survey"""
    instance = SurveyService.get_instance(db, instance_id)
    if not instance:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Survey instance not found"
        )

    if instance.approver_user_id != current_user.id and current_user.role.value != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the assigned approver can request changes"
        )

    # Update status to needs changes
    from ...schemas.survey import SurveyInstanceUpdate
    update_data = SurveyInstanceUpdate(status=SurveyStatus.NEEDS_CHANGES)
    instance = SurveyService.update_instance(db, instance_id, update_data, current_user.id)

    # Send email notification
    await EmailService.send_survey_needs_changes_notification(db, instance, comment)

    return {"message": "Changes requested", "instance": instance}


# ==================== Responses ====================

@router.post("/responses", response_model=ResponseResponse, status_code=status.HTTP_201_CREATED)
async def create_or_update_response(
    response_data: ResponseCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Create or update a response to a question"""
    # Verify user has access to this survey instance
    instance = SurveyService.get_instance(db, response_data.instance_id)
    if not instance:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Survey instance not found"
        )

    # Check if user can respond (initiator for Part 1, approver for Part 2)
    if response_data.part == 1 and instance.initiator_user_id != current_user.id:
        if current_user.role.value != "admin":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the initiator can answer Part 1 questions"
            )
    elif response_data.part == 2 and instance.approver_user_id != current_user.id:
        if current_user.role.value != "admin":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the approver can answer Part 2 questions"
            )

    return SurveyService.create_or_update_response(db, response_data, current_user.id)


@router.get("/instances/{instance_id}/responses", response_model=List[ResponseResponse])
async def get_instance_responses(
    instance_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get all responses for a survey instance"""
    instance = SurveyService.get_instance(db, instance_id)
    if not instance:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Survey instance not found"
        )

    # Check access
    if (instance.initiator_user_id != current_user.id and
        instance.approver_user_id != current_user.id and
        current_user.role.value != "admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You don't have access to these responses"
        )

    return SurveyService.get_instance_responses(db, instance_id)


@router.get("/instances/{instance_id}/progress")
async def get_survey_progress(
    instance_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get completion progress for a survey instance"""
    instance = SurveyService.get_instance(db, instance_id)
    if not instance:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Survey instance not found"
        )

    progress = SurveyService.calculate_progress(db, instance_id)
    return {"instance_id": instance_id, "progress_percentage": progress}

"""
Analytics API endpoints
"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from sqlalchemy import func, and_
from typing import Optional
from datetime import datetime, timedelta

from ...database import get_db
from ...models.survey import SurveyInstance, SurveyStatus, SurveyTemplate
from ...models.user import User, Role
from ...models.audit import AuditLog
from ...core.security import get_current_user

router = APIRouter()


@router.get("/dashboard")
async def get_dashboard_stats(
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    template_id: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get dashboard statistics"""

    # Build base query
    query = db.query(SurveyInstance)

    # Apply filters
    filters = []
    if start_date:
        filters.append(SurveyInstance.created_at >= start_date)
    if end_date:
        filters.append(SurveyInstance.created_at <= end_date)
    if template_id:
        filters.append(SurveyInstance.template_id == template_id)

    if filters:
        query = query.filter(and_(*filters))

    # Count by status
    total_surveys = query.count()
    completed_surveys = query.filter(SurveyInstance.status == SurveyStatus.APPROVED).count()
    rejected_surveys = query.filter(SurveyInstance.status == SurveyStatus.REJECTED).count()
    needs_changes_surveys = query.filter(SurveyInstance.status == SurveyStatus.NEEDS_CHANGES).count()
    in_progress_surveys = query.filter(
        SurveyInstance.status.in_([SurveyStatus.DRAFT, SurveyStatus.IN_PROGRESS])
    ).count()
    under_review_surveys = query.filter(SurveyInstance.status == SurveyStatus.UNDER_REVIEW).count()

    # Calculate completion rate
    completion_rate = (completed_surveys / total_surveys * 100) if total_surveys > 0 else 0

    # Calculate average time to complete
    completed_instances = query.filter(
        SurveyInstance.status == SurveyStatus.APPROVED,
        SurveyInstance.approved_at.isnot(None)
    ).all()

    avg_time_to_complete = None
    if completed_instances:
        total_time = sum([
            (instance.approved_at - instance.created_at).total_seconds()
            for instance in completed_instances
        ])
        avg_time_to_complete = total_time / len(completed_instances) / 3600  # Convert to hours

    # Get overdue surveys (under review for more than configured days)
    from ...config import settings
    overdue_date = datetime.utcnow() - timedelta(days=settings.REMINDER_DAYS_UNDER_REVIEW)
    overdue_surveys = query.filter(
        SurveyInstance.status == SurveyStatus.UNDER_REVIEW,
        SurveyInstance.submitted_for_review_at < overdue_date
    ).count()

    return {
        "total_surveys": total_surveys,
        "completed_surveys": completed_surveys,
        "rejected_surveys": rejected_surveys,
        "needs_changes_surveys": needs_changes_surveys,
        "in_progress_surveys": in_progress_surveys,
        "under_review_surveys": under_review_surveys,
        "completion_rate": round(completion_rate, 2),
        "avg_time_to_complete_hours": round(avg_time_to_complete, 2) if avg_time_to_complete else None,
        "overdue_surveys": overdue_surveys
    }


@router.get("/status-breakdown")
async def get_status_breakdown(
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get breakdown of surveys by status"""
    query = db.query(
        SurveyInstance.status,
        func.count(SurveyInstance.id).label('count')
    )

    if start_date:
        query = query.filter(SurveyInstance.created_at >= start_date)
    if end_date:
        query = query.filter(SurveyInstance.created_at <= end_date)

    results = query.group_by(SurveyInstance.status).all()

    return [
        {"status": status.value, "count": count}
        for status, count in results
    ]


@router.get("/template-usage")
async def get_template_usage(
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get usage statistics by template"""
    query = db.query(
        SurveyTemplate.name,
        func.count(SurveyInstance.id).label('count')
    ).join(SurveyInstance)

    if start_date:
        query = query.filter(SurveyInstance.created_at >= start_date)
    if end_date:
        query = query.filter(SurveyInstance.created_at <= end_date)

    results = query.group_by(SurveyTemplate.name).all()

    return [
        {"template_name": name, "usage_count": count}
        for name, count in results
    ]


@router.get("/user-activity")
async def get_user_activity(
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get user activity statistics"""
    # Most active initiators
    initiator_query = db.query(
        User.username,
        User.full_name,
        func.count(SurveyInstance.id).label('count')
    ).join(SurveyInstance, User.id == SurveyInstance.initiator_user_id)

    if start_date:
        initiator_query = initiator_query.filter(SurveyInstance.created_at >= start_date)
    if end_date:
        initiator_query = initiator_query.filter(SurveyInstance.created_at <= end_date)

    top_initiators = initiator_query.group_by(User.id).order_by(func.count(SurveyInstance.id).desc()).limit(10).all()

    # Most active approvers
    approver_query = db.query(
        User.username,
        User.full_name,
        func.count(SurveyInstance.id).label('count')
    ).join(SurveyInstance, User.id == SurveyInstance.approver_user_id)

    if start_date:
        approver_query = approver_query.filter(SurveyInstance.created_at >= start_date)
    if end_date:
        approver_query = approver_query.filter(SurveyInstance.created_at <= end_date)

    top_approvers = approver_query.group_by(User.id).order_by(func.count(SurveyInstance.id).desc()).limit(10).all()

    return {
        "top_initiators": [
            {"username": username, "full_name": full_name, "survey_count": count}
            for username, full_name, count in top_initiators
        ],
        "top_approvers": [
            {"username": username, "full_name": full_name, "survey_count": count}
            for username, full_name, count in top_approvers
        ]
    }


@router.get("/timeline")
async def get_timeline_data(
    days: int = Query(30, ge=1, le=365),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get survey creation timeline for the last N days"""
    start_date = datetime.utcnow() - timedelta(days=days)

    results = db.query(
        func.date(SurveyInstance.created_at).label('date'),
        func.count(SurveyInstance.id).label('count')
    ).filter(
        SurveyInstance.created_at >= start_date
    ).group_by(
        func.date(SurveyInstance.created_at)
    ).order_by('date').all()

    return [
        {"date": str(date), "count": count}
        for date, count in results
    ]


@router.get("/audit-log")
async def get_audit_log(
    instance_id: Optional[int] = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get audit log entries"""
    query = db.query(AuditLog)

    if instance_id:
        query = query.filter(AuditLog.instance_id == instance_id)

    # Check if user is admin or has access to specific survey
    if current_user.role != Role.ADMIN and instance_id:
        instance = db.query(SurveyInstance).filter(SurveyInstance.id == instance_id).first()
        if instance and (instance.initiator_user_id != current_user.id and
                        instance.approver_user_id != current_user.id):
            return []

    logs = query.order_by(AuditLog.timestamp.desc()).offset(skip).limit(limit).all()

    return [
        {
            "id": log.id,
            "instance_id": log.instance_id,
            "user_id": log.user_id,
            "username": log.user.username if log.user else "Unknown",
            "action": log.action,
            "from_status": log.from_status,
            "to_status": log.to_status,
            "details": log.details,
            "timestamp": log.timestamp
        }
        for log in logs
    ]


@router.get("/overdue-surveys")
async def get_overdue_surveys(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get surveys that are overdue for review"""
    from ...config import settings
    overdue_date = datetime.utcnow() - timedelta(days=settings.REMINDER_DAYS_UNDER_REVIEW)

    overdue_surveys = db.query(SurveyInstance).filter(
        SurveyInstance.status == SurveyStatus.UNDER_REVIEW,
        SurveyInstance.submitted_for_review_at < overdue_date
    ).all()

    return [
        {
            "id": survey.id,
            "template_name": survey.template.name,
            "initiator": survey.initiator.username,
            "approver": survey.approver.username if survey.approver else None,
            "submitted_at": survey.submitted_for_review_at,
            "days_pending": (datetime.utcnow() - survey.submitted_for_review_at).days
        }
        for survey in overdue_surveys
    ]

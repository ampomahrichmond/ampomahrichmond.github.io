"""
Email service for sending notifications
"""
from sqlalchemy.orm import Session
from typing import Dict, Any, Optional
import aiosmtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from jinja2 import Template

from ..config import settings
from ..models.email import EmailTemplate
from ..models.user import User
from ..models.survey import SurveyInstance


class EmailService:
    """Service class for email operations"""

    @staticmethod
    async def send_email(
        to_email: str,
        subject: str,
        body_html: str,
        body_text: Optional[str] = None
    ) -> bool:
        """Send an email"""
        try:
            # Create message
            message = MIMEMultipart("alternative")
            message["From"] = f"{settings.SMTP_FROM_NAME} <{settings.SMTP_FROM_EMAIL}>"
            message["To"] = to_email
            message["Subject"] = subject

            # Attach text version
            if body_text:
                part1 = MIMEText(body_text, "plain")
                message.attach(part1)

            # Attach HTML version
            part2 = MIMEText(body_html, "html")
            message.attach(part2)

            # Send email
            if settings.SMTP_HOST and settings.SMTP_PORT:
                await aiosmtplib.send(
                    message,
                    hostname=settings.SMTP_HOST,
                    port=settings.SMTP_PORT,
                    username=settings.SMTP_USER,
                    password=settings.SMTP_PASSWORD,
                    use_tls=True if settings.SMTP_PORT == 587 else False
                )
                return True
            else:
                # If SMTP not configured, just log (for development)
                print(f"[EMAIL] To: {to_email}, Subject: {subject}")
                print(f"[EMAIL] Body: {body_text or body_html[:100]}...")
                return True

        except Exception as e:
            print(f"Error sending email: {str(e)}")
            return False

    @staticmethod
    async def send_template_email(
        db: Session,
        event_type: str,
        to_email: str,
        context: Dict[str, Any]
    ) -> bool:
        """Send an email using a template"""
        # Get the email template
        template = db.query(EmailTemplate).filter(
            EmailTemplate.event_type == event_type,
            EmailTemplate.is_active == True,
            EmailTemplate.is_approved == True
        ).first()

        if not template:
            print(f"No approved template found for event type: {event_type}")
            return False

        # Render subject and body with context
        subject = Template(template.subject).render(**context)
        body_html = Template(template.body_html).render(**context)
        body_text = Template(template.body_text).render(**context) if template.body_text else None

        # Send email
        return await EmailService.send_email(to_email, subject, body_html, body_text)

    @staticmethod
    async def send_survey_submitted_notification(
        db: Session,
        instance: SurveyInstance,
        approver: User
    ) -> bool:
        """Send notification when survey is submitted for review"""
        context = {
            "approver_name": approver.full_name or approver.username,
            "survey_name": instance.template.name,
            "initiator_name": instance.initiator.full_name or instance.initiator.username,
            "survey_id": instance.id,
            "review_link": f"{settings.FRONTEND_URL}/surveys/{instance.id}/review"
        }

        return await EmailService.send_template_email(
            db,
            "survey_submitted",
            approver.email,
            context
        )

    @staticmethod
    async def send_survey_approved_notification(
        db: Session,
        instance: SurveyInstance
    ) -> bool:
        """Send notification when survey is approved"""
        context = {
            "initiator_name": instance.initiator.full_name or instance.initiator.username,
            "survey_name": instance.template.name,
            "approver_name": instance.approver.full_name or instance.approver.username if instance.approver else "Unknown",
            "survey_id": instance.id,
            "survey_link": f"{settings.FRONTEND_URL}/surveys/{instance.id}"
        }

        return await EmailService.send_template_email(
            db,
            "survey_approved",
            instance.initiator.email,
            context
        )

    @staticmethod
    async def send_survey_rejected_notification(
        db: Session,
        instance: SurveyInstance,
        reason: Optional[str] = None
    ) -> bool:
        """Send notification when survey is rejected"""
        context = {
            "initiator_name": instance.initiator.full_name or instance.initiator.username,
            "survey_name": instance.template.name,
            "approver_name": instance.approver.full_name or instance.approver.username if instance.approver else "Unknown",
            "survey_id": instance.id,
            "reason": reason or "No reason provided",
            "survey_link": f"{settings.FRONTEND_URL}/surveys/{instance.id}"
        }

        return await EmailService.send_template_email(
            db,
            "survey_rejected",
            instance.initiator.email,
            context
        )

    @staticmethod
    async def send_survey_needs_changes_notification(
        db: Session,
        instance: SurveyInstance,
        comment: Optional[str] = None
    ) -> bool:
        """Send notification when survey needs changes"""
        context = {
            "initiator_name": instance.initiator.full_name or instance.initiator.username,
            "survey_name": instance.template.name,
            "approver_name": instance.approver.full_name or instance.approver.username if instance.approver else "Unknown",
            "survey_id": instance.id,
            "comment": comment or "No comment provided",
            "survey_link": f"{settings.FRONTEND_URL}/surveys/{instance.id}/edit"
        }

        return await EmailService.send_template_email(
            db,
            "survey_needs_changes",
            instance.initiator.email,
            context
        )

    @staticmethod
    def create_default_templates(db: Session) -> None:
        """Create default email templates"""
        default_templates = [
            {
                "name": "Survey Submitted for Review",
                "event_type": "survey_submitted",
                "subject": "[Action Required] Survey ready for your review - {{ survey_name }}",
                "body_html": """
                    <html>
                    <body>
                        <h2>Survey Review Required</h2>
                        <p>Hello {{ approver_name }},</p>
                        <p>A survey has been submitted for your review:</p>
                        <ul>
                            <li><strong>Survey:</strong> {{ survey_name }}</li>
                            <li><strong>Submitted by:</strong> {{ initiator_name }}</li>
                            <li><strong>Survey ID:</strong> {{ survey_id }}</li>
                        </ul>
                        <p>
                            <a href="{{ review_link }}" style="background-color: #4CAF50; color: white; padding: 10px 20px; text-decoration: none; border-radius: 5px;">
                                Review Survey
                            </a>
                        </p>
                        <p>Thank you,<br>Survey Workflow System</p>
                    </body>
                    </html>
                """,
                "body_text": "Hello {{ approver_name }},\n\nA survey '{{ survey_name }}' has been submitted for your review by {{ initiator_name }}.\n\nPlease review at: {{ review_link }}\n\nThank you,\nSurvey Workflow System",
                "is_approved": True
            },
            {
                "name": "Survey Approved",
                "event_type": "survey_approved",
                "subject": "Survey Approved - {{ survey_name }}",
                "body_html": """
                    <html>
                    <body>
                        <h2>Survey Approved</h2>
                        <p>Hello {{ initiator_name }},</p>
                        <p>Your survey has been approved!</p>
                        <ul>
                            <li><strong>Survey:</strong> {{ survey_name }}</li>
                            <li><strong>Approved by:</strong> {{ approver_name }}</li>
                            <li><strong>Survey ID:</strong> {{ survey_id }}</li>
                        </ul>
                        <p>
                            <a href="{{ survey_link }}" style="background-color: #2196F3; color: white; padding: 10px 20px; text-decoration: none; border-radius: 5px;">
                                View Survey
                            </a>
                        </p>
                        <p>Thank you,<br>Survey Workflow System</p>
                    </body>
                    </html>
                """,
                "body_text": "Hello {{ initiator_name }},\n\nYour survey '{{ survey_name }}' has been approved by {{ approver_name }}.\n\nView at: {{ survey_link }}\n\nThank you,\nSurvey Workflow System",
                "is_approved": True
            },
            {
                "name": "Survey Rejected",
                "event_type": "survey_rejected",
                "subject": "Survey Rejected - {{ survey_name }}",
                "body_html": """
                    <html>
                    <body>
                        <h2>Survey Rejected</h2>
                        <p>Hello {{ initiator_name }},</p>
                        <p>Your survey has been rejected.</p>
                        <ul>
                            <li><strong>Survey:</strong> {{ survey_name }}</li>
                            <li><strong>Rejected by:</strong> {{ approver_name }}</li>
                            <li><strong>Reason:</strong> {{ reason }}</li>
                        </ul>
                        <p>
                            <a href="{{ survey_link }}" style="background-color: #f44336; color: white; padding: 10px 20px; text-decoration: none; border-radius: 5px;">
                                View Survey
                            </a>
                        </p>
                        <p>Thank you,<br>Survey Workflow System</p>
                    </body>
                    </html>
                """,
                "body_text": "Hello {{ initiator_name }},\n\nYour survey '{{ survey_name }}' has been rejected by {{ approver_name }}.\n\nReason: {{ reason }}\n\nView at: {{ survey_link }}\n\nThank you,\nSurvey Workflow System",
                "is_approved": True
            },
            {
                "name": "Survey Needs Changes",
                "event_type": "survey_needs_changes",
                "subject": "Survey Needs Changes - {{ survey_name }}",
                "body_html": """
                    <html>
                    <body>
                        <h2>Survey Needs Changes</h2>
                        <p>Hello {{ initiator_name }},</p>
                        <p>Your survey requires changes before it can be approved.</p>
                        <ul>
                            <li><strong>Survey:</strong> {{ survey_name }}</li>
                            <li><strong>Reviewed by:</strong> {{ approver_name }}</li>
                            <li><strong>Comment:</strong> {{ comment }}</li>
                        </ul>
                        <p>
                            <a href="{{ survey_link }}" style="background-color: #FF9800; color: white; padding: 10px 20px; text-decoration: none; border-radius: 5px;">
                                Edit Survey
                            </a>
                        </p>
                        <p>Thank you,<br>Survey Workflow System</p>
                    </body>
                    </html>
                """,
                "body_text": "Hello {{ initiator_name }},\n\nYour survey '{{ survey_name }}' needs changes. Comment from {{ approver_name }}: {{ comment }}\n\nEdit at: {{ survey_link }}\n\nThank you,\nSurvey Workflow System",
                "is_approved": True
            }
        ]

        for template_data in default_templates:
            existing = db.query(EmailTemplate).filter(
                EmailTemplate.event_type == template_data["event_type"]
            ).first()
            if not existing:
                template = EmailTemplate(**template_data)
                db.add(template)

        db.commit()

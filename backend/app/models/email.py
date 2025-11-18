"""
Email template model
"""
from sqlalchemy import Column, Integer, String, Text, Boolean, DateTime
from sqlalchemy.sql import func
from ..database import Base


class EmailTemplate(Base):
    """Email template model for configurable notifications"""
    __tablename__ = "email_templates"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, nullable=False, index=True)
    event_type = Column(String, nullable=False, index=True)  # e.g., "survey_submitted", "survey_approved"
    subject = Column(String, nullable=False)
    body_html = Column(Text, nullable=False)
    body_text = Column(Text)  # Plain text version
    is_active = Column(Boolean, default=True)
    is_approved = Column(Boolean, default=False)  # Admin approval flag
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    def __repr__(self):
        return f"<EmailTemplate(id={self.id}, name='{self.name}', event_type='{self.event_type}')>"

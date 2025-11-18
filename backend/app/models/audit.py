"""
Audit log model
"""
from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from ..database import Base


class AuditLog(Base):
    """Audit log model for tracking important actions"""
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    instance_id = Column(Integer, ForeignKey("survey_instances.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    action = Column(String, nullable=False)  # e.g., "status_change", "response_updated"
    from_status = Column(String)  # For status changes
    to_status = Column(String)  # For status changes
    details = Column(Text)  # Additional details or comments
    timestamp = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    survey_instance = relationship("SurveyInstance", back_populates="audit_logs")
    user = relationship("User", back_populates="audit_logs")

    def __repr__(self):
        return f"<AuditLog(id={self.id}, action='{self.action}', timestamp={self.timestamp})>"



from sqlalchemy import (
    Column,
    Integer,
    String,
    Float,
    ForeignKey,
    DateTime
)
from sqlalchemy.orm import relationship
from datetime import datetime

from backend.database import Base


# ==========================================
# 1. USER TABLE
# ==========================================

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    email = Column(String(150), unique=True, index=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(20), default="user", nullable=False)
    is_active = Column(Integer, default=1, nullable=False)

    tickets = relationship(
        "Ticket",
        back_populates="user",
        cascade="all, delete-orphan"
    )

    predictions = relationship(
        "Prediction",
        back_populates="user",
        cascade="all, delete-orphan"
    )


# ==========================================
# 2. TICKET TABLE
# ==========================================

class Ticket(Base):
    __tablename__ = "tickets"

    id = Column(Integer, primary_key=True, index=True)
    ticket_id = Column(String(50), unique=True, index=True, nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)

    created_date = Column(String(30))
    created_hour = Column(Integer)
    created_day_of_week = Column(String(20))
    created_during_business_hours = Column(String(10))

    ticket_type = Column(String(100))
    ticket_category = Column(String(100))
    affected_system = Column(String(150))
    priority = Column(String(30))

    sla_resolution_target_hrs = Column(Float)
    impact_level = Column(String(50))
    affected_users_count = Column(Integer)

    requestor_department = Column(String(100))
    requestor_seniority = Column(String(100))

    vip_flag = Column(String(10))
    is_regulatory_compliance_related = Column(String(10))

    description = Column(String(2000), nullable=True)
    description_word_count = Column(Integer)
    attachments_count = Column(Integer)

    requires_vendor_involvement = Column(String(10))
    requires_change_approval = Column(String(10))

    resolution_team_region = Column(String(100))
    known_issue_flag = Column(String(10))

    agent_queue_depth_at_creation = Column(Integer)

    change_freeze_period = Column(String(10))
    holiday_week_flag = Column(String(10))

    related_incident_count = Column(Integer)

    status = Column(String(30), default="Open")
    assigned_to = Column(String(150), nullable=True)

    user = relationship("User", back_populates="tickets")


# ==========================================
# 3. PREDICTION TABLE
# ==========================================

class Prediction(Base):
    __tablename__ = "predictions"

    id = Column(Integer, primary_key=True, index=True)

    prediction_id = Column(
        String(50),
        unique=True,
        index=True,
        nullable=False
    )

    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)

    breach_probability = Column(Float)
    risk_level = Column(String(20))
    recommended_solution = Column(String(200))

    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="predictions")


# ==========================================
# 4. ADMIN ALARM TABLE
# ==========================================

class Alarm(Base):
    __tablename__ = "alarms"

    id = Column(Integer, primary_key=True, index=True)

    alarm_id = Column(
        String(50),
        unique=True,
        index=True,
        nullable=False
    )

    title = Column(String(200), nullable=False)
    message = Column(String(1000), nullable=False)

    alarm_type = Column(String(50), nullable=False)

    ticket_id = Column(String(50), nullable=True)

    is_read = Column(Integer, default=0, nullable=False)

    created_at = Column(DateTime, default=datetime.utcnow)

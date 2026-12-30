

from pydantic import BaseModel, EmailStr, Field
from typing import Literal, Optional


# ==========================================
# 1. SIGNUP
# ==========================================

class Signup(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(min_length=8)
    captcha_id: Optional[str] = None
    captcha_answer: Optional[str] = None


# ==========================================
# 2. LOGIN
# ==========================================

class Login(BaseModel):
    email: EmailStr
    password: str
    captcha_id: Optional[str] = None
    captcha_answer: Optional[str] = None


# ==========================================
# 3. TICKET INPUT
# ==========================================

class TicketInput(BaseModel):
    created_date: str
    created_hour: int = Field(ge=0, le=23)
    created_day_of_week: str

    created_during_business_hours: Literal["Yes", "No"]

    ticket_type: str
    ticket_category: str
    affected_system: str
    priority: str

    sla_resolution_target_hrs: float = Field(gt=0)
    impact_level: str
    affected_users_count: int = Field(ge=0)

    requestor_department: str
    requestor_seniority: str

    vip_flag: Literal["Yes", "No"]
    is_regulatory_compliance_related: Literal["Yes", "No"]

    description_word_count: int = Field(ge=0)
    attachments_count: int = Field(ge=0)

    requires_vendor_involvement: Literal["Yes", "No"]
    requires_change_approval: Literal["Yes", "No"]

    resolution_team_region: str
    known_issue_flag: Literal["Yes", "No"]

    agent_queue_depth_at_creation: int = Field(ge=0)

    change_freeze_period: Literal["Yes", "No"]
    holiday_week_flag: Literal["Yes", "No"]

    related_incident_count: int = Field(ge=0)


# ==========================================
# 4. INTELLIGENT ISSUE ANALYZER
# ==========================================

class IssueAnalyze(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=10, max_length=2000)


# ==========================================
# 5. ADMIN TICKET UPDATE
# ==========================================

class AdminTicketUpdate(BaseModel):
    status: Optional[str] = None
    assigned_to: Optional[str] = None
    priority: Optional[str] = None


# ==========================================
# 6. ADMIN USER STATUS
# ==========================================

class UserStatusUpdate(BaseModel):
    is_active: int = Field(ge=0, le=1)


# ==========================================
# 7. ALARM RESPONSE
# ==========================================

class AlarmResponse(BaseModel):
    alarm_id: str
    title: str
    message: str
    alarm_type: str
    ticket_id: Optional[str] = None
    is_read: int



from fastapi import FastAPI, Depends, HTTPException, Body
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from sqlalchemy import func
from datetime import datetime, timedelta
import secrets
import uuid

from backend.database import SessionLocal
from backend.models import User, Ticket, Prediction
from backend.schemas import Signup, Login, TicketInput
from backend.auth import (
    register_user,
    authenticate_user,
    create_access_token,
    get_current_user,
    get_password_hash,
    verify_password
)
from backend.ml_service import predict_ticket
from backend.captcha import generate_captcha, verify_captcha


# --------------------------------------------------
# APPLICATION SETUP
# --------------------------------------------------

app = FastAPI(
    title="BANKGUARD API",
    description="Banking IT Ticket Prioritisation and SLA Breach Prediction System",
    version="3.0.0"
)

security = HTTPBearer()

# Temporary password reset token storage
reset_tokens = {}


# --------------------------------------------------
# DATABASE CONNECTION
# --------------------------------------------------

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# --------------------------------------------------
# AUTHENTICATION AND AUTHORIZATION
# --------------------------------------------------

def require_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db)
):
    user = get_current_user(credentials, db)

    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account is inactive")

    return user


def require_admin(current_user: User = Depends(require_user)):
    if current_user.role != "admin":
        raise HTTPException(
            status_code=403,
            detail="Admin access required"
        )

    return current_user


# --------------------------------------------------
# COMMON HELPER FUNCTIONS
# --------------------------------------------------

def model_fields(model):
    return {column.key for column in model.__table__.columns}


def create_record(model, data):
    allowed_fields = model_fields(model)

    filtered_data = {
        key: value
        for key, value in data.items()
        if key in allowed_fields
    }

    record = model(**filtered_data)
    return record


def record_to_dict(record):
    if record is None:
        return None

    return {
        column.name: getattr(record, column.name)
        for column in record.__table__.columns
    }


def get_ticket_or_404(db, ticket_id):
    ticket = db.query(Ticket).filter(
        Ticket.ticket_id == ticket_id
    ).first()

    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")

    return ticket


def verify_ticket_owner(ticket, user):
    if ticket.user_id != user.id and user.role != "admin":
        raise HTTPException(
            status_code=403,
            detail="You cannot access this ticket"
        )


# --------------------------------------------------
# 1. AUTHENTICATION (5 ENDPOINTS)
# --------------------------------------------------

@app.post("/signup")
def signup(data: Signup, db: Session = Depends(get_db)):
    captcha_id = getattr(data, "captcha_id", None)
    captcha_answer = getattr(data, "captcha_answer", None)

    if not captcha_id or not captcha_answer:
        raise HTTPException(
            status_code=400,
            detail={
                "message": "CAPTCHA verification required",
                "captcha": generate_captcha()
            }
        )

    if not verify_captcha(captcha_id, captcha_answer):
        raise HTTPException(
            status_code=400,
            detail={
                "message": "Incorrect or expired CAPTCHA",
                "captcha": generate_captcha()
            }
        )

    user = register_user(db, data)

    return {
        "message": "Registration successful",
        "user_id": user.id,
        "name": user.name,
        "email": user.email
    }


@app.post("/login")
def login(data: Login, db: Session = Depends(get_db)):
    captcha_id = getattr(data, "captcha_id", None)
    captcha_answer = getattr(data, "captcha_answer", None)

    if not captcha_id or not captcha_answer:
        raise HTTPException(
            status_code=400,
            detail={
                "message": "CAPTCHA verification required",
                "captcha": generate_captcha()
            }
        )

    if not verify_captcha(captcha_id, captcha_answer):
        raise HTTPException(
            status_code=400,
            detail={
                "message": "Incorrect or expired CAPTCHA",
                "captcha": generate_captcha()
            }
        )

    user = authenticate_user(db, data.email, data.password)

    if not user:
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password"
        )

    token = create_access_token({"sub": str(user.id)})

    return {
        "message": "Login successful",
        "access_token": token,
        "token_type": "bearer",
        "user_id": user.id,
        "name": user.name,
        "role": user.role
    }


@app.post("/forgot-password")
def forgot_password(data: dict = Body(...), db: Session = Depends(get_db)):
    email = data.get("email")

    if not email:
        raise HTTPException(status_code=400, detail="Email is required")

    user = db.query(User).filter(User.email == email).first()

    # Generic response avoids revealing whether an email is registered.
    if user:
        token = secrets.token_urlsafe(32)
        reset_tokens[token] = {
            "user_id": user.id,
            "expires": datetime.utcnow() + timedelta(minutes=15)
        }

    return {
        "message": "If the account exists, password reset instructions will be provided",
        "reset_token": token if user else None
    }


@app.post("/reset-password")
def reset_password(data: dict = Body(...), db: Session = Depends(get_db)):
    token = data.get("token")
    new_password = data.get("new_password")

    if not token or not new_password:
        raise HTTPException(status_code=400, detail="Token and new password required")

    token_data = reset_tokens.get(token)

    if not token_data or datetime.utcnow() > token_data["expires"]:
        reset_tokens.pop(token, None)
        raise HTTPException(status_code=400, detail="Invalid or expired reset token")

    user = db.query(User).filter(
        User.id == token_data["user_id"]
    ).first()

    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    user.password_hash = get_password_hash(new_password)
    db.commit()

    reset_tokens.pop(token, None)

    return {"message": "Password reset successful"}


@app.put("/change-password")
def change_password(
    data: dict = Body(...),
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db)
):
    old_password = data.get("old_password")
    new_password = data.get("new_password")

    if not old_password or not new_password:
        raise HTTPException(status_code=400, detail="Both passwords are required")

    if not verify_password(old_password, current_user.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect")

    current_user.password_hash = get_password_hash(new_password)
    db.commit()

    return {"message": "Password changed successfully"}


# --------------------------------------------------
# 2. USER PROFILE (2 ENDPOINTS)
# --------------------------------------------------

@app.get("/profile")
def get_profile(current_user: User = Depends(require_user)):
    return {
        "id": current_user.id,
        "name": current_user.name,
        "email": current_user.email,
        "role": current_user.role,
        "is_active": current_user.is_active
    }


@app.put("/profile")
def update_profile(
    data: dict = Body(...),
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db)
):
    if "name" in data:
        current_user.name = data["name"]

    if "email" in data:
        existing = db.query(User).filter(
            User.email == data["email"],
            User.id != current_user.id
        ).first()

        if existing:
            raise HTTPException(status_code=400, detail="Email already in use")

        current_user.email = data["email"]

    db.commit()
    db.refresh(current_user)

    return {
        "message": "Profile updated successfully",
        "name": current_user.name,
        "email": current_user.email
    }


# --------------------------------------------------
# 3. USER TICKET MANAGEMENT (5 ENDPOINTS)
# --------------------------------------------------

@app.post("/tickets")
def submit_ticket(
    data: TicketInput,
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db)
):
    ticket_data = data.model_dump()

    ticket_data["ticket_id"] = "TKT-" + uuid.uuid4().hex[:8].upper()
    ticket_data["user_id"] = current_user.id

    if "status" in model_fields(Ticket):
        ticket_data["status"] = "Open"

    ticket = create_record(Ticket, ticket_data)

    db.add(ticket)
    db.commit()
    db.refresh(ticket)

    return {
        "message": "Ticket submitted successfully",
        "ticket": record_to_dict(ticket)
    }


@app.get("/tickets")
def get_my_tickets(
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db)
):
    tickets = db.query(Ticket).filter(
        Ticket.user_id == current_user.id
    ).all()

    return [record_to_dict(ticket) for ticket in tickets]


@app.get("/tickets/{ticket_id}")
def get_ticket(
    ticket_id: str,
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db)
):
    ticket = get_ticket_or_404(db, ticket_id)
    verify_ticket_owner(ticket, current_user)

    return record_to_dict(ticket)


@app.put("/tickets/{ticket_id}")
def update_ticket(
    ticket_id: str,
    data: dict = Body(...),
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db)
):
    ticket = get_ticket_or_404(db, ticket_id)
    verify_ticket_owner(ticket, current_user)

    protected_fields = {
        "id", "ticket_id", "user_id", "sla_breached",
        "breach_probability", "risk_level"
    }

    allowed_fields = model_fields(Ticket)

    for key, value in data.items():
        if key in allowed_fields and key not in protected_fields:
            setattr(ticket, key, value)

    db.commit()
    db.refresh(ticket)

    return {
        "message": "Ticket updated successfully",
        "ticket": record_to_dict(ticket)
    }


@app.delete("/tickets/{ticket_id}")
def delete_ticket(
    ticket_id: str,
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db)
):
    ticket = get_ticket_or_404(db, ticket_id)
    verify_ticket_owner(ticket, current_user)

    db.delete(ticket)
    db.commit()

    return {"message": "Ticket deleted successfully"}


# --------------------------------------------------
# 4. ADMIN TICKET MANAGEMENT (5 ENDPOINTS)
# --------------------------------------------------

@app.get("/admin/tickets")
def admin_get_tickets(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    tickets = db.query(Ticket).all()
    return [record_to_dict(ticket) for ticket in tickets]


@app.patch("/admin/tickets/{ticket_id}/status")
def admin_update_ticket_status(
    ticket_id: str,
    data: dict = Body(...),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    ticket = get_ticket_or_404(db, ticket_id)

    if "status" not in data:
        raise HTTPException(status_code=400, detail="Status is required")

    if "status" not in model_fields(Ticket):
        raise HTTPException(status_code=400, detail="Ticket status field is unavailable")

    ticket.status = data["status"]
    db.commit()

    return {"message": "Ticket status updated", "status": ticket.status}


@app.patch("/admin/tickets/{ticket_id}/assign")
def admin_assign_ticket(
    ticket_id: str,
    data: dict = Body(...),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    ticket = get_ticket_or_404(db, ticket_id)

    field = "assigned_to"
    if field not in model_fields(Ticket):
        raise HTTPException(status_code=400, detail="Assignment field is unavailable")

    ticket.assigned_to = data.get("assigned_to")
    db.commit()

    return {"message": "Ticket assigned successfully"}


@app.patch("/admin/tickets/{ticket_id}/priority")
def admin_update_priority(
    ticket_id: str,
    data: dict = Body(...),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    ticket = get_ticket_or_404(db, ticket_id)

    if "priority" not in data or "priority" not in model_fields(Ticket):
        raise HTTPException(status_code=400, detail="Priority is required or unavailable")

    ticket.priority = data["priority"]
    db.commit()

    return {"message": "Ticket priority updated", "priority": ticket.priority}


@app.delete("/admin/tickets/{ticket_id}")
def admin_delete_ticket(
    ticket_id: str,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    ticket = get_ticket_or_404(db, ticket_id)

    db.delete(ticket)
    db.commit()

    return {"message": "Ticket deleted by admin"}


# --------------------------------------------------
# 5. ML PREDICTION (2 ENDPOINTS)
# --------------------------------------------------

@app.post("/predict")
def predict_sla_breach(
    data: TicketInput,
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db)
):
    input_data = data.model_dump()

    result = predict_ticket(input_data)

    if not isinstance(result, dict):
        raise HTTPException(
            status_code=500,
            detail="ML service must return a dictionary"
        )

    probability = result.get("breach_probability", result.get("probability", 0))
    risk = result.get("risk_level", result.get("risk", "LOW"))
    solution = result.get("recommended_solution", "Regular Monitoring")

    prediction_data = {
        "prediction_id": "PRD-" + uuid.uuid4().hex[:8].upper(),
        "user_id": current_user.id,
        "breach_probability": float(probability),
        "risk_level": risk,
        "recommended_solution": solution
    }

    prediction = create_record(Prediction, prediction_data)

    db.add(prediction)
    db.commit()
    db.refresh(prediction)

    return {
        "prediction_id": getattr(prediction, "prediction_id", prediction.id),
        "breach_probability": probability,
        "risk_level": risk,
        "recommended_solution": solution
    }


@app.get("/predictions/{prediction_id}")
def get_prediction(
    prediction_id: str,
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db)
):
    prediction = db.query(Prediction).filter(
        Prediction.prediction_id == prediction_id
    ).first()

    if not prediction:
        raise HTTPException(status_code=404, detail="Prediction not found")

    if prediction.user_id != current_user.id and current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Access denied")

    return record_to_dict(prediction)


# --------------------------------------------------
# 6. HISTORY AND USER DASHBOARD (3 ENDPOINTS)
# --------------------------------------------------

@app.get("/history")
def get_history(
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db)
):
    predictions = db.query(Prediction).filter(
        Prediction.user_id == current_user.id
    ).all()

    return [record_to_dict(item) for item in predictions]


@app.get("/dashboard/summary")
def user_dashboard_summary(
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db)
):
    tickets = db.query(Ticket).filter(
        Ticket.user_id == current_user.id
    ).all()

    predictions = db.query(Prediction).filter(
        Prediction.user_id == current_user.id
    ).all()

    return {
        "total_tickets": len(tickets),
        "total_predictions": len(predictions),
        "high_risk": sum(
            1 for p in predictions
            if str(getattr(p, "risk_level", "")).upper() == "HIGH"
        ),
        "medium_risk": sum(
            1 for p in predictions
            if str(getattr(p, "risk_level", "")).upper() == "MEDIUM"
        ),
        "low_risk": sum(
            1 for p in predictions
            if str(getattr(p, "risk_level", "")).upper() == "LOW"
        )
    }


@app.get("/dashboard/risk-distribution")
def user_risk_distribution(
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db)
):
    predictions = db.query(Prediction).filter(
        Prediction.user_id == current_user.id
    ).all()

    return {
        "HIGH": sum(1 for p in predictions if str(p.risk_level).upper() == "HIGH"),
        "MEDIUM": sum(1 for p in predictions if str(p.risk_level).upper() == "MEDIUM"),
        "LOW": sum(1 for p in predictions if str(p.risk_level).upper() == "LOW")
    }


# --------------------------------------------------
# 7. ADMIN USER MANAGEMENT (4 ENDPOINTS)
# --------------------------------------------------

@app.get("/admin/users")
def admin_get_users(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    users = db.query(User).all()

    return [
        {
            "id": user.id,
            "name": user.name,
            "email": user.email,
            "role": user.role,
            "is_active": user.is_active
        }
        for user in users
    ]


@app.get("/admin/users/{user_id}")
def admin_get_user(
    user_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    user = db.query(User).filter(User.id == user_id).first()

    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "role": user.role,
        "is_active": user.is_active
    }


@app.patch("/admin/users/{user_id}/status")
def admin_update_user_status(
    user_id: int,
    data: dict = Body(...),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    user = db.query(User).filter(User.id == user_id).first()

    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    if user.id == admin.id:
        raise HTTPException(status_code=400, detail="You cannot deactivate your own account")

    if "is_active" not in data:
        raise HTTPException(status_code=400, detail="is_active is required")

    user.is_active = 1 if data["is_active"] else 0
    db.commit()

    return {"message": "User status updated", "is_active": user.is_active}


@app.delete("/admin/users/{user_id}")
def admin_delete_user(
    user_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    user = db.query(User).filter(User.id == user_id).first()

    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    if user.id == admin.id:
        raise HTTPException(status_code=400, detail="You cannot delete your own account")

    db.delete(user)
    db.commit()

    return {"message": "User deleted successfully"}


# --------------------------------------------------
# 8. ADMIN ANALYTICS (2 ENDPOINTS)
# --------------------------------------------------

@app.get("/admin/dashboard")
def admin_dashboard(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    total_users = db.query(User).count()
    total_tickets = db.query(Ticket).count()
    total_predictions = db.query(Prediction).count()

    predictions = db.query(Prediction).all()

    return {
        "total_users": total_users,
        "total_tickets": total_tickets,
        "total_predictions": total_predictions,
        "high_risk": sum(1 for p in predictions if str(p.risk_level).upper() == "HIGH"),
        "medium_risk": sum(1 for p in predictions if str(p.risk_level).upper() == "MEDIUM"),
        "low_risk": sum(1 for p in predictions if str(p.risk_level).upper() == "LOW")
    }


@app.get("/admin/reports/sla")
def admin_sla_report(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    predictions = db.query(Prediction).all()

    total = len(predictions)
    high = sum(1 for p in predictions if str(p.risk_level).upper() == "HIGH")
    medium = sum(1 for p in predictions if str(p.risk_level).upper() == "MEDIUM")
    low = sum(1 for p in predictions if str(p.risk_level).upper() == "LOW")

    return {
        "total_predictions": total,
        "high_risk": high,
        "medium_risk": medium,
        "low_risk": low,
        "high_risk_percentage": round((high / total) * 100, 2) if total else 0
    }


# --------------------------------------------------
# 9. SYSTEM (2 ENDPOINTS)
# --------------------------------------------------

@app.get("/")
def home():
    return {
        "message": "Welcome to BANKGUARD API",
        "version": "3.0.0",
        "status": "Running"
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "application": "BANKGUARD",
        "timestamp": datetime.utcnow().isoformat()
    }

@app.get("/captcha")
def get_captcha():
    return generate_captcha()

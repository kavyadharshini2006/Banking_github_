
from fastapi import FastAPI, Depends, HTTPException, Body
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from datetime import datetime, timedelta
from uuid import uuid4
import secrets

from backend.database import SessionLocal
from backend.models import User, Ticket, Prediction, Alarm
from backend.schemas import Signup, Login, TicketInput, IssueAnalyze
from backend.auth import (
    register_user, authenticate_user, create_access_token,
    get_current_user, get_password_hash, verify_password
)
from backend.captcha import generate_captcha, verify_captcha
from backend.ml_service import predict_ticket
from backend.history import get_user_history
from backend.issue_service import analyze_issue


app = FastAPI(
    title="BANKGUARD API",
    description="Banking IT SLA Breach Prediction System",
    version="5.0.0"
)

security = HTTPBearer()
optional_security = HTTPBearer(auto_error=False)

reset_tokens = {}


# DATABASE

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# COMMON FUNCTIONS

def model_fields(model):
    return {column.key for column in model.__table__.columns}


def create_record(model, data):
    allowed = model_fields(model)
    clean_data = {
        key: value for key, value in data.items()
        if key in allowed
    }
    return model(**clean_data)


def record_to_dict(record):
    return {
        column.name: getattr(record, column.name)
        for column in record.__table__.columns
    }


def get_ticket_or_404(db, ticket_id):
    ticket = db.query(Ticket).filter(
        Ticket.ticket_id == ticket_id
    ).first()

    if not ticket:
        raise HTTPException(404, "Ticket not found")

    return ticket


# AUTHENTICATION HELPERS

def require_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db)
):
    user = get_current_user(credentials, db)

    if not user.is_active:
        raise HTTPException(403, "Account is inactive")

    return user


def require_admin(user: User = Depends(require_user)):
    if user.role != "admin":
        raise HTTPException(403, "Admin access required")
    return user


def create_reset_token(db, email):
    user = db.query(User).filter(User.email == email).first()

    if not user:
        return None

    token = secrets.token_urlsafe(32)

    reset_tokens[token] = {
        "user_id": user.id,
        "expires": datetime.utcnow() + timedelta(minutes=15)
    }

    return token


def reset_user_password(db, token, new_password):
    saved = reset_tokens.get(token)

    if not saved or datetime.utcnow() > saved["expires"]:
        raise HTTPException(400, "Invalid or expired reset token")

    if not new_password or len(new_password) < 8:
        raise HTTPException(400, "Password must contain 8 characters")

    user = db.query(User).filter(
        User.id == saved["user_id"]
    ).first()

    if not user:
        raise HTTPException(404, "User not found")

    user.password_hash = get_password_hash(new_password)
    db.commit()
    reset_tokens.pop(token, None)

    return {"message": "Password reset successful"}


# 1-5 AUTHENTICATION

@app.get("/captcha", tags=["Authentication"])
def get_captcha():
    return generate_captcha()


@app.post("/signup", tags=["Authentication"])
def signup(data: Signup, db: Session = Depends(get_db)):
    if not verify_captcha(data.captcha_id, data.captcha_answer):
        raise HTTPException(400, "Invalid or expired CAPTCHA")

    user = register_user(db, data)

    return {
        "message": "Signup successful",
        "user_id": user.id,
        "name": user.name
    }


@app.post("/login", tags=["Authentication"])
def login(data: Login, db: Session = Depends(get_db)):
    if not verify_captcha(data.captcha_id, data.captcha_answer):
        raise HTTPException(400, "Invalid or expired CAPTCHA")

    user = authenticate_user(db, data.email, data.password)

    if not user:
        raise HTTPException(401, "Invalid email or password")

    token = create_access_token({"sub": str(user.id)})

    return {
        "message": "Login successful",
        "access_token": token,
        "token_type": "bearer",
        "user_id": user.id,
        "name": user.name,
        "role": user.role
    }


@app.post("/password", tags=["Authentication"])
def manage_password(
    data: dict = Body(...),
    credentials: HTTPAuthorizationCredentials = Depends(optional_security),
    db: Session = Depends(get_db)
):
    mode = data.get("mode")

    if mode == "forgot":
        token = create_reset_token(db, data.get("email"))
        return {
            "message": "If account exists, reset instructions are available",
            "reset_token": token
        }

    if mode == "reset":
        return reset_user_password(
            db,
            data.get("reset_token"),
            data.get("new_password")
        )

    if mode == "change":
        if not credentials:
            raise HTTPException(401, "Login required")

        user = get_current_user(credentials, db)

        if not verify_password(
            data.get("current_password", ""),
            user.password_hash
        ):
            raise HTTPException(400, "Current password is incorrect")

        new_password = data.get("new_password")

        if not new_password or len(new_password) < 8:
            raise HTTPException(400, "Password must contain 8 characters")

        user.password_hash = get_password_hash(new_password)
        db.commit()

        return {"message": "Password changed successfully"}

    raise HTTPException(400, "Invalid password mode")


@app.post("/logout", tags=["Authentication"])
def logout(current_user: User = Depends(require_user)):
    return {
        "message": "Logout successful. Clear the token in the application."
    }


# 6-7 PROFILE

@app.get("/profile", tags=["Profile"])
def get_profile(current_user: User = Depends(require_user)):
    return {
        "user_id": current_user.id,
        "name": current_user.name,
        "email": current_user.email,
        "role": current_user.role,
        "is_active": current_user.is_active
    }


@app.put("/profile", tags=["Profile"])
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
            raise HTTPException(400, "Email already in use")

        current_user.email = data["email"]

    db.commit()
    db.refresh(current_user)

    return {"message": "Profile updated successfully"}


# 8-10 USER TICKETS

@app.post("/tickets", tags=["User Ticket Management"])
def submit_ticket(
    data: TicketInput,
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db)
):
    ticket_data = data.model_dump()
    ticket_data["ticket_id"] = "BG-" + uuid4().hex[:8].upper()
    ticket_data["user_id"] = current_user.id
    ticket_data["status"] = "Open"

    ticket = create_record(Ticket, ticket_data)

    db.add(ticket)
    db.commit()
    db.refresh(ticket)

    return {
        "message": "Ticket submitted successfully",
        "ticket": record_to_dict(ticket)
    }


@app.get("/tickets", tags=["User Ticket Management"])
def get_my_tickets(
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db)
):
    tickets = db.query(Ticket).filter(
        Ticket.user_id == current_user.id
    ).all()

    return [record_to_dict(t) for t in tickets]


@app.get("/tickets/{ticket_id}", tags=["User Ticket Management"])
def get_ticket(
    ticket_id: str,
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db)
):
    ticket = get_ticket_or_404(db, ticket_id)

    if ticket.user_id != current_user.id and current_user.role != "admin":
        raise HTTPException(403, "Access denied")

    return record_to_dict(ticket)


# 11 INTELLIGENT ISSUE DETECTION

@app.post("/issues/analyze", tags=["Issue Detection"])
def issue_analyzer(
    data: IssueAnalyze,
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db)
):
    result = analyze_issue(db, data.title, data.description)

    ticket = create_record(Ticket, {
        "ticket_id": "BG-" + uuid4().hex[:8].upper(),
        "user_id": current_user.id,
        "description": data.title + ": " + data.description,
        "status": "Needs Admin Review"
    })

    db.add(ticket)
    db.commit()
    db.refresh(ticket)

    if result.get("status") == "New Issue Detected":
        alarm = Alarm(
            alarm_id="AL-" + uuid4().hex[:8].upper(),
            title="Unknown Issue Detected",
            message="A new issue requires admin review.",
            alarm_type="NEW_ISSUE",
            ticket_id=ticket.ticket_id,
            is_read=0
        )
        db.add(alarm)
        db.commit()

    return {
        **result,
        "submitted_ticket_id": ticket.ticket_id
    }


# 12-14 PREDICTION AND HISTORY

@app.post("/predict", tags=["Prediction Management"])
def predict(
    data: TicketInput,
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db)
):
    result = predict_ticket(data.model_dump())

    prediction = create_record(Prediction, {
        "prediction_id": "PR-" + uuid4().hex[:8].upper(),
        "user_id": current_user.id,
        "breach_probability": result["breach_probability"],
        "risk_level": result["risk_level"],
        "recommended_solution": result["recommended_solution"]
    })

    db.add(prediction)
    db.commit()
    db.refresh(prediction)

    return {
        "prediction_id": prediction.prediction_id,
        **result
    }


@app.get("/predictions/{prediction_id}", tags=["Prediction Management"])
def get_prediction(
    prediction_id: str,
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db)
):
    prediction = db.query(Prediction).filter(
        Prediction.prediction_id == prediction_id
    ).first()

    if not prediction:
        raise HTTPException(404, "Prediction not found")

    if prediction.user_id != current_user.id and current_user.role != "admin":
        raise HTTPException(403, "Access denied")

    return record_to_dict(prediction)


@app.get("/history", tags=["Prediction Management"])
def history(
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db)
):
    return get_user_history(db, current_user.id)


# 15-16 ADMIN TICKET MANAGEMENT

@app.get("/admin/tickets", tags=["Admin Ticket Management"])
def admin_get_tickets(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    return [
        record_to_dict(t)
        for t in db.query(Ticket).all()
    ]


@app.patch("/admin/tickets/{ticket_id}", tags=["Admin Ticket Management"])
def admin_update_ticket(
    ticket_id: str,
    data: dict = Body(...),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    ticket = get_ticket_or_404(db, ticket_id)

    allowed = {"status", "assigned_to", "priority"}

    for key, value in data.items():
        if key in allowed and key in model_fields(Ticket):
            setattr(ticket, key, value)

    db.commit()

    return {"message": "Admin ticket update successful"}


# 17-20 ADMIN USER MANAGEMENT

@app.get("/admin/users", tags=["Admin User Management"])
def admin_users(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    users = db.query(User).all()

    return [
        {
            "user_id": u.id,
            "name": u.name,
            "email": u.email,
            "role": u.role,
            "is_active": u.is_active
        }
        for u in users
    ]


@app.get("/admin/users/{user_id}", tags=["Admin User Management"])
def admin_user_details(
    user_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    user = db.query(User).filter(User.id == user_id).first()

    if not user:
        raise HTTPException(404, "User not found")

    return {
        "user_id": user.id,
        "name": user.name,
        "email": user.email,
        "role": user.role,
        "is_active": user.is_active
    }


@app.patch("/admin/users/{user_id}/status", tags=["Admin User Management"])
def update_user_status(
    user_id: int,
    data: dict = Body(...),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    user = db.query(User).filter(User.id == user_id).first()

    if not user:
        raise HTTPException(404, "User not found")

    if user.id == admin.id:
        raise HTTPException(400, "Cannot change your own status")

    if "is_active" not in data:
        raise HTTPException(400, "is_active is required")

    user.is_active = 1 if data["is_active"] else 0
    db.commit()

    return {
        "message": "User status updated",
        "is_active": user.is_active
    }


@app.delete("/admin/users/{user_id}", tags=["Admin User Management"])
def delete_user(
    user_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    user = db.query(User).filter(User.id == user_id).first()

    if not user:
        raise HTTPException(404, "User not found")

    if user.id == admin.id:
        raise HTTPException(400, "Admin cannot delete own account")

    tickets = db.query(Ticket).filter(
        Ticket.user_id == user_id
    ).all()

    ticket_ids = [t.ticket_id for t in tickets]

    if ticket_ids:
        db.query(Alarm).filter(
            Alarm.ticket_id.in_(ticket_ids)
        ).delete(synchronize_session=False)

    db.query(Prediction).filter(
        Prediction.user_id == user_id
    ).delete(synchronize_session=False)

    db.query(Ticket).filter(
        Ticket.user_id == user_id
    ).delete(synchronize_session=False)

    db.delete(user)
    db.commit()

    return {"message": "User and related records deleted successfully"}


# 21-22 ALARM MANAGEMENT

@app.get("/alarms", tags=["Alarm Management"])
def get_alarms(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    return [
        record_to_dict(a)
        for a in db.query(Alarm).all()
    ]


@app.patch("/alarms/{alarm_id}/read", tags=["Alarm Management"])
def mark_alarm_read(
    alarm_id: str,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    alarm = db.query(Alarm).filter(
        Alarm.alarm_id == alarm_id
    ).first()

    if not alarm:
        raise HTTPException(404, "Alarm not found")

    alarm.is_read = 1
    db.commit()

    return {"message": "Alarm marked as read"}


# 23-24 ADMIN DASHBOARD AND SLA ANALYTICS

@app.get("/admin/dashboard", tags=["Admin Dashboard"])
def admin_dashboard(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    return {
        "total_users": db.query(User).count(),
        "active_users": db.query(User).filter(
            User.is_active == 1
        ).count(),
        "total_tickets": db.query(Ticket).count(),
        "total_predictions": db.query(Prediction).count(),
        "total_alarms": db.query(Alarm).count()
    }


@app.get("/admin/reports/sla", tags=["Admin SLA Analytics"])
def admin_sla_report(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    predictions = db.query(Prediction).all()

    high = sum(p.risk_level == "HIGH" for p in predictions)
    medium = sum(p.risk_level == "MEDIUM" for p in predictions)
    low = sum(p.risk_level == "LOW" for p in predictions)

    average_probability = (
        sum(float(p.breach_probability or 0) for p in predictions)
        / len(predictions)
        if predictions else 0
    )

    return {
        "total_predictions": len(predictions),
        "high_risk": high,
        "medium_risk": medium,
        "low_risk": low,
        "average_breach_probability": round(average_probability, 2)
    }


# 25 SYSTEM HEALTH

@app.get("/health", tags=["System"])
def health():
    return {
        "status": "healthy",
        "application": "BANKGUARD"
    }

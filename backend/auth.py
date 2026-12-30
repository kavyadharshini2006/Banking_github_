
from datetime import datetime, timedelta, timezone

from jose import JWTError, jwt
import bcrypt

from sqlalchemy.orm import Session
from fastapi import HTTPException

from backend.models import User


# ==========================================
# BANKGUARD AUTHENTICATION SETTINGS
# ==========================================

SECRET_KEY = "BANKGUARD_SECRET_KEY_CHANGE_BEFORE_PRODUCTION"
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30


# ==========================================
# PASSWORD FUNCTIONS
# ==========================================

def get_password_hash(password):
    password_bytes = password.encode("utf-8")

    hashed = bcrypt.hashpw(
        password_bytes,
        bcrypt.gensalt()
    )

    return hashed.decode("utf-8")


def verify_password(password, hashed_password):
    try:
        if not password or not hashed_password:
            return False

        return bcrypt.checkpw(
            password.encode("utf-8"),
            hashed_password.encode("utf-8")
        )

    except (ValueError, TypeError, AttributeError):
        return False


# ==========================================
# USER REGISTRATION
# ==========================================

def register_user(db: Session, user_data):

    email = user_data.email.strip().lower()

    existing_user = db.query(User).filter(
        User.email == email
    ).first()

    if existing_user:
        raise HTTPException(
            status_code=400,
            detail="Email already registered"
        )

    user = User(
        name=user_data.name.strip(),
        email=email,
        password_hash=get_password_hash(user_data.password),
        role="user",
        is_active=1
    )

    db.add(user)
    db.commit()
    db.refresh(user)

    return user


# ==========================================
# USER LOGIN
# ==========================================

def authenticate_user(db: Session, email, password):

    email = email.strip().lower()

    user = db.query(User).filter(
        User.email == email
    ).first()

    if not user:
        return None

    if not user.is_active:
        return None

    if not verify_password(password, user.password_hash):
        return None

    return user


# ==========================================
# CREATE JWT ACCESS TOKEN
# ==========================================

def create_access_token(data):

    payload = data.copy()

    payload["exp"] = datetime.now(
        timezone.utc
    ) + timedelta(
        minutes=ACCESS_TOKEN_EXPIRE_MINUTES
    )

    token = jwt.encode(
        payload,
        SECRET_KEY,
        algorithm=ALGORITHM
    )

    return token


# ==========================================
# GET CURRENT LOGGED-IN USER
# ==========================================

def get_current_user(credentials, db: Session):

    try:
        payload = jwt.decode(
            credentials.credentials,
            SECRET_KEY,
            algorithms=[ALGORITHM]
        )

        user_id = int(payload["sub"])

    except (JWTError, ValueError, TypeError, KeyError):
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token"
        )

    user = db.query(User).filter(
        User.id == user_id
    ).first()

    if not user or not user.is_active:
        raise HTTPException(
            status_code=401,
            detail="User not found or inactive"
        )

    return user

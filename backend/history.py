
from fastapi import HTTPException
from sqlalchemy.orm import Session

from backend.models import Prediction

# ==========================================
# GET USER PREDICTION HISTORY
# ==========================================

def get_user_history(db: Session, user_id: int):

    history = db.query(Prediction).filter(
        Prediction.user_id == user_id
    ).order_by(
        Prediction.created_at.desc()
    ).all()

    return history

# ==========================================
# GET SINGLE PREDICTION
# ==========================================

def get_prediction_by_id(
    db: Session,
    prediction_id: str,
    user_id: int
):

    prediction = db.query(Prediction).filter(
        Prediction.prediction_id == prediction_id,
        Prediction.user_id == user_id
    ).first()

    if not prediction:
        raise HTTPException(
            status_code=404,
            detail="Prediction not found"
        )

    return prediction


import joblib
import pandas as pd
from pathlib import Path

# Load trained model
BASE_DIR = Path(__file__).resolve().parent.parent
MODEL_PATH = BASE_DIR / "outputs" / "sla_breach_model.pkl"

saved = joblib.load(MODEL_PATH)

model = saved["model"]
preprocessor = saved["preprocessor"]
selector = saved["selector"]


def predict_ticket(ticket_data):

    df = pd.DataFrame([ticket_data])

    # Feature engineering
    date = pd.to_datetime(df["created_date"])
    df["created_month"] = date.dt.month
    df["is_weekend"] = date.dt.dayofweek.isin([5, 6]).astype(int)
    df["is_night"] = (
        (df["created_hour"] < 9) |
        (df["created_hour"] >= 18)
    ).astype(int)

    df["users_per_queue"] = (
        df["affected_users_count"] /
        df["agent_queue_depth_at_creation"].clip(lower=1)
    )

    # Preprocessing
    X = preprocessor.transform(df)
    X = selector.transform(X)

    # Prediction
    probability = model.predict_proba(X)[0][1] * 100
    probability = round(float(probability), 2)

    # Risk level
    if probability >= 60:
        risk = "HIGH"
        solution = "Escalate Immediately"
    elif probability >= 30:
        risk = "MEDIUM"
        solution = "Assign Support Team"
    else:
        risk = "LOW"
        solution = "Regular Monitoring"

    return {
        "breach_probability": probability,
        "risk_level": risk,
        "recommended_solution": solution
    }


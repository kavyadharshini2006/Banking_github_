
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base
from pathlib import Path

# Database location
DB_PATH = Path(__file__).resolve().parent.parent / "database"
DB_PATH.mkdir(exist_ok=True)

DATABASE_URL = f"sqlite:///{DB_PATH / 'bankguard.db'}"

# Database connection
engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False}
)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine
)

Base = declarative_base()

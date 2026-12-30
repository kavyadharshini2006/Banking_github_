from backend.database import Base, engine
from backend import models


def create_tables():
    Base.metadata.create_all(bind=engine)
    print("Tables created")


if __name__ == "__main__":
    create_tables()
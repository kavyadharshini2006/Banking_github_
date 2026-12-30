
from sqlalchemy import inspect, text

from backend.database import engine, Base
from backend import models


def add_missing_columns(table_name, columns):

    inspector = inspect(engine)

    if not inspector.has_table(table_name):
        print(f"Table not found: {table_name}")
        return

    existing_columns = {
        col["name"]
        for col in inspector.get_columns(table_name)
    }

    with engine.begin() as conn:

        for column_name, definition in columns.items():

            if column_name not in existing_columns:

                conn.execute(text(
                    f"ALTER TABLE {table_name} "
                    f"ADD COLUMN {column_name} {definition}"
                ))

                print(f"Added: {table_name}.{column_name}")


# USER TABLE
add_missing_columns("users", {
    "role": "VARCHAR NOT NULL DEFAULT 'user'",
    "is_active": "INTEGER NOT NULL DEFAULT 1"
})


# TICKET TABLE
add_missing_columns("tickets", {
    "description": "VARCHAR(2000)",
    "status": "VARCHAR(30) DEFAULT 'Open'",
    "assigned_to": "VARCHAR(150)"
})


# PREDICTION TABLE
add_missing_columns("predictions", {
    "created_at": "DATETIME"
})


# CREATE NEW TABLES WITHOUT DELETING OLD DATA
Base.metadata.create_all(bind=engine)

print("BANKGUARD database migration completed!")



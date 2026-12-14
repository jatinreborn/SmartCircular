"""Add the optional maximum CGPA eligibility column to existing databases."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import inspect, text

from app import create_app
from app.extensions import db


def migrate() -> None:
    app = create_app()
    with app.app_context():
        inspector = inspect(db.engine)
        if "circular_eligibilities" not in inspector.get_table_names():
            db.create_all()
            inspector = inspect(db.engine)
        columns = {column["name"] for column in inspector.get_columns("circular_eligibilities")}
        if "maximum_cgpa" not in columns:
            with db.engine.begin() as connection:
                connection.execute(text("ALTER TABLE circular_eligibilities ADD COLUMN maximum_cgpa FLOAT"))
            print("Added circular_eligibilities.maximum_cgpa.")
        else:
            print("Maximum CGPA column already exists; no change needed.")


if __name__ == "__main__":
    migrate()


from sqlalchemy import inspect, text

from app import create_app
from app.extensions import db


app = create_app()

with app.app_context():
    inspector = inspect(db.engine)

    columns = [
        column["name"]
        for column in inspector.get_columns("dataset_record")
    ]

    if "research_metadata_json" not in columns:
        with db.engine.begin() as connection:
            connection.execute(
                text(
                    "ALTER TABLE dataset_record "
                    "ADD COLUMN research_metadata_json TEXT"
                )
            )

        print("SUCCESS: Research metadata column added.")
    else:
        print("INFO: Research metadata column already exists.")

    print("\nDatasetRecord database columns:")
    for column in inspect(db.engine).get_columns("dataset_record"):
        print("-", column["name"])

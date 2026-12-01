
import json
from pathlib import Path

import pandas as pd

from app import create_app
from app.extensions import db
from app.models import DatasetRecord


PROJECT_ROOT = Path(__file__).resolve().parent

MANIFEST_PATH = (
    PROJECT_ROOT
    / "research"
    / "metrics"
    / "consolidated_training_candidate_manifest.csv"
)

TARGET_CLASSES = {
    "Vitamin A deficiency",
    "Vitamin B complex deficiency",
    "Vitamin B12 deficiency",
    "Vitamin B2 deficiency",
    "Vitamin B3 deficiency",
    "Vitamin B9 deficiency",
    "Vitamin C deficiency",
    "Vitamin D deficiency",
    "Vitamin E deficiency",
    "Vitamin K deficiency",
    "Zinc deficiency",
    "Iron deficiency",
    "Biotin deficiency",
    "Protein deficiency",
}


def clean(value):
    if pd.isna(value):
        return ""
    return str(value).strip()


def main():
    if not MANIFEST_PATH.is_file():
        raise FileNotFoundError(
            f"Manifest not found: {MANIFEST_PATH}"
        )

    df = pd.read_csv(
        MANIFEST_PATH,
        dtype=str
    ).fillna("")

    required_columns = {
        "source_record_id",
        "source_family",
        "target_class",
        "source_patient_group",
        "modality",
        "image_path",
    }

    missing_columns = required_columns - set(df.columns)

    if missing_columns:
        raise ValueError(
            f"Manifest is missing columns: {sorted(missing_columns)}"
        )

    if df["source_record_id"].duplicated().any():
        raise ValueError(
            "Duplicate source_record_id values detected."
        )

    invalid_classes = (
        set(df["target_class"].str.strip()) - TARGET_CLASSES
    )

    if invalid_classes:
        raise ValueError(
            f"Invalid target classes: {sorted(invalid_classes)}"
        )

    app = create_app()

    with app.app_context():

        inserted = 0
        skipped = 0
        missing_image_paths = 0
        invalid_paths = 0

        for _, row in df.iterrows():

            source_id = clean(row["source_record_id"])
            source_family = clean(row["source_family"])

            image_id = f"{source_family}-{source_id}"

            existing = DatasetRecord.query.filter_by(
                image_id=image_id
            ).first()

            if existing:
                skipped += 1
                continue

            relative_path = (
                clean(row["image_path"])
                .replace("\\", "/")
            )

            if not relative_path:
                # Preserve metadata even when the image is missing.
                missing_image_paths += 1

            else:
                resolved_path = (
                    PROJECT_ROOT / relative_path
                ).resolve()

                # Reject paths that escape the project directory.
                if not resolved_path.is_relative_to(PROJECT_ROOT):
                    invalid_paths += 1
                    print(
                        f"SKIPPED unsafe path: {image_id}"
                    )
                    continue

                # A missing file is retained as a metadata-only record.
                if not resolved_path.is_file():
                    missing_image_paths += 1

            # Preserve the complete original manifest row.
            metadata = {
                key: clean(value)
                for key, value in row.to_dict().items()
            }

            record = DatasetRecord(
                image_id=image_id,
                image_path=relative_path,
                target_class=clean(row["target_class"]),
                source_name=source_family,
                source_url="",
                patient_group=clean(
                    row["source_patient_group"]
                ),
                modality=clean(row["modality"]),
                licence=clean(row.get("rights_decision", "")),
                review_status="PENDING",
                training_approved=False,
                research_metadata_json=json.dumps(
                    metadata,
                    ensure_ascii=False
                ),
            )

            db.session.add(record)
            inserted += 1

        try:
            db.session.commit()

        except Exception:
            db.session.rollback()
            raise

        print("=" * 65)
        print("RESEARCH MANIFEST IMPORT RESULT")
        print("=" * 65)

        print("Manifest records:", len(df))
        print("New records inserted:", inserted)
        print("Existing records skipped:", skipped)
        print("Missing image paths/files:", missing_image_paths)
        print("Unsafe paths skipped:", invalid_paths)

        total = DatasetRecord.query.count()

        approved = DatasetRecord.query.filter_by(
            training_approved=True
        ).count()

        pending = DatasetRecord.query.filter_by(
            review_status="PENDING"
        ).count()

        print("\nDATABASE SUMMARY")
        print("Total dataset records:", total)
        print("Pending review:", pending)
        print("Training approved:", approved)

        print("\nIMPORT COMPLETE")


if __name__ == "__main__":
    main()

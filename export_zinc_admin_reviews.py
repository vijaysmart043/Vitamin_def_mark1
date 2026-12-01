
import csv
import json
from pathlib import Path
from datetime import datetime, timezone

from app import create_app
from app.extensions import db
from app.models import DatasetRecord


ROOT = Path(__file__).resolve().parent
OUTPUT = (
    ROOT
    / "research"
    / "metrics"
    / "zinc_admin_review_reconciliation.csv"
)

TARGET_RECORDS = {
    "Europe PMC-PMC7260157_FIG1",
    "Europe PMC-PMC3519260_FIG1",
    "Europe PMC-PMC3519260_FIG2",
    "Europe PMC-PMC11979562_FIG1",
    "Europe PMC-PMC11979562_FIG2",
}

FIELDS = [
    "database_id",
    "image_id",
    "target_class",
    "source_name",
    "source_url",
    "image_path",
    "patient_group",
    "modality",
    "review_status",
    "training_approved",
    "clinical_decision",
    "clinical_rationale",
    "rights_decision",
    "rights_rationale",
    "verified_licence",
    "rights_evidence_reference",
    "patient_group_reviewed",
    "patient_group_confidence",
    "reviewer",
    "reviewed_at",
]


def main():
    app = create_app()

    with app.app_context():
        records = (
            DatasetRecord.query
            .filter(DatasetRecord.image_id.in_(TARGET_RECORDS))
            .order_by(DatasetRecord.id)
            .all()
        )

        found_ids = {record.image_id for record in records}
        missing = TARGET_RECORDS - found_ids

        if missing:
            raise ValueError(
                f"Expected Zinc records missing from database: {sorted(missing)}"
            )

        if len(records) != 5:
            raise ValueError(
                f"Expected exactly 5 records; found {len(records)}."
            )

        rows = []

        for record in records:
            try:
                metadata = json.loads(
                    record.research_metadata_json or "{}"
                )
            except (json.JSONDecodeError, TypeError):
                raise ValueError(
                    f"Invalid metadata JSON for database ID {record.id}"
                )

            review = metadata.get("admin_review", {})

            if not isinstance(review, dict) or not review:
                raise ValueError(
                    f"Missing administrator review for database ID {record.id}"
                )

            rows.append({
                "database_id": record.id,
                "image_id": record.image_id,
                "target_class": record.target_class,
                "source_name": record.source_name or "",
                "source_url": record.source_url or "",
                "image_path": record.image_path,
                "patient_group": record.patient_group or "",
                "modality": record.modality or "",
                "review_status": record.review_status or "",
                "training_approved": record.training_approved,
                "clinical_decision": review.get("clinical_decision", ""),
                "clinical_rationale": review.get("clinical_notes", ""),
                "rights_decision": review.get("rights_decision", ""),
                "rights_rationale": review.get("rights_notes", ""),
                "verified_licence": review.get("verified_licence", ""),
                "rights_evidence_reference": review.get(
                    "rights_evidence_reference", ""
                ),
                "patient_group_reviewed": review.get(
                    "patient_group_reviewed", ""
                ),
                "patient_group_confidence": review.get(
                    "patient_group_confidence", ""
                ),
                "reviewer": review.get("reviewer", ""),
                "reviewed_at": review.get("reviewed_at", ""),
            })

        OUTPUT.parent.mkdir(parents=True, exist_ok=True)

        with OUTPUT.open(
            "w",
            newline="",
            encoding="utf-8-sig",
        ) as handle:
            writer = csv.DictWriter(
                handle,
                fieldnames=FIELDS,
                extrasaction="raise",
            )
            writer.writeheader()
            writer.writerows(rows)

        print("ZINC ADMINISTRATOR REVIEW EXPORT")
        print("=" * 65)
        print(f"Records exported: {len(rows)}")
        print(f"Output: {OUTPUT}")

        print("\nREVIEW SUMMARY")
        for row in rows:
            print(
                f"{row['database_id']} | "
                f"{row['image_id']} | "
                f"Clinical={row['clinical_decision']} | "
                f"Rights={row['rights_decision']} | "
                f"Patient reviewed={row['patient_group_reviewed']} | "
                f"Training approved={row['training_approved']}"
            )

        approved = sum(
            str(row["training_approved"]).lower() == "true"
            for row in rows
        )

        if approved:
            raise ValueError(
                "At least one Zinc record has final training approval. "
                "Stop for manual review."
            )

        print("\nSAFETY CHECK")
        print("Final training approvals: 0")
        print("Database changes: NONE")
        print("Source records modified: NONE")


if __name__ == "__main__":
    main()

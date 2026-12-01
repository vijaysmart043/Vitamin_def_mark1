
from pathlib import Path
from datetime import datetime
import pandas as pd
import shutil

ROOT = Path(__file__).resolve().parent
METRICS = ROOT / "research" / "metrics"

FILE = METRICS / "14_class_record_evidence_review.csv"
BACKUP_DIR = METRICS / "metadata_repair_backups"

# Only these four source-supported records will be updated.
EXPECTED = {
    "14662": {
        "target": "Vitamin B3 deficiency; Vitamin C deficiency",
        "category": "Multi-label",
        "decision": "Exclude from single-label training",
    },
    "19452": {
        "target": "Vitamin C deficiency",
        "category": "Modality-specific candidate",
        "decision": "Further review required",
    },
    "21255": {
        "target": "Vitamin B3 deficiency",
        "category": "Modality-specific candidate",
        "decision": "Further review required",
    },
    "28700": {
        "target": "Vitamin B3 deficiency",
        "category": "Modality-specific candidate",
        "decision": "Further review required",
    },
}


def main():
    if not FILE.exists():
        raise FileNotFoundError(FILE)

    df = pd.read_csv(FILE, dtype=str).fillna("")

    required = [
        "source_family",
        "source_record_id",
        "clinical_proposed_target_class",
        "clinical_evidence_category",
        "clinical_review_decision",
        "adjudication_proposed_target",
        "adjudication_evidence_category",
        "adjudication_review_decision",
        "training_approval_final",
    ]

    missing_columns = [c for c in required if c not in df.columns]
    if missing_columns:
        raise ValueError(f"Missing columns: {missing_columns}")

    if len(df) != 59:
        raise ValueError(f"Expected 59 rows; found {len(df)}.")

    if not (df["training_approval_final"].str.lower() == "no").all():
        raise ValueError("Unexpected training approval. Stopping.")

    updated_rows = []

    for phil_id, expected in EXPECTED.items():
        mask = (
            (df["source_family"] == "CDC PHIL")
            & (df["source_record_id"] == phil_id)
        )

        if mask.sum() != 1:
            raise ValueError(
                f"Expected exactly one row for PHIL {phil_id}; "
                f"found {mask.sum()}."
            )

        idx = df.index[mask][0]
        row = df.loc[idx]

        # Do not overwrite an existing conflicting value.
        for column, expected_value in [
            ("adjudication_proposed_target", expected["target"]),
            ("adjudication_evidence_category", expected["category"]),
            ("adjudication_review_decision", expected["decision"]),
        ]:
            if row[column].strip() != expected_value:
                raise ValueError(
                    f"Adjudication mismatch for {phil_id}, "
                    f"{column}: {row[column]!r}"
                )

        # Clinical fields must be blank or already consistent.
        for column, expected_value in [
            ("clinical_proposed_target_class", expected["target"]),
            ("clinical_evidence_category", expected["category"]),
            ("clinical_review_decision", expected["decision"]),
        ]:
            current = row[column].strip()
            if current and current != expected_value:
                raise ValueError(
                    f"Existing clinical conflict for {phil_id}, "
                    f"{column}: {current!r}"
                )

        updated_rows.append((idx, phil_id, expected))

    # All validation passed. Apply the four corrections.
    for idx, phil_id, values in updated_rows:
        df.at[idx, "clinical_proposed_target_class"] = values["target"]
        df.at[idx, "clinical_evidence_category"] = values["category"]
        df.at[idx, "clinical_review_decision"] = values["decision"]

    # Validate before writing.
    if not (df["training_approval_final"].str.lower() == "no").all():
        raise ValueError("Training approval changed unexpectedly.")

    for idx, phil_id, values in updated_rows:
        for column, expected_value in [
            ("clinical_proposed_target_class", values["target"]),
            ("clinical_evidence_category", values["category"]),
            ("clinical_review_decision", values["decision"]),
        ]:
            if df.at[idx, column] != expected_value:
                raise ValueError(f"Post-update validation failed: {phil_id}")

    # Backup original file.
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup = BACKUP_DIR / (
        f"14_class_record_evidence_review_{timestamp}.csv"
    )
    shutil.copy2(FILE, backup)

    df.to_csv(FILE, index=False, encoding="utf-8-sig")

    print("\nCDC CLINICAL METADATA REPAIR COMPLETE")
    print("=" * 55)

    for _, phil_id, values in updated_rows:
        print(
            f"PHIL {phil_id}: {values['target']} "
            f"| {values['category']} "
            f"| {values['decision']}"
        )

    print("\nRecords updated:", len(updated_rows))
    print("Other CDC records altered: 0")
    print("Training approvals changed: 0")
    print("Total evidence records:", len(df))
    print("All training approvals remain No")
    print("Backup:", backup.relative_to(ROOT))


if __name__ == "__main__":
    main()

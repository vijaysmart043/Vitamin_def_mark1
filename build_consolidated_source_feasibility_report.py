
from pathlib import Path
from datetime import datetime
import pandas as pd

ROOT = Path(__file__).resolve().parent
METRICS = ROOT / "research" / "metrics"

EVIDENCE_FILE = METRICS / "14_class_record_evidence_review.csv"
MATRIX_FILE = METRICS / "14_class_feasibility_matrix.csv"

OUTPUT_CSV = METRICS / "consolidated_source_feasibility_report.csv"
OUTPUT_TXT = METRICS / "consolidated_source_feasibility_report.txt"

EXPECTED_CLASSES = [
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
]

REQUIRED_EVIDENCE_COLUMNS = [
    "source_family",
    "source_record_id",
    "clinical_proposed_target_class",
    "clinical_evidence_category",
    "clinical_review_decision",
    "training_approval_final",
]

REQUIRED_MATRIX_COLUMNS = [
    "target_class",
    "record_ids",
    "record_count",
    "training_approved_records",
]


def stop(message):
    raise SystemExit(f"\nERROR: {message}")


def parse_record_ids(value):
    if pd.isna(value):
        return []

    value = str(value).strip()

    if not value:
        return []

    return [
        item.strip()
        for item in value.split(";")
        if item.strip()
    ]


def main():
    print("=" * 72)
    print("CONSOLIDATED SOURCE-FEASIBILITY REPORT")
    print("=" * 72)

    if not EVIDENCE_FILE.exists():
        stop(f"Evidence register not found: {EVIDENCE_FILE}")

    if not MATRIX_FILE.exists():
        stop(f"Feasibility matrix not found: {MATRIX_FILE}")

    evidence = pd.read_csv(
        EVIDENCE_FILE, dtype=str
    ).fillna("")

    matrix = pd.read_csv(
        MATRIX_FILE, dtype=str
    ).fillna("")

    missing_evidence = [
        c for c in REQUIRED_EVIDENCE_COLUMNS
        if c not in evidence.columns
    ]

    missing_matrix = [
        c for c in REQUIRED_MATRIX_COLUMNS
        if c not in matrix.columns
    ]

    if missing_evidence:
        stop(f"Missing evidence columns: {missing_evidence}")

    if missing_matrix:
        stop(f"Missing matrix columns: {missing_matrix}")

    # ---------------------------------------------------------
    # 1. Evidence register checks
    # ---------------------------------------------------------

    evidence["source_record_id"] = (
        evidence["source_record_id"].str.strip()
    )

    evidence["clinical_proposed_target_class"] = (
        evidence["clinical_proposed_target_class"].str.strip()
    )

    evidence["training_approval_final"] = (
        evidence["training_approval_final"].str.strip()
    )

    total_evidence = len(evidence)

    blank_or_unestablished = (
        evidence["clinical_proposed_target_class"].eq("")
        | evidence["clinical_proposed_target_class"].str.lower().eq(
            "not established"
        )
    )

    unassigned = evidence.loc[blank_or_unestablished].copy()

    approved_values = {"yes", "approved", "true", "1"}

    approved_evidence = evidence[
        evidence["training_approval_final"].str.lower().isin(
            approved_values
        )
    ]

    # ---------------------------------------------------------
    # 2. Matrix checks
    # ---------------------------------------------------------

    matrix["target_class"] = matrix["target_class"].str.strip()

    matrix["record_count_numeric"] = pd.to_numeric(
        matrix["record_count"], errors="coerce"
    ).fillna(0).astype(int)

    matrix["training_approved_numeric"] = pd.to_numeric(
        matrix["training_approved_records"], errors="coerce"
    ).fillna(0).astype(int)

    matrix["parsed_ids"] = matrix["record_ids"].apply(
        parse_record_ids
    )

    matrix_ids = []

    for _, row in matrix.iterrows():
        matrix_ids.extend(row["parsed_ids"])

    unique_matrix_ids = set(matrix_ids)

    matrix_entry_count = len(matrix_ids)
    unique_matrix_id_count = len(unique_matrix_ids)

    duplicate_matrix_ids = {
        record_id: matrix_ids.count(record_id)
        for record_id in sorted(unique_matrix_ids)
        if matrix_ids.count(record_id) > 1
    }

    evidence_ids = set(
        evidence["source_record_id"].tolist()
    )

    missing_from_evidence = sorted(
        unique_matrix_ids - evidence_ids
    )

    evidence_not_in_matrix = sorted(
        evidence_ids - unique_matrix_ids
    )

    # ---------------------------------------------------------
    # 3. Validate the 14 target classes
    # ---------------------------------------------------------

    actual_classes = set(matrix["target_class"].tolist())
    expected_classes = set(EXPECTED_CLASSES)

    missing_classes = sorted(expected_classes - actual_classes)
    unexpected_classes = sorted(actual_classes - expected_classes)

    if missing_classes:
        print("WARNING: Missing matrix classes:", missing_classes)

    if unexpected_classes:
        print("WARNING: Unexpected matrix classes:", unexpected_classes)

    # ---------------------------------------------------------
    # 4. Build a report copy without changing source registers
    # ---------------------------------------------------------

    report = matrix.drop(
        columns=["record_count_numeric",
                 "training_approved_numeric",
                 "parsed_ids"],
        errors="ignore"
    ).copy()

    report["audit_status"] = "SOURCE_CANDIDATES_NOT_APPROVED"

    report.loc[
        report["record_count"].astype(str).str.strip().eq("0"),
        "audit_status"
    ] = "NO_SOURCE"

    report.loc[
        report["training_approved_records"].astype(str).str.strip().ne("0"),
        "audit_status"
    ] = "APPROVAL_VALUE_REQUIRES_REVIEW"

    report.to_csv(OUTPUT_CSV, index=False, encoding="utf-8-sig")

    # ---------------------------------------------------------
    # 5. Generate readable text report
    # ---------------------------------------------------------

    lines = []

    def add(value=""):
        lines.append(str(value))

    add("CONSOLIDATED SOURCE-FEASIBILITY REPORT")
    add("=" * 72)
    add(f"Generated: {datetime.now().isoformat(timespec='seconds')}")
    add("This report does not modify the source registers.")
    add()

    add("OVERALL COUNTS")
    add("-" * 72)
    add(f"Target classes expected: {len(EXPECTED_CLASSES)}")
    add(f"Target classes in matrix: {len(actual_classes)}")
    add(f"Evidence review records: {total_evidence}")
    add(f"Matrix class-record entries: {matrix_entry_count}")
    add(f"Unique IDs in matrix: {unique_matrix_id_count}")
    add(f"Unassigned / unestablished evidence records: {len(unassigned)}")
    add(f"Evidence approvals: {len(approved_evidence)}")
    add(
        "Matrix approved records: "
        f"{matrix['training_approved_numeric'].sum()}"
    )
    add()

    add("CLASS-BY-CLASS STATUS")
    add("-" * 72)

    for class_name in EXPECTED_CLASSES:
        rows = matrix[matrix["target_class"].eq(class_name)]

        if rows.empty:
            add(f"{class_name}: MISSING FROM MATRIX")
            continue

        row = rows.iloc[0]

        add(f"CLASS: {class_name}")
        add(f"Records: {row['record_count_numeric']}")
        add(f"Training approved: {row['training_approved_numeric']}")
        add(f"Modality: {row.get('modality', '')}")
        add(f"Assessment: {row.get('assessment', '')}")
        add(f"Patient status: {row.get('patient_status', '')}")
        add(f"Next action: {row.get('next_action', '')}")
        add()

    add("UNASSIGNED / UNESTABLISHED RECORDS")
    add("-" * 72)

    if unassigned.empty:
        add("None")
    else:
        columns = [
            "source_family",
            "source_record_id",
            "clinical_proposed_target_class",
            "clinical_evidence_category",
            "clinical_review_decision",
            "training_approval_final",
        ]

        add(unassigned[columns].to_string(index=False))

    add()
    add("MATRIX ID RECONCILIATION")
    add("-" * 72)
    add(f"Matrix entries: {matrix_entry_count}")
    add(f"Unique matrix IDs: {unique_matrix_id_count}")
    add(f"Evidence register unique IDs: {len(evidence_ids)}")

    add()
    add("RECORD IDS APPEARING IN MULTIPLE MATRIX CLASSES")
    add("-" * 72)

    if duplicate_matrix_ids:
        for record_id, count in duplicate_matrix_ids.items():
            add(f"{record_id}: {count} matrix entries")
    else:
        add("No repeated IDs found.")

    add()
    add("MATRIX IDS NOT FOUND IN EVIDENCE REGISTER")
    add("-" * 72)
    add(
        "\n".join(missing_from_evidence)
        if missing_from_evidence else "None"
    )

    add()
    add("EVIDENCE IDS NOT REPRESENTED IN MATRIX")
    add("-" * 72)
    add(
        "\n".join(evidence_not_in_matrix)
        if evidence_not_in_matrix else "None"
    )

    add()
    add("CLASS VALIDATION")
    add("-" * 72)
    add(f"Missing expected classes: {missing_classes or 'None'}")
    add(f"Unexpected classes: {unexpected_classes or 'None'}")

    add()
    add("RESEARCH LIMITATIONS")
    add("-" * 72)
    add("1. Source records are not equivalent to independent patients.")
    add("2. Multiple images may belong to the same patient.")
    add("3. Repeated views must not be treated as independent cases.")
    add("4. Multiple modalities require modality-aware evaluation.")
    add("5. A documented article licence does not automatically clear every figure.")
    add("6. Clinical suitability and patient independence require review.")
    add("7. No model performance or accuracy is established by this audit.")
    add("8. No training approval is granted by this report.")
    add("9. Vitamin B9 and biotin currently have no verified source records.")
    add()

    add("FINAL TRAINING STATUS")
    add("-" * 72)
    add("TRAINING AUTHORIZATION: NOT GRANTED")
    add("All source approvals must be explicitly reviewed before training.")
    add()

    add("OUTPUT FILES")
    add("-" * 72)
    add(str(OUTPUT_CSV.relative_to(ROOT)))
    add(str(OUTPUT_TXT.relative_to(ROOT)))

    OUTPUT_TXT.write_text(
        "\n".join(lines),
        encoding="utf-8"
    )

    # ---------------------------------------------------------
    # 6. Console summary
    # ---------------------------------------------------------

    print(f"Evidence records: {total_evidence}")
    print(f"Matrix classes: {len(actual_classes)}")
    print(f"Matrix entries: {matrix_entry_count}")
    print(f"Unique matrix IDs: {unique_matrix_id_count}")
    print(f"Unassigned records: {len(unassigned)}")
    print(f"Evidence approvals: {len(approved_evidence)}")
    print(f"Matrix approvals: {matrix['training_approved_numeric'].sum()}")

    print("\nREPEATED MATRIX IDS:")
    if duplicate_matrix_ids:
        for record_id, count in duplicate_matrix_ids.items():
            print(f"  {record_id}: {count}")
    else:
        print("  None")

    print("\nMATRIX IDS MISSING FROM EVIDENCE:", missing_from_evidence)
    print("EVIDENCE IDS NOT IN MATRIX:", evidence_not_in_matrix)

    print("\nCLASS VALIDATION:")
    print("Missing classes:", missing_classes)
    print("Unexpected classes:", unexpected_classes)

    print("\nREPORT GENERATED:")
    print(OUTPUT_CSV)
    print(OUTPUT_TXT)

    print("\nSOURCE REGISTERS WERE NOT MODIFIED.")
    print("TRAINING APPROVALS WERE NOT CHANGED.")
    print("CONSOLIDATED REPORT COMPLETE.")


if __name__ == "__main__":
    main()

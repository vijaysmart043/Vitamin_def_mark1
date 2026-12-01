from pathlib import Path
from datetime import datetime
import pandas as pd

ROOT = Path(__file__).resolve().parent
METRICS = ROOT / "research" / "metrics"

SOURCE = METRICS / "final_record_adjudication_register_refreshed.csv"
OUTPUT_CSV = METRICS / "training_readiness_gate_v1.csv"
OUTPUT_REPORT = METRICS / "training_readiness_gate_v1_report.txt"

CLASSES = [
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

REQUIRED_COLUMNS = [
    "source_family",
    "source_record_id",
    "target_class",
    "final_image_status",
    "physical_file_verified",
    "image_valid",
    "sha256_matches",
    "source_patient_group",
    "patient_group_confidence",
    "split_group_id",
    "dataset_partition",
    "training_approval_final",
    "training_approved",
    "admin_training_approved",
    "admin_clinical_decision",
    "admin_rights_decision",
    "admin_verified_licence",
    "admin_patient_group_reviewed",
    "figure_credit_review",
    "outstanding_review_items",
]

def clean(value):
    if pd.isna(value):
        return ""
    return str(value).strip()

def truth(value):
    return clean(value).lower() in {"yes", "true", "1"}

def add_blocker(blockers, condition, message):
    if condition:
        blockers.append(message)

def assess_record(row):
    blockers = []

    target = clean(row["target_class"])
    confidence = clean(row["patient_group_confidence"]).upper()
    partition = clean(row["dataset_partition"]).upper()
    credit = clean(row["figure_credit_review"]).upper()
    outstanding = clean(row["outstanding_review_items"])

    add_blocker(
        blockers,
        target not in CLASSES,
        "FINAL_TARGET_NOT_EXPLICITLY_ASSIGNED"
    )

    add_blocker(
        blockers,
        clean(row["final_image_status"]) != "IMAGE_VERIFIED",
        "IMAGE_NOT_VERIFIED"
    )

    add_blocker(
        blockers,
        not truth(row["physical_file_verified"]),
        "PHYSICAL_FILE_VERIFICATION_NOT_CONFIRMED"
    )

    add_blocker(
        blockers,
        not truth(row["image_valid"]),
        "IMAGE_VALIDATION_NOT_CONFIRMED"
    )

    add_blocker(
        blockers,
        not truth(row["sha256_matches"]),
        "SHA256_INTEGRITY_NOT_CONFIRMED"
    )

    add_blocker(
        blockers,
        confidence in {
            "",
            "UNKNOWN_PATIENT_IDENTITY",
            "SINGLE_CASE_RECORDED_INDEPENDENCE_UNPROVEN",
            "POSSIBLE_LINK_CONSERVATIVE_GROUP",
            "CONFIRMED_RELATIONSHIP_GROUP_PHOTOGRAPH",
            "GROUP_PHOTOGRAPH_IDENTITIES_UNKNOWN",
        },
        "PATIENT_IDENTITY_OR_INDEPENDENCE_REQUIRES_REVIEW"
    )

    add_blocker(
        blockers,
        not clean(row["source_patient_group"]),
        "PATIENT_GROUP_ID_MISSING"
    )

    add_blocker(
        blockers,
        not clean(row["split_group_id"]),
        "PATIENT_AWARE_SPLIT_GROUP_ID_MISSING"
    )

    add_blocker(
        blockers,
        partition not in {"TRAIN", "VALIDATION", "TEST"},
        "DATASET_PARTITION_NOT_ASSIGNED"
    )

    add_blocker(
        blockers,
        clean(row["training_approval_final"]).lower() != "yes",
        "FINAL_TRAINING_APPROVAL_NOT_GRANTED"
    )

    add_blocker(
        blockers,
        not truth(row["training_approved"]),
        "RECORD_TRAINING_APPROVAL_FLAG_NOT_TRUE"
    )

    add_blocker(
        blockers,
        not truth(row["admin_training_approved"]),
        "ADMINISTRATOR_TRAINING_APPROVAL_NOT_GRANTED"
    )

    add_blocker(
        blockers,
        clean(row["admin_clinical_decision"]).upper() != "ACCEPTED",
        "ADMINISTRATOR_CLINICAL_DECISION_NOT_ACCEPTED"
    )

    add_blocker(
        blockers,
        clean(row["admin_rights_decision"]).upper() != "ACCEPTED",
        "ADMINISTRATOR_RIGHTS_DECISION_NOT_ACCEPTED"
    )

    add_blocker(
        blockers,
        not truth(row["admin_verified_licence"]),
        "LICENCE_VERIFICATION_NOT_CONFIRMED"
    )

    add_blocker(
        blockers,
        not truth(row["admin_patient_group_reviewed"]),
        "PATIENT_GROUP_ADMIN_REVIEW_NOT_CONFIRMED"
    )

    add_blocker(
        blockers,
        credit not in {"ACCEPTED", "CLEARED", "APPROVED", "PERMITTED"},
        "FIGURE_CREDIT_NOT_EXPLICITLY_CLEARED"
    )

    add_blocker(
        blockers,
        bool(outstanding) and outstanding.lower() not in {
            "none", "no", "n/a", "na"
        },
        "OUTSTANDING_REVIEW_ITEMS_REMAIN"
    )

    return blockers


def main():
    if not SOURCE.is_file():
        raise FileNotFoundError(f"Source register missing: {SOURCE}")

    if OUTPUT_CSV.exists() or OUTPUT_REPORT.exists():
        raise FileExistsError(
            "Output already exists. No files overwritten. "
            "Use a new versioned filename after inspection."
        )

    df = pd.read_csv(SOURCE, dtype=str).fillna("")

    missing = sorted(set(REQUIRED_COLUMNS) - set(df.columns))
    if missing:
        raise ValueError(f"Missing required columns: {missing}")

    if len(df) != 59:
        raise ValueError(
            f"Expected 59 source records; found {len(df)}"
        )

    keys = (
        df["source_family"].str.strip()
        + "|"
        + df["source_record_id"].str.strip()
    )

    if keys.duplicated().any():
        raise ValueError("Duplicate source record keys detected.")

    results = []

    for _, row in df.iterrows():
        blockers = assess_record(row)

        results.append({
            "source_family": clean(row["source_family"]),
            "source_record_id": clean(row["source_record_id"]),
            "final_target_class": clean(row["target_class"]),
            "final_image_status": clean(row["final_image_status"]),
            "patient_group_confidence": clean(
                row["patient_group_confidence"]
            ),
            "split_group_id": clean(row["split_group_id"]),
            "dataset_partition": clean(row["dataset_partition"]),
            "training_approval_final": clean(
                row["training_approval_final"]
            ),
            "blocker_count": len(blockers),
            "blockers": "; ".join(blockers),
            "record_gate_status": "BLOCKED" if blockers else "READY",
        })

    audit = pd.DataFrame(results)

    class_rows = []
    for target in CLASSES:
        matching = audit[audit["final_target_class"] == target]

        class_rows.append({
            "target_class": target,
            "explicit_final_target_records": len(matching),
            "ready_records": int(
                (matching["record_gate_status"] == "READY").sum()
            ),
            "blocked_records": int(
                (matching["record_gate_status"] == "BLOCKED").sum()
            ),
        })

    class_summary = pd.DataFrame(class_rows)

    ready_count = int(
        (audit["record_gate_status"] == "READY").sum()
    )
    blocked_count = len(audit) - ready_count

    gate_status = (
        "READY"
        if ready_count > 0 and blocked_count == 0
        else "BLOCKED"
    )

    blocker_counts = {}
    for value in audit["blockers"]:
        for blocker in value.split("; "):
            if blocker:
                blocker_counts[blocker] = (
                    blocker_counts.get(blocker, 0) + 1
                )

    lines = [
        "TRAINING READINESS GATE — VERSION 1",
        "=" * 72,
        f"Generated: {datetime.now().isoformat(timespec='seconds')}",
        f"Source: {SOURCE.name}",
        f"Source records: {len(df)}",
        f"Unique source keys: {keys.nunique()}",
        f"Target classes configured: {len(CLASSES)}",
        "",
        f"OVERALL GATE STATUS: {gate_status}",
        f"Ready records: {ready_count}",
        f"Blocked records: {blocked_count}",
        "",
        "CLASS-LEVEL FINAL TARGET COVERAGE",
        "-" * 72,
        class_summary.to_string(index=False),
        "",
        "BLOCKER FREQUENCY",
        "-" * 72,
    ]

    for blocker, count in sorted(blocker_counts.items()):
        lines.append(f"{blocker}: {count}")

    lines.extend([
        "",
        "SAFETY GUARANTEES",
        "-" * 72,
        "No training approval was granted.",
        "No dataset partition was assigned.",
        "No source register was modified.",
        "No SQLite database was modified.",
        "No image was changed or deleted.",
        "No model training was started.",
        "",
        "INTERPRETATION",
        "-" * 72,
        "READY is a gate result, not proof of clinical validity.",
        "Patient-aware partitioning must be implemented and verified.",
        "Figure-level reuse permission must be documented.",
        "All 14 classes must have adequate approved evidence before",
        "a complete 14-class model can be trained.",
        "This audit does not provide legal or clinical clearance.",
    ])

    # Write only new audit outputs.
    audit.to_csv(OUTPUT_CSV, index=False)
    OUTPUT_REPORT.write_text(
        "\n".join(lines) + "\n",
        encoding="utf-8"
    )

    print("\n".join(lines))
    print("\nOUTPUT FILES")
    print(OUTPUT_CSV)
    print(OUTPUT_REPORT)

    if len(audit) != 59:
        raise RuntimeError("Output record count validation failed.")

    if audit["source_record_id"].duplicated().any():
        raise RuntimeError("Output duplicate ID validation failed.")

    if (audit["record_gate_status"] == "READY").sum() != ready_count:
        raise RuntimeError("Gate status validation failed.")

    print("\nFINAL VALIDATION: PASS")


if __name__ == "__main__":
    main()

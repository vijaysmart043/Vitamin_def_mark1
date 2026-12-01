from pathlib import Path
from datetime import datetime
import hashlib
import pandas as pd
import json

ROOT = Path(__file__).resolve().parent
METRICS = ROOT / "research" / "metrics"

SOURCE = METRICS / "final_record_adjudication_register_reconciled_v6.csv"
OUTPUT_CSV = METRICS / "training_readiness_gate_v3.csv"
OUTPUT_REPORT = METRICS / "training_readiness_gate_v3_report.txt"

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
    "source_family", "source_record_id", "target_class",
    "final_image_status", "physical_file_verified",
    "image_valid", "sha256_matches", "sha256",
    "expected_sha256", "actual_sha256",
    "verified_local_image_path", "canonical_path",
    "source_patient_group", "patient_group_confidence",
    "split_group_id", "split_eligibility", "dataset_partition",
    "training_approval_final", "training_approved",
    "admin_training_approved", "admin_clinical_decision",
    "admin_rights_decision", "admin_verified_licence",
    "admin_patient_group_reviewed", "figure_credit_review",
    "outstanding_review_items", "eligibility_status",
    "assigned_modality_group", "modality_decision",
    "modality_decision_modality",
]

# These are explicit approval terms only.
# No current modality decision is presumed to be approved.
APPROVED_MODALITY_DECISIONS = {
    "APPROVED_FOR_TRAINING",
    "ACCEPTED_FOR_TRAINING",
    "CLEARED_FOR_TRAINING",
}

APPROVED_CREDIT_DECISIONS = {
    "ACCEPTED", "CLEARED", "APPROVED", "PERMITTED"
}

APPROVED_PARTITIONS = {"TRAIN", "VALIDATION", "TEST"}

def clean(value):
    if pd.isna(value):
        return ""
    return str(value).strip()

def truth(value):
    return clean(value).lower() in {"yes", "true", "1"}

def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def resolve_image_path(row):
    candidates = [
        clean(row.get("verified_local_image_path", "")),
        clean(row.get("canonical_path", "")),
    ]

    for candidate in candidates:
        if not candidate:
            continue

        path = Path(candidate)
        if not path.is_absolute():
            path = ROOT / path

        if path.is_file():
            return path.resolve()

    return None

def assess_record(row):
    blockers = []

    target = clean(row["target_class"])
    confidence = clean(row["patient_group_confidence"]).upper()
    partition = clean(row["dataset_partition"]).upper()
    credit = clean(row["figure_credit_review"]).upper()
    eligibility = clean(row["eligibility_status"]).upper()
    split_status = clean(row["split_eligibility"]).upper()
    modality = clean(row["assigned_modality_group"]).upper()
    modality_decision = clean(row["modality_decision"]).upper()
    modality_decision_copy = clean(
        row["modality_decision_modality"]
    ).upper()

    add = lambda condition, message: (
        blockers.append(message) if condition else None
    )

    add(target not in CLASSES, "FINAL_TARGET_NOT_EXPLICITLY_ASSIGNED")
    add(
        clean(row["final_image_status"]) != "IMAGE_VERIFIED",
        "IMAGE_NOT_VERIFIED"
    )
    add(
        not truth(row["physical_file_verified"]),
        "PHYSICAL_FILE_VERIFICATION_NOT_CONFIRMED"
    )
    add(
        not truth(row["image_valid"]),
        "IMAGE_VALIDATION_NOT_CONFIRMED"
    )
    add(
        not truth(row["sha256_matches"]),
        "SHA256_REGISTER_MATCH_NOT_CONFIRMED"
    )

    image_path = resolve_image_path(row)

    add(image_path is None, "VERIFIED_LOCAL_IMAGE_FILE_NOT_FOUND")

    if image_path is not None:
        try:
            actual_hash = sha256_file(image_path)
            expected_hash = clean(row["sha256"]).lower()
            registered_actual = clean(row["actual_sha256"]).lower()
            manifest_expected = clean(row["expected_sha256"]).lower()

            add(
                not expected_hash or actual_hash != expected_hash,
                "ACTUAL_FILE_SHA256_MISMATCH"
            )
            add(
                not registered_actual or actual_hash != registered_actual,
                "REGISTERED_ACTUAL_SHA256_MISMATCH"
            )
            add(
                not manifest_expected or actual_hash != manifest_expected,
                "EXPECTED_SOURCE_SHA256_MISMATCH"
            )
        except OSError:
            blockers.append("ACTUAL_FILE_HASH_CHECK_FAILED")

    add(
        confidence != "CONFIRMED_SAME_PATIENT_RELATIONSHIP",
        "PATIENT_IDENTITY_OR_INDEPENDENCE_REQUIRES_REVIEW"
    )
    add(
        not clean(row["source_patient_group"]),
        "PATIENT_GROUP_ID_MISSING"
    )
    add(
        not clean(row["split_group_id"]),
        "PATIENT_AWARE_SPLIT_GROUP_ID_MISSING"
    )
    add(
        split_status != "GROUPED_PATIENT_SPLIT_REQUIRED",
        "PATIENT_SPLIT_ELIGIBILITY_NOT_ESTABLISHED"
    )
    add(
        partition not in APPROVED_PARTITIONS,
        "DATASET_PARTITION_NOT_ASSIGNED"
    )

    add(
        clean(row["training_approval_final"]).lower() != "yes",
        "FINAL_TRAINING_APPROVAL_NOT_GRANTED"
    )
    add(
        not truth(row["training_approved"]),
        "RECORD_TRAINING_APPROVAL_FLAG_NOT_TRUE"
    )
    add(
        not truth(row["admin_training_approved"]),
        "ADMINISTRATOR_TRAINING_APPROVAL_NOT_GRANTED"
    )
    add(
        clean(row["admin_clinical_decision"]).upper() != "ACCEPTED",
        "ADMINISTRATOR_CLINICAL_DECISION_NOT_ACCEPTED"
    )
    add(
        clean(row["admin_rights_decision"]).upper() != "ACCEPTED",
        "ADMINISTRATOR_RIGHTS_DECISION_NOT_ACCEPTED"
    )
    add(
        not truth(row["admin_verified_licence"]),
        "LICENCE_VERIFICATION_NOT_CONFIRMED"
    )
    add(
        not truth(row["admin_patient_group_reviewed"]),
        "PATIENT_GROUP_ADMIN_REVIEW_NOT_CONFIRMED"
    )
    add(
        credit not in APPROVED_CREDIT_DECISIONS,
        "FIGURE_CREDIT_NOT_EXPLICITLY_CLEARED"
    )

    add(
        eligibility != "ELIGIBLE_FOR_FURTHER_REVIEW",
        "SOURCE_ELIGIBILITY_HOLD_OR_EXCLUSION"
    )

    add(
        not modality or modality in {
            "UNKNOWN_OR_UNRESOLVED", "GROUP_PHOTOGRAPH"
        },
        "MODALITY_UNKNOWN_OR_UNSUITABLE"
    )

    add(
        modality_decision not in APPROVED_MODALITY_DECISIONS,
        "EXPLICIT_MODALITY_TRAINING_APPROVAL_MISSING"
    )
    add(
        modality_decision_copy not in APPROVED_MODALITY_DECISIONS,
        "SECONDARY_MODALITY_APPROVAL_MISSING"
    )
    add(
        modality_decision != modality_decision_copy,
        "MODALITY_DECISION_FIELDS_DISAGREE"
    )

    outstanding = clean(row["outstanding_review_items"])
    add(
        bool(outstanding) and outstanding.lower() not in {
            "none", "no", "n/a", "na"
        },
        "OUTSTANDING_REVIEW_ITEMS_REMAIN"
    )

    return blockers, str(image_path) if image_path else ""

def main():
    if not SOURCE.is_file():
        raise FileNotFoundError(f"Source register missing: {SOURCE}")

    if OUTPUT_CSV.exists() or OUTPUT_REPORT.exists():
        raise FileExistsError(
            "V2 output already exists. No files overwritten."
        )

    df = pd.read_csv(SOURCE, dtype=str).fillna("")

    missing = sorted(set(REQUIRED_COLUMNS) - set(df.columns))
    if missing:
        raise ValueError(f"Missing required columns: {missing}")

    if len(df) != 59:
        raise ValueError(f"Expected 59 records; found {len(df)}")

    keys = (
        df["source_family"].str.strip()
        + "|" + df["source_record_id"].str.strip()
    )

    if keys.duplicated().any():
        raise ValueError("Duplicate composite source keys detected.")

    results = []

    for _, row in df.iterrows():
        blockers, checked_path = assess_record(row)

        results.append({
            "source_family": clean(row["source_family"]),
            "source_record_id": clean(row["source_record_id"]),
            "final_target_class": clean(row["target_class"]),
            "modality": clean(row["assigned_modality_group"]),
            "modality_decision": clean(row["modality_decision"]),
            "patient_group_confidence": clean(
                row["patient_group_confidence"]
            ),
            "split_group_id": clean(row["split_group_id"]),
            "dataset_partition": clean(row["dataset_partition"]),
            "checked_image_path": checked_path,
            "training_approval_final": clean(
                row["training_approval_final"]
            ),
            "blocker_count": len(blockers),
            "blockers": "; ".join(blockers),
            "record_gate_status": "BLOCKED" if blockers else "READY",
        })

    audit = pd.DataFrame(results)

    ready_count = int(
        (audit["record_gate_status"] == "READY").sum()
    )
    blocked_count = len(audit) - ready_count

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

    blocker_counts = {}
    for value in audit["blockers"]:
        for blocker in value.split("; "):
            if blocker:
                blocker_counts[blocker] = (
                    blocker_counts.get(blocker, 0) + 1
                )

    overall = (
        "READY"
        if ready_count == len(audit)
        and (class_summary["ready_records"] > 0).all()
        else "BLOCKED"
    )

    lines = [
        "TRAINING READINESS GATE — VERSION 3",
        "=" * 76,
        f"Generated: {datetime.now().isoformat(timespec='seconds')}",
        f"Source: {SOURCE.name}",
        f"Source records: {len(df)}",
        f"Unique composite keys: {keys.nunique()}",
        f"Configured target classes: {len(CLASSES)}",
        "",
        f"OVERALL GATE STATUS: {overall}",
        f"Ready records: {ready_count}",
        f"Blocked records: {blocked_count}",
        "",
        "CLASS-LEVEL FINAL TARGET COVERAGE",
        "-" * 76,
        class_summary.to_string(index=False),
        "",
        "BLOCKER FREQUENCY",
        "-" * 76,
    ]

    for blocker, count in sorted(blocker_counts.items()):
        lines.append(f"{blocker}: {count}")

    lines.extend([
        "",
        "SAFETY GUARANTEES",
        "-" * 76,
        "No approval was granted or changed.",
        "No dataset partition was assigned.",
        "No source register or SQLite database was modified.",
        "No image was changed or deleted.",
        "No model training was started.",
        "Physical SHA256 was compared against registered, expected and actual hash fields.",
        "",
        "INTERPRETATION",
        "-" * 76,
        "Eligible for further review is not training approval.",
        "Separate modality review is not modality training approval.",
        "Patient grouping does not itself establish independence.",
        "READY is a record gate result, not clinical validation.",
        "All 14 classes require adequate approved evidence.",
        "This audit does not provide legal or clinical clearance.",
    ])

    report = "\n".join(lines) + "\n"

    # Create only new V2 outputs.
    audit.to_csv(OUTPUT_CSV, index=False)
    OUTPUT_REPORT.write_text(report, encoding="utf-8")

    print(report)
    print("OUTPUT FILES")
    print(OUTPUT_CSV)
    print(OUTPUT_REPORT)

    # Independent output consistency checks.
    saved = pd.read_csv(OUTPUT_CSV, dtype=str).fillna("")

    if len(saved) != 59:
        raise RuntimeError("V3 output row count validation failed.")

    saved_keys = (
        saved["source_family"] + "|" + saved["source_record_id"]
    )

    if saved_keys.duplicated().any() or set(saved_keys) != set(keys):
        raise RuntimeError("V3 composite-key validation failed.")

    if (saved["training_approval_final"].str.lower() == "yes").any():
        raise RuntimeError("Unexpected training approval in V2 output.")

    if (saved["dataset_partition"] != "NOT_ASSIGNED").any():
        raise RuntimeError("Unexpected partition change in V2 output.")

    print("Composite-key validation: PASS")
    print("Approval preservation: PASS")
    print("Partition preservation: PASS")
    print("FINAL V3 VALIDATION: PASS")

if __name__ == "__main__":
    main()

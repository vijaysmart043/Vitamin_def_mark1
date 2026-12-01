import csv
import json
from pathlib import Path
from collections import Counter

ROOT = Path(__file__).resolve().parents[2]
METRICS = ROOT / "research" / "metrics"
REPORTS = ROOT / "training" / "reports"

SOURCE = METRICS / "final_record_adjudication_register_reconciled_v1.csv"
GATE = METRICS / "training_readiness_gate_v1.csv"
CONFIG = ROOT / "training" / "config" / "class_labels.json"

OUTPUT = METRICS / "record_level_review_queue_v2.csv"
SUMMARY = REPORTS / "record_level_review_queue_v2.txt"
SCRIPT = ROOT / "training" / "src" / "build_review_queue.py"


def read_csv(path):
    if not path.is_file():
        raise FileNotFoundError(f"Missing file: {path}")
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def value(row, field):
    return str(row.get(field, "") or "").strip()


def main():
    if OUTPUT.exists() or SUMMARY.exists():
        raise FileExistsError(
            "Review queue v1 output already exists. No files overwritten."
        )

    source = read_csv(SOURCE)
    gate = read_csv(GATE)

    with CONFIG.open("r", encoding="utf-8-sig") as f:
        config = json.load(f)

    classes = set(config["classes"])

    def key(row):
        return (
            value(row, "source_family"),
            value(row, "source_record_id")
        )

    gate_by_key = {key(row): row for row in gate}

    if len(gate_by_key) != len(gate):
        raise ValueError("Duplicate keys found in readiness gate.")

    if len(source) != 59 or len(gate) != 59:
        raise ValueError(
            f"Expected 59 records in both registers. "
            f"Source={len(source)}, gate={len(gate)}"
        )

    if {key(row) for row in source} != set(gate_by_key):
        raise ValueError("Source and gate keys do not match.")

    # Preserve original evidence fields without promoting proposals.
    preserved_fields = [
        "source_family",
        "source_record_id",
        "source_patient_group_original",
        "source_patient_group",
        "patient_group_confidence",
        "patient_relationship_reason",
        "single_patient_classifier_eligibility",
        "candidate_target_class",
        "candidate_clinical_evidence",
        "candidate_clinical_review_status",
        "candidate_rights_decision",
        "candidate_training_approval",
        "candidate_training_decision",
        "candidate_image_origin",
        "clinical_proposed_target_class",
        "clinical_evidence_category",
        "clinical_review_decision",
        "clinical_clinical_review_reason",
        "adjudication_proposed_target",
        "adjudication_evidence_category",
        "adjudication_review_decision",
        "adjudication_decision_reason",
        "target_class",
        "clinical_context",
        "final_image_status",
        "verified_local_image_path",
        "local_path",
        "image_path",
        "canonical_path",
        "download_status",
        "image_download_status_patient",
        "image_download_status_eligibility",
        "effective_download_status",
        "path_status",
        "physical_file_verified",
        "file_exists",
        "image_valid",
        "sha256",
        "expected_sha256",
        "actual_sha256",
        "sha256_matches",
        "image_valid",
        "figure_credit_review",
        "review_decision",
        "assigned_modality_group",
        "modality_decision",
        "admin_clinical_decision",
        "admin_clinical_rationale",
        "admin_rights_decision",
        "admin_rights_rationale",
        "admin_verified_licence",
        "admin_rights_evidence_reference",
        "admin_patient_group",
        "admin_patient_group_reviewed",
        "admin_review_status",
        "outstanding_review_items",
        "training_approval_final",
        "dataset_partition"
    ]

    missing_columns = [
        field for field in preserved_fields
        if field not in source[0]
    ]
    if missing_columns:
        raise ValueError(f"Missing source columns: {missing_columns}")

    queue = []

    for row in source:
        record_key = key(row)
        gate_row = gate_by_key[record_key]

        final_target = value(row, "target_class")
        image_status = value(row, "final_image_status")
        patient_confidence = value(row, "patient_group_confidence")
        modality_decision = value(row, "modality_decision")
        admin_clinical = value(row, "admin_clinical_decision")
        admin_rights = value(row, "admin_rights_decision")
        patient_reviewed = value(row, "admin_patient_group_reviewed")
        approval = value(row, "training_approval_final")
        partition = value(row, "dataset_partition")

        actions = []

        if final_target not in classes:
            actions.append("FINAL_TARGET_ADJUDICATION_REQUIRED")

        if admin_clinical.upper() not in {"ACCEPTED", "APPROVED"}:
            actions.append("ADMIN_CLINICAL_REVIEW_REQUIRED")

        if admin_rights.upper() not in {"ACCEPTED", "APPROVED"}:
            actions.append("ADMIN_RIGHTS_REVIEW_REQUIRED")

        if not value(row, "figure_credit_review"):
            actions.append("FIGURE_CREDIT_REVIEW_REQUIRED")

        if image_status != "IMAGE_VERIFIED":
            actions.append("IMAGE_VERIFICATION_REQUIRED")

        if value(row, "image_valid").lower() not in {"true", "yes", "1"}:
            actions.append("IMAGE_VALIDATION_REVIEW_REQUIRED")

        if patient_reviewed.lower() not in {"true", "yes", "1"}:
            actions.append("ADMIN_PATIENT_GROUP_REVIEW_REQUIRED")

        if (
            not patient_confidence
            or "UNKNOWN" in patient_confidence.upper()
            or "UNPROVEN" in patient_confidence.upper()
            or "POSSIBLE" in patient_confidence.upper()
        ):
            actions.append("PATIENT_INDEPENDENCE_REVIEW_REQUIRED")

        if (
            not modality_decision
            or any(term in modality_decision.upper()
                   for term in ["REVIEW", "UNKNOWN", "UNRESOLVED"])
        ):
            actions.append("MODALITY_REVIEW_REQUIRED")

        if value(row, "outstanding_review_items"):
            actions.append("OUTSTANDING_REVIEW_ITEMS_PRESENT")

        if approval != "Yes":
            actions.append("FINAL_TRAINING_APPROVAL_OUTSTANDING")

        if partition.upper() == "NOT_ASSIGNED" or not partition:
            actions.append("PATIENT_SAFE_PARTITION_NOT_ASSIGNED")

        gate_blockers = value(gate_row, "blockers")

        output_row = {
            field: value(row, field)
            for field in preserved_fields
        }

        output_row.update({
            "gate_status": value(gate_row, "record_gate_status"),
            "gate_blocker_count": value(gate_row, "blocker_count"),
            "gate_blockers": gate_blockers,
            "review_action_count": len(actions),
            "review_actions": ";".join(actions),
            "queue_status": (
                "REVIEW_REQUIRED" if actions else "NO_DERIVED_ACTION"
            )
        })

        queue.append(output_row)

    if len({(r["source_family"], r["source_record_id"]) for r in queue}) != 59:
        raise ValueError("Review queue record-key uniqueness check failed.")

    fields = list(queue[0].keys())

    with OUTPUT.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(queue)

    action_counts = Counter()
    for row in queue:
        for action in row["review_actions"].split(";"):
            if action:
                action_counts[action] += 1

    status_counts = Counter(row["queue_status"] for row in queue)

    lines = [
        "RECORD-LEVEL REVIEW QUEUE — VERSION 2",
        "=" * 72,
        f"Source records: {len(source)}",
        f"Queue records: {len(queue)}",
        f"Unique source keys: {len({key(r) for r in queue})}",
        "",
        "QUEUE STATUS",
        "-" * 72
    ]

    for name, count in status_counts.items():
        lines.append(f"{name}: {count}")

    lines.extend([
        "",
        "REVIEW ACTION FREQUENCY",
        "-" * 72
    ])

    for name, count in action_counts.most_common():
        lines.append(f"{name}: {count}")

    lines.extend([
        "",
        "IMPORTANT INTERPRETATION",
        "-" * 72,
        "Candidate and clinical proposed labels are preserved separately.",
        "They are not promoted to final training labels.",
        "No administrator decision or training approval was changed.",
        "No patient split or dataset partition was assigned.",
        "No image was copied, moved or loaded.",
        "The source register, readiness gate and SQLite database were not modified.",
        "",
        f"CSV: {OUTPUT}"
    ])

    SUMMARY.write_text("\n".join(lines), encoding="utf-8")

    print("\n===== REVIEW QUEUE BUILD =====")
    print(f"Source records: {len(source)}")
    print(f"Queue records: {len(queue)}")
    print(f"Unique keys: {len({key(r) for r in queue})}")

    print("\n===== QUEUE STATUS =====")
    for name, count in status_counts.items():
        print(f"{name}: {count}")

    print("\n===== REVIEW ACTION FREQUENCY =====")
    for name, count in action_counts.most_common():
        print(f"{name}: {count}")

    print("\n===== VALIDATION =====")
    print("Record reconciliation: PASS")
    print("Unique record keys: PASS")
    print("Original evidence preserved: YES")
    print("Approvals changed: NO")
    print("Partitions assigned: NO")
    print("Database modified: NO")

    print("\nCreated:")
    print(OUTPUT)
    print(SUMMARY)


if __name__ == "__main__":
    main()

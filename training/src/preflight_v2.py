import csv
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
METRICS = ROOT / "research" / "metrics"

SOURCE = METRICS / "final_record_adjudication_register_refreshed.csv"
GATE = METRICS / "training_readiness_gate_v1.csv"
MATRIX = METRICS / "14_class_evidence_matrix_refreshed_v1.csv"
CONFIG = ROOT / "training" / "config" / "class_labels.json"

OUT_JSON = ROOT / "training" / "reports" / "preflight_report_v2.json"
OUT_TXT = ROOT / "training" / "reports" / "preflight_report_v2.txt"


def read_csv(path):
    if not path.is_file():
        raise FileNotFoundError(f"Missing required file: {path}")
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def key(row):
    return (
        row.get("source_family", "").strip(),
        row.get("source_record_id", "").strip()
    )


def distribution(rows, field):
    return dict(Counter(
        row.get(field, "").strip() or "[EMPTY]"
        for row in rows
    ))


def main():
    if OUT_JSON.exists() or OUT_TXT.exists():
        raise FileExistsError(
            "V2 report already exists. No existing report was overwritten."
        )

    with CONFIG.open("r", encoding="utf-8-sig") as f:
        config = json.load(f)

    source = read_csv(SOURCE)
    gate = read_csv(GATE)
    matrix = read_csv(MATRIX)
    classes = config.get("classes", [])

    integrity_checks = []
    integrity_errors = []

    def integrity(name, passed, detail):
        integrity_checks.append({
            "check": name,
            "status": "PASS" if passed else "FAIL",
            "detail": detail
        })
        if not passed:
            integrity_errors.append(name)

    # Required schema
    source_required = {
        "source_family", "source_record_id", "target_class",
        "training_approval_final", "dataset_partition",
        "final_image_status", "verified_local_image_path",
        "physical_file_verified", "image_valid", "sha256_matches",
        "patient_group_confidence", "assigned_modality_group",
        "modality_decision", "outstanding_review_items"
    }

    gate_required = {
        "source_family", "source_record_id", "record_gate_status",
        "training_approval_final", "dataset_partition",
        "blocker_count", "blockers"
    }

    matrix_required = set()

    source_columns = set(source[0].keys()) if source else set()
    gate_columns = set(gate[0].keys()) if gate else set()
    matrix_columns = set(matrix[0].keys()) if matrix else set()

    integrity(
        "SOURCE_REQUIRED_COLUMNS",
        source_required.issubset(source_columns),
        f"Missing: {sorted(source_required - source_columns)}"
    )

    integrity(
        "GATE_REQUIRED_COLUMNS",
        gate_required.issubset(gate_columns),
        f"Missing: {sorted(gate_required - gate_columns)}"
    )

    integrity(
        "MATRIX_NOT_EMPTY",
        bool(matrix) and bool(matrix_columns),
        f"Rows: {len(matrix)}; columns: {len(matrix_columns)}"
    )

    # Class configuration
    integrity(
        "EXACTLY_14_CLASSES",
        len(classes) == 14,
        f"Configured: {len(classes)}"
    )

    integrity(
        "UNIQUE_CLASS_NAMES",
        len(classes) == len(set(classes)),
        f"Unique: {len(set(classes))}"
    )

    integrity(
        "MATRIX_HAS_14_ROWS",
        len(matrix) == 14,
        f"Matrix rows: {len(matrix)}"
    )

    # Source and gate reconciliation
    source_keys = [key(r) for r in source]
    gate_keys = [key(r) for r in gate]

    integrity(
        "SOURCE_HAS_59_RECORDS",
        len(source) == 59,
        f"Rows: {len(source)}"
    )

    integrity(
        "GATE_HAS_59_RECORDS",
        len(gate) == 59,
        f"Rows: {len(gate)}"
    )

    integrity(
        "SOURCE_KEYS_UNIQUE",
        len(source_keys) == len(set(source_keys)),
        f"Unique: {len(set(source_keys))}"
    )

    integrity(
        "GATE_KEYS_UNIQUE",
        len(gate_keys) == len(set(gate_keys)),
        f"Unique: {len(set(gate_keys))}"
    )

    integrity(
        "SOURCE_AND_GATE_KEYS_MATCH",
        set(source_keys) == set(gate_keys),
        f"Source-only: {len(set(source_keys) - set(gate_keys))}; "
        f"Gate-only: {len(set(gate_keys) - set(source_keys))}"
    )

    integrity(
        "NO_EMPTY_RECORD_KEYS",
        all(a and b for a, b in source_keys + gate_keys),
        "All records must have source family and source record ID."
    )

    # Validate controlled status values, without requiring approval.
    valid_approvals = {"Yes", "No"}
    valid_partitions = {
        "NOT_ASSIGNED", "TRAIN", "TRAINING",
        "VALIDATION", "VAL", "TEST"
    }
    valid_gate_statuses = {"READY", "BLOCKED"}

    integrity(
        "SOURCE_APPROVAL_VALUES_VALID",
        all(r["training_approval_final"].strip() in valid_approvals
            for r in source),
        f"Distribution: {distribution(source, 'training_approval_final')}"
    )

    integrity(
        "GATE_APPROVAL_VALUES_VALID",
        all(r["training_approval_final"].strip() in valid_approvals
            for r in gate),
        f"Distribution: {distribution(gate, 'training_approval_final')}"
    )

    integrity(
        "SOURCE_PARTITION_VALUES_VALID",
        all(r["dataset_partition"].strip() in valid_partitions
            for r in source),
        f"Distribution: {distribution(source, 'dataset_partition')}"
    )

    integrity(
        "GATE_STATUS_VALUES_VALID",
        all(r["record_gate_status"].strip() in valid_gate_statuses
            for r in gate),
        f"Distribution: {distribution(gate, 'record_gate_status')}"
    )

    # Evidence completeness: descriptive, not structural failures.
    missing_targets = [
        r for r in source
        if r["target_class"].strip() not in classes
    ]

    unapproved = [
        r for r in source
        if r["training_approval_final"].strip() != "Yes"
    ]

    unassigned = [
        r for r in source
        if r["dataset_partition"].strip() == "NOT_ASSIGNED"
    ]

    unverified_images = [
        r for r in source
        if r["final_image_status"].strip() != "IMAGE_VERIFIED"
    ]

    missing_patient_review = [
        r for r in source
        if not r["patient_group_confidence"].strip()
    ]

    unresolved_modality = [
        r for r in source
        if (
            not r["assigned_modality_group"].strip()
            or "UNKNOWN" in r["assigned_modality_group"].upper()
            or "UNRESOLVED" in r["assigned_modality_group"].upper()
        )
    ]

    outstanding_review = [
        r for r in source
        if r["outstanding_review_items"].strip()
    ]

    # Authoritative gate
    ready = [
        r for r in gate
        if r["record_gate_status"].strip() == "READY"
    ]

    blocked = [
        r for r in gate
        if r["record_gate_status"].strip() == "BLOCKED"
    ]

    # Verify that approval and partition state agree across registers.
    source_by_key = {key(r): r for r in source}
    gate_mismatches = []

    for g in gate:
        s = source_by_key.get(key(g))
        if s is None:
            continue
        if s["training_approval_final"].strip() != g["training_approval_final"].strip():
            gate_mismatches.append(key(g))
        if s["dataset_partition"].strip() != g["dataset_partition"].strip():
            gate_mismatches.append(key(g))

    integrity(
        "SOURCE_GATE_APPROVAL_AND_PARTITION_CONSISTENCY",
        len(gate_mismatches) == 0,
        f"Mismatched records: {len(set(gate_mismatches))}"
    )

    # Blocker frequency
    blocker_frequency = Counter()
    for row in gate:
        for item in row["blockers"].split(";"):
            item = item.strip()
            if item:
                blocker_frequency[item] += 1

    integrity_passed = len(integrity_errors) == 0

    training_ready = (
        integrity_passed
        and len(source) > 0
        and len(ready) == len(source)
        and len(blocked) == 0
        and not missing_targets
        and not unapproved
        and not unassigned
    )

    report = {
        "project": config.get("project", ""),
        "version": "2.0",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),

        "data_integrity_audit": (
            "PASS" if integrity_passed else "FAIL"
        ),

        "evidence_completeness": (
            "COMPLETE" if (
                not missing_targets
                and not unverified_images
                and not missing_patient_review
                and not unresolved_modality
                and not outstanding_review
            ) else "INCOMPLETE"
        ),

        "training_readiness": "READY" if training_ready else "BLOCKED",

        "record_counts": {
            "source": len(source),
            "gate": len(gate),
            "matrix": len(matrix),
            "configured_classes": len(classes),
            "ready": len(ready),
            "blocked": len(blocked)
        },

        "evidence_gaps": {
            "records_without_final_target": len(missing_targets),
            "records_without_training_approval": len(unapproved),
            "records_without_partition": len(unassigned),
            "records_without_verified_image": len(unverified_images),
            "records_without_patient_confidence": len(missing_patient_review),
            "records_with_unresolved_modality": len(unresolved_modality),
            "records_with_outstanding_review_items": len(outstanding_review)
        },

        "distributions": {
            "final_targets": distribution(source, "target_class"),
            "image_status": distribution(source, "final_image_status"),
            "patient_confidence": distribution(source, "patient_group_confidence"),
            "modality": distribution(source, "assigned_modality_group"),
            "approval": distribution(source, "training_approval_final"),
            "partition": distribution(source, "dataset_partition"),
            "gate_status": distribution(gate, "record_gate_status"),
            "gate_blockers": dict(blocker_frequency.most_common())
        },

        "integrity_checks": integrity_checks,
        "integrity_errors": integrity_errors,

        "safety": {
            "training_started": False,
            "images_loaded": False,
            "source_register_modified": False,
            "readiness_gate_modified": False,
            "database_modified": False,
            "approval_granted": False,
            "partition_assigned": False
        }
    }

    OUT_JSON.write_text(
        json.dumps(report, indent=2, ensure_ascii=False),
        encoding="utf-8"
    )

    lines = [
        "VITAMIN DEFICIENCY DETECTION — PREFLIGHT V2",
        "=" * 72,
        f"Generated UTC: {report['generated_at_utc']}",
        "",
        f"DATA INTEGRITY AUDIT: {report['data_integrity_audit']}",
        f"EVIDENCE COMPLETENESS: {report['evidence_completeness']}",
        f"TRAINING READINESS: {report['training_readiness']}",
        "",
        "RECORD COUNTS",
        "-" * 72,
        json.dumps(report["record_counts"], indent=2),
        "",
        "EVIDENCE GAPS",
        "-" * 72,
        json.dumps(report["evidence_gaps"], indent=2),
        "",
        "INTEGRITY CHECKS",
        "-" * 72
    ]

    for item in integrity_checks:
        lines.append(
            f"[{item['status']}] {item['check']}: {item['detail']}"
        )

    lines.extend([
        "",
        "SAFETY",
        "-" * 72,
        "No training started.",
        "No images loaded.",
        "No registers or database modified."
    ])

    OUT_TXT.write_text("\n".join(lines), encoding="utf-8")

    print("\n===== TRAINING PREFLIGHT V2 =====")
    print(f"Data integrity audit: {report['data_integrity_audit']}")
    print(f"Evidence completeness: {report['evidence_completeness']}")
    print(f"Training readiness: {report['training_readiness']}")

    print("\n===== RECORD COUNTS =====")
    for name, value in report["record_counts"].items():
        print(f"{name}: {value}")

    print("\n===== EVIDENCE GAPS =====")
    for name, value in report["evidence_gaps"].items():
        print(f"{name}: {value}")

    print("\n===== INTEGRITY CHECKS =====")
    for item in integrity_checks:
        print(f"[{item['status']}] {item['check']}")

    print("\nReports created:")
    print(OUT_JSON)
    print(OUT_TXT)


if __name__ == "__main__":
    main()

from __future__ import annotations

import csv
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
METRICS = ROOT / "research" / "metrics"
CONFIG = ROOT / "training" / "config" / "class_labels.json"

SOURCE_FILE = METRICS / "final_record_adjudication_register_refreshed.csv"
GATE_FILE = METRICS / "training_readiness_gate_v1.csv"
MATRIX_FILE = METRICS / "14_class_evidence_matrix_refreshed_v1.csv"

OUTPUT_JSON = ROOT / "training" / "reports" / "preflight_report_v1.json"
OUTPUT_TXT = ROOT / "training" / "reports" / "preflight_report_v1.txt"


def read_csv(path):
    if not path.is_file():
        raise FileNotFoundError(f"Required file missing: {path}")

    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def record_key(row):
    return (
        str(row.get("source_family", "")).strip(),
        str(row.get("source_record_id", "")).strip()
    )


def count_values(rows, field):
    return dict(Counter(
        str(row.get(field, "")).strip() or "[EMPTY]"
        for row in rows
    ))


def main():
    if OUTPUT_JSON.exists() or OUTPUT_TXT.exists():
        raise FileExistsError(
            "Preflight outputs already exist. "
            "No files overwritten. Use a new version for another run."
        )

    with CONFIG.open("r", encoding="utf-8-sig") as handle:
        config = json.load(handle)

    source = read_csv(SOURCE_FILE)
    gate = read_csv(GATE_FILE)
    matrix = read_csv(MATRIX_FILE)

    classes = config.get("classes", [])
    checks = []
    errors = []
    blockers = []

    def check(name, passed, detail):
        checks.append({
            "check": name,
            "passed": bool(passed),
            "detail": detail
        })
        if not passed:
            errors.append(name)

    # Configuration checks
    check(
        "EXACTLY_14_CLASSES",
        len(classes) == 14,
        f"Configured classes: {len(classes)}"
    )

    check(
        "UNIQUE_CLASS_NAMES",
        len(classes) == len(set(classes)),
        f"Unique class names: {len(set(classes))}"
    )

    check(
        "CLASS_MATRIX_HAS_14_ROWS",
        len(matrix) == 14,
        f"Matrix rows: {len(matrix)}"
    )

    # Source register checks
    source_keys = [record_key(row) for row in source]
    source_key_set = set(source_keys)

    check(
        "SOURCE_REGISTER_HAS_59_RECORDS",
        len(source) == 59,
        f"Source records: {len(source)}"
    )

    check(
        "SOURCE_KEYS_UNIQUE",
        len(source_key_set) == len(source_keys),
        f"Unique keys: {len(source_key_set)}"
    )

    check(
        "SOURCE_KEYS_NONEMPTY",
        all(family and record_id for family, record_id in source_keys),
        "Every source record must have a family and record ID."
    )

    # Gate register checks
    gate_keys = [record_key(row) for row in gate]
    gate_key_set = set(gate_keys)

    check(
        "GATE_REGISTER_HAS_59_RECORDS",
        len(gate) == 59,
        f"Gate records: {len(gate)}"
    )

    check(
        "GATE_KEYS_UNIQUE",
        len(gate_key_set) == len(gate_keys),
        f"Unique gate keys: {len(gate_key_set)}"
    )

    check(
        "SOURCE_AND_GATE_KEYS_MATCH",
        source_key_set == gate_key_set,
        "Source and gate record keys must match exactly."
    )

    # Training gate checks
    gate_statuses = count_values(gate, "record_gate_status")
    approvals = count_values(gate, "training_approval_final")
    partitions = count_values(gate, "dataset_partition")

    ready_records = [
        row for row in gate
        if row.get("record_gate_status", "").strip() == "READY"
    ]

    blocked_records = [
        row for row in gate
        if row.get("record_gate_status", "").strip() == "BLOCKED"
    ]

    check(
        "NO_UNKNOWN_GATE_STATUSES",
        len(ready_records) + len(blocked_records) == len(gate),
        f"Gate status distribution: {gate_statuses}"
    )

    check(
        "NO_UNEXPECTED_TRAINING_APPROVALS",
        all(
            row.get("training_approval_final", "").strip() == "No"
            or row.get("record_gate_status", "").strip() == "READY"
            for row in gate
        ),
        f"Approval distribution: {approvals}"
    )

    check(
        "NO_UNEXPECTED_PARTITIONS",
        all(
            row.get("dataset_partition", "").strip() == "NOT_ASSIGNED"
            or row.get("record_gate_status", "").strip() == "READY"
            for row in gate
        ),
        f"Partition distribution: {partitions}"
    )

    # Every record must have an explicit final target before training.
    source_without_target = [
        row for row in source
        if row.get("target_class", "").strip() not in classes
    ]

    check(
        "ALL_SOURCE_RECORDS_HAVE_CONFIGURED_FINAL_TARGETS",
        len(source_without_target) == 0,
        f"Records without a configured final target: {len(source_without_target)}"
    )

    # Every record must be approved and have a final partition.
    unapproved = [
        row for row in source
        if row.get("training_approval_final", "").strip() != "Yes"
    ]

    check(
        "ALL_SOURCE_RECORDS_EXPLICITLY_APPROVED",
        len(unapproved) == 0,
        f"Unapproved records: {len(unapproved)}"
    )

    unassigned = [
        row for row in source
        if row.get("dataset_partition", "").strip().upper()
        not in {"TRAIN", "TRAINING", "VALIDATION", "VAL", "TEST"}
    ]

    check(
        "ALL_SOURCE_RECORDS_HAVE_VALID_PARTITIONS",
        len(unassigned) == 0,
        f"Unassigned or invalid partitions: {len(unassigned)}"
    )

    # The gate is authoritative: every source record must be READY.
    check(
        "ALL_RECORDS_PASS_AUTHORITATIVE_GATE",
        len(ready_records) == len(gate) and len(gate) > 0,
        f"Ready: {len(ready_records)}; blocked: {len(blocked_records)}"
    )

    # Report all current gate blockers without modifying the records.
    blocker_frequency = Counter()

    for row in gate:
        raw = row.get("blockers", "")
        for item in raw.split(";"):
            item = item.strip()
            if item:
                blocker_frequency[item] += 1

    training_ready = (
        not errors
        and len(ready_records) == len(source)
        and len(source) > 0
    )

    # The preflight may be internally valid while training remains blocked.
    audit_passed = not errors

    report = {
        "project": config.get("project", ""),
        "preflight_version": "1.0",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_register": SOURCE_FILE.name,
        "readiness_gate": GATE_FILE.name,
        "class_matrix": MATRIX_FILE.name,
        "source_records": len(source),
        "gate_records": len(gate),
        "configured_classes": len(classes),
        "ready_records": len(ready_records),
        "blocked_records": len(blocked_records),
        "training_approval_distribution": approvals,
        "dataset_partition_distribution": partitions,
        "gate_status_distribution": gate_statuses,
        "blocker_frequency": dict(blocker_frequency.most_common()),
        "preflight_audit": "PASS" if audit_passed else "FAIL",
        "training_readiness": "READY" if training_ready else "BLOCKED",
        "training_started": False,
        "images_loaded": False,
        "source_register_modified": False,
        "database_modified": False,
        "checks": checks,
        "errors": errors,
        "training_blockers": (
            [] if training_ready else [
                "Authoritative readiness gate has not approved every record.",
                "All target labels, approvals, rights and patient-level partitions "
                "must be resolved before training."
            ]
        )
    }

    OUTPUT_JSON.write_text(
        json.dumps(report, indent=2, ensure_ascii=False),
        encoding="utf-8"
    )

    lines = [
        "VITAMIN DEFICIENCY DETECTION — TRAINING PREFLIGHT",
        "=" * 72,
        f"Generated UTC: {report['generated_at_utc']}",
        f"Source records: {len(source)}",
        f"Gate records: {len(gate)}",
        f"Configured classes: {len(classes)}",
        f"Ready records: {len(ready_records)}",
        f"Blocked records: {len(blocked_records)}",
        "",
        f"PREFLIGHT AUDIT: {report['preflight_audit']}",
        f"TRAINING READINESS: {report['training_readiness']}",
        "",
        "CHECK RESULTS",
        "-" * 72
    ]

    for item in checks:
        status = "PASS" if item["passed"] else "FAIL"
        lines.append(f"[{status}] {item['check']}: {item['detail']}")

    lines.extend([
        "",
        "BLOCKER FREQUENCY",
        "-" * 72
    ])

    for name, count in blocker_frequency.most_common():
        lines.append(f"{name}: {count}")

    lines.extend([
        "",
        "SAFETY",
        "-" * 72,
        "Training started: NO",
        "Images loaded: NO",
        "Source register modified: NO",
        "SQLite database modified: NO",
        "",
        "This preflight does not grant clinical, legal or training approval."
    ])

    OUTPUT_TXT.write_text("\n".join(lines), encoding="utf-8")

    print("\nTRAINING PREFLIGHT — VERSION 1")
    print("=" * 72)
    print(f"Source records: {len(source)}")
    print(f"Gate records: {len(gate)}")
    print(f"Configured classes: {len(classes)}")
    print(f"Ready records: {len(ready_records)}")
    print(f"Blocked records: {len(blocked_records)}")
    print(f"Preflight audit: {report['preflight_audit']}")
    print(f"Training readiness: {report['training_readiness']}")

    print("\nCHECK RESULTS")
    for item in checks:
        status = "PASS" if item["passed"] else "FAIL"
        print(f"[{status}] {item['check']}")

    print("\nOUTPUT FILES")
    print(OUTPUT_JSON)
    print(OUTPUT_TXT)

    print("\nFINAL PREFLIGHT AUDIT:",
          "PASS" if audit_passed else "FAIL")
    print("TRAINING STATUS:",
          "READY" if training_ready else "BLOCKED")


if __name__ == "__main__":
    main()

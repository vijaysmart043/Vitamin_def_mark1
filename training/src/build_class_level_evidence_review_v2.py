from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]

QUEUE = ROOT / "research" / "metrics" / "record_level_review_queue_v1.csv"
MATRIX = ROOT / "research" / "metrics" / "14_class_evidence_matrix_refreshed_v1.csv"

OUT_CSV = ROOT / "research" / "metrics" / "class_level_evidence_review_v2.csv"
OUT_TXT = ROOT / "training" / "reports" / "class_level_evidence_review_v2.txt"

if OUT_CSV.exists() or OUT_TXT.exists():
    raise FileExistsError("An output already exists. No files were overwritten.")

queue = pd.read_csv(QUEUE, dtype=str).fillna("")
matrix = pd.read_csv(MATRIX, dtype=str).fillna("")

required_queue = [
    "source_family", "source_record_id", "candidate_target_class",
    "clinical_proposed_target_class", "clinical_evidence_category",
    "clinical_review_decision", "adjudication_proposed_target",
    "adjudication_evidence_category", "adjudication_review_decision",
    "target_class", "final_image_status", "verified_local_image_path",
    "image_valid", "assigned_modality_group", "modality_decision",
    "patient_group_confidence", "admin_clinical_decision",
    "admin_rights_decision", "admin_verified_licence",
    "figure_credit_review", "outstanding_review_items",
    "training_approval_final", "dataset_partition", "gate_status",
    "gate_blocker_count", "gate_blockers"
]

missing = [c for c in required_queue if c not in queue.columns]
if missing:
    raise ValueError(f"Missing required queue columns: {missing}")

if "target_class" not in matrix.columns:
    raise ValueError("Matrix is missing target_class.")

if len(matrix) != 14 or matrix["target_class"].nunique() != 14:
    raise ValueError("Expected exactly 14 unique target classes.")

if queue["source_record_id"].duplicated().any():
    raise ValueError("Duplicate source_record_id values in review queue.")

if len(queue) != 59:
    raise ValueError(f"Expected 59 queue records; found {len(queue)}.")

class_fields = {
    "candidate": "candidate_target_class",
    "clinical": "clinical_proposed_target_class",
    "adjudication": "adjudication_proposed_target",
    "final": "target_class"
}

def class_tokens(value):
    return {
        item.strip()
        for item in str(value).split(";")
        if item.strip()
    }

association_rows = []

for class_name in matrix["target_class"].tolist():
    for _, row in queue.iterrows():
        matches = {
            key: class_name in class_tokens(row[column])
            for key, column in class_fields.items()
        }

        if not any(matches.values()):
            continue

        association_rows.append({
            "target_class": class_name,
            "source_family": row["source_family"],
            "source_record_id": row["source_record_id"],
            "candidate_evidence_for_class": matches["candidate"],
            "clinical_proposal_for_class": matches["clinical"],
            "adjudication_proposal_for_class": matches["adjudication"],
            "final_target_for_class": matches["final"],
            "candidate_target_class_original": row["candidate_target_class"],
            "clinical_proposed_target_class_original": row["clinical_proposed_target_class"],
            "clinical_evidence_category": row["clinical_evidence_category"],
            "clinical_review_decision": row["clinical_review_decision"],
            "adjudication_proposed_target_original": row["adjudication_proposed_target"],
            "adjudication_evidence_category": row["adjudication_evidence_category"],
            "adjudication_review_decision": row["adjudication_review_decision"],
            "final_target_class_original": row["target_class"],
            "final_image_status": row["final_image_status"],
            "verified_local_image_path": row["verified_local_image_path"],
            "image_valid": row["image_valid"],
            "assigned_modality_group": row["assigned_modality_group"],
            "modality_decision": row["modality_decision"],
            "patient_group_confidence": row["patient_group_confidence"],
            "admin_clinical_decision": row["admin_clinical_decision"],
            "admin_rights_decision": row["admin_rights_decision"],
            "admin_verified_licence": row["admin_verified_licence"],
            "figure_credit_review": row["figure_credit_review"],
            "outstanding_review_items": row["outstanding_review_items"],
            "training_approval_final": row["training_approval_final"],
            "dataset_partition": row["dataset_partition"],
            "gate_status": row["gate_status"],
            "gate_blocker_count": row["gate_blocker_count"],
            "gate_blockers": row["gate_blockers"]
        })

association_columns = [
    "target_class", "source_family", "source_record_id",
    "candidate_evidence_for_class", "clinical_proposal_for_class",
    "adjudication_proposal_for_class", "final_target_for_class",
    "candidate_target_class_original",
    "clinical_proposed_target_class_original",
    "clinical_evidence_category", "clinical_review_decision",
    "adjudication_proposed_target_original",
    "adjudication_evidence_category", "adjudication_review_decision",
    "final_target_class_original", "final_image_status",
    "verified_local_image_path", "image_valid",
    "assigned_modality_group", "modality_decision",
    "patient_group_confidence", "admin_clinical_decision",
    "admin_rights_decision", "admin_verified_licence",
    "figure_credit_review", "outstanding_review_items",
    "training_approval_final", "dataset_partition", "gate_status",
    "gate_blocker_count", "gate_blockers"
]

associations = pd.DataFrame(
    association_rows,
    columns=association_columns
)

# Preserve source records that have no association with any configured class.
associations.insert(0, "record_row_type", "CLASS_ASSOCIATION")

represented_ids = set(associations["source_record_id"])
unassociated = queue[
    ~queue["source_record_id"].isin(represented_ids)
].copy()

source_only_rows = []

for _, row in unassociated.iterrows():
    item = {column: "" for column in ["record_row_type"] + association_columns}
    item["record_row_type"] = "SOURCE_WITHOUT_CLASS_EVIDENCE"
    item["source_family"] = row["source_family"]
    item["source_record_id"] = row["source_record_id"]

    source_field_map = {
        "candidate_target_class_original": "candidate_target_class",
        "clinical_proposed_target_class_original": "clinical_proposed_target_class",
        "clinical_evidence_category": "clinical_evidence_category",
        "clinical_review_decision": "clinical_review_decision",
        "adjudication_proposed_target_original": "adjudication_proposed_target",
        "adjudication_evidence_category": "adjudication_evidence_category",
        "adjudication_review_decision": "adjudication_review_decision",
        "final_target_class_original": "target_class",
        "final_image_status": "final_image_status",
        "verified_local_image_path": "verified_local_image_path",
        "image_valid": "image_valid",
        "assigned_modality_group": "assigned_modality_group",
        "modality_decision": "modality_decision",
        "patient_group_confidence": "patient_group_confidence",
        "admin_clinical_decision": "admin_clinical_decision",
        "admin_rights_decision": "admin_rights_decision",
        "admin_verified_licence": "admin_verified_licence",
        "figure_credit_review": "figure_credit_review",
        "outstanding_review_items": "outstanding_review_items",
        "training_approval_final": "training_approval_final",
        "dataset_partition": "dataset_partition",
        "gate_status": "gate_status",
        "gate_blocker_count": "gate_blocker_count",
        "gate_blockers": "gate_blockers"
    }

    for output_column, source_column in source_field_map.items():
        item[output_column] = row[source_column]

    item["candidate_evidence_for_class"] = False
    item["clinical_proposal_for_class"] = False
    item["adjudication_proposal_for_class"] = False
    item["final_target_for_class"] = False
    source_only_rows.append(item)

if source_only_rows:
    associations = pd.concat(
        [associations, pd.DataFrame(source_only_rows)],
        ignore_index=True
    )

class_association_count = int(
    associations["record_row_type"].eq("CLASS_ASSOCIATION").sum()
)
source_only_count = int(
    associations["record_row_type"].eq(
        "SOURCE_WITHOUT_CLASS_EVIDENCE"
    ).sum()
)

if associations["source_record_id"].nunique() != len(queue):
    raise ValueError("Source coverage mismatch: not all queue records represented.")

if set(associations["source_record_id"]) != set(queue["source_record_id"]):
    raise ValueError("Source ID mismatch between queue and v2 report.")

if associations.duplicated(
    ["record_row_type", "source_record_id", "target_class"]
).any():
    raise ValueError("Duplicate report rows detected.")

# Cross-check association totals against the existing matrix.
for _, matrix_row in matrix.iterrows():
    name = matrix_row["target_class"]
    actual = int((associations["target_class"] == name).sum())
    expected = int(pd.to_numeric(
        pd.Series([matrix_row["records_with_any_class_evidence"]]),
        errors="coerce"
    ).fillna(0).iloc[0])

    if actual != expected:
        raise ValueError(
            f"Evidence count mismatch for {name}: "
            f"queue associations={actual}, matrix={expected}"
        )

# Confirm no approval or partition was introduced.
if not queue["training_approval_final"].str.lower().eq("no").all():
    raise ValueError("Unexpected training approval found in queue.")

if not queue["dataset_partition"].eq("NOT_ASSIGNED").all():
    raise ValueError("Unexpected dataset partition found in queue.")

OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
OUT_TXT.parent.mkdir(parents=True, exist_ok=True)

associations.to_csv(OUT_CSV, index=False)

source_only_lines = []

for _, source_row in unassociated.iterrows():
    source_only_lines.append(
        "  - "
        + str(source_row["source_family"])
        + " / "
        + str(source_row["source_record_id"])
        + " | image=" + str(source_row["final_image_status"])
        + " | modality=" + str(source_row["assigned_modality_group"])
        + " | review=" + str(source_row["outstanding_review_items"])
    )

lines = [
    "CLASS-LEVEL EVIDENCE REVIEW V2",
    "=" * 72,
    "",
    "Purpose: evidence inventory and review planning only.",
    "This report does not approve labels, licences, patient splits,",
    "training records, or dataset partitions.",
    "",
    f"Source queue records: {len(queue)}",
    f"Unique source records: {queue['source_record_id'].nunique()}",
    f"Configured target classes: {len(matrix)}",
    f"Class-to-record evidence associations: {class_association_count}",
    f"Source records without class evidence: {source_only_count}",
    f"Total report rows: {len(associations)}",
    f"Training-approved source records: {int(queue['training_approval_final'].str.lower().eq('yes').sum())}",
    f"Assigned source partitions: {int((~queue['dataset_partition'].eq('NOT_ASSIGNED')).sum())}",
    "",
    "SOURCE COVERAGE SUMMARY",
    "-" * 72,
    f"Source records represented: {associations['source_record_id'].nunique()}",
    f"Records without class evidence: {source_only_count}",
    "These records remain in the inventory without an invented class label.",
    "",
    "SOURCE RECORDS WITHOUT CLASS EVIDENCE",
    "-" * 72,
    *source_only_lines,
    "",
    "CLASS-BY-CLASS EVIDENCE SUMMARY",
    "-" * 72
]

for _, row in matrix.iterrows():
    name = row["target_class"]
    count = int((associations["target_class"] == name).sum())

    lines.extend([
        "",
        name,
        f"  Candidate single-label records: {row.get('candidate_single_label_records', 'N/A')}",
        f"  Candidate verified images: {row.get('candidate_verified_images', 'N/A')}",
        f"  Clinical single-label proposals: {row.get('clinical_single_label_proposals', 'N/A')}",
        f"  Clinical combined/multilabel records: {row.get('clinical_combined_or_multilabel_records', 'N/A')}",
        f"  Adjudication single-label proposals: {row.get('adjudication_single_label_proposals', 'N/A')}",
        f"  Adjudication combined/multilabel records: {row.get('adjudication_combined_or_multilabel_records', 'N/A')}",
        f"  Final single-label targets: {row.get('final_single_label_targets', 'N/A')}",
        f"  Records with any class evidence: {row.get('records_with_any_class_evidence', 'N/A')}",
        f"  Verified images with any evidence: {row.get('verified_images_any_evidence', 'N/A')}",
        f"  Queue associations cross-check: {count}",
        f"  Class readiness: {row.get('class_readiness', 'N/A')}"
    ])

    if count:
        selected = associations[associations["target_class"] == name]
        for _, record in selected.iterrows():
            lines.append(
                "    - "
                f"{record['source_family']} / {record['source_record_id']} | "
                f"candidate={record['candidate_evidence_for_class']} | "
                f"clinical={record['clinical_proposal_for_class']} | "
                f"adjudication={record['adjudication_proposal_for_class']} | "
                f"final={record['final_target_for_class']} | "
                f"modality={record['assigned_modality_group']} | "
                f"patient={record['patient_group_confidence']}"
            )
    else:
        lines.append("    - NO CLASS EVIDENCE IN THE CURRENT REVIEW QUEUE")

lines.extend([
    "",
    "MANDATORY INTERPRETATION NOTES",
    "-" * 72,
    "1. Candidate evidence and clinical proposals are not final labels.",
    "2. Adjudication proposals are not automatically approved targets.",
    "3. Combined or multilabel cases must not be forced into one class.",
    "4. Image verification does not establish clinical label validity.",
    "5. Patient-group confidence does not establish independent patients.",
    "6. Licence and figure-credit clearance remain separate requirements.",
    "7. All records remain subject to the training readiness gate.",
    "8. No training approval or dataset partition was changed.",
    "",
    "END OF REPORT"
])

OUT_TXT.write_text("\n".join(lines), encoding="utf-8")

print("===== CLASS-LEVEL REVIEW BUILD V2 =====")
print(f"Queue records: {len(queue)}")
print(f"Unique source records: {queue['source_record_id'].nunique()}")
print(f"Classes: {len(matrix)}")
print(f"Evidence associations: {class_association_count}")
print(f"Source records without class evidence: {source_only_count}")
print(f"Total report rows: {len(associations)}")
print(f"CSV: {OUT_CSV}")
print(f"TXT: {OUT_TXT}")
print("Training approvals granted: 0")
print("Dataset partitions assigned: 0")
print("Source registers modified: NO")
print("Database modified: NO")
print("All source records represented:", associations["source_record_id"].nunique() == len(queue))
print("BUILD STATUS: PASS")


import pandas as pd
from pathlib import Path

base = Path("research/metrics")

matrix_path = base / "14_class_feasibility_matrix.csv"
evidence_path = base / "14_class_record_evidence_review.csv"
discovery_path = base / "targeted_source_discovery_register.csv"

for path in [matrix_path, evidence_path, discovery_path]:
    if not path.exists():
        raise FileNotFoundError(f"Required file missing: {path}")

matrix = pd.read_csv(matrix_path, dtype=str).fillna("")
evidence = pd.read_csv(evidence_path, dtype=str).fillna("")
discovery = pd.read_csv(discovery_path, dtype=str).fillna("")

required = {
    "target_class", "record_count",
    "training_approved_records", "assessment",
    "modality", "patient_status", "next_action"
}
missing = required - set(matrix.columns)
if missing:
    raise ValueError(f"Feasibility matrix missing columns: {sorted(missing)}")

if len(matrix) != 14 or matrix["target_class"].nunique() != 14:
    raise ValueError("Expected exactly 14 unique target classes.")

if "training_approval_final" not in evidence.columns:
    raise ValueError("Missing training_approval_final column.")

approval_values = (
    evidence["training_approval_final"]
    .value_counts(dropna=False)
    .to_dict()
)

approved = sum(
    value.strip().lower() == "yes"
    for value in evidence["training_approval_final"]
)

matrix["record_count"] = pd.to_numeric(
    matrix["record_count"], errors="coerce"
).fillna(0).astype(int)

matrix["training_approved_records"] = pd.to_numeric(
    matrix["training_approved_records"], errors="coerce"
).fillna(0).astype(int)

matrix["audit_status"] = matrix.apply(
    lambda r: (
        "NO_SOURCE"
        if r["record_count"] == 0
        else "SOURCE_CANDIDATES_NOT_APPROVED"
        if r["training_approved_records"] == 0
        else "APPROVED_RECORDS_PRESENT"
    ),
    axis=1
)

out_csv = base / "final_14_class_feasibility_audit.csv"
out_txt = base / "final_14_class_feasibility_audit.txt"

matrix.to_csv(out_csv, index=False, encoding="utf-8-sig")

lines = [
    "FINAL 14-CLASS FEASIBILITY AUDIT",
    "=" * 65,
    f"Target classes: {len(matrix)}",
    f"Classes with source records: {(matrix['record_count'] > 0).sum()}",
    f"Classes with no source records: {(matrix['record_count'] == 0).sum()}",
    f"Total matrix source records: {matrix['record_count'].sum()}",
    f"Approved records in matrix: {matrix['training_approved_records'].sum()}",
    f"Evidence review rows: {len(evidence)}",
    f"Evidence review approvals: {approved}",
    f"Discovery leads: {len(discovery)}",
    f"Discovery leads approved: {(discovery['training_approved'].str.lower() == 'yes').sum()}",
    "",
    "APPROVAL VALUES IN RECORD EVIDENCE REGISTER:",
    str(approval_values),
    "",
    "CLASS-BY-CLASS STATUS:",
    "-" * 65,
]

for _, row in matrix.iterrows():
    lines.extend([
        f"CLASS: {row['target_class']}",
        f"Records: {row['record_count']}",
        f"Training approved: {row['training_approved_records']}",
        f"Assessment: {row['assessment']}",
        f"Modality: {row['modality']}",
        f"Patient status: {row['patient_status']}",
        f"Audit status: {row['audit_status']}",
        f"Next action: {row['next_action']}",
        ""
    ])

lines.extend([
    "IMPORTANT:",
    "This is a source-feasibility audit, not model performance.",
    "Source records and research leads are not automatically training data.",
    "No training approval is inferred or granted by this script.",
])

out_txt.write_text("\n".join(lines), encoding="utf-8")

print("\n".join(lines))
print("\nSaved:", out_csv)
print("Saved:", out_txt)

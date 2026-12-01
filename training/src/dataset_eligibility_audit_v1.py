from pathlib import Path
import pandas as pd
import json

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "research/metrics/final_record_adjudication_register_reconciled_v1.csv"
OUTPUT = ROOT / "research/metrics/dataset_eligibility_audit_v1.csv"
REPORT = ROOT / "training/reports/dataset_eligibility_audit_v1.txt"

if not SOURCE.exists():
    raise SystemExit(f"Source missing: {SOURCE}")

if OUTPUT.exists() or REPORT.exists():
    raise SystemExit("Audit output already exists. Refusing to overwrite.")

df = pd.read_csv(SOURCE, dtype=str).fillna("")

required = [
    "source_family", "source_record_id", "target_class",
    "training_approval_final", "admin_training_approved",
    "admin_clinical_decision", "admin_rights_decision",
    "admin_verified_licence", "admin_patient_group_reviewed",
    "patient_group_confidence", "split_group_id",
    "dataset_partition", "assigned_modality_group",
    "modality_decision", "final_image_status",
    "verified_local_image_path", "image_valid",
    "sha256_matches", "expected_sha256", "actual_sha256",
    "figure_credit_review", "outstanding_review_items"
]

missing = [c for c in required if c not in df.columns]
if missing:
    raise SystemExit(f"Required columns missing: {missing}")

keys = ["source_family", "source_record_id"]
if df[keys].duplicated().any():
    raise SystemExit("Duplicate source keys detected.")

valid_classes = {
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
}

def yes(value):
    return str(value).strip().lower() in {"yes", "true", "1"}

def accepted(value):
    return str(value).strip().upper() == "ACCEPTED"

results = []

for _, row in df.iterrows():
    blockers = []
    exclusions = []

    if row["target_class"] not in valid_classes:
        blockers.append("FINAL_TARGET_CLASS_NOT_ESTABLISHED")

    if row["training_approval_final"].strip().lower() != "yes":
        blockers.append("FINAL_TRAINING_APPROVAL_NOT_GRANTED")

    if not yes(row["admin_training_approved"]):
        blockers.append("ADMIN_TRAINING_APPROVAL_NOT_GRANTED")

    if not accepted(row["admin_clinical_decision"]):
        blockers.append("ADMIN_CLINICAL_DECISION_NOT_ACCEPTED")

    if not accepted(row["admin_rights_decision"]):
        blockers.append("ADMIN_RIGHTS_DECISION_NOT_ACCEPTED")

    if not row["admin_verified_licence"].strip():
        blockers.append("VERIFIED_LICENCE_EVIDENCE_MISSING")

    if not yes(row["admin_patient_group_reviewed"]):
        blockers.append("ADMIN_PATIENT_GROUP_REVIEW_MISSING")

    confidence = row["patient_group_confidence"].strip()
    if confidence in {
        "UNKNOWN_PATIENT_IDENTITY",
        "SINGLE_CASE_RECORDED_INDEPENDENCE_UNPROVEN",
        "POSSIBLE_LINK_CONSERVATIVE_GROUP",
        "GROUP_PHOTOGRAPH_IDENTITIES_UNKNOWN",
    }:
        blockers.append("PATIENT_IDENTITY_OR_INDEPENDENCE_UNRESOLVED")

    if confidence == "CONFIRMED_RELATIONSHIP_GROUP_PHOTOGRAPH":
        exclusions.append("GROUP_PHOTOGRAPH_NOT_SINGLE_PATIENT_SAMPLE")

    if row["split_group_id"].strip() in {"", "NOT_ASSIGNABLE"}:
        blockers.append("PATIENT_SPLIT_GROUP_NOT_ASSIGNABLE")

    if row["dataset_partition"].strip() != "NOT_ASSIGNED":
        blockers.append("PARTITION_REQUIRES_INDEPENDENT_SPLIT_AUDIT")
    else:
        blockers.append("DATASET_PARTITION_NOT_ASSIGNED")

    modality_decision = row["modality_decision"].strip().upper()
    if modality_decision in {
        "EXCLUDE_SINGLE_PATIENT",
        "EXCLUDE_LABEL",
        "EXCLUDE_SINGLE_LABEL_COMBINED",
        "EXCLUDE_SINGLE_LABEL_MULTILABEL",
        "REFERENCE_OR_LINKED_IMAGE",
    }:
        exclusions.append("SOURCE_MODALITY_OR_LABEL_EXCLUSION")

    elif modality_decision != "APPROVED_FOR_TRAINING":
        blockers.append("MODALITY_NOT_APPROVED_FOR_TRAINING")

    if row["final_image_status"].strip() != "IMAGE_VERIFIED":
        blockers.append("IMAGE_NOT_VERIFIED")

    if not row["verified_local_image_path"].strip():
        blockers.append("VERIFIED_LOCAL_PATH_MISSING")

    if not yes(row["image_valid"]):
        blockers.append("IMAGE_VALIDATION_NOT_CONFIRMED")

    if not yes(row["sha256_matches"]):
        blockers.append("SHA256_INTEGRITY_NOT_CONFIRMED")

    if (
        not row["expected_sha256"].strip()
        or row["expected_sha256"].strip().lower()
        != row["actual_sha256"].strip().lower()
    ):
        blockers.append("EXPECTED_ACTUAL_SHA256_MISMATCH_OR_MISSING")

    if not row["figure_credit_review"].strip():
        blockers.append("FIGURE_CREDIT_REVIEW_MISSING")

    if row["outstanding_review_items"].strip():
        blockers.append("OUTSTANDING_REVIEW_ITEMS_PRESENT")

    if exclusions:
        status = "EXCLUDED_PENDING_SEPARATE_REVIEW"
    elif blockers:
        status = "BLOCKED_PENDING_APPROVAL_OR_EVIDENCE"
    else:
        status = "ELIGIBLE_FOR_SPLIT_REVIEW_NOT_TRAINING"

    results.append({
        "source_family": row["source_family"],
        "source_record_id": row["source_record_id"],
        "final_target_class": row["target_class"],
        "patient_group_confidence": confidence,
        "split_group_id": row["split_group_id"],
        "modality": row["assigned_modality_group"],
        "eligibility_status": status,
        "blocker_count": len(set(blockers)),
        "blockers": "; ".join(sorted(set(blockers))),
        "exclusion_reasons": "; ".join(sorted(set(exclusions))),
    })

out = pd.DataFrame(results)

if len(out) != len(df):
    raise SystemExit("Output row count mismatch.")

if out[keys].duplicated().any():
    raise SystemExit("Output contains duplicate source keys.")

OUTPUT.parent.mkdir(parents=True, exist_ok=True)
REPORT.parent.mkdir(parents=True, exist_ok=True)

out.to_csv(OUTPUT, index=False)

status_counts = out["eligibility_status"].value_counts().to_dict()
blocker_counts = {}

for value in out["blockers"]:
    for blocker in filter(None, value.split("; ")):
        blocker_counts[blocker] = blocker_counts.get(blocker, 0) + 1

lines = [
    "DATASET ELIGIBILITY AUDIT V1",
    "=" * 55,
    f"Source records: {len(df)}",
    f"Audited records: {len(out)}",
    f"Unique source keys: {out[keys].drop_duplicates().shape[0]}",
    "",
    "ELIGIBILITY STATUS",
]

for status, count in sorted(status_counts.items()):
    lines.append(f"{status}: {count}")

lines.extend(["", "BLOCKER FREQUENCY"])

for blocker, count in sorted(blocker_counts.items()):
    lines.append(f"{blocker}: {count}")

lines.extend([
    "",
    "TRAINING APPROVALS GRANTED: 0",
    "DATASET PARTITIONS ASSIGNED: 0",
    "SOURCE REGISTER MODIFIED: NO",
    "DATABASE MODIFIED: NO",
    "IMAGES LOADED FOR TRAINING: NO",
    "",
    "This audit is a conservative evidence screen, not an approval.",
    "Eligible for split review does not mean authorized to train.",
])

REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")

print("\n===== DATASET ELIGIBILITY AUDIT V1 =====")
print("Source records:", len(df))
print("Audited records:", len(out))
print("\nStatus counts:")
for status, count in sorted(status_counts.items()):
    print(f"{status}: {count}")

print("\nTop blockers:")
for blocker, count in sorted(
    blocker_counts.items(), key=lambda item: (-item[1], item[0])
)[:12]:
    print(f"{blocker}: {count}")

print("\nTraining approvals granted: 0")
print("Dataset partitions assigned: 0")
print("Source register modified: NO")
print("Database modified: NO")
print("Audit CSV:", OUTPUT)
print("Audit report:", REPORT)
print("AUDIT BUILD: PASS")

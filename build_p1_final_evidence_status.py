
from pathlib import Path
import pandas as pd

SOURCE = Path(
    "research/metrics/p1_manual_reviewer_register.csv"
)

OUTPUT_CSV = Path(
    "research/metrics/p1_final_evidence_status.csv"
)

OUTPUT_TXT = Path(
    "research/metrics/p1_final_evidence_status.txt"
)

df = pd.read_csv(SOURCE, dtype=str).fillna("")

required = [
    "source_record_id",
    "target_class",
    "image_status",
    "sha256",
    "source_audit_diagnosis",
    "source_audit_caption",
    "source_audit_licence",
    "source_audit_figure_credit",
    "source_audit_patient_relationship",
    "source_audit_figure_credit_status",
    "reviewer_final_decision",
    "training_approval",
]

missing = [c for c in required if c not in df.columns]

if missing:
    raise ValueError(f"Missing columns: {missing}")

if df["source_record_id"].duplicated().any():
    raise ValueError("Duplicate source IDs detected.")

def status(row):
    blockers = []

    if row["image_status"] != "IMAGE_VERIFIED":
        blockers.append("IMAGE_NOT_VERIFIED")

    if not row["sha256"].strip():
        blockers.append("HASH_MISSING")

    if not row["source_audit_diagnosis"].strip():
        blockers.append("SOURCE_DIAGNOSIS_NOT_RECORDED")

    if not row["source_audit_licence"].strip():
        blockers.append("LICENCE_NOT_RECORDED")

    if "NOT_CONCLUSIVELY_RULED_OUT" in (
        row["source_audit_figure_credit_status"]
    ):
        blockers.append("FIGURE_RIGHTS_REVIEW_PENDING")

    if "INDEPENDENCE_NOT_ESTABLISHED" in (
        row["source_audit_patient_relationship"]
    ):
        blockers.append("PATIENT_INDEPENDENCE_UNPROVEN")

    if "UNPROVEN" in row["source_audit_patient_relationship"]:
        blockers.append("PATIENT_INDEPENDENCE_UNPROVEN")

    if row["reviewer_final_decision"] == "HOLD":
        blockers.append("MANUAL_REVIEW_PENDING")

    if row["training_approval"] != "YES":
        blockers.append("NOT_TRAINING_APPROVED")

    return "; ".join(dict.fromkeys(blockers)) or "NO_RECORDED_BLOCKERS"

df["evidence_status"] = df.apply(status, axis=1)

columns = [
    "source_record_id",
    "target_class",
    "image_status",
    "sha256",
    "source_audit_diagnosis",
    "source_audit_caption",
    "source_audit_licence",
    "source_audit_figure_credit_status",
    "source_audit_patient_relationship",
    "reviewer_final_decision",
    "training_approval",
    "evidence_status",
]

report = df[columns].copy()

report.to_csv(
    OUTPUT_CSV,
    index=False,
    encoding="utf-8-sig"
)

lines = [
    "P1 FINAL EVIDENCE STATUS REPORT",
    "=" * 65,
    f"Total records: {len(df)}",
    f"Unique source IDs: {df['source_record_id'].nunique()}",
    f"Verified images: {(df['image_status'] == 'IMAGE_VERIFIED').sum()}",
    f"Populated hashes: {(df['sha256'].str.strip() != '').sum()}",
    f"Training approvals: {(df['training_approval'] == 'YES').sum()}",
    "",
    "REVIEW DECISIONS:",
    str(df["reviewer_final_decision"].value_counts().to_dict()),
    "",
    "TRAINING APPROVAL:",
    str(df["training_approval"].value_counts().to_dict()),
    "",
    "RECORD-BY-RECORD STATUS:",
]

for _, row in report.iterrows():
    lines.extend([
        "",
        f"Source: {row['source_record_id']}",
        f"Class: {row['target_class']}",
        f"Status: {row['evidence_status']}",
    ])

lines.extend([
    "",
    "IMPORTANT LIMITATIONS:",
    "- Source-level evidence is not equivalent to clinical validation.",
    "- Figure-credit review remains pending for the five zinc figures.",
    "- CDC patient independence is not established.",
    "- Zinc before/after figures must remain grouped by patient.",
    "- No record is currently approved for model training.",
])

OUTPUT_TXT.write_text(
    "\n".join(lines),
    encoding="utf-8"
)

print("\n========== P1 FINAL EVIDENCE STATUS ==========")
print("\n".join(lines))
print("\nCSV:", OUTPUT_CSV)
print("TEXT:", OUTPUT_TXT)
print("\nREPORT GENERATION COMPLETED")

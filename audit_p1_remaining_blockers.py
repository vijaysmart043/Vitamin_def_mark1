
from pathlib import Path
import pandas as pd

path = Path("research/metrics/p1_consolidated_review_status.csv")
df = pd.read_csv(path, dtype=str).fillna("")

columns = [
    "source_record_id",
    "target_class",
    "source_audit_diagnosis",
    "source_audit_caption",
    "source_audit_licence",
    "source_audit_figure_credit_status",
    "source_audit_patient_relationship",
    "image_status",
    "image_quality",
    "clinical_feature_visible",
    "modality_suitable",
    "evidence_status",
    "reviewer_final_decision",
    "training_approval"
]

missing = [c for c in columns if c not in df.columns]
if missing:
    raise ValueError(f"Missing columns: {missing}")

print("\n========== P1 REMAINING BLOCKER AUDIT ==========")
print("Records:", len(df))

for _, row in df[columns].iterrows():
    print("\n" + "=" * 65)
    print("SOURCE:", row["source_record_id"])

    for col in columns[1:]:
        print(f"{col}: {row[col]}")

print("\n========== SUMMARY ==========")
print("Clinical evidence values:")
print(df["source_audit_diagnosis"].value_counts().to_string())

print("\nLicence values:")
print(df["source_audit_licence"].value_counts().to_string())

print("\nFigure-credit status:")
print(df["source_audit_figure_credit_status"].value_counts().to_string())

print("\nPatient relationship:")
print(df["source_audit_patient_relationship"].value_counts().to_string())

print("\nFinal decisions:")
print(df["reviewer_final_decision"].value_counts().to_dict())

print("\nTraining approvals:")
print(df["training_approval"].value_counts().to_dict())

print("\nAUDIT ONLY — NO SOURCE FILES OR DECISIONS MODIFIED.")

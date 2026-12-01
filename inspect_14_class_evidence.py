
import pandas as pd

SOURCE = "research/metrics/cross_source_master_inventory.csv"

df = pd.read_csv(SOURCE, dtype=str).fillna("")

columns = [
    "source_family",
    "source_record_id",
    "source_patient_group",
    "source_label",
    "clinical_proposed_target_class",
    "clinical_evidence_category",
    "clinical_modality",
    "clinical_review_decision",
    "adjudication_proposed_target",
    "adjudication_evidence_category",
    "adjudication_review_decision",
    "target_class",
    "label_evidence",
    "modality",
    "review_decision",
    "training_approval_final"
]

available = [c for c in columns if c in df.columns]

out = df[available].copy()

output_path = "research/metrics/14_class_record_evidence_review.csv"
out.to_csv(output_path, index=False)

print("\n========== 14-CLASS RECORD EVIDENCE ==========")
print("Total records:", len(out))
print("Output:", output_path)

for _, row in out.iterrows():
    print("\n----------------------------------------")
    print("SOURCE:", row.get("source_family", ""))
    print("RECORD:", row.get("source_record_id", ""))
    print("PATIENT GROUP:", row.get("source_patient_group", ""))
    print("SOURCE LABEL:", row.get("source_label", ""))
    print("CLINICAL TARGET:", row.get("clinical_proposed_target_class", ""))
    print("CLINICAL EVIDENCE:", row.get("clinical_evidence_category", ""))
    print("CLINICAL MODALITY:", row.get("clinical_modality", ""))
    print("CLINICAL DECISION:", row.get("clinical_review_decision", ""))
    print("EXPANSION TARGET:", row.get("adjudication_proposed_target", ""))
    print("EXPANSION EVIDENCE:", row.get("adjudication_evidence_category", ""))
    print("EXPANSION DECISION:", row.get("adjudication_review_decision", ""))
    print("ZINC TARGET:", row.get("target_class", ""))
    print("ZINC EVIDENCE:", row.get("label_evidence", ""))
    print("ZINC MODALITY:", row.get("modality", ""))
    print("ZINC DECISION:", row.get("review_decision", ""))
    print("TRAINING APPROVAL:", row.get("training_approval_final", ""))

print("\n========== REVIEW EXPORT COMPLETE ==========")


import pandas as pd
from pathlib import Path

path = Path(
    "research/metrics/cross_source_master_inventory.csv"
)

df = pd.read_csv(path, dtype=str).fillna("")

def show_counts(column):
    if column not in df.columns:
        return

    values = df[column].str.strip()
    values = values[values != ""]

    print(f"\n========== {column} ==========")

    if values.empty:
        print("No populated values")
    else:
        print(values.value_counts().to_string())

print("TOTAL RECORDS:", len(df))

# Compare label fields from the different review stages.
for column in [
    "source_label",
    "clinical_proposed_target_class",
    "clinical_evidence_category",
    "clinical_review_decision",
    "adjudication_proposed_target",
    "adjudication_evidence_category",
    "adjudication_review_decision",
    "target_class",
    "label_evidence",
    "review_decision",
]:
    show_counts(column)

# Modality distribution.
for column in [
    "source_modality",
    "clinical_modality",
    "adjudication_modality",
    "modality",
]:
    show_counts(column)

# Patient grouping and approval.
show_counts("source_patient_group")
show_counts("training_approval_final")

# Print a compact record-level review.
print("\n========== RECORD-LEVEL LABEL REVIEW ==========")

columns = [
    "source_family",
    "source_record_id",
    "phil_id",
    "pmcid",
    "figure",
    "source_label",
    "clinical_proposed_target_class",
    "clinical_evidence_category",
    "clinical_review_decision",
    "adjudication_proposed_target",
    "adjudication_review_decision",
    "target_class",
    "source_modality",
    "source_patient_group",
    "licence",
    "training_approval_final",
]

columns = [c for c in columns if c in df.columns]

print(df[columns].to_string(index=False))

print("\n========== AUDIT COMPLETE ==========")

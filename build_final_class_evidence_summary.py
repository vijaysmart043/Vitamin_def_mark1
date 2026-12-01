
from pathlib import Path
import pandas as pd

path = Path(
    "research/metrics/final_record_adjudication_register.csv"
)

df = pd.read_csv(path, dtype=str).fillna("")

classes = [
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
    "Protein deficiency"
]

# Combine the available target-label evidence fields.
label_fields = [
    "clinical_proposed_target_class",
    "adjudication_proposed_target",
    "target_class"
]

def labels_for_row(row):
    values = []
    for field in label_fields:
        value = str(row.get(field, "")).strip()
        if value:
            values.append(value)
    return " | ".join(dict.fromkeys(values))

df["combined_label_evidence"] = df.apply(
    labels_for_row, axis=1
)

results = []

for target in classes:
    matched = df[
        df["combined_label_evidence"].str.contains(
            target, case=False, regex=False
        )
    ]

    results.append({
        "target_class": target,
        "source_record_count": len(matched),
        "verified_image_count": (
            matched["final_image_status"] == "IMAGE_VERIFIED"
        ).sum(),
        "clinical_photograph_count": (
            matched["assigned_modality_group"]
            .str.startswith("CLINICAL_PHOTOGRAPH")
        ).sum(),
        "patient_groups": matched[
            "source_patient_group"
        ].nunique(),
        "training_approved_count": (
            matched["training_approval_final"] == "Yes"
        ).sum(),
        "source_records": ", ".join(
            matched["source_record_id"].tolist()
        )
    })

summary = pd.DataFrame(results)

output = Path(
    "research/metrics/final_14_class_evidence_summary.csv"
)
summary.to_csv(output, index=False)

print("\n========== FINAL 14-CLASS EVIDENCE SUMMARY ==========")
print(summary.to_string(index=False))

print("\nOUTPUT:", output)
print("\nIMPORTANT:")
print("Counts are source-record matches, not independent patients.")
print("Combined-label and indirect evidence must be manually adjudicated.")
print("No records were approved for training.")

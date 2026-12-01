
import pandas as pd

path = "research/metrics/modality_architecture_register.csv"
df = pd.read_csv(path, dtype=str).fillna("")

corrections = {
    "19452": {
        "assigned_modality_group": "RIB_HISTOPATHOLOGY",
        "modality_decision": "SEPARATE_REVIEW_NOT_DOWNLOADED"
    },
    "19455": {
        "assigned_modality_group": "BONE_MARROW_HISTOPATHOLOGY",
        "modality_decision": "SEPARATE_REVIEW"
    },
    "6899": {
        "assigned_modality_group": "CLINICAL_PHOTOGRAPH_SINGLE_CHILD_VIEW",
        "modality_decision": "HOLD_IMAGE_VERIFICATION_LINKED_TO_GROUP_PHOTO"
    }
}

for record_id, changes in corrections.items():
    mask = df["source_record_id"] == record_id

    if not mask.any():
        print("WARNING: Record not found:", record_id)
        continue

    for column, value in changes.items():
        df.loc[mask, column] = value

    print("CORRECTED:", record_id)

df.to_csv(path, index=False)

print("\n========== CORRECTED MODALITY SUMMARY ==========")
print(df["assigned_modality_group"].value_counts().to_string())

print("\nTRAINING APPROVAL:")
print(df["training_approved"].value_counts().to_string())

print("\nOUTPUT:", path)
print("All changes are preliminary; no training approval granted.")

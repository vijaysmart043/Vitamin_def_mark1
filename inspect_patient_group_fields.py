import pandas as pd

path = "research/metrics/cross_source_master_inventory.csv"

df = pd.read_csv(path)

columns_to_check = [
    "source_family",
    "source_record_id",
    "phil_id",
    "pmcid",
    "figure",
    "source_patient_group",
    "patient_independence",
    "patient_relationship_evidence",
    "clinical_patient_group",
    "adjudication_patient_identity",
    "patient_level_split_required",
    "review_decision",
    "image_download_status"
]

available = [c for c in columns_to_check if c in df.columns]

print("\n========== PATIENT METADATA AUDIT ==========")
print("TOTAL RECORDS:", len(df))
print("\nAVAILABLE COLUMNS:")
for col in available:
    print("-", col)

print("\n========== RECORD-LEVEL DETAILS ==========")

print(df[available].fillna("MISSING").to_string(index=False))

print("\n========== PATIENT GROUP SUMMARY ==========")

if "source_patient_group" in df.columns:
    print(
        df["source_patient_group"]
        .fillna("MISSING")
        .value_counts()
        .to_string()
    )

print("\n========== AUDIT COMPLETE ==========")

import pandas as pd

path = "research/metrics/modality_architecture_register.csv"
df = pd.read_csv(path, dtype=str).fillna("")

print("\n========== MODALITY EXCEPTION REVIEW ==========")

ids = [
    "19452", "19455", "6898", "6899",
    "6188", "6901", "6903", "6904",
    "21255", "28700", "4001", "21257"
]

for record_id in ids:
    rows = df[df["source_record_id"] == record_id]

    if rows.empty:
        print("\nMISSING RECORD:", record_id)
        continue

    for _, row in rows.iterrows():
        print("\n--------------------------------")
        print("RECORD:", record_id)
        print("SOURCE:", row["source_family"])
        print("PATIENT GROUP:", row["source_patient_group"])
        print("MODALITY:", row["assigned_modality_group"])
        print("DECISION:", row["modality_decision"])
        print("DOWNLOAD STATUS:", row["image_download_status"])
        print("TRAINING APPROVAL:", row["training_approved"])

print("\n========== DOWNLOAD STATUS SUMMARY ==========")
print(
    df.groupby(
        ["source_family", "image_download_status"],
        dropna=False
    ).size().to_string()
)

print("\n========== MODALITY REVIEW COMPLETE ==========")

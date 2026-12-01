
from pathlib import Path
import pandas as pd

FILE = Path(
    "research/metrics/p1_manual_reviewer_register.csv"
)

if not FILE.exists():
    raise FileNotFoundError(FILE)

df = pd.read_csv(FILE, dtype=str).fillna("")

required = [
    "source_record_id",
    "target_class",
    "patient_group",
    "patient_confidence",
    "modality",
    "image_status",
    "clinical_evidence",
    "licence",
    "sha256",
    "reviewer_final_decision",
    "training_approval"
]

print("\n========== P1 REGISTER AUDIT ==========")
print("Total records:", len(df))
print("Unique IDs:", df["source_record_id"].nunique())

print("\n========== FIELD COMPLETENESS ==========")

for column in required:
    if column not in df.columns:
        print(f"{column}: MISSING COLUMN")
        continue

    count = (
        df[column].astype(str).str.strip() != ""
    ).sum()

    print(f"{column}: {count}/{len(df)}")

print("\n========== RECORD SUMMARY ==========")

for _, row in df.iterrows():
    print(
        row["source_record_id"],
        "|",
        row["target_class"],
        "| Image:", row["image_status"],
        "| Licence:", row["licence"],
        "| Decision:", row["reviewer_final_decision"]
    )

print("\n========== HASH AUDIT ==========")

hashes = df["sha256"].astype(str).str.strip()

print("Missing hashes:", (hashes == "").sum())
print("Duplicate hashes:", hashes[hashes != ""].duplicated().sum())

print("\n========== REVIEW SAFETY ==========")

print(
    "Approved records:",
    (df["training_approval"] == "YES").sum()
)

print(
    "Non-HOLD decisions:",
    (df["reviewer_final_decision"] != "HOLD").sum()
)

print("\nAUDIT COMPLETED")

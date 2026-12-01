
import pandas as pd

path = "research/metrics/patient_group_confidence_register.csv"
df = pd.read_csv(path, dtype=str).fillna("")

print("\n========== PATIENT SPLIT FIELD AUDIT ==========")

print("Total records:", len(df))

print("\nALL AVAILABLE COLUMNS:")
for column in df.columns:
    print("-", column)

important_fields = [
    "source_family",
    "source_record_id",
    "source_patient_group",
    "patient_independence",
    "patient_relationship_evidence",
    "patient_confidence",
    "confidence_category",
    "eligibility",
    "eligibility_decision",
    "split_eligibility",
    "training_approval"
]

for field in important_fields:
    if field not in df.columns:
        continue

    print(f"\n========== {field} ==========")
    print("Non-empty:", (df[field].str.strip() != "").sum())

    print(
        df[field]
        .replace("", "MISSING")
        .value_counts()
        .head(30)
        .to_string()
    )

print("\n========== PATIENT GROUP SUMMARY ==========")

if "source_patient_group" in df.columns:
    print(
        df.groupby("source_patient_group")
        .size()
        .sort_values(ascending=False)
        .to_string()
    )

print("\n========== SAMPLE RECORDS ==========")
print(df.head(8).to_string(index=False))

print("\nPATIENT SPLIT FIELD AUDIT COMPLETE")

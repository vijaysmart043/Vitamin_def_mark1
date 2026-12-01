
from pathlib import Path
import pandas as pd

path = Path("research/metrics/academic_attribution_checklist.csv")
df = pd.read_csv(path, dtype=str).fillna("")

required = [
    "source_record_id",
    "publication_citation",
    "proposed_attribution_text",
    "source_verification_task",
    "attribution_verification_status",
    "figure_credit_verification_status",
    "modification_record",
    "reviewer_notes",
    "training_approval"
]

print("\n========== ATTRIBUTION CHECKLIST AUDIT ==========")

missing_columns = [c for c in required if c not in df.columns]
if missing_columns:
    raise ValueError(f"Missing columns: {missing_columns}")

print("Records:", len(df))
print("Unique IDs:", df["source_record_id"].nunique())

print("\nFIELD COMPLETENESS:")
for col in required:
    print(col, "missing:", (df[col].str.strip() == "").sum())

print("\nATTRIBUTION STATUS:")
print(df["attribution_verification_status"].value_counts().to_dict())

print("\nFIGURE CREDIT STATUS:")
print(df["figure_credit_verification_status"].value_counts().to_dict())

print("\nTRAINING APPROVAL:")
print(df["training_approval"].value_counts().to_dict())

passed = (
    len(df) == 8
    and df["source_record_id"].nunique() == 8
    and not missing_columns
    and all((df[c].str.strip() != "").all() for c in required)
    and (df["attribution_verification_status"] == "PENDING").all()
    and (df["figure_credit_verification_status"] == "PENDING").all()
    and (df["training_approval"] == "NO").all()
)

print("\nAUDIT RESULT:", "PASS" if passed else "REVIEW REQUIRED")


from pathlib import Path
import pandas as pd

checklist_path = Path(
    "research/metrics/p1_visual_review_checklist.csv"
)
reviewer_path = Path(
    "research/metrics/p1_manual_reviewer_register.csv"
)

checklist = pd.read_csv(checklist_path, dtype=str).fillna("")
reviewer = pd.read_csv(reviewer_path, dtype=str).fillna("")

expected_ids = {
    "1701", "2435", "20259",
    "PMC7260157_FIG1",
    "PMC3519260_FIG1",
    "PMC3519260_FIG2",
    "PMC11979562_FIG1",
    "PMC11979562_FIG2"
}

print("\n========== VISUAL REVIEW AUDIT ==========")

ids = set(checklist["source_record_id"])

print("Checklist records:", len(checklist))
print("Unique source IDs:", checklist["source_record_id"].nunique())
print("Missing expected IDs:", sorted(expected_ids - ids))
print("Unexpected IDs:", sorted(ids - expected_ids))

required = [
    "visual_subject_count",
    "clinical_feature_visible",
    "image_quality",
    "modality_suitable",
    "reviewer_visual_decision",
    "reviewer_visual_notes"
]

print("\nFIELD COMPLETENESS:")
for col in required:
    if col not in checklist.columns:
        print(col, "MISSING COLUMN")
    else:
        missing = (checklist[col].str.strip() == "").sum()
        print(col, "missing:", missing)

print("\nVISUAL DECISIONS:")
print(checklist["reviewer_visual_decision"].value_counts().to_dict())

print("\nIMAGE QUALITY:")
print(checklist["image_quality"].value_counts().to_dict())

print("\nORIGINAL REVIEWER REGISTER:")
print("Records:", len(reviewer))
print("Decisions:", reviewer["reviewer_final_decision"].value_counts().to_dict())
print("Training approvals:", reviewer["training_approval"].value_counts().to_dict())

passed = (
    len(checklist) == 8
    and checklist["source_record_id"].nunique() == 8
    and ids == expected_ids
    and all(col in checklist.columns for col in required)
    and all((checklist[col].str.strip() != "").all() for col in required)
    and (checklist["reviewer_visual_decision"] == "HOLD").all()
    and (reviewer["reviewer_final_decision"] == "HOLD").all()
    and (reviewer["training_approval"] == "NO").all()
)

print("\nAUDIT RESULT:", "PASS" if passed else "REVIEW REQUIRED")

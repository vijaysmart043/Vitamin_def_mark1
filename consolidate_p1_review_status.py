
from pathlib import Path
import pandas as pd

base = Path("research/metrics")

evidence_file = base / "p1_final_evidence_status.csv"
visual_file = base / "p1_visual_review_checklist.csv"

output_file = base / "p1_consolidated_review_status.csv"
text_file = base / "p1_consolidated_review_status.txt"

evidence = pd.read_csv(evidence_file, dtype=str).fillna("")
visual = pd.read_csv(visual_file, dtype=str).fillna("")

key = "source_record_id"

if key not in evidence.columns or key not in visual.columns:
    raise ValueError(
        "source_record_id missing. Inspect both CSV headers before merging."
    )

if evidence[key].duplicated().any():
    raise ValueError("Duplicate source IDs in evidence report.")

if visual[key].duplicated().any():
    raise ValueError("Duplicate source IDs in visual checklist.")

visual_fields = [
    "visual_subject_count",
    "clinical_feature_visible",
    "image_quality",
    "modality_suitable",
    "reviewer_visual_decision",
    "reviewer_visual_notes"
]

missing_fields = [c for c in visual_fields if c not in visual.columns]
if missing_fields:
    raise ValueError(f"Missing visual fields: {missing_fields}")

visual_subset = visual[[key] + visual_fields]

merged = evidence.merge(
    visual_subset,
    on=key,
    how="left",
    validate="one_to_one",
    indicator=True
)

if not (merged["_merge"] == "both").all():
    missing = merged.loc[
        merged["_merge"] != "both", key
    ].tolist()
    raise ValueError(f"Visual review missing for: {missing}")

merged.drop(columns=["_merge"], inplace=True)

# Preserve existing approval decisions. Never approve automatically.
if "training_approval" in merged.columns:
    if not (merged["training_approval"] == "NO").all():
        raise ValueError("Unexpected training approval value.")

if "reviewer_final_decision" in merged.columns:
    if not (merged["reviewer_final_decision"] == "HOLD").all():
        raise ValueError("Unexpected reviewer decision.")

merged.to_csv(output_file, index=False, encoding="utf-8-sig")

lines = [
    "P1 CONSOLIDATED REVIEW STATUS",
    "=" * 55,
    f"Total records: {len(merged)}",
    f"Unique source IDs: {merged[key].nunique()}",
    "",
    "VISUAL QUALITY:",
    str(merged["image_quality"].value_counts().to_dict()),
    "",
    "VISIBILITY:",
    str(merged["clinical_feature_visible"].value_counts().to_dict()),
    "",
    "VISUAL DECISIONS:",
    str(merged["reviewer_visual_decision"].value_counts().to_dict()),
    "",
    "IMPORTANT REVIEW STATUS:",
    "All records remain on HOLD.",
    "No records are approved for training.",
    "Visual inspection does not establish clinical validity.",
    "Patient independence and image licensing remain separate checks.",
    "",
    f"CSV output: {output_file}"
]

text_file.write_text("\n".join(lines), encoding="utf-8")

print("\n".join(lines))
print("\nCONSOLIDATION COMPLETED")

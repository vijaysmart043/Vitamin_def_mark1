
from pathlib import Path
import pandas as pd

INPUT = Path(
    "research/metrics/clinical_photo_candidate_register.csv"
)

OUTPUT = Path(
    "research/metrics/clinical_class_eligibility_audit.csv"
)

df = pd.read_csv(INPUT, dtype=str).fillna("")

required = [
    "source_record_id",
    "effective_target_class",
    "final_image_status",
    "source_patient_group",
    "candidate_decision",
    "training_approval"
]

missing = [c for c in required if c not in df.columns]

if missing:
    raise ValueError(f"Missing columns: {missing}")

# Exclude records with no target label from class counts.
labelled = df[
    df["effective_target_class"] != "UNSPECIFIED"
].copy()

# Keep combined/multilabel records visible, but do not
# treat them as clean single-label samples.
labelled["label_type"] = labelled[
    "effective_target_class"
].apply(
    lambda x: (
        "COMBINED_OR_MULTILABEL"
        if ";" in x
        else "SINGLE_LABEL_CANDIDATE"
    )
)

# Summarise each target label.
summary = labelled.groupby(
    "effective_target_class",
    dropna=False
).agg(
    source_record_count=("source_record_id", "count"),
    verified_image_count=(
        "final_image_status",
        lambda x: (x == "IMAGE_VERIFIED").sum()
    ),
    unique_patient_group_ids=(
        "source_patient_group",
        "nunique"
    ),
    unknown_patient_records=(
        "source_patient_group",
        lambda x: x.str.startswith("UNKNOWN_").sum()
    ),
    combined_or_multilabel_records=(
        "label_type",
        lambda x: (x == "COMBINED_OR_MULTILABEL").sum()
    ),
    training_approved_count=(
        "training_approval",
        lambda x: (x == "YES").sum()
    )
).reset_index()

# Explicitly warn that group IDs are not proof of
# independent patients.
summary["patient_count_interpretation"] = (
    "Group-ID count only; not confirmed independent patients"
)

summary["training_status"] = "NOT_APPROVED"

summary.to_csv(
    OUTPUT,
    index=False,
    encoding="utf-8-sig"
)

print("\n========== CLINICAL CLASS ELIGIBILITY AUDIT ==========")

print("Total clinical-photo records:", len(df))
print("Labelled records:", len(labelled))
print(
    "Unspecified records:",
    (df["effective_target_class"] == "UNSPECIFIED").sum()
)

print("\n========== CLASS SUMMARY ==========")

print(summary.to_string(index=False))

print("\n========== SAFETY CHECKS ==========")

print(
    "Training-approved records:",
    (df["training_approval"] == "YES").sum()
)

print(
    "Records with verified images:",
    (df["final_image_status"] == "IMAGE_VERIFIED").sum()
)

print(
    "Duplicate source IDs:",
    df["source_record_id"].duplicated().sum()
)

print("\nOUTPUT:", OUTPUT)
print(
    "\nNOTE: This is a record-level eligibility summary, "
    "not a count of independent patients or approved samples."
)

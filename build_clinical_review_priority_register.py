
from pathlib import Path
import pandas as pd

INPUT = Path(
    "research/metrics/clinical_photo_candidate_register.csv"
)

OUTPUT = Path(
    "research/metrics/clinical_review_priority_register.csv"
)

df = pd.read_csv(INPUT, dtype=str).fillna("")

def assign_priority(row):
    record_id = row["source_record_id"]
    target = row["effective_target_class"]
    decision = row["candidate_decision"]
    patient_group = row["source_patient_group"]

    if decision.startswith("EXCLUDE"):
        return "P4_EXCLUDED_OR_UNAVAILABLE"

    if decision == "HOLD_FOR_MANUAL_CLINICAL_REVIEW":
        if target in {
            "Vitamin A deficiency",
            "Vitamin D deficiency",
            "Protein deficiency"
        }:
            return "P1_REVIEW_CLINICAL_EVIDENCE"

        if target == "Zinc deficiency":
            return "P1_REVIEW_LICENCE_AND_CLINICAL_EVIDENCE"

    if decision == "HOLD_PATIENT_GROUP_REVIEW":
        return "P2_REVIEW_PATIENT_RELATIONSHIP"

    if decision == "HOLD_PATIENT_IDENTITY_REVIEW":
        return "P2_REVIEW_PATIENT_IDENTITY"

    if decision == "HOLD_LABEL_EVIDENCE_REVIEW":
        return "P1_REVIEW_LABEL_EVIDENCE"

    return "P3_GENERAL_REVIEW"


df["review_priority"] = df.apply(
    assign_priority,
    axis=1
)

df["review_status"] = "PENDING"

df["training_approval"] = "NO"

df["review_scope"] = df["review_priority"].map({
    "P1_REVIEW_CLINICAL_EVIDENCE":
        "Verify diagnosis, source caption and clinical relevance",

    "P1_REVIEW_LICENCE_AND_CLINICAL_EVIDENCE":
        "Verify figure licence, credit and diagnosis",

    "P1_REVIEW_LABEL_EVIDENCE":
        "Recover and verify original target-label evidence",

    "P2_REVIEW_PATIENT_RELATIONSHIP":
        "Confirm linked images and preserve patient grouping",

    "P2_REVIEW_PATIENT_IDENTITY":
        "Investigate patient identity and independence",

    "P3_GENERAL_REVIEW":
        "Complete remaining source and modality checks",

    "P4_EXCLUDED_OR_UNAVAILABLE":
        "Do not include in current candidate pool"
})

OUTPUT.parent.mkdir(parents=True, exist_ok=True)

df.to_csv(
    OUTPUT,
    index=False,
    encoding="utf-8-sig"
)

print("\n========== CLINICAL REVIEW PRIORITY REGISTER ==========")

print("Total records:", len(df))

print("\nPRIORITY COUNTS:")
print(df["review_priority"].value_counts().to_string())

print("\nREVIEW STATUS:")
print(df["review_status"].value_counts().to_string())

print("\nRECORD DETAILS:")
print(
    df[
        [
            "source_record_id",
            "effective_target_class",
            "candidate_decision",
            "review_priority",
            "review_scope"
        ]
    ].to_string(index=False)
)

print("\nTRAINING APPROVED:",
      (df["training_approval"] == "YES").sum())

print("\nOUTPUT:", OUTPUT)

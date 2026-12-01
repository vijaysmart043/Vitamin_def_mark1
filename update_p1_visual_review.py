
from pathlib import Path
import pandas as pd

FILE = Path(
    "research/metrics/p1_visual_review_checklist.csv"
)

BACKUP = FILE.with_name(
    "p1_visual_review_checklist_before_review.csv"
)

df = pd.read_csv(FILE, dtype=str).fillna("")

reviews = {
    "1701": {
        "subject": "ONE_PATIENT",
        "visibility": "CLEAR",
        "quality": "GOOD",
        "modality": "SUITABLE_FOR_FURTHER_REVIEW",
        "notes": "Close-up ocular photograph. Eye region clearly visible."
    },
    "2435": {
        "subject": "ONE_CHILD_WITH_SUPPORTING_ADULT",
        "visibility": "PARTIAL",
        "quality": "ACCEPTABLE",
        "modality": "SUITABLE_FOR_FURTHER_REVIEW",
        "notes": "Grayscale photograph. Child visible; framing and "
                 "supporting adult limit isolation of the subject."
    },
    "20259": {
        "subject": "ONE_PATIENT",
        "visibility": "CLEAR",
        "quality": "ACCEPTABLE",
        "modality": "SUITABLE_FOR_FURTHER_REVIEW",
        "notes": "Lower-body photograph. Skin and leg regions visible; "
                 "subject is partially framed."
    },
    "PMC7260157_FIG1": {
        "subject": "ONE_PATIENT_MULTIPLE_PANELS",
        "visibility": "CLEAR",
        "quality": "ACCEPTABLE",
        "modality": "SUITABLE_FOR_FURTHER_REVIEW",
        "notes": "Two clinical views of the same adult. Visible facial "
                 "findings. Preserve as one source record."
    },
    "PMC3519260_FIG1": {
        "subject": "ONE_PATIENT_MULTIPLE_PANELS",
        "visibility": "CLEAR",
        "quality": "ACCEPTABLE",
        "modality": "SUITABLE_FOR_FURTHER_REVIEW",
        "notes": "Two anatomical views from one case. Lesions visible; "
                 "image resolution is limited."
    },
    "PMC3519260_FIG2": {
        "subject": "ONE_PATIENT_MULTIPLE_PANELS",
        "visibility": "PARTIAL",
        "quality": "ACCEPTABLE",
        "modality": "SUITABLE_FOR_FURTHER_REVIEW",
        "notes": "Follow-up after treatment. Visible findings differ "
                 "from initial presentation. Same patient as Figure 1."
    },
    "PMC11979562_FIG1": {
        "subject": "ONE_INFANT_MULTIPLE_PANELS",
        "visibility": "CLEAR",
        "quality": "GOOD",
        "modality": "SUITABLE_FOR_FURTHER_REVIEW",
        "notes": "Two clinical views of one infant. Facial and oral "
                 "regions visible. Preserve as one source record."
    },
    "PMC11979562_FIG2": {
        "subject": "ONE_INFANT_MULTIPLE_PANELS",
        "visibility": "PARTIAL",
        "quality": "GOOD",
        "modality": "SUITABLE_FOR_FURTHER_REVIEW",
        "notes": "Follow-up after zinc substitution. Same infant as "
                 "Figure 1; characteristic findings appear less "
                 "prominent in this follow-up image."
    }
}

if df["source_record_id"].duplicated().any():
    raise ValueError("Duplicate source IDs found.")

if set(df["source_record_id"]) != set(reviews):
    raise ValueError("Checklist IDs do not match expected eight records.")

if not BACKUP.exists():
    df.to_csv(BACKUP, index=False, encoding="utf-8-sig")

for column in [
    "visual_subject_count",
    "clinical_feature_visible",
    "image_quality",
    "modality_suitable",
    "reviewer_visual_decision",
    "reviewer_visual_notes"
]:
    if column not in df.columns:
        df[column] = ""

for source_id, values in reviews.items():
    mask = df["source_record_id"] == source_id

    df.loc[mask, "visual_subject_count"] = values["subject"]
    df.loc[mask, "clinical_feature_visible"] = values["visibility"]
    df.loc[mask, "image_quality"] = values["quality"]
    df.loc[mask, "modality_suitable"] = values["modality"]
    df.loc[mask, "reviewer_visual_decision"] = "HOLD"
    df.loc[mask, "reviewer_visual_notes"] = values["notes"]

df.to_csv(FILE, index=False, encoding="utf-8-sig")

print("\n========== P1 VISUAL REVIEW UPDATE ==========")
print("Records updated:", len(reviews))
print("Backup:", BACKUP)

print("\nIMAGE QUALITY:")
print(df["image_quality"].value_counts().to_dict())

print("\nVISIBILITY:")
print(df["clinical_feature_visible"].value_counts().to_dict())

print("\nVISUAL DECISIONS:")
print(df["reviewer_visual_decision"].value_counts().to_dict())

print("\nAll records remain on HOLD.")
print("Training approvals have not been changed.")
print("\nVISUAL REVIEW UPDATE COMPLETED")
